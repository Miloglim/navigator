const assert = require('node:assert/strict');
const {chromium} = require('playwright');

(async () => {
  const baseUrl = process.env.ACTIVITY_LAYOUT_BASE_URL || 'http://127.0.0.1:8795/';
  const browser = await chromium.launch({headless:true, executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}});
    const errors = [];
    const interactionBatches = [];
    const activityTimelineQueries = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route('**/api/**', route => {
      const path = new URL(route.request().url()).pathname;
      if (path === '/api/auth/status') return route.fulfill({json:{ok:true,authenticated:true,features:{message_board:false},user:{user_id:'admin',role:'admin',views:['sales','ops','config','account','monitor'],name:'admin',display_name:'管理员'}}});
      if (path === '/api/bootstrap') return route.fulfill({json:{ok:true,options:{rates:{},space:{}},operators:[],chatGroups:[],stats:{latestMessage:''}}});
      if (path === '/api/account/profile') return route.fulfill({json:{ok:true,data:{name:'admin',user_id:'admin',display_name:'管理员',role:'admin',preferences:{routes:[],groups:[],ctypes:[],start_tab:'rates',avatar_id:null},options:{routes:[],groups:[],route_sections:[],avatar_ids:[]},unavailable:{}}}});
      if (path === '/api/activity/interactions') { interactionBatches.push(route.request().postDataJSON()); return route.fulfill({json:{ok:true,data:{recorded:1,received:1}}}); }
      if (path === '/api/admin/accounts') return route.fulfill({json:{ok:true,data:{rows:[{user_id:'usr_sales',display_name:'张销售',name:'sales@yqn.com',role:'sales',login_status:'enabled',recovery_requested:false,publisher_groups:[],last_login:'2026-10-29T14:20:00+08:00'}],total:1,summary:{total:1,unopened:0,disabled:0,recovery_requested:0}}}});
      if (path === '/api/admin/account') return route.fulfill({json:{ok:true,data:{user_id:'usr_sales',display_name:'张销售',name:'sales@yqn.com',role:'sales',login_status:'enabled',last_admin:false,created_at:'2026-10-01T09:00:00+08:00',publisher_groups:['测试群'],publisher_name:'张销售',publisher_id:'pub_sales',ownership_basis:'报价按稳定钉钉人员 ID 归属。',business:{published:12,awaiting:2,approved:10,rejected:1},events:{rows:[{action:'login_success',actor_name:'张销售',details:{client_ip:'10.0.0.8'},created_at:'2026-10-29T14:00:00+08:00'}],total:1},has_password:true,password_changed_at:'2026-10-01T09:00:00+08:00',must_change_password:false,sessions:[],recent_login_failures:0,signature:'fixture-signature'}}});
      if (path === '/api/admin/activity/summary') return route.fulfill({json:{ok:true,data:{dau:2,daily:[{page_opens:8,searches:3,zero_result_searches:1}]}}});
      if (path === '/api/admin/activity/timeline') { activityTimelineQueries.push(new URL(route.request().url()).searchParams); return route.fulfill({json:{ok:true,data:{total:6,rows:[
        {event_id:'act_query',source:'activity',category:'query',action:'sales_search',user_id:'usr_sales',display_name:'张销售',role:'sales',actor_name:'张销售',details:{pol:'Nansha',pod:'Buenaventura',carrier:'MSK',ctype:'40HQ/HC',global_query:'1',endpoint:'/api/rates_grouped',query_id:'query-1234567890abcdef'},result_counts:{local:{status:'complete',count:12},company:{status:'complete',count:3},realtime:{status:'not_requested',count:null}},client_ip:'10.0.0.8',created_at:'2026-10-29T14:20:00+08:00'},
        {event_id:'act_edit',source:'interaction',category:'interaction',action:'field_change',user_id:'usr_sales',display_name:'张销售',role:'sales',actor_name:'张销售',details:{page:'/',tab:'quote',component:'quote_editor',component_label:'运价表',target:'r1:c3',field_label:'20GP',before:'$1000',after:'$1200',quote_kind:'rates',quote_source:'company',quote_item_ids:'17,18',quote_row_id:'r1',quote_column_id:'c3',quote_row_label:'Shanghai → Santos · MSK · 40HQ/HC',quote_pol:'Shanghai',quote_pod:'Santos',quote_carrier:'MSK',quote_container:'40HQ/HC',value_type:'price'},client_ip:'10.0.0.8',created_at:'2026-10-29T14:19:00+08:00'},
        {event_id:'act_select',source:'interaction',category:'interaction',action:'ui_click',user_id:'usr_sales',display_name:'张销售',role:'sales',actor_name:'张销售',details:{page:'/',tab:'rates',component:'quote_item_picker',component_label:'选入报价条目',target:'17',action:'select',quote_kind:'rates',quote_source:'company',quote_item_id:'17',quote_item_ids:'17',quote_row_label:'Shanghai → Santos · MSK · 40HQ/HC'},client_ip:'10.0.0.8',created_at:'2026-10-29T14:18:30+08:00'},
        {event_id:'act_click',source:'interaction',category:'interaction',action:'ui_click',user_id:'usr_sales',display_name:'张销售',role:'sales',actor_name:'张销售',details:{page:'/',tab:'rates',component:'button',component_label:'查询按钮',target:'sales-search',action:'click'},client_ip:'10.0.0.8',created_at:'2026-10-29T14:18:00+08:00'},
        {event_id:'act_quote',source:'quote',category:'quote',action:'copied',user_id:'usr_sales',display_name:'张销售',role:'sales',actor_name:'张销售',details:{quote_kind:'rates',item_count:3,field_type:'price'},client_ip:'10.0.0.8',created_at:'2026-10-29T14:05:00+08:00'},
        {event_id:'act_page',source:'interaction',category:'access',action:'page_view',user_id:'usr_sales',display_name:'张销售',role:'sales',actor_name:'张销售',details:{page:'/',tab:'quote',component:'page',component_label:'销售端 · 报价表',target:'销售端 · 报价表',action:'view'},client_ip:'10.0.0.8',created_at:'2026-10-29T14:04:00+08:00'},
      ]}}}); }
      return route.fulfill({json:{ok:true,data:{count:0}}});
    });

    await page.goto(baseUrl, {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => S.auth?.role === 'admin');
    await page.evaluate(async () => {await switchRole('account'); await flushInteractionEvents();});
    assert.ok(interactionBatches.some(batch => batch.events?.some(event => event.event_type === 'page_view')), 'role changes queue a batched page_view event');
    await page.evaluate(async () => {trackPageView('去重验证页', {force:true}); trackPageView('去重验证页'); await flushInteractionEvents();});
    const pageViewEvents = interactionBatches.flatMap(batch => batch.events || []).filter(event => event.event_type === 'page_view');
    assert.equal(pageViewEvents.filter(event => event.component_label === '去重验证页').length, 1, 'the same page is deduplicated before batching');
    await page.evaluate(async () => {await switchRole('account'); const terminal=await loadAdminTerminal(); terminal.enter('runtime');});
    await page.waitForFunction(() => document.querySelectorAll('.at-activity-row').length === 6);

    const collapsed = await page.evaluate(() => ({
      visibleDetails:Array.from(document.querySelectorAll('.at-activity-detail')).filter(node => !node.hidden).length,
      rowHeight:document.querySelector('.at-activity-row').getBoundingClientRect().height,
      text:document.querySelector('.at-activity-row').innerText,
      pageOverflow:document.documentElement.scrollWidth - innerWidth,
    }));
    assert.equal(collapsed.visibleDetails, 0);
    assert.ok(collapsed.rowHeight < 110, 'collapsed rows stay compact');
    assert.match(collapsed.text, /Nansha → Buenaventura/);
    assert.match(collapsed.text, /查询范围/);
    assert.match(await page.locator('[data-at-event-row="act_edit"]').innerText(), /Shanghai → Santos · MSK · 40HQ\/HC/);
    assert.match(await page.locator('[data-at-event-row="act_select"]').innerText(), /ID 17/);
    assert.match(await page.locator('[data-at-event-row="act_page"]').innerText(), /销售端 · 报价表/);
    assert.ok(collapsed.pageOverflow <= 1, 'desktop layout does not overflow the page');

    await page.locator('[data-at-event-toggle="act_query"]').click();
    const detail = page.locator('[data-event-detail="act_query"]');
    assert.equal(await detail.isVisible(), true);
    const expanded = await detail.innerText();
    assert.match(expanded, /筛选条件/);
    assert.match(expanded, /查询结果/);
    assert.match(expanded, /技术信息/);
    assert.match(expanded, /query-1234567890abcdef/);
    await page.locator('[data-at-event-toggle="act_query"]').click();
    assert.equal(await detail.isVisible(), false);

    await page.locator('[data-at-event-toggle="act_edit"]').click();
    const editDetail=await page.locator('[data-event-detail="act_edit"]').innerText();
    assert.match(editDetail, /\$1000 → \$1200/);
    assert.match(editDetail, /17,18/);

    await page.locator('[data-at-event-row="act_click"] td').nth(4).click();
    assert.equal(await page.locator('[data-event-detail="act_click"]').isVisible(), true,
                 'clicking anywhere in a detail row opens its parameters');

    await page.evaluate(()=>AdminTerminal.enter('people'));
    await page.locator('[data-at-user="usr_sales"]').first().click();
    await page.waitForSelector('.at-tabs [data-at-tab="activity"]');
    assert.equal(await page.locator('.at-tabs [data-at-tab="activity"]').innerText(),'用户记录');
    await page.locator('.at-tabs [data-at-tab="activity"]').click();
    await page.waitForSelector('#at-person-activity .at-activity-row');
    assert.equal(await page.locator('#at-person-activity .at-activity-row').count(),6);
    assert.equal(await page.locator('#at-person-activity-search').count(),1);
    assert.equal(await page.locator('#at-person-activity-days').count(),1);
    assert.equal(await page.locator('#at-person-activity-category').count(),1);
    assert.ok(activityTimelineQueries.some(query=>query.get('user_id')==='usr_sales'),'embedded user records must be fixed to the selected account');

    await page.setViewportSize({width:390,height:844});
    const mobile = await page.evaluate(() => ({
      pageOverflow:document.documentElement.scrollWidth - innerWidth,
      tableScrolls:document.querySelector('.at-activity-table-wrap').scrollWidth > document.querySelector('.at-activity-table-wrap').clientWidth,
    }));
    assert.ok(mobile.pageOverflow <= 1, 'mobile page itself does not overflow');
    assert.equal(mobile.tableScrolls, true);
    assert.deepEqual(errors, []);
    console.log('PASS: activity rows are compact, expand in place, translate objects, and remain bounded on mobile.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;});
