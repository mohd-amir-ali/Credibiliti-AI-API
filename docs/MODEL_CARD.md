# Policy and explanation card

## Intended use

Educational, developer and client demonstrations of explainable affordability assessments. Inputs are self-reported. The service must not be used to approve or reject real credit applications without a separately validated lending system, authorized integrations and applicable reviews.

The v2 loan calculator explains repayment burden and five policy checks. The model lab has a different input schema, an observed historical target, and its own explanation and evaluation.

## Example policy: illustrative-inr-1.0.0

All five rules must pass:

| Check | Example threshold |
| --- | --- |
| Proposed EMI plus existing repayments / monthly take-home income | At most 42% |
| Reported score | At least 680 on CIBIL, or 660 on the illustrative 300-850 scale |
| Revolving utilization | At most 45% |
| Employment or business tenure | At least 1 year |
| Reported late payments in the last 24 months | Zero |

These are product demonstration choices, not universal lender rules or regulatory requirements. No conversion is performed between score scales. Collateral is reported as coverage only and does not override failed checks. Any change to these thresholds or meanings requires a policy version change.

## Calculations and precision

The payment formula is the fixed-rate amortization formula with monthly rate equal to the supplied nominal annual percentage rate divided by 1200. At zero interest, the payment is principal divided by term. Internally the implementation uses `log1p` and `expm1` to avoid cancellation for small rates.

Rules use unrounded numbers, with a 1e-9 percentage-point tolerance at the FOIR boundary. Monetary displays round to two decimal places. A bank's schedule may differ due to rounding, payment timing, fees, variable interest or a final adjusted installment. Monetary settlement and accounting are outside scope.

FOIR uses the combined monthly income and combined existing debt obligations when a co-applicant is supplied. It does not include living expenses and is not a complete household budget. The three repayment contributions sum to the unrounded FOIR. They do not measure each factor's effect on default risk.

## Counterfactual constraints

- A smaller amount is calculated from the remaining payment budget at the same rate and term. No positive budget means no smaller-loan suggestion.
- A longer term adds 12 months, up to 360, and reports the resulting total interest. Availability is an assumption.
- Debt reduction requires an explicit user-supplied lower monthly repayment. Funding, closure charges and replacement borrowing are not evaluated.
- Co-applicant income requires their obligations too. Creditworthiness, consent and lender acceptance are external requirements.
- Credit score, utilization, historical delinquencies, and employment tenure never change automatically.
- Every alternative passes through the same assessment function. It can still fail the example policy. The API identifies which, if any, meet all example rules.
- Alternatives are independent scenarios, not a global search for the cheapest feasible plan, guaranteed causal interventions or lender offers.

## US mortgage model in the v2.1 Model lab

`freddie-mac-sflld-24m-logit-v1` estimates the chance that a loan reaches 90 days past due during its first 24 scheduled payment months. The population is US mortgages purchased or guaranteed by Freddie Mac and included in its Standard annual samples. These are originated loans. Application approvals and declines are outside the dataset. [Freddie Mac dataset](https://www.freddiemac.com/research/datasets/sf-loanlevel-dataset) · [Field definitions](https://www.freddiemac.com/research/pdf/user_guide.pdf)

The logistic regression uses three original loan attributes: US credit score (300–850), debt-to-income ratio (0–65%) and loan-to-value ratio (6–105%). The LTV range keeps the same input range across vintages. Missing codes and values outside the ranges are excluded. Only origination fields enter the prediction. The monthly files supply the outcome.

Each loan enters the observation window in its original first payment month. A numeric delinquency status of 03 through 99 counts as an event. A negative requires monthly numeric reports through month 24 or an earlier voluntary payoff (zero-balance code 01). Both labels require continuous observations through the first event, payoff or end of the window. Gaps, unavailable statuses and REO-only observations before that point exclude a loan. This can affect which borrowers enter the study. The original payment calendar also applies after modification.

| Vintage | Use | Origination rows | Excluded inputs | Incomplete follow-up | Included | Reached 90 days |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2018 | Train | 50,000 | 529 | 2,635 | 46,836 | 1,204 |
| 2019 | Train | 50,000 | 50 | 1,477 | 48,473 | 2,222 |
| 2022 | Test | 50,000 | 16 | 807 | 49,177 | 884 |

The fit uses unweighted maximum likelihood and training-only feature means and standard deviations. The 2022 vintage is reserved for evaluation. ROC AUC was **0.7673** and the Brier score was **0.01778**, compared with **0.01798** for always predicting the training event rate (3.59%). The model ranked loans by risk but overestimated the event rate throughout the later cohort.

| Fifth of the 2022 cohort, by estimated risk | Mean estimate | Observed event rate |
| --- | ---: | ---: |
| Lowest | 1.00% | 0.25% |
| Second | 2.00% | 0.57% |
| Middle | 3.08% | 0.96% |
| Fourth | 4.66% | 2.22% |
| Highest | 8.28% | 4.99% |
| All | **3.80%** | **1.80%** |

For each input, the SHAP contribution is its fitted coefficient times the difference between the input and its training mean. Adding all three contributions to the mean training log odds reproduces the model log odds. Contributions explain the calculation. They do not identify the causal effect of changing a borrower’s score or debt.

Estimates are for research. Performance for other lenders, loan products, countries and borrower subgroups is unvalidated. Historical economic conditions and servicing practices may affect outcomes. This model supplies no eligibility decisions or individualized lending advice.

### Train and test accuracy

For reporting, a probability of at least 50% counts as a predicted event. Accuracy is the number of correct classifications divided by all included loans. This threshold was fixed for the report. The application returns a probability.

| Measure | Train (2018–19) | Test (2022) |
| --- | ---: | ---: |
| Accuracy at 50% | 96.41% | 98.20% |
| Always predicting no event | 96.41% | 98.20% |
| True positives / events | 0 / 3,426 | 0 / 884 |
| Recall at 50% | 0% | 0% |
| ROC AUC | 0.7113 | 0.7673 |
| Brier score | 0.03392 | 0.01778 |

Every fitted probability in these two samples was below the cutoff. The higher test accuracy reflects the lower frequency of delinquency in 2022. The Model lab offers these statistics before a profile is submitted through `GET /v2/research/mortgage/performance`.

### Reproduce the mortgage model

Download the three annual **Sample File** ZIPs using authorized Freddie Mac access and keep them in a local directory outside the checkout. The following fits the model from those archives and compares it to the shipped aggregate artifact. The artifact records a SHA-256 digest per archive so a different source release can be identified. The trainer uses the Python 3.12 standard library. Consult Freddie Mac’s terms for permitted use and redistribution. [Dataset access and terms](https://www.freddiemac.com/research/datasets/sf-loanlevel-dataset)

```sh
python3.12 training/train_mortgage_model.py ~/Downloads /tmp/mortgage_model.json
diff backend/mortgage_model.json /tmp/mortgage_model.json
```

## Historical card model in the v2 API

`uci350-delay-logit-v1` estimates next-month credit-card default in an educational simulation. Training used the 30,000-row **Default of Credit Card Clients** dataset by I-Cheng Yeh (2009), covering Taiwan credit-card customers with payment histories from April through September 2005. The source is available under CC BY 4.0. This project transforms the repayment columns and distributes fitted parameters and aggregate evaluation results. [Dataset and attribution](https://doi.org/10.24432/C55S3H) · [License](https://creativecommons.org/licenses/by/4.0/)

| Model input | Transformation from UCI |
| --- | --- |
| Latest delay | September status X6, clipped to 0–3 |
| Previous delay | August status X7, clipped to 0–3 |
| Earlier months with delays | Count of positive statuses among X8–X11 |

Zero groups all nonpositive statuses. Three in the first two features includes longer delays. The target is the observed binary outcome Y. Identifiers and demographic fields are excluded. Account data, saved assessments and uploaded files never enter training.

The training script shuffles the source rows once with seed 2026. It fits an intercept and three coefficients by full-batch logistic gradient descent on 24,000 rows. Feature means for the explanation background come exclusively from training. The 6,000-row test split contains 1,277 positive labels. ROC AUC was **0.7314**. Brier score was **0.1376**, compared with **0.1676** for the constant training-prevalence prediction. The holdout samples the same historical cohort. It does not establish performance across time, geography, borrower subgroups or modern lending products. The application never uses these predictions for an approval or a saved policy outcome.

### Reproduce the artifact

Use the original CSV export and Python 3.12. The script verifies the source checksum before fitting. It uses only the standard library.

```sh
curl -fL https://archive.ics.uci.edu/static/public/350/data.csv -o /tmp/uci350.csv
python3.12 training/train_card_model.py /tmp/uci350.csv /tmp/card_model.json
diff backend/card_model.json /tmp/card_model.json
```

### How SHAP is calculated

For the linear log-odds output, exact interventional SHAP for feature *i* equals its fitted coefficient multiplied by its deviation from the training mean. The intercept plus the weighted training means gives the baseline. Adding all contributions gives the prediction in log odds. Applying the logistic function gives the displayed probability. The baseline is an average logit, and the contributions use log-odds units. Correlated delays can share information; this interventional explanation describes the fitted function and makes no causal claim. The implementation evaluates the closed-form solution locally. [SHAP LinearExplainer documentation](https://shap.readthedocs.io/en/stable/generated/shap.LinearExplainer.html)

## Limitations of earlier and native FinTech credit models

Traditional lending scorecards and early-generation FinTech ML pipelines exhibit six technical limitations that directly motivated the architecture of Credibiliti-AI-API v3.0.0:

| Limitation in Earlier / Native FinTech Models | Technical Root Cause | How Credibiliti-AI-API v3.0.0 Addresses It |
| :--- | :--- | :--- |
| **1. Post-hoc explanation instability in black-box ensembles** | Deep gradient-boosted trees (XGBoost/LightGBM) and neural networks cannot emit exact native feature attributions; post-hoc explainers (KernelSHAP, LIME) rely on Monte Carlo perturbation sampling that suffers from local variance and correlation distortion across DTI, utilization, and payment delays. | Separates deterministic versioned rule checks (each emitting a stable `rule_id`, observed value, operator, threshold, revision, and effective date) from linear log-odds research models that compute **exact closed-form interventional SHAP** (`base + sum(w_i * (x_i - mu_i)) = log_odds`) to machine precision with zero sampling noise. |
| **2. Conflation of statistical default probability with policy eligibility** | Native underwriting engines frequently blend statistical PD estimates and heuristic affordability rules into a single opaque tier or score, preventing applicants and auditors from separating mathematical repayment-capacity failures from historical statistical correlations. | Enforces strict API separation between `/v3/assessments/*` (deterministic INR affordability policies) and `/v2/research/*` (empirical historical default models flagged `research_only: true`, never used to approve or decline an application). |
| **3. Infeasible or unethical counterfactual recourse** | Unconstrained recourse generators often recommend impossible or non-actionable mutations (such as raising a credit score by +80 points or erasing historical delinquencies) or use coarse grid sweeps that miss exact affordability boundaries. | Locks immutable historical attributes (`credit_score`, `late_payments`, `utilization_pct`, `employment_years`) and executes a **monotonic binary search in `O(log P_paise)`** over controllable levers (principal, down payment bounded by `extra_cash_inr`, and term), re-verifying every candidate through the full policy function. |
| **4. Temporal distribution shift and threshold-accuracy illusion** | Models trained on one credit cycle (for example 2018-2019 originations) experience probability miscalibration under macroeconomic shifts, while naive 50%-cutoff accuracy masks 0% recall on rare default events (such as 1.80% delinquency prevalence). | Evaluates strictly out-of-time on the 2022 Freddie Mac vintage (`49,177` loans) and exposes **ROC-AUC (0.7673)**, **Brier Score (0.01778 vs. 0.01798 baseline)**, and **quintile calibration tables** (3.80% mean predicted vs. 1.80% observed) via `GET /v2/research/mortgage/performance` before inference. |
| **5. Numerical cancellation and rigid single-product assumptions** | Naive calculators evaluate `(1 + r)^n - 1` directly (causing catastrophic cancellation near zero interest rates), round intermediate values inconsistently, and force Education, Home, and Business loans into a single generic personal-loan DTI ratio. | Uses `log1p`/`expm1` fixed-rate amortization on unrounded inputs with a `1e-9` FOIR boundary tolerance, and models five distinct product contracts including Home +2% rate-rise stress testing, Business weak-month operating-cash DSCR, and Education study/grace interest capitalization. |
| **6. Upfront identity over-collection and unencrypted client storage** | Legacy FinTech eligibility widgets collect unnecessary identity and demographic fields upfront, persist unencrypted drafts in browser storage, or fail to isolate sessions across shared devices. | Rejects unexpected identity fields through Pydantic `StrictModel` schemas, excludes demographic attributes from model training, encrypts saved snapshots and PDFs at rest with **Fernet authenticated encryption** in SQLite, and enforces `Secure`/`HttpOnly` cookies plus same-origin CSRF headers (`X-Credibiliti-Request: workspace`). |

### Remaining architectural boundaries in v3.0.0

Even with these mitigations, v3.0.0 intentionally preserves clear technical boundaries: linear interventional SHAP describes the fitted mathematical function rather than causal intervention effects; out-of-time mortgage probabilities exhibit vintage calibration drift (overestimating 2022 default rates across all five risk quintiles); and SQLite single-writer storage with local rate limiting is designed for controlled single-instance deployments rather than distributed multi-region banking workloads.
