const {chromium}=require('playwright');
const assert=require('assert');

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:1000}});
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.route('**/api/**',route=>{
      const url=new URL(route.request().url());
      if(url.pathname==='/api/rates_grouped')return route.fulfill({json:{ok:true,total:0,groups:[],feedback_supported:false}});
      if(url.pathname==='/api/company-rates/query')return route.fulfill({json:{ok:true,data:{task_id:'company-task',cached:null}}});
      if(url.pathname==='/api/company-rates/realtime')return route.fulfill({json:{ok:true,data:{task_id:'realtime-task',cached:null}}});
      if(url.pathname==='/api/company-rates/tasks'){
        if(url.searchParams.get('id')==='company-task'){
          const taskData={status:'partial',updated_at:1793000000,results:[{pair_key:'8951:8760',items:[
            {carrier_info:{carrier_code:'ONE'},from_terminal_info:{terminal_en_name:'SHANGHAI'},to_terminal_info:{terminal_en_name:'SANTOS'},product_price:[{price_unit:'40HQ',currency_code:'USD',show_price:5302}]},
            {carrier_info:{carrier_code:'CMA'},from_terminal_info:{terminal_en_name:'SHANGHAI'},to_terminal_info:{terminal_en_name:'SANTOS'},product_price:[{price_unit:'20GP',currency_code:'USD',show_price:5002}]}
          ]}]};
          return route.fulfill({json:{ok:true,data:taskData}});
        }
        return route.fulfill({json:{ok:true,data:{status:'complete',updated_at:1793000000,query:{container_id:12},results:[]}}});
      }
      return route.fulfill({json:{ok:true,data:{rows:[]}}});
    });
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'networkidle'});
    await page.evaluate(()=>{
      S.auth={user_id:'company-collapse-fixture',role:'sales',views:['sales']};S.role='sales';applyAccountAccess();
      $('auth-modal').hidden=true;
      setCatTab(document.querySelector('#cat-tabs button[data-tab="rates"]'));
      Object.assign(S.sales,{polTags:['CNSHA'],podTags:['USLAX'],carrier:'MAERSK',queryId:'q-collapse-fixture'});
      $('sf-ctype').value='20GP';$('realtime-etd').value='2026-10-30';$('realtime-weight').value='10000';
      Object.assign(realtimeQueryState(),{polTags:['Shanghai'],podTags:['Santos'],carrierTags:['MAERSK'],syncPorts:false});
      ['pol','pod','carrier'].forEach(renderRealtimeTags);
      renderCompanyTask('company',{status:'complete',results:[]});
      renderCompanyTask('realtime',{status:'complete',query:{container_id:1},results:[]});
      setSalesSourceCollapsed('company',false);
      setSalesSourceCollapsed('realtime',false);
      $('company-realtime-controls').open=true;
    });

    await page.getByRole('button',{name:'查询',exact:true}).click();
    const companySummary=page.locator('#company-rate-company .sales-source-head-summary');
    await companySummary.filter({hasText:'部分完成'}).waitFor({state:'visible'});
    assert((await companySummary.innerText()).includes('2 条'),'company partial status counts every returned item');
    assert.equal(await page.locator('#company-rate-company .qrow').count(),2,'company partial results render every returned item');
    const titleBox=await page.locator('#company-rate-company .sales-source-title').boundingBox();
    const summaryBox=await companySummary.boundingBox();
    assert(titleBox&&summaryBox&&summaryBox.x>titleBox.x+200,'company status uses the shared right-aligned header treatment');
    const tableAlignment=await page.evaluate(()=>{
      setSalesSourceCollapsed('company',false);
      const host=document.getElementById('table-container');
      host.innerHTML='<table class="data-table sales-rate-table"><thead><tr><th>操作</th></tr></thead><tbody><tr><td>详情</td></tr></tbody></table>';
      const local=host.querySelector('.sales-rate-table').getBoundingClientRect();
      const company=document.querySelector('#company-rate-company .sales-rate-table').getBoundingClientRect();
      setSalesSourceCollapsed('company',true);
      return {localRight:local.right,companyRight:company.right};
    });
    assert(Math.abs(tableAlignment.localRight-tableAlignment.companyRight)<1,'local and company result tables share the same right boundary '+JSON.stringify(tableAlignment));
    assert.equal(await page.locator('#company-rate-company .sales-source-body').isVisible(),false,'company result section stays collapsed after querying');
    assert.equal(await page.locator('#company-rate-realtime .sales-source-body').isVisible(),false,'realtime result section collapses with the main query');
    assert.equal(await page.locator('#company-realtime-controls').evaluate(element=>element.open),false,'main query leaves realtime inquiry controls collapsed');

    await page.evaluate(()=>{$('company-realtime-controls').open=true;});
    await page.evaluate(()=>queryRealtimeRates());
    const realtimeSummary=page.locator('#company-rate-realtime .sales-source-head-summary');
    await realtimeSummary.filter({hasText:'已完成'}).waitFor({state:'visible'});
    assert((await realtimeSummary.innerText()).includes('0 条'),'realtime query completion remains visible in the collapsed title');
    const completeStyle=await realtimeSummary.evaluate(element=>({color:getComputedStyle(element).color,weight:getComputedStyle(element).fontWeight}));
    assert.equal(completeStyle.color,'rgb(53, 107, 83)','completed realtime status uses the shared green completed pill');
    assert.equal(completeStyle.weight,'650','completed realtime status is emphasized');
    assert.equal(await page.locator('#company-rate-company .sales-source-body').isVisible(),false,'company results stay collapsed after querying realtime prices');
    assert.equal(await page.locator('#company-rate-realtime .sales-source-body').isVisible(),false,'realtime results stay collapsed after completion');
    assert.equal(await page.locator('#company-realtime-controls').evaluate(element=>element.open),false,'realtime query closes its own input disclosure');
    await page.evaluate(()=>{
      setSalesSourceCollapsed('local',false);
      $('sales-source-local-body').innerHTML='<div style="height:1400px"></div>';
      const section=$('sales-source-local');
      scrollTo(0,scrollY+section.getBoundingClientRect().top+500);
    });
    await page.waitForTimeout(100);
    const stickyHeader=await page.evaluate(()=>{
      const header=document.querySelector('#sales-source-local .sales-source-head');
      const tabs=document.querySelector('#cat-tabs');
      return {position:getComputedStyle(header).position,top:Math.round(header.getBoundingClientRect().top),tabsBottom:Math.round(tabs.getBoundingClientRect().bottom)};
    });
    assert.equal(stickyHeader.position,'sticky','expanded source headings stay visible while their rows scroll');
    assert.ok(Math.abs(stickyHeader.top-stickyHeader.tabsBottom)<=1,'sticky source heading sits directly below the category tabs: '+JSON.stringify(stickyHeader));
    const pushStart=await page.evaluate(()=>{
      setSalesSourceCollapsed('space',false);
      setSalesSourceCollapsed('local',false);
      $('sales-source-space-body').innerHTML='<div style="height:700px"></div>';
      $('sales-source-local-body').innerHTML='<div style="height:1400px"></div>';
      const space=document.querySelector('#sales-source-space .sales-source-head');
      const local=document.querySelector('#sales-source-local .sales-source-head');
      const localSection=$('sales-source-local');
      const stickyTop=parseFloat(getComputedStyle(local).top);
      const naturalTop=scrollY+localSection.getBoundingClientRect().top;
      scrollTo(0,naturalTop-stickyTop+20);
      return {spaceTop:getComputedStyle(space).top,localTop:getComputedStyle(local).top,stickyTop};
    });
    await page.waitForTimeout(100);
    const pushedHeaders=await page.evaluate(()=>{
      const space=document.querySelector('#sales-source-space .sales-source-head');
      const local=document.querySelector('#sales-source-local .sales-source-head');
      return {spaceTop:Math.round(space.getBoundingClientRect().top),localTop:Math.round(local.getBoundingClientRect().top)};
    });
    assert.equal(pushStart.spaceTop,pushStart.localTop,'expanded source headings share the same sticky line');
    assert.ok(Math.abs(pushedHeaders.localTop-pushStart.stickyTop)<=1,'the next expanded heading reaches the sticky line: '+JSON.stringify({pushStart,pushedHeaders}));
    assert.ok(pushedHeaders.spaceTop<pushedHeaders.localTop-20,'the next expanded heading pushes the previous heading upward');
    await page.evaluate(()=>{setSalesSourceCollapsed('space',true);setSalesSourceCollapsed('local',true);});
    assert.deepEqual(errors,[],'query collapse flow must not raise page errors');
    console.log('PASS: both company query buttons collapse source sections and keep query status in collapsed titles.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1});
