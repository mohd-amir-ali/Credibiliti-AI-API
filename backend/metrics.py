"""Bounded, per-process operational counters; all labels come from the API contract."""
import time
from collections import Counter
from threading import Lock

from . import product_policy
from .planning import CashPlan, Compare, Draw, Offer, ReverseBudget, SemesterPlan
from .products import Completion, PRODUCTS

FIELDS = set().union(*(model.model_fields for model in [
    *PRODUCTS.values(), Completion, CashPlan, Compare, Draw, Offer, ReverseBudget, SemesterPlan]))
PATHS = {"/v3/assessments/review", "/v3/assessments/complete",
         *("/v3/planning/" + name for name in ("reverse-budget", "cash-flow", "semester-draws", "compare-offers"))}


class Counters:
    def __init__(self):
        self.lock = Lock()
        self.requests = Counter()
        self.duration = Counter()
        self.invalid = Counter()

    def validation(self, errors):
        with self.lock:
            for error in errors:
                field = next((x for x in reversed(error["loc"]) if x in FIELDS), "application")
                self.invalid[field] += 1

    def snapshot(self):
        with self.lock:
            return {"scope": "current worker since startup", "policy_revision": product_policy.REVISION,
                    "requests": [{"route": route, "product": product, "status": status, "count": count,
                                  "mean_ms": round(self.duration[(route, product, status)] / count, 2)}
                                 for (route, product, status), count in sorted(self.requests.items())],
                    "validation_errors_by_field": dict(self.invalid)}


class PlanningMetrics:
    def __init__(self, app, counters):
        self.app, self.counters = app, counters

    async def __call__(self, scope, receive, send):
        path = scope.get("path")
        if scope["type"] != "http" or path not in PATHS:
            return await self.app(scope, receive, send)
        start, status = time.monotonic(), 500

        async def respond(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, respond)
        finally:
            product = scope.get("state", {}).get("metric_product")
            key = path, product if isinstance(product, str) and product in PRODUCTS else "unspecified", status
            with self.counters.lock:
                self.counters.requests[key] += 1
                self.counters.duration[key] += (time.monotonic() - start) * 1000
