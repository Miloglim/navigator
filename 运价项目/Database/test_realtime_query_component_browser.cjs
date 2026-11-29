const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');

const BASE = 'http://127.0.0.1:8795/';
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const html = fs.readFileSync('web/index.html', 'utf8');

const ports = [
  {n: 'Shanghai', c: '上海', e: 'Shanghai', a: 'CNSHA', k: 'both'},
  {n: 'Shekou', c: '蛇口', e: 'Shekou', a: 'CNSHK', k: 'both'},
  {n: 'Yantian', c: '盐田', e: 'Yantian', a: 'CNYTN', k: 'both'},
  {n: 'Jeddah', c: '吉达', e: 'Jeddah', a: 'SAJED', k: 'pod'},
  {n: 'Piraeus', c: '比雷埃夫斯', e: 'Piraeus', a: 'GRPIR', k: 'pod'},
];
const groups = [{n: 'South China', l: '华南', a: 'South China Ports', m: 'Shekou,Yantian', k: 'both'}];

function json(route, body) {
  return route.fulfill({json: body});
}

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: CHROME});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    const errors = [];
    const realtimeBodies = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    if (process.env.NAVIGATOR_LIVE_HTML !== '1') await page.route(BASE, route => route.fulfill({contentType: 'text/html', body: html}));
    await page.route('**/api/**', route => {
      const path = new URL(route.request().url()).pathname;
      if (path === '/api/auth/status') return json(route, {ok: true, authenticated: true, setup_required: false, auth_mode: 'center', features: {message_board: false}, user: {user_id: 'realtime-ui', role: 'sales', views: ['sales'], display_name: '实时查价测试'}});
      if (path === '/api/master') return json(route, {ok: true, ports, portGroups: groups, carriers: [{n: 'MSK', c: '马士基', e: 'Maersk', a: 'MAERSK'}, {n: 'CMA', c: '达飞', e: 'CMA CGM', a: 'CMA CGM'}], routes: [], senders: [], portGroupIndex: {pol: {'southchina': 'South China'}, pod: {}}, groupFreq: [], senderFreq: [], carrierFreq: []});
      if (path === '/api/bootstrap') return json(route, {ok: true, options: {rates: {}, space: {}}, operators: [], chatGroups: [], stats: {latestMessage: ''}});
      if (path === '/api/account/profile') return json(route, {ok: true, data: {display_name: '实时查价测试', preferences: {routes: [], groups: [], ctypes: [], start_tab: 'rates'}}});
      if (path === '/api/sales/port-habits') return json(route, {ok: true, data: {pol: [], pod: [], carrier: []}});
      if (path === '/api/rates_grouped') return json(route, {ok: true, total: 1, feedback_supported: false, groups: [{current: {content_key: 'quote-group', carrier: 'MSK', pol: 'South China', pod: 'Jeddah', pol_matches: ['Shekou', 'Yantian'], pod_matches: ['Jeddah'], cab: {'40HQ/HC': 1800}, etd: '2026-11-06', message_time: '2026-10-30T09:00:00+08:00'}, history: []}]});
      if (path === '/api/company-rates/realtime') {
        realtimeBodies.push(JSON.parse(route.request().postData() || '{}'));
        return json(route, {ok: true, data: {task_id: 'realtime-independent', cached: null}});
      }
      if (path === '/api/company-rates/tasks') return json(route, {ok: true, data: {status: 'complete', query: {container_id: 1}, results: []}});
      if (path === '/api/content-version') return json(route, {ok: true, data: {}});
      return json(route, {ok: true, data: {rows: [], groups: [], total: 0}});
    });

    await page.goto(BASE, {waitUntil: 'domcontentloaded'});
    await page.waitForFunction(() => typeof S !== 'undefined' && S.master && S.opts && S.defaultsUser && typeof renderRealtimeTags === 'function');

    await page.locator('#sf-pol').focus();
    await page.waitForFunction(() => getComputedStyle(document.getElementById('ac-pop')).display !== 'none');
    await page.locator('#ac-pop li').filter({hasText:'Shanghai'}).click();
    await page.waitForFunction(() => getComputedStyle(document.getElementById('ac-pop')).display === 'none');
    assert.deepEqual(await page.evaluate(() => S.sales.polTags), ['Shanghai'], 'picking a port closes the dropdown');
    await page.locator('#sf-pol').click();
    await page.waitForFunction(() => getComputedStyle(document.getElementById('ac-pop')).display !== 'none');
    assert.ok(await page.locator('#ac-pop li').count() > 0, 'clicking the active port field reopens the dropdown');
    assert.ok(!(await page.locator('#ac-pop li').allInnerTexts()).some(text => text.startsWith('Shanghai')),
              'the selected port is excluded from the reopened candidate list');
    const popupBeforeTyping = await page.evaluate(() => {
      const field = document.querySelector('#sf-pol').closest('.tagbox').getBoundingClientRect();
      const popup = document.getElementById('ac-pop').getBoundingClientRect();
      return {fieldLeft:Math.round(field.left), fieldWidth:Math.round(field.width), left:Math.round(popup.left), width:Math.round(popup.width)};
    });
    assert.equal(popupBeforeTyping.left, popupBeforeTyping.fieldLeft, 'port dropdown aligns to the field instead of the input cursor');
    assert.equal(popupBeforeTyping.width, popupBeforeTyping.fieldWidth, 'port dropdown keeps the field width');
    await page.locator('#sf-pol').fill('she');
    await page.waitForFunction(() => document.querySelector('#ac-pop li')?.innerText.includes('Shekou'));
    const popupAfterTyping = await page.evaluate(() => {
      const popup = document.getElementById('ac-pop').getBoundingClientRect();
      return {left:Math.round(popup.left), width:Math.round(popup.width)};
    });
    assert.deepEqual(popupAfterTyping, {left:popupBeforeTyping.left, width:popupBeforeTyping.width},
                     'typing must not move the port dropdown with the cursor');
    await page.evaluate(() => { S.sales.polTags=[]; $('sf-pol').value=''; renderTags('pol'); acClose(); });

    await page.locator('#sf-carrier').focus();
    await page.waitForFunction(() => getComputedStyle(document.getElementById('ac-pop')).display !== 'none');
    await page.locator('#ac-pop li').filter({hasText:'MSK'}).click();
    await page.waitForFunction(() => S.sales.carrierTags.includes('MSK'));
    assert.deepEqual(await page.evaluate(() => S.sales.carrierTags), ['MSK'], 'picking a carrier keeps the persistent list available');
    assert.notEqual(await page.evaluate(() => getComputedStyle(document.getElementById('ac-pop')).display), 'none', 'the persistent carrier list stays open after selection');
    await page.evaluate(() => acClose());
    await page.locator('#sf-carrier').click();
    await page.waitForFunction(() => getComputedStyle(document.getElementById('ac-pop')).display !== 'none');
    await page.evaluate(() => { S.sales.carrierTags=[]; S.sales.carrier=''; renderTags('carrier'); acClose(); });

    await page.evaluate(() => {
      S.sales.polTags = ['South China'];
      S.sales.podTags = ['Jeddah'];
      renderTags('pol');
      renderTags('pod');
    });
    assert.deepEqual(await page.evaluate(() => S.sales.realtimeQuery.polTags), ['Shekou', 'Yantian']);
    assert.deepEqual(await page.evaluate(() => S.sales.realtimeQuery.podTags), ['Jeddah']);

    await page.locator('#company-realtime-controls > summary').click();
    await page.waitForFunction(() => document.querySelector('.sales-query-rail')?.classList.contains('realtime-expanded'));
    await page.waitForFunction(() => {
      const rail=document.querySelector('.sales-query-rail');
      return rail?.classList.contains('realtime-sticky')||rail?.classList.contains('realtime-scroll');
    });
    const expandedRail = await page.evaluate(() => {
      const rail = document.querySelector('.sales-query-rail');
      const hero = document.querySelector('.search-hero');
      const first = hero.querySelector('.filter-group');
      return {
        position:getComputedStyle(rail).position,
        maxHeight:getComputedStyle(rail).maxHeight,
        overflowY:getComputedStyle(hero).overflowY,
        scrollbarWidth:getComputedStyle(hero).scrollbarWidth,
        scrollTop:hero.scrollTop,
        firstTop:first.getBoundingClientRect().top,
        heroTop:hero.getBoundingClientRect().top,
      };
    });
    assert.equal(expandedRail.position, 'sticky');
    assert.notEqual(expandedRail.maxHeight, 'none');
    assert.equal(expandedRail.overflowY, 'auto');
    assert.equal(expandedRail.scrollbarWidth, 'none');
    assert.equal(expandedRail.scrollTop, 0, 'opening realtime filters must not scroll the query rail internally');
    assert.ok(expandedRail.firstTop >= expandedRail.heroTop - 1, 'first query field remains visible after realtime filters expand: '+JSON.stringify(expandedRail));
    await page.evaluate(()=>{
      const spacer=document.createElement('div');
      spacer.id='sticky-scroll-spacer';
      spacer.style.height='1400px';
      document.querySelector('#view-sales .table-wrap').appendChild(spacer);
      scrollTo(0,500);
    });
    await page.waitForTimeout(50);
    const stickyScrollTop=await page.evaluate(()=>{
      const rail=document.querySelector('.sales-query-rail'),nav=document.querySelector('.topnav');
      return {railTop:Math.round(rail.getBoundingClientRect().top),navBottom:Math.round(nav.getBoundingClientRect().bottom)};
    });
    assert.ok(stickyScrollTop.railTop>=stickyScrollTop.navBottom+10,'expanded query card stays below the top navigation while page scrolls: '+JSON.stringify(stickyScrollTop));
    await page.evaluate(()=>{scrollTo(0,0);document.getElementById('sticky-scroll-spacer')?.remove();});
    assert.equal(await page.locator('#realtime-sync-ports').count(), 0, 'the visible follow switch is removed');
    await page.locator('#realtime-pol').focus();
    await page.waitForFunction(() => getComputedStyle(document.getElementById('ac-pop')).display !== 'none');
    assert.ok(await page.locator('#ac-pop li').count() > 0, 'realtime port input opens its candidate list on focus');
    const realtimePopupBefore = await page.locator('#ac-pop').evaluate(el => { const r=el.getBoundingClientRect(); return {left:Math.round(r.left),top:Math.round(r.top),width:Math.round(r.width)}; });
    await page.locator('#ac-pop li').filter({hasText:'Shanghai'}).click();
    await page.waitForFunction(() => getComputedStyle(document.getElementById('ac-pop')).display === 'none');
    assert.deepEqual(await page.evaluate(() => S.sales.realtimeQuery.polTags), ['Shekou', 'Yantian', 'Shanghai'], 'multiple candidates can be selected');
    await page.locator('#realtime-pol').click();
    await page.waitForFunction(() => getComputedStyle(document.getElementById('ac-pop')).display !== 'none');
    assert.ok(await page.locator('#ac-pop li').count() > 0, 'realtime port dropdown reopens after a pick');
    const realtimePopupAfter = await page.locator('#ac-pop').evaluate(el => { const r=el.getBoundingClientRect(); return {left:Math.round(r.left),top:Math.round(r.top),width:Math.round(r.width)}; });
    assert.equal(realtimePopupAfter.left, realtimePopupBefore.left, 'reopened realtime dropdown stays aligned to the field');
    assert.equal(realtimePopupAfter.width, realtimePopupBefore.width, 'reopened realtime dropdown keeps the field width');
    assert.equal(realtimePopupAfter.top, realtimePopupBefore.top, 'reopened dropdown keeps its anchor when chips stay on one line');
    const tagLayout=await page.evaluate(()=>{
      const box=document.querySelector('#realtime-pol-tags').closest('.tagbox');
      const row=document.querySelector('#realtime-pol-tags');
      return {boxWrap:getComputedStyle(box).flexWrap,boxScrollbar:getComputedStyle(box).scrollbarWidth,rowWrap:getComputedStyle(row).flexWrap,tops:[...row.querySelectorAll('.tag-chip')].map(chip=>Math.round(chip.getBoundingClientRect().top))};
    });
    assert.equal(tagLayout.boxWrap,'nowrap','query tag boxes keep chips on one line');
    assert.equal(tagLayout.boxScrollbar,'none','query tag boxes hide the visible scrollbar');
    assert.equal(tagLayout.rowWrap,'nowrap','query tag lists keep chips on one line');
    assert.equal(new Set(tagLayout.tops).size,1,'more than two selected values continue horizontally');

    await page.setViewportSize({width: 390, height: 900});
    const mobileLayout = await page.evaluate(() => {
      const body = document.querySelector('.company-realtime-body').getBoundingClientRect();
      const grid = getComputedStyle(document.querySelector('.realtime-query-grid')).gridTemplateColumns;
      const controls = Array.from(document.querySelectorAll('.realtime-query-grid input, .realtime-query-grid select')).map(node => node.getBoundingClientRect()).filter(rect => rect.width > 0 && rect.height > 0);
      return {grid, body, controls, overflow: controls.some(rect => rect.right > body.right + 1 || rect.left < body.left - 1)};
    });
    assert.equal(mobileLayout.overflow, false, 'realtime controls must stay inside the component on mobile: ' + JSON.stringify(mobileLayout));
    assert.ok(!mobileLayout.grid.trim().includes(' '), 'realtime query grid collapses to one column on mobile');
    await page.setViewportSize({width: 1440, height: 1000});

    await page.evaluate(() => {
      S.sales.realtimeQuery.polTags = [];
      S.sales.realtimeQuery.podTags = [];
      addRealtimeTag('pol', 'Shekou');
      addRealtimeTag('pod', 'Piraeus');
      S.sales.polTags = ['Shanghai'];
      renderTags('pol');
    });
    assert.equal(await page.evaluate(() => S.sales.realtimeQuery.syncPorts), false, 'editing realtime ports stops automatic following');
    assert.deepEqual(await page.evaluate(() => S.sales.realtimeQuery.polTags), ['Shekou'], 'manual realtime ports survive main-query changes');

    await page.evaluate(() => {
      S.sales.realtimeQuery.carrierTags = ['MSK'];
      setRealtimeContainer('20GP');
      $('realtime-etd').value = '2026-11-01';
      $('realtime-weight').value = '10000';
      S.sales.realtimeQuery.polTags = ['Shekou'];
      S.sales.realtimeQuery.podTags = ['Piraeus'];
      renderRealtimeTags('pol');
      renderRealtimeTags('pod');
      queryRealtimeRates();
    });
    try {
      await page.waitForFunction(() => S.sales.companyTasks.realtime?.status === 'complete', null, {timeout: 5000});
    } catch (error) {
      console.error(await page.evaluate(() => ({task: S.sales.companyTasks.realtime, toast: document.getElementById('toast')?.textContent, query: S.sales.realtimeQuery, etd: document.getElementById('realtime-etd')?.value, weight: document.getElementById('realtime-weight')?.value})));
      throw error;
    }
    assert.equal(realtimeBodies.length, 1);
    assert.deepEqual(realtimeBodies[0].pol, ['Shekou']);
    assert.deepEqual(realtimeBodies[0].pod, ['Piraeus']);
    assert.deepEqual(realtimeBodies[0].carriers, ['MSK']);
    assert.equal(realtimeBodies[0].container_id, 1, 'realtime cabinet is independent from the main cabinet');

    await page.evaluate(() => {
      S.sales.groups = [{current: {content_key: 'quote-group', carrier: 'MSK', pol: 'South China', pod: 'Jeddah', pol_matches: ['Shekou', 'Yantian'], pod_matches: ['Jeddah'], cab: {'40HQ/HC': 1800}, etd: '2026-11-06', message_time: '2026-10-30T09:00:00+08:00'}, history: []}];
      S.sales.total = 1;
      S.sales.appliedQuery = {tab: 'rates', params: new URLSearchParams('pol=Shekou,Yantian&pod=Jeddah')};
      renderSalesFolded();
    });
    assert.equal(await page.locator('.sales-port-matches').first().innerText(), 'Shekou/Yantian');
    assert.equal(await page.locator('.sales-port-matches').count(), 1, 'a concrete port subtitle is only shown when it adds information');
    const subtitleStyle = await page.locator('.sales-port-matches').first().evaluate(node => ({size: getComputedStyle(node).fontSize, color: getComputedStyle(node).color}));
    assert.equal(subtitleStyle.size, '10.5px');
    assert.notEqual(subtitleStyle.color, 'rgb(0, 0, 0)');
    const subtitleAlignment = await page.locator('.qrow .sales-pol-cell').first().evaluate(cell => {
      const title=cell.querySelector('.sales-route-name').getBoundingClientRect();
      const subtitle=cell.querySelector('.sales-port-matches');
      const rect=subtitle.getBoundingClientRect(), style=getComputedStyle(subtitle);
      return {titleLeft:title.left,subtitleLeft:rect.left,display:style.display,marginLeft:style.marginLeft};
    });
    assert.equal(subtitleAlignment.display,'block','port match subtitle is a separate full-width line');
    assert.equal(subtitleAlignment.marginLeft,'0px');
    assert(Math.abs(subtitleAlignment.titleLeft-subtitleAlignment.subtitleLeft)<=1,'port match subtitle aligns with the port name');
    await page.evaluate(() => {
      S.sales.groups = [{current: {content_key: 'single-match', carrier: 'MSK', pol: 'HPL East Asia Base Ports', pod: 'Jeddah', pol_matches: ['Shanghai'], pod_matches: ['Jeddah'], cab: {'40HQ/HC': 1800}, message_time: '2026-10-30T09:00:00+08:00'}, history: []}];
      S.sales.total = 1;
      renderSalesFolded();
    });
    assert.equal(await page.locator('.sales-port-matches').count(), 0, 'single-port matches must not render the gray subtitle');
    await page.evaluate(() => {
      S.sales.groups = [{current: {content_key: 'quote-group', carrier: 'MSK', pol: 'South China', pod: 'Jeddah', pol_matches: ['Shekou', 'Yantian'], pod_matches: ['Jeddah'], cab: {'40HQ/HC': 1800}, etd: '2026-11-06', message_time: '2026-10-30T09:00:00+08:00'}, history: []}];
      S.sales.total = 1;
      renderSalesFolded();
    });
    await page.locator('#table-container .qrow .quote-pick').first().check();
    const selected = await page.evaluate(() => S.sales.quoteSelection.get('quote-group'));
    assert.equal(selected.quotePol, 'Shekou/Yantian');
    assert.deepEqual(selected.quotePolMatches, ['Shekou', 'Yantian']);
    assert.deepEqual(selected.quotePodMatches, ['Jeddah']);
    const quotePort = await page.evaluate(() => {
      const draft = quoteEditorLoad();
      const column = draft.rates.columns.find(item => item.label === 'POL');
      return draft.rates.rows[0]?.cells[column.id];
    });
    assert.equal(quotePort, 'Shekou/Yantian', 'the quotation table receives concrete matched ports, not the group name');
    assert.deepEqual(errors, []);
    if (process.env.NAVIGATOR_SCREENSHOT) await page.screenshot({path: process.env.NAVIGATOR_SCREENSHOT, fullPage: true});
    console.log('PASS: query dropdowns keep persistent lists after picking, reopen on click or typing, and keep realtime filters independent.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
