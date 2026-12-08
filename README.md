<div align="center">
  <img src="web/crest.svg" alt="Credibiliti-AI-API" width="84" height="84" />

  <h1>Credibiliti-AI-API</h1>

  <p>
    <strong>Explainable Loan Eligibility API, Counterfactual Policy Engine &amp; Encrypted Credit Workspace (v3.0.0)</strong>
  </p>

  <p>
    A production-structured FastAPI backend and privacy-conscious web application separating deterministic INR loan affordability policies across five products from an out-of-time validated Model Lab powered by exact interventional SHAP.
  </p>

  <p>
    <a href="https://credibiliti-ai-api.onrender.com/">
      <img src="https://img.shields.io/badge/LIVE_DEMO-Launch_App-0B1418?style=for-the-badge&logo=googlechrome&logoColor=2DD4BF" alt="Launch Live App" />
    </a>
    <a href="https://credibiliti-ai-api.onrender.com/docs">
      <img src="https://img.shields.io/badge/API_DOCS-Open_Swagger-14B8A6?style=for-the-badge&logo=fastapi&logoColor=0B1418" alt="Open Swagger API Docs" />
    </a>
    <a href="https://credibiliti-ai-api.onrender.com/openapi.json">
      <img src="https://img.shields.io/badge/CONTRACT-OpenAPI_JSON-1E293B?style=for-the-badge&logo=openapiinitiative&logoColor=FFFFFF" alt="OpenAPI Contract" />
    </a>
    <a href="https://techwithamir.com/blog/credibiliti-ai-transparent-secure-loan-eligibility">
      <img src="https://img.shields.io/badge/ESSAY-Product_Story-0F766E?style=for-the-badge&logo=readthedocs&logoColor=FFFFFF" alt="Read Product Essay" />
    </a>
  </p>

  <p>
    <a href="https://github.com/mohd-amir-ali/Credibiliti-AI-API/actions/workflows/checks.yml">
      <img src="https://github.com/mohd-amir-ali/Credibiliti-AI-API/actions/workflows/checks.yml/badge.svg" alt="API and interface checks" />
    </a>
    <img src="https://img.shields.io/badge/Release-v3.0.0-0B1418?style=flat-square" alt="Version 3.0.0" />
    <img src="https://img.shields.io/badge/Stack-Python_3.12_%2B_FastAPI-14B8A6?style=flat-square" alt="Python 3.12 FastAPI" />
    <img src="https://img.shields.io/badge/Verified-73_Pytest_%2B_Chrome_E2E_%2B_Docker-2E7D32?style=flat-square" alt="Verified Suite" />
    <img src="https://img.shields.io/badge/Model_Lab-Freddie_Mac_%2B_UCI_SHAP-0F766E?style=flat-square" alt="Model Lab" />
  </p>
</div>

> **Live Demo Note:** The public demo runs on Render's free tier and may take 30 to 50 seconds to wake up on the first visit after inactivity. All live assessments are self-reported policy simulations for demonstration and developer evaluation.

## Product Concept & Vision

Loan applications frequently feel like a black box. A borrower submits income, obligations, and requested terms, only to receive a bare "Declined" banner with no visibility into which rule failed, how close they were to qualifying, or what realistic adjustment would make the loan viable. Meanwhile, early-generation FinTech widgets often mix opaque statistical risk scores with affordability rules, collect unnecessary personal identifiers upfront, and force completely different products (such as Education, Home, and Business loans) through one generic calculator.

**Credibiliti-AI-API (v3.0.0)** rethinks credit pre-qualification as an auditable, privacy-first API platform built around two strict principles:
1. **Deterministic Policy Transparency:** Every INR loan assessment runs through versioned, human-readable rules where each check reports its stable `rule_id`, observed value, operator, threshold, revision, and effective date. Borrowers review their figures explicitly before revealing a decision (`Approved`, `Conditional`, or `Declined`), and conditional outcomes compute exact, feasible alternatives without ever suggesting impossible changes to past credit history.
2. **Strict Separation of Policy from Empirical Research:** Statistical default prediction lives in a dedicated **Model Lab** (`research_only: true`), trained on real Freddie Mac US mortgage samples and UCI credit-card records and explained with exact closed-form SHAP values. Research probabilities never silently approve or reject a borrower's policy assessment.

Built by **Mohd Amir Ali**. Read the full product story: [Why loan rejections feel like a black box](https://techwithamir.com/blog/credibiliti-ai-transparent-secure-loan-eligibility).

## How Credibiliti-AI-API Differs from Native FinTech Models

Traditional lending scorecards and native FinTech credit engines suffer from recurring architectural weaknesses that Credibiliti-AI-API v3.0.0 addresses directly:

| Limitation in Native / Earlier FinTech Models | How Credibiliti-AI-API v3.0.0 Solves It |
| :--- | :--- |
| **Opaque black-box ensembles & unstable post-hoc explanations** | Replaces approximate sampling explainers (LIME / KernelSHAP) with deterministic versioned policy rules for eligibility and exact closed-form interventional SHAP in the Model Lab (zero sampling noise). |
| **Blending statistical default risk with affordability rules** | Enforces strict API separation between `/v3/assessments/*` (deterministic INR product policies) and `/v2/research/*` (historical default risk research, never mixed into loan outcomes). |
| **Unrealistic "what-if" recourse suggestions** | Locks immutable credit history (credit score, late payments, utilization, employment tenure) and searches only controllable levers (principal, confirmed extra cash, repayment term) verified through the exact same policy engine. |
| **Hidden calibration drift across economic cycles** | Evaluates the Freddie Mac mortgage model strictly out-of-time on the 2022 vintage (`49,177` loans) and publishes ROC-AUC (`0.7673`), Brier score (`0.01778`), and quintile calibration tables before a user submits any profile. |
| **One-size-fits-all DTI & low-rate rounding drift** | Uses numerically stable fixed-rate amortization (`log1p`/`expm1`) on unrounded inputs and models five distinct product structures, including Home +2% rate-rise stress testing, Business weak-month cash coverage, and Education study/grace interest capitalization. |
| **Upfront identity over-collection & plain browser storage** | Rejects unexpected identity fields via strict Pydantic schemas, excludes demographics from training, encrypts saved assessments and PDFs at rest with Fernet in SQLite, and enforces `Secure`/`HttpOnly` cookies plus same-origin CSRF headers. |

For the complete technical root-cause analysis and remaining v3.0.0 boundaries, see [Model Card & FinTech Limitations](docs/MODEL_CARD.md).

## How Each Module Works

### 1. Five INR Loan Products (`/v3/assessments/review` & `/complete`)
Borrowers select a product, enter their figures, and click **Review my figures** to inspect the financed principal and summary before clicking **Complete policy assessment** to reveal loan status. Any edit requires a fresh review.

| Product | What the Illustrative Policy Evaluates |
| :--- | :--- |
| **Education** | Course funding (cost minus scholarship and family contribution), payer income and obligations (student, parent/guardian, or both), study and grace periods, and monthly vs. capitalized study interest. |
| **Personal** | Monthly affordability (FOIR), reported credit score, employment/business tenure, revolving utilization, and 24-month late payments. |
| **Home** | Household affordability, property financing share, and a +2 percentage-point interest-rate rise stress scenario. |
| **Vehicle** | On-road vehicle price, down payment, maximum financing share, and monthly affordability. |
| **Business** | Equipment, expansion, or working-capital term finance tested against weaker-month operating cash flow and existing business debt coverage. |

When an assessment is **Conditional**, clients can compare cash due, monthly EMI, payoff month, and total interest across feasible alternatives (ranked by `smallest_change`, `lowest_payment`, or `lowest_interest`) and apply any option directly into a fresh review.

### 2. My Workspace & Practice Bank Review (`/v2/auth/*`, `/v2/assessments`, `/v2/bank/*`)
- **Client Workspace:** Borrowers can register a username and password, explicitly save and name assessments, create linked revised versions with a side-by-side status comparison (for example `Conditional -> Approved`), open bookmarkable owner-only report links, and store private PDFs encrypted at rest.
- **Practice Bank Reviewer:** Reviewers sign in to inspect fictional completed cases rendered through the exact same v3 decision engine, record private encrypted rule notes, mark cases as reviewed or needing clarification, and resume their next unreviewed case.

### 3. Model Lab (`/v2/research/mortgage/explain` & `/v2/research/explain`)
- **US Mortgage Model (`freddie-mac-sflld-24m-logit-v1`):** Estimates 24-month 90-day delinquency risk using origination credit score, DTI, and LTV. Trained on `95,309` Freddie Mac 2018-2019 loans and evaluated out-of-time on `49,177` 2022 loans (`0.7673` ROC-AUC, `0.01778` Brier score vs. `0.01798` baseline), displaying exact SHAP log-odds contributions and quintile calibration.
- **Historical Credit-Card Model (`uci350-delay-logit-v1`):** Trained on `24,000` rows and tested on `6,000` rows from the UCI Taiwan Credit Card Default dataset (`0.7314` ROC-AUC, `0.1376` Brier score).

### 4. Loan Planning & Developer API Builder (`/v3/planning/*`)
Accessible directly from the interface or via JSON API:

| API Route (POST) | Capability |
| :--- | :--- |
| `/v3/planning/reverse-budget` | Works backwards from an affordable monthly EMI, rate, and term to calculate maximum borrowing principal and funding gap. |
| `/v3/planning/semester-draws` | Calculates simple interest across staggered semester draws through grace, comparing monthly interest payments against capitalization. |
| `/v3/planning/compare-offers` | Compares two confirmed lender quotes (counting collected fees once across fee structures) by total project cost. |
| `/v3/planning/cash-flow` | Simulates how many regular repayment months a household or business cash reserve can sustain under a temporary income shock. |

The built-in **API Builder** (`/#builder`) shares the exact product catalogue and endpoints, includes worked valid and incomplete payloads to test HTTP 422 validation, and lets users preview and export redacted reports containing only selected sections.

## API Overview & Quick Test

| Endpoint Group | Method | Purpose |
| :--- | :--- | :--- |
| `/health` & `/ops/metrics` | `GET` | Service status, version, access mode, and key-protected worker latency/validation telemetry (`X-Metrics-Key`). |
| `/v3/products` | `GET` | Machine-readable schema, policy revision, field metadata, and worked examples for all five INR products. |
| `/v3/assessments/review`, `/complete` | `POST` | Two-step figure verification and full policy assessment with feasible alternatives. |
| `/v3/planning/*` | `POST` | Reverse budget, semester draws, offer comparison, and cash-flow shock calculators. |
| `/v2/auth/*`, `/v2/assessments`, `/v2/documents` | `GET/POST/PUT/DELETE` | Encrypted client workspace, linked versions, private PDFs, and bank reviewer notes (`X-Credibiliti-Request: workspace`). |
| `/v2/research/mortgage/*`, `/v2/research/explain` | `GET/POST` | Out-of-time mortgage performance benchmarks and exact SHAP explanations. |
| `/v1/policy`, `/v1/emi`, `/v1/eligibility`, `/v1/scenarios` | `GET/POST` | Legacy v1 personal-loan policy, EMI, eligibility, and scenario endpoints. |

Test the live API from any terminal:

```sh
curl -fsS [https://credibiliti-ai-api.onrender.com/v3/products](https://credibiliti-ai-api.onrender.com/v3/products) |
  python3 -c 'import json, sys; print(json.dumps(next(p["example"] for p in json.load(sys.stdin) if p["id"] == "vehicle")))' |
  curl -fsS [https://credibiliti-ai-api.onrender.com/v3/assessments/review](https://credibiliti-ai-api.onrender.com/v3/assessments/review) -H 'Content-Type: application/json' --data-binary @-
```

## Run Locally

### macOS Quick Launch
1. Double-click **`Start-Credibiliti.command`** and keep the Terminal window open.
2. Double-click **`Open Credibiliti-AI.webloc`** (or open `http://127.0.0.1:8000/`).

### Python 3.12 / 3.13 (`uv` or `venv`)
```sh
uv sync --frozen
uv run --frozen uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```
Or with standard `venv` and hash-locked dependencies:
```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.txt
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

### Docker
```sh
docker build -t credibiliti-ai-api .
```

## Automated Verification & Documentation

Every push runs `.github/workflows/checks.yml`: `73` Python tests (`pytest`), hash-locked `pip-audit`, Node DOM regression tests (`npm test`), desktop + mobile Chrome end-to-end journeys (`npm run test:journeys`), and a non-root UID `10001` Docker container smoke test (`tests/smoke_products.py`).

| Path | Responsibility |
| :--- | :--- |
| `backend/` | FastAPI app (`main.py`), 5-product policy engine (`products.py`), shared math (`engine.py`), encrypted accounts (`accounts.py`), and SHAP research models (`research.py`). |
| `web/` | API-connected single-page interface (`index.html`, `app.js`, `product-page.js`, `workspace.js`, `planning.js`, `styles.css`, `product.css`). |
| `training/` | Zero-dependency Python 3.12 standard-library trainers reproducing `mortgage_model.json` and `card_model.json` byte for byte. |
| `tests/` | Calculation, endpoint, security, DOM, Chrome journey, and container smoke tests. |
| `.github/workflows/` | Automated CI verification pipeline (`checks.yml`). |

Additional guides:
- [Model Card, SHAP Methodology & FinTech Limitations](docs/MODEL_CARD.md)
- [Product Policies & API Examples](docs/PRODUCT_POLICIES.md)
- [Deployment & Storage Architecture](docs/DEPLOYMENT.md)
- [Security Boundaries](docs/SECURITY.md)
- [Release Validation History](docs/VALIDATION.md)

<div align="center">
  <p>
    Built by <a href="https://github.com/mohd-amir-ali"><strong>Mohd Amir Ali</strong></a> &middot;
    <a href="https://techwithamir.com">techwithamir.com</a> &middot;
    <a href="https://credibiliti-ai-api.onrender.com/">Live Demo</a>
  </p>
  <p><sub>Copyright Mohd Amir Ali. Third-party dataset attribution (Freddie Mac and UCI ML Repository) and license details appear in docs/MODEL_CARD.md.</sub></p>
</div>
