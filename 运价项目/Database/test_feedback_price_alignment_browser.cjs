const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    fs.mkdirSync('.work', {recursive:true});
    const page = await browser.newPage({viewport:{width:1280, height:800}});
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route('http://127.0.0.1:8795/', route => route.fulfill({contentType:'text/html', body:fs.readFileSync('web/index.html','utf8')}));
    await page.route('**/api/**', route => {
      const path = new URL(route.request().url()).pathname;
      if (path === '/api/auth/status') return route.fulfill({json:{ok:true,authenticated:true,auth_mode:'center',setup_required:false,features:{},user:{user_id:'alignment-test',role:'sales',views:['sales'],name:'alignment-test'}}});
      return route.fulfill({json:{ok:true,data:{rows:[],groups:[],total:0}}});
    });
    await page.goto('http://127.0.0.1:8795/', {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => typeof foldCabCell === 'function');

    for (const width of [1280, 390]) {
      const layout = await page.evaluate(width => {
        document.querySelectorAll('#feedback-price-alignment-fixture').forEach(node => node.remove());
        const salesView = document.getElementById('view-sales');
        salesView.hidden = false; salesView.classList.add('active'); salesView.style.display = 'block';
        const host = document.createElement('div');
        host.id = 'feedback-price-alignment-fixture';
        host.style.cssText = `width:${width - 40}px;background:#fff;padding:20px`;
        host.innerHTML = '<style>#feedback-price-alignment-fixture .qrow>td.price{text-align:center}</style><table class="data-table sales-rate-table sales-source-rate-table"><colgroup><col style="width:50%"><col style="width:50%"></colgroup><tbody><tr class="qrow"><td class="price"><span id="normal-price">$7100</span></td><td class="price" id="feedback-price-cell"></td></tr></tbody></table>';
        salesView.appendChild(host);
        const row = {entry_id:'frt_alignment', cab:{'40HQ/HC':7000}, cab_entry_id:{'40HQ/HC':'frt_alignment'},
          feedback_by_entry:{frt_alignment:[{id:'fbc_alignment',field:'price_usd',old_value:'7000',suggested_value:'7600'}]}};
        const cell = host.querySelector('#feedback-price-cell');
        const wrapper = document.createElement('div');
        wrapper.innerHTML = foldCabCell(row, '40HQ/HC');
        cell.innerHTML = wrapper.innerHTML;
        const html = cell.innerHTML;
        if (!cell.querySelector('.feedback-price') || !cell.querySelector('.feedback-old') || !cell.querySelector('.feedback-new')) return {html};
        const rect = node => node.getBoundingClientRect();
        const cellRect = rect(cell), blockRect = rect(cell.querySelector('.feedback-price'));
        const normalCellRect = rect(host.querySelector('#normal-price').closest('td'));
        const normalRect = rect(host.querySelector('#normal-price'));
        const oldRect = rect(cell.querySelector('.feedback-old')), newRect = rect(cell.querySelector('.feedback-new'));
        return {
          cellCenterX:(cellRect.left + cellRect.right) / 2,
          blockCenterX:(blockRect.left + blockRect.right) / 2,
          normalCellCenterX:(normalCellRect.left + normalCellRect.right) / 2,
          normalCenterX:(normalRect.left + normalRect.right) / 2,
          oldCenterX:(oldRect.left + oldRect.right) / 2,
          newCenterX:(newRect.left + newRect.right) / 2,
          cellCenterY:(cellRect.top + cellRect.bottom) / 2,
          blockCenterY:(blockRect.top + blockRect.bottom) / 2,
          stacked:oldRect.bottom <= newRect.top + 1,
        };
      }, width);

      assert(!layout.html, `${width}px: revised price markup missing: ${layout.html || ''}`);
      assert.ok(Math.abs(layout.normalCenterX - layout.normalCellCenterX) <= 1, `${width}px: normal price must center in its column`);
      assert.ok(Math.abs(layout.blockCenterX - layout.cellCenterX) <= 1, `${width}px: revised price block must center in its column`);
      assert.ok(Math.abs(layout.oldCenterX - layout.cellCenterX) <= 1, `${width}px: struck old price must center in its column`);
      assert.ok(Math.abs(layout.newCenterX - layout.cellCenterX) <= 1, `${width}px: revised current price must center in its column`);
      assert.ok(Math.abs(layout.blockCenterY - layout.cellCenterY) <= 1, `${width}px: revised price must vertically center with the row`);
      assert(layout.stacked, `${width}px: old and revised prices must remain two stacked lines`);
      await page.locator('#feedback-price-alignment-fixture').screenshot({path:`.work/feedback-price-alignment-${width}.png`});
    }

    console.log('PASS: revised prices align with the price column on desktop and mobile.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
