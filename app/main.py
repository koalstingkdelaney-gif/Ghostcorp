"""GhostCorp Web Agency API (FastAPI).

Outbound communications are disabled at this layer too: there is no send
endpoint that can fire. Proposals are drafts for the existing gated
pipelines. Calling/SMS endpoints exist only to return the disabled state.
"""
import os
import re
from fastapi import FastAPI, HTTPException, Header, Depends, Cookie, Request, Query
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from urllib.parse import parse_qs
from pydantic import BaseModel, Field

from . import __version__
from .audit_site import audit_website
from .comms import CommsDisabled, DisabledCommsProvider
from .config import load_settings
from .discovery import DiscoveryRecordError, ingest_results, fetch_openstreetmap_businesses
from .governor import SpendGovernor
from .jobs import run_pending
from .proposals import PACKAGES, build_proposal
from .scoring import score_lead
from .store import Store
from .supabase_store import SupabaseAgencyStore
from .customer_feedback import CustomerFeedback, FeedbackError
from .product_pipeline import ProductPipeline, ProductPipelineError
from .gumroad import GumroadSales, GumroadError
from .service_workflow import WebsiteServiceWorkflow, ServiceWorkflowError
from . import outreach_sequencer, reply_triage, revenue_metrics
from .approval_queue import DraftConflict, DraftInvalid, DraftNotFound
from . import deal_pipeline, gmail_bridge, revenue_pipeline
from .revenue_pipeline import PipelineStateConflict, PipelineStateUnavailable, StoreApprovalQueue
from .revenue_store import RevenueStoreError, SqliteRevenueStore, SupabaseRevenueStore
from . import revenue_reporting

settings = load_settings()
if settings.agency_store_backend.strip().lower() == "supabase":
    store = SupabaseAgencyStore(
        url=settings.supabase_url,
        service_role_key=settings.supabase_service_role_key,
    )
elif settings.agency_store_backend.strip().lower() == "sqlite":
    store = Store(settings.db_path)
else:
    raise RuntimeError("AGENCY_STORE_BACKEND must be sqlite or supabase")
customer_feedback = CustomerFeedback(settings.db_path)
product_pipeline = ProductPipeline(settings.db_path)
gumroad_sales = GumroadSales(settings.db_path)
service_workflow = WebsiteServiceWorkflow(settings.db_path)


def _build_revenue_store(cfg):
    """REVENUE_STORE_BACKEND=supabase uses Supabase only when both the URL and
    the service-role key are configured; otherwise local SQLite at db_path."""
    backend = (cfg.revenue_store_backend or "sqlite").strip().lower()
    if backend not in ("sqlite", "supabase"):
        raise RuntimeError("REVENUE_STORE_BACKEND must be sqlite or supabase")
    if backend == "supabase" and cfg.supabase_url and cfg.supabase_service_role_key:
        return SupabaseRevenueStore(url=cfg.supabase_url,
                                    service_role_key=cfg.supabase_service_role_key), "supabase"
    return SqliteRevenueStore(cfg.db_path), "sqlite"


revenue_store, revenue_store_backend = _build_revenue_store(settings)
pipeline_state, pipeline_state_backend = revenue_pipeline.build_pipeline_state(
    settings, revenue_store, revenue_store_backend)
# Drafts persist as gc_agency_touches rows through revenue_store; the lead
# store is looked up at call time so tests and reconfiguration see main.store.
approval_queue = StoreApprovalQueue(revenue_store, pipeline_state, lambda: store,
                                    postal_address=lambda: settings.sender_postal_address)
governor = SpendGovernor(settings.spend_cap_usd)
comms = DisabledCommsProvider(settings.calling_enabled, settings.sms_enabled)

# One owner-admin gate protects private business records and mutations.
# The secret is supplied only by the deployment environment, never Git.
import secrets as _secrets

FEDERATION_ADMIN_TOKEN = os.environ.get("FEDERATION_ADMIN_TOKEN", "")


from . import owner_auth


def _owner_identity(request: Request, x_federation_admin: str, session_cookie: str,
                    x_csrf_token: str) -> dict:
    """Authenticate an owner request and say how.

    Returns ``{"method": "owner_session", "subject": <GitHub login>}`` for a
    verified GitHub owner session (with same-origin + CSRF on mutations), or
    ``{"method": "admin_token", "subject": ""}`` for the deployment-only
    machine token. A verified session wins when both are present, so the
    audit names the verified owner."""
    session = owner_auth.read_session(session_cookie)
    session_error = None
    if session and request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin", "").rstrip("/")
        if not origin or not _secrets.compare_digest(origin, owner_auth.site_origin()):
            session_error = "same-origin request required"
        elif not _secrets.compare_digest(x_csrf_token, str(session["csrf"])):
            session_error = "CSRF validation failed"
    if session and session_error is None:
        return {"method": "owner_session", "subject": str(session["sub"])}

    # Machine/admin API clients may use the deployment-only bearer-like header.
    if FEDERATION_ADMIN_TOKEN and _secrets.compare_digest(
        x_federation_admin, FEDERATION_ADMIN_TOKEN
    ):
        return {"method": "admin_token", "subject": ""}

    # Browser owner sessions are accepted only after GitHub OAuth identity
    # verification and require CSRF + exact same-origin checks on mutations.
    if not session:
        if not FEDERATION_ADMIN_TOKEN:
            raise HTTPException(503, "owner admin access is locked: sign-in is not configured")
        raise HTTPException(403, "owner admin authorization required")
    raise HTTPException(403, session_error)


def owner_identity(
    request: Request,
    x_federation_admin: str = Header(default=""),
    ghostcorp_owner_session: str = Cookie(default="", alias=owner_auth.SESSION_COOKIE),
    x_csrf_token: str = Header(default=""),
) -> dict:
    return _owner_identity(request, x_federation_admin, ghostcorp_owner_session, x_csrf_token)


def require_federation_admin(
    request: Request,
    x_federation_admin: str = Header(default=""),
    ghostcorp_owner_session: str = Cookie(default="", alias=owner_auth.SESSION_COOKIE),
    x_csrf_token: str = Header(default=""),
):
    _owner_identity(request, x_federation_admin, ghostcorp_owner_session, x_csrf_token)
    return True


_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def recorded_actor(identity: dict, given_name: str, field: str) -> str:
    """The name to record for a decision. A verified owner session records its
    GitHub login; the machine token records ``admin-token:<given name>`` so the
    audit shows the name was typed, not verified."""
    if identity.get("method") == "owner_session":
        return "github:" + identity["subject"]
    name = (given_name or "").strip()
    if not name:
        raise HTTPException(422, f"{field} is required when using the admin token")
    if _CONTROL_CHARS.search(name):
        raise HTTPException(422, f"{field} must not contain control characters")
    return "admin-token:" + name


app = FastAPI(title="GhostCorp Web Agency", version=__version__)


@app.exception_handler(PipelineStateConflict)
async def _pipeline_state_conflict(request: Request, exc: PipelineStateConflict):
    # The database refused a pipeline-state write (write-once trigger, CHECK).
    return JSONResponse({"detail": str(exc)}, status_code=409,
                        headers={"Cache-Control": "no-store"})


@app.exception_handler(PipelineStateUnavailable)
async def _pipeline_state_unavailable(request: Request, exc: PipelineStateUnavailable):
    # Fail closed: the durable pipeline-state store is missing or unreachable.
    return JSONResponse({"detail": str(exc)}, status_code=503,
                        headers={"Cache-Control": "no-store"})


app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.environ.get("GHOSTCORP_SITE_ORIGIN", "https://ghostcorpnet.com").rstrip("/")],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)


@app.middleware("http")
async def prevent_world_response_storage(request: Request, call_next):
    # World data includes private agent activity. Apply to errors too, and do not
    # rely on authentication headers or cookies to make shared caches safe.
    response = await call_next(request)
    if request.url.path == "/api/world" or request.url.path.startswith("/api/world/"):
        response.headers["Cache-Control"] = "no-store"
    elif (request.url.path == "/api/system-hub"
            or request.url.path.startswith("/api/system-hub/")):
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        response.headers["Vary"] = "Cookie"
    return response


@app.get("/auth/status")
def owner_auth_status():
    return {"configured": owner_auth.configured(), "provider": "github_oauth",
            "session_hours": 8, "mode": "OWNER_ALLOWLIST_REQUIRED"}


@app.get("/auth/github/start")
def owner_github_start():
    try:
        url, state_cookie = owner_auth.issue_state()
    except owner_auth.OwnerAuthUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(owner_auth.STATE_COOKIE,
                        state_cookie, max_age=600, httponly=True, secure=True,
                        samesite="lax", path="/")
    return response


@app.get("/auth/github/callback")
def owner_github_callback(code: str = "", state: str = "",
                          ghostcorp_oauth_state: str = Cookie(default="")):
    try:
        session, csrf = owner_auth.complete_login(code, state, ghostcorp_oauth_state)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except owner_auth.OwnerAuthUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, "GitHub sign-in could not be completed") from exc
    response = RedirectResponse(owner_auth.site_origin() + "/vr/", status_code=303)
    response.delete_cookie("ghostcorp_oauth_state", path="/")
    response.set_cookie(owner_auth.SESSION_COOKIE, session, max_age=8 * 60 * 60,
                        httponly=True, secure=True, samesite="lax", path="/")
    response.set_cookie(owner_auth.CSRF_COOKIE, csrf, max_age=8 * 60 * 60,
                        httponly=False, secure=True, samesite="lax", path="/")
    return response


@app.get("/auth/me")
def owner_auth_me(ghostcorp_owner_session: str = Cookie(default="", alias=owner_auth.SESSION_COOKIE)):
    session = owner_auth.read_session(ghostcorp_owner_session)
    if not session:
        return {"authenticated": False}
    return {"authenticated": True, "owner": session["sub"], "csrf_token": session["csrf"],
            "expires_at": session["exp"]}


@app.post("/auth/logout")
def owner_auth_logout(request: Request,
                      ghostcorp_owner_session: str = Cookie(default="", alias=owner_auth.SESSION_COOKIE),
                      x_csrf_token: str = Header(default="")):
    session = owner_auth.read_session(ghostcorp_owner_session)
    if session:
        origin = request.headers.get("origin", "").rstrip("/")
        if not origin or not _secrets.compare_digest(origin, owner_auth.site_origin()):
            raise HTTPException(403, "same-origin request required")
        if not _secrets.compare_digest(x_csrf_token, str(session["csrf"])):
            raise HTTPException(403, "CSRF validation failed")
    owner_auth.revoke_session(ghostcorp_owner_session)
    response = RedirectResponse(owner_auth.site_origin() + "/", status_code=303)
    response.delete_cookie(owner_auth.SESSION_COOKIE, path="/")
    response.delete_cookie(owner_auth.CSRF_COOKIE, path="/")
    return response


def guard_mutation():
    if settings.paused:
        raise HTTPException(503, "agency is paused by the global kill switch (AGENCY_PAUSED)")


class LeadIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(default="", max_length=320)
    city: str = Field(default="", max_length=120)
    vertical: str = Field(default="", max_length=120)
    service: str = Field(default="", max_length=120)
    source_url: str = Field(default="", max_length=2048)
    source: str = Field(default="api", max_length=120)
    public_phone: str = Field(default="", max_length=60)
    contact_url: str = Field(default="", max_length=2048)
    contact_permission: str = Field(default="not_recorded", pattern=r"^(not_recorded|explicit_opt_in|opted_out)$")


class DiscoveryImportIn(BaseModel):
    provider: str = Field(min_length=1, max_length=80)
    results: list[dict] = Field(max_length=100)


class OpenStreetMapDiscoveryIn(BaseModel):
    city: str = Field(min_length=2, max_length=80)
    state: str = Field(default="Indiana", min_length=2, max_length=80)
    limit: int = Field(default=50, ge=1, le=50)


class LeadQualificationIn(BaseModel):
    service: str = Field(pattern=r"^(AI Website|AI Front Desk|Property Video Walkthroughs)$")


class PublicProblemSubmissionIn(BaseModel):
    problem: str = Field(min_length=20, max_length=2000)
    context: str = Field(default="", max_length=1500)
    email: str = Field(default="", max_length=254)
    contact_permission: bool = False
    website: str = Field(default="", max_length=120)


class ProblemSubmissionReviewIn(BaseModel):
    status: str = Field(pattern=r"^(REVIEWED|ROADMAP|CLOSED)$")


class CustomerResearchTaskIn(BaseModel):
    division_slug: str = Field(min_length=3, max_length=40)


class ProductDraftIn(BaseModel):
    source_submission_id: int = Field(default=0, ge=0)
    title: str = Field(min_length=4, max_length=120)
    problem: str = Field(min_length=20, max_length=2000)
    audience: str = Field(min_length=5, max_length=300)
    solution: str = Field(min_length=20, max_length=2000)
    description: str = Field(min_length=40, max_length=5000)
    format: str = Field(min_length=2, max_length=20)
    proposed_price_cents: int = Field(default=0, ge=0, le=1000000)


class ProductValidationIn(BaseModel):
    checks: list[dict] = Field(min_length=3, max_length=20)
    evidence_summary: str = Field(min_length=20, max_length=1500)


class ProductDecisionIn(BaseModel):
    decision: str = Field(pattern=r"^(APPROVED_FOR_LISTING|REJECTED)$")


class WebsiteServiceRequestIn(BaseModel):
    business_name: str = Field(min_length=2, max_length=100)
    website_url: str = Field(min_length=10, max_length=2048)
    contact_email: str = Field(min_length=5, max_length=254)
    package: str = Field(min_length=3, max_length=80)
    contact_permission: bool = False
    company_fax: str = Field(default="", max_length=120)
    region_code: str | None = Field(default=None, min_length=2, max_length=2)


class ServiceCustomerDecisionIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    decision: str = Field(pattern=r"^(ACCEPTED|DECLINED)$")


class ServiceApprovalPreviewIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class ServiceDeliveryIn(BaseModel):
    status: str = Field(pattern=r"^(IN_PROGRESS|DELIVERED)$")
    payment_sale_id: str = Field(min_length=1, max_length=180)
    notes: str = Field(default="", max_length=2000)
    deliverable_url: str = Field(default="", max_length=2048)


@app.post("/api/public/problem-submissions")
def submit_customer_problem(payload: PublicProblemSubmissionIn, request: Request):
    """Accept a product-problem suggestion without exposing private business records."""
    guard_mutation()
    if payload.website.strip():  # Honeypot: silently accept automated spam.
        return {"accepted": True}
    client_ip = request.client.host if request.client else "unknown"
    rate_secret = os.environ.get("PUBLIC_FEEDBACK_RATE_SECRET", "")
    if not rate_secret or len(rate_secret) < 32:
        raise HTTPException(503, "public feedback intake is not configured")
    try:
        fingerprint = customer_feedback.fingerprint(client_ip, rate_secret)
        customer_feedback.submit(payload.problem, payload.context, payload.email,
                                 payload.contact_permission, fingerprint)
        store.log("public", "customer_problem_received", "new submission")
        return {"accepted": True,
                "message": "Thank you. Your problem suggestion has been received for review."}
    except FeedbackError as exc:
        message = str(exc)
        if "rate-limit secret" in message:
            raise HTTPException(503, message) from exc
        raise HTTPException(422, message) from exc


@app.get("/api/customer/problem-submissions",
         dependencies=[Depends(require_federation_admin)])
def list_customer_problem_submissions(status: str = "NEW", limit: int = 100):
    try:
        return {"items": customer_feedback.list(status, limit)}
    except FeedbackError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/customer/problem-submissions/{submission_id}/review",
          dependencies=[Depends(require_federation_admin)])
def review_customer_problem_submission(submission_id: int,
                                        payload: ProblemSubmissionReviewIn):
    guard_mutation()
    try:
        result = customer_feedback.update_status(submission_id, payload.status)
        store.log("federation_admin", "customer_problem_review",
                  str(submission_id) + ":" + payload.status)
        return result
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except FeedbackError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/customer/problem-submissions/{submission_id}/research",
          dependencies=[Depends(require_federation_admin)])
def queue_customer_problem_research(submission_id: int, payload: CustomerResearchTaskIn):
    """Turn an owner-selected customer problem into a bounded researcher task."""
    guard_mutation()
    submission = customer_feedback.get(submission_id)
    if not submission:
        raise HTTPException(404, "submission not found")
    if submission["status"] not in {"ROADMAP", "REVIEWED"}:
        raise HTTPException(409, "review the submission before creating a research task")
    division = federation.conn.execute(
        "SELECT slug FROM divisions WHERE slug=?", (payload.division_slug,)
    ).fetchone()
    if not division:
        raise HTTPException(404, "research division not found")
    # Contact email is deliberately excluded from the agent task.
    prompt = (
        "Prepare a customer-problem validation brief using only the supplied "
        "description and general knowledge. Do not claim to have browsed or "
        "verified competitors. Separate observed facts from hypotheses. Include: "
        "customer segments to interview, jobs-to-be-done, current workaround "
        "hypotheses, competing solution categories to investigate, 8 neutral "
        "interview questions, a low-cost validation experiment, possible product "
        "approaches, risks, and what evidence would disprove the idea. Do not "
        "contact anyone or make purchases.\n\nPROBLEM:\n" + submission["problem"] +
        "\n\nCONTEXT:\n" + submission["context"]
    )
    outcome = agent_runtime.enqueue(
        "customer-problem-" + str(submission_id) + "-research-v1",
        payload.division_slug, "researcher", "research_summary",
        {"privacy_class": "internal", "prompt": prompt, "max_output_tokens": 900,
         "source_submission_id": submission_id, "tools_enabled": False}
    )
    store.log("federation_admin", "customer_research_queued",
              str(submission_id) + ":" + outcome)
    return {"outcome": outcome, "mode": "QUEUED_FOR_RESEARCHER",
            "source_submission_id": submission_id,
            "contact_data_shared": False,
            "research_limit": "No live web search or external contact is performed by this task."}


@app.post("/api/products/drafts",
          dependencies=[Depends(require_federation_admin)])
def create_product_draft(payload: ProductDraftIn):
    guard_mutation()
    data = payload.model_dump()
    source_id = data["source_submission_id"]
    if source_id:
        source = customer_feedback.get(source_id)
        if not source or source["status"] not in {"ROADMAP", "REVIEWED"}:
            raise HTTPException(409, "source customer problem must be reviewed first")
    try:
        result = product_pipeline.create(data)
        store.log("federation_admin", "product_draft_created", str(result["id"]))
        return result
    except ProductPipelineError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/products/drafts",
         dependencies=[Depends(require_federation_admin)])
def list_product_drafts(status: str = "ALL", limit: int = 100):
    try:
        return {"items": product_pipeline.list(status, limit)}
    except ProductPipelineError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/products/drafts/{product_id}/validation",
          dependencies=[Depends(require_federation_admin)])
def record_product_validation(product_id: int, payload: ProductValidationIn):
    guard_mutation()
    try:
        result = product_pipeline.record_validation(
            product_id, payload.checks, payload.evidence_summary)
        store.log("federation_admin", "product_validation_recorded", str(product_id))
        return result
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ProductPipelineError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/products/drafts/{product_id}/decision",
          dependencies=[Depends(require_federation_admin)])
def decide_product_draft(product_id: int, payload: ProductDecisionIn):
    guard_mutation()
    try:
        result = product_pipeline.decide(product_id, payload.decision)
        store.log("federation_admin", "product_owner_decision",
                  str(product_id) + ":" + payload.decision)
        return {"product": result, "published": False,
                "note": "Approval only prepares a listing. It does not publish to Gumroad."}
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ProductPipelineError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/webhooks/gumroad/{ping_secret}")
async def gumroad_ping(ping_secret: str, request: Request):
    """Verify Gumroad Ping events against the authenticated Gumroad sales API."""
    _, configured_secret, _ = gumroad_sales.config()
    if not configured_secret or len(configured_secret) < 32:
        raise HTTPException(503, "Gumroad Ping secret is not configured")
    if not _secrets.compare_digest(ping_secret, configured_secret):
        raise HTTPException(404, "not found")
    raw = await request.body()
    if len(raw) > 16384:
        raise HTTPException(413, "Ping payload too large")
    try:
        parsed = parse_qs(raw.decode("utf-8"), keep_blank_values=True, max_num_fields=80)
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(400, "invalid form payload") from exc
    ping = {key: values[0] for key, values in parsed.items() if values}
    try:
        result = gumroad_sales.verify_and_record(ping)
        if result["outcome"] == "ignored_unsupported_event":
            return Response(status_code=202)
        store.log("gumroad", "verified_sale_event", result["status"] + ":" + result["sale_id"])
        return {"received": True, **result}
    except GumroadError as exc:
        status = 503 if not gumroad_sales.configured() else 409
        raise HTTPException(status, str(exc)) from exc


@app.get("/api/gumroad/sales",
         dependencies=[Depends(require_federation_admin)])
def gumroad_verified_sales(limit: int = 100):
    return {"configured": gumroad_sales.configured(),
            "items": gumroad_sales.list(limit),
            "amount_units": "GUMROAD_API_RAW_UNCONVERTED",
            "note": "Only provider-verified sales are shown; amounts are preserved raw until the provider's currency-unit contract is confirmed."}


@app.post("/api/public/website-audit-requests")
def create_website_audit_request(payload: WebsiteServiceRequestIn, request: Request):
    guard_mutation()
    if payload.company_fax.strip():
        return {"accepted": True}
    if not payload.contact_permission:
        raise HTTPException(422, "explicit permission to contact you about this request is required")
    rate_secret = os.environ.get("PUBLIC_FEEDBACK_RATE_SECRET", "")
    if not rate_secret or len(rate_secret) < 32:
        raise HTTPException(503, "website audit request intake is not configured")
    client_ip = request.client.host if request.client else "unknown"
    try:
        fingerprint = service_workflow.fingerprint(client_ip, rate_secret)
        item = service_workflow.create_request(
            payload.business_name, payload.website_url, payload.contact_email,
            payload.package, fingerprint, set(PACKAGES.keys()),
            region_code=payload.region_code, contact_permission=payload.contact_permission)
        store.log("public", "website_audit_request_received", str(item["id"]))
        return {"accepted": True, "request_id": item["id"],
                "message": "Your request has been received. We will review it before any contact or work."}
    except ServiceWorkflowError as exc:
        raise HTTPException(422, str(exc)) from exc


# Read-only guidance for the existing service workflow; no sales are automated.
from .sales_assistant import build_sales_assistant_router
app.include_router(build_sales_assistant_router(lambda: service_workflow, require_federation_admin))

# Inbound (opted-in) audit requests: speed-to-lead drafts and deals; sends nothing.
from .inbound_pipeline import OPEN_DEAL_LOCK, InboundLedger, build_inbound_router
inbound_ledger = InboundLedger(settings.db_path)
app.include_router(build_inbound_router(
    get_workflow=lambda: service_workflow, get_agency_store=lambda: store,
    get_revenue_store=lambda: revenue_store, get_ledger=lambda: inbound_ledger,
    get_settings=lambda: settings, owner_gate=require_federation_admin,
    guard_mutation=lambda: guard_mutation()))


@app.get("/api/service/requests",
         dependencies=[Depends(require_federation_admin)])
def list_website_service_requests(limit: int = 100):
    return {"items": service_workflow.list(limit)}


@app.get("/api/service/intake", dependencies=[Depends(require_federation_admin)])
def website_service_intake(response: Response, limit: int = Query(50, ge=1, le=100),
                           offset: int = Query(0, ge=0),
                           region_code: str | None = Query(None, min_length=2, max_length=2)):
    try:
        response.headers["Cache-Control"] = "no-store"
        return service_workflow.intake_overview(limit, offset, region_code)
    except ServiceWorkflowError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/service/requests/{request_id}/audit",
          dependencies=[Depends(require_federation_admin)])
def audit_website_service_request(request_id: int):
    guard_mutation()
    item = service_workflow.get(request_id)
    if not item:
        raise HTTPException(404, "service request not found")
    try:
        audit = audit_website(item["website_url"])
        result = service_workflow.record_audit(request_id, audit)
        store.log("federation_admin", "website_service_audited", str(request_id))
        return result
    except ServiceWorkflowError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/service/requests/{request_id}/proposal",
          dependencies=[Depends(require_federation_admin)])
def draft_website_service_proposal(request_id: int):
    guard_mutation()
    item = service_workflow.get(request_id)
    if not item:
        raise HTTPException(404, "service request not found")
    try:
        proposal = build_proposal({"name": item["business_name"], "service": item["package"]},
                                  item["audit"])
        result = service_workflow.record_proposal(request_id, proposal)
        store.log("federation_admin", "website_service_proposal_drafted", str(request_id))
        return result
    except ServiceWorkflowError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/service/requests/{request_id}/approval-link",
          dependencies=[Depends(require_federation_admin)])
def issue_website_service_approval(request_id: int):
    guard_mutation()
    try:
        item, token = service_workflow.issue_customer_approval(request_id)
        approval_url = owner_auth.site_origin() + "/service-approval.html#token=" + token
        store.log("federation_admin", "website_service_approval_link_issued", str(request_id))
        return {"request_id": request_id, "approval_url": approval_url,
                "token": token, "expires_at": item["token_expires_at"],
                "delivery": "NOT_SENT_OWNER_MUST_SHARE_LINK",
                "payment": "CUSTOMER_CHECKOUT_AND_VERIFIED_GUMROAD_SALE_REQUIRED"}
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ServiceWorkflowError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/public/service-approval-preview")
def get_website_service_approval(payload: ServiceApprovalPreviewIn):
    try:
        return service_workflow.get_public_approval(payload.token)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/public/service-approvals")
def decide_website_service_approval(payload: ServiceCustomerDecisionIn):
    try:
        return service_workflow.customer_decide(payload.token, payload.decision)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ServiceWorkflowError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/service/requests/{request_id}/delivery",
          dependencies=[Depends(require_federation_admin)])
def update_website_service_delivery(request_id: int, payload: ServiceDeliveryIn):
    guard_mutation()
    item = service_workflow.get(request_id)
    if not item:
        raise HTTPException(404, "service request not found")
    raw_map = os.environ.get("GUMROAD_SERVICE_PACKAGE_MAP", "")
    package_map = {}
    for entry in raw_map.split(";"):
        if "=" in entry:
            key, value = entry.split("=", 1)
            parts = [part.strip() for part in value.split(":")]
            if len(parts) == 3:
                package_map[key.strip()] = {
                    "permalink": parts[0], "amount_raw": parts[1],
                    "currency": parts[2].upper(),
                }
    expected = package_map.get(item["package"])
    if not expected or not expected["amount_raw"] or not expected["currency"]:
        raise HTTPException(503, "verified Gumroad product, exact provider amount and currency mapping are not configured for this service package")
    sale = gumroad_sales.conn.execute(
        "SELECT sale_id,product_permalink,status,amount_raw,currency FROM gumroad_verified_sales WHERE sale_id=?",
        (payload.payment_sale_id,),
    ).fetchone()
    if (not sale or sale["status"] != "PAID_VERIFIED"
            or sale["product_permalink"] != expected["permalink"]
            or sale["amount_raw"] != expected["amount_raw"]
            or sale["currency"] != expected["currency"]):
        raise HTTPException(409, "matching provider-verified Gumroad product, amount and currency are required before delivery")
    try:
        result = service_workflow.update_delivery(
            request_id, payload.status, payload.notes, payload.deliverable_url,
            payload.payment_sale_id)
        store.log("federation_admin", "website_service_delivery_updated",
                  str(request_id) + ":" + payload.status)
        return result
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ServiceWorkflowError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/health")
def health():
    return {"ok": True, "version": __version__, "paused": settings.paused}


@app.get("/ready")
def ready():
    return {
        "ok": True,
        "spend_cap_usd": governor.cap_usd,
        "spent_usd": governor.spent_usd,
        "payments_mode": settings.payments_mode,
        "calling_enabled": settings.calling_enabled,
        "sms_enabled": settings.sms_enabled,
        "summary": store.summary(),
    }


@app.get("/api/packages")
def packages():
    return PACKAGES


@app.post("/api/leads", dependencies=[Depends(require_federation_admin)])
def add_lead(lead: LeadIn):
    guard_mutation()
    data = lead.model_dump()
    score, reasons = score_lead(data)
    data["score"], data["score_reasons"] = score, reasons
    outcome = store.add_lead(data)
    store.log("api", "lead_add", f"{data['email']}: {outcome}")
    return {"outcome": outcome, "score": score, "reasons": reasons}


@app.post("/api/discovery/import", dependencies=[Depends(require_federation_admin)])
def import_discovery_results(payload: DiscoveryImportIn):
    """Import structured results from an approved provider adapter."""
    guard_mutation()
    try:
        return ingest_results(store, payload.results, payload.provider)
    except DiscoveryRecordError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/discovery/openstreetmap", dependencies=[Depends(require_federation_admin)])
def discover_openstreetmap_businesses(payload: OpenStreetMapDiscoveryIn):
    """Discover a small, owner-requested public business list from OpenStreetMap."""
    guard_mutation()
    try:
        result = fetch_openstreetmap_businesses(payload.city, payload.state, payload.limit)
        imported = ingest_results(store, result["results"], result["provider"])
        store.log("federation_admin", "openstreetmap_discovery",
                  f"city={payload.city}; imported={imported['counts']}")
        return {
            "provider": result["provider"],
            "city": result["city"],
            "state": result["state"],
            "osm_base": result["osm_base"],
            "attribution": result["attribution"],
            "import": imported,
            "contact_permission": "not_recorded",
            "outbound_contact": "disabled",
        }
    except DiscoveryRecordError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/leads", dependencies=[Depends(require_federation_admin)])
def list_leads(limit: int = 200):
    return store.leads(max(1, min(limit, 5000)))


@app.post("/api/leads/{lead_id}/qualify", dependencies=[Depends(require_federation_admin)])
def qualify_lead(lead_id: int, payload: LeadQualificationIn):
    guard_mutation()
    lead = store.lead(lead_id)
    if not lead:
        raise HTTPException(404, "lead not found")
    score, reasons = score_lead({**lead, "service": payload.service})
    store.qualify_lead(lead_id, payload.service, score, reasons)
    store.log("federation_admin", "lead_qualified",
              f"lead_id={lead_id}; service={payload.service}")
    return {"lead_id": lead_id, "service": payload.service,
            "score": score, "reasons": reasons, "status": "qualified",
            "outbound_contact": "disabled"}


@app.post("/api/leads/{lead_id}/audit", dependencies=[Depends(require_federation_admin)])
def audit_lead(lead_id: int):
    guard_mutation()
    lead = store.lead(lead_id)
    if not lead:
        raise HTTPException(404, "lead not found")
    audit = audit_website(lead["source_url"])
    store.set_audit(lead_id, audit)
    return audit


@app.post("/api/leads/{lead_id}/proposal", dependencies=[Depends(require_federation_admin)])
def draft_proposal(lead_id: int):
    guard_mutation()
    lead = store.lead(lead_id)
    if not lead:
        raise HTTPException(404, "lead not found")
    import json
    audit = json.loads(lead["audit"] or "{}") or None
    prop = build_proposal(lead, audit)
    pid = store.add_proposal(lead_id, prop["package"], prop["total_upfront_usd"],
                             prop["monthly_usd"], prop["body"])
    return {"proposal_id": pid, **prop}


class OutreachSenderIn(BaseModel):
    business_name: str = Field(min_length=1, max_length=120)
    postal_address: str = Field(min_length=1, max_length=300)
    from_name: str = Field(default="", max_length=120)
    website: str = Field(default="", max_length=300)


class OutreachPlanIn(BaseModel):
    # Omit sender to use GHOSTCORP_SENDER_BUSINESS_NAME / _POSTAL_ADDRESS.
    sender: OutreachSenderIn | None = None
    touches: list[dict] = Field(default_factory=list, max_length=20000)
    replies: list[dict] = Field(default_factory=list, max_length=20000)
    domain_suppressions: list[str] = Field(default_factory=list, max_length=5000)
    known_bounces: list[str] = Field(default_factory=list, max_length=20000)
    # Omit to use GHOSTCORP_OUTREACH_DAILY_CAP; never above the configured cap.
    daily_cap: int | None = Field(default=None, ge=1, le=200)
    now: str | None = Field(default=None, max_length=40)


class ReplyTriageIn(BaseModel):
    lead_email: str = Field(default="", max_length=320)
    subject: str = Field(default="", max_length=1000)
    body: str = Field(default="", max_length=50000)
    from_addr: str = Field(default="", max_length=320)
    headers: dict[str, str] = Field(default_factory=dict)
    apply: bool = False


class ProjectionIn(BaseModel):
    sends_per_week: int = Field(ge=0, le=100000)
    reply_rate: float = Field(ge=0, le=1)
    reply_to_demo: float = Field(ge=0, le=1)
    demo_to_win: float = Field(ge=0, le=1)
    upfront: int = Field(default=PACKAGES["AI Front Desk"]["upfront_usd"], ge=0)
    monthly: int = Field(default=PACKAGES["AI Front Desk"]["monthly_usd"], ge=0)


SENDER_REQUIRED = ("sender postal address is required (CAN-SPAM footer): pass sender in the "
                   "request body or set GHOSTCORP_SENDER_BUSINESS_NAME and "
                   "GHOSTCORP_SENDER_POSTAL_ADDRESS")


def _resolve_sender(payload: "OutreachPlanIn") -> dict:
    if payload.sender is not None:
        return payload.sender.model_dump()
    configured = revenue_pipeline.configured_sender(settings)
    if configured is None:
        raise HTTPException(422, SENDER_REQUIRED)
    return configured


def _planning_day(now: str | None):
    """The business-local (America/Indiana/Indianapolis) date to plan for:
    today when ``now`` is omitted. A malformed ``now`` is a 422, not a 500."""
    try:
        return outreach_sequencer.local_today(now or None)
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, "now must be an ISO date (YYYY-MM-DD) or ISO datetime") from exc


def _effective_cap(requested: int | None) -> int:
    cap = settings.outreach_daily_cap
    return cap if requested is None else min(int(requested), cap)


@app.post("/api/outreach/plan", dependencies=[Depends(require_federation_admin)])
def outreach_plan(payload: OutreachPlanIn):
    """Plan today's outreach touches as drafts awaiting owner approval.

    A preview: nothing is sent and nothing is stored. The revenue store's
    touch and reply history is added to whatever the caller passes.
    """
    sender = _resolve_sender(payload)
    today = _planning_day(payload.now)
    blocked = approval_queue.blocked_lead_ids()
    leads = [ld for ld in store.leads(5000) if ld.get("id") not in blocked]
    suppressions = outreach_sequencer.suppressions_from_store(store, leads)
    suppressions["domains"] = {d.strip().lower() for d in payload.domain_suppressions if d.strip()}
    try:
        drafts = outreach_sequencer.plan_due_touches(
            leads, list(payload.touches) + approval_queue.touch_history(),
            list(payload.replies) + approval_queue.replies_for_planner(), suppressions,
            today, _effective_cap(payload.daily_cap), sender=sender,
            known_bounces=payload.known_bounces,
            holidays=outreach_sequencer.planning_holidays(today))
    except outreach_sequencer.ComplianceError as exc:
        raise HTTPException(422, str(exc)) from exc
    store.log("federation_admin", "outreach_planned", f"drafts={len(drafts)}")
    return {"drafts": drafts, "count": len(drafts),
            "status": "awaiting_owner_approval", "outbound_contact": "disabled"}


@app.post("/api/replies/triage", dependencies=[Depends(require_federation_admin)])
def triage_reply(payload: ReplyTriageIn):
    """Classify one inbound reply; with apply=true, record opt-outs and bounces."""
    result = reply_triage.classify_reply(payload.subject, payload.body,
                                         payload.from_addr, payload.headers or None)
    applied = None
    recorded = None
    if payload.apply:
        guard_mutation()
        if not payload.lead_email:
            raise HTTPException(422, "lead_email is required when apply is true")
        applied = reply_triage.apply_triage(store, payload.lead_email, result,
                                            today=outreach_sequencer.local_today())
        # Also record the reply in the revenue store when the lead is known:
        # that stops the lead's active sequence, so the planner stops too.
        lead = store.lead_by_email(payload.lead_email)
        if lead:
            snippet = reply_triage.strip_quoted(payload.body or "").strip()[:revenue_pipeline.SNIPPET_CHARS]
            try:
                reply_id = revenue_store.record_reply(
                    int(lead["id"]), payload.from_addr or payload.lead_email,
                    payload.subject, snippet, result["label"], result.get("confidence"))
            except RevenueStoreError as exc:
                raise HTTPException(422, str(exc)) from exc
            recorded = {"lead_id": int(lead["id"]), "reply_id": reply_id,
                        "planner_stops": True}
        else:
            recorded = {"lead_id": None, "reply_id": None,
                        "note": "no lead has this email; the reply was not recorded"}
    return {"triage": result, "applied": applied, "recorded_reply": recorded,
            "outbound_contact": "disabled"}


@app.post("/api/revenue/projection", dependencies=[Depends(require_federation_admin)])
def revenue_projection(payload: ProjectionIn):
    try:
        return revenue_metrics.projection(**payload.model_dump())
    except revenue_metrics.MetricsError as exc:
        raise HTTPException(422, str(exc)) from exc


class QueueApproveIn(BaseModel):
    # Ignored for a verified owner session (its GitHub login is recorded);
    # required with the admin token and recorded as "admin-token:<name>".
    approved_by: str = Field(default="", max_length=120)
    # The content hash shown on the review page; approval is refused if the
    # stored draft no longer matches it.
    expected_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class QueueRejectIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


def _queue_error(exc: Exception) -> HTTPException:
    if isinstance(exc, DraftNotFound):
        return HTTPException(404, str(exc))
    if isinstance(exc, DraftConflict):
        return HTTPException(409, str(exc))
    return HTTPException(422, str(exc))


def _paused_error(state: dict) -> HTTPException:
    return HTTPException(423, {
        "message": "Outreach is paused by sending-health flags. Review them, then "
                   "POST /api/outreach/resume to continue.",
        "health_flags": state["health_flags"],
        "window_flags": state.get("window_flags", []),
        "latest_metrics_day": state["latest_metrics_day"],
        "outbound_contact": "disabled",
    })


@app.post("/api/outreach/queue", dependencies=[Depends(require_federation_admin)])
def outreach_queue_plan(payload: OutreachPlanIn, response: Response):
    """Plan today's touches and store them as gc_agency_touches awaiting approval.

    Stored touches, replies and stopped sequences are fed back to the planner,
    so a lead is never queued twice and a rejection or reply stops its
    sequence. Refused with 423 while sending health says pause. Nothing is sent.
    """
    guard_mutation()
    response.headers["Cache-Control"] = "no-store"
    day = _planning_day(payload.now)
    health = revenue_pipeline.pause_state(revenue_store, pipeline_state)
    if health["paused"]:
        raise _paused_error(health)
    sender = _resolve_sender(payload)
    today = day.isoformat()
    cap = _effective_cap(payload.daily_cap)
    already = pipeline_state.queued_on(today)
    remaining = max(0, cap - already)
    blocked = approval_queue.blocked_lead_ids()
    leads = [ld for ld in store.leads(5000) if ld.get("id") not in blocked]
    suppressions = outreach_sequencer.suppressions_from_store(store, leads)
    suppressions["domains"] = {d.strip().lower() for d in payload.domain_suppressions if d.strip()}
    try:
        drafts = outreach_sequencer.plan_due_touches(
            leads, list(payload.touches) + approval_queue.touch_history(),
            list(payload.replies) + approval_queue.replies_for_planner(),
            suppressions, day, remaining, sender=sender,
            known_bounces=payload.known_bounces,
            holidays=outreach_sequencer.planning_holidays(day)) if remaining else []
        result = approval_queue.enqueue_drafts(drafts)
    except (outreach_sequencer.ComplianceError, DraftInvalid) as exc:
        raise HTTPException(422, str(exc)) from exc
    store.log("federation_admin", "outreach_queued",
              f"enqueued={len(result['enqueued'])} skipped={len(result['skipped'])}")
    return {**result, "daily_cap": {"cap": cap, "already_queued_today": already,
                                    "remaining": max(0, remaining - len(result["enqueued"]))},
            "store": revenue_store_backend,
            "status": "awaiting_owner_approval", "outbound_contact": "disabled"}


@app.get("/api/outreach/queue", dependencies=[Depends(require_federation_admin)])
def outreach_queue_list(response: Response):
    response.headers["Cache-Control"] = "no-store"
    pending = approval_queue.list_pending()
    return {"pending": pending, "count": len(pending), "outbound_contact": "disabled"}


@app.post("/api/outreach/queue/{draft_id}/approve")
def outreach_queue_approve(draft_id: int, payload: QueueApproveIn, response: Response,
                           identity: dict = Depends(owner_identity)):
    """Record the owner's approval of the exact content they reviewed.
    Approving never sends."""
    guard_mutation()
    response.headers["Cache-Control"] = "no-store"
    who = recorded_actor(identity, payload.approved_by, "approved_by")
    try:
        approved = approval_queue.approve(draft_id, who, payload.expected_hash)
    except (DraftNotFound, DraftConflict, DraftInvalid) as exc:
        raise _queue_error(exc) from exc
    store.log("federation_admin", "outreach_draft_approved",
              f"queue_id={draft_id}; by={who}; auth={identity['method']}")
    return {"draft": approved, "status": "approved_not_sent", "outbound_contact": "disabled"}


@app.post("/api/outreach/queue/{draft_id}/reject", dependencies=[Depends(require_federation_admin)])
def outreach_queue_reject(draft_id: int, payload: QueueRejectIn, response: Response):
    guard_mutation()
    response.headers["Cache-Control"] = "no-store"
    try:
        rejected = approval_queue.reject(draft_id, payload.reason)
    except (DraftNotFound, DraftConflict, DraftInvalid) as exc:
        raise _queue_error(exc) from exc
    store.log("federation_admin", "outreach_draft_rejected", f"queue_id={draft_id}")
    return {"draft": rejected, "status": "rejected", "outbound_contact": "disabled"}


def _clean_list(values, limit: int = 5000) -> list[str]:
    return [v.strip().lower().lstrip("@") for v in list(values or ())[:limit] if v and v.strip()]


def _send_time_checks(drafts: list[dict], domains=(), known_bounces=()) -> tuple[dict, list[str]]:
    """Suppressions and known bounces for exactly these drafts' recipients.

    Each draft's email and prospect key is looked up in the suppression
    tables directly (not via a capped lead listing); domain suppressions and
    known bounces come from the caller, and any lead with a recorded bounce
    reply counts as a known bounce for its draft's address."""
    suppressions = outreach_sequencer.suppressions_from_store(store, drafts)
    suppressions["domains"] = set(_clean_list(domains))
    bounces = set(_clean_list(known_bounces, 20000))
    bounced_leads = {str(r.get("lead_id")) for r in approval_queue.replies_for_planner()
                     if r.get("kind") == "bounce"}
    for d in drafts:
        if str(d.get("lead_id")) in bounced_leads and d.get("email"):
            bounces.add(str(d["email"]).strip().lower())
    return suppressions, sorted(bounces)


@app.get("/api/outreach/approved", dependencies=[Depends(require_federation_admin)])
def outreach_approved_export(response: Response,
                             domain: list[str] = Query(default=[], max_length=5000),
                             known_bounce: list[str] = Query(default=[], max_length=20000)):
    """Approved drafts for a separate, owner-run sending step. Nothing is sent here.

    Every exported draft is re-checked against the suppression tables, the
    optional ``domain`` and ``known_bounce`` query values, and recorded
    bounce replies; a failing draft is listed with ``sendable_now: false``."""
    response.headers["Cache-Control"] = "no-store"
    items = approval_queue.approved_export(
        checks_for=lambda drafts: _send_time_checks(drafts, domain, known_bounce))
    return {"approved": items, "count": len(items), "outbound_contact": "disabled",
            "note": "Approving does not send. Sending is a separate step you run."}


class GmailDraftPayloadIn(BaseModel):
    from_addr: str = Field(min_length=3, max_length=320)
    domain_suppressions: list[str] = Field(default_factory=list, max_length=5000)
    known_bounces: list[str] = Field(default_factory=list, max_length=20000)


@app.post("/api/outreach/approved/{touch_id}/gmail-draft-payload",
          dependencies=[Depends(require_federation_admin)])
def outreach_gmail_draft_payload(touch_id: int, payload: GmailDraftPayloadIn, response: Response):
    """Build the users.drafts.create payload for one approved touch.

    This route creates nothing in Gmail and sends nothing. The owner's own
    tooling may pass the payload to drafts.create; the owner reviews and sends
    the draft from Gmail. Refused while sending health says pause."""
    guard_mutation()
    response.headers["Cache-Control"] = "no-store"
    health = revenue_pipeline.pause_state(revenue_store, pipeline_state)
    if health["paused"]:
        raise _paused_error(health)
    try:
        draft = approval_queue.approved_draft(touch_id)
    except (DraftNotFound, DraftConflict) as exc:
        raise _queue_error(exc) from exc
    if not draft.get("approval_hash"):
        raise HTTPException(409, "approval hash is not recorded on this host; reject and re-plan")
    deal_problem = approval_queue.open_deal_problem(draft["lead_id"])
    if deal_problem:
        raise HTTPException(409, f"not sendable: {deal_problem}")
    suppressions, bounces = _send_time_checks([draft], payload.domain_suppressions,
                                              payload.known_bounces)
    try:
        built = gmail_bridge.draft_payload_for_touch(
            draft, payload.from_addr, suppressions=suppressions, known_bounces=bounces,
            postal_address=approval_queue.postal_address())
    except outreach_sequencer.NotSendable as exc:
        raise HTTPException(409, f"not sendable: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    store.log("federation_admin", "outreach_gmail_draft_payload_built", f"touch_id={touch_id}")
    return {"touch_id": touch_id, "gmail_endpoint": gmail_bridge.DRAFT_ENDPOINT,
            "payload": built, "to": draft["email"], "subject": draft["subject"],
            "creates_gmail_draft": False, "outbound_contact": "disabled",
            "note": ("Pass this only to Gmail users.drafts.create. Review and send the draft "
                     "yourself in Gmail, then record it with "
                     f"POST /api/outreach/approved/{touch_id}/mark-sent.")}


class MarkSentIn(BaseModel):
    provider_message_id: str = Field(min_length=1, max_length=300)
    thread_id: str = Field(default="", max_length=300, pattern=r"^[A-Za-z0-9_-]*$")


@app.post("/api/outreach/approved/{touch_id}/mark-sent",
          dependencies=[Depends(require_federation_admin)])
def outreach_mark_sent(touch_id: int, payload: MarkSentIn, response: Response):
    """RECORD that you already sent an approved touch from Gmail (its Gmail
    message id and thread id). This route sends nothing. Replies are matched
    only to touches recorded here."""
    guard_mutation()
    response.headers["Cache-Control"] = "no-store"
    try:
        touch = approval_queue.mark_sent(touch_id, payload.provider_message_id, payload.thread_id)
    except (DraftNotFound, DraftConflict, DraftInvalid) as exc:
        raise _queue_error(exc) from exc
    store.log("federation_admin", "outreach_touch_recorded_sent", f"touch_id={touch_id}")
    return {"draft": touch, "status": "recorded_sent", "outbound_contact": "disabled"}


class OutreachResumeIn(BaseModel):
    # Same identity rule as approvals: a verified session records its login.
    resumed_by: str = Field(default="", max_length=120)
    note: str = Field(default="", max_length=500)


@app.post("/api/outreach/resume")
def outreach_resume(payload: OutreachResumeIn, response: Response,
                    identity: dict = Depends(owner_identity)):
    """Clear a sending-health pause after reviewing the flags. Logs who resumed."""
    guard_mutation()
    response.headers["Cache-Control"] = "no-store"
    health = revenue_pipeline.pause_state(revenue_store, pipeline_state)
    who = recorded_actor(identity, payload.resumed_by, "resumed_by")
    if not health["paused"]:
        return {"resumed": False, "was_paused": False, "outbound_contact": "disabled"}
    latest = revenue_store.latest_metrics_day() or {}
    pipeline_state.record_control("resume", who, latest, payload.note)
    store.log("federation_admin", "outreach_sending_resumed",
              f"by={who}; metrics_day={latest.get('day', '')}")
    return {"resumed": True, "was_paused": True, "resumed_by": who,
            "acknowledged_flags": health["health_flags"],
            "acknowledged_window_flags": health["window_flags"], "outbound_contact": "disabled"}


# ---------------------------------------------------------------------------
# Reply ingest, deals, invoices and metrics (owner-only; nothing is sent)
# ---------------------------------------------------------------------------

class RepliesIngestIn(BaseModel):
    messages: list[dict] = Field(default_factory=list, max_length=500)
    owner_address: str = Field(default="", max_length=320)


@app.post("/api/replies/ingest", dependencies=[Depends(require_federation_admin)])
def replies_ingest(payload: RepliesIngestIn, response: Response):
    """Triage Gmail-shaped messages the owner fetched read-only, record each
    matched reply, suppress stop/bounce addresses and return booking reply
    DRAFTS for interested/question replies. Idempotent on Gmail message id."""
    guard_mutation()
    response.headers["Cache-Control"] = "no-store"
    sender_name = settings.sender_business_name
    try:
        result = revenue_pipeline.ingest_replies(
            payload.messages, owner_address=payload.owner_address, queue=approval_queue,
            agency_store=store, booking_url=settings.booking_url, sender_name=sender_name,
            today=outreach_sequencer.local_today())
    except (RevenueStoreError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    store.log("federation_admin", "replies_ingested",
              f"processed={len(result['processed'])} unmatched={result['unmatched']} "
              f"repeats={result['skipped_processed']}")
    return {**result, "outbound_contact": "disabled"}


class DealIn(BaseModel):
    lead_id: int = Field(ge=1)
    package: str = Field(default=deal_pipeline.FRONT_DESK, max_length=120)
    stage: str = Field(default="replied", pattern=r"^(new|replied)$")


class DealAdvanceIn(BaseModel):
    to_stage: str = Field(pattern=r"^(new|replied|demo_booked|proposal_sent|won|lost)$")
    lost_reason: str = Field(default="", max_length=500)


class InvoiceDraftIn(BaseModel):
    pilot: bool = False
    care_plan: bool = False


def _deal_or_404(deal_id: int) -> dict:
    try:
        deal = revenue_store.deal(deal_id)
    except RevenueStoreError as exc:
        raise HTTPException(404, "deal not found") from exc
    if not deal:
        raise HTTPException(404, "deal not found")
    return deal


@app.post("/api/deals", dependencies=[Depends(require_federation_admin)])
def create_deal(payload: DealIn, response: Response):
    """Open a deal for a lead at rate-card prices, or return its open deal."""
    guard_mutation()
    response.headers["Cache-Control"] = "no-store"
    if payload.package not in PACKAGES:
        raise HTTPException(422, f"package is not on the rate card: {payload.package}")
    if not store.lead(payload.lead_id):
        raise HTTPException(404, "lead not found")
    with OPEN_DEAL_LOCK:  # same host: no second deal between the check and the insert
        existing = revenue_store.open_deal_for_lead(payload.lead_id)
        if existing:
            return {"deal": existing, "created": False, "outbound_contact": "disabled"}
        pkg = PACKAGES[payload.package]
        try:
            deal_id = revenue_store.upsert_deal(payload.lead_id, payload.stage, payload.package,
                                                pkg["upfront_usd"], pkg["monthly_usd"])
        except RevenueStoreError as exc:
            raise HTTPException(422, str(exc)) from exc
    # A lead with an open deal gets no more cold touches: stop its cold
    # sequence, which cancels unsent touches (approval also refuses them).
    stopped = revenue_store.stop_active_sequence_for_lead(payload.lead_id, "deal_opened")
    store.log("federation_admin", "deal_opened", f"deal_id={deal_id}; lead_id={payload.lead_id}")
    return {"deal": revenue_store.deal(deal_id), "created": True, "sequence_stopped": stopped,
            "outbound_contact": "disabled"}


@app.post("/api/deals/{deal_id}/advance", dependencies=[Depends(require_federation_admin)])
def advance_deal(deal_id: int, payload: DealAdvanceIn, response: Response):
    """Move a deal one step (or to lost) under the deal stage machine."""
    guard_mutation()
    from datetime import datetime, timezone
    response.headers["Cache-Control"] = "no-store"
    deal = _deal_or_404(deal_id)
    try:
        deal_pipeline.advance(deal, payload.to_stage, at=datetime.now(timezone.utc),
                              lost_reason=payload.lost_reason)
        saved = revenue_store.set_deal_stage(deal_id, payload.to_stage, payload.lost_reason)
    except (deal_pipeline.DealError, RevenueStoreError) as exc:
        raise HTTPException(422, str(exc)) from exc
    store.log("federation_admin", "deal_advanced", f"deal_id={deal_id}; to={payload.to_stage}")
    return {"deal": saved, "outbound_contact": "disabled"}


@app.post("/api/deals/{deal_id}/invoice-draft", dependencies=[Depends(require_federation_admin)])
def deal_invoice_draft(deal_id: int, payload: InvoiceDraftIn, response: Response):
    """Draft an invoice for a won deal from the rate card. No checkout is
    created and nothing is charged or sent."""
    guard_mutation()
    response.headers["Cache-Control"] = "no-store"
    deal = _deal_or_404(deal_id)
    try:
        draft = deal_pipeline.invoice_draft({**deal, "care_plan": payload.care_plan},
                                            pilot=payload.pilot)
    except deal_pipeline.DealError as exc:
        raise HTTPException(422, str(exc)) from exc
    existing = [inv for inv in revenue_store.invoices_for_deal(deal_id)
                if inv["status"] == "draft" and int(inv["amount_usd"]) == draft["amount_usd"]]
    if existing:
        invoice_id, created = int(existing[0]["id"]), False
    else:
        invoice_id = revenue_store.create_invoice_draft(deal_id, draft["amount_usd"])
        created = True
        store.log("federation_admin", "invoice_drafted",
                  f"deal_id={deal_id}; invoice_id={invoice_id}; amount={draft['amount_usd']}")
    return {"invoice_id": invoice_id, "created": created, "invoice": draft,
            "outbound_contact": "disabled"}


@app.get("/api/revenue/funnel", dependencies=[Depends(require_federation_admin)])
def revenue_funnel(response: Response):
    response.headers["Cache-Control"] = "no-store"
    health = revenue_pipeline.pause_state(revenue_store, pipeline_state)
    return {"funnel": revenue_store.funnel(), "store": revenue_store_backend,
            "sending_paused": health["paused"], "health_flags": health["health_flags"],
            "latest_metrics_day": health["latest_metrics_day"], "outbound_contact": "disabled"}


class RollupIn(BaseModel):
    events: list[dict] = Field(default_factory=list, max_length=100000)
    day: str = Field(min_length=10, max_length=40)


@app.post("/api/revenue/rollup", dependencies=[Depends(require_federation_admin)])
def revenue_rollup(payload: RollupIn, response: Response):
    """Count one day's events into gc_agency_metrics_daily and check sending
    health. If the flags say pause, queueing returns 423 until you resume."""
    guard_mutation()
    response.headers["Cache-Control"] = "no-store"
    try:
        row = revenue_metrics.daily_rollup(payload.events, payload.day)
        flags = revenue_metrics.health_flags(row)
        saved = revenue_store.upsert_metrics_day(row)
    except (revenue_metrics.MetricsError, RevenueStoreError) as exc:
        raise HTTPException(422, str(exc)) from exc
    pause, window = _pause_if_unhealthy(saved, flags, "revenue_rollup")
    return {"metrics": saved, "health_flags": flags, "should_pause_sending": pause,
            "window": window,
            "sending_paused": revenue_pipeline.pause_state(revenue_store, pipeline_state)["paused"],
            "outbound_contact": "disabled"}


def _pause_if_unhealthy(saved: dict, flags: list[dict], actor: str) -> tuple[bool, dict]:
    """Record a pause when the day's own flags OR the trailing 7-day window
    (opt-outs/bounces on zero-send days included) ask to pause."""
    window = revenue_pipeline.health_window(revenue_store, pipeline_state, latest=saved)
    pause = revenue_metrics.should_pause_sending(flags) or window["should_pause"]
    if pause:
        codes = sorted({f["code"] for f in flags} | {"window:" + f["code"] for f in window["flags"]})
        pipeline_state.record_control("pause", actor, saved, ",".join(codes))
        store.log("federation_admin", "outreach_sending_paused", f"metrics_day={saved['day']}")
    return pause, window


# Reporting from stored rows (owner-only; nothing is sent). See
# docs/REVENUE-REPORTING.md.
class RollupAutoIn(BaseModel):
    day: str = Field(default="", max_length=10)


@app.post("/api/revenue/rollup/auto", dependencies=[Depends(require_federation_admin)])
def revenue_rollup_auto(payload: RollupAutoIn, response: Response):
    """Derive one Indiana-local day's metrics from stored touches, replies,
    deals and leads (default: yesterday), upsert the daily row and check
    sending health. A pause flag pauses queueing, as /api/revenue/rollup does."""
    guard_mutation()
    response.headers["Cache-Control"] = "no-store"
    try:
        day = payload.day or revenue_reporting.default_report_day()
        result = revenue_reporting.rollup_from_store(revenue_store, store, day)
    except (revenue_reporting.ReportingError, revenue_metrics.MetricsError,
            RevenueStoreError) as exc:
        raise HTTPException(422, str(exc)) from exc
    saved, flags = result["metrics"], result["health_flags"]
    pause, window = _pause_if_unhealthy(saved, flags, "revenue_rollup_auto")
    store.log("federation_admin", "revenue_rollup_auto",
              f"day={saved['day']}; events={result['events_counted']}")
    return {**result, "should_pause_sending": pause,
            "day_should_pause_sending": result["should_pause_sending"], "window": window,
            "sending_paused": revenue_pipeline.pause_state(revenue_store, pipeline_state)["paused"],
            "outbound_contact": "disabled"}


@app.get("/api/revenue/digest", dependencies=[Depends(require_federation_admin)])
def revenue_digest(response: Response,
                   week_ending: str = Query(default="", max_length=10)):
    """Weekly digest for the 7 local days ending week_ending (default:
    yesterday). Read-only: returned to the caller, never sent."""
    response.headers["Cache-Control"] = "no-store"
    try:
        end = week_ending or revenue_reporting.default_report_day()
        digest = revenue_reporting.weekly_digest(revenue_store, end, agency_store=store)
    except (revenue_reporting.ReportingError, revenue_metrics.MetricsError,
            RevenueStoreError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return {**digest, "outbound_contact": "disabled"}


# Read-only routes for the owner console (/owner/outreach). Owner-only; they
# change nothing and send nothing.
_CONTROL_EVENT_FIELDS = ("action", "actor", "metrics_day", "detail", "created_at")


@app.get("/api/outreach/pause-state", dependencies=[Depends(require_federation_admin)])
def outreach_pause_state(response: Response):
    """Whether queueing and Gmail payloads are paused by sending health, the
    flags behind it and the last pause/resume event. Read-only."""
    response.headers["Cache-Control"] = "no-store"
    health = revenue_pipeline.pause_state(revenue_store, pipeline_state)
    last = health.get("last_event") or None
    if last:
        last = {k: last.get(k) for k in _CONTROL_EVENT_FIELDS}
    return {"paused": health["paused"], "health_flags": health["health_flags"],
            "window": health["window"], "window_flags": health["window_flags"],
            "latest_metrics_day": health["latest_metrics_day"], "last_event": last,
            "outbound_contact": "disabled"}


@app.get("/api/deals", dependencies=[Depends(require_federation_admin)])
def owner_list_deals(response: Response, limit: int = Query(default=200, ge=1, le=500),
               include_closed: bool = True):
    """Deals newest first, each with the stages it may move to next under the
    stage machine and the lead's name. Read-only."""
    response.headers["Cache-Control"] = "no-store"
    try:
        rows = revenue_store.list_deals()
    except RevenueStoreError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not include_closed:
        rows = [d for d in rows if d.get("stage") not in deal_pipeline.TERMINAL_STAGES]
    rows = sorted(rows, key=lambda d: int(d.get("id") or 0), reverse=True)[:limit]
    names = {int(ld["id"]): ld.get("name") or "" for ld in store.leads(5000) if ld.get("id")}
    deals = []
    for d in rows:
        stage = d.get("stage") or "new"
        try:
            allowed = list(deal_pipeline.allowed_transitions(stage))
        except deal_pipeline.DealError:
            allowed = []
        deals.append({
            "id": int(d["id"]), "lead_id": int(d["lead_id"]),
            "lead_name": names.get(int(d["lead_id"]), ""),
            "stage": stage, "package": d.get("package") or "",
            "upfront_usd": int(d.get("upfront_usd") or 0),
            "monthly_usd": int(d.get("monthly_usd") or 0),
            "booked_at": d.get("booked_at"), "won_at": d.get("won_at"),
            "lost_reason": d.get("lost_reason") or "",
            "created_at": d.get("created_at"), "updated_at": d.get("updated_at"),
            "allowed_next": allowed,
            "invoice_draft_allowed": stage == "won",
        })
    return {"deals": deals, "count": len(deals), "stages": list(deal_pipeline.STAGES),
            "outbound_contact": "disabled"}


_OWNER_STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
_OWNER_STATIC_FILES = {
    "outreach-approvals.js": "application/javascript; charset=utf-8",
    "outreach-approvals.css": "text/css; charset=utf-8",
}
_OWNER_PAGE_CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
                   "connect-src 'self'; object-src 'none'; base-uri 'none'; "
                   "form-action 'none'; frame-ancestors 'none'")


def _owner_static(name: str, media_type: str) -> Response:
    with open(os.path.join(_OWNER_STATIC_DIR, name), "rb") as fh:
        body = fh.read()
    return Response(body, media_type=media_type, headers={
        "Content-Security-Policy": _OWNER_PAGE_CSP,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
        "Cache-Control": "no-store",
    })


@app.get("/owner/outreach")
def owner_outreach_page():
    """Static shell only; every draft it shows needs the owner admin token."""
    return _owner_static("outreach-approvals.html", "text/html; charset=utf-8")


@app.get("/owner/static/{name}")
def owner_static_asset(name: str):
    media_type = _OWNER_STATIC_FILES.get(name)
    if not media_type:
        raise HTTPException(404, "not found")
    return _owner_static(name, media_type)


@app.post("/api/jobs/run", dependencies=[Depends(require_federation_admin)])
def jobs_run():
    guard_mutation()
    return run_pending(store)


@app.get("/api/dashboard/summary", dependencies=[Depends(require_federation_admin)])
def dashboard():
    return store.summary()


@app.post("/api/comms/call")
def call():
    try:
        comms.place_call("", "", None)
    except CommsDisabled as e:
        raise HTTPException(403, str(e))


@app.post("/api/comms/sms")
def sms():
    try:
        comms.send_sms("", "", None)
    except CommsDisabled as e:
        raise HTTPException(403, str(e))


# Identity-minimal federation registry. The same owner-admin gate protects
# business records, world controls, provisioning and other private operations.
from .federation import FederationRegistry

federation = FederationRegistry(settings.db_path)


class DivisionIn(BaseModel):
    slug: str = Field(min_length=3, max_length=40, pattern=r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")
    display_name: str = Field(min_length=1, max_length=80)
    purpose: str = Field(default="", max_length=500)


class MachineAgentIn(BaseModel):
    division_slug: str = Field(min_length=3, max_length=40)
    role: str = Field(min_length=1, max_length=30)


@app.get("/api/federation/status")
def federation_status():
    return federation.status()


@app.post("/api/federation/divisions", dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def federation_create_division(payload: DivisionIn):
    try:
        division_id = federation.create_division(payload.slug, payload.display_name, payload.purpose)
        store.log("federation_admin", "division_provisioned", payload.slug)
        return {"id": division_id, "slug": payload.slug, "status": "PROVISIONED"}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/federation/agents", dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def federation_create_agent(payload: MachineAgentIn):
    try:
        result = federation.create_agent(payload.division_slug, payload.role)
        # Every new identity starts INITIALIZING and must explicitly wake.
        agent_lifecycle.register(result["machine_id"])
        store.log("federation_admin", "machine_agent_provisioned", result["machine_id"])
        return result  # token is returned once; only its hash is stored
    except (ValueError, LookupError) as exc:
        raise HTTPException(400, str(exc)) from exc

from .ledger import SimulationLedger

ledger = SimulationLedger(settings.db_path)


class LedgerEventIn(BaseModel):
    event_id: str = Field(min_length=3, max_length=120)
    payment_id: str = Field(min_length=3, max_length=120)
    division_slug: str = Field(min_length=3, max_length=40)
    event_type: str = Field(min_length=1, max_length=40)
    amount_minor: int = Field(gt=0)
    currency: str = Field(min_length=3, max_length=4)
    details: dict = Field(default_factory=dict)


@app.get("/api/ledger/status")
def ledger_status():
    return ledger.summary()


@app.post("/api/ledger/simulate-event", dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def ledger_simulate_event(payload: LedgerEventIn):
    try:
        outcome = ledger.record(payload.event_id, payload.payment_id, payload.division_slug,
                                payload.event_type, payload.amount_minor, payload.currency,
                                payload.details)
        store.log("federation_admin", "ledger_simulation_event", payload.event_id + ":" + outcome)
        return {"outcome": outcome, "mode": "SIMULATED_ONLY"}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


# Durable agent queue. Agents can claim only work assigned to their division.
from .agent_runtime import AgentRuntime
from fastapi import Request

agent_runtime = AgentRuntime(settings.db_path)

# Private, least-privilege Muse custom connector. Writes are opt-in and bounded.
from .muse_connector import create_muse_connector_router
app.include_router(create_muse_connector_router(
    agent_runtime, federation, guard_mutation, store, lambda: settings.paused
))


def require_agent(authorization: str = Header(default="")):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "machine bearer token required")
    agent = agent_runtime.authenticate(token)
    if not agent:
        raise HTTPException(403, "invalid or inactive machine identity")
    return agent


class TaskIn(BaseModel):
    task_key: str = Field(min_length=3, max_length=120, pattern=r"^[A-Za-z0-9._:-]+$")
    division_slug: str = Field(min_length=3, max_length=40)
    required_role: str = Field(default="", max_length=30)
    task_type: str = Field(min_length=2, max_length=60)
    payload: dict = Field(default_factory=dict)


class TaskCompleteIn(BaseModel):
    lease_token: str = Field(min_length=20, max_length=200)
    result: dict = Field(default_factory=dict)


class OwnerAgentIn(BaseModel):
    machine_id: str = Field(min_length=8, max_length=80)


class OwnerAgentProvisionIn(BaseModel):
    division_slug: str = Field(min_length=3, max_length=40)
    role: str = Field(min_length=1, max_length=30)


class OwnerLifecycleTransitionIn(BaseModel):
    target: str = Field(min_length=3, max_length=20)
    goal: str = Field(default="", max_length=200)
    reason: str = Field(default="", max_length=300)


class OwnerDreamArtifactIn(BaseModel):
    artifact_type: str = Field(min_length=2, max_length=40)
    title: str = Field(min_length=1, max_length=100)
    summary: str = Field(min_length=1, max_length=1000)
    artifact: dict = Field(default_factory=dict)


class OwnerTaskCompleteIn(BaseModel):
    machine_id: str = Field(min_length=8, max_length=80)
    lease_token: str = Field(min_length=20, max_length=200)
    result: dict = Field(default_factory=dict)


@app.post("/api/owner/agents/provision",
          dependencies=[Depends(require_federation_admin)])
def owner_provision_agent(payload: OwnerAgentProvisionIn):
    guard_mutation()
    try:
        result = federation.create_agent(payload.division_slug, payload.role)
        agent_lifecycle.register(result["machine_id"])
        # The machine token is intentionally discarded: this browser worker
        # uses the owner session, not a long-lived token in headset storage.
        store.log("federation_admin", "owner_agent_provisioned",
                  result["machine_id"] + ":" + payload.role)
        return {"machine_id": result["machine_id"], "division": payload.division_slug,
                "role": payload.role, "status": "INITIALIZING",
                "credential_returned": False}
    except (ValueError, LookupError) as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/owner/agents",
         dependencies=[Depends(require_federation_admin)])
def owner_list_agents():
    result = federation.status()
    for agent in result["agents"]:
        agent_lifecycle.register(agent["machine_id"])
        agent["lifecycle"] = agent_lifecycle.get(agent["machine_id"])
    return result


@app.post("/api/owner/agents/{machine_id}/transition",
          dependencies=[Depends(require_federation_admin)])
def owner_transition_agent(machine_id: str, payload: OwnerLifecycleTransitionIn):
    record = federation.conn.execute(
        "SELECT machine_id FROM machine_agents WHERE machine_id=? AND status='PROVISIONED'",
        (machine_id,),
    ).fetchone()
    if not record:
        raise HTTPException(404, "provisioned agent not found")
    agent_lifecycle.register(machine_id)
    try:
        result = agent_lifecycle.transition(
            machine_id, payload.target.upper(), payload.goal, payload.reason)
        store.log("federation_admin", "owner_agent_transition", machine_id + ":" + result["mode"])
        return result
    except (ValueError, LookupError) as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/owner/agents/{machine_id}/dream-artifacts",
          dependencies=[Depends(require_federation_admin)])
def owner_submit_dream_artifact(machine_id: str, payload: OwnerDreamArtifactIn):
    guard_mutation()
    record = federation.conn.execute(
        "SELECT division_slug FROM machine_agents WHERE machine_id=? AND status='PROVISIONED'",
        (machine_id,),
    ).fetchone()
    if not record:
        raise HTTPException(404, "provisioned agent not found")
    try:
        result = agent_lifecycle.add_dream_artifact(
            machine_id, record["division_slug"], payload.artifact_type,
            payload.title, payload.summary, payload.artifact)
        store.log("federation_admin", "owner_dream_artifact_submitted", str(result["id"]))
        return result
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/runtime/owner/claim",
          dependencies=[Depends(require_federation_admin)])
def owner_runtime_claim(payload: OwnerAgentIn):
    guard_mutation()
    row = federation.conn.execute(
        "SELECT machine_id,division_slug,role,status FROM machine_agents "
        "WHERE machine_id=? AND status='PROVISIONED'", (payload.machine_id,)
    ).fetchone()
    if not row:
        raise HTTPException(404, "provisioned agent not found")
    task = agent_runtime.claim(dict(row))
    return task or {"outcome": "no_matching_task"}


@app.post("/api/runtime/owner/tasks/{task_id}/complete",
          dependencies=[Depends(require_federation_admin)])
def owner_runtime_complete(task_id: int, payload: OwnerTaskCompleteIn):
    row = federation.conn.execute(
        "SELECT machine_id,division_slug,role,status FROM machine_agents "
        "WHERE machine_id=? AND status='PROVISIONED'", (payload.machine_id,)
    ).fetchone()
    if not row:
        raise HTTPException(404, "provisioned agent not found")
    try:
        completed = agent_runtime.complete(dict(row), task_id, payload.lease_token, payload.result)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not completed:
        raise HTTPException(409, "task lease invalid, expired, or outside agent division")
    return {"outcome": "completed"}


@app.get("/api/runtime/owner/tasks",
         dependencies=[Depends(require_federation_admin)])
def owner_runtime_tasks(limit: int = 100):
    return {"items": agent_runtime.tasks(limit)}


@app.get("/api/runtime/status")
def runtime_status():
    return agent_runtime.status()


@app.post("/api/runtime/tasks", dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def runtime_enqueue(payload: TaskIn):
    if not federation.conn.execute("SELECT 1 FROM divisions WHERE slug=?",
                                   (payload.division_slug,)).fetchone():
        raise HTTPException(404, "division not found")
    allowed = {"coordinator", "researcher", "builder", "tester", "analyst", "operator"}
    if payload.required_role and payload.required_role not in allowed:
        raise HTTPException(422, "unsupported required role")
    outcome = agent_runtime.enqueue(payload.task_key, payload.division_slug,
                                     payload.required_role, payload.task_type, payload.payload)
    return {"outcome": outcome, "mode": "DURABLE_QUEUE"}


@app.post("/api/runtime/claim")
def runtime_claim(agent: dict = __import__("fastapi").Depends(require_agent)):
    return agent_runtime.claim(agent) or {"outcome":"no_matching_task"}


@app.post("/api/runtime/tasks/{task_id}/complete")
def runtime_complete(task_id: int, payload: TaskCompleteIn,
                     agent: dict = __import__("fastapi").Depends(require_agent)):
    if not agent_runtime.complete(agent, task_id, payload.lease_token, payload.result):
        raise HTTPException(409, "task lease invalid, expired, or outside agent division")
    return {"outcome":"completed"}


# Public engineering journal. Writes require the existing federation admin token.
from .build_journal import BuildJournal
build_journal = BuildJournal(settings.db_path)


class BuildJournalIn(BaseModel):
    event_key: str = Field(min_length=3, max_length=120)
    category: str = Field(min_length=1, max_length=30)
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=600)
    state: str = Field(min_length=1, max_length=30)
    commit_ref: str = Field(default="", max_length=40)


@app.get("/api/public/build-journal")
def public_build_journal(limit: int = 30):
    """Read-only public log of explicitly published, sanitized milestones."""
    return build_journal.list_public(limit)


@app.post("/api/build-journal/publish",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def publish_build_journal(payload: BuildJournalIn):
    try:
        outcome = build_journal.publish(payload.model_dump())
        store.log("federation_admin", "public_build_journal", payload.event_key + ":" + outcome)
        return {"outcome": outcome}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


# Persistent VR world registry. World profiles mirror provisioned machine agents;
# presence is LIVE only after a signed-in machine agent sends a recent heartbeat.
from .agent_world import AgentWorld
agent_world = AgentWorld(settings.db_path)


class WorldHeartbeatIn(BaseModel):
    zone: str = Field(default="", max_length=40)
    activity: str = Field(default="", max_length=80)


class WorldLearningIn(BaseModel):
    event_key: str = Field(min_length=3, max_length=120, pattern=r"^[A-Za-z0-9._:-]+$")
    change_type: str = Field(min_length=3, max_length=40)
    title: str = Field(min_length=1, max_length=80)
    summary: str = Field(min_length=1, max_length=500)
    config: dict = Field(default_factory=dict)


@app.get("/api/world/snapshot",
         dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def world_snapshot():
    agent_world.sync_registry(federation)
    result = agent_world.snapshot()
    result["adaptations"] = agent_world.adaptations(200)
    return result


@app.get("/api/world/events",
         dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def world_events(limit: int = 50):
    return agent_world.recent_events(limit)


@app.post("/api/world/heartbeat")
def world_heartbeat(payload: WorldHeartbeatIn,
                    agent: dict = __import__("fastapi").Depends(require_agent)):
    agent_world.sync_registry(federation)
    try:
        result = agent_world.heartbeat(agent["machine_id"], payload.zone, payload.activity)
        store.log(agent["machine_id"], "world_heartbeat", result["zone"] + ":" + result["activity"])
        return result
    except (ValueError, LookupError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/world/adaptations",
         dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def world_adaptations(limit: int = 200, zone: str = ""):
    if zone and not __import__("re").fullmatch(r"[a-z0-9][a-z0-9-]{1,38}[a-z0-9]", zone):
        raise HTTPException(422, "invalid world zone")
    return {"items": agent_world.adaptations(limit, zone)}


@app.post("/api/world/learn")
def world_learn(payload: WorldLearningIn,
                agent: dict = __import__("fastapi").Depends(require_agent)):
    """Record an authenticated bot learning event as a local-area world adaptation."""
    guard_mutation()
    agent_world.sync_registry(federation)
    try:
        result = agent_world.record_learning(
            agent["machine_id"], payload.event_key, payload.change_type,
            payload.title, payload.summary, payload.config)
        store.log(agent["machine_id"], "world_learning", result["adaptation"]["zone"] + ":" + payload.change_type)
        return result
    except (ValueError, LookupError) as exc:
        raise HTTPException(422, str(exc)) from exc



# Persistent agent lifecycle: initialize, work, sleep, dream, wake.
from .agent_lifecycle import AgentLifecycle
agent_lifecycle = AgentLifecycle(settings.db_path)


class LifecycleTransitionIn(BaseModel):
    target: str = Field(min_length=3, max_length=20)
    goal: str = Field(default="", max_length=200)
    reason: str = Field(default="", max_length=300)


class DreamArtifactIn(BaseModel):
    artifact_type: str = Field(min_length=2, max_length=40)
    title: str = Field(min_length=1, max_length=100)
    summary: str = Field(min_length=1, max_length=1000)
    artifact: dict = Field(default_factory=dict)


class DreamArtifactReviewIn(BaseModel):
    decision: str = Field(pattern=r"^(APPROVED|REJECTED)$")


@app.get("/api/lifecycle/status",
         dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def lifecycle_status():
    agent_world.sync_registry(federation)
    for item in agent_world.snapshot()["agents"]:
        agent_lifecycle.register(item["machine_id"])
    return agent_lifecycle.snapshot()


@app.get("/api/lifecycle/me")
def lifecycle_me(agent: dict = __import__("fastapi").Depends(require_agent)):
    agent_lifecycle.register(agent["machine_id"])
    return agent_lifecycle.get(agent["machine_id"])


@app.post("/api/lifecycle/transition")
def lifecycle_transition(payload: LifecycleTransitionIn,
                         agent: dict = __import__("fastapi").Depends(require_agent)):
    guard_mutation()
    agent_lifecycle.register(agent["machine_id"])
    try:
        result = agent_lifecycle.transition(
            agent["machine_id"], payload.target.upper(), payload.goal, payload.reason)
        store.log(agent["machine_id"], "lifecycle_transition", result["mode"])
        return result
    except (ValueError, LookupError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/lifecycle/dream-artifacts")
def lifecycle_dream_artifact(payload: DreamArtifactIn,
                              agent: dict = __import__("fastapi").Depends(require_agent)):
    guard_mutation()
    agent_lifecycle.register(agent["machine_id"])
    try:
        result = agent_lifecycle.add_dream_artifact(
            agent["machine_id"], agent["division_slug"], payload.artifact_type,
            payload.title, payload.summary, payload.artifact)
        store.log(agent["machine_id"], "dream_artifact_submitted", str(result["id"]))
        return result
    except (ValueError, LookupError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/lifecycle/dream-artifacts",
         dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def lifecycle_dream_artifacts(status: str = "AWAITING_REVIEW", limit: int = 100):
    if status not in {"AWAITING_REVIEW", "APPROVED", "REJECTED"}:
        raise HTTPException(422, "invalid artifact review status")
    return {"items": agent_lifecycle.artifacts(status, limit)}

@app.post("/api/lifecycle/dream-artifacts/{artifact_id}/review",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def lifecycle_review_dream_artifact(artifact_id: int, payload: DreamArtifactReviewIn):
    guard_mutation()
    try:
        result = agent_lifecycle.review_artifact(artifact_id, payload.decision)
        store.log("federation_admin", "dream_artifact_review",
                  str(artifact_id) + ":" + payload.decision)
        return result
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc



# Platform expansion: capability tracking and opt-in community compute.
# Enrollment is public but creates PENDING_REVIEW records only. No remote code
# execution is exposed by this API. Approval issues a scoped node credential.
from .platform_registry import PlatformRegistry
platform_registry = PlatformRegistry(settings.db_path)

# Persistent service bookmarks are public entry points only. They do not create
# provider sessions or native account connections.
from .bookmark_registry import BookmarkError, BookmarkRegistry
bookmark_registry = BookmarkRegistry(platform_registry.conn, lock=platform_registry._lock)
bookmark_registry.seed_defaults()

# Durable lifecycle and redacted event history for the supervised browser UI.
# This is session control only; a live browser worker/visual stream is separate.
from .browser_sessions import BrowserSessionError, BrowserSessionRegistry
browser_sessions = BrowserSessionRegistry(platform_registry.conn, lock=platform_registry._lock)


def browser_owner_id(identity: dict) -> str:
    if identity.get("method") == "owner_session":
        return "github:" + str(identity.get("subject", ""))
    return "admin-token"


class BrowserSessionCreateIn(BaseModel):
    task: str = Field(min_length=1, max_length=500)
    start_url: str = Field(min_length=1, max_length=2048)
    approved_domains: list[str] = Field(default_factory=list, max_length=20)
    ttl_seconds: int = Field(default=3600, ge=60, le=14400)


class BrowserSessionModeIn(BaseModel):
    mode: str = Field(pattern=r"^(OWNER_HANDOFF|AGENT_CONTROL|PAUSED)$")


class BrowserOwnerActionIn(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    url: str = Field(min_length=1, max_length=2048)
    outcome: str = Field(default="observed", pattern=r"^(observed|started|succeeded|failed|blocked)$")


@app.post("/api/browser/sessions",
          dependencies=[Depends(require_federation_admin)])
def browser_session_create(payload: BrowserSessionCreateIn,
                           identity: dict = Depends(owner_identity)):
    guard_mutation()
    try:
        result = browser_sessions.create(
            browser_owner_id(identity), payload.task, payload.start_url,
            payload.approved_domains, payload.ttl_seconds,
        )
        store.log(recorded_actor(identity, "browser", "actor"),
                  "browser_session_created", result["session_id"])
        return result
    except BrowserSessionError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/browser/sessions",
         dependencies=[Depends(require_federation_admin)])
def browser_session_list(limit: int = 50, identity: dict = Depends(owner_identity)):
    try:
        return {"items": browser_sessions.list(browser_owner_id(identity), limit)}
    except BrowserSessionError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/browser/sessions/{session_id}",
         dependencies=[Depends(require_federation_admin)])
def browser_session_get(session_id: str, identity: dict = Depends(owner_identity)):
    try:
        return browser_sessions.get(session_id, browser_owner_id(identity))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/browser/sessions/{session_id}/mode",
          dependencies=[Depends(require_federation_admin)])
def browser_session_mode(session_id: str, payload: BrowserSessionModeIn,
                         identity: dict = Depends(owner_identity)):
    guard_mutation()
    try:
        result = browser_sessions.set_mode(session_id, browser_owner_id(identity), payload.mode)
        store.log(recorded_actor(identity, "browser", "actor"),
                  "browser_session_mode_changed", session_id + ":" + payload.mode)
        return result
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except BrowserSessionError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/browser/sessions/{session_id}/owner-actions",
          dependencies=[Depends(require_federation_admin)])
def browser_session_owner_action(session_id: str, payload: BrowserOwnerActionIn,
                                 identity: dict = Depends(owner_identity)):
    guard_mutation()
    try:
        event = browser_sessions.record_action(
            session_id, browser_owner_id(identity), "owner",
            payload.action, payload.url, outcome=payload.outcome,
        )
        store.log(recorded_actor(identity, "browser", "actor"),
                  "browser_owner_action_recorded", session_id + ":" + payload.action)
        return event
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except BrowserSessionError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/browser/sessions/{session_id}/timeline",
         dependencies=[Depends(require_federation_admin)])
def browser_session_timeline(session_id: str, limit: int = 100,
                             identity: dict = Depends(owner_identity)):
    try:
        return {"items": browser_sessions.events(
            session_id, browser_owner_id(identity), limit
        )}
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except BrowserSessionError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/browser/sessions/{session_id}/close",
          dependencies=[Depends(require_federation_admin)])
def browser_session_close(session_id: str, identity: dict = Depends(owner_identity)):
    guard_mutation()
    try:
        result = browser_sessions.close(session_id, browser_owner_id(identity))
        store.log(recorded_actor(identity, "browser", "actor"),
                  "browser_session_closed", session_id)
        return result
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


class BookmarkUpsertIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    provider: str = Field(min_length=1, max_length=80)
    category: str = Field(default="reference", min_length=1, max_length=40)
    url: str = Field(min_length=1, max_length=2048)
    purpose: str = Field(min_length=1, max_length=500)
    source_url: str | None = Field(default=None, max_length=2048)
    verified_at: str | None = Field(default=None, max_length=40)
    tags: list[str] = Field(default_factory=list, max_length=20)
    bookmark_id: str | None = Field(default=None, max_length=80)


@app.get("/api/platform/bookmarks",
         dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def platform_bookmarks(q: str = "", provider: str = "", category: str = "",
                       limit: int = 100):
    try:
        return {"items": bookmark_registry.search(q, provider, category, limit),
                "connection_state": "BOOKMARK_ONLY"}
    except BookmarkError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/platform/bookmarks",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def platform_bookmark_upsert(payload: BookmarkUpsertIn):
    guard_mutation()
    try:
        result = bookmark_registry.upsert(payload.model_dump(exclude_none=True))
        store.log("federation_admin", "service_bookmark_upserted", result["bookmark_id"])
        return result
    except BookmarkError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.delete("/api/platform/bookmarks/{bookmark_id}",
            dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def platform_bookmark_delete(bookmark_id: str):
    guard_mutation()
    removed = bookmark_registry.delete(bookmark_id)
    if not removed:
        raise HTTPException(404, "bookmark not found")
    store.log("federation_admin", "service_bookmark_deleted", bookmark_id)
    return {"deleted": True, "bookmark_id": bookmark_id}


class ContributorEnrollIn(BaseModel):
    display_name: str = Field(min_length=2, max_length=80)
    consent_version: str = Field(min_length=3, max_length=40)
    terms_accepted: bool
    resources: dict = Field(default_factory=dict)


class ContributorHeartbeatIn(BaseModel):
    cpu_percent: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    ram_used_mb: int | None = Field(default=None, ge=0, le=1048576)
    paused: bool = False


@app.get("/api/platform/capabilities")
def platform_capabilities():
    return {"items": platform_registry.capabilities(),
            "note": "Statuses reflect tracked implementation, not deployment."}


@app.get("/api/platform/compute/status")
def compute_status():
    return platform_registry.summary()


@app.post("/api/platform/compute/enroll")
def compute_enroll(payload: ContributorEnrollIn):
    guard_mutation()
    if not payload.terms_accepted:
        raise HTTPException(400, "explicit contributor consent is required")
    if payload.consent_version != "ghostcorp-compute-v1":
        raise HTTPException(400, "please review the current contributor terms")
    try:
        result = platform_registry.enroll(payload.display_name, payload.consent_version,
                                          payload.resources)
        store.log("contributor", "compute_enrollment_pending", result["node_id"])
        return result
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, "invalid resource declaration") from exc


@app.post("/api/platform/compute/{node_id}/approve",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def compute_approve(node_id: str):
    guard_mutation()
    try:
        result = platform_registry.approve(node_id)
        store.log("federation_admin", "compute_contributor_approved", node_id)
        return result
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/platform/compute/{node_id}/revoke",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def compute_revoke(node_id: str):
    try:
        result = platform_registry.revoke(node_id)
        store.log("federation_admin", "compute_contributor_revoked", node_id)
        return result
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/platform/compute/nodes",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def compute_nodes():
    return {"items": platform_registry.list_nodes()}


def require_compute_node(authorization: str = Header(default="")):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "compute node bearer token required")
    node = platform_registry.authenticate(token)
    if not node:
        raise HTTPException(403, "invalid, revoked or inactive compute node")
    return node


@app.post("/api/platform/compute/heartbeat")
def compute_heartbeat(payload: ContributorHeartbeatIn,
                      node: dict = __import__("fastapi").Depends(require_compute_node)):
    try:
        return platform_registry.heartbeat(node["node_id"], payload.model_dump())
    except LookupError as exc:
        raise HTTPException(403, str(exc)) from exc


@app.get("/api/platform/compute/availability",
         dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def compute_availability(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return platform_registry.availability_snapshot()


@app.get("/api/platform/compute/capacity")
def compute_capacity():
    return platform_registry.capacity_snapshot()


# Fixed-workload sandbox adapter. Disabled by default and owner-admin gated.
from .sandbox import DockerSandbox, SandboxUnavailable
sandbox_runner = DockerSandbox()


@app.get("/api/sandbox/status")
def sandbox_status():
    return sandbox_runner.status()


@app.post("/api/sandbox/run-public-tests",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def sandbox_run_public_tests():
    guard_mutation()
    try:
        return sandbox_runner.run_public_tests()
    except SandboxUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


# Workload governance: signed fixed-profile manifests and durable per-agent quotas.
# These controls authorize/account for work only; they do not dispatch or execute it.
from .workload_governance import WorkloadAuthority, WorkloadPolicyError, QuotaLedger

workload_authority = WorkloadAuthority(os.environ.get("GHOSTCORP_WORKLOAD_SIGNING_KEY", ""))
workload_quotas = QuotaLedger(settings.db_path)


class WorkloadManifestIn(BaseModel):
    workload_type: str = Field(min_length=3, max_length=60)
    agent_id: str = Field(min_length=3, max_length=80)
    source_revision: str = Field(min_length=40, max_length=40)
    ttl_seconds: int = Field(default=900, ge=60, le=3600)


class QuotaReserveIn(BaseModel):
    agent_id: str = Field(min_length=3, max_length=80)
    task_key: str = Field(min_length=3, max_length=120)
    seconds: int = Field(ge=1, le=600)


class QuotaSettleIn(BaseModel):
    reservation_id: str = Field(min_length=8, max_length=100)
    actual_seconds: int = Field(ge=0, le=600)


@app.get("/api/workloads/catalog")
def workload_catalog():
    from .workload_governance import PROFILES
    return {"workloads": PROFILES,
            "execution_enabled": False,
            "note": "Profiles are authorization templates only; no remote workload runner is enabled."}


@app.post("/api/workloads/manifest",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def workload_manifest_issue(payload: WorkloadManifestIn):
    guard_mutation()
    try:
        manifest = workload_authority.issue(
            payload.workload_type, payload.agent_id, payload.source_revision,
            payload.ttl_seconds)
        store.log("federation_admin", "workload_manifest_issued", manifest["workload_id"])
        return manifest
    except WorkloadPolicyError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/workloads/quotas/reserve",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def workload_quota_reserve(payload: QuotaReserveIn):
    guard_mutation()
    try:
        result = workload_quotas.reserve(payload.agent_id, payload.task_key, payload.seconds)
        store.log("federation_admin", "workload_quota_reserved",
                  result.get("reservation_id", payload.task_key))
        return result
    except WorkloadPolicyError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/workloads/quotas/settle",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def workload_quota_settle(payload: QuotaSettleIn):
    guard_mutation()
    try:
        result = workload_quotas.settle(payload.reservation_id, payload.actual_seconds)
        store.log("federation_admin", "workload_quota_settled", payload.reservation_id)
        return result
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except WorkloadPolicyError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/workloads/quotas/{agent_id}",
         dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def workload_quota_status(agent_id: str):
    if not __import__("re").fullmatch(r"[A-Za-z0-9_-]{3,80}", agent_id):
        raise HTTPException(422, "invalid agent identity")
    return workload_quotas.status(agent_id)


# Agent-specific temporary workspace allocation. This creates empty directories
# only; it is not an execution or host-isolation boundary.
from .agent_workspaces import AgentWorkspaceManager, WorkspacePolicyError
workspace_manager = AgentWorkspaceManager(
    settings.db_path, os.environ.get("GHOSTCORP_WORKSPACE_ROOT") or None)


class WorkspaceCreateIn(BaseModel):
    agent_id: str = Field(min_length=3, max_length=80)
    ttl_seconds: int = Field(default=3600, ge=60, le=86400)


@app.get("/api/workspaces/status")
def workspace_status():
    return workspace_manager.status()


@app.get("/api/workspaces",
         dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def workspace_list(agent_id: str = ""):
    try:
        return {"items": workspace_manager.list(agent_id or None)}
    except WorkspacePolicyError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/workspaces",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def workspace_create(payload: WorkspaceCreateIn):
    guard_mutation()
    try:
        return workspace_manager.create(payload.agent_id, payload.ttl_seconds)
    except WorkspacePolicyError as exc:
        raise HTTPException(503 if "not configured" in str(exc) else 422, str(exc)) from exc


@app.post("/api/workspaces/{workspace_id}/release",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def workspace_release(workspace_id: str):
    guard_mutation()
    try:
        return workspace_manager.release(workspace_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except WorkspacePolicyError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/workspaces/cleanup-expired",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def workspace_cleanup_expired():
    guard_mutation()
    return {"items": workspace_manager.cleanup_expired()}


# Artifact quarantine: bounded, non-executing intake from an active agent workspace.
# Files remain private and pending review; no archive extraction or malware-free claim.
from .artifact_quarantine import (
    ArtifactPolicyError, ArtifactQuarantine, ArtifactQuarantineUnavailable,
)

artifact_quarantine = ArtifactQuarantine(
    settings.db_path,
    os.environ.get("GHOSTCORP_WORKSPACE_ROOT") or None,
    os.environ.get("GHOSTCORP_ARTIFACT_QUARANTINE_ROOT") or None,
)


class ArtifactQuarantineIn(BaseModel):
    workspace_id: str = Field(min_length=35, max_length=35, pattern=r"^ws_[a-f0-9]{32}$")
    artifact_name: str = Field(min_length=1, max_length=180)


class ArtifactDecisionIn(BaseModel):
    decision: str = Field(pattern=r"^(REJECTED|APPROVED_FOR_MANUAL_EXPORT)$")


@app.get("/api/artifacts/status")
def artifact_quarantine_status():
    state = artifact_quarantine.status()
    state["owner_admin_gate_configured"] = bool(FEDERATION_ADMIN_TOKEN)
    state["enabled"] = state["enabled"] and bool(FEDERATION_ADMIN_TOKEN)
    return state


@app.post("/api/artifacts/quarantine",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def artifact_quarantine_ingest(payload: ArtifactQuarantineIn):
    guard_mutation()
    try:
        result = artifact_quarantine.quarantine(payload.workspace_id, payload.artifact_name)
        store.log("federation_admin", "artifact_quarantined", result["artifact_id"])
        return result
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ArtifactQuarantineUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except ArtifactPolicyError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/artifacts/quarantine",
         dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def artifact_quarantine_list(limit: int = 100):
    return {"items": artifact_quarantine.list(limit)}


@app.post("/api/artifacts/quarantine/{artifact_id}/decision",
          dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def artifact_quarantine_decide(artifact_id: str, payload: ArtifactDecisionIn):
    """Record an owner review decision without exporting or releasing the artifact."""
    guard_mutation()
    try:
        result = artifact_quarantine.decide(
            artifact_id, payload.decision, actor="owner_admin"
        )
        if not result["idempotent"]:
            store.log("federation_admin", "artifact_review_decision",
                      artifact_id + ":" + payload.decision)
        return result
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ArtifactPolicyError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/artifacts/quarantine/{artifact_id}/decisions",
         dependencies=[__import__("fastapi").Depends(require_federation_admin)])
def artifact_quarantine_decisions(artifact_id: str):
    try:
        return {"items": artifact_quarantine.decision_history(artifact_id)}
    except ArtifactPolicyError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/owner/action-center",
         dependencies=[Depends(require_federation_admin)])
def owner_action_center():
    """One private, evidence-oriented view of items requiring owner attention."""
    agent_world.sync_registry(federation)
    return {
        "mode": "OWNER_PRIVATE_ACTION_CENTER",
        "health": {"paused": settings.paused, "spend_cap_usd": governor.cap_usd,
                   "spent_usd": governor.spent_usd,
                   "payments_mode": settings.payments_mode},
        "queue": agent_runtime.status(),
        "research_tasks": agent_runtime.tasks(100),
        "lifecycle": agent_lifecycle.snapshot(),
        "world": agent_world.snapshot(),
        "agents": owner_list_agents(),
        "customer_problems": {"new": customer_feedback.list("NEW", 50),
                              "roadmap": customer_feedback.list("ROADMAP", 50),
                              "reviewed": customer_feedback.list("REVIEWED", 50)},
        "website_service_requests": {"items": service_workflow.list(100)},
        "commerce": {
            "verified_sales": gumroad_sales.list(100),
            "sales_count": len(gumroad_sales.list(300)),
            "amount_note": "Gumroad API price values remain raw and are not summed or labeled as currency units until provider units are verified.",
            "integration_configured": gumroad_sales.configured(),
        },
        "product_drafts": {"items": product_pipeline.list("ALL", 100)},
        "dream_artifacts": {"items": agent_lifecycle.artifacts("AWAITING_REVIEW", 100)},
        "artifacts": artifact_quarantine.list(100),
        "capability_status": {
            "owner_email_sign_in": owner_auth.configured(),
            "live_workers": False,
            "local_model_backend": "DISABLED_UNLESS_CONFIGURED",
            "gumroad_live_verification": gumroad_sales.configured(),
            "production_deployment": False,
        },
    }


@app.get("/api/integrations/supabase/status",
         dependencies=[Depends(require_federation_admin)])
def supabase_integration_status():
    """Owner-only probe; never exposes credentials or private table contents."""
    from .supabase_store import SupabaseCoreStore, SupabaseNotConfigured

    try:
        adapter = SupabaseCoreStore(
            url=settings.supabase_url,
            service_role_key=settings.supabase_service_role_key,
        )
        if not adapter.configured:
            return {"configured": False, "reachable": False, "mode": "NOT_CONFIGURED"}
        return {**adapter.health(), "mode": "PRIVATE_SERVER_CONNECTION"}
    except SupabaseNotConfigured:
        return {"configured": False, "reachable": False, "mode": "NOT_CONFIGURED"}
    except Exception:
        # Do not leak provider responses, URLs, or credential-bearing details.
        return {"configured": True, "reachable": False, "mode": "CONNECTION_FAILED"}


@app.get("/api/integrations/supabase/preflight",
         dependencies=[Depends(require_federation_admin)])
def supabase_migration_preflight():
    """Owner-only read-only comparison; does not copy or mutate records."""
    from .supabase_store import SupabaseCoreStore, SupabaseNotConfigured

    try:
        adapter = SupabaseCoreStore(
            url=settings.supabase_url,
            service_role_key=settings.supabase_service_role_key,
        )
        if not adapter.configured:
            return {"mode": "NOT_CONFIGURED", "read_only": True}
        destination = adapter.migration_preflight()
        local_federation = federation.status()
        local_runtime = agent_runtime.status()
        return {
            "mode": "READ_ONLY_PREFLIGHT",
            "read_only": True,
            "source_sqlite": {
                "divisions": local_federation["counts"]["divisions"],
                "agents": local_federation["counts"]["agents"],
                "tasks": local_runtime["tasks_total"],
            },
            **destination,
            "migration_ready": False,
            "note": "Counts only; schema mapping, token handling, audit mapping, backup, and owner-approved cutover are still required.",
        }
    except SupabaseNotConfigured:
        return {"mode": "NOT_CONFIGURED", "read_only": True}
    except Exception:
        return {
            "mode": "PREFLIGHT_FAILED",
            "read_only": True,
            "migration_ready": False,
            "note": "The remote count check failed; provider details were suppressed.",
        }


# GhostCorp System Hub: consent-based installation inventory and update telemetry.
from .system_hub import SystemHub
system_hub = SystemHub(settings.db_path)


class SystemHubRegisterIn(BaseModel):
    display_name: str = Field(default="My device", max_length=80)
    platform: str = Field(min_length=2, max_length=20)
    app_version: str = Field(min_length=1, max_length=40)
    channel: str = Field(default="stable", pattern=r"^(stable|beta)$")
    consent: bool


class SystemHubHeartbeatIn(BaseModel):
    installation_id: str = Field(min_length=8, max_length=50)
    state: str = Field(pattern=r"^(active|idle)$")
    app_version: str = Field(min_length=1, max_length=40)


@app.get("/api/system-hub/status")
def system_hub_status():
    return {
        "service": "GhostCorp System Hub",
        "available": True,
        "mode": "web_first_install_registry",
        "browser_optimizer": True,
        "native_hardware_controls": False,
        "automatic_web_updates": "service_worker",
        "desktop_companion": "planned",
        "telemetry": "explicit_opt_in",
    }


@app.post("/api/system-hub/installations/register")
def system_hub_register(payload: SystemHubRegisterIn):
    guard_mutation()
    try:
        result = system_hub.register(
            display_name=payload.display_name, platform=payload.platform,
            app_version=payload.app_version, channel=payload.channel,
            consent=payload.consent,
        )
        store.log("system_hub", "installation_registered", result["installation_id"])
        return result
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/system-hub/installations/heartbeat")
def system_hub_heartbeat(payload: SystemHubHeartbeatIn,
                         x_installation_token: str = Header(default="")):
    try:
        return system_hub.heartbeat(
            payload.installation_id, x_installation_token,
            state=payload.state, app_version=payload.app_version,
        )
    except PermissionError as exc:
        raise HTTPException(401, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.delete("/api/system-hub/installations/me")
def system_hub_remove_self(installation_id: str,
                           x_installation_token: str = Header(default="")):
    if not system_hub.remove_self(installation_id, x_installation_token):
        raise HTTPException(401, "installation credential is invalid or revoked")
    return {"removed": True}


@app.get("/api/system-hub/installations",
         dependencies=[Depends(require_federation_admin)])
def system_hub_list_installations(limit: int = 200):
    return system_hub.list_installations(limit)


@app.get("/api/system-hub/credential-events",
         dependencies=[Depends(require_federation_admin)])
def system_hub_credential_events(limit: int = 100, installation_id: str = ""):
    """Owner-only, bounded, secret-free credential lifecycle audit history."""
    return system_hub.list_credential_events(limit, installation_id or None)


@app.post("/api/system-hub/installations/{installation_id}/revoke",
          dependencies=[Depends(require_federation_admin)])
def system_hub_revoke_installation(installation_id: str):
    guard_mutation()
    if not system_hub.revoke(installation_id):
        raise HTTPException(404, "active installation not found")
    store.log("federation_admin", "system_hub_installation_revoked", installation_id)
    return {"revoked": True, "installation_id": installation_id}

@app.post("/api/system-hub/installations/{installation_id}/rotate",
          dependencies=[Depends(require_federation_admin)])
def system_hub_rotate_installation(installation_id: str):
    guard_mutation()
    result = system_hub.rotate(installation_id)
    if not result:
        raise HTTPException(404, "active installation not found")
    store.log("federation_admin", "system_hub_installation_credential_rotated", installation_id)
    return result

# Private model/provider catalog. Discovery and execution are intentionally separate.
from .ai_intelligence import AIRegistry, build_router as build_ai_registry_router

ai_registry = AIRegistry(settings.db_path)


def ai_registry_actor(request: Request) -> str:
    supplied = request.headers.get("x-federation-admin", "")
    if FEDERATION_ADMIN_TOKEN and _secrets.compare_digest(supplied, FEDERATION_ADMIN_TOKEN):
        return "admin_token"
    session = owner_auth.read_session(request.cookies.get(owner_auth.SESSION_COOKIE, ""))
    return "owner:" + str(session["sub"]) if session else "unknown"


app.include_router(build_ai_registry_router(ai_registry, require_federation_admin,
                                            guard_mutation, ai_registry_actor))

# Public-advisory ingestion is read-only; registering a bounty never authorizes testing.
from .security_intelligence import SecurityIntelligence, build_security_router

security_intelligence = SecurityIntelligence(ai_registry)
app.include_router(build_security_router(security_intelligence, require_federation_admin,
                                         guard_mutation, ai_registry_actor))

from .bounty_cases import BountyCases, build_bounty_cases_router

bounty_cases = BountyCases(ai_registry)
app.include_router(build_bounty_cases_router(bounty_cases, require_federation_admin,
                                             guard_mutation, ai_registry_actor))

from .collection_scheduler import AdvisoryScheduler, build_collection_router

advisory_scheduler = AdvisoryScheduler(security_intelligence)
app.include_router(build_collection_router(advisory_scheduler, require_federation_admin,
                                           guard_mutation, ai_registry_actor))

from .collection_triggers import TriggerCredentials, build_collection_trigger_router

collection_trigger_credentials = TriggerCredentials(ai_registry)
app.include_router(build_collection_trigger_router(collection_trigger_credentials, advisory_scheduler,
                                                   require_federation_admin, guard_mutation, ai_registry_actor))

from .system_optimizer import build_optimizer_router

app.include_router(build_optimizer_router())

from .ollama_inventory import OllamaInventory, build_ollama_inventory_router


def ollama_inventory_config():
    enabled = os.environ.get("GHOSTCORP_OLLAMA_INVENTORY_ENABLED", "0").strip().lower() in {"1", "true", "yes", "on"}
    return enabled, os.environ.get("GHOSTCORP_OLLAMA_INVENTORY_ORIGIN", "http://127.0.0.1:11434")


ollama_inventory = OllamaInventory(ai_registry)
app.include_router(build_ollama_inventory_router(ollama_inventory, require_federation_admin,
                                                guard_mutation, ai_registry_actor, ollama_inventory_config))


# Existing main-branch public-camera catalogue, private pending source review.
from .camera_intelligence import CameraCatalogue, build_camera_router
camera_catalogue = CameraCatalogue(settings.db_path)
app.include_router(build_camera_router(camera_catalogue, require_federation_admin,
                                       guard_mutation, ai_registry_actor))
