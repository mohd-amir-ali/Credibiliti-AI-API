"""Fictional profiles for the public case gallery, evaluated by the live policy."""
from .engine import scenarios
from .models import Application, ScenarioRequest


def case_gallery():
    common = dict(monthly_income_inr=100000, monthly_debt_inr=20000, loan_amount_inr=1200000,
                  loan_term_months=48, interest_rate_apr=12, credit_score=720, score_scale="cibil",
                  revolving_utilization_pct=30, employment_years=3, delinquencies_24m=0)
    profiles = [
        ("commuter", "A commuter’s first car", dict(loan_amount_inr=560000, monthly_debt_inr=9000)),
        ("renovation", "A home renovation", {}),
        ("equipment", "A studio equipment loan", dict(loan_amount_inr=450000, monthly_income_inr=72000,
                                                     monthly_debt_inr=8000, delinquencies_24m=2)),
    ]
    cases = []
    for identifier, title, changes in profiles:
        application = Application(**(common | changes))
        result = scenarios(ScenarioRequest(application=application))
        status = "Approved"
        if result["baseline"]["reason_codes"]:
            status = "Conditional" if result["feasible_policy_scenarios"] else "Declined"
        cases.append({"id": identifier, "title": title, "status": status,
                      "application": application.model_dump(), "comparison": result})
    return cases
