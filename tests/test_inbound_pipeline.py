"""Inbound audit-request pipeline: speed-to-lead drafts, promotion, age flags.

Local SQLite (in memory) and TestClient only. Nothing is sent, no network,
mail or payment provider is touched.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import inbound_pipeline as ip
from app import main
from app import outreach_sequencer as seq
from app.revenue_pipeline import PipelineState, StoreApprovalQueue
from app.revenue_store import SqliteRevenueStore
from app.service_workflow import WebsiteServiceWorkflow
from app.store import Store

TZ = ZoneInfo("America/Indiana/Indianapolis")
TOKEN = "inbound-owner-secret"
H = {"X-Federation-Admin": TOKEN}
ADDRESS = "742 Evergreen Terrace, Connersville, IN 47331"
SENDER = {"business_name": "Ghost Corp", "postal_address": ADDRESS, "from_name": "Kay at Ghost Corp"}
BOOKING = "https://calendar.app.google/ghostcorp-walkthrough"
FP = "f" * 64
AUDIT = {"findings": [
    "robots.txt disallows our audit crawler — audit skipped",
    "site is not on HTTPS",
    "missing mobile viewport meta — likely poor mobile usability",
    "missing meta description (SEO basics)",
    "no <h1> heading on homepage",
]}


def _workflow():
    return WebsiteServiceWorkflow(":memory:")


def _request(workflow, *, email="owner@shop.example", name="Local Shop",
             package="AI Website", consent=True):
    item = workflow.create_request(name, "https://shop.example", email, package, FP,
                                   set(ip.PACKAGES), region_code="IN",
                                   contact_permission=consent)
    step = workflow.next_step(item["id"])
    return {**item, "contact_permission": step["contact_permission"]}


def _at(*args) -> datetime:
    return datetime(*args, tzinfo=TZ)


# --------------------------------------------------------------------------
# speed_to_lead
# --------------------------------------------------------------------------

def test_draft_contains_findings_booking_link_rate_card_and_footer():
    row = _request(_workflow())
    draft = ip.speed_to_lead(row, AUDIT, SENDER, BOOKING)
    body = draft["body"]
    assert draft["status"] == "awaiting_owner_approval"
    assert draft["sends_anything"] is False and draft["requires_owner_approval"] is True
    assert draft["to"] == "owner@shop.example"
    assert draft["findings"] == AUDIT["findings"][1:4]  # crawler trouble is never quoted
    for finding in AUDIT["findings"][1:4]:
        assert f"- {finding}" in body
    assert "robots.txt" not in body and AUDIT["findings"][4] not in body
    assert "15-minute" in body and BOOKING in body
    assert "$499 one-time" in body and "$99/month" in body
    assert body.rstrip().endswith(seq.OPT_OUT_LINE)
    footer = seq.trailing_footer(body)
    assert "Ghost Corp" in footer and ADDRESS in footer and "requested a website audit" in footer
    assert "Kay at Ghost Corp" in body
    assert draft["audit_status"] == "findings_included"
    assert len(draft["content_hash"]) == 64


def test_draft_without_findings_says_audit_in_progress():
    row = _request(_workflow(), package="AI Front Desk")
    draft = ip.speed_to_lead(row, None, SENDER, BOOKING)
    assert draft["findings"] == [] and draft["audit_status"] == "in_progress"
    assert "audit is in progress" in draft["body"]
    assert "$299 one-time + $149/month" in draft["body"]
    assert ADDRESS in draft["footer"]


def test_draft_quotes_no_price_for_a_package_not_on_the_card():
    row = {**_request(_workflow()), "package": "Something Else"}
    draft = ip.speed_to_lead(row, AUDIT, SENDER, BOOKING)
    assert "$" not in draft["body"] and draft["rate_card_quoted"] == ""


@pytest.mark.parametrize("url", [
    "http://calendar.app.google/x", "https://evil.example/book", "https://calendly.com.evil.io/x",
    "https://user@calendly.com/x", "https://calendly.com:8443/x", "", "https://calendly.com/a b",
])
def test_bad_booking_url_is_rejected(url):
    with pytest.raises(ip.InboundError):
        ip.speed_to_lead(_request(_workflow()), AUDIT, SENDER, url)


def test_header_fields_with_line_breaks_are_rejected():
    row = _request(_workflow())
    with pytest.raises(ip.InboundError, match="business_name"):
        ip.speed_to_lead({**row, "business_name": "Shop\r\nBcc: x@evil.example"}, AUDIT, SENDER, BOOKING)
    with pytest.raises(ip.InboundError, match="contact_email"):
        ip.speed_to_lead({**row, "contact_email": "a@b.example\nBcc: c@d.example"}, AUDIT, SENDER, BOOKING)
    with pytest.raises(ip.InboundError):
        ip.speed_to_lead(row, AUDIT, {**SENDER, "from_name": "Kay\r\nX-Evil: 1"}, BOOKING)
    with pytest.raises(ip.InboundError):
        ip.speed_to_lead(row, AUDIT, {**SENDER, "business_name": "Ghost\nCorp"}, BOOKING)


def test_sender_without_postal_address_is_rejected():
    with pytest.raises(ip.InboundError, match="postal_address"):
        ip.speed_to_lead(_request(_workflow()), AUDIT, {"business_name": "Ghost Corp"}, BOOKING)


# --------------------------------------------------------------------------
# Package rules and promotion
# --------------------------------------------------------------------------

def test_package_rules():
    assert ip.choose_package(AUDIT)[0] == "AI Website"
    assert ip.choose_package({"findings": ["no visible call to action (contact/book/call) on homepage"]})[0] == "AI Front Desk"
    assert ip.choose_package({"findings": ["site is not on HTTPS",
                                           "no visible call to action on homepage"]})[0] == "AI Front Desk"
    assert ip.choose_package({"findings": ["slow homepage response (4000 ms)"]})[0] == "AI Website"
    assert ip.choose_package({}, "AI Front Desk") == ("AI Front Desk",
                                                     "no usable findings; kept the package the requester picked")
    assert ip.choose_package({"findings": ["site unreachable: ConnectError"]},
                             "Property Video Walkthroughs")[0] == "AI Website"


def test_promote_creates_inbound_lead_and_replied_deal_idempotently():
    workflow, agency, revenue = _workflow(), Store(":memory:"), SqliteRevenueStore(":memory:")
    ledger = ip.InboundLedger(":memory:")
    row = {**_request(workflow), "audit": AUDIT}
    first = ip.promote_to_deal(revenue, agency, row, ledger=ledger)
    assert first["created"] is True and first["lead_created"] is True
    assert first["deal"]["stage"] == "replied" and first["deal"]["package"] == "AI Website"
    assert first["deal"]["upfront_usd"] == 499 and first["sequence_started"] is False
    lead = agency.lead(first["lead_id"])
    assert lead["source"] == ip.INBOUND_SOURCE and lead["contact_permission"] == "explicit_opt_in"
    again = ip.promote_to_deal(revenue, agency, row, ledger=ledger)
    assert again["created"] is False and again["deal"]["id"] == first["deal"]["id"]
    # Without the ledger the open deal still makes it idempotent.
    third = ip.promote_to_deal(revenue, agency, row)
    assert third["created"] is False and third["deal"]["id"] == first["deal"]["id"]
    assert len(agency.leads()) == 1
    assert revenue._read("SELECT count(*) AS n FROM gc_agency_deals")[0]["n"] == 1
    assert revenue._read("SELECT count(*) AS n FROM gc_agency_sequences")[0]["n"] == 0


def test_promote_does_not_regress_an_advanced_deal():
    workflow, agency, revenue = _workflow(), Store(":memory:"), SqliteRevenueStore(":memory:")
    row = _request(workflow)
    first = ip.promote_to_deal(revenue, agency, row)
    revenue.set_deal_stage(first["deal"]["id"], "demo_booked")
    again = ip.promote_to_deal(revenue, agency, row)
    assert again["deal"]["stage"] == "demo_booked" and again["created"] is False


def test_promote_without_recorded_consent_keeps_not_recorded():
    workflow, agency, revenue = _workflow(), Store(":memory:"), SqliteRevenueStore(":memory:")
    row = _request(workflow, consent=False)
    assert row["contact_permission"] == "not_recorded"
    result = ip.promote_to_deal(revenue, agency, row)
    assert result["contact_permission"] == "not_recorded"
    assert agency.lead(result["lead_id"])["contact_permission"] == "not_recorded"
    assert any("not recorded" in n for n in result["notes"])


def test_promote_refuses_a_suppressed_address():
    workflow, agency, revenue = _workflow(), Store(":memory:"), SqliteRevenueStore(":memory:")
    agency.suppress("owner@shop.example", "opt-out")
    with pytest.raises(ip.InboundError, match="suppressed"):
        ip.promote_to_deal(revenue, agency, _request(workflow))


def test_promote_refuses_a_suppressed_address_for_an_existing_lead():
    workflow, agency, revenue = _workflow(), Store(":memory:"), SqliteRevenueStore(":memory:")
    assert agency.add_lead({"name": "Cold Co", "email": "owner@shop.example", "source": "osm",
                            "prospect_key": "osm:1"}) == "added"
    agency.suppress("owner@shop.example", "bounce")  # suppressed after the lead existed
    with pytest.raises(ip.InboundError, match="suppressed"):
        ip.promote_to_deal(revenue, agency, _request(workflow))
    assert revenue.open_deal_lead_ids() == set()


def test_promote_refuses_a_suppressed_prospect_or_opted_out_existing_lead():
    workflow, agency, revenue = _workflow(), Store(":memory:"), SqliteRevenueStore(":memory:")
    assert agency.add_lead({"name": "Cold Co", "email": "owner@shop.example", "source": "osm",
                            "prospect_key": "osm:1"}) == "added"
    agency.suppress_prospect("osm:1", "explicit opt-out")
    with pytest.raises(ip.InboundError, match="prospect is suppressed"):
        ip.promote_to_deal(revenue, agency, _request(workflow))
    lead = {"email": "x@y.example", "contact_permission": "opted_out"}
    assert ip.suppression_problem(agency, "x@y.example", lead) == "this lead opted out"
    assert revenue.open_deal_lead_ids() == set()


def test_promote_refuses_an_already_promoted_request_once_suppressed():
    workflow, agency, revenue = _workflow(), Store(":memory:"), SqliteRevenueStore(":memory:")
    ledger = ip.InboundLedger(":memory:")
    row = _request(workflow)
    assert ip.promote_to_deal(revenue, agency, row, ledger=ledger)["created"] is True
    agency.suppress("owner@shop.example", "explicit opt-out")
    with pytest.raises(ip.InboundError, match="suppressed"):
        ip.promote_to_deal(revenue, agency, row, ledger=ledger)


def test_cold_planner_skips_inbound_source_leads():
    leads = [{"id": 1, "email": "a@one.com", "name": "Acme", "source": ip.INBOUND_SOURCE},
             {"id": 2, "email": "b@two.com", "name": "Beta", "source": "osm"}]
    drafts = seq.plan_due_touches(leads, [], [], {}, "2026-12-28", 25, sender=SENDER)
    assert [d["lead_id"] for d in drafts] == [2]
    assert ip.INBOUND_SOURCE in seq.INBOUND_LEAD_SOURCES


def test_open_deal_blocks_the_cold_planner_via_queue():
    revenue = SqliteRevenueStore(":memory:")
    queue = StoreApprovalQueue(revenue, PipelineState(":memory:"), lambda: None)
    revenue.upsert_deal(5, "replied", "AI Website", 499, 0)
    won = revenue.upsert_deal(6, "replied", "AI Website", 499, 0)
    revenue.set_deal_stage(won, "lost", "no budget")
    assert revenue.open_deal_lead_ids() == {5}
    assert 5 in queue.blocked_lead_ids() and 6 not in queue.blocked_lead_ids()


# --------------------------------------------------------------------------
# Business-hour age
# --------------------------------------------------------------------------

def test_business_seconds_within_one_day():
    assert ip.business_seconds_between(_at(2026, 12, 16, 10), _at(2026, 12, 16, 11, 30)) == 5400
    assert ip.business_seconds_between(_at(2026, 12, 16, 16, 59), _at(2026, 12, 16, 20)) == 60
    assert ip.business_seconds_between(_at(2026, 12, 16, 7), _at(2026, 12, 16, 8, 59)) == 0
    assert ip.business_seconds_between(_at(2026, 12, 16, 12), _at(2026, 12, 16, 11)) == 0


def test_overdue_flag_spans_weekend():
    friday = _at(2026, 12, 11, 16, 30)
    assert not ip.is_overdue(friday, _at(2026, 12, 14, 9, 30))   # exactly one business hour
    assert ip.is_overdue(friday, _at(2026, 12, 14, 9, 31))
    saturday = _at(2026, 12, 12, 11)
    assert not ip.is_overdue(saturday, _at(2026, 12, 14, 9, 59))
    assert ip.is_overdue(saturday, _at(2026, 12, 14, 10, 1))


def test_overdue_flag_skips_federal_holiday():
    # Christmas 2026 is Friday 25 December: a holiday, so not business time.
    thursday = _at(2026, 12, 24, 16, 30)
    monday = _at(2026, 12, 28, 9, 30)
    assert ip.business_seconds_between(thursday, monday) == 3600
    assert not ip.is_overdue(thursday, monday)
    assert ip.business_seconds_between(thursday, monday, holidays=()) == 3600 + 8 * 3600


def test_business_hours_use_indiana_time_for_epoch_and_utc():
    created = _at(2026, 12, 16, 9, 0).timestamp()            # 14:00 UTC
    utc_now = datetime.fromisoformat("2026-12-16T15:30:00+00:00")  # 10:30 Indiana
    assert ip.business_seconds_between(created, utc_now) == 5400
    assert ip.is_overdue(created, utc_now)


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------

def _wire(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", TOKEN)
    monkeypatch.setattr(main, "store", Store(":memory:"))
    monkeypatch.setattr(main, "service_workflow", _workflow())
    monkeypatch.setattr(main, "inbound_ledger", ip.InboundLedger(":memory:"))
    revenue = SqliteRevenueStore(":memory:")
    state = PipelineState(":memory:")
    monkeypatch.setattr(main, "revenue_store", revenue)
    monkeypatch.setattr(main, "pipeline_state", state)
    monkeypatch.setattr(main, "approval_queue", StoreApprovalQueue(
        revenue, state, lambda: main.store,
        postal_address=lambda: main.settings.sender_postal_address))
    monkeypatch.setattr(main.settings, "sender_business_name", "Ghost Corp")
    monkeypatch.setattr(main.settings, "sender_postal_address", ADDRESS)
    monkeypatch.setattr(main.settings, "booking_url", BOOKING)
    monkeypatch.setattr(main.settings, "outreach_daily_cap", 25)
    monkeypatch.setattr(main.settings, "paused", False)
    return TestClient(main.app)


def _set_created(request_id, epoch):
    main.service_workflow.conn.execute(
        "UPDATE website_service_requests SET created_at=? WHERE id=?", (int(epoch), request_id))
    main.service_workflow.conn.commit()


def test_inbound_routes_require_the_owner_token(monkeypatch):
    client = _wire(monkeypatch)
    rid = _request(main.service_workflow)["id"]
    assert client.get("/api/inbound/requests").status_code == 403
    assert client.post(f"/api/inbound/requests/{rid}/draft-reply").status_code == 403
    assert client.post(f"/api/inbound/requests/{rid}/promote").status_code == 403
    bad = {"X-Federation-Admin": "wrong"}
    assert client.get("/api/inbound/requests", headers=bad).status_code == 403
    assert client.post(f"/api/inbound/requests/{rid}/promote", headers=bad).status_code == 403


def test_list_is_oldest_first_with_age_flag_and_next_step(monkeypatch):
    client = _wire(monkeypatch)
    old = _request(main.service_workflow, email="old@one.example", name="Old Shop")["id"]
    new = _request(main.service_workflow, email="new@two.example", name="New Shop")["id"]
    _set_created(old, _at(2026, 12, 1, 9).timestamp())
    _set_created(new, datetime.now(TZ).timestamp())
    body = client.get("/api/inbound/requests", headers=H).json()
    assert [i["request_id"] for i in body["items"]] == [old, new]
    first, second = body["items"]
    assert first["older_than_1_business_hour"] is True
    assert second["older_than_1_business_hour"] is False
    assert first["next_step"]["action"] == "review_request"
    assert first["contact_permission"] == "recorded"
    assert body["overdue"] == 1 and body["outbound_contact"] == "disabled"


def test_draft_reply_route_uses_settings_and_records_draft(monkeypatch):
    client = _wire(monkeypatch)
    rid = _request(main.service_workflow)["id"]
    main.service_workflow.record_audit(rid, AUDIT)
    r = client.post(f"/api/inbound/requests/{rid}/draft-reply", headers=H)
    assert r.status_code == 200, r.text
    draft = r.json()["draft"]
    assert BOOKING in draft["body"] and ADDRESS in draft["footer"]
    assert draft["findings"] == AUDIT["findings"][1:4]
    assert r.json()["outbound_contact"] == "disabled"
    listed = client.get("/api/inbound/requests", headers=H).json()["items"][0]
    assert listed["reply_draft_ready"] is True
    bad = client.post(f"/api/inbound/requests/{rid}/draft-reply", headers=H,
                      json={"booking_url": "https://evil.example/book"})
    assert bad.status_code == 422
    assert client.post("/api/inbound/requests/999/draft-reply", headers=H).status_code == 404
    custom = client.post(f"/api/inbound/requests/{rid}/draft-reply", headers=H, json={
        "sender": {"business_name": "Ghost Corp", "postal_address": "PO Box 12, Connersville, IN 47331",
                   "from_name": "Kay"}, "booking_url": "https://cal.com/ghostcorp/15min"})
    assert custom.status_code == 200, custom.text
    assert "PO Box 12" in custom.json()["draft"]["footer"]
    assert "https://cal.com/ghostcorp/15min" in custom.json()["draft"]["body"]
    injected = client.post(f"/api/inbound/requests/{rid}/draft-reply", headers=H, json={
        "sender": {"business_name": "Ghost Corp", "postal_address": ADDRESS,
                   "from_name": "Kay\r\nBcc: x@evil.example"}})
    assert injected.status_code == 422


def test_draft_reply_route_refuses_without_booking_or_sender(monkeypatch):
    client = _wire(monkeypatch)
    rid = _request(main.service_workflow)["id"]
    monkeypatch.setattr(main.settings, "booking_url", "")
    assert client.post(f"/api/inbound/requests/{rid}/draft-reply", headers=H).status_code == 422
    monkeypatch.setattr(main.settings, "booking_url", BOOKING)
    monkeypatch.setattr(main.settings, "sender_postal_address", "")
    assert client.post(f"/api/inbound/requests/{rid}/draft-reply", headers=H).status_code == 422


def test_promote_route_creates_deal_and_cold_planner_skips_it(monkeypatch):
    client = _wire(monkeypatch)
    rid = _request(main.service_workflow, email="owner@acmehvac.com", name="Acme HVAC")["id"]
    r = client.post(f"/api/inbound/requests/{rid}/promote", headers=H)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["created"] is True and out["deal"]["stage"] == "replied"
    again = client.post(f"/api/inbound/requests/{rid}/promote", headers=H).json()
    assert again["created"] is False and again["deal"]["id"] == out["deal"]["id"]

    # A cold lead that already has an open deal is skipped too.
    assert main.store.add_lead({"name": "Cold Co", "email": "info@coldco.com", "city": "Connersville",
                                "source": "osm", "prospect_key": "osm:9"}) == "added"
    cold = main.store.lead_by_email("info@coldco.com")["id"]
    main.revenue_store.upsert_deal(cold, "replied", "AI Front Desk", 299, 149)
    assert main.store.add_lead({"name": "Fresh Co", "email": "hi@freshco.com", "city": "Connersville",
                                "source": "osm", "prospect_key": "osm:10"}) == "added"

    plan = client.post("/api/outreach/plan", headers=H, json={"now": "2026-12-28T15:00:00+00:00"})
    assert plan.status_code == 200, plan.text
    assert [d["email"] for d in plan.json()["drafts"]] == ["hi@freshco.com"]
    queued = client.post("/api/outreach/queue", headers=H, json={"now": "2026-12-28T15:00:00+00:00"})
    assert queued.status_code == 200, queued.text
    assert len(queued.json()["enqueued"]) == 1
    listed = client.get("/api/inbound/requests", headers=H).json()["items"][0]
    assert listed["promoted"] is True and listed["deal_id"] == out["deal"]["id"]


def test_inbound_routes_refuse_suppressed_addresses(monkeypatch):
    client = _wire(monkeypatch)
    assert main.store.add_lead({"name": "Cold Co", "email": "owner@shop.example",
                                "source": "osm", "prospect_key": "osm:7"}) == "added"
    rid = _request(main.service_workflow)["id"]
    main.store.suppress("owner@shop.example", "explicit opt-out")
    draft = client.post(f"/api/inbound/requests/{rid}/draft-reply", headers=H)
    assert draft.status_code == 422 and "suppressed" in draft.text
    assert main.inbound_ledger.latest_draft(rid) is None
    promo = client.post(f"/api/inbound/requests/{rid}/promote", headers=H)
    assert promo.status_code == 422 and "suppressed" in promo.text
    assert main.revenue_store.open_deal_lead_ids() == set()


def test_mutating_inbound_routes_honor_the_kill_switch(monkeypatch):
    client = _wire(monkeypatch)
    rid = _request(main.service_workflow)["id"]
    monkeypatch.setattr(main.settings, "paused", True)
    assert client.post(f"/api/inbound/requests/{rid}/promote", headers=H).status_code == 503
    assert client.post(f"/api/inbound/requests/{rid}/draft-reply", headers=H).status_code == 503
    assert client.get("/api/inbound/requests", headers=H).status_code == 200


def test_promote_route_holds_the_open_deal_lock(monkeypatch):
    client = _wire(monkeypatch)
    rid = _request(main.service_workflow)["id"]
    real = ip.promote_to_deal
    seen = []

    def checked(*args, **kwargs):
        seen.append(ip.OPEN_DEAL_LOCK.locked())
        return real(*args, **kwargs)
    monkeypatch.setattr(ip, "promote_to_deal", checked)
    r = client.post(f"/api/inbound/requests/{rid}/promote", headers=H)
    assert r.status_code == 200, r.text
    assert seen == [True] and not ip.OPEN_DEAL_LOCK.locked()
