const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    await page.route('**/api/**', route => {
      const path = new URL(route.request().url()).pathname;
      if (path === '/api/auth/status') {
        return route.fulfill({ json: { ok:true, authenticated:true, auth_mode:'center', setup_required:false, features:{message_board:false}, user:{ user_id:'version-test', role:'sales', views:['sales'], name:'version-test', display_name:'版本测试' } } });
      }
      if (path === '/api/account/profile') {
        return route.fulfill({ json: { ok:true, data:{ name:'version-test', user_id:'version-test', display_name:'版本测试', role:'sales', preferences:{routes:[],groups:[],ctypes:[],start_tab:'rates',avatar_id:null}, options:{routes:[],groups:[],route_sections:[],avatar_ids:[]}, unavailable:{} } } });
      }
      if (path === '/api/bootstrap') {
        return route.fulfill({ json: { ok:true, version:'6.125.0', features:{advanced_query:true}, operators:[], chatGroups:[], options:{rates:{},space:{}}, stats:{latestMessage:'2026-11-09 18:00:00'} } });
      }
      return route.fulfill({ json: { ok:true, total:0, rows:[], groups:[], data:{} } });
    });
    await page.goto('http://127.0.0.1:8795/', { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => !document.querySelector('#brand-version')?.hidden);
    const result = await page.evaluate(() => {
      const badge = document.querySelector('#brand-version');
      const name = document.querySelector('.brand-name');
      const badgeRect = badge.getBoundingClientRect();
      const nameRect = name.getBoundingClientRect();
      return { text: badge.textContent.trim(), hidden: badge.hidden, badgeLeft: badgeRect.left, nameRight: nameRect.right, fontSize: getComputedStyle(badge).fontSize };
    });
    assert.equal(result.text, 'v6.125.0');
    assert.equal(result.hidden, false);
    assert.ok(result.badgeLeft >= result.nameRight, 'version badge follows the brand name');
    assert.equal(result.fontSize, '10px');
    console.log('PASS: brand version badge');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
