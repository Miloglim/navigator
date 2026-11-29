const {chromium} = require('playwright');
const assert = require('node:assert/strict');

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const BASE = (process.env.NAVIGATOR_TEST_BASE || 'http://127.0.0.1:8795/').replace(/\/?$/, '/');

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:CHROME});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:1000}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/api/**', route => {
      const pathname = new URL(route.request().url()).pathname;
      if (pathname === '/api/auth/status') {
        return route.fulfill({json:{ok:true,authenticated:false,setup_required:false,features:{message_board:false}}});
      }
      return route.fulfill({json:{ok:true,data:{rows:[],groups:[]},rows:[],groups:[]}});
    });
    await page.goto(BASE, {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => typeof renderQuotePage === 'function');
    await page.evaluate(() => {
      S.auth={user_id:'quote-column-hover',role:'sales',views:['sales']};S.features={mail_composer:true};
      S.role='sales';
      applyAccountAccess();
      $('auth-modal').hidden=true;
      setCatTab(document.querySelector('#cat-tabs [data-tab="quote"]'));
      const select=(item)=>{const kind='rates',key=String(item.id);S.sales.quoteSelection.set(key,item);quoteEditorSelect(kind,item,true);};
      select({id:'hover-one',carrier:'PIL',pol:'Qingdao',pod:'Santos',cab:{'20GP':5100,'40HQ/HC':5300}});
      select({id:'hover-two',carrier:'CMA',pol:'Ningbo',pod:'Haifa',cab:{'20GP':5200,'40HQ/HC':5400}});
      renderQuotePage();
    });
    const table = page.locator('.quote-edit-grid[data-quote-kind="rates"]');
    await table.waitFor({state:'visible'});
    const carrierCell=table.locator('tbody td[data-quote-col-id="c0"]').first();
    await carrierCell.hover();
    await page.waitForFunction(() => document.querySelector('.quote-edit-grid[data-quote-kind="rates"] .quote-field-row th[data-quote-col-id="c0"]')?.classList.contains('quote-column-hover'));
    const carrierHeader=table.locator('.quote-field-row th[data-quote-col-id="c0"]');
    const visible=await carrierHeader.locator('.quote-col-tools').evaluate(node=>({opacity:getComputedStyle(node).opacity,pointer:getComputedStyle(node).pointerEvents}));
    assert.equal(visible.opacity, '1');
    assert.equal(visible.pointer, 'auto');
    assert.equal(await table.locator('.quote-field-row th.quote-column-hover').count(), 1);

    const podCell=table.locator('tbody td[data-quote-col-id="c1"]').first();
    await podCell.hover();
    await page.waitForFunction(() => document.querySelector('.quote-edit-grid[data-quote-kind="rates"] .quote-field-row th[data-quote-col-id="c1"]')?.classList.contains('quote-column-hover'));
    assert.equal(await carrierHeader.evaluate(node=>node.classList.contains('quote-column-hover')), false);
    assert.equal(await table.locator('.quote-field-row th[data-quote-col-id="c1"].quote-column-hover').count(), 1);

    await page.locator('.quote-mail-toolbar').hover();
    await page.waitForFunction(() => document.querySelectorAll('.quote-edit-grid[data-quote-kind="rates"] .quote-field-row th.quote-column-hover').length === 0);
    assert.deepEqual(errors, []);
    console.log('PASS: hovering any quote cell activates only that column header tools');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;});
