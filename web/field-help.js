"use strict";

const numericGuidance = {
  monthly_income_inr: ["₹1,00,000/month", "Use income received after tax and deductions. Include the co-applicant below only once."],
  monthly_debt_inr: ["₹12,000/month", "Add existing loan EMIs and regular card repayments. The API adds the proposed EMI separately."],
  coapplicant_monthly_income_inr: ["₹40,000/month", "Use take-home income from a consenting co-applicant and include their repayments too."],
  coapplicant_monthly_debt_inr: ["₹5,000/month", "Enter this person’s current monthly repayments. Enter zero if they have none."],
  loan_amount_inr: ["₹6,00,000", "Enter the principal you want to borrow after any down payment."],
  loan_term_months: ["48 months", "Four years is 48 monthly instalments. A longer term can increase total interest."],
  interest_rate_apr: ["12% yearly", "Use the nominal annual rate. The calculator divides this by 12 for the monthly rate and excludes fees."],
  collateral_inr: ["₹0 unsecured", "Enter the estimated collateral value, or zero for an unsecured loan. This is descriptive."],
  credit_score: ["720 points", "Use your reported score on the selected scale. The API does not fetch a bureau report."],
  revolving_utilization_pct: ["30%", "₹30,000 of revolving balances against ₹1,00,000 of limits is 30% utilization."],
  employment_years: ["3 years", "Use time in the current job or business. Six months is 0.5 years."],
  delinquencies_24m: ["1 late payment", "Count reported late payments during the past 24 months. Enter zero if there were none."],
  reduced_monthly_debt_inr: ["₹8,000/month", "Enter the new total after reducing existing repayments. Leave blank to skip this scenario."],
  orig_credit_score: ["748 points", "The training sample averaged 748 on the US origination score scale."],
  dti_pct: ["36% of gross income", "Include housing and other monthly debt payments. The training sample averaged about 36%."],
  ltv_pct: ["76% of property value", "A $190,000 mortgage on a $250,000 property has a 76% loan-to-value ratio, close to the training average."]
};

function addFieldHelp(input, example, detail) {
  const label = input.closest("label");
  const field = document.createElement("div");
  field.className = "guided-field";
  label.before(field);
  const help = document.createElement("button");
  help.type = "button";
  help.className = "help-trigger";
  help.append(icon("help"));
  help.title = "Example: " + example + ". " + detail;
  help.setAttribute("aria-label", "Help with " + label.firstChild.textContent.trim());
  help.setAttribute("aria-expanded", "false");
  const tip = document.createElement("p");
  tip.className = "field-tip";
  tip.id = input.form.id + "-" + input.name + "-help";
  tip.textContent = "Example: " + example + ". " + detail;
  tip.hidden = true;
  if (!input.placeholder) input.placeholder = "e.g. " + example;
  help.setAttribute("aria-controls", tip.id);
  function close() {
    tip.hidden = true;
    help.setAttribute("aria-expanded", "false");
  }
  help.addEventListener("click", () => {
    const opening = tip.hidden;
    document.querySelectorAll(".help-trigger[aria-expanded=true]").forEach(button => {
      button.setAttribute("aria-expanded", "false");
      document.getElementById(button.getAttribute("aria-controls")).hidden = true;
    });
    tip.hidden = !opening;
    help.setAttribute("aria-expanded", String(opening));
  });
  field.addEventListener("focusout", event => { if (!field.contains(event.relatedTarget)) close(); });
  field.addEventListener("keydown", event => { if (event.key === "Escape") close(); });
  const title = node("span", label.firstChild.textContent, "field-title");
  label.firstChild.replaceWith(title);
  help.setAttribute("aria-describedby", tip.id);
  field.append(label, help, tip);
}

for (const input of document.querySelectorAll('input[type="number"]')) {
  const guidance = numericGuidance[input.name];
  if (guidance) addFieldHelp(input, ...guidance);
}
