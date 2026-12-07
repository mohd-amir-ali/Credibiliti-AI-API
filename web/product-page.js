"use strict";

const productDrafts = new Map();
const draftOrigins = new Map();
const dirtyDrafts = new Set();
window.addEventListener("beforeunload", event => {
  if (!dirtyDrafts.size) return;
  event.preventDefault();
  event.returnValue = "";
});
let catalogueData, activeProduct = "education", editorContext = "check";
let personalChoice = "education";
let reviewedApplication, completedProduct, pendingProductSave = false, productRevision = 0;
const productNames = {education:"Education", personal:"Personal", home:"Home", vehicle:"Vehicle", business:"Business"};
const productIcons = {education:"education", personal:"personal", home:"home", vehicle:"vehicle", business:"bank"};
const notes = {
  education:"Use the borrower arrangement from your scheme. Enter confirmed funding and the income of the people supporting repayment. Acceptance of family support depends on the lender. This illustration assumes the full amount is drawn at the start. Simple interest during study and grace is paid monthly or added once when repayment begins.",
  personal:"Include existing EMIs in monthly repayments. The policy also checks your reported credit score, credit use, employment tenure and payment history.",
  home:"Use the household’s take-home income and existing debt. The policy tests the payment at the entered rate and again at a rate two percentage points higher.",
  vehicle:"Use the on-road price including registration and fees. Only confirmed additional cash can increase your down payment in a tested alternative.",
  business:"Use revenue and operating expenses for the same business. The example policy requires weaker-month operating cash to cover total monthly debt payments at least 1.25 times."
};
function sampleFor(id) { return catalogueData.find(item=>item.id===id).example; }
function words(value) { return String(value).replaceAll("_"," "); }
function schemaFor(id) { return catalogueData.find(item=>item.id===id).schema.properties; }
function draftKey() { return editorContext + "/" + activeProduct; }
function productStage(stage) {
  for (const name of ["editor","review","report"]) $("product-"+name).hidden = name !== stage;
}
function forgetProducts() {
  productDrafts.clear();
  draftOrigins.clear();
  dirtyDrafts.clear();
  personalChoice = activeProduct = "education";
  reviewedApplication = completedProduct = undefined;
  pendingProductSave = false;
  productRevision++;
  $("product-report").replaceChildren();
  $("product-summary").replaceChildren();
  $("product-fields").replaceChildren();
}
function fieldValue(key,value) {
  if (key.endsWith("_inr")) return money(value);
  return words(value);
}
function fact(list,label,value) {
  const row = node("div");
  row.append(node("dt",label),node("dd",value));
  list.append(row);
}
function visibleMetadata(product, draft) {
  return catalogueData.find(item=>item.id === product).fields.filter(field =>
    Object.entries(field.visible_when).every(([name, allowed])=>allowed.includes(draft[name])));
}
function activeFields() {
  return visibleMetadata(activeProduct, productDrafts.get(draftKey()) || {}).map(field=>field.name);
}

function payerSummary(app) {
  if (app.product !== "education" || !app.payer) return "";
  const subject = {student:"the student",parent_or_guardian:"the parent or guardian",both:"both the student and the parent or guardian"};
  const applicant = app.applicant ? "You are filling this in as " + subject[app.applicant] + ". " : "";
  return applicant + "The policy counts the income and existing repayments of " + subject[app.payer] + ".";
}
function updatePayer() {
  const message = payerSummary({...productDrafts.get(draftKey()),product:activeProduct});
  $("payer-note").textContent = message;
  $("payer-note").hidden = !message;
}
function reviewGroup(key) {
  return catalogueData.find(item=>item.id === activeProduct).fields.find(field=>field.name === key).group;
}
function draftSource() {
  return draftOrigins.get(draftKey())?.source || (editorContext === "sample" || editorContext.startsWith("try/") ? "fictional" : "personal");
}
function drawFields() {
  const draft = productDrafts.get(draftKey()) || {};
  const fields = visibleMetadata(activeProduct, draft);
  $("product-fields").replaceChildren(...fields.map(field=>catalogueInput(activeProduct, field, draft)));
  for (const field of fields) {
    const input = $("product-form").elements[field.name];
    if (input.tagName === "INPUT") addFieldHelp(input,fieldValue(field.name,sampleFor(activeProduct)[field.name] ?? 0),field.hint);
  }
}
function drawEditor() {
  productStage("editor");
  $("product-title").textContent = "Assess a loan";
  const fictional = draftSource() === "fictional";
  $("product-kicker").textContent = fictional ? "Fictional example" : editorContext.startsWith("revise/") ? "Revising a saved report" : "Client assessment";
  $("own-figures").hidden = !fictional;
  $("product-form-title").textContent = productNames[activeProduct] + " loan";
  $("product-note").textContent = notes[activeProduct];
  $("product-description").textContent = fictional ? "Fictional figures for exploring this policy." : "Enter amounts in Indian rupees. Your draft stays in this tab until you close or reload it.";
  $("use-example").hidden = editorContext !== "check";
  $("use-example").textContent = "Try a fictional "+productNames[activeProduct].toLowerCase()+" example";
  $("use-example").href = "#sample";
  $("product-choices").closest("fieldset").hidden = editorContext.startsWith("revise/");
  $("product-choices").replaceChildren(...catalogueData.map(item=>{
    const button = node("button",undefined,"product-choice");
    button.type = "button";
    button.setAttribute("aria-pressed",String(item.id===activeProduct));
    button.append(icon(productIcons[item.id]),node("strong",productNames[item.id]),node("small",item.description));
    button.addEventListener("click",()=>{
      activeProduct=item.id;
      if(editorContext==="check") personalChoice=activeProduct;
      if(editorContext==="sample" && !productDrafts.has(draftKey())) productDrafts.set(draftKey(),{...sampleFor(activeProduct)});
      invalidateProduct();
      drawEditor();
      $("product-choices").querySelector('[aria-pressed="true"]').focus();
    });
    return button;
  }));
  drawFields();
  updatePayer();
}
function invalidateProduct() {
  productRevision++;
  reviewedApplication = completedProduct = undefined;
  pendingProductSave = false;
  $("product-report").replaceChildren();
  $("product-message").textContent="";
  $("complete-product").disabled=false;
}
async function openProductPage(route, version) {
  productRevision++;
  productStage("");
  $("own-figures").hidden = true;
  $("product-message").textContent="Opening assessment…";
  try {
    catalogueData ||= await api("/v3/products");
    if(version!==bankRevision) return;
    if (route.startsWith("revise/")) {
      const id = route.slice(7);
      if (!/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id)) throw Error("Invalid saved report link.");
      const parent = await privateRequest("assessments/"+id);
      if (version !== bankRevision) return;
      editorContext = route;
      activeProduct = parent.application.product || "personal";
      const old = parent.application;
      const values = old.product ? {...old} : {...old, product:"personal",
        monthly_income_inr:old.monthly_income_inr+(old.coapplicant_monthly_income_inr || 0),
        monthly_debt_inr:old.monthly_debt_inr+(old.coapplicant_monthly_debt_inr || 0),
        credit_score:old.score_scale === "cibil" ? old.credit_score : "",
        late_payments:old.delinquencies_24m, utilization_pct:old.revolving_utilization_pct};
      if (!productDrafts.has(draftKey())) productDrafts.set(draftKey(),values);
      draftOrigins.set(draftKey(),{previous_id:id,source:parent.source || "personal"});
      invalidateProduct(); drawEditor();
    } else if(route.startsWith("bank/") || route.startsWith("try/")) {
      const examples=await api("/v3/examples");
      if(version!==bankRevision) return;
      const item=examples.find(ex=>ex.id===route.split("/")[1]);
      if(!item) throw Error("Choose a fictional case from the gallery.");
      if(route.startsWith("bank/")) {
        $("product-kicker").textContent="Completed fictional assessment";
        renderProductResult(item.application,item.assessment,item);
      } else {
        editorContext=route; activeProduct=item.application.product;
        if(!productDrafts.has(draftKey())) productDrafts.set(draftKey(),{...item.application});
        invalidateProduct(); drawEditor();
      }
    } else {
      editorContext=route==="sample"?"sample":"check";
      if(editorContext==="check") activeProduct=personalChoice;
      if(editorContext==="sample" && !productDrafts.has(draftKey())) productDrafts.set(draftKey(),{...sampleFor(activeProduct)});
      invalidateProduct(); drawEditor();
    }
    $("product-message").textContent="";
    $("product-title").focus();
  } catch(error) {
    if(version!==bankRevision)return;
    const retry=node("button","Retry");
    retry.onclick=showView;
    $("product-message").replaceChildren(document.createTextNode(error.message+" "),retry);
  }
}

$("product-form").addEventListener("input",event=>{
  const field=event.target;
  if(!field.name)return;
  const draft=productDrafts.get(draftKey()) || {};
  draft[field.name]=field.value;
  productDrafts.set(draftKey(),draft);
  if (draftSource() !== "fictional" && Object.values(draft).filter(value=>value!=="").length >= 3) dirtyDrafts.add(draftKey());
  invalidateProduct();
  if(field.name==="payer") { drawFields(); $("product-form").elements.payer.focus(); }
  updatePayer();
});
$("product-form").addEventListener("invalid",()=>{
  $("product-message").textContent="More information needed. Complete the highlighted field to review your figures.";
},true);
$("product-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const version=++productRevision, routeVersion=bankRevision;
  const application={product:activeProduct};
  for(const [k,v] of new FormData(event.target)) application[k]=readControl(event.target.elements[k]);
  try {
    const review=await api("/v3/assessments/review",application);
    if(version!==productRevision || routeVersion!==bankRevision)return;
    reviewedApplication=application;
    $("product-message").textContent="";
    $("review-title").textContent=productNames[activeProduct]+" loan · "+money(review.principal_inr);
    const list=$("product-summary"); list.replaceChildren();
    if (activeProduct === "education") list.append(node("p",payerSummary(application)));
    const groups = new Map();
    for (const key of activeFields()) {
      const name = reviewGroup(key);
      if (!groups.has(name)) {
        const section = node("section",undefined,"review-group"), header = node("header");
        const edit = node("button","Edit");
        edit.setAttribute("aria-label","Edit "+name);
        edit.onclick = () => {
          invalidateProduct(); drawEditor();
          $("product-form").elements[key].focus();
        };
        header.append(node("h3",name),edit);
        const facts = node("dl",undefined,"case-facts");
        section.append(header,facts); list.append(section); groups.set(name,facts);
      }
      fact(groups.get(name),schemaFor(activeProduct)[key].title,fieldValue(key,application[key]));
    }
    productStage("review"); $("review-title").focus();
  } catch(error) { if(version===productRevision && routeVersion===bankRevision)$("product-message").textContent=error.message; }
});
$("edit-product").onclick=()=>{invalidateProduct();drawEditor();$("product-title").focus();};
$("complete-product").onclick=async ()=>{
  if(!reviewedApplication)return;
  const version=++productRevision, routeVersion=bankRevision, application=reviewedApplication, objective=$("product-objective").value;
  $("complete-product").disabled=true;
  try {
    const assessment=await api("/v3/assessments/complete",{application,objective,confirmed:true});
    if(version!==productRevision || routeVersion!==bankRevision)return;
    completedProduct={application,assessment,id:crypto.randomUUID(),key:draftKey(),source:draftSource(),...draftOrigins.get(draftKey())};
    $("product-message").textContent="";
    renderProductResult(application,assessment);
    $("product-title").focus();
  } catch(error) { if(version===productRevision && routeVersion===bankRevision)$("product-message").textContent=error.message; }
  finally { if(version===productRevision)$("complete-product").disabled=false; }
};
function educationTimeline(application, base) {
  const block = node("section");
  block.append(node("h3","Education repayment timeline"),node("p",payerSummary(application)));
  const list = node("ol",undefined,"phase-list");
  const accrues = application.study_interest === "add_to_balance";
  const interest = base.principal_inr * application.interest_rate_apr / 1200;
  const payer = {student:"Student",parent_or_guardian:"Parent or guardian",both:"Student and parent or guardian"}[application.payer];
  for (const [label,months,monthly,repayment] of [
    ["During study",application.course_months,base.details.study_payment_inr,false],
    ["During grace",application.grace_months,base.details.study_payment_inr,false],
    ["Repayment",application.loan_term_months,base.monthly_emi_inr,true]]) {
    const phase = node("li");
    phase.append(node("strong",label),node("p",months+" months"));
    if (months) {
      phase.append(node("p",monthly ? payer+" pays "+money(monthly)+" per month." : "No monthly payment is due."));
      phase.append(node("small",repayment ? "Starting balance "+money(base.details.repayment_balance_inr) :
        accrues ? money(interest*months)+" interest accrues for capitalization." : "Interest is paid each month."));
    }
    list.append(phase);
  }
  block.append(list); return block;
}

function editResult(application, changes, example) {
  const saved = location.hash.startsWith("#saved/") || completedProduct?.stored;
  const route = example ? "try/"+example.id : saved ? "revise/"+completedProduct.id : editorContext;
  const key = route+"/"+application.product;
  productDrafts.set(key,{...application,...changes});
  if (!example && completedProduct?.source !== "fictional") dirtyDrafts.add(key);
  if (location.hash.slice(1) !== route) location.hash = route;
  else { invalidateProduct(); drawEditor(); $("product-form-title").scrollIntoView?.({block:"center"}); }
}

function revisionDetails(snapshot, props) {
  const history = node("section",undefined,"panel");
  history.append(node("h2","Version "+snapshot.revision+" · Changes since the previous report"));
  const highlights = node("ul",undefined,"delta-summary");
  highlights.append(node("li","Outcome · "+snapshot.previous_status+" → "+snapshot.assessment.loan_status));
  for (const [key,title] of [["monthly_emi_inr","Monthly payment"],["total_interest_inr","Total interest"]]) {
    const before = snapshot.previous_metrics?.[key];
    highlights.append(node("li",title+" · "+(before == null ? "Earlier figure unavailable" : amountChange(snapshot.assessment.baseline[key]-before))));
  }
  history.append(highlights);
  const list = node("dl",undefined,"case-facts");
  fact(list,"Policy outcome",snapshot.previous_status+" → "+snapshot.assessment.loan_status);
  if (snapshot.previous_policy !== snapshot.assessment.policy_id) fact(list,"Policy",snapshot.previous_policy+" → "+snapshot.assessment.policy_id);
  for (const [key, pair] of Object.entries(snapshot.changes || {})) {
    fact(list,props[key]?.title || words(key),pair.map(value=>value == null ? "Not supplied" : fieldValue(key,value)).join(" → "));
  }
  const prior = node("a","Open previous report");
  prior.href = "#saved/"+snapshot.previous_id;
  history.append(list,prior); return history;
}

function renderProductResult(application,result,example) {
  productStage("report");
  const root=$("product-report"), base=result.baseline, props=schemaFor(application.product);
  $("product-title").textContent=example?.title || productNames[application.product]+" loan assessment";
  const panel=node("section",undefined,"panel decision");
  const heading=node("h2",result.loan_status+" under the example policy");
  heading.dataset.outcome=result.loan_status;
  heading.prepend(icon(result.loan_status.toLowerCase()));
  panel.append(node("p","Loan status · "+result.policy_id,"eyebrow"),heading,node("p",result.reason));
  const list=node("dl",undefined,"case-facts");
  for(const [label,val] of [["Principal",base.principal_inr],["Monthly payment",base.monthly_emi_inr],["Available each month",base.monthly_budget_inr],["Total interest",base.total_interest_inr]]) fact(list,label,money(val));
  const deciding = base.checks.find(check=>result.deciding_rule_id && check.rule_id===result.deciding_rule_id) || base.checks.find(check=>!check.passed) || base.checks.find(check=>check.code === "repayment");
  if (deciding?.unit) {
    const metric = node("div",undefined,"deciding-figure");
    metric.append(node("span",deciding.label),node("strong",ruleValue(deciding.observed,deciding.unit)),
      node("small","Policy threshold "+deciding.operator+" "+ruleValue(deciding.threshold,deciding.unit)));
    panel.append(metric);
  }
  panel.append(list);
  if(application.product==="education") panel.append(educationTimeline(application,base));
  if(base.monthly_gap_inr>0)panel.append(node("p",money(base.monthly_gap_inr)+" above the monthly budget.","capacity"));
  const timeline=node("dl",undefined,"case-facts");
  for(const [key,value] of Object.entries(base.details))fact(timeline,words(key.replace(/_inr$/,"")),fieldValue(key,value));
  if(timeline.children.length)panel.append(node("h3","Product details"),timeline);
  const alternatives=node("section",undefined,"panel");
  alternatives.append(node("h2","Tested alternatives"));
  if(!result.alternatives.length)alternatives.append(node("p","No tested change produced another passing option under these assumptions."));
  let pinned = 0;
  const compare = node("table",undefined,"option-table");
  const start = new Date();
  const monthLabel = date => date.toLocaleDateString("en-IN",{month:"short",year:"numeric"});
  const payoff = term => monthLabel(new Date(start.getFullYear(),start.getMonth()+term+(application.course_months||0)+(application.grace_months||0),1));
  function compareOption(index) {
    const option=result.alternatives[index];
    compare.replaceChildren();
    const caption = node("caption","Estimated dates assume funding in "+monthLabel(start)+".");
    compare.append(caption);
    const header = compare.createTHead().insertRow();
    for (const label of ["Measure","Original","Selected option"]) {
      const th = node("th",label); th.scope="col"; header.append(th);
    }
    const cash = application.down_payment_inr ?? application.contribution_inr ?? 0;
    const body = compare.createTBody();
    for (const [label,before,after] of [
      ["Amount financed",money(base.principal_inr),money(option.principal_inr)],
      ["Cash contribution today",money(cash),money(option.changes.down_payment_inr ?? option.changes.contribution_inr ?? cash)],
      ["Additional cash needed",money(0),money((option.changes.down_payment_inr ?? option.changes.contribution_inr ?? cash)-cash)],
      ["Monthly payment",money(base.monthly_emi_inr),money(option.monthly_emi_inr)],
      ["Final payment",payoff(application.loan_term_months),payoff(option.term_months)],
      ["Total interest",money(base.total_interest_inr),money(option.total_interest_inr)]]) {
      const row = body.insertRow(), title=node("th",label);
      title.scope="row"; row.append(title,node("td",before),node("td",after));
    }
  }
  if(result.alternatives.length) {
    alternatives.append(node("p","Compare passing options with the original request. Select an option to keep its figures in view."),compare);
    compareOption(pinned);
  }
  for(const [i,option] of result.alternatives.entries()){
    const card=node("article",undefined,"option-result"); card.tabIndex=0;
    card.append(node("h3",(i===0?"First by your preference · ":"")+money(option.principal_inr)+" over "+option.term_months+" months"));
    for(const [key,value] of Object.entries(option.changes))card.append(node("p",props[key].title+" from "+fieldValue(key,application[key])+" to "+fieldValue(key,value)));
    for(const [key,label] of [["monthly_emi_inr","Monthly payment"],["total_interest_inr","Total interest"]]){
      const delta=option[key]-base[key];
      card.append(node("p",label+" "+money(option[key])+" · "+money(Math.abs(delta))+(delta<0?" less":delta>0?" more":" change")));
    }
    const pin=node("button","Compare this option");
    pin.setAttribute("aria-pressed",String(i===pinned));
    pin.onclick=()=>{
      pinned=i;compareOption(i);
      for(const button of alternatives.querySelectorAll("button[aria-pressed]"))button.setAttribute("aria-pressed",String(button===pin));
    };
    card.onmouseenter=card.onfocusin=()=>compareOption(i);
    card.onmouseleave=card.onfocusout=()=>compareOption(pinned);
    const use = node("button","Use these figures","primary");
    use.onclick = ()=>editResult(application,option.changes,example);
    card.append(pin,use);alternatives.append(card);
  }
  const evidence=node("details",undefined,"panel");
  evidence.append(node("summary","See the policy checks and assumptions"),node("p",notes[application.product]));
  if (deciding?.policy_revision) evidence.append(node("p","Policy release "+deciding.policy_revision+" · Effective "+deciding.effective_from));
  for(const c of base.checks) {
    const description=node("p",(c.passed?"Pass · ":"Needs attention · ")+c.explanation);
    if(c.rule_id) description.append(node("small"," · "+c.rule_id));
    evidence.append(description);
  }
  const actions=node("div",undefined,"actions");
  if(example){
    const edit=node("a","Try this fictional case","action primary"); edit.href="#try/"+example.id;
    const back=node("a","Case gallery","action");back.href="#bank";actions.append(edit,back);
  } else {
    const edit=node("button","Edit and reassess");
    edit.onclick=()=>editResult(application,{});
    const save=node("button",completedProduct?.previous_id ? "Save as a new version" : "Save to my workspace","primary");save.onclick=()=>saveProductReport(save);
    const download=node("button","Download report");
    download.onclick=()=>{
      const url=URL.createObjectURL(new Blob([JSON.stringify({application,assessment:result},null,2)],{type:"application/json"}));
      const a=node("a");a.href=url;a.download="credibiliti-"+application.product+".json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    };
    const print=node("button","Print report");print.onclick=()=>window.print();
    if (!location.hash.startsWith("#saved/")) actions.append(save);
    actions.append(edit,download,print);
  }
  panel.append(actions);
  root.replaceChildren(panel,alternatives,evidence);
  if (!example && completedProduct?.revision > 1) panel.after(revisionDetails(completedProduct,props));
  if (example) root.append(reviewerWorksheet(example, base.checks));
  else {
    root.append(offerPanel(application,base), cashPanel(application));
    if (application.product === "education") root.append(semesterPanel(application));
    root.append(redactedPanel(application,result));
  }
}
async function saveProductReport(button){
  const snapshot=completedProduct;
  if(!snapshot)return;
  button.disabled=true;
  try{
    await privateRequest("product-reports/"+snapshot.id,"PUT",{application:snapshot.application,objective:snapshot.assessment.objective,confirmed:true,source:snapshot.source,previous_id:snapshot.previous_id});
    if(snapshot!==completedProduct)return;
    pendingProductSave=false;
    snapshot.stored=true;
    dirtyDrafts.delete(snapshot.key);
    if(location.hash==="#account")await refreshAccount("Assessment saved.");else $("product-message").textContent="Saved to My workspace.";
  }catch(error){
    if(snapshot!==completedProduct)return;
    if(error.status===401 || error.status===403){pendingProductSave=true;location.hash="account";}
    else $(location.hash==="#account"?"account-status":"product-message").textContent=error.message;
  }finally{button.disabled=false;}
}
