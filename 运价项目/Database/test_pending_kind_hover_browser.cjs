const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 900}});
    await page.route('**/api/**', route => route.fulfill({json: {ok: true, data: {rows: []}}}));
    await page.goto('http://127.0.0.1:8795/', {waitUntil: 'networkidle'});
    await page.evaluate(async () => {
      S.auth = {user_id: 'kind-hover-fixture', role: 'admin', views: ['sales', 'ops', 'config', 'account', 'monitor']};
      S.role = 'ops';
      $('auth-modal').hidden = true;
      await switchRole('ops');
      document.querySelectorAll('.view').forEach(view => view.classList.remove('active'));
      $('view-ops').classList.add('active');
      $('view-ops').hidden = false;
      document.querySelectorAll('#view-ops .ops-panel').forEach(panel => panel.classList.remove('active'));
      $('panel-pending').classList.add('active');
    });
    const all = page.locator('#pd-kind-tabs button[data-k=""]');
    const rates = page.locator('#pd-kind-tabs button[data-k="rates"]');
    const before = await rates.evaluate(button => getComputedStyle(button).backgroundColor);
    const active = await all.evaluate(button => getComputedStyle(button).backgroundColor);
    await rates.hover();
    await page.waitForFunction(() => getComputedStyle(document.querySelector('#pd-kind-tabs button[data-k="rates"]')).backgroundColor !== 'rgba(0, 0, 0, 0)');
    const hovered = await rates.evaluate(button => getComputedStyle(button).backgroundColor);
    const hoverColor = await rates.evaluate(button => getComputedStyle(button).color);
    assert.notEqual(hovered, before, 'inactive pending type must highlight on hover');
    assert.notEqual(hovered, active, 'hover must remain distinct from the selected type');
    assert.notEqual(hoverColor, 'rgb(255, 255, 255)', 'hover must not impersonate the selected white text');
    const entriesView = page.locator('#pd-view-tabs button[data-view="entries"]');
    const viewBefore = await entriesView.evaluate(button => getComputedStyle(button).backgroundColor);
    await entriesView.hover();
    await page.waitForFunction(() => getComputedStyle(document.querySelector('#pd-view-tabs button[data-view="entries"]')).backgroundColor !== 'rgba(0, 0, 0, 0)');
    const viewHovered = await entriesView.evaluate(button => getComputedStyle(button).backgroundColor);
    assert.notEqual(viewHovered, viewBefore, 'item/source-group switch must highlight on hover');
    fs.mkdirSync('ops/reports/pending-kind-hover-20261027', {recursive: true});
    await page.locator('#pd-kind-tabs').screenshot({path: 'ops/reports/pending-kind-hover-20261027/kind-tabs.png'});
    await page.locator('#panel-pending .pd-mode-row').first().screenshot({path: 'ops/reports/pending-kind-hover-20261027/pending-switches.png'});
    console.log('PASS: pending rate/space tabs expose distinct hover and active states.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
