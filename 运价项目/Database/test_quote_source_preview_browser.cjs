const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright');

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const html = fs.readFileSync(path.join(__dirname, 'web/index.html'), 'utf8');

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: CHROME});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route('http://app.local/**', async route => {
      const pathname = new URL(route.request().url()).pathname;
      if (pathname === '/') return route.fulfill({status: 200, contentType: 'text/html; charset=utf-8', body: html});
      if (pathname.endsWith('.css')) return route.fulfill({status: 200, contentType: 'text/css', body: ''});
      return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, data: {rows: []}})});
    });
    await page.goto('http://app.local/', {waitUntil: 'domcontentloaded'});
    await page.evaluate(async () => {
      S.auth = {user_id: 'quote-preview-fixture', role: 'sales', views: ['sales']};
      S.role = 'sales';
      S.features = {mail_composer: true};
      applyAccountAccess();
      if ($('auth-modal')) $('auth-modal').hidden = true;
      await setCatTab(document.querySelector('#cat-tabs button[data-tab="quote"]'));
      window.selectQuoteFixture = (kind, item) => {
        const map = kind === 'space' ? S.sales.quoteSpaceSelection : S.sales.quoteSelection;
        const key = String(item.quoteKey || item.content_key || item.id || '');
        map.set(key, item);
        quoteEditorSelect(kind, item, true);
      };
      selectQuoteFixture('rates', {
        id: 'single-source', content_key: 'single-source', source_group: '宁波舱位滚动更新群', sender: '杜佳仪 Alby',
        message_time: '2026-11-10T16:22:00+08:00', carrier: 'ONE', pol: 'Qingdao', pod: 'Santos',
        valid_from: '2026-11-10', valid_to: '2026-11-19', free_days: 14, etd: '2026-11-19', transit_days: 32,
        route: '南美东', transport_mode: 'DIRECT', message_text: 'ONE HMM 11-13 晚开 11-19 MD1 YM TRUST 0106W\nPOD: SANTOS\n3675 / 4150'
      });
      quoteEditorLoad().rates.rows[0].sourceSnapshot = null;
      quoteEditorSave();
      renderQuotePage();
    });

    const singleActions = page.locator('.quote-single-editor[data-quote-kind="rates"] .quote-single-sheet-actions');
    assert.equal(await singleActions.count(), 1);
    const singleButtons = singleActions.locator('button');
    assert.equal(await singleButtons.count(), 2);
    const singleBoxes = await singleButtons.evaluateAll(buttons => buttons.map(button => {
      const box = button.getBoundingClientRect();
      return {width: box.width, height: box.height, top: box.top};
    }));
    assert.equal(singleBoxes[0].width, singleBoxes[1].width);
    assert.equal(singleBoxes[0].height, singleBoxes[1].height);
    assert.ok(singleBoxes[0].top < singleBoxes[1].top, 'preview button sits above delete in the vertical sheet');

    const singlePreview = page.locator('.quote-single-sheet-actions .quote-source-preview-button');
    await singlePreview.hover();
    const preview = page.locator('#quote-source-preview');
    await preview.waitFor({state: 'visible'});
    assert.match(await preview.innerText(), /宁波舱位滚动更新群/);
    assert.match(await preview.innerText(), /杜佳仪 Alby/);
    assert.match(await preview.innerText(), /2026-11-10/);
    assert.match(await preview.innerText(), /ONE HMM 11-13 晚开 11-19 MD1 YM TRUST 0106W/);
    assert.equal(await preview.getAttribute('data-pinned'), '0');
    const previewStyle = await preview.evaluate(node => ({
      position: getComputedStyle(node).position,
      background: getComputedStyle(node).backgroundColor,
      width: node.getBoundingClientRect().width,
      columns: getComputedStyle(node.querySelector('.quote-source-preview-grid')).gridTemplateColumns.split(' ').length,
    }));
    assert.equal(previewStyle.position, 'fixed');
    assert.equal(previewStyle.background, 'rgb(255, 255, 255)');
    assert.ok(previewStyle.width <= 380);
    assert.equal(previewStyle.columns, 2);
    await page.screenshot({path: path.join(__dirname, '..', '.work', 'quote-source-preview.png'), fullPage: false});
    await singlePreview.click();
    assert.equal(await preview.getAttribute('data-pinned'), '1');
    await page.mouse.move(80, 80);
    await page.waitForTimeout(260);
    assert.equal(await preview.isVisible(), true, 'clicked preview remains visible away from the row');

    await page.evaluate(() => {
      selectQuoteFixture('rates', {
        id: 'second-source', content_key: 'second-source', source_group: '欧洲价格更新', sender: 'Tester',
        message_time: '2026-11-11T09:00:00+08:00', carrier: 'CMA', pol: 'Ningbo', pod: 'Jeddah',
        valid_from: '2026-11-11', valid_to: '2026-11-20', etd: '2026-11-20', transit_days: 24, route: '红海', transport_mode: 'DIRECT'
      });
      renderQuotePage();
    });
    const horizontal = page.locator('.quote-edit-grid[data-quote-kind="rates"]');
    assert.equal(await horizontal.count(), 1);
    const rowStacks = horizontal.locator('tbody .quote-row-action .quote-row-actions');
    assert.equal(await rowStacks.count(), 2);
    assert.equal(await rowStacks.first().evaluate(node => getComputedStyle(node).opacity), '1', 'row actions stay visible without hover');
    const rowBoxes = await rowStacks.first().locator('button').evaluateAll(buttons => buttons.map(button => {
      const box = button.getBoundingClientRect();
      return {width: box.width, height: box.height, top: box.top};
    }));
    assert.equal(rowBoxes[0].width, rowBoxes[1].width);
    assert.equal(rowBoxes[0].height, rowBoxes[1].height);
    assert.ok(rowBoxes[0].top < rowBoxes[1].top, 'preview button sits above delete in a horizontal row');
    assert.deepEqual(errors, []);
    console.log('PASS: quote source details preview on hover, pin on click, and match delete sizing in both table layouts.');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
