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
      if (pathname === '/') {
        await route.fulfill({status: 200, contentType: 'text/html; charset=utf-8', body: html});
        return;
      }
      if (pathname.endsWith('.css')) {
        await route.fulfill({status: 200, contentType: 'text/css', body: ''});
        return;
      }
      if (pathname === '/api/bootstrap') {
        await route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({
          ok: true, version: 'test', features: {advanced_query: true}, options: {},
          operators: [], chatGroups: [], stats: {latestMessage: ''}
        })});
        return;
      }
      if (pathname === '/api/auth/status') {
        await route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, authenticated: false})});
        return;
      }
      await route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, rows: [], items: [], total: 0, data: {}})});
    });

    await page.goto('http://app.local/', {waitUntil: 'domcontentloaded'});
    await page.evaluate(() => {
      if ($('auth-modal')) $('auth-modal').hidden = true;
      if ($('sales-advanced-query')) $('sales-advanced-query').hidden = false;
      document.querySelector('#view-sales')?.classList.add('active');
    });

    const placement = await page.evaluate(() => {
      const details = document.querySelector('#sales-advanced-query');
      const actionGroup = details.closest('.sales-query-action-group');
      const button = document.querySelector('#sales-query-submit');
      return {
        inActionGroup: Boolean(actionGroup),
        detailsBottom: details.getBoundingClientRect().bottom,
        buttonTop: button.getBoundingClientRect().top,
        parentClass: details.parentElement.className,
      };
    });
    assert.equal(placement.inActionGroup, true, 'advanced query belongs to the query action group');
    assert.ok(placement.detailsBottom <= placement.buttonTop + 1, 'advanced query sits above the query button');

    const closedStyle = await page.evaluate(() => {
      const details = document.querySelector('#sales-advanced-query');
      const summary = details.querySelector('summary');
      const style = getComputedStyle(details);
      const summaryStyle = getComputedStyle(summary);
      return {borderTop: style.borderTopWidth, background: style.backgroundColor, weight: summaryStyle.fontWeight, height: summary.getBoundingClientRect().height};
    });
    assert.equal(closedStyle.borderTop, '0px');
    assert.match(closedStyle.background, /rgba\(0, 0, 0, 0\)/);
    assert.equal(closedStyle.weight, '400');
    assert.ok(closedStyle.height <= 24, 'collapsed advanced-query trigger stays lightweight');

    await page.locator('#sales-advanced-query summary').click();
    const desktopColumns = await page.locator('.sales-advanced-grid').evaluate(node => getComputedStyle(node).gridTemplateColumns.split(' ').length);
    assert.equal(desktopColumns, 2, 'advanced fields stay compact and readable in two desktop columns');
    const dateRow = await page.evaluate(() => {
      const valid = document.querySelector('#sf-valid-button').closest('.filter-group').getBoundingClientRect();
      const etd = document.querySelector('#sf-etd-since-button').closest('.filter-group').getBoundingClientRect();
      return {validTop: valid.top, etdTop: etd.top, validLeft: valid.left, etdLeft: etd.left};
    });
    assert.ok(Math.abs(dateRow.validTop - dateRow.etdTop) <= 1, 'validity and ETD controls share the first row');
    assert.ok(dateRow.validLeft < dateRow.etdLeft, 'validity sits in the left column');
    await page.screenshot({path: path.join(__dirname, '..', '.work', 'sales-advanced-lightweight.png'), fullPage: false});
    await page.setViewportSize({width: 390, height: 900});
    const mobile = await page.evaluate(() => ({
      columns: getComputedStyle(document.querySelector('.sales-advanced-grid')).gridTemplateColumns.split(' ').length,
      overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
    }));
    assert.equal(mobile.columns, 1, 'advanced fields collapse to one mobile column');
    assert.equal(mobile.overflow, false, 'advanced query does not overflow the mobile viewport');
    assert.deepEqual(errors, []);
    console.log('PASS: advanced query is lightweight, above the query button, compact on desktop, and responsive on mobile.');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
