const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');

const html = fs.readFileSync('web/index.html','utf8');
const BASE = 'http://127.0.0.1:8795/';

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    if(process.env.NAVIGATOR_LIVE_HTML!=='1')await page.route(BASE,route=>route.fulfill({contentType:'text/html',body:html}));
    await page.route('**/api/**',route=>route.fulfill({json:{ok:true,data:{rows:[],groups:[]},rows:[],groups:[]}}));
    await page.goto(BASE,{waitUntil:'domcontentloaded'});
    await page.waitForFunction(()=>typeof detailRow==='function'&&typeof salesFlatDetailHtml==='function');
    const result=await page.evaluate(()=>{
      S.features={dev_source_files:false};
      S.auth={user_id:'transfer-terms-fixture',role:'sales',views:['sales']};
      S.sales.tab='rates';
      $('auth-modal').hidden=true;
      document.querySelectorAll('.view').forEach(view=>view.classList.remove('active'));
      $('view-sales').classList.add('active'); $('view-sales').hidden=false;
      const rate={entry_id:'rate-terms',carrier:'MSK',pol:'Shanghai',pod:'Jeddah',free_days:21,etd:'2026-11-06',transit_days:32,route:'MEDITERRANEAN',service_name:'SEAS2',destination_terminal:'Jeddah Gateway',validity_raw:'11.1-11.30',dead_freight:300,dead_freight_currency:'CNY',message_text:'rate source'};
      const space={entry_id:'space-terms',carrier:'CMA',pol:'Ningbo',pod:'Santos',etd:'2026-11-08',eta:'2026-12-02',route:'ECSA',transportMode:'直达',transit_days:30,validity_raw:'11.1-11.30',message_text:'space source'};
      const host=document.createElement('div');host.id='transfer-terms-fixture';document.getElementById('view-sales').appendChild(host);
      host.innerHTML='<table><tbody>'+detailRow(rate,0,false,'0-c')+salesFlatDetailHtml(space,'space-detail')+'</tbody></table>';
      const cards=Array.from(host.querySelectorAll('.sales-detail-terms-card'));
      const terms=cards.map(card=>Array.from(card.querySelectorAll('dt')).map(dt=>dt.textContent.trim()));
      return {terms,
        rateClass:host.querySelector('.sales-local-rate-detail')?.className,
        spaceClass:host.querySelector('.sales-local-space-detail')?.className,
        rateText:cards[0]?.innerText,
        spaceText:cards[1]?.innerText};
    });
    assert.deepEqual(result.terms,[['FT','ETD','TT','ROUTE'],['ETD','ETA','ROUTE','TT']]);
    assert.ok(result.rateClass.includes('sales-local-rate-detail'));
    assert.ok(result.spaceClass.includes('sales-local-rate-detail'));
    for(const text of [result.rateText,result.spaceText]){
      for(const forbidden of ['起运港','目的港','船司','有效期']) assert.ok(!text.includes(forbidden),`${forbidden} must stay outside the detail terms`);
    }
    assert.deepEqual(errors,[]);
    if(process.env.NAVIGATOR_SCREENSHOT)await page.locator('#transfer-terms-fixture').screenshot({path:process.env.NAVIGATOR_SCREENSHOT});
    console.log('PASS: rate and space detail terms show only selected transfer fields with one shared layout.');
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
