const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright');

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const html = fs.readFileSync(path.join(__dirname, 'web/index.html'), 'utf8');
const tipCss = fs.readFileSync(path.join(__dirname, 'web/sales-query-tips.css'), 'utf8');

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
      if (pathname === '/') {
        await route.fulfill({status: 200, contentType: 'text/html; charset=utf-8', body: html});
      } else if (pathname === '/assets/sales-query-tips.css') {
        await route.fulfill({status: 200, contentType: 'text/css; charset=utf-8', body: tipCss});
      } else if (pathname.endsWith('.css')) {
        await route.fulfill({status: 200, contentType: 'text/css', body: ''});
      } else if (pathname === '/api/bootstrap') {
        await route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({
          ok: true, version: 'test', features: {}, options: {}, operators: [], chatGroups: [], stats: {latestMessage: ''}
        })});
      } else if (pathname === '/api/auth/status') {
        await route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, authenticated: false})});
      } else {
        await route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, rows: [], items: [], total: 0, data: {}})});
      }
    });

    await page.goto('http://app.local/', {waitUntil: 'domcontentloaded'});
    await page.evaluate(() => {
      if ($('auth-modal')) $('auth-modal').hidden = true;
      document.querySelector('#view-sales')?.classList.add('active');
    });
    await page.waitForTimeout(120);

    const initial = await page.evaluate(() => ({
      bodyHidden: $('sales-source-local-body').hidden,
      expanded: $('sales-source-local-toggle').getAttribute('aria-expanded'),
      collapsedState: S.sales.localCollapsed,
      heading: document.querySelector('.table-heading').getBoundingClientRect().toJSON(),
      tip: $('sales-query-tip-trigger').getBoundingClientRect().toJSON(),
      actions: $('table-actions').getBoundingClientRect().toJSON(),
    }));
    assert.equal(initial.bodyHidden, false, 'DingTalk group rates are expanded by default');
    assert.equal(initial.expanded, 'true');
    assert.equal(initial.collapsedState, false);
    assert.ok(initial.heading.left < 80, 'the table heading starts on the left');
    assert.ok(initial.tip.left > initial.heading.left, 'the query tip follows the heading');
    assert.ok(initial.heading.right < initial.actions.left, 'the heading is separate from right-side actions');

    const localStage = await page.evaluate(() => {
      salesStageSet('local', '预览 50 条');
      return {hidden: $('sales-stage-bar').hidden, text: $('sales-stage-bar').textContent};
    });
    assert.equal(localStage.hidden, true, 'the local preview counter is not rendered');
    assert.equal(localStage.text.includes('预览 50 条'), false);

    await page.locator('#sales-source-local-toggle').click();
    assert.equal(await page.evaluate(() => S.sales.localCollapsed), true);
    const reopened = await page.evaluate(() => {
      const oldSalesLoad = salesLoad;
      const oldCompanyLookups = startCompanyLookups;
      salesLoad = () => {};
      startCompanyLookups = () => {};
      try {
        performSalesSearch(false);
        return {collapsed: S.sales.localCollapsed, hidden: $('sales-source-local-body').hidden};
      } finally {
        salesLoad = oldSalesLoad;
        startCompanyLookups = oldCompanyLookups;
      }
    });
    assert.equal(reopened.collapsed, false, 'a new query expands the group rates section');
    assert.equal(reopened.hidden, false);

    await page.setViewportSize({width: 390, height: 900});
    const mobile = await page.evaluate(() => ({
      headingLeft: document.querySelector('.table-heading').getBoundingClientRect().left,
      overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
    }));
    assert.ok(mobile.headingLeft < 80, 'mobile table heading stays left aligned');
    assert.equal(mobile.overflow, false, 'header changes do not overflow the mobile viewport');
    assert.deepEqual(errors, []);
    console.log('PASS: group rates default open, local preview removed, and table heading left aligned.');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
