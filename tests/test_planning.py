import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.products import EXAMPLES


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("CREDIBILITI_METRICS_KEY", "operations-test-key")
    with TestClient(create_app(api_key="", production=False), headers={"X-Credibiliti-Request": "workspace"}) as client:
        yield client


def test_reverse_and_staged_draws(client):
    reverse = {"monthly_payment_inr": 1000, "interest_rate_apr": 0, "loan_term_months": 10, "funding_target_inr": 15000}
    assert client.post("/v3/planning/reverse-budget", json=reverse).json() == {
        "supported_principal_inr": 10000, "funding_gap_inr": 5000}
    plan = {"course_months": 6, "grace_months": 1, "interest_rate_apr": 12, "loan_term_months": 12,
            "draws": [{"month": 1, "amount_inr": 10000}, {"month": 5, "amount_inr": 20000}]}
    response = client.post("/v3/planning/semester-draws", json=plan).json()
    assert response["monthly_study_interest_inr"] == [100]*4 + [300]*3
    assert response["study_interest_inr"] == 1300
    assert response["capitalized_balance_inr"] == 31300
    assert response["pay_monthly_total_inr"] < response["capitalized_total_inr"]
    for month in (1, 7):
        plan["draws"][1]["month"] = month
        assert client.post("/v3/planning/semester-draws", json=plan).status_code == 422


@pytest.mark.parametrize("product", EXAMPLES)
def test_two_offers_share_project_and_fees_count_once(client, product):
    app = EXAMPLES[product]
    cost = app.get("price_inr") or (1000000 if product == "education" else app["loan_amount_inr"])
    amount = cost - 120000
    offer = {"principal_inr": amount, "loan_term_months": 48, "interest_rate_apr": 0, "fee_inr": 10000, "fee_treatment": "upfront"}
    payload = {"application": app, "project_cost_inr": cost, "confirmed": True, "offer_a": offer,
               "offer_b": offer | {"fee_treatment": "deducted", "fee_inr": 12000}}
    res = client.post("/v3/planning/compare-offers", json=payload)
    assert res.status_code == 200, res.text
    a,b = res.json().values()
    assert a["net_disbursement_inr"] == amount and b["net_disbursement_inr"] == amount-12000
    assert b["cash_today_inr"] == 132000 and a["cash_today_inr"] == 130000
    assert b["total_project_cost_inr"] == cost + 12000
    assert a["loan_status"] in ("Approved", "Conditional", "Declined")
    assert client.post("/v3/planning/compare-offers", json=payload | {"confirmed": False}).status_code == 422


def test_private_budget_and_metrics(client):
    app = EXAMPLES["personal"] | {"loan_amount_inr": 12000, "interest_rate_apr": 0, "loan_term_months": 12,
                                  "monthly_income_inr": 10000, "monthly_debt_inr": 1000}
    plan = {"application": app, "essentials_inr": 4000, "monthly_cushion_inr": 1000, "opening_reserve_inr": 3000,
            "shock_months": 3, "income_drop_pct": 50}
    result = client.post("/v3/planning/cash-flow", json=plan).json()
    assert result["normal_monthly_remainder_inr"] == 3000
    assert result["stressed_monthly_remainder_inr"] == -2000
    assert result["first_shortfall"] == {"month": 2, "shortfall_inr": 1000}
    invalid = {"application": {"product": "private-value", "sensitive-name": 43210}}
    assert client.post("/v3/planning/cash-flow", json=invalid).status_code == 422
    assert client.get("/ops/metrics").status_code == 403
    r = client.get("/ops/metrics", headers={"X-Metrics-Key":"operations-test-key"})
    metrics = r.json()
    assert "private-value" not in r.text and "sensitive-name" not in r.text and "43210" not in r.text
    assert {row["product"]: row["status"] for row in metrics["requests"]} == {"personal":200, "unspecified":422}
    assert metrics["validation_errors_by_field"]["essentials_inr"] == 1


def test_private_worksheet(client, tmp_path):
    case = client.get("/v3/examples").json()[0]
    key = case["assessment"]["baseline"]["checks"][0]["rule_id"]
    url = "/v2/bank/worksheets/" + case["id"]
    creds = {"username":"worksheet_one", "role":"bank", "password":"test-only-password"}
    assert client.get(url).status_code == 401
    assert client.post("/v2/auth/register", json=creds).status_code == 201
    worksheet = {"status":"needs_clarification", "notes":{key:"Ask about operating costs"}}
    assert client.put(url,json=worksheet).json() == worksheet
    assert client.get(url).json() == worksheet
    assert client.get("/v2/bank/worksheets").json() == {case["id"]:"needs_clarification"}
    assert client.put(url,json=worksheet | {"notes":{"unknown":"test"}}).status_code == 422
    assert client.get("/v2/bank/reviews").json() == []
    assert client.put("/v2/bank/reviews/"+case["id"],json={}).is_success
    assert client.get(url).json()["status"] == "reviewed"
    with sqlite3.connect(tmp_path/"workspace"/"workspace.sqlite3") as db:
        assert b"operating costs" not in db.execute("SELECT notes FROM worksheets").fetchone()[0]
    client.post("/v2/auth/logout")
    assert client.post("/v2/auth/register",json=creds | {"username":"worksheet_two"}).is_success
    assert client.get(url).json() == {"status":"in_progress","notes":{}}


@pytest.mark.parametrize(("product", "extra", "difference"), [
    ("education", {"graduate_income_inr": 24000}, 24000),
    ("business", {}, 45000),
])
def test_product_specific_cash_shocks_leave_policy_unchanged(client, product, extra, difference):
    app = EXAMPLES[product]
    request = {"application": app, "confirmed": True, "objective": "smallest_change"}
    policy = client.post("/v3/assessments/complete", json=request).json()
    plan = {"application": app, "essentials_inr": 0, "monthly_cushion_inr": 0,
            "opening_reserve_inr": 0, "shock_months": 3, "income_drop_pct": 0, **extra}
    result = client.post("/v3/planning/cash-flow", json=plan).json()
    assert result["normal_monthly_remainder_inr"] - result["stressed_monthly_remainder_inr"] == pytest.approx(difference)
    assert client.post("/v3/assessments/complete", json=request).json() == policy
