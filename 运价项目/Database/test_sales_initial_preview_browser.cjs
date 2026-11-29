const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');

const BASE = 'http://127.0.0.1:8795/';
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const html = fs.readFileSync('web/index.html', 'utf8');

function json(route, body) {
  return route.fulfill({json: body});
}

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: CHROME});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    const rateRequests = [];
    const companyRequests = [];
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.addInitScript(() => {
      window.requestIdleCallback = callback => window.setTimeout(() => callback({didTimeout: false, timeRemaining: () => 50}), 700);
      window.cancelIdleCallback = id => window.clearTimeout(id);
    });
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route(BASE, route => route.fulfill({contentType: 'text/html', body: html}));
    await page.route('**/api/**', route => {
      const request = route.request();
      const url = new URL(request.url());
      const path = url.pathname;
      if (path === '/api/auth/status') return json(route, {ok: true, authenticated: true, setup_required: false, auth_mode: 'center', features: {message_board: false}, user: {user_id: 'sales-preview', role: 'sales', views: ['sales'], display_name: '首屏预览测试'}});
      if (path === '/api/master') return json(route, {ok: true, ports: [{n: 'Shanghai', c: '上海', e: 'Shanghai', a: 'CNSHA', k: 'both'}, {n: 'Jeddah', c: '吉达', e: 'Jeddah', a: 'SAJED', k: 'pod'}], portGroups: [], carriers: [{n: 'MSK', c: '马士基', e: 'Maersk', a: 'MAERSK'}], routes: [], senders: [], portGroupIndex: {pol: {}, pod: {}}, groupFreq: [], senderFreq: [], carrierFreq: []});
      if (path === '/api/bootstrap') return json(route, {ok: true, options: {rates: {}, space: {}}, operators: [], chatGroups: [], stats: {latestMessage: ''}});
      if (path === '/api/account/profile') return json(route, {ok: true, data: {display_name: '首屏预览测试', preferences: {routes: [], groups: [], ctypes: [], start_tab: 'rates'}}});
      if (path === '/api/sales/port-habits') return json(route, {ok: true, data: {pol: [], pod: [], carrier: []}});
      if (path === '/api/rates_grouped') {
        rateRequests.push({search: url.search, params: Object.fromEntries(url.searchParams)});
        const preview = url.searchParams.get('preview') === '1';
        return json(route, {ok: true, total: preview ? 1 : 120, preview, feedback_supported: false, groups: [{current: {content_key: 'preview-group', carrier: 'MSK', pol: 'Shanghai', pod: 'Jeddah', pol_matches: ['Shanghai'], pod_matches: ['Jeddah'], cab: {'40HQ/HC': 1800}, message_time: '2026-10-30T09:00:00+08:00'}, history: []}]});
      }
      if (path === '/api/company-rates/query') {
        companyRequests.push(JSON.parse(request.postData() || '{}'));
        return json(route, {ok: true, data: {task_id: 'preview-company', cached: {status: 'complete', query: {}, results: []}}});
      }
      if (path === '/api/company-rates/tasks') return json(route, {ok: true, data: {status: 'complete', query: {}, results: []}});
      if (path === '/api/content-version') return json(route, {ok: true, data: {counts: {rates: 0, space: 0}}});
      return json(route, {ok: true, data: {rows: [], groups: [], total: 0}, rows: [], groups: [], total: 0});
    });

    await page.goto(BASE, {waitUntil: 'domcontentloaded'});
    await page.waitForFunction(() => typeof _salesPreviewIdleHandle !== 'undefined' && _salesPreviewIdleHandle !== null);
    assert.equal(rateRequests.length, 0, 'the shell must render before the idle preview request starts');
    await page.waitForFunction(() => typeof S !== 'undefined' && S.sales?.preview === true);

    assert.equal(rateRequests.length, 1, 'initial page requests one local rate page');
    assert.equal(rateRequests[0].params.limit, '50');
    assert.equal(rateRequests[0].params.offset, '0');
    assert.equal(rateRequests[0].params.preview, '1');
    assert.equal(companyRequests.length, 0, 'initial page must not start a company lookup');
    assert.equal(await page.locator('#pager').innerText(), '', 'preview page must not imply a complete browsable total');
    assert.equal(await page.locator('#sales-source-local-summary').innerText(), '预览');
    assert.equal(await page.locator('.global-query-help').first().innerText(), '港口关键词匹配详情原文');
    assert.equal(await page.locator('#sf-route-group').isVisible(), false, 'route filter stays hidden from the sales query panel');
    const persistentCache=await page.evaluate(()=>{
      S.sales.tabCache={};
      saveSalesCachedResult('rates','cache-fixture',{total:1,data:[],preview:true});
      S.sales.tabCache={};
      const result=salesCachedResult('rates','cache-fixture');
      writeCachedProfile(S.auth.user_id,{display_name:'cache',preferences:{routes:[],groups:[],ctypes:[]}});
      const profile=readCachedProfile(S.auth.user_id);
      return {result,profile};
    });
    assert.equal(persistentCache.result?.total,1,'live sales results are restored from local storage after memory reset');
    assert.equal(persistentCache.profile?.display_name,'cache','account profile defaults are cached per user');

    await page.evaluate(() => {
      S.sales.polTags = ['Shanghai'];
      S.sales.podTags = ['Jeddah'];
      renderTags('pol');
      renderTags('pod');
      salesSearch();
    });
    await page.waitForFunction(() => document.querySelectorAll('#table-container .qrow').length > 0);
    await page.waitForFunction(() => S.sales.companyTasks.company?.status === 'complete');

    assert.equal(rateRequests.length, 2, 'submitting a query replaces the preview with the full filtered request');
    assert.equal(rateRequests[1].params.preview, undefined);
    assert.equal(rateRequests[1].params.activity, 'intentional');
    assert.equal(await page.locator('#sales-source-local-summary').innerText(), '已完成 · 120 条');
    assert.equal(companyRequests.length, 1, 'an intentional sales query still starts the company lookup');
    assert.deepEqual(companyRequests[0].pol, ['Shanghai']);
    assert.deepEqual(companyRequests[0].pod, ['Jeddah']);

    await page.evaluate(() => {
      S.sales.queried = false;
      S.sales.preview = false;
      scheduleSalesPreviewLoad();
      salesSearch();
    });
    await page.waitForTimeout(900);
    assert.equal(rateRequests.length, 3, 'a query before idle cancels the pending preview instead of issuing both requests');
    assert.equal(rateRequests[2].params.preview, undefined);
    assert.deepEqual(errors, []);
    console.log('PASS: initial sales data waits for idle, uses one-page preview, and only intentional searches start company lookups.');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
