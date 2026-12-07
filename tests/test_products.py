import sqlite3
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.products import EXAMPLES, PRODUCTS, evaluate_product


@pytest.fixture
def api():
    with TestClient(create_app(api_key="", production=False), headers={"X-Credibiliti-Request": "workspace"}) as client:
        yield client


def submit(api, app, **overrides):
    return api.post("/v3/assessments/complete", json={"application":app, "objective":"smallest_change", "confirmed":True} | overrides)


@pytest.mark.parametrize("product", PRODUCTS)
def test_full_policy_gate_and_recalculation(api, product):
    app = EXAMPLES[product]
    preview = api.post("/v3/assessments/review", json=app)
    assert preview.status_code == 200 and "loan_status" not in preview.json()
    for invalid in [submit(api, app, confirmed=False), submit(api, dict(app, loan_term_months=0)),
                    api.post("/v3/assessments/complete", json={"application":app,"objective":"smallest_change"})]:
        assert invalid.status_code == 422 and "loan_status" not in invalid.json()
    result = submit(api, app).json()
    assert result["baseline"] == evaluate_product(PRODUCTS[product](**app))
    for option in result["alternatives"]:
        reevaluated = submit(api,app | option["changes"]).json()
        assert reevaluated["loan_status"] == "Approved"
        assert option["monthly_emi_inr"] == reevaluated["baseline"]["monthly_emi_inr"]


def test_student_parent_and_capitalization(api):
    app = EXAMPLES["education"]
    missing = {k:v for k,v in app.items() if k != "parent_income_inr"}
    assert submit(api,missing).status_code == 422
    assert submit(api,app | {"student_income_inr":50000}).status_code == 422
    base = submit(api,app).json()["baseline"]
    assert base["principal_inr"] == 900000
    assert base["details"]["pre_repayment_interest_inr"] == 225000
    assert base["details"]["repayment_balance_inr"] == 1125000
    paid = submit(api,app | {"study_interest":"pay_monthly"}).json()["baseline"]
    assert paid["details"]["study_payment_inr"] == 7500
    assert paid["details"]["repayment_balance_inr"] == 900000
    assert paid["total_interest_inr"] < base["total_interest_inr"]
    both = submit(api, app | {"payer":"both","student_income_inr":0,"student_debt_inr":0}).json()
    assert both["baseline"] == base


def test_product_constraints_and_conditional_bounds(api):
    home = EXAMPLES["home"] | {"down_payment_inr":0,"extra_cash_inr":0}
    assert submit(api,home).json()["loan_status"] == "Declined"
    home["extra_cash_inr"] = 1000000
    assert submit(api,home).json()["loan_status"] == "Conditional"
    vehicle = EXAMPLES["vehicle"] | {"interest_rate_apr":0}
    assert submit(api,vehicle).json()["baseline"]["total_interest_inr"] == 0
    cases = api.get("/v3/examples").json()
    assert [c["assessment"]["loan_status"] for c in cases] == ["Approved","Conditional","Declined"]
    for case in cases:
        assert case["assessment"] == submit(api,case["application"]).json()
    personal = EXAMPLES["personal"]
    interest_first = submit(api, personal, objective="lowest_interest").json()["alternatives"]
    principal_first = submit(api, personal, objective="smallest_change").json()["alternatives"]
    payment_first = submit(api, personal, objective="lowest_payment").json()["alternatives"]
    assert len(interest_first) == len(principal_first) == len(payment_first) == 2
    assert interest_first[0]["total_interest_inr"] < interest_first[1]["total_interest_inr"]
    assert principal_first[0]["principal_inr"] > principal_first[1]["principal_inr"]
    assert payment_first[0]["monthly_emi_inr"] <= payment_first[1]["monthly_emi_inr"]


def test_one_paisa_shortfall_and_confirmed_funds(api):
    app = EXAMPLES["home"] | {"price_inr": 5000000, "down_payment_inr": 999999.99,
                              "extra_cash_inr": .01, "monthly_income_inr": 900000}
    assert submit(api, app | {"extra_cash_inr": 0}).json()["loan_status"] == "Declined"
    result = submit(api, app).json()
    assert result["loan_status"] == "Conditional"
    assert "₹40,00,000.01" in result["reason"]
    for option in result["alternatives"]:
        assert option["changes"]["extra_cash_inr"] == 0
        assert option["changes"]["down_payment_inr"] == 1000000
        assert submit(api, app | option["changes"]).json()["loan_status"] == "Approved"
    for value in [.001, 999999999.999]:
        assert submit(api, app | {"extra_cash_inr": value}).status_code == 422


def test_legacy_and_product_snapshots_restore(tmp_path):
    directory = tmp_path/"workspace"
    backup = tmp_path/"backup.sqlite3"
    record = "/v2/product-reports/"+str(uuid4())
    read = record.replace("product-reports","assessments")
    headers={"X-Credibiliti-Request":"workspace"}
    credentials={"username":"test_client","password":"test-only-long-phrase"}
    payload={"application":EXAMPLES["education"],"confirmed":True,"objective":"lowest_payment"}
    legacy_path = "/v2/assessments/" + str(uuid4())
    legacy_application = dict(monthly_income_inr=65000, monthly_debt_inr=5000, loan_amount_inr=500000,
                              loan_term_months=36, interest_rate_apr=10, credit_score=740,
                              revolving_utilization_pct=20, employment_years=3, delinquencies_24m=0)
    def client():
        return TestClient(create_app(api_key="", production=False, data_dir=directory), headers=headers)
    with client() as c:
        assert c.put(record,json=payload).status_code == 401
        c.post("/v2/auth/register",json=credentials).raise_for_status()
        c.put(legacy_path, json=legacy_application).raise_for_status()
        c.put(legacy_path + "/name", json={"name":"Earlier assessment"}).raise_for_status()
        legacy = c.get(legacy_path).json()
        assert legacy["assessment"] == c.post("/v1/eligibility", json=legacy_application).json()
        c.put(record,json=payload).raise_for_status()
        c.put(read+"/name",json={"name":"Course funding"}).raise_for_status()
        c.put(record,json=payload).raise_for_status()
        assert c.put(record,json=payload | {"objective":"lowest_interest"}).status_code == 409
        original=c.get(read).json()
        assert original["assessment"] == c.post("/v3/assessments/complete",json=payload).json()
        with sqlite3.connect(directory/"workspace.sqlite3") as db, sqlite3.connect(backup) as destination:
            db.backup(destination)
        c.delete(read).raise_for_status()
        c.delete(legacy_path).raise_for_status()
        assert c.get(read).status_code == 404
        assert c.get(legacy_path).status_code == 404
    with sqlite3.connect(backup) as source, sqlite3.connect(directory/"workspace.sqlite3") as destination:
        source.backup(destination)
    with client() as c:
        c.post("/v2/auth/login",json=credentials).raise_for_status()
        assert c.get(read).json() == original
        assert c.get(legacy_path).json() == legacy
        assert {item["name"] for item in c.get("/v2/assessments").json()} == {"Earlier assessment", "Course funding"}
        c.post("/v2/auth/logout", json={}).raise_for_status()
        c.post("/v2/auth/register", json=credentials | {"username":"another_client"}).raise_for_status()
        assert c.get(read).status_code == c.get(legacy_path).status_code == 404


def test_documented_parent_walkthrough(api):
    paths = api.get("/openapi.json").json()["paths"]
    def examples(path):
        return paths[path]["post"]["requestBody"]["content"]["application/json"]["examples"]
    review = "/v3/assessments/review"
    values = [item["value"] for item in examples(review).values()]
    assert api.post(review, json=values[0]).json()["stage"] == "ready_for_review"
    assert api.post(review, json=values[1]).status_code == 422
    complete_path = "/v3/assessments/complete"
    full = next(iter(examples(complete_path).values()))["value"]
    assert full["application"] == values[0]
    assert api.post(complete_path, json=full).json()["loan_status"] == "Approved"


def test_report_lineage_and_source(api):
    root, child = map(str, (uuid4(),uuid4()))
    record = "/v2/product-reports/"
    snapshot = "/v2/assessments/"
    app = EXAMPLES["personal"]
    def payload(application, **kwargs):
        return dict(application=application, confirmed=True, objective="smallest_change", source="fictional", **kwargs)
    def register(name):
        api.post("/v2/auth/register", json={"username":name,"password":"fictional-testing-password"}).raise_for_status()
    register("revision_owner")
    api.put(record+root, json=payload(app)).raise_for_status()
    before = api.get(snapshot+root).json()
    revised = app | before["assessment"]["alternatives"][0]["changes"]
    data = payload(revised, previous_id=root)
    assert api.put(record+child, json=data | {"source":"personal"}).status_code == 422
    api.put(record+child, json=data).raise_for_status()
    api.put(record+child, json=data).raise_for_status()
    after = api.get(snapshot+child).json()
    assert after["revision"] == 2 and after["previous_status"] == "Conditional"
    assert after["assessment"]["loan_status"] == "Approved"
    assert after["changes"]["loan_amount_inr"] == [app["loan_amount_inr"],revised["loan_amount_inr"]]
    assert api.get(snapshot+root).json() == before
    assert api.put(record+child, json=data | {"previous_id":None}).status_code == 409
    api.post("/v2/auth/logout", json={}).raise_for_status()
    register("different_owner")
    assert api.put(record+str(uuid4()), json=data).status_code == 404
    assert api.get(snapshot+child).status_code == 404
