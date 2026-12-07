# INR product assessments, version 3.0.0

All amounts are INR. Rates are fixed nominal annual percentages, divided by 12 for monthly amortization. These policy limits are illustrative product choices. The Freddie Mac model estimates a different outcome for US mortgages.

| Product | Required policy checks |
| --- | --- |
| Education | Use only the selected payer or payers. Monthly repayment budget is 42% of their take-home income less existing repayments. Maximum repayment term is 180 months, excluding course and grace. If interest is serviced before repayment, it must also fit that budget. |
| Personal | Repayment budget uses the same 42% limit. Maximum term is 84 months. CIBIL score must be at least 680, tenure at least one year, utilization at most 45%, and late payments zero over 24 months. |
| Home | Maximum financing share is 80%, term at most 360 months. Both the quoted payment and the payment at two percentage points above the quote must fit the 42% household budget. |
| Vehicle | Maximum financing share is 90% of the on-road price, term at most 84 months. The payment must fit the 42% household budget. |
| Business | For term loans, weaker-month revenue less operating costs must cover at least 1.25 times existing and proposed debt service. Maximum term is 120 months. Typical and weak-month cash are both reported. |

Education funding equals course costs less confirmed scholarship and family contribution. The illustration assumes the loan is drawn in full when the course begins. Simple interest accrues during the course and grace period. Interest is either paid monthly or capitalized once before amortization. Future graduate earnings are excluded. Report the borrower arrangement and employment status independently from who supports repayment. A non-earning student can use a parent’s supplied income and obligations. Actual terms, staged disbursements and lender acceptance may differ.

## Integration

1. Read `GET /v3/products`. Each entry includes the product ID, versioned policy ID, JSON Schema, example request and policy term limit.
2. Submit one product application to `POST /v3/assessments/review`. This validates the figures and returns the principal and review stage. Invalid or incomplete inputs return HTTP 422 with field locations.
3. Show the applicant their figures. Once they request a full assessment, submit the same application to `POST /v3/assessments/complete` with `confirmed: true` and an objective. Confirmation represents caller intent. It is not a stored signature.
4. Read the baseline, failed checks and passing alternatives. An original pass is Approved. A baseline failure with a passing tested alternative is Conditional. All other completed requests are Declined.
5. A signed-in client can save a snapshot with `PUT /v2/product-reports/{uuid}` using the completion payload, session cookie and workspace mutation header. Reusing the same ID and request is idempotent. List, rename, open and delete through the existing owner-scoped assessment collection. Older saved reports retain their original version and result.

Example with the running local server and jq:

```sh
curl -fsS http://127.0.0.1:8000/v3/products | jq '.[] | select(.id=="education") | .example' > /tmp/education-application.json
curl -fsS -H 'Content-Type: application/json' --data-binary @/tmp/education-application.json http://127.0.0.1:8000/v3/assessments/review
```

After reviewing the figures, explicitly request the decision:

```sh
jq '{application: ., objective:"smallest_change", confirmed:true}' /tmp/education-application.json | curl -fsS -H 'Content-Type: application/json' --data-binary @- http://127.0.0.1:8000/v3/assessments/complete
```

The scenario engine tests the requested term (capped at the product limit) and a 12-month extension up to that limit. It tests the original principal first. If that fails, it searches for the largest passing smaller principal to the nearest paisa at that term. Monetary inputs accept up to two decimal places. Education, home and vehicle alternatives can use only the extra cash the applicant confirmed. A tested option deducts the amount used from the remaining cash. All alternatives pass every applicable check using the revised inputs. Ranking uses lowest payment, lowest interest, or smallest principal change followed by smallest term change. A smaller request can fund less of a personal or business project. There is no exhaustive search across lenders, rates or loan structures.

For compatibility, v1 affordability and v2 research, example and account endpoints remain available. The v3 API key and per-process rate guard apply to catalogue, review, examples and completion.

### Try the parent-supported education walkthrough

Open the local server's `/docs` page and expand **Education walkthrough and product assessments**. In the review operation, use **Try it out**, choose **Parent-supported education** and execute. The example funds ₹9,00,000. The second example omits the parent's income and returns 422. Restore the income, review the figures, then execute the completion example. Its 24 study months and six grace months accrue ₹2,25,000 of simple interest at 10% before repayment starts.

The website shows the payer, monthly cash due and any accrued interest for each phase. The comparison's final payment month assumes funding this month and a first regular instalment one month after the deferral ends. Each option identifies the additional cash required. Personal and business examples that reduce principal also reduce the amount financed.

### Saved versions

A client can edit a saved report or apply one of its tested alternatives and save a new report ID. Include `previous_id` in the save request to link it to the client's earlier snapshot. The server records changed inputs, the earlier outcome and the revision number inside the encrypted snapshot. Each branch counts revisions from its parent. Set `source` to `fictional` for examples. Revisions inherit that designation in the interface and the API rejects attempts to relabel a fictional parent as personal. Earlier reports that predate source labels retain their stored figures. Deleting a parent removes that report while the child's recorded comparison remains available.
