# Release validation

## Client and bank experience

The current suite passes 73 Python tests and the Node interface checks. The saved-version tests cover ownership, fictional labels, retrying a save and preserving the preceding report. The API documentation examples exercise both a complete parent-supported application and the missing-income response.

With Chrome installed, run `npm run test:journeys` from the checkout after installing the locked Python and Node dependencies. The test starts disposable loopback servers with separate stores. It exercises a parent-supported education application, a conditional assessment revised and saved as a new version, a reviewer saving a private clarification note, and the planner and API builder. The planning journey also compares quoted fees and checks the redacted preview. Each journey runs once with desktop Tab and Enter navigation in dark mode and once with emulated mobile touch in light mode with reduced motion. The five public product workflows also passed against the local launcher on port 8000.

## Version 3.0.0

All 61 Python tests passed. The suite covers the five product policies, input validation, explicit completion, alternative re-evaluation, education interest, a one-paisa financing shortfall and confirmed cash used by an alternative. A mixed-version restore test reopened both a legacy assessment and a v3 report from one SQLite backup with the matching key, verified both results and names, and checked access from a second account. The DOM suite checks the separate review and decision screens, product selection the visibility of student employment when a parent supports repayment, and error states for saved report links.

In a temporary production-mode HTTPS instance on loopback, Chrome completed all five products, reloaded saved v3 and legacy reports from their individual URLs, opened a legacy assessment for editing under the new policy, checked Secure and HttpOnly cookies, and recorded a fictional bank review. The assessment page fit 360, 390, 820 and 1280-pixel layouts. A reduced-motion login check confirmed that the original streaming icon animation is disabled when requested.

An ARM64 Linux VM built the repository Dockerfile with BuildKit and ran the resulting production image with containerd. The image served all five assessment workflows, the homepage, product JavaScript, both logo assets and the font. The process ran as UID 10001 with private SQLite storage. A separate run verified the production configuration error on startup without an API key or explicit public-demo setting. CI runs the same HTTP smoke script after building its image. Public hosting, external HTTPS ingress and lender policy validation remain unverified.

## Client and bank workspace update

52 Python tests passed, including migration of the original user table, role-specific access, owner-scoped reviewer progress and encrypted assessment names. The interface tests exercised numeric help, role branding and SHAP bars. Chrome checks used temporary accounts and storage for client registration, a named assessment, the PDF round trip, bank registration, review persistence and sign-out. The login layout was checked at widths of 360, 390, 820 and 1200 pixels.

## Version 2.1.0 mortgage Model lab

The three annual Freddie Mac sample archives supplied 150,000 origination records. The trainer retained 95,309 loans from 2018–2019 for fitting and 49,177 loans from 2022 for evaluation. The mean held-out prediction was 3.80%, compared with an observed 1.80%. An independent training run from the same three ZIPs reproduced the model artifact byte for byte. [Methods, exclusions and calibration](MODEL_CARD.md)

All 50 Python tests passed. The mortgage tests cover the observation window, incomplete reporting, voluntary payoff, tied scores in ROC AUC, input validation and SHAP additivity. The DOM interface suite and an isolated live Chrome run passed, including the mortgage explanation and the 375-pixel layout. After restarting the local launcher, the health endpoint reported 2.1.0 and the mortgage endpoint returned a 2.78% estimate for a fictional profile with a score of 748, 36% DTI and 76% LTV.

## Version 2.1.0 interface

46 Python tests passed, including live evaluation of the three fictional examples and delivery of the SVG favicon. The DOM suite verified case navigation, retry, conditional status and isolation of a personal draft. A desktop Chrome session exercised keyboard focus on the cards, accessed numeric help, opened and edited a fictional case and restored the personal draft. The same run checked the 375-pixel bank gallery and completed the account, saved-assessment and PDF round trip against an isolated database.

## Version 2.0.0

45 Python tests passed. New coverage includes account creation and revocation, session expiry, deployment and origin checks, cross-account isolation, durable snapshots and files across restarts, storage-key mismatch, document quotas and exact SHAP additivity. The interface suite covers the account entry and model-lab views as well as the original borrower and bank flows.

An isolated Chrome run created a disposable account from the guest save flow, uploaded a PDF, reloaded, signed out and back in, compared a reopened assessment, downloaded identical file bytes and deleted both records. The model result showed three contributions plus baseline and output. The workspace and model page fit a 375-pixel viewport. The shipped model artifact reproduced byte for byte from the checksum-verified UCI CSV. The Python runtime dependency audit reported no known vulnerabilities. Docker execution, remote HTTPS deployment and external assessment of the model or security controls were outside this local run.

## Version 1.1.0

All 40 Python tests and the expanded interface suite passed. A live Chrome run verified the blank borrower form, a draft surviving navigation, the editable sample, the API-provided policy reason, comparison of two alternatives, a JSON download, and five checks in the read-only fictional bank case. The landing, borrower form, report and bank view fit a 375-pixel viewport. The health endpoint reported 1.1.0 and the downloaded assessment identified the policy as `illustrative-inr-1.0.0`.

## Version 1.0.0 delivery

Version: 1.0.0. Tested on macOS ARM64 with Python 3.12.16 and Node 22.22.2.

## Completed

- 40 Python tests covering endpoints, EMI calculations, zero interest, small-rate stability, policy boundaries, invalid numeric types/ranges, non-finite values, unexpected identity fields, scenario constraints, co-applicant obligations and preserved historical facts.
- Access tests cover API-key enforcement, production configuration, request size and content type, rate limiting, ignored forwarded-IP spoofing, security headers and private-path rejection.
- Interface DOM checks cover API submission, explanation rendering, scenarios, stale assessment/scenario responses, input changes, error handling, API-key clearing, text injection safety and score bounds.
- A running Uvicorn server served health and OpenAPI successfully. Twenty real HTTP assessment requests completed with five concurrent clients. This is a functional concurrency smoke check, not a capacity claim.
- Production dependency audit reported no known vulnerabilities. The Node test dependency installation also reported none. This is a point-in-time dependency check, not a penetration test.
- OpenAPI exposes five routes and typed assessment/scenario responses.

## Not verified here

- Rendered browser screenshots, physical phone/tablet layouts and printed PDF pagination. Responsive and print styles are supplied, but DOM tests cannot establish visual correctness.
- Docker execution: the host did not have Docker available. GitHub Actions includes a Docker build check.
- Cloud deployment, HTTPS ingress, infrastructure logging and distributed rate limiting.
- Model calibration, fairness, bureau/lender integrations, actual credit approvals or regulatory compliance. This release is a rules-based demonstration and does not claim these capabilities.

The test environment reports an upstream deprecation warning for Starlette's HTTPX test client integration; all tests pass. The UI test environment also reports Node's experimental proxy-agent warning. Neither is an application test failure.

## Local repository integration

The prepared v1.0.0 ZIP was integrated into the existing checkout. The original browser prototype and CLI remain at their existing paths, and the private tutorial is still covered by the repository’s ignore rules. All 40 Python tests and the Node interface checks passed against the integrated source using the locked dependencies.
