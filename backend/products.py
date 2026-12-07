"""INR illustrative product policies. Monthly payment calculations use original, unrounded inputs."""
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, model_validator

from . import product_policy as policy
from .catalogue_fields import field_metadata
from .engine import amortized_payment
from .models import StrictModel


def require_paise(value: float) -> float:
    if value != round(value, 2):
        raise ValueError("Enter rupee amounts to at most two decimal places.")
    return value


Money = Annotated[float, Field(ge=0, le=1_000_000_000, multiple_of=.01), AfterValidator(require_paise)]
PositiveMoney = Annotated[float, Field(ge=.01, le=1_000_000_000, multiple_of=.01), AfterValidator(require_paise)]


class Terms(StrictModel):
    loan_term_months: int = Field(ge=1, le=360, title="Repayment term (months)")
    interest_rate_apr: float = Field(ge=0, le=60, title="Annual interest rate (%)")


class Household(Terms):
    monthly_income_inr: PositiveMoney = Field(title="Monthly take-home income (₹)")
    monthly_debt_inr: Money = Field(title="Existing monthly repayments (₹)")


class Personal(Household):
    product: Literal["personal"]
    loan_amount_inr: PositiveMoney = Field(title="Requested principal (₹)")
    credit_score: int = Field(ge=300, le=900, title="Reported CIBIL score")
    employment_years: float = Field(ge=0, le=60, title="Employment or business tenure (years)")
    utilization_pct: float = Field(ge=0, le=100, title="Revolving credit utilization (%)")
    late_payments: int = Field(ge=0, le=100, title="Late payments in the last 24 months")


class Purchase(Household):
    price_inr: PositiveMoney = Field(title="Purchase price (₹)")
    down_payment_inr: Money = Field(title="Planned down payment (₹)")
    extra_cash_inr: Money = Field(title="Additional cash available for a down payment (₹, enter 0 if none)")

    @model_validator(mode="after")
    def financing_needed(self):
        if self.down_payment_inr >= self.price_inr:
            raise ValueError("Down payment must be less than purchase price.")
        return self


class Home(Purchase):
    product: Literal["home"]
    price_inr: PositiveMoney = Field(title="Property purchase price (₹)")


class Vehicle(Purchase):
    product: Literal["vehicle"]
    price_inr: PositiveMoney = Field(title="On-road vehicle price (₹)")


class Education(Terms):
    product: Literal["education"]
    applicant: Literal["student", "parent_or_guardian"] = Field(title="Who is filling in this application?")
    borrower_structure: Literal["student_borrower", "student_and_parent_joint_borrowers"] = Field(title="Borrower arrangement for the selected scheme")
    student_employment: Literal["studying_without_employment", "employed", "self_employed"] = Field(title="Student’s current employment status")
    payer: Literal["student", "parent_or_guardian", "both"] = Field(title="Whose income supports repayment?")
    student_income_inr: Money | None = Field(None, title="Student monthly take-home income (₹, zero if unemployed)")
    student_debt_inr: Money | None = Field(None, title="Student existing monthly repayments (₹)")
    parent_income_inr: Money | None = Field(None, title="Parent or guardian monthly take-home income (₹)")
    parent_debt_inr: Money | None = Field(None, title="Parent or guardian existing monthly repayments (₹)")
    course_cost_inr: PositiveMoney = Field(title="Total course and eligible living costs (₹)")
    scholarship_inr: Money = Field(title="Confirmed scholarship (₹)")
    contribution_inr: Money = Field(title="Planned family contribution (₹)")
    extra_cash_inr: Money = Field(title="Additional confirmed funds available (₹, enter 0 if none)")
    course_months: int = Field(ge=1, le=120, title="Course duration (months)")
    grace_months: int = Field(ge=0, le=36, title="Grace period after course (months)")
    study_interest: Literal["pay_monthly", "add_to_balance"] = Field(title="Interest during study and grace period")

    @model_validator(mode="after")
    def check_education(self):
        for who, roles in [("student", ("student", "both")), ("parent", ("parent_or_guardian", "both"))]:
            for suffix in ("income_inr", "debt_inr"):
                supplied = getattr(self, f"{who}_{suffix}") is not None
                if supplied != (self.payer in roles):
                    raise ValueError("Provide income and repayments only for the selected payer(s).")
        if financed(self) <= 0:
            raise ValueError("Course costs must exceed the confirmed funding.")
        return self


class Business(Terms):
    product: Literal["business"]
    purpose: Literal["equipment", "expansion", "working_capital"] = Field(title="Purpose of the business term loan")
    loan_amount_inr: PositiveMoney = Field(title="Requested term loan (₹)")
    revenue_inr: PositiveMoney = Field(title="Typical monthly revenue (₹)")
    weak_revenue_inr: Money = Field(title="Revenue in a weaker month (₹)")
    operating_cost_inr: Money = Field(title="Monthly operating costs before debt payments (₹)")
    monthly_debt_inr: Money = Field(title="Existing business debt payments per month (₹)")

    @model_validator(mode="after")
    def weak_month(self):
        if self.weak_revenue_inr > self.revenue_inr:
            raise ValueError("Weaker-month revenue cannot exceed typical revenue.")
        return self


Product = Annotated[Education | Personal | Home | Vehicle | Business, Field(discriminator="product")]
PRODUCTS = {"education": Education, "personal": Personal, "home": Home, "vehicle": Vehicle, "business": Business}
DESCRIPTIONS = {
    "education": "Course funding, repayment timing and who will pay.",
    "personal": "Monthly budget, credit history and requested principal.",
    "home": "Property price, down payment and a rate-rise scenario.",
    "vehicle": "On-road price, financing share and monthly instalment.",
    "business": "Term finance against typical and weaker-month cash flow.",
}
MAX_TERM = policy.MAX_TERM
Objective = Literal["smallest_change", "lowest_payment", "lowest_interest"]


class Completion(StrictModel):
    application: Product
    objective: Objective
    confirmed: bool

    @model_validator(mode="after")
    def confirmed_review(self):
        if not self.confirmed:
            raise ValueError("Review the figures and complete the full policy assessment to reveal loan status.")
        return self


class ReviewSummary(StrictModel):
    product: str
    policy_id: str
    principal_inr: float
    stage: Literal["ready_for_review"]


class Check(StrictModel):
    code: str
    passed: bool
    explanation: str
    rule_id: str
    label: str
    observed: float
    threshold: float
    unit: str
    operator: str
    policy_revision: str
    effective_from: str


class Figures(StrictModel):
    principal_inr: float
    monthly_emi_inr: float
    total_interest_inr: float
    monthly_budget_inr: float
    monthly_gap_inr: float
    details: dict[str, float | int]
    checks: list[Check]


class Alternative(StrictModel):
    changes: dict[str, float | int]
    principal_inr: float
    term_months: int
    monthly_emi_inr: float
    total_interest_inr: float


class Decision(StrictModel):
    deciding_rule_id: str
    product: str
    policy_id: str
    loan_status: Literal["Approved", "Conditional", "Declined"]
    assessment_type: Literal["illustrative_policy"]
    reason: str
    baseline: Figures
    alternatives: list[Alternative]
    objective: Objective


def policy_id(product):
    return f"illustrative-inr-{product}-{policy.REVISION}"


EXAMPLES = {'education': {'product': 'education',
               'applicant': 'student',
               'borrower_structure': 'student_and_parent_joint_borrowers',
               'student_employment': 'studying_without_employment',
               'payer': 'parent_or_guardian',
               'parent_income_inr': 85000,
               'parent_debt_inr': 12000,
               'course_cost_inr': 1200000,
               'scholarship_inr': 200000,
               'contribution_inr': 100000,
               'extra_cash_inr': 0,
               'course_months': 24,
               'grace_months': 6,
               'study_interest': 'add_to_balance',
               'interest_rate_apr': 10,
               'loan_term_months': 84},
 'personal': {'product': 'personal',
              'loan_amount_inr': 1200000,
              'monthly_income_inr': 100000,
              'monthly_debt_inr': 20000,
              'credit_score': 720,
              'employment_years': 3,
              'utilization_pct': 30,
              'late_payments': 0,
              'interest_rate_apr': 12,
              'loan_term_months': 48},
 'home': {'product': 'home',
          'price_inr': 5000000,
          'down_payment_inr': 1000000,
          'extra_cash_inr': 200000,
          'monthly_income_inr': 130000,
          'monthly_debt_inr': 8000,
          'interest_rate_apr': 8,
          'loan_term_months': 240},
 'vehicle': {'product': 'vehicle',
             'price_inr': 700000,
             'down_payment_inr': 140000,
             'extra_cash_inr': 0,
             'monthly_income_inr': 100000,
             'monthly_debt_inr': 9000,
             'interest_rate_apr': 12,
             'loan_term_months': 48},
 'business': {'product': 'business',
              'purpose': 'equipment',
              'revenue_inr': 160000,
              'weak_revenue_inr': 115000,
              'operating_cost_inr': 65000,
              'monthly_debt_inr': 10000,
              'loan_amount_inr': 600000,
              'interest_rate_apr': 14,
              'loan_term_months': 48}}


def catalogue():
    return [{"id": key, "description": DESCRIPTIONS[key], "policy_id": policy_id(key),
             "policy_revision": policy.REVISION, "effective_from": policy.EFFECTIVE_FROM,
             "fields": field_metadata(key, model.model_json_schema()["properties"]), "max_policy_term": MAX_TERM[key], "schema": model.model_json_schema(), "example": EXAMPLES[key]}
            for key, model in PRODUCTS.items()]


def amount(value):
    rupees, paise = divmod(round(abs(value) * 100), 100)
    digits = str(rupees)
    leading, last = digits[:-3], digits[-3:]
    groups = []
    while leading:
        groups.insert(0, leading[-2:])
        leading = leading[:-2]
    fraction = f".{paise:02d}" if paise else ""
    return ("−" if value < 0 else "") + "₹" + ",".join([*groups, last]) + fraction


def financed(a):
    if isinstance(a, Purchase):
        return round(a.price_inr - a.down_payment_inr, 2)
    if isinstance(a, Education):
        return round(a.course_cost_inr - a.scholarship_inr - a.contribution_inr, 2)
    return a.loan_amount_inr


def evaluate_product(a):
    principal = financed(a)
    rate, months = a.interest_rate_apr, a.loan_term_months
    balance = principal
    interest_before = 0.
    checks = []
    details = {}

    def check(code, observed, threshold, explanation):
        label, unit, operator = policy.RULES[code]
        passed = observed <= threshold + 1e-8 if operator == "<=" else observed >= threshold
        checks.append({"code":code, "passed":passed, "explanation":explanation, "rule_id":f"inr.{a.product}.{code}",
                       "label":label, "observed":observed, "threshold":threshold, "unit":unit, "operator":operator,
                       "policy_revision":policy.REVISION, "effective_from":policy.EFFECTIVE_FROM})

    if isinstance(a, Education):
        income = (a.student_income_inr or 0) + (a.parent_income_inr or 0)
        debt = (a.student_debt_inr or 0) + (a.parent_debt_inr or 0)
        monthly_interest = principal * rate / 1200
        interest_before = monthly_interest * (a.course_months + a.grace_months)
        paid = a.study_interest == "pay_monthly"
        if not paid:
            balance += interest_before
        details = {"study_payment_inr": round(monthly_interest if paid else 0, 2),
                   "months_before_repayment": a.course_months + a.grace_months,
                   "pre_repayment_interest_inr": round(interest_before, 2),
                   "repayment_balance_inr": round(balance, 2)}
        capacity = policy.INCOME_SHARE * income - debt
        if paid:
            check("study_interest", monthly_interest, capacity,
                  f"During study and grace the monthly interest is {amount(monthly_interest)} against {amount(max(0, capacity))} available.")
            if not checks[-1]["passed"]:
                checks[-1]["explanation"] += f" The monthly shortfall is {amount(monthly_interest - capacity)} after existing repayments."
    elif isinstance(a, Business):
        cash = a.weak_revenue_inr - a.operating_cost_inr
        capacity = cash / policy.BUSINESS_COVER - a.monthly_debt_inr
        details = {"typical_operating_cash_inr": round(a.revenue_inr-a.operating_cost_inr, 2),
                   "weak_operating_cash_inr": round(cash, 2), "minimum_debt_coverage": policy.BUSINESS_COVER}
    else:
        capacity = policy.INCOME_SHARE * a.monthly_income_inr - a.monthly_debt_inr

    payment = amortized_payment(balance, rate, months)
    check("repayment", payment, capacity,
          f"The monthly payment is {amount(payment)}. The example budget allows {amount(max(0, capacity))}.")
    if not checks[-1]["passed"]:
        checks[-1]["explanation"] += f" After existing repayments, monthly capacity falls short by {amount(payment - capacity)}."
    if isinstance(a, Business):
        checks[0]["explanation"] += (f" In the weaker month, revenue of {amount(a.weak_revenue_inr)} less "
                                      f"{amount(a.operating_cost_inr)} operating costs must cover {policy.BUSINESS_COVER:g} times all debt payments.")
    else:
        checks[-1]["explanation"] += f" The example budget is {policy.INCOME_SHARE:.0%} of payer take-home income less existing repayments."
    limit = MAX_TERM[a.product]
    check("term", months, limit, f"The requested {months}-month repayment term is tested against a {limit}-month limit.")
    if months > limit:
        checks[-1]["explanation"] += f" Shorten the term by at least {months-limit} months."
    if isinstance(a, Purchase):
        share = principal / a.price_inr
        cap = policy.FINANCE_SHARE[a.product]
        limit_paise = round(a.price_inr * 100) * round(cap * 100) // 100
        check("financing_share", principal, limit_paise/100,
              f"The requested financing is {amount(principal)}. The {cap:.0%} limit allows up to {amount(limit_paise / 100)}.")
        if not checks[-1]["passed"]:
            checks[-1]["explanation"] += f" The down payment is short by {amount(principal - limit_paise / 100)}."
        details["financed_pct"] = round(100*share, 2)
        if isinstance(a, Home):
            stressed = amortized_payment(balance, rate+policy.HOME_STRESS_POINTS, months)
            details.update(stress_rate_pct=rate+policy.HOME_STRESS_POINTS, stress_payment_inr=round(stressed, 2))
            check("rate_stress", stressed, capacity,
                  f"At {rate+policy.HOME_STRESS_POINTS:g}% interest the payment is {amount(stressed)} against {amount(max(0,capacity))} available.")
            if not checks[-1]["passed"]:
                checks[-1]["explanation"] += f" The stressed payment exceeds capacity by {amount(stressed-capacity)} per month."
    if isinstance(a, Personal):
        for code, value in [("score",a.credit_score), ("tenure",a.employment_years),
                            ("utilization",a.utilization_pct), ("late_payments",a.late_payments)]:
            limit = policy.PROFILE_LIMITS[code]
            label, unit, operator = policy.RULES[code]
            bound = "at least" if operator == ">=" else "at most"
            check(code, value, limit, f"{label}: {value:g} {unit}. The example requires {bound} {limit} {unit}.")
    interest = payment*months - balance + interest_before
    return {"principal_inr": round(principal, 2), "monthly_emi_inr": round(payment, 2),
            "total_interest_inr": round(interest, 2), "monthly_budget_inr": round(max(0, capacity), 2),
            "monthly_gap_inr": round(max(0, payment-max(0,capacity)), 2), "details": details, "checks": checks}


def complete(request: Completion):
    a = request.application
    base = evaluate_product(a)
    options = []
    principal = financed(a)
    terms = sorted({min(a.loan_term_months, MAX_TERM[a.product]), min(a.loan_term_months+12, MAX_TERM[a.product])})
    for term in terms:
        def trial(value):
            changes = {"loan_term_months": term}
            if value < principal:
                if isinstance(a, (Purchase, Education)):
                    key = "down_payment_inr" if isinstance(a, Purchase) else "contribution_inr"
                    used = round(principal - value, 2)
                    changes[key] = round(getattr(a, key) + used, 2)
                    changes["extra_cash_inr"] = round(a.extra_cash_inr - used, 2)
                else:
                    changes["loan_amount_inr"] = value
            tested = evaluate_product(a.model_copy(update=changes))
            if all(c["passed"] for c in tested["checks"]):
                return {"changes": {k:v for k,v in changes.items() if getattr(a,k) != v},
                        "term_months": term, "principal_inr": tested["principal_inr"],
                        "monthly_emi_inr": tested["monthly_emi_inr"], "total_interest_inr": tested["total_interest_inr"]}
            return None

        unchanged_amount = trial(principal)
        if unchanged_amount:
            if term != a.loan_term_months:
                options.append(unchanged_amount)
            continue
        # With fixed term, less principal cannot worsen any applicable check.
        principal_paise = round(principal * 100)
        low, high = 1, principal_paise - 1
        if isinstance(a, (Purchase, Education)):
            low = max(low, principal_paise - round(a.extra_cash_inr * 100))
        best = None
        while low <= high:
            midpoint = (low + high) // 2
            passed = trial(midpoint / 100)
            if passed:
                best = passed
                low = midpoint + 1
            else:
                high = midpoint - 1
        if best:
            options.append(best)
    keys = {"lowest_interest": "total_interest_inr", "lowest_payment": "monthly_emi_inr"}
    options.sort(key=lambda o: ((o[keys[request.objective]],) if request.objective in keys else ()) +
                 (abs(principal-o["principal_inr"]), abs(a.loan_term_months-o["term_months"])))
    failures = [c["explanation"] for c in base["checks"] if not c["passed"]]
    status = "Approved" if not failures else "Conditional" if options else "Declined"
    focus = {"home":"rate_stress", "vehicle":"financing_share", "education":"repayment",
             "personal":"repayment", "business":"repayment"}[a.product]
    reason = next(c["explanation"] for c in base["checks"] if c["code"] == focus)
    if failures:
        reason = failures[0]
        if len(failures) > 1:
            reason += f" {len(failures)} checks need attention."
    deciding_rule = next((rule for rule in base["checks"] if not rule["passed"]), None)
    if deciding_rule is None:
        deciding_rule = next(rule for rule in base["checks"] if rule["code"] == focus)
    return {"product": a.product, "deciding_rule_id": deciding_rule["rule_id"],
            "policy_id": policy_id(a.product), "loan_status": status,
            "assessment_type": "illustrative_policy", "reason": reason,
            "baseline": base, "alternatives": options, "objective": request.objective}


def review(application: Product):
    return {"product": application.product, "policy_id": policy_id(application.product),
            "principal_inr": round(financed(application), 2), "stage": "ready_for_review"}


def example_cases():
    """Fictional completed assessments; the bank and client use the same decision function."""
    examples = [
        ("commuter", "A commuter’s first car", Vehicle(**EXAMPLES["vehicle"])),
        ("renovation", "A home renovation", Personal(**EXAMPLES["personal"])),
        ("equipment", "A studio equipment loan", Business(**(EXAMPLES["business"] | {
            "revenue_inr": 90000, "weak_revenue_inr": 62000, "operating_cost_inr": 58000,
            "monthly_debt_inr": 8000, "loan_amount_inr": 450000}))),
    ]
    return [{"id": key, "title": title, "application": a.model_dump(exclude_none=True),
             "assessment": complete(Completion(application=a, objective="smallest_change", confirmed=True))}
            for key, title, a in examples]
