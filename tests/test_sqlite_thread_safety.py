"""Each SQLite-backed store below shares one connection across FastAPI worker
threads (check_same_thread=False). Without a lock, one thread's BEGIN
IMMEDIATE swallows another thread's statements ("cannot start a transaction
within a transaction"), and one thread's rollback discards another's writes.
These tests hammer each store's main write and read paths from 16 threads
against a temp-file database and check that nothing raises and every count
adds up."""
import hashlib
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from app.agent_workspaces import AgentWorkspaceManager
from app.build_journal import BuildJournal
from app.commerce_ledger import CommerceLedger
from app.commerce_orders import CommerceOrders
from app.customer_feedback import CustomerFeedback, FeedbackError
from app.federation import FederationRegistry
from app.gumroad import GumroadSales
from app.ledger import SimulationLedger
from app.platform_registry import PlatformRegistry
from app.product_pipeline import ProductPipeline
from app.service_workflow import WebsiteServiceWorkflow
from app.webhook_inbox import WebhookInbox
from app.webhook_security import WebhookVerification
from app.workload_governance import QuotaLedger

WORKERS = 16
N = 64


@pytest.fixture(autouse=True)
def _fast_thread_switching():
    # Switch threads far more often than the 5 ms default so interleavings
    # that happen under real load show up within a fast test.
    old = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    yield
    sys.setswitchinterval(old)


def hammer(fn, items):
    """Run fn over items from WORKERS threads released together; return the
    results, raising the first exception any thread hit."""
    start = threading.Event()

    def run(item):
        start.wait(timeout=5)
        return fn(item)

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(run, item) for item in items]
        start.set()
        return [f.result() for f in futures]


def test_build_journal(tmp_path):
    journal = BuildJournal(str(tmp_path / "journal.db"))

    def work(i):
        event = {"event_key": f"evt-{i % (N // 2):04d}", "category": "milestone",
                 "state": "tested", "title": f"Title {i}", "summary": f"Summary {i}"}
        out = journal.publish(event)
        journal.list_public(100)
        return out

    results = hammer(work, range(N))
    assert results.count("published") == N // 2
    assert results.count("duplicate") == N // 2
    assert len(journal.list_public(100)["entries"]) == N // 2


def test_simulation_ledger(tmp_path):
    ledger = SimulationLedger(str(tmp_path / "ledger.db"))

    def work(i):
        out = ledger.record(f"evt-{i % (N // 2):04d}", f"pay-{i % (N // 2):04d}", "ops-team",
                            "payment_pending", 100 + i % (N // 2), "USD", {"n": i % (N // 2)})
        ledger.summary()
        return out

    results = hammer(work, range(N))
    assert results.count("recorded") == N // 2
    assert results.count("duplicate") == N // 2
    assert ledger.summary()["event_count"] == N // 2


def test_federation_registry(tmp_path):
    registry = FederationRegistry(str(tmp_path / "federation.db"))

    def work(i):
        slug = f"div-{i:03d}"
        registry.create_division(slug, f"Division {i}", "testing")
        agent = registry.create_agent(slug, "builder")
        registry.status()
        return agent["machine_id"]

    ids = hammer(work, range(N))
    assert len(set(ids)) == N
    status = registry.status()
    assert status["counts"] == {"divisions": N, "agents": N}


def test_webhook_inbox(tmp_path):
    inbox = WebhookInbox(str(tmp_path / "inbox.db"))

    def work(i):
        body = hashlib.sha256(f"body-{i % (N // 2)}".encode()).hexdigest()
        verification = WebhookVerification(provider="stripe", body_sha256=body,
                                           signed_timestamp=1_700_000_000)
        event_id = f"evt_{i % (N // 2)}"
        result = inbox.accept_verified(verification=verification, event_id=event_id)
        processed = inbox.mark_processed(provider="stripe", event_id=event_id)
        assert inbox.get(provider="stripe", event_id=event_id)["status"] == "PROCESSED"
        return result.accepted, processed

    results = hammer(work, range(N))
    assert sum(1 for accepted, _ in results if accepted) == N // 2
    assert sum(1 for _, processed in results if processed) == N // 2
    count = inbox.conn.execute("SELECT COUNT(*) FROM webhook_inbox WHERE status='PROCESSED'").fetchone()[0]
    assert count == N // 2


def test_commerce_ledger(tmp_path):
    ledger = CommerceLedger(str(tmp_path / "commerce_ledger.db"))

    def work(i):
        posted = ledger.post(source_ref=f"sale-{i}", description=f"Sale {i}", entries=[
            {"account": "assets.cash", "direction": "DEBIT", "amount_minor": 100},
            {"account": "revenue.sales", "direction": "CREDIT", "amount_minor": 100},
        ])
        ledger.account_balance_minor("assets.cash")
        return posted["transaction"]["source_ref"]

    refs = hammer(work, range(N))
    assert sorted(refs) == sorted(f"sale-{i}" for i in range(N))
    assert ledger.account_balance_minor("assets.cash") == 100 * N
    assert ledger.account_balance_minor("revenue.sales") == -100 * N
    entries = ledger.conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0]
    assert entries == 2 * N


def test_commerce_orders(tmp_path):
    orders = CommerceOrders(str(tmp_path / "orders.db"))

    def work(i):
        oid = f"order-{i:04d}"
        orders.create(oid, "prod-1", 500)
        orders.mark_checkout_pending(oid, "stripe")
        orders.mark_paid(oid, provider="stripe", payment_id=f"pi_{i}",
                         verification_ref=f"ver_{i}", amount_minor=500, currency="usd")
        return orders.mark_fulfilled(oid)["status"]

    assert hammer(work, range(N)) == ["FULFILLED"] * N
    rows = orders.conn.execute(
        "SELECT status, COUNT(*) FROM commerce_orders GROUP BY status").fetchall()
    assert [tuple(r) for r in rows] == [("FULFILLED", N)]


def test_customer_feedback(tmp_path):
    feedback = CustomerFeedback(str(tmp_path / "feedback.db"))

    def work(i):
        # Four submissions per fingerprint; the limit is three per hour.
        try:
            out = feedback.submit(f"Problem number {i} is long enough to keep", "", "", False,
                                  f"fp-{i % (N // 4)}")
        except FeedbackError:
            return None
        feedback.list("ALL", 300)
        return out["id"]

    ids = [i for i in hammer(work, range(N)) if i is not None]
    assert len(ids) == len(set(ids)) == 3 * (N // 4)
    assert len(feedback.list("ALL", 300)) == 3 * (N // 4)
    for sid in ids[:8]:
        assert feedback.update_status(sid, "REVIEWED")["status"] == "REVIEWED"


def test_gumroad_sales(tmp_path, monkeypatch):
    monkeypatch.setenv("GUMROAD_ACCESS_TOKEN", "gumroad-test-token")
    monkeypatch.setenv("GUMROAD_ALLOWED_PERMALINKS", "ihqce")

    def handler(request):
        sale_id = request.url.path.rsplit("/", 1)[1]
        return httpx.Response(200, json={"success": True, "sale": {
            "id": sale_id, "product_permalink": "ihqce", "refunded": False,
            "price": "900", "currency": "usd", "created_at": "2026-11-27T12:00:00Z"}})

    sales = GumroadSales(str(tmp_path / "gumroad.db"), transport=httpx.MockTransport(handler))

    def work(i):
        out = sales.verify_and_record({"resource_name": "sale", "sale_id": f"sale-{i % (N // 2)}"})
        sales.list(300)
        return out["outcome"]

    assert hammer(work, range(N)) == ["recorded"] * N
    assert len(sales.list(300)) == N // 2


def test_product_pipeline(tmp_path):
    pipeline = ProductPipeline(str(tmp_path / "products.db"))
    checks = [{"name": f"check {k}", "passed": True, "evidence": "observed directly"} for k in range(3)]

    def work(i):
        product = pipeline.create({
            "title": f"Product {i}", "problem": "A problem that is long enough here",
            "audience": "Local shops", "solution": "A solution that is long enough here",
            "description": "A description that is comfortably longer than forty chars.",
            "format": "pdf", "proposed_price_cents": 900})
        pipeline.record_validation(product["id"], checks, "Evidence summary long enough here.")
        pipeline.list("ALL", 300)
        return pipeline.decide(product["id"], "APPROVED_FOR_LISTING")["status"]

    assert hammer(work, range(N)) == ["APPROVED_FOR_LISTING"] * N
    assert len(pipeline.list("APPROVED_FOR_LISTING", 300)) == N


def test_platform_registry(tmp_path):
    registry = PlatformRegistry(str(tmp_path / "platform.db"))

    def work(i):
        node = registry.enroll(f"Node {i}", "v1", {"cpu_cores": 2, "ram_mb": 1024})["node_id"]
        approved = registry.approve(node)
        # A second approval fails and rolls back; it must not discard another
        # thread's uncommitted approval on the shared connection.
        try:
            registry.approve(node)
        except ValueError:
            pass
        assert registry.authenticate(approved["node_token"])["node_id"] == node
        registry.heartbeat(node, {"cpu_percent": 10, "ram_used_mb": 100})
        if i % 2:
            registry.revoke(node)
        registry.summary()
        return node

    nodes = hammer(work, range(N))
    assert len(set(nodes)) == N
    assert registry.summary()["contributors_by_status"] == {"ACTIVE": N // 2, "REVOKED": N // 2}


@pytest.mark.parametrize("db", ["file", ":memory:"])
def test_website_service_workflow(tmp_path, db):
    workflow = WebsiteServiceWorkflow(str(tmp_path / "service.db") if db == "file" else ":memory:")
    packages = {"AI Website"}

    def work(i):
        fp = workflow.fingerprint(f"203.0.113.{i}", "service-secret-" + "q" * 40)
        req = workflow.create_request(f"Shop {i}", "https://shop.example", f"o{i}@shop.example",
                                      "AI Website", fp, packages)
        rid = req["id"]
        workflow.record_audit(rid, {"findings": [f"finding {i}"]})
        workflow.record_proposal(rid, {"package": "AI Website", "total_upfront_usd": 499})
        _, token = workflow.issue_customer_approval(rid)
        workflow.get_public_approval(token)
        workflow.customer_decide(token, "ACCEPTED")
        workflow.update_delivery(rid, "IN_PROGRESS", payment_sale_id=f"sale-{i}")
        workflow.next_step(rid)
        workflow.intake_overview()
        workflow.list(300)
        return workflow.get(rid)["status"]

    assert hammer(work, range(N)) == ["IN_PROGRESS"] * N
    assert workflow.intake_overview(limit=300)["total"] == N


def test_agent_workspaces(tmp_path):
    manager = AgentWorkspaceManager(str(tmp_path / "ws.db"), str(tmp_path / "work"))

    def work(i):
        ws = manager.create(f"agent_{i:03d}", 600)
        manager.list()
        assert len(manager.list(f"agent_{i:03d}")) == 1
        manager.cleanup_expired()
        return manager.release(ws["workspace_id"])["status"]

    assert hammer(work, range(N)) == ["RELEASED"] * N
    assert {w["status"] for w in manager.list()} == {"RELEASED"}


def test_quota_ledger(tmp_path):
    ledger = QuotaLedger(str(tmp_path / "quota.db"))

    def work(i):
        agent = f"agent_{i % (N // 4):03d}"
        res = ledger.reserve(agent, f"task:{i:04d}", 10, max_active=8, daily_seconds=10_000)
        ledger.status(agent)
        ledger.settle(res["reservation_id"], 5)
        return ledger.status(agent)

    hammer(work, range(N))
    total = 0
    for a in range(N // 4):
        events = {e["status"]: e for e in ledger.status(f"agent_{a:03d}")["events"]}
        assert set(events) == {"SETTLED"}
        total += events["SETTLED"]["count"]
    assert total == N
