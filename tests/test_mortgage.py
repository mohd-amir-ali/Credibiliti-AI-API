import math

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.research import MORTGAGE_MODEL
from training.train_mortgage_model import Loan, evaluate, month_number


def test_observation_horizon_and_missing_followup():
    first = month_number(b"201812")
    assert month_number(b"201901") == first + 1
    loan = Loan(first, (750, 35, 75))
    for month in range(24):
        loan.update(first + month, b"00", b"")
    loan.update(first - 1, b"03", b"")
    loan.update(first + 24, b"03", b"")
    assert loan.outcome() == 0
    loan.update(first + 23, b"03", b"")
    assert loan.outcome() == 1
    partial = Loan(first, (750, 35, 75))
    partial.update(first, b"XX", b"")
    partial.update(first + 1, b"03", b"")
    assert partial.outcome() is None
    partial.update(first, b"02", b"")
    assert partial.outcome() == 1


def test_voluntary_payoff_and_other_exits():
    loan = Loan(0, (750, 35, 75))
    loan.update(0, b"00", b"")
    loan.update(1, b"RA", b"09")
    assert loan.outcome() is None
    loan.update(1, b"00", b"01")
    assert loan.outcome() == 0


def test_metrics_with_ties():
    rows = [(i, 0, 0, i % 2) for i in range(10)]
    report = evaluate(rows, 0., [0., 0., 0.], 0.5)
    classification = report["classification"]
    assert classification["true_positives"] == classification["false_positives"] == 5
    assert classification["accuracy"] == 0.5 and classification["recall"] == 1.0
    assert report["roc_auc"] == 0.5
    assert report["brier_score"] == report["baseline_brier"] == 0.25


def test_mortgage_endpoint_and_shap():
    client = TestClient(create_app(api_key="", production=False))
    url = "/v2/research/mortgage/explain"
    profile = {"orig_credit_score": 740, "dti_pct": 30, "ltv_pct": 80}
    response = client.post(url, json=profile)
    assert response.status_code == 200
    result = response.json()
    shap = result["shap"]
    assert set(shap["values"]) == set(profile)
    logit = MORTGAGE_MODEL["intercept"] + sum(
        profile[k] * w for k, w in zip(MORTGAGE_MODEL["features"], MORTGAGE_MODEL["weights"])
    )
    assert shap["base_value"] + sum(shap["values"].values()) == pytest.approx(logit)
    assert result["probability"] == pytest.approx(1 / (1 + math.exp(-logit)))
    assert result["research_only"] and result["evaluation"]["test_vintage"] == 2022
    assert result["evaluation"]["calibration"]["observed"] == pytest.approx(884 / 49177)
    assert client.post(url, json={**profile, "orig_credit_score": 9999}).status_code == 422
    assert client.post(url, json={**profile, "dti_pct": 999}).status_code == 422
    assert client.post(url, json={**profile, "ltv_pct": 0}).status_code == 422


def test_mortgage_performance_report():
    client = TestClient(create_app(api_key="", production=False))
    report = client.get("/v2/research/mortgage/performance").json()
    for split, rows, events in [("train", 95309, 3426), ("test", 49177, 884)]:
        summary = report[split]["classification"]
        assert summary["threshold"] == 0.5
        assert summary["rows"] == rows and summary["events"] == events
        assert summary["false_negatives"] == events and summary["true_positives"] == 0
        assert summary["accuracy"] == summary["no_event_accuracy"] == (rows - events) / rows
    assert sum(report["preparation"][k] for k in ("excluded_features", "excluded_followup")) == 5514
