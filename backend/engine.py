"""Deterministic, versioned demonstration policy; no trained risk model."""
import math

from .models import Application, Loan, ScenarioRequest

POLICY = {
    "id": "illustrative-inr-1.0.0",
    "name": "Credibiliti illustrative affordability policy",
    "foir_limit_pct": 42.0,
    "credit_minimum": {"cibil": 680, "illustrative_850": 660},
    "utilization_limit_pct": 45.0,
    "minimum_employment_years": 1.0,
    "maximum_delinquencies_24m": 0,
    "scope": "All five checks must pass. Not a lender policy or regulatory standard.",
}
LIMITATIONS = [
    "Self-reported inputs are not verified with a bank or credit bureau.",
    "This is a simulation, not a loan offer, credit decision or approval probability.",
    "Monthly income means take-home income; debt means existing monthly loan and card repayments. Living costs are not assessed.",
    "APR is treated as a nominal annual interest rate for this illustration. Fees, insurance and variable rates are excluded.",
    "Co-applicant scenarios combine income and obligations only. Their credit history and lender acceptance are not assessed.",
    "Collateral coverage is descriptive and does not override the policy checks.",
]


def monthly_emi(loan: Loan) -> float:
    return amortized_payment(loan.loan_amount_inr, loan.interest_rate_apr, loan.loan_term_months)


def amortized_payment(principal, annual_rate, months):
    rate = annual_rate / 1200
    if rate == 0:
        return principal / months
    return principal * rate / -math.expm1(-months * math.log1p(rate))


def loan_metrics(loan: Loan) -> dict:
    payment = monthly_emi(loan)
    total = payment * loan.loan_term_months
    return {"monthly_emi_inr": round(payment, 2), "total_repayment_inr": round(total, 2),
            "total_interest_inr": round(total - loan.loan_amount_inr, 2)}


def evaluate(app: Application) -> dict:
    income = app.monthly_income_inr + app.coapplicant_monthly_income_inr
    debt = app.monthly_debt_inr + app.coapplicant_monthly_debt_inr
    payment = monthly_emi(app)
    foir = (debt + payment) / income * 100
    minimum_score = POLICY["credit_minimum"][app.score_scale]
    checks = []

    def check(code, label, observed, relation, threshold, passed, explanation):
        checks.append({"code": code, "label": label, "observed": observed,
                       "operator": relation, "threshold": threshold, "passed": passed,
                       "explanation": explanation})

    check("PAYMENT_BURDEN", "Monthly repayment burden", round(foir, 4), "<=", POLICY["foir_limit_pct"],
          foir <= POLICY["foir_limit_pct"] + 1e-9,
          f"Existing repayments plus this loan use {foir:.2f}% of the reported monthly income. This example policy permits up to 42%.")
    check("CREDIT_SCORE", "Reported credit score", app.credit_score, ">=", minimum_score, app.credit_score >= minimum_score,
          f"The reported score is {app.credit_score}; this example policy requires at least {minimum_score} on the selected scale. No bureau lookup or scale conversion was performed.")
    check("UTILIZATION", "Revolving credit utilization", app.revolving_utilization_pct, "<=", 45,
          app.revolving_utilization_pct <= 45,
          f"Reported utilization is {app.revolving_utilization_pct:g}%. The example limit is 45%; reducing this may require funds and a later bureau update.")
    check("EMPLOYMENT", "Employment or business tenure", app.employment_years, ">=", 1,
          app.employment_years >= 1,
          f"Reported tenure is {app.employment_years:g} years. This example policy requires one year; tenure is not changed by a scenario.")
    check("DELINQUENCIES", "Reported late payments in 24 months", app.delinquencies_24m, "==", 0,
          app.delinquencies_24m == 0,
          f"There are {app.delinquencies_24m} reported late payments. This example policy requires zero. Repaying a balance does not erase this history.")
    failed = [c["code"] for c in checks if not c["passed"]]
    metrics = loan_metrics(app) | {
        "combined_monthly_income_inr": round(income, 2),
        "existing_monthly_repayments_inr": round(debt, 2),
        "post_loan_foir_pct": round(foir, 4),
        "available_emi_inr": round(max(0, income * POLICY["foir_limit_pct"] / 100 - debt), 2),
        "monthly_payment_headroom_inr": round(income * .42 - debt - payment, 2),
        "remaining_income_before_living_costs_inr": round(income - debt - payment, 2),
        "collateral_coverage_pct": round(app.collateral_inr / app.loan_amount_inr * 100, 2),
    }
    return {
        "policy_id": POLICY["id"], "assessment_type": "illustrative_policy_simulation",
        "outcome": "meets_example_policy" if not failed else "does_not_meet_example_policy",
        "summary": "All five example policy checks pass. This does not establish lender approval." if not failed else f"{len(failed)} of five example policy checks need attention. Review the reasons before comparing scenarios.",
        "reason_codes": failed, "metrics": metrics, "checks": checks,
        "explainability": {
            "method": "exact_policy_checks_and_payment_decomposition",
            "is_shap": False, "is_trained_model": False,
            "description": "These contributions explain repayment burden, not credit-risk probability. Together they equal the unrounded post-loan FOIR.",
            "payment_contributions": [
                {"factor": "Existing applicant repayments", "percentage_points": app.monthly_debt_inr / income * 100},
                {"factor": "Existing co-applicant repayments", "percentage_points": app.coapplicant_monthly_debt_inr / income * 100},
                {"factor": "Proposed loan EMI", "percentage_points": payment / income * 100},
            ],
        },
        "limitations": LIMITATIONS,
    }


def scenarios(request: ScenarioRequest) -> dict:
    app = request.application
    baseline = evaluate(app)
    results = []

    def add(identifier, label, changes, assumptions):
        candidate = Application.model_validate(app.model_dump() | changes)
        assessment = evaluate(candidate)
        results.append({"id": identifier, "label": label,
                        "changes": {key: {"before": getattr(app, key), "after": value} for key, value in changes.items()},
                        "assumptions": assumptions, "assessment": assessment,
                        "delta": {key: round(assessment["metrics"][key] - baseline["metrics"][key], 2)
                                  for key in ("monthly_emi_inr", "total_interest_inr", "post_loan_foir_pct")}})

    income = app.monthly_income_inr + app.coapplicant_monthly_income_inr
    debt = app.monthly_debt_inr + app.coapplicant_monthly_debt_inr
    budget = income * .42 - debt
    if budget > 0:
        max_amount = math.floor(budget / monthly_emi(app) * app.loan_amount_inr * 100) / 100
        if 0 < max_amount < app.loan_amount_inr:
            add("smaller_loan", "Amount that fits the payment limit", {"loan_amount_inr": max_amount},
                ["Assumes the same rate and term are available for the smaller amount.", "Other failed checks may still prevent meeting the example policy."])
    if app.loan_term_months < 360:
        add("longer_term", "Extend the repayment period", {"loan_term_months": min(360, app.loan_term_months + 12)},
            ["Assumes the lender offers this term at the same rate.", "Lower monthly payments can increase total interest."])
    if request.reduced_monthly_debt_inr is not None:
        add("debt_reduction", "Reduce existing monthly repayments", {"monthly_debt_inr": request.reduced_monthly_debt_inr},
            ["Only valid after the repayment reduction actually takes effect.", "Settlement funds, penalties and replacement borrowing are not included; this is not free debt removal."])
    if request.coapplicant_monthly_income_inr is not None:
        add("coapplicant", "Include a co-applicant's cash flow", {
            "coapplicant_monthly_income_inr": request.coapplicant_monthly_income_inr,
            "coapplicant_monthly_debt_inr": request.coapplicant_monthly_debt_inr},
            ["Requires the person's consent and lender acceptance.", "Their credit history, age and other eligibility rules are not evaluated."])
    return {"policy_id": POLICY["id"], "baseline": baseline, "scenarios": results,
            "feasible_policy_scenarios": [x["id"] for x in results if not x["assessment"]["reason_codes"]],
            "note": "Every scenario is re-evaluated. Credit score, utilization, employment tenure and delinquency history remain unchanged. No scenario guarantees approval."}
