"use strict";

let lastAccount = null;
let accountRevision = 0;
let registering = false;
let pendingSave = false;
let savedSource, saveId;
let returnToSaved;
const authChannel = typeof BroadcastChannel === "function" ? new BroadcastChannel("credibiliti-session") : null;
authChannel?.addEventListener("message", () => { forgetProducts(); location.reload(); });

async function privateRequest(path, method = "GET", data) {
  const headers = {"X-Credibiliti-Request": "workspace"};
  const key = $("api-key").value.trim();
  if (key) headers["X-API-Key"] = key;
  if (data !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch("/v2/" + path, {
    method, headers, credentials: "same-origin", cache: "no-store",
    body: data === undefined ? undefined : JSON.stringify(data)
  });
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    const error = new Error(typeof problem.detail === "string" ? problem.detail : "The request failed. Try again.");
    error.status = response.status;
    throw error;
  }
  if (response.status === 204) return;
  return response.headers.get("Content-Type")?.includes("application/octet-stream") ? response.blob() : response.json();
}

const requestedRole = () => location.hash === "#bank-login" ? "bank" : "client";

function showAccount(name) {
  const bank = requestedRole() === "bank";
  $("account-title").textContent = name ? (bank ? "Bank workspace" : "My workspace") : (bank ? "Bank Login" : "Client Login");
  $("account-role").textContent = bank ? "Fictional case review" : "Private client workspace";
  $("review-workspace").hidden = !name || !bank;
  if (name && lastAccount && lastAccount !== name) {
    forgetProducts();
    drafts.clear();
    borrowerMode = undefined;
    $("assessment-form").reset();
    $("scenario-form").reset();
    resetReport();
    $("report").querySelectorAll("#technical, #checks, #metrics, #contributions, #summary, #main-reason, #outcome")
      .forEach(element => element.replaceChildren());
    pendingSave = false;
    savedSource = saveId = undefined;
  }
  if (name) lastAccount = name;
  const selector = document.querySelector("#account .role-switch");
  selector.setAttribute("aria-label",name ? "Switch workspace" : "Choose sign-in role");
  $("borrower-role").textContent = name && !bank ? "Client workspace" : "Client Login";
  $("bank-link").textContent = name && bank ? "Bank workspace" : "Bank Login";
  $("borrower-role").prepend(icon("personal"));
  $("bank-link").prepend(icon("bank"));
  $("auth-form").hidden = Boolean(name);
  const guide = $("login-guide");
  guide.hidden = Boolean(name);
  guide.replaceChildren();
  if (!name) {
    const heading = node("h2", bank ? "Follow the deciding rule" : "See what your loan would cost");
    const description = node("p", bank
      ? "Open a fictional case, check its figures and compare the terms that would pass. Your queue remembers which files you reviewed."
      : "Review a loan privately, compare repayment options and keep the assessments you choose to save.");
    const link = node("a", bank ? "Explore the bank overview" : "Explore the five loan types");
    link.href = bank ? "#bank-overview" : "#check";
    guide.append(heading, description, link);
  }
  $("private-workspace").hidden = !name || bank;
  $("account-intro").textContent = name ? "Signed in as " + name : (bank ? "Sign in or create a practice reviewer account to track the fictional cases you have reviewed." : "Sign in to save and reopen your assessments and documents.");
  $("save-current").hidden = !name || bank || (!pendingProductSave && (!pendingSave || !baseline));
  if (!name) {
    $("review-queue").replaceChildren();
    $("saved-list").replaceChildren();
    $("document-list").replaceChildren();
    $("upload-form").reset();
  }
}

function handleAccountError(error) {
  if (error.status === 401) {
    accountRevision++;
    showAccount(null);
  }
  $("account-status").textContent = error.message;
}

function restoreSnapshot(data) {
  const form = $("assessment-form");
  form.reset();
  for (const [key, value] of Object.entries(data.application)) {
    if (form.elements[key]) form.elements[key].value = value;
  }
  form.elements.credit_score.max = form.elements.score_scale.value === "cibil" ? "900" : "850";
  form.querySelector("details").open = Boolean(data.application.coapplicant_monthly_income_inr);
  $("scenario-form").reset();
  resetReport();
  baseline = data.application;
  report = data.assessment;
  renderReport(report);
  $("product-page").hidden = true;
  $("borrower").hidden = false;
  $("compare").disabled = false;
  $("download").disabled = false;
  $("outcome").focus();
}

async function openSavedRecord(id, routeRevision) {
  invalidateProduct();
  $("own-figures").hidden = true;
  resetReport();
  productStage("");
  $("product-kicker").textContent = "My workspace";
  $("product-title").textContent = "Saved assessment";
  const message = $("product-message");
  message.textContent = "Opening saved assessment…";
  try {
    if (!/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id)) {
      throw Error("This assessment link is incomplete.");
    }
    const data = await privateRequest("assessments/" + id);
    if (routeRevision !== bankRevision) return;
    if (data.version === 3) {
      catalogueData ||= await api("/v3/products");
      if (routeRevision !== bankRevision) return;
      completedProduct = {...data, id};
      $("product-kicker").textContent = data.source === "fictional" ? "Saved fictional example" : "Saved assessment";
      $("own-figures").hidden = data.source !== "fictional";
      renderProductResult(data.application, data.assessment);
      $("product-title").focus();
    } else {
      restoreSnapshot(data);
      savedSource = baseline;
      saveId = id;
    }
    message.textContent = "";
  } catch (error) {
    if (routeRevision !== bankRevision) return;
    const link = node("a", error.status === 401 ? "Sign in to your workspace" : "My workspace");
    link.href = "#account";
    if (error.status === 401) link.addEventListener("click", () => { returnToSaved = id; });
    message.replaceChildren(document.createTextNode(error.message + " "), link);
  }
}

function recordButton(label, action) {
  const button = node("button", label);
  button.type = "button";
  button.addEventListener("click", async () => {
    const current = accountRevision;
    button.disabled = true;
    try { await action(current); }
    catch (error) { if (current === accountRevision) handleAccountError(error); }
    finally { button.disabled = false; }
  });
  return button;
}

function renderRecords(records, isDocument) {
  const container = $(isDocument ? "document-list" : "saved-list");
  container.replaceChildren();
  if (!records.length) {
    container.append(node("p", isDocument ? "Your uploaded PDFs appear here." : "Save a result from the calculator to see it here."));
  }
  for (const record of records) {
    const path = (isDocument ? "documents/" : "assessments/") + record.id;
    const row = node("article", undefined, "record");
    if (record.version === 3) row.append(node("p", [
      productNames[record.product]+" loan", record.source === "fictional" ? "Fictional example" : "",
      "Version "+(record.revision || 1)].filter(Boolean).join(" · "), "eyebrow"));
    const date = new Date(record.created * 1000).toLocaleString();
    row.append(node("strong", isDocument ? record.filename : record.name || wholeMoney.format(record.amount) + " · " + record.term + " months"));
    row.append(node("p", isDocument ? date + " · " + Math.ceil(record.bytes/1024) + " KiB" : date + " · " + wholeMoney.format(record.amount) + " · " + (record.loan_status || (record.meets_policy ? "Meets example policy" : "Outside example policy"))));
    const actions = node("div", undefined, "actions");
    actions.append(recordButton(isDocument ? "Download PDF" : "Open assessment", async current => {
      if (!isDocument) {
        location.hash = "saved/" + record.id;
        return;
      }
      const data = await privateRequest(path);
      if (current !== accountRevision) return;
      const url = URL.createObjectURL(data);
      const link = node("a");
      link.href = url;
      link.download = record.filename;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }));
    if (!isDocument) {
      const editor = node("form", undefined, "rename-form");
      editor.hidden = true;
      const label = node("label", "Assessment name");
      const input = node("input");
      input.required = true;
      input.maxLength = 80;
      label.append(input);
      const submit = node("button", "Save name");
      const cancel = node("button", "Cancel");
      cancel.type = "button";
      const rename = recordButton("Rename", () => {
        input.value = record.name || "";
        editor.hidden = false;
        input.focus();
      });
      cancel.addEventListener("click", () => { editor.hidden = true; rename.focus(); });
      editor.append(label, submit, cancel);
      editor.addEventListener("submit", async event => {
        event.preventDefault();
        const current = accountRevision;
        submit.disabled = true;
        try {
          await privateRequest(path + "/name", "PUT", {name:input.value.trim()});
          if (current === accountRevision) await refreshAccount("Assessment renamed.");
        } catch (error) { if (current === accountRevision) handleAccountError(error); }
        finally { submit.disabled = false; }
      });
      row.append(editor);
      actions.append(rename);
    }
    actions.append(recordButton("Delete", async current => {
      if (!window.confirm("Permanently delete this " + (isDocument ? "document" : "saved assessment") + "?")) return;
      await privateRequest(path, "DELETE");
      if (current === accountRevision) await refreshAccount("Deleted.");
    }));
    row.append(actions);
    container.append(row);
  }
}

function resumeReview(link, cases, reviews) {
  const next = cases.find(item => !reviews.includes(item.id));
  link.href = next ? "#bank/" + next.id : "#bank";
  link.textContent = next ? "Resume next unreviewed case · " + next.title : "All cases reviewed · Open case gallery";
}

function loginProgress(message = "", fullScreen = false) {
  const loader = $("login-loading");
  loader.hidden = !message;
  loader.classList.toggle("auth-overlay",fullScreen);
  loader.querySelector("span").textContent = message;
  loader.querySelector("img").src = requestedRole() === "bank" ? "/assets/crest-bank.svg" : "/assets/crest.svg";
  $("auth-form").setAttribute("aria-busy", String(Boolean(message)));
}

async function refreshAccount(message = "", fromLogin = false) {
  const current = ++accountRevision;
  $("auth-form").hidden = true;
  $("private-workspace").hidden = true;
  $("review-workspace").hidden = true;
  $("account-status").textContent = "";
  loginProgress("Opening your workspace…",fromLogin);
  try {
    const account = await privateRequest("auth/me");
    if (current !== accountRevision) return;
    setAccountNavigation(account);
    if (account.role !== requestedRole()) {
      showAccount(null);
      $("account-status").textContent = "Sign in here to switch accounts.";
      return;
    }
    if (account.role === "bank") {
      const [reviews, cases, worksheets] = await Promise.all([privateRequest("bank/reviews"), api("/v3/examples"), privateRequest("bank/worksheets")]);
      if (current !== accountRevision) return;
      showAccount(account.username);
      resumeReview($("queue-resume"), cases, reviews);
      $("review-count").textContent = reviews.length + " of " + cases.length + " fictional cases reviewed";
      $("review-queue").replaceChildren(...cases.map(item => {
        const row = node("article", undefined, "queue-row");
        const link = node("a", item.title);
        link.href = "#bank/" + item.id;
        const action = recordButton("Mark reviewed", async version => {
          await privateRequest("bank/reviews/" + item.id, "PUT", {});
          if (version === accountRevision) await refreshAccount("Review recorded.");
        });
        const outcome=node("span",item.assessment.loan_status);
        outcome.dataset.outcome=item.assessment.loan_status;outcome.prepend(icon(item.assessment.loan_status.toLowerCase()));
        row.append(link,outcome);
        if (worksheets?.[item.id] === "needs_clarification") row.append(node("strong","Needs clarification"));
        row.append(reviews.includes(item.id) ? node("strong", "Reviewed") : action);
        return row;
      }));
      $("account-status").textContent = message;
      return;
    }
    const [saved, documents] = await Promise.all([privateRequest("assessments"), privateRequest("documents")]);
    if (current !== accountRevision) return;
    showAccount(account.username);
    renderRecords(saved, false);
    renderRecords(documents, true);
    $("account-status").textContent = message;
  } catch (error) {
    if (current !== accountRevision) return;
    showAccount(null);
    $("account-status").textContent = error.message === "Sign in to open your workspace."
      ? (pendingSave || pendingProductSave ? "Sign in, then choose Save current assessment." : "") : error.message;
  } finally { if (current === accountRevision) loginProgress(); }
}

$("auth-mode").addEventListener("click", () => {
  registering = !registering;
  $("auth-title").textContent = $("auth-submit").textContent = registering ? "Create account" : "Sign in";
  $("auth-mode").textContent = registering ? "Use existing account" : "Create an account";
  $("register-help").hidden = !registering;
  $("auth-form").elements.password.autocomplete = registering ? "new-password" : "current-password";
  $("account-status").textContent = "";
});
let loginPoint = {x:innerWidth/2,y:innerHeight/2};
$("auth-submit").addEventListener("click", event => {
  const box = event.currentTarget.getBoundingClientRect();
  loginPoint = event.detail ? {x:event.clientX,y:event.clientY} : {x:box.left+box.width/2,y:box.top+box.height/2};
});
$("auth-form").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  $("auth-submit").disabled = $("auth-mode").disabled = true;
  const version = accountRevision;
  const role = requestedRole();
  if (dirtyDrafts.size && (role === "bank" || (lastAccount && lastAccount !== form.elements.username.value.toLowerCase())) &&
      !window.confirm("Switch accounts and discard the unsaved figures in this tab?")) {
    $("auth-submit").disabled = $("auth-mode").disabled = false;
    return;
  }
  loginProgress(registering ? "Creating your account…" : "Signing in…",true);
  $("account-status").textContent = "";
  try {
    await privateRequest(registering ? "auth/register" : "auth/login", "POST", {...Object.fromEntries(new FormData(form)), role});
    form.reset();
    authChannel?.postMessage("account changed");
    if (version !== accountRevision) { location.reload(); return; }
    if (role === "bank") forgetProducts();
    await refreshAccount("",true);
    if (role === "client" && returnToSaved && location.hash === "#account" && !$("private-workspace").hidden) {
      location.hash = "saved/" + returnToSaved;
      return;
    }
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const target = $(role === "bank" ? "review-workspace" : "private-workspace");
      const box = target.getBoundingClientRect();
      if (!target.hidden) target.animate([{clipPath:"circle(0% at "+(loginPoint.x-box.left)+"px "+(loginPoint.y-box.top)+"px)"},
        {clipPath:"circle(200% at 50% 50%)"}],{duration:480,easing:"ease-out"});
    }
  } catch (error) {
    if (version === accountRevision) {
      loginProgress();
      handleAccountError(error);
      $("account-status").focus();
    }
  }
  finally { $("auth-submit").disabled = $("auth-mode").disabled = false; }
});
for (const id of ["sign-out", "bank-sign-out"]) $(id).addEventListener("click", async () => {
  try {
    if (dirtyDrafts.size && !window.confirm("Sign out and discard the unsaved figures in this tab?")) return;
    await privateRequest("auth/logout", "POST", {});
    forgetProducts();
    authChannel?.postMessage("account changed");
    location.reload();
  } catch (error) { handleAccountError(error); }
});

async function saveAssessment(button) {
  if (!baseline) return;
  const source = baseline;
  if (savedSource !== source) {
    saveId = crypto.randomUUID();
    savedSource = source;
  }
  button.disabled = true;
  try {
    await privateRequest("assessments/" + saveId, "PUT", source);
    pendingSave = false;
    if (location.hash === "#account") await refreshAccount("Assessment saved.");
    else if (baseline === source) $("status").textContent = "Saved. Open My workspace to find this assessment.";
  } catch (error) {
    if (error.status === 401 || error.status === 403) {
      pendingSave = true;
      if (location.hash !== "#account") location.hash = "account";
      else handleAccountError(error);
    } else if (location.hash === "#account") handleAccountError(error);
    else $("status").textContent = error.message;
  } finally { button.disabled = false; }
}
for (const id of ["save-report", "save-current"]) $(id).addEventListener("click", () => id === "save-current" && pendingProductSave ? saveProductReport($(id)) : saveAssessment($(id)));

$("upload-form").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget, file = form.elements.document.files[0];
  if (!file) return;
  if (file.size > 2 * 1024 * 1024) {
    $("account-status").textContent = "Choose a PDF of 2 MiB or less.";
    return;
  }
  const button = form.querySelector("button");
  button.disabled = true;
  const current = accountRevision;
  try {
    const content = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(",")[1]);
      reader.onerror = () => reject(new Error("This file could not be read."));
      reader.readAsDataURL(file);
    });
    if (current !== accountRevision) return;
    await privateRequest("documents", "POST", {filename: file.name, content_base64: content});
    if (current !== accountRevision) return;
    form.reset();
    await refreshAccount("PDF stored in your workspace.");
  } catch (error) { if (current === accountRevision) handleAccountError(error); }
  finally { button.disabled = false; }
});

function accountNavigation() {
  if (location.hash !== "#account") returnToSaved = undefined;
  if (["#account", "#bank-login"].includes(location.hash)) {
    if (registering) $("auth-mode").click();
    $("auth-form").reset();
    showAccount(null);
    refreshAccount();
  }
  else accountRevision++;
}
window.addEventListener("hashchange", accountNavigation);
accountNavigation();

const factorLabels = {orig_credit_score: "US credit score", dti_pct: "Debt-to-income ratio",
  ltv_pct: "Loan-to-value ratio"};
let modelRevision = 0;
$("model-example").onclick = () => {
  const form = $("research-form");
  for (const [key,value] of Object.entries({orig_credit_score:748,dti_pct:36,ltv_pct:76})) form.elements[key].value = value;
  form.requestSubmit();
  $("model-study").open = true;
};
$("research-form").addEventListener("input", () => {
  modelRevision++;
  $("research-result").hidden = true;
  $("research-status").textContent = "";
});
$("research-form").addEventListener("submit", async event => {
  event.preventDefault();
  const current = ++modelRevision;
  const inputs = Object.fromEntries([...new FormData(event.currentTarget)].map(([key,v]) => [key, Number(v)]));
  $("research-status").textContent = "Running the trained model…";
  $("research-result").hidden = true;
  try {
    const result = await api("/v2/research/mortgage/explain", inputs);
    if (current !== modelRevision) return;
    $("prediction").textContent = (100 * result.probability).toFixed(1) + "% estimated chance of reaching 90 days past due";
    const factors = $("shap-factors");
    factors.replaceChildren();
    function addRow(label, value) {
      const row = node("div");
      row.append(node("dt", label), node("dd", value.toFixed(3)));
      factors.append(row);
    }
    const baselinePercent = 100 / (1 + Math.exp(-result.shap.base_value));
    addRow("Model baseline · " + baselinePercent.toFixed(2) + "% (log odds below)", result.shap.base_value);
    const magnitude = Math.max(...Object.values(result.shap.values).map(Math.abs), 0.001);
    for (const [key,value] of Object.entries(result.shap.values)) {
      addRow(factorLabels[key], value);
      const direction = value > 0 ? "Raised" : value < 0 ? "Lowered" : "No change";
      const factor = factors.lastChild;
      factor.tabIndex = 0;
      factor.title = factorLabels[key] + " · " + direction + " · " + value.toFixed(4) + " log odds";
      const cell = factor.lastChild;
      cell.prepend(node("small", direction + " · "));
      const chart = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      chart.setAttribute("viewBox", "0 0 200 10");
      chart.setAttribute("class", "factor-bar");
      chart.setAttribute("aria-hidden", "true");
      for (const [x1,y1,x2,y2] of [[100,0,100,10],[100,5,100 + 98*value/magnitude,5]]) {
        const line = document.createElementNS(chart.namespaceURI, "line");
        for (const [attr,num] of Object.entries({x1,y1,x2,y2})) line.setAttribute(attr,num);
        chart.append(line);
      }
      cell.append(chart);
    }
    addRow("Model output (log odds)", result.log_odds);
    const evaluation = result.evaluation;
    const percent = value => (100 * value).toFixed(2) + "%";
    $("model-metrics").textContent = "Across " + evaluation.test_rows.toLocaleString() +
      " mortgages from " + evaluation.test_vintage + ", the model predicted " +
      percent(evaluation.calibration.predicted) + " on average. " +
      percent(evaluation.calibration.observed) + " reached 90 days past due. ROC AUC " +
      evaluation.roc_auc.toFixed(3) + ".";
    $("research-status").textContent = "";
    $("research-result").hidden = false;
  } catch (error) { if (current === modelRevision) $("research-status").textContent = error.message; }
});


let studyLoading = false;
async function loadMortgageStudy() {
  if (studyLoading || !$("study-data").hidden) return;
  studyLoading = true;
  $("study-status").textContent = "Loading model statistics…";
  $("study-retry").hidden = true;
  try {
    const {train, test, preparation} = await api("/v2/research/mortgage/performance");
    const count = n => n.toLocaleString("en-US");
    const percent = n => (n * 100).toFixed(2) + "%";
    const cutoff = (test.classification.threshold * 100) + "%";
    $("study-counts").textContent = "Of " + count(preparation.originations) + " loans, " +
      count(preparation.excluded_features) + " had missing or out-of-range inputs and " +
      count(preparation.excluded_followup) + " had incomplete follow-up.";
    const metrics = [
      ["Loans evaluated", s => count(s.classification.rows)],
      ["Accuracy at " + cutoff, s => percent(s.classification.accuracy)],
      ["Always predicting no event", s => percent(s.classification.no_event_accuracy)],
      ["Events detected / actual", s => count(s.classification.true_positives) + " / " + count(s.classification.events)],
      ["Recall at " + cutoff, s => percent(s.classification.recall)],
      ["ROC AUC", s => s.roc_auc.toFixed(3)],
      ["Brier score", s => s.brier_score.toFixed(5)],
      ["Average prediction", s => percent(s.calibration.predicted)],
      ["Observed delinquency", s => percent(s.calibration.observed)]
    ];
    $("study-rows").replaceChildren(...metrics.map(([label, format]) => {
      const row = node("tr"), heading = node("th", label);
      heading.scope = "row";
      row.append(heading, node("td", format(train)), node("td", format(test)));
      return row;
    }));
    $("study-cutoff").textContent = "Accuracy counts correct classifications when probabilities of " +
      cutoff + " or higher are flagged. At that cutoff the model caught " +
      count(test.classification.true_positives) + " of the " + count(test.classification.events) +
      " test events. The lab displays continuous probabilities. The cutoff is only used here to report accuracy.";
    $("study-status").textContent = "";
    $("study-data").hidden = false;
  } catch (error) {
    $("study-status").textContent = error.message;
    $("study-retry").hidden = false;
  } finally { studyLoading = false; }
}
$("model-study").addEventListener("toggle", () => {
  if ($("model-study").open) loadMortgageStudy();
});
$("study-retry").addEventListener("click", loadMortgageStudy);


function setAccountNavigation(account) {
  const link = $("header-account");
  link.textContent = account ? (account.role === "bank" ? "Bank workspace" : "Client workspace") : "Sign in";
  link.dataset.destination = account ? (account.role === "bank" ? "#bank-login" : "#account") : "";
  link.href = link.dataset.destination || (document.documentElement.dataset.role === "bank" ? "#bank-login" : "#account");
}
if (!["#account","#bank-login"].includes(location.hash)) {
  const initialRevision = accountRevision;
  privateRequest("auth/me").then(account=>{
    if (initialRevision === accountRevision) setAccountNavigation(account);
  }).catch(()=>{});
}
