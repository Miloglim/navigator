const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright');

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const html = fs.readFileSync(path.join(__dirname, 'web/index.html'), 'utf8');

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: CHROME});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 900}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route('http://app.local/**', async route => {
      const pathname = new URL(route.request().url()).pathname;
      if (pathname === '/') return route.fulfill({status: 200, contentType: 'text/html; charset=utf-8', body: html});
      if (pathname.endsWith('.css')) return route.fulfill({status: 200, contentType: 'text/css', body: ''});
      return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, data: {rows: [], history: []}, rows: [], groups: [], total: 0})});
    });
    await page.goto('http://app.local/', {waitUntil: 'domcontentloaded'});
    await page.evaluate(() => {
      S.auth = {user_id: 'tab-hydration-sales', role: 'sales', views: ['sales']};
      S.role = 'sales';
      if ($('auth-modal')) $('auth-modal').hidden = true;
      document.querySelectorAll('#cat-tabs button').forEach(button => button.classList.toggle('active', button.dataset.tab === 'group'));
      $('table-container').innerHTML = '<div id="old-group">已加载来源群内容</div>';
      captureSalesTabSnapshot('group');
      $('table-container').innerHTML = '<div id="stale-dyn">上一个公告页内容</div>';
      S.sales.hydratedTabs.group = true;
      S.sales.tab = 'dyn';
      window.__groupResponses = [];
      window.fetch = function (url, options) {
        if (String(url).startsWith('/api/sales/groups?')) {
          return new Promise(resolve => window.__groupResponses.push(resolve));
        }
        return Promise.resolve({json: async () => ({ok: true, data: {rows: [], history: []}, rows: [], groups: [], total: 0})});
      };
    });
    const firstPaint = await page.evaluate(() => {
      window.__loadTask = salesLoad();
      return {
        oldVisible: Boolean(document.querySelector('#old-group')),
        staleVisible: Boolean(document.querySelector('#stale-dyn')),
        skeleton: Boolean(document.querySelector('#table-container .skeleton')),
      };
    });
    assert.equal(firstPaint.oldVisible, true, 'hydrated group content stays visible while refreshing');
    assert.equal(firstPaint.staleVisible, false, 'switching tabs must not leave the previous tab content on screen');
    assert.equal(firstPaint.skeleton, false, 'hydrated group tab must not flash a skeleton');
    await page.evaluate(() => {
      window.__groupResponses.shift()({json: async () => ({ok: true, data: {rows: [{name: 'GROUP A', region: '华东', rates: 1, space: 0, latest: '2026-11-11 10:00'}], history: []}})});
    });
    await page.evaluate(() => window.__loadTask);
    const secondPaint = await page.evaluate(() => {
      window.__groupResponses = [];
      window.__loadTask = salesLoad();
      return {skeleton: Boolean(document.querySelector('#table-container .skeleton')), content: $('table-container').textContent};
    });
    assert.equal(secondPaint.skeleton, false);
    assert.match(secondPaint.content, /GROUP A/);
    await page.evaluate(() => {
      window.__groupResponses.shift()({json: async () => ({ok: false, error: '模拟刷新失败'})});
    });
    await page.evaluate(() => window.__loadTask);
    const failedRefresh = await page.evaluate(() => ({
      content: $('table-container').textContent,
      error: document.querySelector('#table-container > .sales-refresh-error')?.textContent || '',
    }));
    assert.match(failedRefresh.content, /GROUP A/, 'failed background refresh keeps old hydrated content');
    assert.match(failedRefresh.error, /刷新失败/);
    assert.match(failedRefresh.error, /重试/);
    assert.deepEqual(errors, []);
    console.log('PASS: source-group tab preserves hydrated content and avoids repeated skeleton flashes.');
  } finally {
    await browser.close();
  }
})();
