const assert = require('node:assert/strict');
const {chromium} = require('playwright');

const USER = {user_id:'chart-switch-user', name:'chart-user', display_name:'Charts', role:'admin', views:['sales','ops','config','account','monitor'], must_change_password:false};
const MASTER = {
  ports:[{n:'Ningbo',c:'宁波',e:'Ningbo',k:'both',a:[]},{n:'Santos',c:'桑托斯',e:'Santos',k:'pod',a:[]}],
  portGroups:[], portGroupIndex:{}, carriers:[], carrierFreq:[], senders:[], senderFreq:[], routes:[{n:'ECSA',g:'南美东',a:[]}],
};

function data() {
  const history = {
    '20GP':[{at:'2026-10-10 09:00:00',price:4200,currency:'USD'},{at:'2026-10-31 09:00:00',price:3900,currency:'USD',is_current:true}],
    '40HQ/HC':[{at:'2026-10-10 09:00:00',price:4900,currency:'USD'},{at:'2026-10-31 09:00:00',price:4800,currency:'USD',is_current:true}],
  };
  const row = (carrier, twenty, forty, changes=[]) => ({pol:'Ningbo',pod:'Santos',route:'ECSA',carrier,updated_at:'2026-10-31 10:00:00',valid_from:'2026-10-01',valid_to:'2026-11-20',etd:'',event_type:'price_down',changes,expiring_days:30,
    cabs:{'20GP':{price:twenty,currency:'USD'},'40HQ/HC':{price:forty,currency:'USD'}},price_history:history,entry_ids:[carrier],matches:['Ningbo → Santos · ECSA']});
  const inquiry={
    queried_at:'2026-11-10 10:00:00',
    lowest_by_container:{
      '20GP':{container_type:'20GP',price:3114,currency:'USD',carrier:'HPL',queried_at:'2026-11-10 10:00:00'},
      '40HQ/HC':{container_type:'40HQ/HC',price:3307,currency:'USD',carrier:'YML',queried_at:'2026-11-10 10:00:00'},
    },
    prices:[
      {container_type:'20GP',price:3200,currency:'USD',carrier:'HPL',queried_at:'2026-10-30 10:00:00'},
      {container_type:'20GP',price:3114,currency:'USD',carrier:'HPL',queried_at:'2026-11-10 10:00:00'},
      {container_type:'40HQ/HC',price:3250,currency:'USD',carrier:'YML',queried_at:'2026-10-30 10:00:00'},
      {container_type:'40HQ/HC',price:3307,currency:'USD',carrier:'YML',queried_at:'2026-11-10 10:00:00'},
    ],
  };
  return {rows:[row('MSC',3900,4800,[{container_type:'20GP',before:4000,after:3900,direction:'down',currency:'USD'}]),row('COSCO',4100,4650,[{container_type:'40HQ/HC',before:4600,after:4650,direction:'up',currency:'USD'}])],total:2,unread:0,watches:[{watch_id:'watch-lane',kind:'lane',pol:'Ningbo',pod:'Santos',route:'ECSA',label:'Ningbo → Santos · ECSA',created_at:'2026-10-31 09:00:00',inquiry}],suggestions:[],window_days:7,last_viewed_at:'',expiring_days:7};
}

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:1000}});
    let updateRequests = 0;
    await page.route('**/api/**', route => {
      const request=route.request(), path=new URL(request.url()).pathname;
      if (path==='/api/auth/status') return route.fulfill({json:{ok:true,authenticated:true,user:USER,features:{}}});
      if (path==='/api/bootstrap') return route.fulfill({json:{ok:true,options:{},operators:[],chatGroups:[],stats:{latestMessage:''}}});
      if (path==='/api/account/profile') return route.fulfill({json:{ok:true,data:{display_name:'Charts',preferences:{routes:[],groups:[],start_tab:'rates'},options:{avatar_ids:[]}}}});
      if (path==='/api/master') return route.fulfill({json:{ok:true,...MASTER}});
      if (path==='/api/sales/port-habits') return route.fulfill({json:{ok:true,data:{window_days:30,half_life_days:7,pol:[],pod:[],carrier:[]}}});
      if (path==='/api/sales/route-updates') {updateRequests += 1; return route.fulfill({json:{ok:true,data:data()}});}
      return route.fulfill({json:{ok:true,data:{}}});
    });
    await page.goto('http://127.0.0.1:8795/', {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => document.querySelector('#cat-tabs [data-tab="updates"]'));
    await page.click('#cat-tabs [data-tab="updates"]');
    await page.waitForSelector('.ru-analysis');
    const summaryTrend = await page.locator('.ru-route-summary-table').innerText();
    assert.match(summaryTrend, /USD 4,000\s*→\s*USD 3,900/);
    assert.match(summaryTrend, /USD 3,200\s*→\s*USD 3,114/);
    assert.match(summaryTrend, /USD 3,250\s*→\s*USD 3,307/);
    assert.match(summaryTrend, /USD 4,650/);
    assert.equal(await page.locator('.ru-card-changes').count(), 0, 'route summary has no separate change annotation');
    assert.equal(await page.locator('.ru-change-panel').count(), 0, 'route table has no separate change annotation');
    assert.ok(await page.locator('.ru-price-trend.is-down').count() >= 1, 'expanded price cell marks a decrease');
    assert.ok(await page.locator('.ru-price-trend.is-up').count() >= 1, 'expanded price cell marks an increase');
    await page.locator('.ru-analysis > summary').click();
    assert.equal(await page.locator('.ru-analysis').getAttribute('open'), '');
    assert.match(await page.locator('.ru-chart-line').innerText(), /20GP/);
    await page.locator('[data-ru-action="chart-container"][data-container="40HQ/HC"]').click();
    await page.waitForFunction(() => document.querySelector('.ru-chart-line')?.innerText.includes('40HQ/HC'));
    assert.equal(await page.locator('.ru-analysis').getAttribute('open'), '', 'switching container keeps analysis expanded');
    assert.equal(updateRequests, 1, 'switching container updates the chart locally without refetching route data');
    console.log('PASS: container switch replaces only the trend chart and keeps the analysis section open.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode=1;});
