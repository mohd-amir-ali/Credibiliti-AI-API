"use strict";

function amountChange(delta) {
  if (Math.abs(delta) < .005) return "No change";
  return money(Math.abs(delta)) + (delta < 0 ? " less" : " more");
}

function ruleValue(value, unit) {
  if (unit.startsWith("INR")) return money(value) + (unit.endsWith("/month") ? " / month" : "");
  return new Intl.NumberFormat("en-IN",{maximumFractionDigits:2}).format(value)+" "+unit;
}

function readControl(control) {
  if (control.dataset.currency) return Number(control.value.replaceAll(",",""));
  return control.type === "number" ? Number(control.value) : control.value;
}

function numberField(title, name, value, {unit="",min=0,max=1000000000,step=.01,currency=false}={}) {
  const label=node("label",title), input=node("input");
  if (unit) label.append(node("small",unit,"field-unit"));
  input.name=name; input.required=true;
  input.value=value ?? "";
  label.append(input);
  if (currency) {
    input.type="text"; input.inputMode="decimal"; input.dataset.currency="true";
    const preview=node("small",undefined,"amount-preview");
    const syntax=/^(?:\d+|\d{1,2}(?:,\d{2})*,\d{3}|\d{1,3},\d{3})(?:\.\d{1,2})?$/;
    function validate() {
      const n=readControl(input);
      const valid=syntax.test(input.value) && n>=min && n<=max;
      input.setCustomValidity(!input.value || valid ? "" : "Enter a rupee amount between "+money(min)+" and "+money(max)+" with up to two decimal places. Commas may use Indian grouping.");
      preview.textContent=input.value && valid ? money(n)+(n>=100000 ? " · "+new Intl.NumberFormat("en-IN",{maximumFractionDigits:3}).format(n/100000)+" lakh" : "") : "";
    }
    input.addEventListener("input",validate); label.append(preview); validate();
  } else {
    input.type="number"; input.min=min; input.max=max; input.step=step;
  }
  return label;
}

function selectField(title,name,options,value) {
  const label=node("label",title), select=node("select");
  select.name=name; select.required=true;
  for (const [id,text] of options) select.add(new Option(text,id));
  select.value=value ?? ""; label.append(select); return label;
}

function catalogueInput(product,field,draft) {
  const spec=schemaFor(product)[field.name], type=spec.anyOf?.[0] || spec;
  if (spec.enum) return selectField(spec.title,field.name,[["","Choose an option"],...spec.enum.map(v=>[v,words(v)])],draft[field.name]);
  const label=numberField(spec.title,field.name,draft[field.name],{unit:field.unit,min:type.minimum ?? 0,
    max:type.maximum,step:type.type==="integer" ? 1 : "any",currency:field.name.endsWith("_inr")});
  label.querySelector("input").placeholder="e.g. "+(sampleFor(product)[field.name] ?? 0);
  return label;
}

function cashInput(title,name,value,unit="₹ total",min=0) {
  return numberField(title,name,value,{unit,min,currency:true});
}

function monthsInput(title,name,value,min=1,max=360) {
  return numberField(title,name,value,{unit:"months",min,max,step:1});
}

function aprInput(name,value) {
  return numberField("Annual interest rate",name,value,{unit:"% per year",max:60,step:"any"});
}

function formValues(form) {
  return Object.fromEntries([...form.elements].filter(el=>el.name && el.value!=="").map(el=>[el.name,readControl(el)]));
}

function planningForm(title,description,action,calculate) {
  const panel=node("details",undefined,"panel planning-tool"), form=node("form");
  const fields=node("div",undefined,"planner-grid"), output=node("div");
  output.setAttribute("role","status");
  const submit=node("button",action,"primary"); submit.type="submit";
  form.append(fields,submit,output);
  let generation=0;
  form.onsubmit=async event=>{
    event.preventDefault();
    if (!form.reportValidity()) return;
    const request=++generation;
    submit.disabled=true; output.textContent="Calculating…";
    try { const result=await calculate(formValues(form),form); if(request===generation) output.replaceChildren(result); }
    catch (error) { if(request===generation) output.textContent=error.message; }
    finally { submit.disabled=false; }
  };
  form.oninput=()=>{generation++;output.replaceChildren();};
  panel.append(node("summary",title),node("p",description),form);
  return {panel,fields,form};
}

function figures(entries) {
  const list=node("dl",undefined,"case-facts");
  for (const [label,value] of entries) fact(list,label,value);
  return list;
}

function reversePanel() {
  const tool=planningForm("Start with a monthly payment","Estimate how much principal your budget supports once regular repayment begins. Enter the amount you need to finance after other funding.","Calculate borrowing capacity",async values=>{
    const result=await api("/v3/planning/reverse-budget",values);
    return figures([["Supported principal",money(result.supported_principal_inr)],["Funding gap",money(result.funding_gap_inr)]]);
  });
  tool.fields.append(cashInput("Affordable payment","monthly_payment_inr",null,"₹ / month",.01),
    cashInput("Funding target","funding_target_inr",null,"₹ total",.01),aprInput("interest_rate_apr",null),
    monthsInput("Repayment term","loan_term_months",null));
  return tool.panel;
}

function semesterPanel(application) {
  const tool=planningForm("Plan semester disbursements","Enter each draw at the start of its month. Simple interest accrues on the outstanding draws through the last grace month. The full-draw assessment uses its own assumptions.","Compare study-interest choices",async (values,form)=>{
    const {course_months,grace_months,interest_rate_apr,loan_term_months}=values;
    const draws=[...form.querySelectorAll(".draw-row")].map(row=>({
      month:readControl(row.querySelector('[name="draw_month"]')),amount_inr:readControl(row.querySelector('[name="draw_amount"]'))}));
    const r=await api("/v3/planning/semester-draws",{course_months,grace_months,interest_rate_apr,loan_term_months,draws});
    const report=figures([["Amount drawn",money(r.principal_inr)],["Interest before repayment",money(r.study_interest_inr)],
      ["Pay study interest monthly · repayment EMI",money(r.pay_monthly_emi_inr)],["Total paid",money(r.pay_monthly_total_inr)],
      ["Add study interest to balance · repayment EMI",money(r.capitalized_emi_inr)],["Total paid",money(r.capitalized_total_inr)]]);
    const detail=node("details"), schedule=node("ol");
    detail.append(node("summary","Monthly interest during study and grace"),schedule);
    r.monthly_study_interest_inr.forEach(v=>schedule.append(node("li",money(v))));
    const result=node("div"); result.append(report,detail); return result;
  });
  tool.fields.append(monthsInput("Course duration","course_months",application?.course_months,1,120),
    monthsInput("Grace after course","grace_months",application?.grace_months,0,36),aprInput("interest_rate_apr",application?.interest_rate_apr),
    monthsInput("Repayment term","loan_term_months",application?.loan_term_months));
  const draws=node("div"), add=node("button","Add a semester draw"); add.type="button";
  function insert(month) {
    const row=node("fieldset",undefined,"draw-row"), remove=node("button","Remove draw"); remove.type="button";
    remove.onclick=()=>{row.remove();update();};
    row.append(node("legend","Disbursement"),monthsInput("Month from course start","draw_month",month,1,120),
      cashInput("Amount drawn","draw_amount",null,"₹ total",.01),remove);draws.append(row); update();
  }
  function update() {
    for (const row of draws.children) row.querySelector("button").disabled=draws.children.length===1;
    add.disabled=draws.children.length>=40;
    tool.form.dispatchEvent(new Event("input"));
  }
  add.onclick=()=>insert(null); insert(1); tool.fields.append(draws,add);return tool.panel;
}

function offerPanel(application,base) {
  const purchase=application.price_inr ?? (application.product==="education" ? application.course_cost_inr-application.scholarship_inr : null);
  const tool=planningForm("Compare two lender offers","Enter both quotes for the same project. Cash today includes the contribution and fees. Policy checks use the stated loan terms and assume you can supply that contribution.","Compare confirmed offers",async values=>{
    function offer(prefix) {
      return Object.fromEntries(["principal_inr","interest_rate_apr","loan_term_months","fee_inr","fee_treatment"].map(k=>[k,values[prefix+k]]));
    }
    const {offer_a:a,offer_b:b}=await api("/v3/planning/compare-offers",{application,project_cost_inr:values.project_cost_inr,
      offer_a:offer("a_"),offer_b:offer("b_"),confirmed:true});
    const box=node("div"), changes=node("ul",undefined,"delta-summary");
    for (const [key,label] of [["cash_today_inr","Cash today"],["emi_inr","Monthly payment"],["total_project_cost_inr","Total project cost"]]) {
      const diff=b[key]-a[key];
      changes.append(node("li",label+" · "+(Math.abs(diff)<.005 ? "Same for both offers" : (diff<0 ? "Offer B" : "Offer A")+" costs "+money(Math.abs(diff))+" less")));
    }
    box.append(changes,comparisonTable("Offer comparison",["Measure","Offer A","Offer B"],[
      ["Policy status",a.loan_status,b.loan_status],...Object.entries({net_disbursement_inr:"Net lender disbursement",cash_today_inr:"Cash today",
        emi_inr:"Monthly payment",interest_inr:"Total interest",total_project_cost_inr:"Total project cost"}).map(([k,label])=>[label,money(a[k]),money(b[k])])]));
    return box;
  });
  const cost=cashInput("Same project cost after any scholarship","project_cost_inr",purchase ?? base.principal_inr,"₹ total",.01);
  if (purchase!==null) cost.querySelector("input").readOnly=true;
  tool.fields.append(cost);
  for (const prefix of ["a_","b_"]) {
    const group=node("fieldset"); group.append(node("legend","Offer "+prefix[0].toUpperCase()),
      cashInput("Principal",prefix+"principal_inr",base.principal_inr,"₹ total",.01),aprInput(prefix+"interest_rate_apr",application.interest_rate_apr),
      monthsInput("Repayment term",prefix+"loan_term_months",application.loan_term_months),cashInput("Lender fees",prefix+"fee_inr",0),
      selectField("Fee collection",prefix+"fee_treatment",[["upfront","Paid upfront"],["deducted","Deducted from disbursement"]],"upfront"));
    tool.fields.append(group);
  }
  const confirm=node("label","I reviewed both offers and their cash contributions."), check=node("input");
  check.type="checkbox";check.required=true;confirm.prepend(check);tool.fields.append(confirm);
  return tool.panel;
}

function comparisonTable(caption,headers,rows) {
  const wrap=node("div",undefined,"table-scroll"), table=node("table",undefined,"option-table");
  table.append(node("caption",caption)); const header=table.createTHead().insertRow();
  for (const h of headers) {const cell=node("th",h);cell.scope="col";header.append(cell);}
  const body=table.createTBody();
  for (const row of rows) {
    const tr=body.insertRow(); const label=node("th",row[0]);label.scope="row";tr.append(label);
    for (const value of row.slice(1)) {
      const cell=node("td"); if (value instanceof Node) cell.append(value); else cell.textContent=value;
      tr.append(cell);
    }
  }
  wrap.append(table);return wrap;
}

function cashPanel(application) {
  const business=application.product==="business", student=application.product==="education";
  const tool=planningForm(business?"Test a weaker sales quarter":"Check my household cash cushion",
    "This optional budget starts at the first regular repayment. Your policy outcome stays visible. "+
    (business?"The shock uses your weaker-month revenue before the entered sales reduction.":student?"Additional graduate earnings are delayed throughout the shock.":"The income reduction lasts for the entered months."),"Test cash flow",async values=>{
    const r=await api("/v3/planning/cash-flow",{application,...values});
    return figures([["Normal month after expenses and cushion",money(r.normal_monthly_remainder_inr)],
      ["Stressed month",money(r.stressed_monthly_remainder_inr)],["First month below the planned cushion",r.first_shortfall ? "Month "+r.first_shortfall.month+" · "+money(r.first_shortfall.shortfall_inr)+" short" : "Reserve covers all "+r.months_tested+" months"],
      ["Closing reserve",money(r.closing_reserve_inr)]]);
  });
  tool.fields.append(cashInput(business?"Other essential costs beyond operating expenses":"Household essentials","essentials_inr",null,"₹ / month"),
    cashInput("Cash cushion to set aside","monthly_cushion_inr",null,"₹ / month"),cashInput("Available reserve at repayment start","opening_reserve_inr",0),
    numberField(business?"Further fall in weak-month sales":"Drop in current payer income","income_drop_pct",0,{unit:"%",max:100}),
    monthsInput("Shock duration","shock_months",3,1,36));
  if (student) tool.fields.append(cashInput("Additional graduate income expected at repayment","graduate_income_inr",0,"₹ / month"));
  return tool.panel;
}

function redactedPanel(application,result) {
  const panel=node("details",undefined,"panel planning-tool"), preview=node("pre"), download=node("button","Download this preview");
  panel.append(node("summary","Prepare a redacted report"),node("p","Choose what the recipient sees. The download contains exactly the text in this preview."));
  const choices=[
    ["Policy result",()=>result.loan_status+" under the illustrative "+application.product+" policy ("+result.policy_id+")."],
    ["Payment summary",()=>"Monthly payment "+money(result.baseline.monthly_emi_inr)+". Total interest "+money(result.baseline.total_interest_inr)+"."],
    ["Rule outcomes",()=>result.baseline.checks.map(c=>(c.label || words(c.code))+" · "+(c.passed?"Passed":"Needs attention")).join("\n")]
  ];
  const boxes=[];
  function update() {
    preview.textContent=choices.filter((_,i)=>boxes[i].checked).map(([name,value])=>name+"\n"+value()).join("\n\n");
    download.disabled=!preview.textContent;
  }
  for (const [title] of choices) {
    const label=node("label",title), check=node("input");check.type="checkbox";check.checked=boxes.length===0;
    check.onchange=update;label.prepend(check);boxes.push(check);panel.append(label);
  }
  download.onclick=()=>{
    const url=URL.createObjectURL(new Blob([preview.textContent],{type:"text/plain;charset=utf-8"}));
    const link=node("a");link.href=url;link.download="loan-policy-summary.txt";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  panel.append(node("h3","Recipient preview"),preview,download);update();return panel;
}

function reviewerWorksheet(example,checks) {
  const panel=node("section",undefined,"panel planning-tool"), fields=new Map();
  const rows=checks.map(c=>{
    const note=node("textarea");note.maxLength=500;note.disabled=true;
    note.setAttribute("aria-label",(c.label || words(c.code))+" reviewer note");
    fields.set(c.rule_id,note);
    const status=node("span",c.passed?"Pass":"Needs clarification");
    status.dataset.outcome=c.passed?"Approved":"Conditional";
    status.prepend(icon(c.passed?"approved":"conditional"));
    return [c.label || words(c.code),ruleValue(c.observed,c.unit),c.operator+" "+ruleValue(c.threshold,c.unit),status,note];
  });
  const select=selectField("Case review status","review_status",[["in_progress","In progress"],["needs_clarification","Needs clarification"],["reviewed","Reviewed"]],"in_progress");
  const status=select.querySelector("select"), message=node("p"), save=node("button","Save worksheet");
  status.disabled=true;save.disabled=true;message.setAttribute("role","status");
  panel.append(node("h2","Reviewer worksheet"),node("p","The measured figure and threshold come from the policy applied to this fictional case."),
    comparisonTable("Rule evidence",["Rule","Evaluated","Threshold","Check","Private reviewer note"],rows),select,save,message);
  const path="bank/worksheets/"+example.id;
  async function load() {
    try {
      const data=await privateRequest(path);
      for (const [key,input] of fields) {input.value=data.notes[key] || "";input.disabled=false;}
      status.value=data.status;status.disabled=false;save.disabled=false;
    } catch(error) {
      if ([401,403].includes(error.status)) {
        const link=node("a","Sign in as a bank reviewer to add private notes");link.href="#bank-login";message.replaceChildren(link);
      } else message.textContent=error.message;
    }
  }
  save.onclick=async()=>{
    save.disabled=true;
    try {
      const notes=Object.fromEntries([...fields].filter(([,el])=>el.value.trim()).map(([key,el])=>[key,el.value.trim()]));
      await privateRequest(path,"PUT",{status:status.value,notes});
      message.textContent="Private worksheet saved.";
    } catch(error) {message.textContent=error.message;} finally {save.disabled=false;}
  };
  load();return panel;
}

function apiBuilder() {
  const root=node("section",undefined,"panel planning-tool");
  const product=selectField("Loan product","product",catalogueData.map(p=>[p.id,productNames[p.id]]),"education").querySelector("select");
  product.setAttribute("aria-label","Loan product");
  const mode=selectField("Assessment step","mode",[["review","Review figures"],["complete","Complete policy assessment"]],"review");
  const confirm=node("label","I have reviewed the figures and want to reveal the policy status."), consent=node("input");
  consent.type="checkbox";confirm.prepend(consent);
  const fields=node("div",undefined,"planner-grid"), json=node("textarea"), curl=node("pre"), response=node("pre");
  json.setAttribute("aria-label","Editable request JSON");json.rows=12;
  response.setAttribute("role","status");
  const fill=node("button","Load fictional example"), send=node("button","Send request","primary"), reset=node("button","Use form values");
  let draft={}, generation=0, custom=false;
  function endpoint(){return "/v3/assessments/"+mode.querySelector("select").value;}
  function updateCode() {
    generation++;response.textContent="";
    const quoted="'"+json.value.replaceAll("'","'\\''")+"'";
    curl.textContent="curl -X POST '"+location.origin+endpoint()+"' -H 'Content-Type: application/json' --data-binary "+quoted;
  }
  function sync() {
    custom=false;
    const application={product:product.value};
    for(const field of fields.querySelectorAll("input,select")) {
      if(field.value!=="") application[field.name]=field.checkValidity()?readControl(field):field.value;
    }
    const full=endpoint().endsWith("complete");
    confirm.hidden=!full;
    json.value=JSON.stringify(full?{application,objective:"smallest_change",confirmed:consent.checked}:application,null,2);
    updateCode();
  }
  function draw() {
    fields.replaceChildren(...visibleMetadata(product.value,draft).map(field=>catalogueInput(product.value,field,draft)));
    sync();
  }
  product.onchange=()=>{draft={};consent.checked=false;draw();};
  fields.oninput=e=>{draft[e.target.name]=e.target.value;consent.checked=false;if(e.target.name==="payer")draw();else sync();};
  mode.onchange=()=>{consent.checked=false;sync();};
  consent.onchange=()=>{
    if (!custom) return sync();
    try {
      const body=JSON.parse(json.value);
      body.confirmed=consent.checked;
      json.value=JSON.stringify(body,null,2);updateCode();
    } catch(error) {response.textContent=error.message;}
  };
  fill.onclick=()=>{draft={...sampleFor(product.value)};consent.checked=false;draw();};
  json.oninput=()=>{custom=true;consent.checked=false;updateCode();};reset.onclick=sync;
  send.onclick=async()=>{
    const version=++generation;
    try {
      const body=JSON.parse(json.value);
      if(endpoint().endsWith("complete") && !consent.checked) throw new Error("Confirm the reviewed figures before sending a completed assessment.");
      const result=await api(endpoint(),body);
      if (version===generation) response.textContent=JSON.stringify(result,null,2);
    }catch(error){if(version===generation) response.textContent=error.message;}
  };
  const code=node("details");code.append(node("summary","cURL request"),curl);
  const productLabel=node("label","Loan product");productLabel.append(product);
  root.append(productLabel,mode,fill,fields,confirm,reset,node("h2","Request JSON"),json,code,send,node("h2","Response"),response);
  draw();return root;
}

async function openPlanning(route,revision) {
  const root=$("planning-page");
  const title=node("h1",route==="plan"?"Loan planner":"Assessment API builder");
  title.tabIndex=-1;root.replaceChildren(title);title.focus();
  if (route==="plan") {
    const reverse=reversePanel();reverse.open=true;
    const link=node("a","Assess a loan to compare lender offers and stress-test repayments");link.href="#check";
    root.append(reverse,semesterPanel(),link);return;
  }
  try {
    catalogueData ||= await api("/v3/products");
    if(revision===bankRevision) root.append(apiBuilder());
  } catch(error) {if(revision===bankRevision)root.append(node("p",error.message));}
}
