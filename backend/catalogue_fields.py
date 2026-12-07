"""Presentation metadata shared by the product editor and API builder."""
FIELD_ORDER = {'business': 'purpose loan_amount_inr revenue_inr weak_revenue_inr operating_cost_inr monthly_debt_inr',
 'education': 'applicant borrower_structure student_employment payer student_income_inr student_debt_inr '
              'parent_income_inr parent_debt_inr course_cost_inr scholarship_inr contribution_inr '
              'extra_cash_inr course_months grace_months study_interest',
 'home': 'price_inr down_payment_inr extra_cash_inr monthly_income_inr monthly_debt_inr',
 'personal': 'loan_amount_inr monthly_income_inr monthly_debt_inr credit_score employment_years '
             'utilization_pct late_payments',
 'vehicle': 'price_inr down_payment_inr extra_cash_inr monthly_income_inr monthly_debt_inr'}
HINTS = {'contribution_inr': 'Enter the family funds already committed to these costs.',
 'course_cost_inr': 'Add course fees and eligible costs across the entire course.',
 'course_months': 'Count study months before the grace period begins.',
 'down_payment_inr': 'Enter the cash already committed to the purchase.',
 'extra_cash_inr': 'Only this additional confirmed amount can be tested in an alternative.',
 'grace_months': 'Use the agreed interval between course completion and the first regular payment.',
 'late_payments': 'Count reported late payments in the past 24 months.',
 'operating_cost_inr': 'Include operating expenses and exclude debt repayments already entered separately.',
 'parent_debt_inr': 'Include the parent or guardian’s existing monthly repayments.',
 'parent_income_inr': 'Enter the parent or guardian’s current monthly take-home income.',
 'price_inr': 'Use the full purchase price before subtracting the down payment.',
 'revenue_inr': 'Enter representative monthly business receipts before expenses.',
 'scholarship_inr': 'Use funding that is already confirmed.',
 'student_debt_inr': 'Include repayments the student already owes each month.',
 'student_income_inr': 'Enter current take-home income. Leave future graduate earnings out of this figure.',
 'utilization_pct': 'Enter the share of revolving credit limits currently in use.',
 'weak_revenue_inr': 'Use a representative weaker month, before deducting business expenses.'}
MONTHLY = set("student_income_inr student_debt_inr parent_income_inr parent_debt_inr monthly_income_inr monthly_debt_inr revenue_inr weak_revenue_inr operating_cost_inr".split())
SCHEDULE = {"loan_term_months", "interest_rate_apr", "course_months", "grace_months", "study_interest"}
PROFILE = {"credit_score", "employment_years", "utilization_pct", "late_payments"}


def field_metadata(product, properties):
    rows = []
    for name in FIELD_ORDER[product].split() + ["interest_rate_apr", "loan_term_months"]:
        group, unit, condition = "Funding", "", {}
        if name in SCHEDULE:
            group = "Payment schedule"
        elif name in PROFILE:
            group = "Credit profile"
        elif name in MONTHLY or name in {"applicant", "borrower_structure", "student_employment", "payer"}:
            group = "Business cash flow" if product == "business" else "Payer and income"
        if name in MONTHLY:
            unit = "₹ / month"
        elif name.endswith("_inr"):
            unit = "₹ total"
        elif name.endswith("_months"):
            unit = "months"
        elif name == "interest_rate_apr":
            unit = "% per year"
        elif name in PROFILE:
            unit = {"credit_score":"points", "employment_years":"years", "utilization_pct":"%", "late_payments":"per 24 months"}[name]
        if name in {"student_income_inr", "student_debt_inr"}:
            condition = {"payer": ["student", "both"]}
        elif name in {"parent_income_inr", "parent_debt_inr"}:
            condition = {"payer": ["parent_or_guardian", "both"]}
        rows.append({"name": name, "group": group, "unit": unit, "visible_when": condition,
                     "hint": HINTS.get(name, properties[name]["title"])})
    return rows
