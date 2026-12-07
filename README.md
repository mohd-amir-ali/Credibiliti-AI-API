# Credibiliti-AI-API

FastAPI application for exploring loan eligibility across five INR loan products. Clients can inspect the rules behind an outcome, compare lender offers and save assessments. Bank reviewers can annotate fictional cases. A separate Model lab explains predictions from a US mortgage research model.

Built by **Mohd Amir Ali**. Product concept: [Why loan rejections feel like a black box](https://techwithamir.com/blog/credibiliti-ai-transparent-secure-loan-eligibility).

## Open the release on macOS

1. Double-click **Start-Credibiliti.command** and keep its Terminal window open.
2. Double-click **Open Credibiliti-AI.webloc** to open the running app. If the server is already running, start here.

## Explore v3.0.0

**My workspace** lets a borrower create a username and password, sign in, save and name an assessment, reopen its original inputs and policy result, and keep private PDFs. Saving is explicit. Each report has a bookmarkable link that requires the owning client account. Saved entries show their date, principal and policy outcome. The guest calculator and fictional cases remain available.

**Model lab** estimates whether a US mortgage will reach 90 days past due in its first 24 payment months. A logistic regression trained on Freddie Mac’s 2018 and 2019 samples explains each estimate with exact SHAP values. The lab shows how predictions compared with observed outcomes for 2022 mortgages. INR affordability assessments use the example policy. [Model card, FinTech model limitations and reproduction instructions](docs/MODEL_CARD.md)

**Assessment** opens five INR products. Pick a loan, enter the relevant figures, then choose **Review my figures**. The review displays the inputs and funding amount. Only **Complete policy assessment** reveals loan status. Editing a request requires a fresh review. Guest drafts stay in memory for the current page session.

| Product | What the illustrative policy evaluates |
| --- | --- |
| Education | Course funding, payer income and obligations, study and grace periods, interest paid monthly or added to the repayment balance |
| Personal | Monthly affordability, score, tenure, utilization and late payments |
| Home | Household affordability, financing share and a two-percentage-point rate-rise scenario |
| Vehicle | On-road price, down payment, financing share and monthly affordability |
| Business | Working capital, expansion or equipment funded with a term loan, tested against weaker-month operating cash and existing debt |

The API returns **Approved** when the original figures pass, **Conditional** when a tested alternative passes, or **Declined** when none of the evaluated options passes. An incomplete request returns validation feedback without a loan status. These are self-reported policy simulations. The US mortgage research model remains in the Model lab.

The sign-in gateway offers client and practice bank roles. Clients save encrypted assessment snapshots and private PDFs. Reviewers track completed fictional cases. The public case gallery, reviewer queue and assessment form use the same v3 decision function. [Policy assumptions and API examples](docs/PRODUCT_POLICIES.md)

A conditional report lets the client compare cash due, monthly payments, estimated payoff month and total interest, then apply an option to a fresh review. Education reports break payment responsibilities into study, grace and repayment. Editing a saved report can create a linked version with a comparison to the previous result.

The bank overview introduces the deciding rules and offers signed-in reviewers their next unreviewed fictional case. The Model lab includes a worked US mortgage. The interactive API documentation includes a parent-supported education walkthrough and an incomplete request to test validation.

## Loan planning and developer tools

Open **Loan planner** in the footer to work backwards from a monthly payment or compare semester draws. Complete a product assessment to compare two lender offers, test your household or business cash reserve, or preview a redacted report. Planning inputs are temporary. Downloading a redacted report exports only the sections visible in its preview.

| API route (POST) | Calculation |
| --- | --- |
| `/v3/planning/reverse-budget` | Maximum repayment principal for a regular EMI, rate and term. Funding gap is measured against the entered target. |
| `/v3/planning/semester-draws` | Simple interest from the start of each draw month through grace. Compares paying that interest monthly with adding it once to the repayment balance. |
| `/v3/planning/compare-offers` | Two confirmed quotes for one project. Both methods of collecting fees count each fee once. Total project cost includes contribution, principal, interest and fees. |
| `/v3/planning/cash-flow` | Regular repayment months under a temporary income shock. Essentials, existing debts, EMI and the requested monthly cushion reduce the available reserve. |

The **API builder** uses the same catalogue and endpoints as the assessment editor. Each rule reports its stable ID, observed value, operator, threshold, unit, revision and effective date. Old report snapshots retain their original evidence. A signed-in bank reviewer can record private, encrypted rule notes against a fictional case and mark it as needing clarification.

Set a separate secret in `CREDIBILITI_METRICS_KEY` to read `GET /ops/metrics` with the `X-Metrics-Key` header. Counts, HTTP status, average latency and validation field counts cover the assessment and planning endpoints in the current worker since startup. With multiple workers each returns its own counters.

## Run locally

Python 3.12 or 3.13 is required. With [uv](https://docs.astral.sh/uv/):

```sh
uv sync --frozen
uv run --frozen uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

Alternatively:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.txt
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

On macOS, `Start-Credibiliti.command` provides a double-click launcher after a compatible Python or uv installation. It opens a server process; open the displayed address in your browser. Directly opening the HTML file will not run the API.

| Address | Purpose |
| --- | --- |
| `http://127.0.0.1:8000/` | Interactive website |
| `http://127.0.0.1:8000/docs` | Interactive API documentation |
| `http://127.0.0.1:8000/openapi.json` | Machine-readable API contract |
| `http://127.0.0.1:8000/health` | Availability and access mode |

The local launcher binds to loopback. For accounts on a remote device, serve the app over HTTPS with production cookie settings. On macOS, private data defaults to `~/Library/Application Support/Credibiliti-AI-API/`. Preserve both the database and its encryption key across restarts. See [storage and deployment](docs/DEPLOYMENT.md).

## API example

```sh
curl -fsS http://127.0.0.1:8000/v3/products |
  python3 -c 'import json, sys; print(json.dumps(next(p["example"] for p in json.load(sys.stdin) if p["id"] == "vehicle")))' |
  curl -fsS http://127.0.0.1:8000/v3/assessments/review -H 'Content-Type: application/json' --data-binary @-
```

This example reviews a vehicle loan against the running local API and returns its financed principal, policy ID and review stage. The [API builder](http://127.0.0.1:8000/#builder) also lets you confirm the figures and request a full assessment. The following endpoints support the original personal-loan workflow.

| Endpoint | Method | Use |
| --- | --- | --- |
| `/health` | GET | Health and whether a key is required |
| `/v1/policy` | GET | Inspect the versioned example policy |
| `/v1/emi` | POST | EMI, total repayment and total interest |
| `/v1/eligibility` | POST | Assessment and explanations |
| `/v1/scenarios` | POST | Re-evaluate financial alternatives |

Scenarios take an `application` containing the eligibility request. Optional `reduced_monthly_debt_inr` must be lower than current obligations. Optional co-applicant income and debt must be supplied together. Credit scores and historical delinquencies cannot be overridden through this endpoint.

Account operations are under `/v2/auth/`. Registration and login accept an optional `role` of `client` (default) or `bank`. Usernames are unique across roles. A bank account is a self-registered practice identity for fictional cases. Its review state uses `/v2/bank/reviews`. Clients name a saved assessment with `PUT /v2/assessments/{id}/name`. Private assessment and PDF collections are under `/v2/assessments` and `/v2/documents`. Clients use the session cookie and send `X-Credibiliti-Request: workspace` on mutations. A configured deployment API key applies in addition. `POST /v2/research/mortgage/explain` accepts `orig_credit_score`, `dti_pct`, and `ltv_pct` as whole numbers. The historical credit-card endpoint remains available at `POST /v2/research/explain`.

Eligibility and model-lab requests do not create records. Saving an assessment stores its input and the server-calculated result. Uploading stores the selected PDF. Account holders can delete records from My workspace. Host logs, backups, retention and key management are deployment responsibilities.

## Verification

```sh
uv run --frozen pytest -q
uv run --frozen pip-audit -r requirements.txt --disable-pip --no-deps
npm ci --ignore-scripts
npm test
# Browser journeys require Google Chrome.
npm run test:journeys
```

`uv.lock` pins the Python environment. `requirements.txt` is the production-only, hash-locked export. After an intentional dependency update, regenerate it with `uv export --frozen --no-dev --no-emit-project --format requirements-txt --output-file requirements.txt`.

The Node dependencies support interface tests only; production has no Node build step. GitHub Actions runs tests, a dependency audit and a Docker build. See [validation notes](docs/VALIDATION.md) for what was actually tested for this delivery.

## GitHub and deployment

Repository name: **Credibiliti-AI-API**

Description: **Explainable loan eligibility API with transparent policy checks, realistic what-if scenarios and a privacy-conscious web interface.**

Topics: `explainable-ai`, `xai`, `fintech`, `fastapi`, `python`, `loan-eligibility`, `counterfactual-explanations`, `responsible-ai`

FastAPI serves the v3.0.0 website from `web/` and calculates product decisions in `backend/products.py` using shared payment arithmetic in `backend/engine.py`. The earlier standalone prototype is available in the Git history. To use v3.0.0, start the API and open its root URL.

GitHub stores and tests the source. A backend-capable host runs the API and website. GitHub Pages alone cannot run this Python service. No live endpoint has been published as part of this delivery.

See [deployment instructions](docs/DEPLOYMENT.md), [explanation and policy notes](docs/MODEL_CARD.md), and [security boundaries](docs/SECURITY.md).

## Project layout

- `backend/`: validated contracts, policy engine and HTTP application.
- `web/`: API-connected interface with no duplicated eligibility engine.
- `tests/`: calculation, endpoint, security and interface regression checks.
- `docs/`: policy interpretation, security, deployment and verification.
- `.github/workflows/`: automated checks.

Copyright Mohd Amir Ali. Third-party dataset attribution and license details appear in the model card.
