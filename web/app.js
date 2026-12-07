"use strict";
document.getElementById("local-start").hidden = true;
document.getElementById("release-app").hidden = false;
const $ = id => document.getElementById(id);
const money = value => new Intl.NumberFormat("en-IN", {style:"currency", currency:"INR", maximumFractionDigits:2}).format(value);
let baseline = null, report = null, revision = 0, scenarioRevision = 0;
const node = (tag, text, className) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (className) el.className = className;
  return el;
};

const wholeMoney = new Intl.NumberFormat("en-IN", {style:"currency", currency:"INR", maximumFractionDigits:0});
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "ui-icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", "/assets/symbols.svg#" + name);
  svg.append(use);
  return svg;
}

const themeButton = $("theme-toggle");
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  themeButton.title = theme === "light" ? "Switch to dark mode" : "Switch to light mode";
  themeButton.setAttribute("aria-label", themeButton.title);
  themeButton.querySelector("use").setAttribute("href", "/assets/symbols.svg#" + (theme === "light" ? "moon" : "sun"));
}
applyTheme(localStorage.getItem("credibiliti-appearance") || "dark");
themeButton.addEventListener("click", () => {
  const theme = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  applyTheme(theme);
  localStorage.setItem("credibiliti-appearance", theme);
});

const sample = Object.freeze({
  monthly_income_inr: 100000,
  monthly_debt_inr: 20000,
  loan_amount_inr: 1200000,
  loan_term_months: 48,
  interest_rate_apr: 12,
  credit_score: 720,
  score_scale: "cibil",
  revolving_utilization_pct: 30,
  employment_years: 3,
  delinquencies_24m: 0,
  collateral_inr: 0
});
let borrowerMode, bankRevision = 0;
const drafts = new Map();

async function api(path, payload) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const headers = {"Content-Type":"application/json"};
    if ($("api-key").value.trim()) headers["X-API-Key"] = $("api-key").value.trim();
    const response = await fetch(path, {method:payload === undefined ? "GET" : "POST", headers, body:JSON.stringify(payload), signal:controller.signal, cache:"no-store"});
    const data = await response.json();
    if (!response.ok) {
      const fields = (data.errors || []).map(e => e.location.filter(x => x !== "body").join(".")).filter(Boolean);
      throw new Error((data.detail || "The request could not be completed.") + (fields.length ? " Fields: " + fields.join(", ") : ""));
    }
    return data;
  } catch (error) {
    if (error.name === "AbortError") throw new Error("The API took too long to respond. Please try again.");
    if (error instanceof TypeError) throw new Error("Cannot reach the API. Start the application server and open its website address.");
    throw error;
  } finally { clearTimeout(timer); }
}

function readApplication() {
  return Object.fromEntries([...new FormData($("assessment-form"))].map(([key, value]) => [key, key === "score_scale" ? value : Number(value)]));
}

function renderChecks(container, checks) {
  container.replaceChildren();
  for (const check of checks) {
    const card = node("div", undefined, "check"), title = node("div", undefined, "check-title");
    title.append(node("strong", check.label), node("span", check.passed ? "Meets rule" : "Needs attention", "badge" + (check.passed ? " passed" : "")));
    card.append(title, node("p", check.explanation)); container.append(card);
  }
}

function outcomeLabel(data) {
  return data.reason_codes.length ? "Outside the example policy" : "Meets the example policy";
}

function firstReason(data) {
  const check = data.checks.find(item => !item.passed);
  return check ? check.explanation : data.summary;
}

function renderComparison(data, parent = $("scenarios")) {
  const table = node("table");
  table.append(node("caption", "Repayment comparison"));
  const header = table.createTHead().insertRow();
  for (const label of ["Loan option", "Monthly EMI", "Total interest"]) {
    const cell = node("th", label);
    cell.scope = "col";
    header.append(cell);
  }
  const body = table.createTBody();
  for (const [label, metrics] of [
    ["Original request", data.baseline.metrics],
    ...data.scenarios.map(item => [item.label, item.assessment.metrics])
  ]) {
    const row = body.insertRow();
    const heading = node("th", label);
    heading.scope = "row";
    row.append(heading);
    for (const key of ["monthly_emi_inr", "total_interest_inr"]) {
      const cell = node("td", money(metrics[key]));
      if (metrics !== data.baseline.metrics) {
        const delta = metrics[key] - data.baseline.metrics[key];
        cell.append(node("small", delta ? wholeMoney.format(Math.abs(delta)) + (delta < 0 ? " less" : " more") : "Same amount"));
      }
      row.append(cell);
    }
  }
  const container = node("div", undefined, "comparison");
  container.tabIndex = 0;
  container.setAttribute("role", "region");
  container.setAttribute("aria-label", "Repayment comparison");
  container.append(table);
  parent.append(container);
}

function renderReport(data) {
  $("input-panel").hidden = true;
  $("report").hidden = false;
  const passed = data.reason_codes.length === 0;
  $("outcome").textContent = outcomeLabel(data);
  $("outcome").closest("section").classList.toggle("passed", passed);
  $("main-reason").textContent = passed ? "" : firstReason(data);
  $("summary").textContent = data.summary;
  $("policy-id").textContent = "POLICY " + data.policy_id;
  $("metrics").replaceChildren();
  for (const [label, value] of [["Proposed monthly EMI", money(data.metrics.monthly_emi_inr)], ["Repayment burden", data.metrics.post_loan_foir_pct.toFixed(2) + "%"], ["Total loan interest", money(data.metrics.total_interest_inr)]]) {
    const metric = node("div", undefined, "metric");
    metric.append(node("strong", value), node("span", label)); $("metrics").append(metric);
  }
  $("report-next").replaceChildren();
  $("report-compare").hidden = passed;
  $("headroom").textContent = capacityLine(data.metrics);
  renderChecks($("checks"), data.checks);
  $("contributions").replaceChildren();
  for (const item of data.explainability.payment_contributions) {
    const row = node("div", undefined, "contribution"), label = node("div", undefined, "contribution-label"), bar = node("progress");
    label.append(node("span", item.factor), node("strong", item.percentage_points.toFixed(2) + "%"));
    bar.max = Math.max(100, data.metrics.post_loan_foir_pct); bar.value = item.percentage_points;
    bar.setAttribute("aria-label", item.factor + ": " + item.percentage_points.toFixed(2) + "% of income");
    row.append(label, bar); $("contributions").append(row);
  }
  $("limitations").replaceChildren(...data.limitations.map(text => node("li", text)));
  $("technical").textContent = JSON.stringify(data, null, 2);
  $("print").disabled = false;
}

function resetReport(message = "") {
  revision++;
  scenarioRevision++;
  baseline = null;
  report = null;
  $("status").textContent = message;
  $("input-panel").hidden = false;
  $("report").hidden = true;
  $("assess").disabled = false;
  $("print").disabled = true;
  $("compare").disabled = true;
  $("download").disabled = true;
  $("scenarios").replaceChildren();
  $("scenario-status").textContent = "";
}

$("assessment-form").addEventListener("input", () => {
  resetReport(report || $("assess").disabled ? "Inputs changed. Run the assessment again for an updated result." : "");
});
$("edit").addEventListener("click", () => {
  if (location.hash.startsWith("#saved/") && baseline) {
    location.hash = "revise/" + location.hash.slice(7);
    return;
  }
  resetReport();
  $("assessment-form").elements.monthly_income_inr.focus();
});
$("assessment-form").addEventListener("submit", async event => {
  event.preventDefault();
  const currentRevision = ++revision, input = readApplication();
  $("assess").disabled = true; $("print").disabled = true; $("compare").disabled = true; $("download").disabled = true;
  baseline = null; report = null; $("report").hidden = true;
  $("status").textContent = "Calculating the assessment and explanations...";
  $("scenarios").replaceChildren(); $("scenario-status").textContent = "";
  try {
    const result = await api("/v1/eligibility", input);
    if (currentRevision !== revision) return;
    baseline = input; report = result; renderReport(result); if (!$("borrower").hidden) $("outcome").focus(); $("status").textContent = "";
    $("compare").disabled = false; $("download").disabled = false;
  } catch (error) { if (currentRevision === revision) $("status").textContent = error.message; }
  finally { if (currentRevision === revision) $("assess").disabled = false; }
});
$("scenario-form").addEventListener("input", () => {
  scenarioRevision++;
  $("compare").disabled = !baseline;
  $("scenarios").replaceChildren();
  $("report-next").replaceChildren();
  $("scenario-status").textContent = "Scenario inputs changed. Compare again to update the alternatives.";
});
$("report-compare").addEventListener("click", () => $("scenario-form").requestSubmit());
$("scenario-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (!baseline) return;
  const currentRevision = revision, currentScenarioRevision = ++scenarioRevision, payload = {application:baseline};
  for (const [key, value] of new FormData($("scenario-form"))) if (value !== "") payload[key] = Number(value);
  $("report-next").textContent = "Comparing repayment options…";
  $("compare").disabled = true; $("scenario-status").textContent = "Comparing alternatives..."; $("scenarios").replaceChildren();
  try {
    const data = await api("/v1/scenarios", payload);
    if (currentRevision !== revision || currentScenarioRevision !== scenarioRevision) return;
    $("scenario-status").textContent = data.scenarios.length ? data.note : "No automatic alternatives are available for these inputs. You can specify a debt reduction or co-applicant scenario.";
    const feasible = data.scenarios.find(item => data.feasible_policy_scenarios.includes(item.id));
    $("report-next").textContent = feasible
      ? (feasible.id === "smaller_loan" ? "A principal of " + money(feasible.changes.loan_amount_inr.after) : feasible.label) +
        " meets the five checks at " + money(feasible.assessment.metrics.monthly_emi_inr) + " per month."
      : "None of these alternatives passes all five checks.";
    if (data.scenarios.length) renderComparison(data);
    for (const scenario of data.scenarios) {
      const card = node("article", undefined, "scenario"), passed = scenario.assessment.reason_codes.length === 0;
      card.append(node("h3", scenario.label), node("span", passed ? "Meets example policy" : "Does not meet example policy", "badge" + (passed ? " passed" : "")));
      for (const [key, change] of Object.entries(scenario.changes)) {
        const label = key.replaceAll("_", " ").replace("inr", "(INR)");
        card.append(node("p", label + ": " + change.before.toLocaleString("en-IN") + " to " + change.after.toLocaleString("en-IN")));
      }
      const delta = node("div", undefined, "delta");
      for (const [label, value, difference] of [["Monthly EMI", scenario.assessment.metrics.monthly_emi_inr, scenario.delta.monthly_emi_inr], ["Total loan interest", scenario.assessment.metrics.total_interest_inr, scenario.delta.total_interest_inr]]) {
        const metric = node("div"); metric.append(node("small", label), node("strong", money(value)), node("small", (difference > 0 ? "+" : "") + money(difference) + " vs baseline")); delta.append(metric);
      }
      card.append(delta, node("p", scenario.assessment.summary));
      const list = node("ul"); list.append(...scenario.assumptions.map(text => node("li", text))); card.append(list); $("scenarios").append(card);
    }
  } catch (error) { if (currentRevision === revision && currentScenarioRevision === scenarioRevision) $("report-next").textContent = $("scenario-status").textContent = error.message; }
  finally { if (currentRevision === revision && currentScenarioRevision === scenarioRevision) $("compare").disabled = !baseline; }
});
let checksWereOpen;
window.addEventListener("beforeprint", () => {
  checksWereOpen = $("report-checks").open;
  $("report-checks").open = true;
});
window.addEventListener("afterprint", () => { $("report-checks").open = checksWereOpen; });
$("print").addEventListener("click", () => { if (report) window.print(); });
$("download").addEventListener("click", () => {
  if (!report) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type:"application/json"}));
  const anchor = node("a"); anchor.href = url; anchor.download = "credibiliti-assessment.json"; anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
$("clear-key").addEventListener("click", () => { $("api-key").value = ""; });
document.querySelector('[name="score_scale"]').addEventListener("change", event => {
  document.querySelector('[name="credit_score"]').max = event.target.value === "cibil" ? "900" : "850";
});
fetch("/health", {cache:"no-store"}).then(response => {
  if (!response.ok) throw new Error(); return response.json();
}).then(data => { $("connection-status").textContent = data.api_key_required ? "API online. A key is required for assessments." : "API online. This demonstration accepts requests without a key."; }).catch(() => { $("connection-status").textContent = "API unavailable. Open this website through the running backend server."; });

function availableEMI(metrics) {
  // Saved v2.0 reports contain the signed headroom and EMI, but no capacity field.
  return metrics.available_emi_inr ?? Math.max(0, metrics.monthly_payment_headroom_inr + metrics.monthly_emi_inr);
}

function capacityLine(metrics) {
  return "Available for a new EMI: " + money(availableEMI(metrics)) + "/month. Proposed EMI: " +
    money(metrics.monthly_emi_inr) + ". " + money(Math.abs(metrics.monthly_payment_headroom_inr)) +
    (metrics.monthly_payment_headroom_inr < 0 ? " over the example limit." : " left under the example limit.");
}

function caseReason(item) {
  const result = item.assessment;
  if (result.loan_status === "Conditional") {
    const best = result.alternatives[0];
    return "Fits at " + wholeMoney.format(best.principal_inr) + " over " + best.term_months + " months.";
  }
  return result.reason;
}

function caseCard(item) {
  const result = item.assessment, status = result.loan_status;
  const card = node("a", undefined, "file-card " + status.toLowerCase());
  card.href = "#bank/" + item.id;
  const badge = node("span", status, "file-status");
  badge.prepend(icon(status.toLowerCase()));
  const open = node("span", "Open case file ", "file-open");
  open.append(icon("next"));
  card.append(badge, node("h3", item.title), node("small", productNames[item.application.product]+" loan"), node("strong", wholeMoney.format(result.baseline.principal_inr), "file-amount"),
    node("p", document.documentElement.dataset.role === "bank" ? result.reason : caseReason(item)), node("span", "EMI " + wholeMoney.format(result.baseline.monthly_emi_inr) +
    " · " + item.application.loan_term_months + " months", "file-extra"), open);
  return card;
}

function renderWalkthrough(item) {
  const root = $("walkthrough"), base = item.assessment.baseline;
  const option = item.assessment.alternatives[0];
  root.replaceChildren();
  for (const [label,value] of [["EMI capacity", base.monthly_budget_inr], ["Requested EMI", base.monthly_emi_inr]]) {
    const line = node("div", undefined, "ledger-row"), bar = node("progress");
    bar.max = Math.max(base.monthly_budget_inr,base.monthly_emi_inr);
    bar.value = value;
    bar.setAttribute("aria-label", label);
    line.append(node("span",label), node("strong",wholeMoney.format(value)),bar);
    root.append(line);
  }
  const gap = base.monthly_emi_inr - base.monthly_budget_inr;
  root.append(node("strong", wholeMoney.format(gap) + " above the monthly budget", "emi-gap"));
  const details = node("details");
  details.append(node("summary", "See the calculation"),
    node("p", "42% of ₹1,00,000 is ₹42,000. Existing repayments use ₹20,000, leaving ₹22,000 for the new EMI."));
  if (option) details.append(node("p", "Reducing the principal to " + money(option.principal_inr) +
    " brings the monthly EMI to " + money(option.monthly_emi_inr) + "."));
  root.append(details);
}

function openBorrower(route, item) {
  if (borrowerMode !== route) {
    const form = $("assessment-form");
    if (borrowerMode) drafts.set(borrowerMode, Object.fromEntries(new FormData(form)));
    form.reset();
    const values = drafts.get(route) || item?.application || (route === "sample" ? sample : {});
    for (const [name,value] of Object.entries(values)) form.elements[name].value = value;
    form.elements.credit_score.max = form.elements.score_scale.value === "cibil" ? "900" : "850";
    form.querySelector(".coapp").open = Number(form.elements.coapplicant_monthly_income_inr.value) > 0;
    $("scenario-form").reset();
    resetReport();
    borrowerMode = route;
  }
  $("borrower-title").textContent = item?.title || (route === "sample" ? "Sample borrower profile" : "Your assessment");
  $("borrower-intro").textContent = item || route === "sample" ? "Edit these fictional figures and run the check to explore another outcome." :
    "Enter your cash flow, proposed loan and reported credit profile.";
  $("return-draft").hidden = !item;
  $("borrower-title").focus();
}

async function showView() {
  const route = location.hash.slice(1), revision = ++bankRevision;
  const caseView = route.startsWith("bank/"), trial = route.startsWith("try/");
  const bankOverview = route === "bank-overview";
  const bank = route === "bank" || caseView || bankOverview;
  if (route === "archive" || route === "saved") { location.replace("#account"); return; }
  const savedView = route.startsWith("saved/");
  const borrowing = route === "check" || route === "sample" || trial || route.startsWith("revise/");
  const bankLab = route === "bank-lab", research = route === "research" || bankLab, account = route === "account" || route === "bank-login";
  const planning = ["plan","builder"].includes(route);
  $("planning-page").hidden = !planning;
  $("planning-page").replaceChildren();
  const home = !planning && !savedView && !bank && !borrowing && !account && !research;
  const bankTheme = bank || bankLab || route === "bank-login";
  document.documentElement.dataset.role = bankTheme ? "bank" : "borrower";
  document.documentElement.dataset.scene = account ? "login" : home || bankOverview ? "overview" : "workspace";
  const crest = bankTheme ? "/assets/crest-bank.svg" : "/assets/crest.svg";
  document.querySelector(".brand img").src = document.querySelector('link[rel="icon"]').href = crest;
  $("account-link").href = bankTheme ? "#bank-login" : "#account";
  $("account-link").textContent = bankTheme ? "Review queue" : "My workspace";
  $("welcome").hidden = !home;
  $("bank-overview").hidden = !bankOverview;
  $("gallery").hidden = !home && !bankOverview && route !== "bank";
  $("account").hidden = !account;
  $("research").hidden = !research;
  $("borrower").hidden = true;
  $("product-page").hidden = !(borrowing || caseView || savedView);
  $("header-account").href = $("header-account").dataset.destination || (bankTheme ? "#bank-login" : "#account");
  $("bank").hidden = !caseView;
  $("bank-report").hidden = true;
  $("gallery-link").hidden = !bankTheme;
  $("home-link").href = document.querySelector(".brand").href = bankTheme ? "#bank-overview" : "#home";
  $("check-link").hidden = bankTheme;
  $("research-link").href = bankTheme ? "#bank-lab" : "#research";
  for (const [id, active] of [["borrower-role",!bankTheme],["home-link",home || bankOverview],["bank-link",bankTheme],
    ["research-link",research],["account-link",account || savedView],["check-link",borrowing],["gallery-link",route==="bank" || caseView]]) {
    $(id).setAttribute("aria-current",active ? "page" : "false");
  }
  if (planning) return openPlanning(route,revision);
  if (savedView) return openSavedRecord(route.slice(6), revision);
  if (borrowing || caseView) { $("bank").hidden = true; return openProductPage(route, revision); }
  if (account || research) return $(account ? "account-title" : "research-title").focus();

  const status = $("gallery-status");
  $("retry-bank").hidden = true;
  status.textContent = "Loading fictional cases…";
  $("case-cards").replaceChildren();
  (home ? $("welcome-title") : bankOverview ? $("bank-overview-title") : $("gallery-title")).focus();
  if (bankOverview) {
    $("bank-example-reason").textContent = "";
    $("bank-resume").href = "#bank-login";
    $("bank-resume").textContent = "Sign in to track reviews";
  }
  try {
    const cases = await api("/v3/examples");
    if (revision !== bankRevision) return;
    status.textContent = "";
    $("case-cards").replaceChildren(...cases.map(caseCard));
    const renovation = cases.find(item => item.id === "renovation");
    renderWalkthrough(renovation);
    if (bankOverview) {
      $("bank-example-reason").textContent = renovation.assessment.loan_status + ". " + renovation.assessment.reason;
      try {
        const reviews = await privateRequest("bank/reviews");
        if (revision === bankRevision) resumeReview($("bank-resume"), cases, reviews);
      } catch (error) {
        if (revision === bankRevision && ![401,403].includes(error.status)) status.textContent = "Review progress is temporarily unavailable.";
      }
    }
  } catch (error) {
    if (revision !== bankRevision) return;
    status.textContent = error.message;
    status.after($("retry-bank"));
    $("retry-bank").hidden = false;
    $("case-cards").replaceChildren();
    $("walkthrough").replaceChildren(node("p","The example figures are available when the API is connected."));
  }
}
$("retry-bank").addEventListener("click",showView);
window.addEventListener("hashchange", showView);
window.addEventListener("DOMContentLoaded", showView);
