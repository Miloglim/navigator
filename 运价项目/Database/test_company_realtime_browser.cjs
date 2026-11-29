const {chromium}=require('playwright');
const assert=require('assert'),fs=require('fs');
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page=await browser.newPage({viewport:{width:1440,height:1000}});
    let sent, requestCount=0;
    await page.route('**/api/**',async route=>{
      if(route.request().url().endsWith('/api/company-rates/realtime')) {
        sent=route.request().postDataJSON(); requestCount++;
      }
      await route.fulfill({json:{ok:true,data:{task_id:'fixture',status:'complete',results:[]}}});
    });
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'networkidle'});
    await page.evaluate(()=>{
      S.auth={user_id:'fixture',role:'sales',views:['sales']}; S.role='sales'; applyAccountAccess();
      $('auth-modal').hidden=true; S.sales.polTags=[];S.sales.podTags=[];S.sales.carrier='';
      $('sf-ctype').value=''; $('realtime-etd').value=''; $('realtime-weight').value=''; syncCompanySourceControls();
    });
    assert.equal(await page.locator('#company-realtime-controls').getAttribute('open'),null,'realtime inquiry starts collapsed');
    await page.locator('#company-realtime-controls > summary').click();
    assert.notEqual(await page.locator('#company-realtime-controls').getAttribute('open'),null,'realtime inquiry expands from its heading');
    assert.equal(await page.evaluate(()=>window.getSelection().toString()),'','interactive heading does not select or edit its text');
    assert.equal(await page.locator('input[name="realtime-ctype"]').count(),4,'realtime container options are visible controls');
    assert.equal(await page.locator('input[name="realtime-ctype"]:checked').getAttribute('value'),'40HQ/HC','realtime inquiry defaults to 40HQ/HC');
    assert.equal(await page.locator('select#realtime-ctype').count(),0,'realtime inquiry no longer uses a dropdown');
    const panelLayout=await page.evaluate(()=>{
      const grid=document.querySelector('.realtime-query-grid');
      const controls=Array.from(document.querySelectorAll('#company-realtime-controls .filter-group > input:not([type="hidden"]),#company-realtime-controls .filter-group > select,#company-realtime-controls .sd-btn'));
      const ctype=Array.from(document.querySelectorAll('.realtime-ctype-options span'));
      return {columns:getComputedStyle(grid).gridTemplateColumns.split(' ').length,minControl:Math.min(...controls.map(node=>node.getBoundingClientRect().height)),ctypeOverflow:ctype.some(node=>node.scrollWidth>node.clientWidth+1)};
    });
    assert.equal(panelLayout.columns,1,'narrow realtime query rail uses a stable single-column form');
    assert(panelLayout.minControl>=38,`realtime controls are too short: ${JSON.stringify(panelLayout)}`);
    assert(!panelLayout.ctypeOverflow,'container labels are clipped');
    await page.getByRole('button',{name:'查询船司价格',exact:true}).click();
    assert.equal(requestCount,0);
    assert.equal(await page.locator('#view-sales .filter-group.realtime-required-missing').count(),5,'default container is already valid; five empty required fields are marked');
    fs.mkdirSync('.work/realtime-check',{recursive:true});
    await page.screenshot({path:'.work/realtime-check/required-desktop.png',fullPage:true});
    await page.setViewportSize({width:390,height:844});
    await page.screenshot({path:'.work/realtime-check/required-mobile.png',fullPage:true});
    await page.setViewportSize({width:1440,height:1000});
    await page.evaluate(()=>{
      S.sales.polTags=['Shanghai'];S.sales.podTags=['Santos'];S.sales.carrier='MSK';
      $('sf-carrier').value='MSK';
      addRealtimeTag('carrier','MSK');
      const ctype=document.querySelector('.sales-ctype-options input[value="40HQ/HC"]');
      ctype.checked=true; syncSalesCtypes(ctype);
      $('realtime-etd').value='2026-10-17'; clearRealtimeRequired($('realtime-etd'));
      $('realtime-weight').value='10000'; $('realtime-weight').dispatchEvent(new Event('input'));
      ['sf-pol','sf-pod','sf-carrier'].forEach(id=>clearRealtimeRequired($(id)));
    });
    await page.getByRole('button',{name:'查询船司价格',exact:true}).click();
    const missingRealtime=await page.locator('#view-sales .filter-group.realtime-required-missing').evaluateAll(groups=>groups.map(group=>group.querySelector('label')?.textContent.trim()));
    assert.equal(missingRealtime.length,0,'successful required-field validation clears stale error styling: '+JSON.stringify(missingRealtime));
    await page.waitForFunction(()=>S.sales.companyTasks.realtime?.status==='complete');
    assert.equal(requestCount,1);
    assert.equal(sent.valid_from,1792166400000);
    assert.equal(sent.weight,10000);
    await page.screenshot({path:'.work/realtime-check/desktop.png',fullPage:true});
    await page.setViewportSize({width:390,height:844});
    await page.screenshot({path:'.work/realtime-check/mobile.png',fullPage:true});
    console.log('PASS: rendered ETD selection sends October 17 independently from October 14 validity.');
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
