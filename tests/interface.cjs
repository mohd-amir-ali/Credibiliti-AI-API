const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {JSDOM} = require('jsdom');
const root = path.resolve(__dirname, '..');
const python = path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const fixture = JSON.parse(execFileSync(python, ['-c', `import json
from backend.engine import evaluate, scenarios
from backend.products import catalogue, example_cases
from backend.models import Application, ScenarioRequest
from backend.research import MortgageProfile, explain_mortgage, mortgage_performance
a=Application(monthly_income_inr=100000,monthly_debt_inr=20000,loan_amount_inr=1200000,loan_term_months=48,interest_rate_apr=12,credit_score=720,revolving_utilization_pct=30,employment_years=3,delinquencies_24m=0)
print(json.dumps({'performance':mortgage_performance(), 'cases':example_cases(), 'catalogue':catalogue(), 'assessment':evaluate(a),'scenarios':scenarios(ScenarioRequest(application=a)), 'model':explain_mortgage(MortgageProfile(orig_credit_score=748,dti_pct=36,ltv_pct=76))}))`], {cwd:root, encoding:'utf8'}));

(async () => {
  const dom = new JSDOM(fs.readFileSync(path.join(root,'web/index.html'),'utf8'), {url:'http://localhost/', runScripts:'outside-only'});
  const w = dom.window, d = w.document, calls = [];
  try {
    let mode = 'success', resolvePending;
    const savedId = 'c17b0486-e171-4257-8dba-99b50694952a';
    w.fetch = async (url, options={}) => {
      if (url === '/v2/assessments/'+savedId) {
        if (mode === 'failure') return {ok:false,status:404,json:async()=>({detail:'Assessment not found.'})};
        return {ok:true,headers:new w.Headers({'Content-Type':'application/json'}),
          json:async()=>({version:3,...fixture.cases[1]})};
      }
      if (url === '/v3/examples') return mode === 'failure'
        ? {ok:false,json:async()=>({detail:'A valid API key is required.'})}
        : {ok:true,json:async()=>fixture.cases};
      if (url === '/v3/products') return {ok:true,json:async()=>fixture.catalogue};
      if (url === '/v3/assessments/review') return {ok:true,json:async()=>({principal_inr:1200000})};
      if (url === '/v3/assessments/complete') {
        assert.equal(JSON.parse(options.body).confirmed,true);
        return {ok:true,json:async()=>fixture.cases[1].assessment};
      }
      if (url === '/health') return {ok:true, json:async()=>({api_key_required:false})};
      if (url === '/v2/auth/me') {
        return {ok:false, status:401, json:async()=>({detail:'Sign in to open your workspace.'})};
      }
      if (url === '/v2/research/mortgage/performance') return mode === 'failure'
        ? {ok:false,json:async()=>({detail:'Statistics unavailable.'})}
        : {ok:true,json:async()=>fixture.performance};
      if (url === '/v2/research/mortgage/explain') {
        assert.deepEqual(JSON.parse(options.body), {orig_credit_score:748,dti_pct:36,ltv_pct:76});
        return {ok:true, json:async()=>fixture.model};
      }
      calls.push({url, payload:JSON.parse(options.body), headers:options.headers});
      if (mode === 'failure') return {ok:false, json:async()=>({detail:'A valid API key is required.'})};
      if (mode === 'pending') return new Promise(resolve => { resolvePending=resolve; });
      return {ok:true, json:async()=>url.endsWith('scenarios') ? fixture.scenarios : fixture.assessment};
    };
    w.eval(['app.js','field-help.js','product-page.js','planning.js','workspace.js'].map(file => fs.readFileSync(path.join(root,'web',file),'utf8')).join('\n'));
    const settle = () => new Promise(resolve=>setTimeout(resolve,10));
    const submit = id => d.getElementById(id).dispatchEvent(new w.Event('submit',{bubbles:true,cancelable:true}));
    const navigate = async route => {
      const changed = new Promise(resolve => w.addEventListener("hashchange", resolve, {once:true}));
      w.location.hash = route;
      await changed;
      await settle();
    };
    assert.equal(d.getElementById('welcome').hidden, false);
    assert.equal(d.getElementById('borrower').hidden, true);
    await navigate('check');
    const form = d.getElementById('product-form');
    assert.equal(d.querySelectorAll('.product-choice').length,5);
    assert.equal(form.checkValidity(),false);
    form.elements.payer.value='parent_or_guardian';
    form.elements.payer.dispatchEvent(new w.Event('input',{bubbles:true}));
    assert.ok(form.elements.student_employment && form.elements.parent_income_inr);
    assert.equal(form.elements.student_income_inr,undefined);
    d.querySelectorAll('.product-choice')[1].click();
    form.elements.monthly_income_inr.value='93000';
    form.elements.monthly_income_inr.dispatchEvent(new w.Event('input',{bubbles:true}));
    await navigate('sample');
    assert.equal(form.elements.monthly_income_inr.value,'100000');
    assert.equal(form.checkValidity(),true);
    submit('product-form'); await settle();
    assert.equal(d.getElementById('product-review').hidden,false);
    assert.equal(d.getElementById('product-report').hidden,true);
    d.getElementById('complete-product').click(); await settle();
    assert.match(d.getElementById('product-report').textContent,/Conditional under the example policy/);
    assert.ok(d.querySelector('.option-result'));
    await navigate('saved/'+savedId);
    assert.match(d.getElementById('product-report').textContent,/Conditional under the example policy/);
    assert.doesNotMatch(d.getElementById('product-report').textContent,/Save to my workspace/);
    await navigate('saved/incomplete');
    assert.equal(d.getElementById('product-report').hidden,true);
    assert.match(d.getElementById('product-message').textContent,/link is incomplete/);
    mode='failure'; await navigate('saved/'+savedId);
    assert.equal(d.getElementById('product-report').textContent,'');
    assert.match(d.getElementById('product-message').textContent,/Assessment not found/);
    mode='success';
    await navigate('check');
    assert.equal(form.elements.monthly_income_inr.value,'93000');
    await navigate('bank-login');
    assert.equal(d.getElementById('account-title').textContent,'Bank Login');
    assert.match(d.querySelector('.brand img').src,/crest-bank.svg$/);
    assert.equal(d.getElementById('private-workspace').hidden,true);
    await navigate('bank');
    assert.equal(d.getElementById('borrower').hidden, true);
    assert.equal(d.querySelectorAll('#case-cards .file-card').length,3);
    assert.equal(d.documentElement.dataset.role,'bank');
    await navigate('bank/renovation');
    assert.match(d.getElementById('product-report').textContent,/Conditional/);
    assert.equal(d.getElementById('product-report').hidden, false);
    assert.match(d.getElementById('product-report').textContent,/payment/i);
    await navigate('try/renovation');
    assert.equal(form.elements.loan_amount_inr.value,'1200000');
    form.elements.monthly_income_inr.value='68500';
    await navigate('check');
    assert.equal(form.elements.monthly_income_inr.value,'93000');
    assert.equal(d.querySelectorAll('#bank input').length, 0);
    await navigate('home');
    mode='failure'; await navigate('bank');
    assert.equal(d.getElementById('retry-bank').hidden, false);
    mode='success'; d.getElementById('retry-bank').click(); await settle();
    assert.equal(d.getElementById('retry-bank').hidden, true);
    assert.equal(d.querySelectorAll('#case-cards .file-card').length,3);
    await navigate('home');
    assert.equal(w.localStorage.length, 0);
    await navigate('account');
    assert.equal(d.getElementById('auth-form').hidden,false);
    assert.equal(d.getElementById('private-workspace').hidden,true);
    d.getElementById('auth-mode').click();
    assert.equal(d.getElementById('auth-form').elements.password.autocomplete,'new-password');
    await navigate('research');
    mode = 'failure';
    d.getElementById('model-study').open = true;
    await settle();
    assert.equal(d.getElementById('study-retry').hidden, false);
    mode = 'success';
    d.getElementById('study-retry').click();
    await settle();
    assert.equal(d.getElementById('study-data').hidden, false);
    assert.match(d.getElementById('study-rows').textContent, /96\.41%98\.20%/);
    assert.match(d.getElementById('study-cutoff').textContent, /0 of the 884/);
    submit('research-form'); await settle();
    assert.match(d.getElementById('prediction').textContent,/estimated chance of reaching 90 days past due/);
    assert.equal(d.querySelectorAll('#shap-factors dd').length,5);
    assert.equal(d.querySelectorAll('#shap-factors .factor-bar').length,3);
    d.getElementById('research-form').dispatchEvent(new w.Event('input',{bubbles:true}));
    assert.equal(d.getElementById('research-result').hidden,true);
    console.log('Interface checks passed: product selection, explicit completion, separate drafts, bank case review, retry, account entry and SHAP lab.');
  } finally {dom.window.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
