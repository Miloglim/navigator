const assert = require('node:assert/strict');
const {chromium} = require('playwright');

(async () => {
  const baseUrl = process.env.PORT_HABITS_BASE_URL || 'http://127.0.0.1:8795/';
  const browser = await chromium.launch({headless:true, executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport:{width:1366,height:768}});
    const errors = [];
    let habitRequests = 0;
    let mskCount = 6;
    let mskScore = 5.8;
    page.on('pageerror', error => errors.push(error.message));
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route('**/api/**', route => {
      const path = new URL(route.request().url()).pathname;
      if (path === '/api/auth/status') return route.fulfill({json:{ok:true,authenticated:true,auth_mode:'local',features:{message_board:false},user:{user_id:'habit-user',role:'sales',views:['sales','account'],name:'habit-user',display_name:'常用港口测试'}}});
      if (path === '/api/master') return route.fulfill({
        json: {
          ok: true,
          ports: [
            {n:'Ningbo',c:'Ningbo',e:'Ningbo',y:'ningbo',a:'',rs:[],k:'both'},
            {n:'Shanghai',c:'Shanghai',e:'Shanghai',y:'shanghai',a:'',rs:[],k:'both'},
            {n:'Santos',c:'Santos',e:'Santos',y:'santos',a:'',rs:[],k:'pod'},
          ],
          portGroups: [],
          carriers: [
            {n:'CMA',c:'CMA',e:'CMA CGM',a:'',o:'',k:'both'},
            {n:'ONE',c:'ONE',e:'Ocean Network Express',a:'',o:'',k:'both'},
            {n:'MSK',c:'MSK',e:'MAERSK',a:'',o:'',k:'both'},
          ],
          routes: [{n:'South America',g:'Latin America',a:'',k:'both'}],
          carrierFreq: [], senderFreq: [],
          portGroupIndex: {pol:{}, pod:{}},
        },
      });
      if (path === '/api/sales/port-habits') {
        habitRequests += 1;
        return route.fulfill({json:{ok:true,data:{window_days:30,half_life_days:7,
          pol:[{name:'Shanghai',kind:'port',count:5,recent_count:3,last_searched_at:'2026-10-29T10:00:00+08:00'}],
          pod:[{name:'Santos',kind:'port',count:4,recent_count:2,score:3.9,last_searched_at:'2026-10-29T09:00:00+08:00'}],
          carrier:[{name:'MSK',kind:'carrier',count:mskCount,recent_count:5,score:mskScore,last_searched_at:'2026-10-29T09:30:00+08:00'}]}}});
      }
      if (path === '/api/account/profile') return route.fulfill({json:{ok:true,data:{name:'habit-user',user_id:'habit-user',display_name:'常用港口测试',role:'sales',preferences:{routes:[],groups:[],ctypes:[],start_tab:'rates',avatar_id:null},options:{routes:[],groups:[],route_sections:[],avatar_ids:[]},unavailable:{}}}});
      if (path === '/api/bootstrap') return route.fulfill({json:{ok:true,options:{rates:{},space:{}},operators:[],chatGroups:[],stats:{latestMessage:''}}});
      if (path === '/api/rates_grouped') {
        if (new URL(route.request().url()).searchParams.get('carrier') === 'MSK') {
          mskCount += 1;
          mskScore += 1;
        }
        return route.fulfill({json:{ok:true,total:0,groups:[],feedback_supported:true}});
      }
      if (path === '/api/notifications/unread-count') return route.fulfill({json:{ok:true,data:{count:0}}});
      if (path === '/api/content-version') return route.fulfill({json:{ok:true,data:{}}});
      return route.fulfill({json:{ok:true,data:{}}});
    });

    await page.goto(baseUrl, {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => S.auth?.user_id === 'habit-user' && S.master && S.portHabits?.pol?.length);

    await page.locator('#sf-pol').focus();
    await page.locator('#ac-pop').waitFor({state:'visible'});
    const cursors = await page.evaluate(() => ({
      input: getComputedStyle(document.querySelector('#sf-pol')).cursor,
      tagbox: getComputedStyle(document.querySelector('#sf-pol').closest('.tagbox')).cursor,
    }));
    assert.equal(cursors.input, 'text');
    assert.notEqual(cursors.tagbox, 'text',
                    'the text cursor is limited to the editable area, not the whole tag box');
    assert.equal((await page.locator('#ac-pop li').first().innerText()).split('\n')[0], 'Shanghai');

    await page.locator('#sf-pol').fill('ning');
    await page.waitForFunction(() => document.querySelector('#ac-pop li')?.innerText.includes('Ningbo'));
    assert.match(await page.locator('#ac-pop li').first().innerText(), /^Ningbo/);

    await page.locator('#sf-carrier').focus();
    await page.locator('#ac-pop').waitFor({state:'visible'});
    assert.match(await page.locator('#ac-pop li').first().innerText(), /^MSK/);
    assert.match(await page.locator('#ac-pop li').first().innerText(), /t½ 5\.8/);
    assert.match(await page.locator('#ac-pop li').first().locator('.ac-score').getAttribute('title'), /今日 5 次/);

    const carrierRefresh = page.waitForResponse(response =>
      new URL(response.url()).pathname === '/api/sales/port-habits');
    await page.locator('#sf-carrier').fill('MSK');
    await page.locator('#sf-carrier').press('Enter');
    await carrierRefresh;
    await page.locator('#tags-carrier .x').click();
    const refreshedCarrier = await page.evaluate(() => S.portHabits.carrier[0]);
    assert.equal(refreshedCarrier.name, 'MSK');
    assert.equal(Number(refreshedCarrier.score).toFixed(1), '6.8');

    await page.locator('#sf-route').focus();
    await page.locator('#ac-pop').waitFor({state:'visible'});
    assert.match(await page.locator('#ac-pop li').first().innerText(), /^South America/);

    const beforeSearch = habitRequests;
    const habitRefresh = page.waitForResponse(response =>
      new URL(response.url()).pathname === '/api/sales/port-habits');
    await page.locator('#sf-pol').fill('Ningbo');
    await page.locator('#sf-pol').press('Enter');
    await habitRefresh;
    await page.waitForFunction(() => S.sales.queried && S.sales.appliedQuery?.tab === 'rates');
    assert.ok(habitRequests > beforeSearch, 'an intentional search refreshes personal port habits');
    assert.deepEqual(errors, []);
    console.log('PASS: sales inputs auto-open, half-life scores update, MSK moves by decayed frequency, and text relevance wins.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;});
