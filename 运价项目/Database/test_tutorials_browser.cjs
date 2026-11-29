const {chromium} = require('playwright');
const assert = require('node:assert/strict');

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const BASE = (process.env.NAVIGATOR_TEST_BASE || 'http://127.0.0.1:8795/').replace(/\/?$/, '/');

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:CHROME});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.stack || error.message));
    await page.route('**/api/**', route => {
      const pathname = new URL(route.request().url()).pathname;
      if (pathname === '/api/auth/status') {
        return route.fulfill({json:{ok:true,authenticated:false,setup_required:false,features:{message_board:false}}});
      }
      return route.fulfill({json:{ok:true,data:{rows:[],groups:[],sections:[]},rows:[],groups:[],sections:[]}});
    });

    await page.goto(BASE, {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => typeof openPageTutorial === 'function');
    await page.evaluate(() => {
      S.auth={user_id:'tutorial-focus-user',role:'sales',name:'tutorial',display_name:'教程用户',views:['sales']};
      S.role='sales'; $('auth-modal').hidden=true; applyAccountAccess();
      window.__tutorialSideEffects=0;
      salesSearch=()=>window.__tutorialSideEffects++;
      queryRealtimeRates=()=>window.__tutorialSideEffects++;
      copyQuotation=()=>window.__tutorialSideEffects++;
      quoteEditorTrack=()=>window.__tutorialSideEffects++;
    });
    const launch=page.locator('#tutorial-launch');
    await launch.waitFor({state:'visible'});
    assert.match(await launch.innerText(), /新手教程 · 查价/);
    await launch.click();
    await page.locator('.tutorial-overlay').waitFor({state:'visible'});
    assert.equal(await page.evaluate(() => document.querySelector('.app').inert), true);
    assert.equal(await page.locator('#tutorial-title').innerText(), '先确定运输范围');
    const firstFocus=await page.locator('[data-tutorial-focus]').evaluate(node=>({width:node.getBoundingClientRect().width,height:node.getBoundingClientRect().height,label:node.textContent}));
    assert(firstFocus.width>20&&firstFocus.height>20);
    assert.match(firstFocus.label, /起运港与目的港/);

    const required=new Map([
      [8,'表头可以排序'],[9,'详情总览'],[10,'发现错误可以订正'],[11,'虚线船司可以打开官网'],[12,'勾选进入报价表']
    ]);
    for(let current=1; current<12; current++){
      await page.locator('[data-tutorial-action="next"]').click();
      const title=await page.locator('#tutorial-title').innerText();
      if(required.has(current+1))assert.equal(title,required.get(current+1));
      const rect=await page.locator('[data-tutorial-focus]').boundingBox();
      assert(rect&&rect.width>0&&rect.height>0,'step '+(current+1)+' must focus a real page element');
    }
    assert.equal(await page.evaluate(() => window.__tutorialSideEffects), 0);
    await page.locator('[data-tutorial-action="next"]').click();
    await page.waitForFunction(() => !document.querySelector('.tutorial-overlay'));
    assert.equal(await page.evaluate(() => localStorage.getItem(tutorialStorageKey('rates'))), '1');
    assert.equal(await launch.evaluate(node=>node.classList.contains('is-complete')), true);
    assert.match(await launch.innerText(), /再看一遍/);

    await page.evaluate(() => {
      document.querySelectorAll('#cat-tabs button').forEach(button=>button.classList.toggle('active',button.dataset.tab==='group'));
      syncTutorialEntry();
    });
    assert.match(await launch.innerText(), /新手教程 · 来源群/);
    await launch.click();
    await page.locator('.tutorial-overlay').waitFor({state:'visible'});
    assert.equal(await page.locator('#tutorial-title').innerText(), '这里是报价来源群');
    await page.keyboard.press('ArrowRight');
    await page.waitForFunction(() => document.querySelector('#tutorial-title')?.textContent === '常用群可以快速返回');
    await page.keyboard.press('Escape');
    await page.waitForFunction(() => !document.querySelector('.tutorial-overlay'));

    await page.evaluate(() => {
      document.querySelectorAll('#cat-tabs button').forEach(button=>button.classList.toggle('active',button.dataset.tab==='quote'));
      syncTutorialEntry();
    });
    assert.match(await launch.innerText(), /新手教程 · 报价表/);
    await launch.click();
    await page.locator('.tutorial-overlay').waitFor({state:'visible'});
    assert.equal(await page.locator('#tutorial-title').innerText(), '报价表在这里');
    await page.keyboard.press('Escape');

    await page.setViewportSize({width:390,height:844});
    await page.evaluate(() => {
      document.querySelectorAll('#cat-tabs button').forEach(button=>button.classList.toggle('active',button.dataset.tab==='rates'));
      syncTutorialEntry();
    });
    await launch.click();
    await page.locator('.tutorial-overlay').waitFor({state:'visible'});
    const mobile=await page.evaluate(() => {
      const tip=document.querySelector('.tutorial-tooltip').getBoundingClientRect();
      const focus=document.querySelector('[data-tutorial-focus]').getBoundingClientRect();
      return {width:document.documentElement.scrollWidth,viewport:innerWidth,tip,focus};
    });
    assert(mobile.width<=mobile.viewport);
    assert(mobile.tip.left>=0&&mobile.tip.right<=mobile.viewport);
    assert(mobile.tip.width>=mobile.viewport-24,'mobile tutorial card must keep a readable width');
    assert(mobile.tip.height<520,'mobile tutorial card must not collapse into a vertical strip');
    assert(mobile.focus.left>=0&&mobile.focus.right<=mobile.viewport);
    assert.deepEqual(errors, []);
    console.log('PASS: tutorials focus real page components, navigate steps, complete, and fit mobile viewport');
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
