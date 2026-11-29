const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');

const html = fs.readFileSync('web/index.html', 'utf8');
const BASE = 'http://127.0.0.1:8795/';

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route(BASE, route => route.fulfill({contentType:'text/html', body:html}));
    await page.route('**/api/**', route => route.fulfill({json:{ok:true,data:{rows:[],groups:[]},rows:[],groups:[]}}));
    await page.goto(BASE, {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => typeof pdCardHtml === 'function' && typeof collectCardFields === 'function');

    const result = await page.evaluate(() => {
      S.features = {dev_source_files:false};
      const payload = {
        '起运港':'Shanghai','目的港':'Jeddah','船司':'MSK','柜型':'40HQ/HC',
        '海运费USD':'1800','币种':'USD','有效期起':'2026-11-01','有效期止':'2026-11-30',
        '船期ETD':'2026-11-06','亏舱费':'300','亏舱费币种':'CNY','消息原文':'亏舱费CNY300/柜',
        '价格USD':'100','舱位类型':'现舱','有效期船期':'11月','来源群':'测试群','发送人':'测试'
      };
      const host = document.createElement('div');
      host.id = 'dead-freight-fixture';
      document.body.appendChild(host);
      const rows = [1,2].map(id => ({id,kind:id===1?'rates':'space',payload:{...payload},resolved:{},errors:[],
        action:'new',target_key:'',check_status:'passed',review_status:'awaiting',created_at:'2026-10-30 11:00'}));
      PD.byid = Object.fromEntries(rows.map(row => [row.id,row]));
      host.innerHTML = rows.map(row => pdCardHtml(row)).join('');
      const collected = rows.map(row => collectCardFields(row.id));
      return {
        collected,
        labels: host.innerText,
        options: Array.from(host.querySelector('[data-key="亏舱费币种"]').options).map(option => option.value),
        display: deadFreightText(300,'CNY'),
        legacyDisplay: deadFreightText('USD 100'),
        emptyDisplay: deadFreightText('', 'USD')
      };
    });

    assert.deepEqual(result.collected.map(item => item['亏舱费币种']), ['CNY','CNY']);
    assert.deepEqual(result.collected.map(item => item['亏舱费']), ['300','300']);
    assert.deepEqual(result.options, ['','USD','CNY','EUR','HKD','GBP','JPY']);
    assert.ok(result.labels.includes('亏舱费金额'));
    assert.ok(result.labels.includes('亏舱费币种'));
    assert.equal(result.display, 'CNY 300');
    assert.equal(result.legacyDisplay, 'USD 100');
    assert.equal(result.emptyDisplay, '—');
    if (process.env.NAVIGATOR_SCREENSHOT) await page.locator('#dead-freight-fixture').screenshot({path:process.env.NAVIGATOR_SCREENSHOT});
    assert.deepEqual(errors, []);
    console.log('PASS: pending rate and space dead freight carry an explicit selectable currency.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode=1;});
