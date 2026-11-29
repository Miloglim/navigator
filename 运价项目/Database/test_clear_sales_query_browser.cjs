const {chromium}=require('playwright');
const assert=require('assert');

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    let clearedRequest='';
    await page.route('**/api/rates_grouped**',route=>{
      clearedRequest=route.request().url();
      return route.fulfill({json:{ok:true,total:0,groups:[],feedback_supported:false}});
    });
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'networkidle'});
    await page.evaluate(()=>{
      S.auth={user_id:'clear-fixture',role:'sales',views:['sales']};
      S.role='sales';
      S.profile={preferences:{routes:[],groups:[],ctypes:[],start_tab:'rates'}};
      applyAccountAccess();
      $('auth-modal').hidden=true;
      switchRole('sales');
      S.sales.polTags=['Shanghai'];renderTags('pol');
      S.sales.routeTags=['SEAS'];renderTags('route');
      const ctype=document.querySelector('.sales-ctype-options input[value="20GP"]');
      ctype.checked=true;syncSalesCtypes(ctype);
      $('sf-group').value='Group A';
      S.sales.groupScope=new Map([['group','Group A']]);
      S.sales.groupJumpName='Group A';
      S.sales.queried=true;
      S.sales.page=2;
      S.sales.queryId='q-clear-before';
      renderSourceGroupScope();
      renderPersonalScope();
    });

    const clear=page.locator('#sales-clear-query');
    assert(await clear.isVisible(),'clear-query action is visible after a query');
    assert.equal(await page.locator('#personal-scope').isVisible(),false,'query-only scope banner is removed');
    assert.equal(await page.locator('#personal-scope').innerText(),'','old 全量查询 copy is not rendered');
    const alignment=await page.evaluate(()=>{
      const row=document.querySelector('#filter-panel .filter-label-row');
      const label=row.querySelector('label').getBoundingClientRect();
      const button=row.querySelector('#sales-clear-query').getBoundingClientRect();
      const originLabel=row.querySelector('label'),podLabel=document.querySelectorAll('#filter-panel > .fg-tag')[1].querySelector(':scope > label');
      const field=document.querySelector('#sf-pol').closest('.tagbox').getBoundingClientRect();
      const query=document.querySelector('#sales-query-submit').getBoundingClientRect();
      const panel=document.querySelector('#filter-panel').getBoundingClientRect();
      const ctype=document.querySelector('.sales-ctype-filter').getBoundingClientRect();
      const prompt=document.querySelector('.sales-missing-rate-prompt').getBoundingClientRect();
      return {sameRow:Math.abs(label.top-button.top)<12,buttonRight:button.right,rowRight:row.getBoundingClientRect().right,
        originColor:getComputedStyle(originLabel).color,podColor:getComputedStyle(podLabel).color,
        originWeight:getComputedStyle(originLabel).fontWeight,podWeight:getComputedStyle(podLabel).fontWeight,
        fieldWidth:field.width,queryWidth:query.width,queryRight:query.right,panelRight:panel.right,
        queryGap:query.top-ctype.bottom,promptGap:prompt.top-query.bottom};
    });
    assert(alignment.sameRow,'clear-query action shares the origin-port label row');
    assert(alignment.rowRight-alignment.buttonRight<2,'clear-query action is right aligned');
    assert.equal(alignment.originColor,alignment.podColor,'origin and destination labels share the required-field color');
    assert.equal(alignment.originWeight,alignment.podWeight,'origin and destination labels share the required-field weight');
    assert(Math.abs(alignment.fieldWidth-alignment.queryWidth)<1,'query button and filter borders share the same width');
    assert(alignment.queryRight<=alignment.panelRight+1,'query button does not extend past the filter panel');
    assert(alignment.queryGap<=12,`query button leaves an unnecessary gap below the cabinet field: ${JSON.stringify(alignment)}`);
    assert(alignment.promptGap<=8,`query prompt leaves an unnecessary gap below the button: ${JSON.stringify(alignment)}`);

    await clear.click();
    await page.waitForFunction(()=>S.sales.groupScope && S.sales.groupScope.get('group')==='Group A');
    for(let attempt=0;attempt<30&&!clearedRequest;attempt+=1)await page.waitForTimeout(50);
    const state=await page.evaluate(()=>({
      route:S.sales.routeTags.slice(),
      pol:S.sales.polTags.slice(),
      ctype:$('sf-ctype').value,
      group:$('sf-group').value,
      groupScope:S.sales.groupScope?Object.fromEntries(S.sales.groupScope):null,
      groupJump:S.sales.groupJumpName,
      groupVisible:!$('sales-group-scope').hidden,
      personalHidden:$('personal-scope').hidden,
    }));
    assert.deepEqual(state.route,[]);
    assert.deepEqual(state.pol,[]);
    assert.equal(state.ctype,'');
    assert.equal(state.group,'Group A');
    assert.deepEqual(state.groupScope,{group:'Group A'});
    assert.equal(state.groupJump,'Group A');
    assert(state.groupVisible,'source-group scope remains visible after clearing');
    assert(state.personalHidden,'query-only scope banner stays removed');
    const requestUrl=new URL(clearedRequest);
    assert.equal(requestUrl.searchParams.get('group'),'Group A','group scope remains in the refreshed request');
    assert.equal(requestUrl.searchParams.has('route'),false,'cleared route is not submitted');
    assert.equal(requestUrl.searchParams.has('pol'),false,'cleared origin port is not submitted');
    assert.equal(requestUrl.searchParams.has('ctype'),false,'cleared container type is not submitted');
    console.log('PASS: clear query sits beside origin port, clears filters, and preserves source-group scope.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
