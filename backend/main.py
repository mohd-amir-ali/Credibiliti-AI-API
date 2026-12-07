from contextlib import asynccontextmanager
import hmac
import os
import time
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import APIKeyHeader
from fastapi.staticfiles import StaticFiles

from .metrics import Counters, PATHS, PlanningMetrics
from .planning import planning_routes
from .products import EXAMPLES, Completion, Decision, Product, ReviewSummary, catalogue, complete, example_cases, review
from .accounts import DOCUMENT_BODY_LIMIT, Store, account_routes, default_directory
from .research import CardHistory, MortgageProfile, explain, explain_mortgage, mortgage_performance
from .demo import case_gallery
from .engine import POLICY, evaluate, loan_metrics, scenarios
from .models import Application, Assessment, Loan, LoanResult, ScenarioRequest, ScenarioResult

ROOT = Path(__file__).resolve().parents[1]
MAX_BODY = 16_384


class RequestGuards:
    def __init__(self, app, limit=60):
        self.app, self.limit, self.windows = app, limit, {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = str(uuid.uuid4())

        async def safe_send(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend([(b"x-request-id", request_id.encode()), (b"x-content-type-options", b"nosniff"),
                                (b"referrer-policy", b"no-referrer"), (b"cache-control", b"no-store"),
                                (b"x-frame-options", b"DENY")])
                if scope["path"] not in ("/docs", "/redoc", "/docs/oauth2-redirect"):
                    headers.append((b"content-security-policy", b"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'"))
                message = message | {"headers": headers}
            await send(message)

        async def reject(status, detail, headers=None):
            response = JSONResponse({"detail": detail}, status_code=status, headers=headers)
            await response(scope, receive, safe_send)

        if scope["path"].startswith(("/v1/", "/v2/", "/v3/")):
            now = time.monotonic()
            self.windows = {k: v for k, v in self.windows.items() if v[0] > now - 60}
            identity = (scope.get("client") or ("unknown",))[0]
            authenticating = scope["path"] in ("/v2/auth/login", "/v2/auth/register")
            identity = (identity, authenticating)
            start, count = self.windows.get(identity, (now, 0))
            if count >= (min(10, self.limit) if authenticating else self.limit) or (identity not in self.windows and len(self.windows) >= 10000):
                return await reject(429, "Request limit reached. Try again shortly.", {"Retry-After": "60"})
            self.windows[identity] = (start, count + 1)
        if scope["method"] in ("POST", "PUT", "PATCH"):
            headers = dict(scope.get("headers", []))
            if headers.get(b"content-type", b"").split(b";")[0].strip().lower() != b"application/json":
                return await reject(415, "Send application/json.")
            upload = scope["method"] == "POST" and scope["path"] == "/v2/documents"
            limit = DOCUMENT_BODY_LIMIT if upload else MAX_BODY
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > limit:
                    return await reject(413, "Request exceeds the size limit.")
                body.extend(chunk)
                if not message.get("more_body", False):
                    break

            async def replay():
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            return await self.app(scope, replay, safe_send)
        await self.app(scope, receive, safe_send)


def create_app(api_key=None, public_demo=None, production=None, rate_limit=60, data_dir=None):
    api_key = os.getenv("CREDIBILITI_API_KEY", "") if api_key is None else api_key
    public_demo = os.getenv("ALLOW_PUBLIC_DEMO", "false").lower() == "true" if public_demo is None else public_demo
    production = os.getenv("APP_ENV", "development") == "production" if production is None else production
    if api_key and len(api_key) < 32:
        raise RuntimeError("CREDIBILITI_API_KEY must contain at least 32 characters.")
    if production and not api_key and not public_demo:
        raise RuntimeError("Production requires CREDIBILITI_API_KEY or explicit ALLOW_PUBLIC_DEMO=true.")
    store = Store(data_dir or os.getenv("CREDIBILITI_DATA_DIR") or default_directory(), production)

    @asynccontextmanager
    async def lifespan(app):
        store.initialize()
        yield

    app = FastAPI(title="Credibiliti-AI-API", version="3.0.0", lifespan=lifespan,
                  description="Illustrative eligibility, private borrower workspaces and historical credit model research.")
    credential = APIKeyHeader(name="X-API-Key", auto_error=False)

    def authorize(key: str | None = Depends(credential)):
        if api_key and not hmac.compare_digest((key or "").encode(), api_key.encode()):
            raise HTTPException(401, "A valid API key is required.")

    counters = Counters()
    metrics_key = os.getenv("CREDIBILITI_METRICS_KEY")
    metrics_header = APIKeyHeader(name="X-Metrics-Key", auto_error=False, scheme_name="Operations")

    async def label_product(request: Request):
        try:
            body = await request.json()
        except ValueError:
            return
        if isinstance(body, dict):
            application = body.get("application", body)
            if isinstance(application, dict):
                request.state.metric_product = application.get("product")

    @app.get("/ops/metrics", tags=["Operations"])
    def operational_metrics(key: str | None = Depends(metrics_header)):
        if not metrics_key or not hmac.compare_digest((key or "").encode(), metrics_key.encode()):
            raise HTTPException(403, "Operations access is required.")
        return counters.snapshot()

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        if request.url.path in PATHS:
            counters.validation(exc.errors())
        errors = [{"location": [str(x) for x in e["loc"]], "type": e["type"]} for e in exc.errors()]
        if request.url.path.startswith("/v3/") or request.url.path.startswith("/v2/product-reports/"):
            return JSONResponse({"detail": "More information needed. " + exc.errors()[0]["msg"], "errors": errors}, status_code=422)
        return JSONResponse({"detail": "Invalid input. Check field types, ranges and scenario constraints.", "errors": errors}, status_code=422)

    @app.get("/health")
    def health():
        return {"status": "ok", "version": app.version, "api_key_required": bool(api_key), "storage": "private_sqlite"}

    @app.get("/v1/policy", dependencies=[Depends(authorize)])
    def policy():
        return POLICY

    @app.post("/v1/emi", response_model=LoanResult, dependencies=[Depends(authorize)])
    def emi(payload: Loan):
        return loan_metrics(payload)

    @app.post("/v1/eligibility", response_model=Assessment, dependencies=[Depends(authorize)])
    def eligibility(payload: Application):
        return evaluate(payload)

    @app.post("/v1/scenarios", response_model=ScenarioResult, dependencies=[Depends(authorize)])
    def compare(payload: ScenarioRequest):
        return scenarios(payload)

    @app.get("/v3/products", dependencies=[Depends(authorize)])
    def products():
        return catalogue()

    @app.get("/v3/examples", dependencies=[Depends(authorize)])
    def examples():
        return example_cases()

    education = EXAMPLES["education"]
    def request_examples(examples):
        return {"requestBody": {"content": {"application/json": {"examples": {
            title: {"summary": title, "value": value} for title, value in examples.items()
        }}}}}

    @app.post("/v3/assessments/review", response_model=ReviewSummary, dependencies=[Depends(authorize), Depends(label_product)],
              tags=["Education walkthrough and product assessments"],
              description="Step 1. Choose the parent-supported education example and select Try it out. "
                          "Review the funded principal. The incomplete example omits parent income and returns "
                          "HTTP 422. Ask for that income and resubmit before requesting a loan status.",
              openapi_extra=request_examples({"Parent-supported education":education,
                  "Incomplete · missing parent income":{k:v for k,v in education.items() if k != "parent_income_inr"}}))
    def review_figures(application: Product):
        return review(application)

    @app.post("/v3/assessments/complete", response_model=Decision, dependencies=[Depends(authorize), Depends(label_product)],
              tags=["Education walkthrough and product assessments"],
              description="Step 2. After the applicant confirms the reviewed figures, send the same application "
                          "with an objective and confirmed=true. Read loan_status and reason, then baseline.details "
                          "for study interest and the balance at repayment. Each alternative includes the input changes to review.",
              openapi_extra=request_examples({"Complete the reviewed education example":{
                  "application":education,"objective":"smallest_change","confirmed":True}}))
    def reveal_status(request: Completion):
        return complete(request)

    app.include_router(planning_routes(authorize), dependencies=[Depends(label_product)])
    app.include_router(account_routes(store, authorize))

    @app.get("/v2/demo/cases", dependencies=[Depends(authorize)])
    def demo_cases():
        return case_gallery()

    @app.post("/v2/research/explain", dependencies=[Depends(authorize)])
    def research_explanation(history: CardHistory):
        return explain(history)

    @app.get("/v2/research/mortgage/performance", dependencies=[Depends(authorize)])
    def mortgage_model_performance():
        return mortgage_performance()

    @app.post("/v2/research/mortgage/explain", dependencies=[Depends(authorize)])
    def mortgage_explanation(profile: MortgageProfile):
        return explain_mortgage(profile)

    @app.get("/", include_in_schema=False)
    def homepage():
        return FileResponse(ROOT / "web/index.html")

    app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")
    app.add_middleware(RequestGuards, limit=rate_limit)
    app.add_middleware(PlanningMetrics, counters=counters)
    origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "").split(",") if x.strip()]
    if "*" in origins:
        raise RuntimeError("CORS_ORIGINS must list explicit trusted origins.")
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                           allow_headers=["Content-Type", "X-API-Key"], expose_headers=["X-Request-ID"])
    return app


app = create_app()
