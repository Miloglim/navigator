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
      if (pathname === '/') {
        await route.fulfill({status: 200, contentType: 'text/html; charset=utf-8', body: html});
        return;
      }
      if (pathname.endsWith('.css')) {
        await route.fulfill({status: 200, contentType: 'text/css', body: ''});
        return;
      }
      if (pathname === '/api/auth/status') {
        await route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, authenticated: false})});
        return;
      }
      await route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, rows: [], items: [], total: 0, data: {}})});
    });

    await page.goto('http://app.local/', {waitUntil: 'domcontentloaded'});
    await page.waitForFunction(() => typeof pdEditRow === 'function' && typeof pdApplySyncResult === 'function');

    const result = await page.evaluate(() => {
      const payload = {
        '消息ID': 'workflow-fixture', '来源群': 'fixture', '发送人': 'tester',
        '起运港': 'Shanghai', '目的港': 'Mundra', '船司': 'OOCL',
        '航线': 'India', '有效期起': '2026-11-01', '有效期止': '2026-11-10',
        '海运费USD': '1200', '消息原文': 'Shanghai Mundra 1200'
      };
      const row20 = {id: 201, kind: 'rates', check_status: 'passed', review_status: 'awaiting', errors: [], resolved: {}, payload: {...payload, '柜型': '20GP'}};
      const row40 = {id: 202, kind: 'rates', check_status: 'passed', review_status: 'awaiting', errors: [], resolved: {}, payload: {...payload, '柜型': '40HQ/HC'}};
      row20._gkey = row40._gkey = 'workflow-group';
      PD.view = 'source';
      PD.kind = '';
      PD.byid = {201: row20, 202: row40};
      PD.groups = {'workflow-group': [row20, row40]};
      PD.open = {};
      PD.snap = {201: JSON.parse(JSON.stringify(row20.payload))};
      PD.pinnedMerge = {};
      if (!$('pd-cards')) document.body.insertAdjacentHTML('beforeend', '<div id="pd-cards"></div>');
      const cards = $('pd-cards');
      cards.innerHTML = pdGroupCardHtml(PD.groups['workflow-group']);
      pdBindGroup();

      pdEditRow(201);
      row20.payload['起运港'] = 'Qingdao';
      row20.resolved['起运港'] = 'Qingdao';
      pdRefreshRowDisplay(row20);

      const afterSave = {
        summaryRows: cards.querySelectorAll('tr[data-rate-ids]').length,
        summaryText: cards.querySelector('tr[data-rate-ids]').textContent,
        editorStillOpen: $('pd-gedit-201').style.display !== 'none',
        pinned: Object.keys(PD.pinnedMerge).length
      };

      pdSyncClearConfirmWindow();
      pdSyncSkipConfirmChange({checked: true});
      const confirmationSuppressed = pdSyncConfirmActive() && pdSyncConfirm({field: '起运港', old: 'Shanghai', new: 'Qingdao'}, [202]);

      row40.payload['起运港'] = 'Qingdao';
      row40.resolved['起运港'] = 'Qingdao';
      pdApplySyncResult(201, {field: '起运港', old: 'Shanghai', new: 'Qingdao'}, {
        ok: true,
        synced_rows: [{id: 202, check_status: 'passed', errors: [], resolved: {'起运港': 'Qingdao'}, action: 'update', target_key: ''}]
      });

      const afterSync = {
        summaryRows: cards.querySelectorAll('tr[data-rate-ids]').length,
        summaryText: cards.querySelector('tr[data-rate-ids]').textContent,
        editorStillOpen: $('pd-gedit-201').style.display !== 'none',
        pinned: Object.keys(PD.pinnedMerge).length,
        row202Origin: row40.payload['起运港']
      };
      pdSyncClearConfirmWindow();
      return {afterSave, afterSync, confirmationSuppressed};
    });

    assert.equal(result.afterSave.summaryRows, 1, 'editing one identity field keeps the original merged quote row');
    assert.match(result.afterSave.summaryText, /Qingdao/);
    assert.equal(result.afterSave.editorStillOpen, true, 'auto-save keeps the edit card open');
    assert.equal(result.afterSave.pinned, 1, 'the open quote row remains pinned during editing');
    assert.equal(result.confirmationSuppressed, true, 'ten-minute sync suppression bypasses the confirmation');
    assert.equal(result.afterSync.summaryRows, 1, 'successful sync re-merges under the new identity in place');
    assert.match(result.afterSync.summaryText, /Qingdao/);
    assert.equal(result.afterSync.editorStillOpen, true, 'successful sync keeps the same edit card visible');
    assert.equal(result.afterSync.pinned, 1, 'reopened editor pins the newly merged quote row');
    assert.equal(result.afterSync.row202Origin, 'Qingdao');
    assert.deepEqual(errors, []);
    console.log('PASS: pending edit and sync preserve the quote group, editor, and ten-minute confirmation window.');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
