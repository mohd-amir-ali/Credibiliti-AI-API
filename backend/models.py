from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Money = Annotated[float, Field(ge=0, le=1_000_000_000, allow_inf_nan=False)]
PositiveMoney = Annotated[float, Field(gt=0, le=1_000_000_000, allow_inf_nan=False)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Loan(StrictModel):
    loan_amount_inr: PositiveMoney
    loan_term_months: int = Field(ge=1, le=360)
    interest_rate_apr: float = Field(ge=0, le=60)


class Application(Loan):
    monthly_income_inr: PositiveMoney
    monthly_debt_inr: Money
    credit_score: int = Field(ge=300, le=900)
    score_scale: Literal["cibil", "illustrative_850"] = "cibil"
    revolving_utilization_pct: float = Field(ge=0, le=100)
    employment_years: float = Field(ge=0, le=60)
    delinquencies_24m: int = Field(ge=0, le=100)
    collateral_inr: Money = 0
    coapplicant_monthly_income_inr: Money = 0
    coapplicant_monthly_debt_inr: Money = 0

    @model_validator(mode="after")
    def consistent_fields(self):
        if self.score_scale == "illustrative_850" and self.credit_score > 850:
            raise ValueError("The illustrative 850 scale cannot exceed 850.")
        if self.coapplicant_monthly_income_inr == 0 and self.coapplicant_monthly_debt_inr > 0:
            raise ValueError("Co-applicant obligations require a co-applicant income.")
        return self


class ScenarioRequest(StrictModel):
    application: Application
    reduced_monthly_debt_inr: Money | None = None
    coapplicant_monthly_income_inr: PositiveMoney | None = None
    coapplicant_monthly_debt_inr: Money | None = None

    @model_validator(mode="after")
    def scenario_constraints(self):
        if self.reduced_monthly_debt_inr is not None and self.reduced_monthly_debt_inr >= self.application.monthly_debt_inr:
            raise ValueError("The proposed debt payment must be below the current payment.")
        if (self.coapplicant_monthly_income_inr is None) != (self.coapplicant_monthly_debt_inr is None):
            raise ValueError("Provide both the co-applicant income and obligations.")
        if self.coapplicant_monthly_income_inr is not None and self.application.coapplicant_monthly_income_inr > 0:
            raise ValueError("A co-applicant is already included in the baseline.")
        return self


class LoanResult(StrictModel):
    monthly_emi_inr: float
    total_repayment_inr: float
    total_interest_inr: float


class PolicyCheck(StrictModel):
    code: str
    label: str
    observed: float
    operator: Literal["<=", ">=", "=="]
    threshold: float
    passed: bool
    explanation: str


class PaymentContribution(StrictModel):
    factor: str
    percentage_points: float


class Explanation(StrictModel):
    method: Literal["exact_policy_checks_and_payment_decomposition"]
    is_shap: Literal[False]
    is_trained_model: Literal[False]
    description: str
    payment_contributions: list[PaymentContribution]


class Assessment(StrictModel):
    policy_id: str
    assessment_type: Literal["illustrative_policy_simulation"]
    outcome: Literal["meets_example_policy", "does_not_meet_example_policy"]
    summary: str
    reason_codes: list[str]
    metrics: dict[str, float]
    checks: list[PolicyCheck]
    explainability: Explanation
    limitations: list[str]


class Change(StrictModel):
    before: int | float
    after: int | float


class Scenario(StrictModel):
    id: str
    label: str
    changes: dict[str, Change]
    assumptions: list[str]
    assessment: Assessment
    delta: dict[str, float]


class ScenarioResult(StrictModel):
    policy_id: str
    baseline: Assessment
    scenarios: list[Scenario]
    feasible_policy_scenarios: list[str]
    note: str
