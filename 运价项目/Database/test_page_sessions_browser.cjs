const assert = require('node:assert/strict');
const {chromium} = require('playwright');

(async () => {
  const baseUrl = process.env.PAGE_SESSIONS_BASE_URL || 'http://127.0.0.1:8795/';
  const browser = await chromium.launch({headless:true, executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}});
    const errors = [];
    let forceRefreshCalls = 0;
    let closeCalls = 0;
    let pageSessionCalls = 0;
    let pageSessionFailuresRemaining = 0;
    let forceHeartbeatPending = false;
    let forceHeartbeatAcknowledged = false;
    const forceCommandId = '0123456789abcdef0123456789abcdef';
    page.on('pageerror', error => errors.push(error.message));
    page.on('dialog', dialog => dialog.accept());
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route('**/api/**', route => {
      const path = new URL(route.request().url()).pathname;
      if (path === '/api/auth/status') return route.fulfill({json:{ok:true,authenticated:true,features:{message_board:false},user:{user_id:'admin',role:'admin',views:['sales','ops','config','account','monitor'],name:'admin',display_name:'管理员'}}});
      if (path === '/api/bootstrap') return route.fulfill({json:{ok:true,options:{rates:{},space:{}},operators:[],chatGroups:[],stats:{latestMessage:''}}});
      if (path === '/api/account/profile') return route.fulfill({json:{ok:true,data:{name:'admin',user_id:'admin',display_name:'管理员',role:'admin',preferences:{routes:[],groups:[],ctypes:[],start_tab:'rates',avatar_id:null},options:{routes:[],groups:[],route_sections:[],avatar_ids:[]},unavailable:{}}}});
      if (path === '/api/admin/activity/summary') return route.fulfill({json:{ok:true,data:{dau:0,daily:[]}}});
      if (path === '/api/admin/activity/timeline') return route.fulfill({json:{ok:true,data:{total:0,rows:[]}}});
      if (path === '/api/admin/page-sessions') {
        pageSessionCalls += 1;
        if (pageSessionFailuresRemaining > 0) {
          pageSessionFailuresRemaining -= 1;
          return route.fulfill({status:503,json:{ok:false,error:'页面停留暂时不可用'}});
        }
        return route.fulfill({json:{ok:true,data:{checked_at:'2026-10-30T03:35:00+08:00',session_ttl_seconds:75,retention_seconds:2592000,total_users:1,total_pages:2,total_active:1,total_lost:1,web_version:{time:'2026-10-30T03:10:00+08:00',digest:'abcdef123456',filename:'index.html'},sessions:[
        {user_id:'usr_sales',display_name:'张销售',role:'sales',page:'销售端 · 运价',page_age_seconds:7320,seconds_since_heartbeat:120,activity_status:'lost',page_loaded_at:'2026-10-30T01:33:00+08:00',last_seen_at:'2026-10-30T03:34:45+08:00',client_ip:'10.0.0.8',web_version:'111111111111',web_version_time:'2026-10-29T17:00:00+08:00',version_status:'stale',data_signature:'old',data_checked_at:'2026-10-30T03:30:00+08:00',data_status:'stale'},
        {user_id:'usr_sales',display_name:'张销售',role:'sales',page:'账号管理 · 我的账号',page_age_seconds:600,seconds_since_heartbeat:10,activity_status:'active',page_loaded_at:'2026-10-30T03:25:00+08:00',last_seen_at:'2026-10-30T03:34:50+08:00',client_ip:'10.0.0.9',web_version:'abcdef123456',web_version_time:'2026-10-30T03:10:00+08:00',version_status:'current',data_signature:'current',data_checked_at:'2026-10-30T03:34:00+08:00',data_status:'current'},
      ]}}});
      }
      if (path === '/api/admin/page-sessions/force-refresh') { forceRefreshCalls += 1; return route.fulfill({json:{ok:true,data:{command_id:'0123456789abcdef0123456789abcdef',requested_at:'2026-10-30T03:35:01+08:00',requested_by:'管理员',affected_pages:2,delivery_within_seconds:20}}}); }
      if (path === '/api/presence/heartbeat') {
        const body = JSON.parse(route.request().postData() || '{}');
        if (body.force_refresh_ack === forceCommandId) {
          forceHeartbeatAcknowledged = true;
          return route.fulfill({json:{ok:true,data:{connected:true,ttl_seconds:75}}});
        }
        if (forceHeartbeatPending) return route.fulfill({json:{ok:true,data:{connected:true,ttl_seconds:75,force_refresh:{command_id:forceCommandId,requested_at:'2026-10-30T03:35:01+08:00',requested_by:'管理员'}}}});
        return route.fulfill({json:{ok:true,data:{connected:true,ttl_seconds:75}}});
      }
      if (path === '/api/presence/close') { closeCalls += 1; return route.fulfill({json:{ok:true,data:{closed:true}}}); }
      return route.fulfill({json:{ok:true,data:{count:0}}});
    });

    await page.goto(baseUrl, {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => S.auth?.role === 'admin');
    await page.clock.install();
    await page.evaluate(() => switchRole('account'));
    await page.waitForFunction(() => Boolean(window.AdminTerminal));
    await page.evaluate(() => AdminTerminal.enter('runtime'));
    await page.waitForFunction(() => document.querySelector('[data-at-action="runtime-tab-sessions"]'));
    await page.locator('[data-at-action="runtime-tab-sessions"]').click();
    await page.waitForFunction(() => document.querySelectorAll('.at-session-table tbody tr').length === 2);

    const output = await page.locator('#at-main').innerText();
    assert.match(output, /页面停留/);
    assert.match(output, /页面用户/);
    assert.match(output, /页面会话/);
    assert.match(output, /2小时 2分钟/);
    assert.match(output, /版本落后/);
    assert.match(output, /数据落后/);
    assert.match(output, /失联/);
    assert.match(output, /心跳正常/);
    assert.match(output, /2026-10-30 03:10:00/);
    assert.match(output, /2026-10-29 17:00:00/);
    assert.doesNotMatch(output, /在线用户/);
    const callsBeforeRefresh = pageSessionCalls;
    const autoRefreshResponse = page.waitForResponse(response => response.url().endsWith('/api/admin/page-sessions'));
    await page.clock.fastForward(16000);
    await autoRefreshResponse;
    assert.ok(pageSessionCalls > callsBeforeRefresh, 'page sessions refresh automatically while the tab is open');
    const callsBeforeForeground = pageSessionCalls;
    const foregroundResponse = page.waitForResponse(response => response.url().endsWith('/api/admin/page-sessions'));
    await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await foregroundResponse;
    assert.ok(pageSessionCalls > callsBeforeForeground, 'page sessions refresh immediately when the browser tab becomes active');
    pageSessionFailuresRemaining = 1;
    await page.locator('[data-at-action="runtime-refresh"]').click();
    await page.waitForFunction(() => document.querySelector('#at-main')?.textContent.includes('页面停留加载失败'));
    assert.equal(await page.locator('[data-at-action="runtime-refresh"]').isVisible(), true, 'failed page-session loads expose a retry control');
    await page.locator('[data-at-action="runtime-refresh"]').click();
    await page.waitForFunction(() => document.querySelectorAll('.at-session-table tbody tr').length === 2);
    const forceResponse = page.waitForResponse(response => response.url().endsWith('/api/admin/page-sessions/force-refresh'));
    await page.locator('[data-at-action="force-page-refresh"]').click();
    await forceResponse;
    assert.equal(forceRefreshCalls, 1);

    await page.evaluate(() => closePresence());
    for (let attempt = 0; attempt < 20 && closeCalls === 0; attempt += 1) await page.waitForTimeout(50);
    assert.equal(closeCalls, 1, 'closing a page sends an explicit close signal');

    await page.evaluate(() => localStorage.clear());
    forceHeartbeatPending = true;
    const reloaded = page.waitForNavigation({waitUntil:'domcontentloaded'});
    await page.evaluate(() => { heartbeatPresence(); }).catch(() => undefined);
    await reloaded;
    await page.waitForFunction(() => S.auth?.role === 'admin');
    for (let attempt = 0; attempt < 50 && !forceHeartbeatAcknowledged; attempt += 1) await page.waitForTimeout(100);
    assert.equal(forceHeartbeatAcknowledged, true, 'refreshed page must acknowledge the force command');

    await page.setViewportSize({width:390,height:844});
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    assert.ok(overflow <= 1, 'page sessions do not overflow the mobile page');
    assert.deepEqual(errors, []);
    console.log('PASS: page sessions keep lost pages visible, show heartbeat state, and close explicitly.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;});
