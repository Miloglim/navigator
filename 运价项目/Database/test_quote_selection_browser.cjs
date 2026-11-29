const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');

(async () => {
  const browser = await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}});
    const interactionEvents=[];
    page.on('request',request=>{
      if(new URL(request.url()).pathname==='/api/activity/interactions')interactionEvents.push(...JSON.parse(request.postData()||'{}').events||[]);
    });
    await page.route('**/api/**',route=>route.fulfill({json:{ok:true,data:{rows:[]}}}));
    await page.route('http://127.0.0.1:8795/',route=>route.fulfill({contentType:'text/html',body:fs.readFileSync('web/index.html','utf8')}));
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'networkidle'});
    await page.evaluate(()=>{
      S.auth={user_id:'quote-selection-fixture',role:'sales',views:['sales']};
      S.role='sales';applyAccountAccess();$('auth-modal').hidden=true;switchRole('sales');
      $('sales-table-wrap').hidden=false;$('company-rate-results').hidden=false;
      S.sales.feedbackEnabled=true;
      S.sales.groups=[1,2,3,4].map(index=>({current:{content_key:'local-'+index,carrier:'PIL',pol:'Qingdao',pod:'Santos',price_usd:1000+index,message_time:'2026-10-16 10:00:00'},history:[]}));
      S.sales.groups.push({current:{content_key:'local-expired',carrier:'PIL',pol:'Qingdao',pod:'Santos',expired:true},history:[]});
      renderSalesFolded();
      $('sf-ctype').value='40HQ/HC';
      renderCompanyTask('company',{status:'complete',results:[{fresh:true,items:[1,2].map(index=>({
        product_id:index,carrier_info:{carrier_code:'MAERSK'},from_terminal_info:{terminal_en_name:'SHANGHAI'},to_terminal_info:{terminal_en_name:'SANTOS'},
        product_price:[{price_unit:'40HQ',currency_code:'USD',show_price:5000+index}]
      }))}]});
      renderCompanyTask('realtime',{status:'complete',query:{container_id:12},results:[{fresh:true,items:[{result:[1,2].map(index=>({
        carrierName:'CMA',pol:{terminalEnName:'SHANGHAI'},pod:{terminalEnName:'SANTOS'},etd:1792166400000+index,
        totalOceanPriceUsd:5000+index,obtainDate:1792166400000
      }))}]}]});
    });
    const local=page.locator('#table-container .sales-rate-table');
    const rows=local.locator('tbody .qrow .quote-pick');
    const localLayout=await local.evaluate(table=>({
      layout:getComputedStyle(table).tableLayout,
      tableWidth:Math.round(table.getBoundingClientRect().width),
      containerWidth:table.parentElement.clientWidth,
      actionHeights:[...table.querySelectorAll('.qrow:first-of-type .sales-rate-actions button')].filter(button=>!button.hidden).map(button=>Math.round(button.getBoundingClientRect().height))
    }));
    assert.equal(localLayout.layout,'auto','local rate columns adapt to the available page width');
    assert.equal(localLayout.tableWidth,localLayout.containerWidth,'local rate table fills its container');
    assert.deepEqual(localLayout.actionHeights,[28,28],'detail and correction buttons share the reduced height');
    const typography=await page.evaluate(()=>{
      const fingerprint=(root,selector)=>{
        const node=document.querySelector(root+' '+selector);
        const style=getComputedStyle(node);
        return ['fontFamily','fontSize','fontWeight','lineHeight'].map(key=>style[key]);
      };
      return [
        ['header',fingerprint('#table-container','thead th:nth-child(3)'),fingerprint('#company-rate-company','thead th.company-route-head')],
        ['carrier',fingerprint('#table-container','.sales-carrier-cell'),fingerprint('#company-rate-company','td[data-label="承运人"]')],
        ['route',fingerprint('#table-container','.sales-route-name'),fingerprint('#company-rate-company','.company-route-name')],
        ['validity',fingerprint('#table-container','.sales-validity-column'),fingerprint('#company-rate-company','td[data-label="有效期"]')],
        ['price',fingerprint('#table-container','td.price'),fingerprint('#company-rate-company','td.company-price-cell')],
        ['action',fingerprint('#table-container','.sales-rate-actions .sales-disclosure'),fingerprint('#company-rate-company','.sales-rate-actions .sales-disclosure')]
      ];
    });
    for(const [name,localStyle,companyStyle] of typography) assert.deepEqual(companyStyle,localStyle,`${name} typography matches the local rate table`);
    assert.equal(await rows.count(),5);
    assert.equal(await local.locator('thead .quote-pick-all').count(),1,'local header offers select all');
    assert.equal(await page.locator('#company-rate-company .quote-pick-all').count(),1,'company header offers select all');
    assert.equal(await page.locator('#company-rate-realtime .quote-pick-all').count(),1,'realtime header offers select all');
    await rows.nth(0).click();
    await page.evaluate(()=>flushInteractionEvents());
    assert(interactionEvents.some(event=>event.action==='select'&&event.target==='local-1'&&event.metadata.quote_item_id==='local-1'),'local selection records the actual content key');
    assert.equal(await local.locator('thead .quote-pick-all').evaluate(input=>input.indeterminate),true,'partial selection is visible in the header');
    await rows.nth(3).click({modifiers:['Shift']});
    assert.deepEqual(await rows.evaluateAll(inputs=>inputs.map(input=>input.checked)),[true,true,true,true,false],'Shift-click selects the visible eligible range');
    assert.equal(await page.evaluate(()=>quoteEditorLoad().rates.rows.length),4,'range selection enters the quote draft');
    await local.locator('thead .quote-pick-all').click();
    assert.deepEqual(await rows.evaluateAll(inputs=>inputs.map(input=>input.checked)),[false,false,false,false,false],'header clears this table without selecting disabled rows');
    await local.locator('thead .quote-pick-all').click();
    assert.deepEqual(await rows.evaluateAll(inputs=>inputs.map(input=>input.checked)),[true,true,true,true,false]);
    assert.equal(await page.evaluate(()=>quoteEditorLoad().rates.rows.length),4);
    await page.locator('#company-rate-company .quote-pick-all').click();
    await page.evaluate(()=>flushInteractionEvents());
    assert(interactionEvents.some(event=>event.action==='select'&&event.target==='1'&&event.metadata.quote_source==='company'),'company selection records the upstream product ID');
    assert.equal(await page.locator('#company-rate-company tbody .qrow .quote-pick:checked').count(),2);
    assert.equal(await local.locator('tbody .qrow .quote-pick:checked').count(),4,'company selection does not alter local selections');
    await page.locator('#company-rate-realtime .quote-pick-all').click();
    assert.equal(await page.locator('#company-rate-realtime tbody .qrow .quote-pick:checked').count(),2);
    assert.equal(await page.evaluate(()=>quoteEditorLoad().space.rows.length),2);
    await page.setViewportSize({width:390,height:844});
    assert(await page.locator('#company-rate-realtime .quote-pick-all').isVisible(),'select all remains visible on mobile');
    await page.locator('#company-rate-realtime .quote-pick-all').click();
    assert.equal(await page.locator('#company-rate-realtime tbody .qrow .quote-pick:checked').count(),0,'mobile select all is clickable');
    fs.mkdirSync('.work',{recursive:true});
    await page.locator('#company-rate-realtime .sales-rate-table').screenshot({path:'.work/quote-selection-mobile.png'});
    await page.setViewportSize({width:1440,height:900});
    await local.screenshot({path:'.work/quote-selection-desktop.png'});
    await page.evaluate(()=>{
      setSalesSourceCollapsed('company',true);
      renderCompanyTask('company',{status:'complete',results:[{fresh:true,items:companyRateRows.map(row=>row.item)}]});
    });
    await page.evaluate(()=>setSalesSourceCollapsed('company',false));
    assert.equal(await page.locator('#company-rate-company .quote-pick-all').isEnabled(),true,'select all is available again after expanding a source');
    console.log('PASS: Shift range, per-table select all, disabled rows, draft sync, and mobile control');
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
