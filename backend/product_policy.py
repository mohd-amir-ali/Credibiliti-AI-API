"""Illustrative INR rule release. Change this revision independently of the API version."""
REVISION = "2026.12.1"
EFFECTIVE_FROM = "2026-12-05"
INCOME_SHARE = .42
BUSINESS_COVER = 1.25
FINANCE_SHARE = {"home": .80, "vehicle": .90}
HOME_STRESS_POINTS = 2
MAX_TERM = {"education": 180, "personal": 84, "home": 360, "vehicle": 84, "business": 120}
PROFILE_LIMITS = {"score": 680, "tenure": 1, "utilization": 45, "late_payments": 0}

RULES = {
    "study_interest": ("Study-period interest", "INR/month", "<="),
    "repayment": ("Repayment capacity", "INR/month", "<="),
    "term": ("Maximum repayment term", "months", "<="),
    "financing_share": ("Financing limit", "INR", "<="),
    "rate_stress": ("Payment after rate rise", "INR/month", "<="),
    "score": ("Minimum credit score", "points", ">="),
    "tenure": ("Employment tenure", "years", ">="),
    "utilization": ("Credit utilization", "%", "<="),
    "late_payments": ("Recent late payments", "payments", "<="),
}
