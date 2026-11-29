const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');

const BASE = 'http://127.0.0.1:8795/';
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const html = fs.readFileSync('web/index.html', 'utf8');

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:CHROME});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}});
    let releaseProfile;
    const profileGate = new Promise(resolve => { releaseProfile = resolve; });
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route(BASE, route => route.fulfill({contentType:'text/html', body:html}));
    await page.route('**/api/**', async route => {
      const path = new URL(route.request().url()).pathname;
      if (path === '/api/auth/status') return route.fulfill({json:{ok:true,authenticated:true,features:{message_board:false},user:{user_id:'sales-init',role:'sales',views:['sales'],name:'sales',display_name:'销售测试'}}});
      if (path === '/api/master') return route.fulfill({json:{ok:true,ports:[{n:'Shanghai',c:'上海',e:'Shanghai',a:'CNSHA',k:'both'},{n:'Santos',c:'桑托斯',e:'Santos',a:'BRSTS',k:'pod'}],portGroups:[],carriers:[],routes:[],senders:[],portGroupIndex:{pol:{},pod:{}},groupFreq:[],senderFreq:[],carrierFreq:[]}});
      if (path === '/api/sales/port-habits') return route.fulfill({json:{ok:true,data:{pol:[],pod:[],carrier:[]}}});
      if (path === '/api/bootstrap') return route.fulfill({json:{ok:true,options:{rates:{},space:{}},operators:[],chatGroups:[],stats:{latestMessage:''}}});
      if (path === '/api/account/profile') {
        await profileGate;
        return route.fulfill({json:{ok:true,data:{name:'sales',user_id:'sales-init',display_name:'销售测试',role:'sales',preferences:{routes:[],groups:[],ctypes:[],start_tab:'rates',avatar_id:null},options:{routes:[],groups:[],route_sections:[],avatar_ids:[]},unavailable:{}}}});
      }
      if (path === '/api/rates_grouped') return route.fulfill({json:{ok:true,total:0,groups:[],feedback_supported:false}});
      if (path === '/api/space') return route.fulfill({json:{ok:true,total:0,rows:[]}});
      if (path === '/api/content-version') return route.fulfill({json:{ok:true,data:{}}});
      return route.fulfill({json:{ok:true,data:{rows:[],groups:[],total:0,count:0}}});
    });

    await page.goto(BASE, {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => S.auth?.role==='sales' && S.master && typeof addTag==='function');
    await page.evaluate(() => {
      document.querySelector('#filter-panel').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));
      addTag('pol','Shanghai');
      addTag('pod','Santos');
    });
    releaseProfile();
    await page.waitForFunction(() => S.defaultsUser==='sales-init');
    const result = await page.evaluate(() => ({pol:S.sales.polTags.slice(),pod:S.sales.podTags.slice(),polText:$('tags-pol').innerText,podText:$('tags-pod').innerText,touched:salesQueryTouched}));
    assert.deepEqual(result.pol,['Shanghai']);
    assert.deepEqual(result.pod,['Santos']);
    assert.match(result.polText,/Shanghai/);
    assert.match(result.podText,/Santos/);
    assert.equal(result.touched,true);
    console.log('PASS: early user query selections survive delayed personal-default initialization.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;});
