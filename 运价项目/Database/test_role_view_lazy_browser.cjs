const {chromium} = require('playwright');
const assert = require('node:assert/strict');

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const BASE = (process.env.NAVIGATOR_TEST_BASE || 'http://127.0.0.1:8795/').replace(/\/?$/, '/');

function apiResponse(pathname) {
  if (pathname === '/api/auth/status') {
    return {ok: true, authenticated: false, setup_required: false, features: {message_board: false}};
  }
  if (pathname === '/api/queue-stats') {
    return {ok: true, pending_awaiting: 0, candidates_pending: 0, sugg_awaiting: 0};
  }
  if (pathname === '/api/group-stats') return {ok: true, groups: []};
  if (pathname === '/api/rates_grouped') return {ok: true, total: 0, groups: [], feedback_supported: false};
  if (pathname === '/api/space_grouped') return {ok: true, total: 0, groups: [], feedback_supported: false};
  return {ok: true, data: {rows: [], groups: [], totals: {}}, rows: [], groups: []};
}

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: CHROME});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 900}});
    const viewRequests = [];
    const errors = [];
    page.on('pageerror', error => errors.push(error.stack || error.message));
    page.on('request', request => {
      const pathname = new URL(request.url()).pathname;
      if (pathname.startsWith('/assets/views/')) viewRequests.push(pathname);
    });
    await page.route('**/api/**', route => {
      const pathname = new URL(route.request().url()).pathname;
      return route.fulfill({json: apiResponse(pathname)});
    });

    await page.goto(BASE, {waitUntil: 'domcontentloaded'});
    await page.waitForFunction(() => typeof switchRole === 'function');
    assert.deepEqual(await page.evaluate(() => ({
      ops: document.getElementById('view-ops').innerHTML,
      config: document.getElementById('view-config').innerHTML,
      account: document.getElementById('view-account').innerHTML,
      monitor: document.getElementById('view-monitor').innerHTML,
    })), {ops: '', config: '', account: '', monitor: ''});
    assert.deepEqual(viewRequests, [], 'initial load must not request low-frequency role views');

    await page.evaluate(() => {
      S.auth = {user_id: 'role-view-admin', role: 'admin', views: ['sales', 'ops', 'config', 'account', 'monitor']};
      S.role = 'sales';
      $('auth-modal').hidden = true;
      applyAccountAccess();
    });

    await page.getByRole('button', {name: /航管端/}).click();
    await page.locator('#view-ops #pd-status').waitFor({state: 'attached'});
    await page.getByRole('button', {name: /主数据/}).click();
    await page.locator('#view-config #panel-candidates').waitFor({state: 'attached'});
    await page.evaluate(() => switchRole('account'));
    await page.locator('#view-account #profile-content').waitFor({state: 'attached'});
    await page.evaluate(() => switchRole('monitor'));
    await page.locator('#view-monitor #monitor-kpis').waitFor({state: 'attached'});

    assert.deepEqual(viewRequests, [
      '/assets/views/ops.html',
      '/assets/views/config.html',
      '/assets/views/account.html',
      '/assets/views/monitor.html',
    ]);
    await page.evaluate(() => switchRole('ops'));
    assert.equal(viewRequests.length, 4, 're-entering a loaded role must not request it again');
    assert.deepEqual(errors, [], 'role switching must not raise page errors');

    const unauthorized = await browser.newPage({viewport: {width: 1200, height: 800}});
    const unauthorizedRequests = [];
    unauthorized.on('request', request => {
      const pathname = new URL(request.url()).pathname;
      if (pathname.startsWith('/assets/views/')) unauthorizedRequests.push(pathname);
    });
    await unauthorized.route('**/api/**', route => route.fulfill({json: apiResponse(new URL(route.request().url()).pathname)}));
    await unauthorized.goto(BASE, {waitUntil: 'domcontentloaded'});
    await unauthorized.evaluate(() => {
      S.auth = {user_id: 'role-view-sales', role: 'sales', views: ['sales']};
      S.role = 'sales';
      applyAccountAccess();
      return switchRole('ops');
    });
    assert.deepEqual(unauthorizedRequests, [], 'unauthorized role must not request its markup');
    assert.equal(await unauthorized.locator('#view-ops').innerHTML(), '');
    await unauthorized.close();

    console.log('PASS: permission-visible role views load on first entry only and never for unauthorized users');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
