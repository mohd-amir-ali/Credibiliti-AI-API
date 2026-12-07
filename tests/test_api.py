import math
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend.models import Application
from backend.engine import evaluate, monthly_emi

BASE = dict(monthly_income_inr=100000, monthly_debt_inr=20000, loan_amount_inr=1200000,
            loan_term_months=48, interest_rate_apr=12, credit_score=720, score_scale="cibil",
            revolving_utilization_pct=30, employment_years=3, delinquencies_24m=0, collateral_inr=0)


@pytest.fixture
def client():
    with TestClient(create_app(api_key="", public_demo=False, production=False)) as client:
        yield client


def test_assessment_explains_actual_policy_outcome(client):
    response = client.post("/v1/eligibility", json=BASE)
    assert response.status_code == 200
    result = response.json()
    assert result["outcome"] == "does_not_meet_example_policy"
    assert result["reason_codes"] == ["PAYMENT_BURDEN"]
    assert len(result["checks"]) == 5
    components = result["explainability"]["payment_contributions"]
    assert sum(x["percentage_points"] for x in components) == pytest.approx(result["metrics"]["post_loan_foir_pct"], abs=.0001)
    assert result["explainability"]["is_shap"] is False
    assert "probability" not in result
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"]


@pytest.mark.parametrize("field,value", [
    ("loan_term_months", 0), ("loan_term_months", 361), ("loan_term_months", 1.5),
    ("loan_amount_inr", 0), ("monthly_income_inr", 0), ("monthly_debt_inr", -1),
    ("interest_rate_apr", -1), ("interest_rate_apr", 61), ("credit_score", 901),
    ("credit_score", True), ("credit_score", "720"), ("delinquencies_24m", -1),
    ("employment_years", 61), ("revolving_utilization_pct", 101), ("score_scale", "unknown"),
    ("pan", "PRIVATE_IDENTIFIER"), ("monthly_income_inr", None)
])
def test_invalid_inputs_are_rejected_without_echoing_values(client, field, value):
    response = client.post("/v1/eligibility", json=BASE | {field:value})
    assert response.status_code == 422
    assert "PRIVATE_IDENTIFIER" not in response.text
    assert "input" not in response.json()["errors"][0]


@pytest.mark.parametrize("special", ["NaN", "Infinity", "-Infinity"])
def test_nonfinite_numbers_rejected(client, special):
    import json
    body = json.dumps(BASE).replace('"monthly_income_inr": 100000', '"monthly_income_inr": '+special)
    assert client.post("/v1/eligibility", content=body, headers={"Content-Type":"application/json"}).status_code == 422


def test_zero_interest_and_known_emi(client):
    result = client.post("/v1/emi", json={"loan_amount_inr":120000,"loan_term_months":12,"interest_rate_apr":0}).json()
    assert result == {"monthly_emi_inr":10000,"total_repayment_inr":120000,"total_interest_inr":0}
    result = client.post("/v1/emi", json={"loan_amount_inr":100000,"loan_term_months":12,"interest_rate_apr":12}).json()
    assert result["monthly_emi_inr"] == 8884.88


def test_exact_policy_boundary(client):
    data = BASE | {"loan_amount_inr":264000, "interest_rate_apr":0, "loan_term_months":12}
    result = client.post("/v1/eligibility", json=data).json()
    assert result["metrics"]["post_loan_foir_pct"] == 42
    assert result["outcome"] == "meets_example_policy"
    result = client.post("/v1/eligibility", json=data | {"loan_amount_inr":264001}).json()
    assert "PAYMENT_BURDEN" in result["reason_codes"]


def test_850_scale_is_not_converted(client):
    assert client.post("/v1/eligibility", json=BASE | {"score_scale":"illustrative_850","credit_score":860}).status_code == 422
    result = client.post("/v1/eligibility", json=BASE | {"score_scale":"illustrative_850","credit_score":660}).json()
    assert result["checks"][1]["observed"] == 660
    assert result["checks"][1]["threshold"] == 660


def test_scenarios_change_only_feasible_fields_and_show_tradeoffs(client):
    response = client.post("/v1/scenarios", json={"application":BASE, "reduced_monthly_debt_inr":10000,
                           "coapplicant_monthly_income_inr":50000,"coapplicant_monthly_debt_inr":5000})
    assert response.status_code == 200
    data = response.json()
    assert len(data["scenarios"]) == 4
    for item in data["scenarios"]:
        candidate = BASE | {key:value["after"] for key,value in item["changes"].items()}
        assert item["assessment"] == evaluate(Application(**candidate))
        assert not {"credit_score", "delinquencies_24m", "employment_years", "revolving_utilization_pct"} & item["changes"].keys()
    longer = next(s for s in data["scenarios"] if s["id"] == "longer_term")
    assert longer["delta"]["monthly_emi_inr"] < 0
    assert longer["delta"]["total_interest_inr"] > 0
    smaller = next(s for s in data["scenarios"] if s["id"] == "smaller_loan")
    assert "PAYMENT_BURDEN" not in smaller["assessment"]["reason_codes"]


def test_historical_failures_cannot_be_cured_by_loan_changes(client):
    result = client.post("/v1/scenarios", json={"application":BASE | {"credit_score":550,"delinquencies_24m":2}}).json()
    assert result["feasible_policy_scenarios"] == []
    for scenario in result["scenarios"]:
        assert {"CREDIT_SCORE", "DELINQUENCIES"} <= set(scenario["assessment"]["reason_codes"])


@pytest.mark.parametrize("extra", [
    {"reduced_monthly_debt_inr":21000}, {"reduced_monthly_debt_inr":-1},
    {"coapplicant_monthly_income_inr":50000}, {"coapplicant_monthly_debt_inr":0},
    {"credit_score":850}, {"delinquencies_24m":0}
])
def test_invalid_scenarios(client, extra):
    assert client.post("/v1/scenarios", json={"application":BASE} | extra).status_code == 422


def test_no_payment_budget_has_no_invented_small_loan(client):
    data = client.post("/v1/scenarios", json={"application":BASE | {"monthly_debt_inr":90000}}).json()
    assert "smaller_loan" not in [s["id"] for s in data["scenarios"]]
    assert not data["feasible_policy_scenarios"]


def test_combined_obligations_are_included(client):
    data = BASE | {"coapplicant_monthly_income_inr":50000,"coapplicant_monthly_debt_inr":10000}
    result = client.post("/v1/eligibility", json=data).json()
    assert result["metrics"]["combined_monthly_income_inr"] == 150000
    assert result["metrics"]["existing_monthly_repayments_inr"] == 30000
    assert client.post("/v1/eligibility", json=BASE | {"coapplicant_monthly_debt_inr":10000}).status_code == 422


def test_api_key_is_enforced():
    key = "a-test-only-key-" + "x"*32
    with TestClient(create_app(api_key=key, production=True)) as client:
        assert client.get("/health").status_code == 200
        assert client.post("/v1/eligibility", json=BASE).status_code == 401
        assert client.get("/v1/policy", headers={"X-API-Key":"wrong"}).status_code == 401
        assert client.post("/v1/eligibility", json=BASE, headers={"X-API-Key":key}).status_code == 200
        assert key not in client.get("/openapi.json").text


def test_production_requires_explicit_access_choice():
    with pytest.raises(RuntimeError): create_app(api_key="", production=True, public_demo=False)
    with pytest.raises(RuntimeError): create_app(api_key="short", production=True)
    create_app(api_key="", production=True, public_demo=True)


def test_body_limits_json_errors_and_no_private_static_files(client):
    assert client.post("/v1/eligibility", content="x"*17000, headers={"Content-Type":"application/json"}).status_code == 413
    assert client.post("/v1/eligibility", content="{}").status_code == 415
    assert client.post("/v1/eligibility", content="{bad", headers={"Content-Type":"application/json"}).status_code == 422
    for path in ("/.env", "/backend/main.py", "/pyproject.toml", "/assets/../backend/main.py"):
        assert client.get(path).status_code == 404


def test_rate_limit_ignores_spoofed_forwarded_for():
    with TestClient(create_app(api_key="", production=False, rate_limit=2)) as client:
        assert client.get("/v1/policy").status_code == 200
        assert client.get("/v1/policy").status_code == 200
        response = client.get("/v1/policy", headers={"X-Forwarded-For":"1.2.3.4"})
        assert response.status_code == 429
        assert response.headers["Retry-After"] == "60"


def test_documented_routes_and_web_assets(client):
    schema = client.get("/openapi.json").json()
    assert {p for p in schema["paths"] if not p.startswith(("/v2/","/v3/"))} == {"/ops/metrics","/health","/v1/policy","/v1/emi","/v1/eligibility","/v1/scenarios"}
    assert schema["components"]["schemas"]["Application"]["additionalProperties"] is False
    page = client.get("/")
    assert page.status_code == 200
    assert "script-src 'self'" in page.headers["content-security-policy"]
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/assets/styles.css").status_code == 200


def test_smaller_loans_never_increase_payment_burden():
    for apr in (0, .000001, 5, 12, 60):
        for term in (1, 12, 60, 360):
            app = Application(**(BASE | {"interest_rate_apr":apr,"loan_term_months":term}))
            reduced = Application(**(app.model_dump() | {"loan_amount_inr":app.loan_amount_inr / 2}))
            assert monthly_emi(reduced) == pytest.approx(monthly_emi(app) / 2)
            assert math.isfinite(monthly_emi(app))


def test_demo_cases_have_verified_outcomes_and_capacity(client):
    cases = client.get("/v2/demo/cases").json()
    assert [c["status"] for c in cases] == ["Approved", "Conditional", "Declined"]
    for case in cases:
        assert case["comparison"]["baseline"] == client.post("/v1/eligibility", json=case["application"]).json()
    renovation = cases[1]["comparison"]
    assert renovation["baseline"]["metrics"]["available_emi_inr"] == 22000
    smaller = next(option for option in renovation["scenarios"] if option["id"] == "smaller_loan")
    assert smaller["assessment"]["reason_codes"] == []
    assert cases[2]["comparison"]["feasible_policy_scenarios"] == []
    assert client.get("/assets/crest.svg").headers["content-type"].startswith("image/svg+xml")
