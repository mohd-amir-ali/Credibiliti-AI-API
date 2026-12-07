"""Offline inference and exact interventional SHAP for the mortgage and historical card models."""
import json
import math
from pathlib import Path

from pydantic import Field

from .models import StrictModel

MODEL = json.loads(Path(__file__).with_name("card_model.json").read_text())
MORTGAGE_MODEL = json.loads(Path(__file__).with_name("mortgage_model.json").read_text())


class MortgageProfile(StrictModel):
    orig_credit_score: int = Field(ge=300, le=850, description="US credit score at origination")
    dti_pct: int = Field(ge=0, le=65, description="Original total debt-to-income ratio, percent")
    ltv_pct: int = Field(ge=6, le=105, description="Original loan-to-value ratio, percent")


class CardHistory(StrictModel):
    latest_delay: int = Field(ge=0, le=3, description="Latest payment delay in months, capped at 3")
    previous_delay: int = Field(ge=0, le=3, description="Prior month's delay, capped at 3")
    older_delayed_months: int = Field(ge=0, le=4, description="Count of delayed months in the preceding four")


def _explain(profile, model, target):
    base = model["intercept"] + sum(w*m for w, m in zip(model["weights"], model["training_means"]))
    values = {name: weight * (getattr(profile, name) - mean)
              for name, weight, mean in zip(model["features"], model["weights"], model["training_means"])}
    log_odds = base + sum(values.values())
    return {"model_id": model["id"], "target": target, "research_only": True,
            "probability": 1 / (1 + math.exp(-log_odds)), "log_odds": log_odds,
            "shap": {"method": "exact_interventional_linear", "units": "log odds",
                     "background": "training cohort", "base_value": base, "values": values},
            "evaluation": {k: model[k] for k in ("train_rows", "test_rows", "roc_auc", "brier_score")}}


def explain(history: CardHistory):
    return _explain(history, MODEL, "next_month_card_default")


def explain_mortgage(profile: MortgageProfile):
    result = _explain(profile, MORTGAGE_MODEL, MORTGAGE_MODEL["target"])
    result["population"] = "US single-family mortgages in the Freddie Mac Standard annual samples"
    result["evaluation"].update(training_vintages=[2018, 2019], test_vintage=2022,
                                calibration=MORTGAGE_MODEL["calibration"],
                                baseline_brier=MORTGAGE_MODEL["baseline_brier"])
    return result


def mortgage_performance():
    keys = ("classification", "roc_auc", "brier_score", "calibration")
    counts = ("originations", "excluded_features", "excluded_followup")
    return {
        "model_id": MORTGAGE_MODEL["id"],
        "train": MORTGAGE_MODEL["training_evaluation"],
        "test": {key: MORTGAGE_MODEL[key] for key in keys},
        "preparation": {key: sum(v[key] for v in MORTGAGE_MODEL["vintages"].values())
                        for key in counts},
    }
