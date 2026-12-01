const {chromium}=require('playwright');
const assert=require('assert');

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'networkidle'});
    const colors=await page.evaluate(()=>{
      const host=document.createElement('div');
      host.id='price-color-fixture';
      host.innerHTML=`
        <table class="data-table"><tbody><tr class="qrow"><td class="price" style="color:var(--price-red)">$1000</td><td class="price realtime-ocean-price has-price">$2000</td></tr></tbody></table>
        <span class="cq-price">$3000</span>
        <span class="pd-entry-price">$4000</span>
        <span class="rcard"><span class="price">$5000</span></span>
        <span class="company-rate-price">$6000</span>
        <span class="spot-price spot-priced">USD 7000</span>
        <span class="spot-price spot-ask">待询</span>
        <table class="quote-edit-grid"><tbody><tr><td class="quote-price-cell">$8000</td></tr></tbody></table>
      `;
      document.querySelector('#view-sales').append(host);
      const color=selector=>getComputedStyle(host.querySelector(selector)).color;
      return {
        variable:getComputedStyle(document.documentElement).getPropertyValue('--price-red').trim(),
        group:color('.qrow > td.price'),
        realtime:color('.realtime-ocean-price'),
        inquiry:color('.cq-price'),
        pending:color('.pd-entry-price'),
        routeCard:color('.rcard .price'),
        companySummary:color('.company-rate-price'),
        spot:color('.spot-priced'),
        spotAsk:color('.spot-ask'),
        quote:color('.quote-price-cell'),
      };
    });
    assert.equal(colors.variable,'#ff4800');
    for(const key of ['group','realtime','inquiry','pending','routeCard','companySummary','spot','quote']) {
      assert.equal(colors[key],'rgb(255, 72, 0)',`${key} price uses the unified red: ${JSON.stringify(colors)}`);
    }
    assert.notEqual(colors.spotAsk,'rgb(255, 72, 0)','non-price ask status keeps its muted state color');
    assert.deepEqual(errors,[]);
    console.log('PASS: sales, inquiry, realtime, quote, pending and update prices share the inquiry red.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
