const {chromium} = require('playwright');
const assert = require('assert');
const fs = require('fs');
const path = require('path');

const BASE = 'http://127.0.0.1:8795/';
const USER = {
  user_id: 'fixture-route-admin', name: 'route-admin', display_name: '航线测试管理员',
  role: 'admin', views: ['sales', 'ops', 'config', 'account', 'monitor'], must_change_password: false,
};
const MASTER = {
  ports: [
    {n: 'Ningbo', c: '宁波', e: 'Ningbo', k: 'both', a: []},
    {n: 'Santos', c: '桑托斯', e: 'Santos', k: 'pod', a: []},
    {n: 'Shanghai', c: '上海', e: 'Shanghai', k: 'both', a: []},
    {n: 'Ambarli', c: '安巴利', e: 'Ambarli', k: 'pod', a: []},
  ],
  portGroups: [], portGroupIndex: {}, carriers: [], carrierFreq: [], senders: [], senderFreq: [],
  routes: [{n: 'ECSA', g: '南美东', a: []}, {n: 'MED', g: '地中海', a: []}],
};

function routeData(watches) {
  return {
    rows: [
      {
        pol: 'Ningbo', pod: 'Santos', route: 'ECSA', carrier: 'MSC',
        updated_at: '2026-10-31 10:20:00', valid_from: '2026-10-01', valid_to: '2026-11-03',
        expiring_days: 3, event_type: 'price_down', etd: '11/08', service_name: 'SANTANA',
        destination_terminal: 'Santos Terminal', source_groups: ['南美东报价群'],
        changes: [{container_type: '20GP', before: 4200, after: 3900, direction: 'down', currency: 'USD', before_at: '2026-10-10 09:00:00'}],
        cabs: {
          '20GP': {price: 3900, currency: 'USD', entry_id: 'rate-20'},
          '40HQ/HC': {price: 4800, currency: 'USD', entry_id: 'rate-40'},
        },
        price_history: {
          '20GP': [
            {at: '2026-09-20 09:00:00', price: 4300, currency: 'USD', entry_id: 'rate-20-a'},
            {at: '2026-10-10 09:00:00', price: 4200, currency: 'USD', entry_id: 'rate-20-b'},
            {at: '2026-10-31 10:20:00', price: 3900, currency: 'USD', entry_id: 'rate-20', is_current: true},
          ],
          '40HQ/HC': [
            {at: '2026-09-20 09:00:00', price: 5000, currency: 'USD', entry_id: 'rate-40-a'},
            {at: '2026-10-10 09:00:00', price: 4900, currency: 'USD', entry_id: 'rate-40-b'},
            {at: '2026-10-15 09:00:00', price: 4700, currency: 'USD', entry_id: 'rate-40-c'},
            {at: '2026-10-17 09:00:00', price: 5100, currency: 'USD', entry_id: 'rate-40-d'},
            {at: '2026-10-31 10:20:00', price: 4800, currency: 'USD', entry_id: 'rate-40', is_current: true},
          ],
        },
        matches: ['Ningbo → Santos · ECSA'],
      },
      {
        pol: 'Ningbo', pod: 'Santos', route: 'ECSA', carrier: 'COSCO',
        updated_at: '2026-10-31 09:40:00', valid_from: '2026-10-10', valid_to: '2026-11-20',
        expiring_days: 20, event_type: 'new', etd: '', service_name: '', destination_terminal: '',
        source_groups: ['南美东报价群'], changes: [],
        cabs: {'40HQ/HC': {price: 4650, currency: 'USD', entry_id: 'rate-cosco'}},
        price_history: {
          '40HQ/HC': [
            {at: '2026-10-15 09:40:00', price: 4800, currency: 'USD', entry_id: 'rate-cosco-a'},
            {at: '2026-10-31 09:40:00', price: 4650, currency: 'USD', entry_id: 'rate-cosco', is_current: true},
          ],
        },
        matches: ['Ningbo → Santos · ECSA'],
      },
    ],
    total: 2,
    unread: 2,
    watches,
    suggestions: [
      {kind: 'lane', pol: 'Shanghai', pod: 'Ambarli', route: '', label: 'Shanghai → Ambarli', count: 7, score: 4.125},
      {kind: 'lane', pol: 'Ningbo', pod: 'Santos', route: 'ECSA', label: 'Ningbo → Santos · ECSA', count: 12, score: 8.375},
    ],
    window_days: 7,
    last_viewed_at: '',
    expiring_days: 7,
  };
}

(async () => {
  const screenshotDir = path.join(__dirname, '.work');
  fs.mkdirSync(screenshotDir, {recursive: true});
  let watches = [
    {watch_id: 'watch-lane', kind: 'lane', pol: 'Ningbo', pod: 'Santos', route: 'ECSA', label: 'Ningbo → Santos · ECSA', created_at: '2026-10-31 09:00:00',
      inquiry: {
        queried_at: '2026-10-31 09:50:00',
        lowest_by_container: {
          '20GP': {price: 3850, currency: 'USD', carrier: 'COSCO', container_type: '20GP'},
          '40HQ/HC': {price: 4650, currency: 'USD', carrier: 'COSCO', container_type: '40HQ/HC'},
        },
        prices: [
          {pol: 'Ningbo', pod: 'Santos', carrier: 'COSCO', container_type: '20GP', price: 4300, currency: 'USD', queried_at: '2026-09-20 09:50:00', valid_from: '2026-09-01', valid_to: '2026-12-31'},
          {pol: 'Ningbo', pod: 'Santos', carrier: 'COSCO', container_type: '20GP', price: 4200, currency: 'USD', queried_at: '2026-10-10 09:50:00', valid_from: '2026-10-01', valid_to: '2026-12-31'},
          {pol: 'Ningbo', pod: 'Santos', carrier: 'COSCO', container_type: '20GP', price: 3850, currency: 'USD', queried_at: '2026-10-31 09:50:00', valid_from: '2026-10-01', valid_to: '2026-12-31'},
          {pol: 'Ningbo', pod: 'Santos', carrier: 'COSCO', container_type: '40HQ/HC', price: 4650, currency: 'USD', queried_at: '2026-10-31 09:50:00', valid_from: '2026-10-01', valid_to: '2026-12-31'},
          {pol: 'Ningbo', pod: 'Santos', carrier: 'MSC', container_type: '40HQ/HC', price: 4800, currency: 'USD', queried_at: '2026-10-15 09:50:00', valid_from: '2026-10-01', valid_to: '2026-12-31'},
          {pol: 'Ningbo', pod: 'Santos', carrier: 'MSC', container_type: '40HQ/HC', price: 4700, currency: 'USD', queried_at: '2026-10-31 09:50:00', valid_from: '2026-10-01', valid_to: '2026-12-31'},
          {pol: 'Ningbo', pod: 'Santos', carrier: 'MSC', container_type: '40HQ/HC', price: 5100, currency: 'USD', queried_at: '2026-10-31 10:20:00', valid_from: '2026-10-01', valid_to: '2026-12-31'},
        ],
        active_prices: [
          {pol: 'Ningbo', pod: 'Santos', carrier: 'COSCO', container_type: '20GP', price: 3850, currency: 'USD', queried_at: '2026-10-31 09:50:00', valid_from: '2026-10-01', valid_to: '2026-12-31'},
          {pol: 'Ningbo', pod: 'Santos', carrier: 'COSCO', container_type: '40HQ/HC', price: 4650, currency: 'USD', queried_at: '2026-10-31 09:50:00', valid_from: '2026-10-01', valid_to: '2026-12-31'},
        ],
      }},
    {watch_id: 'watch-pol', kind: 'pol', pol: 'Shanghai', pod: '', route: '', label: 'Shanghai', created_at: '2026-10-31 09:00:00'},
  ];
  const writes = [];
  const pageErrors = [];
  const browser = await chromium.launch({headless: true, executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const context = await browser.newContext({viewport: {width: 1440, height: 1000}, permissions: ['clipboard-read', 'clipboard-write']});
    const page = await context.newPage();
    page.on('pageerror', error => pageErrors.push(error.message));
    await page.route('**/api/**', async route => {
      const request = route.request();
      const url = new URL(request.url());
      let data = {};
      if (url.pathname === '/api/auth/status') {
        return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, authenticated: true, user: USER, features: {message_board: false}})});
      }
      if (url.pathname === '/api/bootstrap') {
        return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, options: {}, operators: [], chatGroups: [], stats: {latestMessage: ''}})});
      }
      if (url.pathname === '/api/account/profile') {
        return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, data: {display_name: USER.display_name, preferences: {routes: [], groups: [], start_tab: 'rates'}, options: {avatar_ids: []}}})});
      }
      if (url.pathname === '/api/master') {
        return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, ...MASTER})});
      }
      if (url.pathname === '/api/sales/port-habits') {
        data = {window_days: 30, half_life_days: 7, pol: [], pod: [], carrier: []};
      } else if (url.pathname === '/api/sales/route-updates' && request.method() === 'GET') {
        data = routeData(watches);
      } else if (url.pathname === '/api/sales/route-watches' && request.method() === 'POST') {
        const body = JSON.parse(request.postData() || '{}');
        writes.push({path: url.pathname, body});
        const watch = {watch_id: 'watch-new', ...body, label: body.pol + ' → ' + body.pod};
        watches = [...watches, watch];
        data = watch;
      } else if (url.pathname === '/api/sales/route-watches/delete' && request.method() === 'POST') {
        const body = JSON.parse(request.postData() || '{}');
        writes.push({path: url.pathname, body});
        watches = watches.filter(watch => watch.watch_id !== body.watch_id);
        data = {deleted: true};
      } else if (url.pathname === '/api/sales/route-updates/read') {
        writes.push({path: url.pathname, body: {}});
        data = {last_viewed_at: '2026-10-31 11:00:00'};
      } else if (url.pathname === '/api/rates_grouped') {
        data = {total: 0, groups: [], feedback_supported: false, preview: false};
      }
      return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, data})});
    });

    await page.goto(BASE, {waitUntil: 'domcontentloaded'});
    await page.waitForFunction(() => document.querySelector('#cat-tabs [data-tab="updates"]'));
    await page.click('#cat-tabs [data-tab="updates"]');
    await page.waitForSelector('#route-update-page .ru-page-head');

    assert.equal(await page.locator('#route-update-page').isVisible(), true, 'route update page is visible');
    assert.equal(await page.locator('#sales-query-rail').isVisible(), false, 'query rail is hidden on route page');
    assert.equal(await page.locator('#sales-table-wrap').isVisible(), false, 'rate results are hidden on route page');
    assert.match(await page.locator('.ru-suggestions').innerText(), /Shanghai → Ambarli/);
    assert.match(await page.locator('.ru-suggestions').innerText(), /t½ 4\.1/);
    const firstRouteCard = page.locator('.ru-route-card').first();
    const summaryTable = firstRouteCard.locator('.ru-route-summary-table.is-desktop');
    assert.match(await summaryTable.innerText(), /价格来源/);
    assert.match(await summaryTable.innerText(), /群运价/);
    assert.match(await summaryTable.innerText(), /内询单/);
    assert.match(await summaryTable.innerText(), /20GP/);
    assert.match(await summaryTable.innerText(), /USD 3,850/);
    assert.equal(await firstRouteCard.locator('.ru-rate-table').first().evaluate(node => node.classList.contains('sales-rate-table')), true, 'route rows reuse the sales rate table');
    assert.match(await firstRouteCard.locator('.ru-rate-table').first().innerText(), /降价/);
    assert.match(await firstRouteCard.locator('.ru-rate-table').first().innerText(), /最新/);
    assert.match(await firstRouteCard.locator('.ru-rate-table').first().innerText(), /10\/31/);
    assert.match(await firstRouteCard.locator('.ru-rate-table').first().innerText(), /3900/);
    assert.match(await firstRouteCard.innerText(), /对比上次发布 10\/10 09:00/);
    assert.doesNotMatch(await firstRouteCard.locator('.sales-action-column').innerText(), /加入报价|继续查询|复制航线/);
    assert.match(await firstRouteCard.locator('.sales-action-column').innerText(), /详情/);
    assert.equal(await page.locator('.ru-chart').count(), 2, 'price line and cabinet spread charts are visible');
    assert.equal(await firstRouteCard.locator('.ru-analysis').count(), 1, 'analysis module is owned by the route card');
    assert.equal(await page.locator('.ru-results > .ru-analysis').count(), 0, 'analysis module is not rendered globally');
    assert.equal(await page.locator('.ru-chart-expiry').count(), 0, 'expiry distribution is removed');
    assert.equal(await page.locator('.ru-price-chart').count(), 1, 'price history uses a standard line chart');
    assert.equal(await page.locator('.ru-chart-series').count(), 1, '20GP starts with one historical series');
    assert.match(await page.locator('.ru-chart-line').innerText(), /USD/);
    assert.match(await page.locator('.ru-chart-line').innerText(), /周中间价 · 按船司/);
    assert.ok(await page.locator('.ru-chart-series .ru-chart-point').count() >= 6, 'weekly buckets keep the line continuous across missing weeks');
    assert.ok((await page.locator('.ru-chart-series .ru-chart-point title').allTextContents()).some(title => title.includes('沿用')), 'missing weeks carry the prior midpoint');
    assert.match(await page.locator('.ru-chart-spread').innerText(), /柜型价差/);
    await page.locator('[data-ru-action="chart-container"][data-container="40HQ/HC"]').click();
    await page.waitForFunction(() => document.querySelectorAll('.ru-line-legend-item').length === 2);
    assert.equal(await page.locator('.ru-chart-series').count(), 2, '40HQ compares both carrier histories');
    const midpointTitles = await page.locator('.ru-chart-series .ru-chart-point title').allTextContents();
    assert.ok(midpointTitles.some(title => title.includes('周中间价 USD 4,900') && title.includes('低 USD 4,700') && title.includes('高 USD 5,100')), 'each carrier week uses the high-low midpoint');
    assert.ok(await page.locator('.ru-chart-grid-line').count() >= 8, 'line chart has axes and grid lines');

    await page.locator('.ru-watch-form input[data-ac="pol"]').click();
    await page.waitForSelector('#ac-pop', {state: 'visible'});
    assert.match(await page.locator('#ac-pop').innerText(), /Ningbo/);
    await page.keyboard.press('Escape');

    await page.locator('[data-ru-action="filter"][data-filter="changed"]').click();
    assert.equal(await page.locator('.ru-rate-table tbody .qrow').count(), 1, 'price-change filter keeps one changed offer');
    assert.doesNotMatch(await page.locator('.ru-rate-table').innerText(), /COSCO/);
    await page.locator('[data-ru-action="filter"][data-filter="all"]').click();

    await page.locator('[data-ru-action="suggest-watch"]').first().click();
    await page.waitForFunction(() => document.querySelectorAll('.ru-watch-card').length === 3);
    assert.deepEqual(writes.find(write => write.path === '/api/sales/route-watches').body, {kind: 'lane', pol: 'Shanghai', pod: 'Ambarli', route: ''});

    page.once('dialog', dialog => dialog.accept());
    const addedCard = page.locator('.ru-watch-card').filter({hasText: 'Shanghai → Ambarli'});
    await addedCard.locator('button').click();
    await page.waitForFunction(() => document.querySelectorAll('.ru-watch-card').length === 2);
    assert.equal(writes.some(write => write.path === '/api/sales/route-watches/delete' && write.body.watch_id === 'watch-new'), true);

    await page.locator('[data-ru-action="copy-all"]').click();
    await page.waitForTimeout(100);
    const clipboardText = await page.evaluate(() => navigator.clipboard.readText());
    assert.match(clipboardText, /关注航线报价/);
    assert.match(clipboardText, /Ningbo\tSantos\tMSC/);
    assert.match(clipboardText, /USD 3,900/);

    await page.screenshot({path: path.join(screenshotDir, 'route-updates-1440.png'), fullPage: true});

    await page.locator('input.quote-pick[data-ru-action="add-quote"]').first().check();
    await page.waitForSelector('#quote-table-page .quote-single-editor');
    const quoteRow = await page.evaluate(() => {
      const draft = quoteEditorLoad();
      const row = draft.rates.rows[0];
      const labels = Object.fromEntries(draft.rates.columns.map(column => [column.label, row.cells[column.id]]));
      return labels;
    });
    assert.equal(quoteRow.CARRIER, 'MSC');
    assert.equal(quoteRow.POL, 'Ningbo');
    assert.equal(quoteRow.POD, 'Santos');
    assert.match(quoteRow['20GP'], /3900/);

    await page.click('#cat-tabs [data-tab="updates"]');
    await page.waitForSelector('#route-update-page .ru-page-head');

    const rateRequestPromise = page.waitForRequest(request => request.url().includes('/api/rates_grouped?'));
    await page.locator('button[data-ru-action="continue"]').first().click();
    const rateRequest = await rateRequestPromise;
    const params = new URL(rateRequest.url()).searchParams;
    assert.equal(params.get('pol'), 'Ningbo');
    assert.equal(params.get('pod'), 'Santos');
    assert.equal(params.get('carrier'), 'MSC');
    assert.equal(params.get('route'), 'ECSA');
    assert.match(params.get('ctype') || '', /20GP/);
    assert.match(params.get('ctype') || '', /40HQ\/HC/);
    assert.equal(params.get('activity'), 'intentional');
    assert.equal(await page.locator('#cat-tabs [data-tab="rates"]').getAttribute('class'), 'active');

    await page.setViewportSize({width: 390, height: 844});
    await page.click('#cat-tabs [data-tab="updates"]');
    await page.waitForSelector('#route-update-page .ru-page-head');
    const mobileMetrics = await page.evaluate(() => ({
      viewport: window.innerWidth,
      documentWidth: document.documentElement.scrollWidth,
      pageWidth: document.querySelector('#route-update-page').scrollWidth,
      pageClientWidth: document.querySelector('#route-update-page').clientWidth,
    }));
    assert.ok(mobileMetrics.documentWidth <= mobileMetrics.viewport + 1, `mobile document overflows: ${JSON.stringify(mobileMetrics)}`);
    assert.ok(mobileMetrics.pageWidth <= mobileMetrics.pageClientWidth + 1, `route page overflows: ${JSON.stringify(mobileMetrics)}`);
    await page.screenshot({path: path.join(screenshotDir, 'route-updates-390.png'), fullPage: true});

    assert.deepEqual(pageErrors, [], 'no browser page errors');
    console.log('PASS: route charts, watch actions, clipboard copy, quote handoff, query handoff, and responsive layout.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
