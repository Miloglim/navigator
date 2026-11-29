const {chromium} = require('playwright');
const assert = require('node:assert/strict');

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const BASE = (process.env.NAVIGATOR_TEST_BASE || 'http://127.0.0.1:8795/').replace(/\/?$/, '/');

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:CHROME});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:1000}});
    const errors = [];
    const rateRequests = [];
    const publishRequests = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/api/**', route => {
      const url = new URL(route.request().url());
      if (url.pathname === '/api/auth/status') {
        return route.fulfill({json:{ok:true,authenticated:false,setup_required:false,features:{message_board:false}}});
      }
      if (url.pathname === '/api/rates_grouped') {
        rateRequests.push(url.searchParams);
        return route.fulfill({json:{ok:true,total:0,groups:[],feedback_supported:false}});
      }
      if (url.pathname === '/api/company-rates/query') {
        return route.fulfill({json:{ok:true,data:{task_id:'replay-company',cached:null}}});
      }
      if (url.pathname === '/api/company-rates/tasks') {
        return route.fulfill({json:{ok:true,data:{status:'complete',results:[],query:{}}}});
      }
      if (url.pathname === '/api/admin/notifications/publish') {
        publishRequests.push(route.request().postDataJSON());
        return route.fulfill({json:{ok:true,data:{recipient_count:2,audience:'sales',tag:'功能更新',color:'violet'}}});
      }
      return route.fulfill({json:{ok:true,data:{rows:[],groups:[]},rows:[],groups:[]}});
    });

    await page.goto(BASE, {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => typeof replayNotificationSales === 'function');
    const adminComposer = await page.evaluate(() => {
      S.auth={user_id:'notification-admin',role:'admin',name:'admin',display_name:'管理员',views:['sales','ops','config','account','monitor']};
      S.role='sales';
      applyAccountAccess();
      openNotificationCenter();
      return {hidden:$('notification-publish-toggle').hidden};
    });
    assert.equal(adminComposer.hidden, false);
    await page.evaluate(() => {
      toggleNotificationComposer();
      $('notification-update-title').value='消息中心更新';
      $('notification-update-summary').value='管理员现在可以发布功能更新。';
      $('notification-update-tag').value='功能更新';
      $('notification-update-audience').value='sales';
      document.querySelector('input[name="notification-update-color"][value="violet"]').checked=true;
      $('notification-compose').querySelector('form').requestSubmit();
    });
    for(let attempt=0;attempt<50&&publishRequests.length===0;attempt++)await page.waitForTimeout(20);
    assert.deepEqual(publishRequests, [{title:'消息中心更新',summary:'管理员现在可以发布功能更新。',audience:'sales',tag:'功能更新',color:'violet'}]);
    const salesComposerHidden = await page.evaluate(() => {
      S.auth={user_id:'notification-sales',role:'sales',name:'sales',display_name:'销售',views:['sales']};
      applyAccountAccess();
      openNotificationCenter();
      return $('notification-publish-toggle').hidden;
    });
    assert.equal(salesComposerHidden, true);
    const grouped = await page.evaluate(() => {
      NOTIFICATION_STATE.filter='unread';
      NOTIFICATION_STATE.rows=[
        {notification_id:'a-1',actor_id:'acct-a',actor_name:'账号甲',kind:'user_activity',title:'查询一',summary:'账号甲 在报价表点击了账号甲 · 销售 ▾',unread:true,created_at:'2026-10-30T12:00:00+08:00'},
        {notification_id:'a-2',actor_id:'acct-a',actor_name:'账号甲',kind:'user_activity',title:'查询二',summary:'第二条',unread:true,created_at:'2026-10-30T11:00:00+08:00'},
        {notification_id:'b-1',actor_id:'acct-b',actor_name:'账号乙',kind:'user_activity',title:'查询三',summary:'第三条',unread:false,created_at:'2026-10-30T10:00:00+08:00'},
      ];
      NOTIFICATION_STATE.total=3;
      NOTIFICATION_STATE.expandedAccounts=new Set();
      notificationRenderCurrent();
      notificationToggleAccount('acct-a');
      return {
        groups:document.querySelectorAll('.notification-account-group').length,
        expandedRows:document.querySelectorAll('.notification-account-items:not([hidden]) .notification-row').length,
        summary:$('notification-summary').textContent,
        text:$('notification-list').textContent,
      };
    });
    assert.equal(grouped.groups, 2);
    assert.equal(grouped.expandedRows, 2);
    assert.match(grouped.summary, /2 个账号/);
    assert.match(grouped.text, /账号甲/);
    assert.match(grouped.text, /2未读/);
    assert.match(grouped.text, /在报价表点击了账号甲 · 销售/);
    assert.doesNotMatch(grouped.text, /账号甲 在报价表点击/);
    assert.doesNotMatch(grouped.text, /▾/);
    const replayRowHtml = await page.evaluate(() => notificationRowHtml({
      notification_id:'ntf_replay_row',unread:true,replayable:true,actor_name:'测试用户',
      title:'用户行为 · 业务查询',summary:'Shanghai → Riyadh',created_at:'2026-10-30T11:37:00+08:00'
    }));
    assert.doesNotMatch(replayRowHtml, /点击复刻|notification-replay/);
    assert.match(replayRowHtml, /title="按本条参数打开对应业务界面"/);
    const replayed = await page.evaluate(async () => {
      S.auth={user_id:'notification-admin',role:'admin',name:'admin',display_name:'管理员',views:['sales','ops','config','account','monitor']};
      S.role='sales';
      $('auth-modal').hidden=true;
      applyAccountAccess();
      return replayNotificationSales({
        event_type:'sales_search',endpoint:'/api/rates_grouped',pol:'Shanghai',pod:'Riyadh',
        carrier:'MAERSK',group:'测试来源群',ctype:'40HQ/HC',global_query:'1',
        valid_since:'2026-10-30',sort:'synced_at',direction:'desc',query_id:'804e687d-35c1-4094-8b48-5cd899e7492b'
      });
    });
    assert.equal(replayed, true);
    await page.waitForFunction(() => Boolean(S.sales.appliedQuery));
    const state = await page.evaluate(() => ({
      role:S.role,
      tab:S.sales.tab,
      pol:S.sales.polTags.slice(),
      pod:S.sales.podTags.slice(),
      carrier:S.sales.carrier,
      group:$('sf-group').value,
      ctype:$('sf-ctype').value,
      global:$('sf-global-query').checked,
      valid:$('sf-valid').value,
      queryId:S.sales.queryId,
      polText:$('tags-pol').innerText,
      podText:$('tags-pod').innerText,
    }));
    assert.equal(state.role, 'sales');
    assert.equal(state.tab, 'rates');
    assert.deepEqual(state.pol, ['Shanghai']);
    assert.deepEqual(state.pod, ['Riyadh']);
    assert.equal(state.carrier, 'MAERSK');
    assert.equal(state.group, '测试来源群');
    assert.equal(state.ctype, '40HQ/HC,40GP');
    assert.equal(state.global, true);
    assert.equal(state.valid, '2026-10-30');
    assert.notEqual(state.queryId, '804e687d-35c1-4094-8b48-5cd899e7492b');
    assert.match(state.polText, /Shanghai/);
    assert.match(state.podText, /Riyadh/);
    assert.ok(rateRequests.some(params => params.get('pol')==='Shanghai' && params.get('pod')==='Riyadh' && params.get('carrier')==='MAERSK' && params.get('global_query')==='1'), 'replayed query must be actually executed');

    await page.evaluate(() => {
      notificationApi = async () => { throw new Error('read endpoint unavailable'); };
      NOTIFICATION_STATE.rows=[{
        notification_id:'ntf_replay_fixture',unread:true,replayable:true,actor_name:'测试用户',
        title:'用户行为 · 业务查询',summary:'Shanghai → Riyadh',payload:{event_type:'sales_search',endpoint:'/api/rates_grouped',pol:'Shanghai',pod:'Haifa'}
      }];
      closeNotificationCenter();
      return notificationOpen('ntf_replay_fixture');
    });
    await page.waitForFunction(() => S.sales.podTags.includes('Haifa'));
    assert.equal(await page.evaluate(() => $('tags-pod').innerText.includes('Haifa')), true);
    assert.deepEqual(errors, []);
    console.log('PASS: admin message click restores and executes the saved query without read-state blocking replay');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;});
