// Real browser journeys against disposable workspaces. Requires installed Chrome.
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const {once} = require("node:events");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {chromium} = require("playwright-core");

async function withServer(run) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "credibiliti-journeys-"));
  const python = path.resolve(".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
  const server = spawn(python, ["-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","0","--no-access-log"],
    {env:{...process.env,APP_ENV:"development",CREDIBILITI_API_KEY:"",CREDIBILITI_ORIGIN:"",CREDIBILITI_STORAGE_KEY:"",CREDIBILITI_DATA_DIR:dir},
     stdio:["ignore","ignore","pipe"]});
  const exited = once(server,"exit");
  try {
    const site = await new Promise((resolve,reject)=>{
      let log = "";
      server.stderr.on("data",chunk=>{
        log += chunk;
        const match = log.match(/Uvicorn running on (http:\/\/127\.0\.0\.1:\d+)/);
        if (match) resolve(match[1]);
      });
      server.once("error",reject);
      server.once("exit",()=>reject(new Error(log)));
    });
    await run(site);
  } finally {
    if (server.exitCode === null && !server.signalCode) server.kill();
    await exited;
    fs.rmSync(dir,{recursive:true,force:true});
  }
}

async function runJourney(browser, journey, mobile) {
  await withServer(async site=>{
    const context = await browser.newContext({viewport:{width:mobile?390:1280,height:850},hasTouch:mobile,
      reducedMotion:mobile?"reduce":"no-preference"});
    const p = await context.newPage();
    p.setDefaultTimeout(6000);
    const errors=[];
    p.on("pageerror",error=>errors.push(error.message));
    const act = async target=>{
      await target.waitFor({state:"visible"});
      if (mobile) return target.tap();
      let tabs = 0;
      while (!(await target.evaluate(el=>el === document.activeElement)) && tabs < 160) {
        await p.keyboard.press("Tab");
        tabs++;
      }
      assert.ok(tabs < 160, "Control must be reachable in the tab order");
      await p.keyboard.press("Enter");
    };
    const button = name=>p.getByRole("button",{name,exact:true});
    const route = name=>p.goto(site+"/#"+name);
    const checkLayout = async ()=>{
      assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"Page overflows viewport");
    };
    const signup = async name=>{
      await act(p.locator("#auth-mode"));
      await p.locator("[name=username]").fill(name);
      await p.locator("[name=password]").fill("fictional-test-password");
      let release;
      const hold = new Promise(resolve=>{release=resolve;});
      await p.route("**/v2/auth/register",async request=>{await hold;await request.continue();});
      await act(p.locator("#auth-submit"));
      try {
        const loader = p.locator("#login-loading");
        await loader.waitFor();
        if (mobile) assert.equal(await loader.evaluate(el=>getComputedStyle(el).animationName),"none");
      } finally { release(); }
    };
    try {
      await route("home");
      if(mobile) await act(p.locator("#theme-toggle"));
      const theme=mobile?"light":"dark";
      assert.equal(await p.locator("html").getAttribute("data-theme"),theme);
      assert.equal(await p.locator("#theme-toggle use").getAttribute("href"),"/assets/symbols.svg#"+(mobile?"moon":"sun"));
      const wave=p.locator(".login-waves-Layer");
      assert.equal(await wave.evaluate(el=>el.getBoundingClientRect().width),mobile?390:1280);
      const tracks=await wave.locator(".wave-track-1,.wave-track-2").evaluateAll(nodes=>[
        getComputedStyle(nodes[0]).animationDirection,getComputedStyle(nodes.at(-1)).animationDirection,
        getComputedStyle(nodes[0]).animationName]);
      if(mobile) assert.equal(tracks[2],"none");
      else assert.notEqual(tracks[0],tracks[1]);
      if(journey==="education") {
        await route("check");
        await act(p.locator("#use-example"));
        await p.locator("#product-kicker").filter({hasText:"Fictional example"}).waitFor();
        assert.match(await p.locator("#payer-note").innerText(),/parent or guardian/);
        await act(button("Review my figures"));
        await act(button("Edit Payer and income"));
        assert.equal(await p.locator(":focus").getAttribute("name"),"applicant");
        await p.locator("[name=parent_income_inr]").fill("96000");
        await act(button("Review my figures"));
        assert.equal(await p.locator("#product-report").isVisible(),false);
        await act(p.locator("#complete-product"));
        await p.getByText("Education repayment timeline").waitFor();
        assert.equal(await p.locator(".phase-list li").count(),3);
        assert.match(await p.locator(".phase-list").innerText(),/Parent or guardian pays/);
        await act(p.locator("#own-figures"));
        await p.locator("#product-kicker").filter({hasText:"Client assessment"}).waitFor();
        assert.equal(await p.locator("#product-form [name=applicant]").inputValue(),"");
        await route("research"); await act(p.locator("#model-example"));
        await p.locator("#prediction").waitFor();
        assert.match(await p.locator("#shap-factors").innerText(),/Model baseline/);
        await p.locator("#study-rows tr").first().waitFor();
      } else if(journey==="planning") {
        await route("plan");
        const planner=p.locator("#planning-page");
        await planner.locator("[name=monthly_payment_inr]").fill("12,00,0");
        assert.equal(await planner.locator("[name=monthly_payment_inr]").evaluate(el=>el.checkValidity()),false);
        await planner.locator("[name=monthly_payment_inr]").fill("10,000");
        await planner.locator("[name=funding_target_inr]").fill("2,00,000");
        await planner.locator("[name=interest_rate_apr]").first().fill("0");
        await planner.locator("[name=loan_term_months]").first().fill("12");
        await act(button("Calculate borrowing capacity"));
        await planner.getByText("₹80,000.00",{exact:true}).waitFor();
        await route("builder");
        await act(button("Send request"));await planner.getByText(/More information needed/).waitFor();
        await act(button("Load fictional example"));await act(button("Send request"));
        await planner.locator("pre[role=status]").filter({hasText:"ready_for_review"}).waitFor();
        await route("try/renovation");await act(button("Review my figures"));await act(p.locator("#complete-product"));
        const report=p.locator("#product-report");
        await act(report.getByText("Compare two lender offers",{exact:true}));
        await report.locator("[name=b_fee_inr]").fill("1,000");
        await report.getByRole("checkbox",{name:/reviewed both offers/}).check();
        await act(button("Compare confirmed offers"));
        await report.getByText(/Total project cost · Offer A costs/).waitFor();
        await act(report.getByText("Prepare a redacted report",{exact:true}));
        await report.getByRole("checkbox",{name:"Payment summary"}).check();
        assert.match(await report.locator("pre").innerText(),/Total interest/);
        assert.doesNotMatch(await report.locator("pre").innerText(),/credit_score|monthly_income_inr/);
      } else if(journey==="revision") {
        await route("try/renovation");await act(button("Review my figures"));await act(p.locator("#complete-product"));
        await p.getByRole("heading",{name:"Conditional under the example policy"}).waitFor();
        await act(button("Save to my workspace"));await signup("revision_client");
        await act(p.locator("#save-current"));await act(button("Open assessment"));
        await p.locator("#product-report h2").first().waitFor();
        const original=p.url();
        await act(button("Use these figures").first());await act(button("Review my figures"));
        assert.equal(await p.locator("#product-report").isVisible(),false);
        await act(p.locator("#complete-product"));await p.getByRole("heading",{name:"Approved under the example policy"}).waitFor();
        await act(button("Save as a new version"));await p.getByText("Saved to My workspace.").waitFor();
        await route("account");
        const v2=p.locator(".record").filter({hasText:"Version 2"});
        assert.match(await v2.textContent(),/Fictional example/);
        await act(v2.getByRole("button",{name:"Open assessment"}));
        await p.getByRole("heading",{name:/Version 2/}).waitFor();
        assert.match(await p.locator("#product-report").innerText(),/Conditional → Approved/);
        await act(p.getByRole("link",{name:"Open previous report"}));
        assert.equal(p.url(),original);
        await p.getByRole("heading",{name:"Conditional under the example policy"}).waitFor();
        assert.equal(await p.locator(".option-table tr").count(),7);
      } else {
        await route("bank-login");await p.locator("#auth-form").waitFor();
        if (process.env.CREDIBILITI_SCREENSHOT_DIR) await p.screenshot({path:path.join(process.env.CREDIBILITI_SCREENSHOT_DIR,"bank-"+theme+".png")});
        await checkLayout();
        await signup("case_reviewer");await p.locator("#review-workspace").waitFor();
        await act(button("Mark reviewed").first());
        await p.getByText("1 of 3 fictional cases reviewed").waitFor();
        await act(p.locator("#home-link"));await p.locator("#bank-overview-title").waitFor();
        await p.reload();
        await p.getByRole("link",{name:/Resume next unreviewed case/}).waitFor();
        await act(p.locator("#bank-resume"));
        assert.ok(p.url().endsWith("#bank/renovation"));
        await p.locator(".planning-tool textarea").first().fill("Confirm the monthly amount");
        await p.locator("select[name=review_status]").selectOption("needs_clarification");
        await act(button("Save worksheet"));await p.getByText("Private worksheet saved.").waitFor();
        await p.reload();await p.locator("textarea").filter({visible:true}).first().waitFor();
        await p.waitForFunction(()=>document.querySelector(".planning-tool textarea")?.value==="Confirm the monthly amount");
        await p.getByRole("heading",{name:"Conditional under the example policy"}).waitFor();
      }
      await checkLayout();
      assert.deepEqual(errors,[]);
      console.log(journey+" passed · "+theme+" · "+(mobile?"touch, reduced motion":"keyboard"));
    } catch(error) {
      console.error(journey, p.url(), errors, await p.locator("#product-message").textContent(),
        await p.locator("#account-status").textContent(), await p.locator(":focus").getAttribute("id"));
      throw error;
    } finally { await context.close(); }
  });
}

(async()=>{
  const browser=await chromium.launch({channel:"chrome",headless:true});
  try {
    for(const mobile of [false,true]) for(const journey of ["education","revision","reviewer","planning"]) await runJourney(browser,journey,mobile);
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
