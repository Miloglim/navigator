const {chromium}=require('playwright');
const assert=require('assert');

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:1000}});
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.route('**/api/**',route=>route.fulfill({json:{ok:true,data:{rows:[],groups:[]},rows:[],groups:[]}}));
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'networkidle'});
    await page.evaluate(async()=>{
      S.auth={user_id:'space-layout-fixture',role:'sales',views:['sales']};
      S.role='sales';applyAccountAccess();$('auth-modal').hidden=true;
      await switchRole('sales');
      await setCatTab(document.querySelector('#cat-tabs button[data-tab="rates"]'));
      renderLocalSpaceSource([
        {content_key:'space-1',pol:'Ningbo',pod:'Santos',carrier:'MSC',vessel_voyage:'MSC ARIES / 441W',container_type:'40HQ/HC',valid_from:'2026-11-04',valid_to:'2026-11-17',message_time:'2026-11-04T09:20:00+08:00'},
        {content_key:'space-2',pol:'Shanghai',pod:'Jeddah',carrier:'CMA',vessel_voyage:'CMA CGM RIVIERA / 0FL9WE',container_type:'20GP',valid_from:'2026-11-03',valid_to:'2026-11-12',message_time:'2026-11-04T08:42:00+08:00'},
        {content_key:'space-3',pol:'Qingdao',route:'南美东',service_name:'ASAS2',carrier:'COSCO',vessel_voyage:'COSCO SHIPPING / 062E',container_type:'40NOR',valid_from:'2026-11-05',valid_to:'2026-11-20',message_time:'2026-11-03T18:10:00+08:00'},
      ],3,'已完成');
      renderCompanyTask('company',{status:'complete',updated_at:1793770740,query:{},results:[]});
      renderCompanyTask('realtime',{status:'complete',updated_at:1793770740,query:{container_id:REALTIME_CONTAINER_IDS[realtimeSelectedContainerType()]||0},results:[]});
      updateLocalSourceHeader('rates',19,'已完成');
      setSalesSourceCollapsed('space',false);
    });
    const section=page.locator('#sales-source-space');
    await section.waitFor({state:'visible'});
    await section.scrollIntoViewIfNeeded();
    await page.waitForTimeout(250);
    const geometry=await page.evaluate(()=>{
      const section=document.querySelector('#sales-source-space');
      const head=section.querySelector('.sales-source-head');
      const table=section.querySelector('table');
      const firstRow=section.querySelector('tbody tr');
      const detailButton=section.querySelector('.sales-space-detail-button');
      return {
        sectionWidth:section.getBoundingClientRect().width,
        headHeight:head.getBoundingClientRect().height,
        tableWidth:table.getBoundingClientRect().width,
        rowHeight:firstRow.getBoundingClientRect().height,
        rowCount:section.querySelectorAll('tbody tr').length,
        horizontalOverflow:table.scrollWidth-table.clientWidth,
        headers:Array.from(section.querySelectorAll('thead th')).slice(1).map(th=>th.innerText.trim()),
        detailBorder:getComputedStyle(detailButton).borderTopWidth,
      };
    });
    if(process.env.SPACE_SOURCE_SCREENSHOT){
      await section.screenshot({path:process.env.SPACE_SOURCE_SCREENSHOT});
    }
    const headerStyles=await page.evaluate(()=>{
      const ids=['company-rate-company','company-rate-realtime','sales-source-space','sales-source-local'];
      return ids.map(id=>{
        const host=document.getElementById(id);
        const toggle=host.querySelector('.sales-source-toggle');
        const summary=host.querySelector('.sales-source-head-summary');
        const arrow=getComputedStyle(toggle,'::before');
        const pill=getComputedStyle(summary);
        return {id,arrowWidth:arrow.width,arrowBorder:arrow.borderRightWidth,summaryDisplay:pill.display,summaryRadius:pill.borderRadius,summaryBorder:pill.borderTopWidth,complete:summary.classList.contains('is-complete')};
      });
    });
    if(process.env.SPACE_SOURCE_HEADERS_SCREENSHOT){
      await page.locator('#sales-table-wrap').screenshot({path:process.env.SPACE_SOURCE_HEADERS_SCREENSHOT});
    }
    assert.equal(geometry.rowCount,3);
    assert(geometry.sectionWidth>600);
    assert(geometry.rowHeight>=38);
    assert.equal(geometry.horizontalOverflow,0);
    assert.equal(geometry.detailBorder,'1px');
    assert.deepEqual(geometry.headers,['船名航次 / 船司','航线','箱型','有效期','消息时间','操作']);
    await section.locator('.sales-space-detail-button').first().click();
    const detail=section.locator('.sales-flat-detail');
    await detail.waitFor({state:'visible'});
    assert.equal(await detail.locator('td').first().getAttribute('colspan'),'7');
    assert.doesNotMatch(await section.locator('.space-route-main').first().innerText(),/NingboSantos/,'route labels must keep a visible separator');
    assert.match(await section.locator('.space-vessel-main').first().innerText(),/MSC ARIES[\s\S]*MSC/,'vessel voyage should lead the carrier metadata');
    await section.locator('.sales-space-detail-button').first().click();
    assert.equal(headerStyles.length,4);
    headerStyles.forEach(style=>{
      assert.equal(style.arrowWidth,'6px');
      assert(['1px','1.5px'].includes(style.arrowBorder));
      assert(['flex','inline-flex'].includes(style.summaryDisplay));
      assert.equal(style.summaryRadius,'999px');
      assert.equal(style.summaryBorder,'1px');
      assert.equal(style.complete,true,style.id+' should use the completed header style');
    });
    await page.setViewportSize({width:560,height:900});
    await page.waitForTimeout(200);
    const responsive=await page.evaluate(()=>{
      const section=document.querySelector('#sales-source-space');
      const table=section.querySelector('table');
      const row=section.querySelector('.sales-space-result-row');
      return {
        sectionWidth:section.getBoundingClientRect().width,
        tableWidth:table.getBoundingClientRect().width,
        rowDisplay:getComputedStyle(row).display,
        overflow:table.scrollWidth-table.clientWidth,
      };
    });
    if(process.env.SPACE_SOURCE_MOBILE_SCREENSHOT){
      await section.screenshot({path:process.env.SPACE_SOURCE_MOBILE_SCREENSHOT});
    }
    assert.equal(responsive.rowDisplay,'grid');
    assert(responsive.tableWidth<=responsive.sectionWidth+1);
    assert(responsive.overflow<=1);
    assert.deepEqual(errors,[]);
    console.log('PASS: local space source renders separate validity/message columns, a seven-column detail row, and a responsive grid.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1});
