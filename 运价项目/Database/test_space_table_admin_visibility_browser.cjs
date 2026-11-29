const assert = require('node:assert/strict');
const fs = require('node:fs');
const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' });
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/api/**', route => route.fulfill({ json: { ok: true, rows: [], groups: [] } }));
    await page.route('http://127.0.0.1:8795/', route => route.fulfill({
      contentType: 'text/html',
      body: fs.readFileSync('web/index.html', 'utf8'),
    }));
    await page.goto('http://127.0.0.1:8795/', { waitUntil: 'domcontentloaded' });

    const visibility = await page.evaluate(() => {
      const roles = {
        sales: { role: 'sales', views: ['sales', 'account'] },
        operator: { role: 'operator', views: ['sales', 'ops', 'account'] },
        admin: { role: 'admin', views: ['sales', 'ops', 'config', 'account', 'monitor'] },
        superadmin: { role: 'superadmin', views: ['sales', 'ops', 'config', 'account', 'monitor'] },
      };
      const result = {};
      for (const [name, user] of Object.entries(roles)) {
        S.auth = { user_id: 'space-tab-' + name, display_name: name, ...user };
        S.role = 'sales';
        applyAccountAccess();
        const button = document.querySelector('#cat-tabs [data-tab="space"]');
        result[name] = { hidden: button.hidden, allowed: canOpenSalesTab('space') };
      }
      return result;
    });

    assert.deepEqual(visibility.sales, { hidden: true, allowed: false });
    assert.deepEqual(visibility.operator, { hidden: true, allowed: false });
    assert.deepEqual(visibility.admin, { hidden: false, allowed: true });
    assert.deepEqual(visibility.superadmin, { hidden: false, allowed: true });

    const downgraded = await page.evaluate(() => {
      S.auth = { user_id: 'space-tab-downgrade', role: 'admin', views: ['sales', 'ops', 'config', 'account', 'monitor'] };
      S.role = 'sales';
      applyAccountAccess();
      document.querySelectorAll('#cat-tabs button').forEach(button => button.classList.toggle('active', button.dataset.tab === 'space'));
      S.sales.tab = 'space';
      S.auth = { user_id: 'space-tab-downgrade', role: 'sales', views: ['sales', 'account'] };
      applyAccountAccess();
      return {
        spaceHidden: document.querySelector('#cat-tabs [data-tab="space"]').hidden,
        ratesActive: document.querySelector('#cat-tabs [data-tab="rates"]').classList.contains('active'),
        tab: S.sales.tab,
      };
    });
    assert.deepEqual(downgraded, { spaceHidden: true, ratesActive: true, tab: 'rates' });

    const routes = await page.evaluate(async () => {
      const calls = [];
      const originalFetch = window.fetch;
      window.fetch = async url => {
        calls.push(String(url));
        return { json: async () => ({ ok: true }) };
      };
      try {
        const params = new URLSearchParams({ status: '当前有效' });
        S.features = { space_table_admin_route: false };
        await fetchSpaceTable(params);
        S.features = { space_table_admin_route: true };
        await fetchSpaceTable(params);
      } finally {
        window.fetch = originalFetch;
      }
      return calls;
    });
    assert.match(routes[0], /^\/api\/space\?/);
    assert.match(routes[1], /^\/api\/space_table\?/);

    const groups = await page.evaluate(() => {
      S.sales.tab = 'space';
      S.sales.page = 1;
      applySpaceResponse({
        ok: true,
        pagination_unit: 'groups',
        total: 3,
        total_groups: 2,
        record_total: 3,
        groups: [
          { key: '上海拉美群', name: '上海拉美群', region: '华东', total: 2, latest: '2026-11-11T15:20:00+08:00', rows: [
            { content_key: 'g1-a', source_group: '上海拉美群', pol: 'Ningbo', pod: 'Santos', carrier: 'MSC', container_type: '40HQ/HC', price_usd: 1800, status: '当前有效' },
            { content_key: 'g1-b', source_group: '上海拉美群', pol: 'Shanghai', pod: 'Santos', carrier: 'CMA', container_type: '20GP', price_usd: 1200, status: '当前有效' },
          ] },
          { key: '深圳红海群', name: '深圳红海群', region: '华南', total: 1, latest: '2026-11-11T14:30:00+08:00', rows: [
            { content_key: 'g2-a', source_group: '深圳红海群', pol: 'Shekou', pod: 'Jeddah', carrier: 'COSCO', container_type: '40NOR', price_usd: 2200, status: '当前有效' },
          ] },
        ],
      });
      renderSalesTable();
      renderPager();
      return {
        sections: document.querySelectorAll('#table-container .sales-space-source-group').length,
        titles: Array.from(document.querySelectorAll('#table-container .sales-space-source-title strong')).map(node => node.textContent),
        rowCounts: Array.from(document.querySelectorAll('#table-container .sales-space-source-group tbody')).map(node => node.querySelectorAll('tr.sales-space-result-row').length),
        pager: document.querySelector('#pager .info').textContent,
      };
    });
    assert.deepEqual(groups.titles, ['上海拉美群', '深圳红海群']);
    assert.equal(groups.sections, 2);
    assert.deepEqual(groups.rowCounts, [2, 1]);
    assert.match(groups.pager, /3 条 · 2 个来源群/);
    const collapsePolicy = await page.evaluate(() => {
      S.sales.spaceGroups[0].total = 50;
      S.sales.spaceGroups[1].total = 1;
      renderSalesTable();
      return Array.from(document.querySelectorAll('#table-container .sales-space-source-group')).map(node => node.open);
    });
    assert.deepEqual(collapsePolicy, [false, true]);
    await page.evaluate(() => {
      S.auth = { user_id: 'space-table-visual', role: 'admin', views: ['sales', 'ops', 'config', 'account', 'monitor'] };
      S.role = 'sales';
      applyAccountAccess();
      $('auth-modal').hidden = true;
      document.querySelectorAll('#cat-tabs button').forEach(button => button.classList.toggle('active', button.dataset.tab === 'space'));
      $('table-title').innerHTML = salesTableTitleHTML('space');
      $('sales-source-space').hidden = true;
      $('company-rate-results').hidden = true;
    });
    fs.mkdirSync('.work', { recursive: true });
    await page.locator('#sales-table-wrap').screenshot({ path: '.work/space-table-groups-desktop.png' });
    await page.setViewportSize({ width: 390, height: 844 });
    const mobile = await page.locator('#table-container').evaluate(host => ({
      pageWidth: document.documentElement.scrollWidth,
      sections: host.querySelectorAll('.sales-space-source-group').length,
      tableOverflow: Array.from(host.querySelectorAll('.sales-space-source-table')).map(node => node.scrollWidth - node.clientWidth),
    }));
    assert.equal(mobile.pageWidth, 390);
    assert.equal(mobile.sections, 2);
    assert(mobile.tableOverflow.every(value => value >= 0));
    await page.locator('#sales-table-wrap').screenshot({ path: '.work/space-table-groups-mobile.png' });
    assert.deepEqual(errors, []);
    console.log('PASS: standalone space table is visible and reachable only for admin roles.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
