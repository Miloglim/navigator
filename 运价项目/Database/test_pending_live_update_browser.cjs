const assert = require('node:assert/strict');
const {chromium} = require('playwright');

const BASE = 'http://127.0.0.1:8795/';
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: CHROME});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.goto(BASE, {waitUntil: 'domcontentloaded'});
    await page.waitForFunction(() => typeof pdRefreshRowDisplay === 'function' && typeof pdRateSummaryRowHtml === 'function');

    const result = await page.evaluate(() => {
      if (!$('pd-cards')) document.body.insertAdjacentHTML('beforeend', '<div id="pd-cards"></div>');
      PD.view = 'source';
      const base = {
        kind: 'rates', check_status: 'passed', review_status: 'awaiting', errors: [],
        payload: {
          '消息ID': 'live-update', '起运港': 'Shanghai', '目的港': 'Mundra', '船司': 'OOCL',
          '海运费USD': '3825', '有效期起': '2026-10-30', '有效期止': '2026-11-08',
          '来源群': 'fixture', '目免': '',
        },
      };
      const row20 = {...base, id: 201, payload: {...base.payload, '柜型': '20GP'}};
      const row40 = {...base, id: 202, payload: {...base.payload, '柜型': '40NOR'}};
      PD.groups = {group: [row20, row40]};
      PD.byid = {201: row20, 202: row40};
      const rateRow = Object.values(pdRatesByRow(PD.groups.group))[0];
      $('pd-cards').innerHTML = '<section class="pd-group" data-gkey="group"><div class="pd-table-scroll"><table class="pd-gtable pd-rate-table"><tbody>'
        + pdRateSummaryRowHtml(rateRow) + '</tbody></table></div>'
        + '<span data-h="pass"></span><span data-h="fail"></span><button data-h="approve"></button></section>';
      // 摘要行：起运→目的 / 船司 / 五个柜型 / 有效期 / ETD / 目免 / 航线 / 操作
      const ftBefore = $('pd-cards').querySelector('tr[data-rate-ids]').children[9].textContent;
      row40.payload['目免'] = '14';
      pdRefreshRowDisplay(row40);
      let summary = $('pd-cards').querySelector('tr[data-rate-ids]');
      pdScheduleBulkCount = () => {};
      pdApplyApprovedRow(202);
      summary = $('pd-cards').querySelector('tr[data-rate-ids]');
      return {
        ftBefore,
        ftAfter: summary.children[9].textContent,
        cabStillPresent: Boolean(summary.querySelector('#pd-cab-202')),
        passText: $('pd-cards').querySelector('[data-h="pass"]').textContent,
        approvedText: summary.children[11].textContent,
      };
    });

    assert.equal(result.ftBefore, '—');
    assert.equal(result.ftAfter, '14天', 'editing a container free time refreshes the visible rate summary immediately');
    assert.equal(result.cabStillPresent, true, 'summary refresh must not remove the edited container cell');
    assert.equal(result.passText, '通过 2');
    assert.match(result.approvedText, /已放/, 'approval is reflected locally before the background list refresh');
    assert.deepEqual(errors, []);
    console.log('PASS: pending rate summary updates free time in place without a full page reload.');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
