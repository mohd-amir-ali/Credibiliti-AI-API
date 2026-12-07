"""INR planning estimates. Only a confirmed offer comparison evaluates policy."""
from math import floor
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, model_validator

from .engine import amortized_payment
from .models import StrictModel
from .products import (PRODUCTS, Business, Completion, Education, Money, PositiveMoney,
                       Product, Purchase, Terms, complete, evaluate_product)


class ReverseBudget(Terms):
    monthly_payment_inr: PositiveMoney
    funding_target_inr: PositiveMoney


def reverse_budget(data: ReverseBudget):
    factor = amortized_payment(1, data.interest_rate_apr, data.loan_term_months)
    principal = floor(data.monthly_payment_inr / factor * 100) / 100
    return {"supported_principal_inr": principal,
            "funding_gap_inr": round(max(0, data.funding_target_inr - principal), 2)}


class Draw(StrictModel):
    month: int = Field(ge=1, le=120)
    amount_inr: PositiveMoney


class SemesterPlan(Terms):
    course_months: int = Field(ge=1, le=120)
    grace_months: int = Field(ge=0, le=36)
    draws: list[Draw] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def chronological(self):
        months = [d.month for d in self.draws]
        if months != sorted(set(months)) or months[-1] > self.course_months:
            raise ValueError("List distinct draw months in order within the course.")
        return self


def semester_plan(data: SemesterPlan):
    months = data.course_months + data.grace_months
    principal = sum(d.amount_inr for d in data.draws)
    accruing = interest = 0.
    monthly = []
    draws = {d.month: d.amount_inr for d in data.draws}
    for month in range(1, months + 1):
        accruing += draws.get(month, 0)
        payment = accruing * data.interest_rate_apr / 1200
        interest += payment
        monthly.append(round(payment, 2))
    pay = amortized_payment(principal, data.interest_rate_apr, data.loan_term_months)
    roll = amortized_payment(principal + interest, data.interest_rate_apr, data.loan_term_months)
    return {"principal_inr": round(principal, 2), "study_interest_inr": round(interest, 2),
            "monthly_study_interest_inr": monthly, "pay_monthly_emi_inr": round(pay, 2),
            "capitalized_emi_inr": round(roll, 2), "capitalized_balance_inr": round(principal + interest, 2),
            "pay_monthly_total_inr": round(pay * data.loan_term_months + interest, 2),
            "capitalized_total_inr": round(roll * data.loan_term_months, 2)}


class Offer(Terms):
    principal_inr: PositiveMoney
    fee_inr: Money
    fee_treatment: Literal["upfront", "deducted"]


class Compare(StrictModel):
    application: Product
    project_cost_inr: PositiveMoney
    offer_a: Offer
    offer_b: Offer
    confirmed: Literal[True]


def compare_offers(data: Compare):
    a = data.application
    cost = data.project_cost_inr
    expected = a.price_inr if isinstance(a, Purchase) else (
        round(a.course_cost_inr - a.scholarship_inr, 2) if isinstance(a, Education) else cost)
    if cost != expected:
        raise HTTPException(422, "Use the same purchase cost, net of any scholarship, for both offers.")
    results = []
    for offer in (data.offer_a, data.offer_b):
        p = offer.principal_inr
        deducted = offer.fee_inr if offer.fee_treatment == "deducted" else 0
        if p > cost or deducted >= p:
            raise HTTPException(422, "Principal must fit the project cost and net disbursement must be positive.")
        contribution = round(cost - p, 2)
        updates = {"loan_term_months": offer.loan_term_months, "interest_rate_apr": offer.interest_rate_apr}
        key = "down_payment_inr" if isinstance(a, Purchase) else "contribution_inr" if isinstance(a, Education) else None
        if key:
            updates[key] = contribution
            updates["extra_cash_inr"] = round(max(0, a.extra_cash_inr - max(0, contribution - getattr(a, key))), 2)
        else:
            updates["loan_amount_inr"] = p
        app = PRODUCTS[a.product].model_validate(a.model_dump() | updates)
        result = complete(Completion(application=app, objective="smallest_change", confirmed=True))
        base = result["baseline"]
        results.append({"loan_status": result["loan_status"], "net_disbursement_inr": round(p - deducted, 2),
                        "cash_today_inr": round(contribution + offer.fee_inr, 2),
                        "emi_inr": base["monthly_emi_inr"], "interest_inr": base["total_interest_inr"],
                        "total_project_cost_inr": round(cost + offer.fee_inr + base["total_interest_inr"], 2)})
    return dict(zip(("offer_a", "offer_b"), results))


class CashPlan(StrictModel):
    application: Product
    essentials_inr: Money
    monthly_cushion_inr: Money
    opening_reserve_inr: Money
    shock_months: int = Field(ge=1, le=36)
    income_drop_pct: float = Field(ge=0, le=100)
    graduate_income_inr: Money = 0


def cash_plan(data: CashPlan):
    a = data.application
    emi = evaluate_product(a)["monthly_emi_inr"]
    normal = stressed = 0
    if isinstance(a, Business):
        normal = a.revenue_inr - a.operating_cost_inr
        stressed = a.weak_revenue_inr * (1 - data.income_drop_pct / 100) - a.operating_cost_inr
        debt = a.monthly_debt_inr
    else:
        income = (a.student_income_inr or 0) + (a.parent_income_inr or 0) if isinstance(a, Education) else a.monthly_income_inr
        debt = (a.student_debt_inr or 0) + (a.parent_debt_inr or 0) if isinstance(a, Education) else a.monthly_debt_inr
        normal = income + (data.graduate_income_inr if isinstance(a, Education) else 0)
        stressed = income * (1 - data.income_drop_pct / 100)
    expenses = debt + emi + data.essentials_inr + data.monthly_cushion_inr
    balance = data.opening_reserve_inr
    first = None
    months = min(data.shock_months, a.loan_term_months)
    for month in range(1, months + 1):
        balance = round(balance + stressed - expenses, 2)
        if balance < 0 and first is None:
            first = {"month": month, "shortfall_inr": -balance}
    return {"normal_monthly_remainder_inr": round(normal - expenses, 2),
            "stressed_monthly_remainder_inr": round(stressed - expenses, 2), "first_shortfall": first,
            "months_tested": months, "closing_reserve_inr": balance}


def planning_routes(authorize):
    router = APIRouter(prefix="/v3/planning", tags=["Loan planning"], dependencies=[Depends(authorize)])
    for name, function in [("reverse-budget", reverse_budget), ("semester-draws", semester_plan),
                           ("compare-offers", compare_offers), ("cash-flow", cash_plan)]:
        router.add_api_route("/" + name, function, methods=["POST"])
    return router
