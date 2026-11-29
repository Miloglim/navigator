const {chromium} = require('playwright');
const assert = require('node:assert/strict');

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const BASE = (process.env.NAVIGATOR_TEST_BASE || 'http://127.0.0.1:8795/').replace(/\/?$/, '/');

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:CHROME});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:1000}});
    const errors = [];
    const rateRequests = [];
    const realtimeBodies = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/api/**', route => {
      const url = new URL(route.request().url());
      if (url.pathname === '/api/auth/status') {
        return route.fulfill({json:{ok:true,authenticated:false,setup_required:false,features:{message_board:false}}});
      }
      if (url.pathname === '/api/rates_grouped') {
        rateRequests.push(url.searchParams);
        return route.fulfill({json:{ok:true,total:1,feedback_supported:false,groups:[{
        current:{content_key:'multi-cab-item',carrier:'CMA',pol:'Ningbo',pod:'Santos',cab:{'20GP':1000,'40GP':1500,'40HQ/HC':1800,'40NOR':2500},message_time:'2026-10-30T09:00:00+08:00'},
          history:[]
        }]}});
      }
      if (url.pathname === '/api/company-rates/realtime') {
        realtimeBodies.push(JSON.parse(route.request().postData() || '{}'));
        return route.fulfill({json:{ok:true,data:{task_id:'ctype-single',cached:null}}});
      }
      if (url.pathname === '/api/company-rates/tasks') {
        return route.fulfill({json:{ok:true,data:{status:'complete',query:{container_id:12},results:[]}}});
      }
      return route.fulfill({json:{ok:true,data:{rows:[],groups:[]},rows:[],groups:[]}});
    });

    await page.goto(BASE, {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => typeof syncSalesCtypes === 'function');
    await page.evaluate(() => {
      S.auth={user_id:'ctype-multi',role:'sales',views:['sales']};
      S.role='sales'; applyAccountAccess(); $('auth-modal').hidden=true;
      S.sales.polTags=['Ningbo']; S.sales.podTags=['Santos']; S.sales.carrier='CMA';
      S.sales.queried=true; S.sales.queryId=newSalesQueryId();
      const inputs=Array.from(document.querySelectorAll('.sales-ctype-options input'));
      inputs[0].checked=true; inputs[1].checked=true;
      syncSalesCtypes(inputs[1]);
    });
    assert.equal(await page.evaluate(() => $('sf-ctype').value), '20GP,40HQ/HC,40GP');
    assert.deepEqual(await page.evaluate(() => salesVisibleCtypes()), ['20GP','40HQ/HC','40GP']);
    assert.equal(await page.evaluate(() => salesQueryParams().get('ctype')), '20GP,40HQ/HC,40GP');

    await page.evaluate(() => salesLoad({intentional:true}));
    assert.equal(rateRequests.at(-1).get('ctype'), '20GP,40HQ/HC,40GP');
    const headers=await page.locator('#table-container thead th').allInnerTexts();
    assert(headers.some(text=>text.startsWith('20GP')));
    assert(headers.some(text=>text.startsWith('40HQ/HC')));
    assert(headers.some(text=>text.startsWith('40GP')));
    assert(!headers.some(text=>text.startsWith('40NOR')));

    const selectedCab = await page.evaluate(() => {
      const key='multi-cab-item::ctype:20GP,40HQ/HC,40GP';
      S.sales.byKey={'multi-cab-item':{content_key:'multi-cab-item',carrier:'CMA',pol:'Ningbo',pod:'Santos',cab:{'20GP':1000,'40GP':1500,'40HQ/HC':1800,'40NOR':2500},values:['CMA','Ningbo','Santos','$1000','$1500','$1800','']}};
      const table=document.createElement('table');
      const input=document.createElement('input');
      input.type='checkbox'; input.checked=true; input.dataset.quoteKey=key; input.dataset.quoteSource='local';
      table.append(input); document.body.append(table);
      applyQuoteSelection(input);
      table.remove();
      const selected=S.sales.quoteSelection.get(key);
      return {ctypes:selected.selected_ctypes,cab:quoteEditorCab(selected)};
    });
    assert.deepEqual(selectedCab.ctypes, ['20GP','40HQ/HC','40GP']);
    assert.deepEqual(selectedCab.cab, {'20GP':1000,'40HQ/HC':1800,'40GP':1500});

    await page.evaluate(() => {
      S.sales.realtimeQuery={polTags:['Ningbo'],podTags:['Santos'],carrierTags:['CMA'],carrier:'CMA',container:'40HQ/HC',syncPorts:false};
      renderRealtimeTags('pol'); renderRealtimeTags('pod'); renderRealtimeTags('carrier');
      $('realtime-etd').value='2026-10-31'; $('realtime-weight').value='18000';
      queryRealtimeRates();
    });
    await page.waitForFunction(() => S.sales.companyTasks.realtime?.status==='complete');
    assert.equal(realtimeBodies.length, 1);
    assert.equal(realtimeBodies[0].container_id, 12, 'realtime query keeps its own cabinet while the main filter stays multi-select');
    assert.deepEqual(realtimeBodies[0].pol, ['Ningbo']);
    assert.deepEqual(realtimeBodies[0].pod, ['Santos']);
    assert.deepEqual(errors, []);
    console.log('PASS: multiple cabinet filters flow into rows and quote items, while realtime pricing keeps an independent cabinet');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;});
