const {chromium}=require('playwright');
const assert=require('assert');
const fs=require('fs');
const path=require('path');

(async()=>{
  const pageSource=fs.readFileSync(path.join(__dirname,'web','index.html'),'utf8');
  assert(!pageSource.includes('.sales-query-tip-trigger {'),'query-tip styles are not embedded in HTML');
  assert(pageSource.includes('/assets/sales-query-tips.css?v=20261102-2'),'query-tip external stylesheet is linked');
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    await page.route('**/api/bootstrap', async route=>{
      const response=await route.fetch();
      const body=await response.json();
      body.features={...(body.features||{}),advanced_query:true};
      await route.fulfill({status:response.status(),contentType:'application/json',body:JSON.stringify(body)});
    });
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'domcontentloaded'});
    await page.evaluate(()=>{
      S.auth={user_id:'fixture-tip',role:'sales',views:['sales']};
      S.role='sales';
      applyAccountAccess();
      try{switchRole('sales');}catch(error){console.warn('fixture role switch',error);}
      $('auth-modal').hidden=true;
      $('sales-advanced-query').hidden=false;
      document.querySelector('#view-sales').classList.add('active');
      document.querySelectorAll('#cat-tabs button').forEach(button=>button.classList.toggle('active',button.dataset.tab==='rates'));
      $('sales-table-wrap').hidden=false;
      syncSalesQueryTips('rates');
    });
    const trigger=page.locator('#sales-query-tip-trigger');
    const panel=page.locator('#sales-query-tips');
    assert.equal(await trigger.getAttribute('style'),null,'query-tip trigger has no inline style');
    assert.equal(await panel.getAttribute('style'),null,'query-tip panel has no inline style');
    assert(await trigger.isVisible(),'rate tab shows the query tip trigger');
    assert(await panel.isHidden(),'query tips start collapsed');
    const tableBefore=await page.locator('#sales-table-wrap').boundingBox();
    await trigger.click();
    assert(await panel.isVisible(),'query tips expand inline');
    const floating=await page.evaluate(()=>{
      const trigger=document.querySelector('#sales-query-tip-trigger').getBoundingClientRect();
      const panel=document.querySelector('#sales-query-tips').getBoundingClientRect();
      const table=document.querySelector('#sales-table-wrap').getBoundingClientRect();
      return {position:getComputedStyle(document.querySelector('#sales-query-tips')).position,open:document.querySelector('#sales-query-tips').matches(':popover-open'),triggerBottom:trigger.bottom,panelTop:panel.top,panelLeft:panel.left,panelRight:panel.right,tableTop:table.top,viewport:innerWidth};
    });
    assert.equal(floating.open,true,'query tips use the popover top layer');
    assert.equal(floating.position,'fixed','query tips float instead of entering table flow');
    assert(floating.panelTop>=floating.triggerBottom-2&&floating.panelTop<=floating.triggerBottom+20,'floating tips are anchored below the trigger');
    assert(Math.abs(floating.tableTop-tableBefore.y)<2,'opening tips does not move the rate table');
    assert(floating.panelLeft>=0&&floating.panelRight<=floating.viewport+1,'desktop popover stays inside the viewport');
    assert.equal(await page.locator('.sales-query-tips ul').evaluate(node=>getComputedStyle(node).gridTemplateColumns.split(' ').length),1,'desktop tips use one column');
    const copy=await panel.innerText();
    for(const expected of [
      '运价库查询小tip',
      '运价库最早数据日期：2026-10-26',
      '查询到运价后建议核对下拉详情的消息原文',
      '长图片（超50+条目）的原文十分建议核对',
      '每条运价的消息原文和图片都是100%原生下载，和群中内容完全一样',
      '点击船司名称可以直接跳转至官网',
    ]) assert(copy.includes(expected),`missing tip copy: ${expected}`);
    assert.equal(await trigger.getAttribute('aria-expanded'),'true');
    await page.screenshot({path:path.join('.work','sales-query-tips-1440.png'),fullPage:false});
    await page.keyboard.press('Escape');
    assert(await panel.isHidden(),'Escape closes the floating tips');
    await trigger.click();
    await page.setViewportSize({width:390,height:844});
    const mobile=await page.evaluate(()=>({
      overflow:document.documentElement.scrollWidth>innerWidth+1,
      columns:getComputedStyle(document.querySelector('.sales-query-tips ul')).gridTemplateColumns,
      left:document.querySelector('#sales-query-tips').getBoundingClientRect().left,
      right:document.querySelector('#sales-query-tips').getBoundingClientRect().right,
    }));
    assert.equal(mobile.overflow,false,'mobile tips do not create page overflow');
    assert(!mobile.columns.includes(' '),'mobile tips use a single column');
    assert(mobile.left>=0&&mobile.right<=390,'mobile popover stays inside the viewport');
    await page.screenshot({path:path.join('.work','sales-query-tips-390.png'),fullPage:false});
    await trigger.click();
    assert(await panel.isHidden(),'trigger collapses the tips');
    await page.evaluate(()=>syncSalesQueryTips('space'));
    assert(await trigger.isHidden(),'tip trigger is hidden outside the rate tab');
    assert(await panel.isHidden(),'tips close when leaving the rate tab');
    await page.setViewportSize({width:1440,height:900});
    await page.evaluate(()=>syncSalesQueryTips('rates'));
    const advanced=page.locator('#sales-advanced-query');
    assert.equal(await advanced.evaluate(node=>node.open),false,'advanced query starts collapsed');
    await advanced.locator('summary').click();
    assert.equal(await advanced.evaluate(node=>node.open),true,'advanced query expands on click');
    for(const id of ['sf-route','sf-valid-button','sf-etd-since-button','sf-sender']){
      assert(await page.locator('#'+id).isVisible(),`${id} is visible in advanced query`);
    }
    await page.evaluate(()=>{S.master=S.master||{ports:[],carriers:[],routes:[]};S.senderList=['韩琦','石爱'];S.sales.senderTags=[];S.sales.sender='';});
    await page.locator('#sf-sender').fill('韩');
    await page.waitForSelector('#ac-pop li[data-v="韩琦"]',{state:'visible'});
    await page.locator('#sf-sender').press('Enter');
    assert.equal(await page.evaluate(()=>S.sales.sender),'韩琦','sender selection feeds the query state');
    await page.locator('#sf-valid-button').click();
    assert(await page.locator('#rp-pop').isVisible(),'validity uses the ISO calendar picker');
    await page.evaluate(()=>sdPick('2026-11-09'));
    assert.equal(await page.locator('#sf-valid-button').innerText(),'2026-11-09','validity displays the full ISO date');
    const advancedParams=await page.evaluate(()=>{
      S.sales.routeTags=['欧洲基本港'];
      S.sales.senderTags=['韩琦'];
      $('sf-valid').value='2026-11-09';
      $('sf-etd-since').value='2026-11-10';
      const p=salesQueryParams();
      return {route:p.get('route'),sender:p.get('sender'),validSince:p.get('valid_since'),etdSince:p.get('etd_since')};
    });
    assert.deepEqual(advancedParams,{route:'欧洲基本港',sender:'韩琦',validSince:'2026-11-09',etdSince:'2026-11-10'},'advanced filters are sent in the sales query');
    console.log('PASS: sales query tips float below the trigger, dismiss correctly, use external CSS, and remain responsive.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
