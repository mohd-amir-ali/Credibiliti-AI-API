"""Smoke-test a running Credibiliti v3 API using only public fictional product examples."""
import argparse
import json
import os
from urllib.request import Request, urlopen


def smoke(base_url):
    base_url = base_url.rstrip("/")

    def request(path, data=None):
        headers = {"Content-Type":"application/json"}
        key = os.getenv("CREDIBILITI_API_KEY")
        if key:
            headers["X-API-Key"] = key
        body = json.dumps(data).encode() if data is not None else None
        with urlopen(Request(base_url + path, data=body, headers=headers), timeout=10) as response:
            return json.load(response)

    assert request("/health")["version"] == "3.0.0"
    for path, marker in [
        ("/", b'id="complete-product"'),
        ("/assets/product-page.js", b"/v3/assessments/complete"),
        ("/assets/planning.js", b"/v3/planning/compare-offers"),
        ("/assets/crest.svg", b"<svg"),
        ("/assets/crest-bank.svg", b"<svg"),
        ("/assets/plus-jakarta-sans.ttf", b"\x00\x01\x00\x00"),
    ]:
        with urlopen(base_url + path, timeout=10) as response:
            assert marker in response.read(), f"Unexpected content at {path}"
    products = request("/v3/products")
    assert {p["id"] for p in products} == {"education","personal","home","vehicle","business"}
    reverse = request("/v3/planning/reverse-budget", {"monthly_payment_inr":1000, "funding_target_inr":15000,
                                                    "loan_term_months":12, "interest_rate_apr":0})
    assert reverse == {"supported_principal_inr":12000, "funding_gap_inr":3000}
    for product in products:
        app = product["example"]
        review = request("/v3/assessments/review", app)
        assert review["stage"] == "ready_for_review" and "loan_status" not in review
        report = request("/v3/assessments/complete", {"application":app, "objective":"smallest_change", "confirmed":True})
        assert any(c["rule_id"] == report["deciding_rule_id"] for c in report["baseline"]["checks"])
        assert report["policy_id"] == product["policy_id"]
        assert report["loan_status"] in {"Approved","Conditional","Declined"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url")
    smoke(parser.parse_args().base_url)
    print("All five product workflows passed.")
