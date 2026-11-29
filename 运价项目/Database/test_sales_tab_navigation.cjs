const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');

const source = fs.readFileSync('web/index.html', 'utf8');
assert.equal((source.match(/data-tab="board" hidden/g) || []).length, 1, 'message board must stay hidden unless dev mode enables it');
const tabsStart=source.indexOf('<div class="cat-tabs" id="cat-tabs">'),tabsEnd=source.indexOf('</div>',tabsStart),tabSource=source.slice(tabsStart,tabsEnd);
assert(tabSource.indexOf('data-tab="rates"') < tabSource.indexOf('data-tab="quote"')
  && tabSource.indexOf('data-tab="quote"') < tabSource.indexOf('data-tab="group"')
  && tabSource.indexOf('data-tab="group"') < tabSource.indexOf('data-tab="dyn"')
  && tabSource.indexOf('data-tab="dyn"') < tabSource.indexOf('data-tab="space"'), 'tabs must follow common then function order');
assert(source.includes('data-tab="updates" hidden'), 'my routes remains available as a hidden compatibility entry');
assert(!source.includes('data-tab="dyn" hidden'), 'announcement tab must be available to all authenticated users');
assert(!source.includes("+action('space','舱位',item.space)"), 'source-group cards must not expose the hidden space page');
assert(source.includes('onclick="bookmarkCurrentPage()"'), 'sales help footer must expose the bookmark action');
assert(source.includes('data-admin-mood-text'), 'admin contact must expose a lightweight dynamic mood');
assert(source.includes('data-admin-mood-pixel'), 'admin mood must render a custom pixel widget');
assert(!source.includes('data-admin-mood-text>正在核对运价</span>）'), 'admin mood status must not use parentheses');
assert(source.includes('class="admin-mood" aria-hidden="true" hidden'), 'admin mood must start hidden until its client script is ready');
assert(source.includes('function syncAdminMoodVisibility()'), 'admin mood visibility must sync with the administrator role');
assert(source.includes("!S.auth.must_change_password && isAdminRole()"), 'admin mood must remain limited to administrator roles');
assert(source.includes('function nextAdminMoodDelay()')&&source.includes('next.setHours(now.getHours() + 1, 0, 0, 0)'), 'admin mood must rotate on the next clock hour');
assert(!source.includes('ADMIN_MOOD_ROTATION_MS = 11000'), 'admin mood must not keep the old 11-second loop');
assert(source.includes('.test-feedback .admin-mood-pixel'), 'admin mood must include a pixel widget');
assert(source.includes('ADMIN_MOOD_PIXELS'), 'pixel widgets must have custom sprite patterns');
assert(source.includes('@keyframes admin-pixel-glint'), 'pixel widgets must include a scan-light effect');
assert(source.includes('.test-feedback .admin-mood-particles i'), 'admin mood must include particle effects');
assert(source.includes('@media (prefers-reduced-motion:reduce) { .test-feedback .admin-mood-text'), 'admin mood animation must respect reduced motion');
assert(source.includes('每小时更新 · 发现问题点“管理员”'), 'feedback copy must stay concise and actionable');
assert(!source.includes('test-feedback-disabled'), 'client download placeholder must be removed from the footer');

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}});
    await page.route('http://127.0.0.1:8795/', route => route.fulfill({
      contentType:'text/html',body:fs.readFileSync('web/index.html','utf8')
    }));
    await page.goto('http://127.0.0.1:8795/', {waitUntil:'networkidle'});
    assert.equal(await page.locator('.bookmark-page').innerText(),'点我一键收藏本网页');
    assert.equal(await page.locator('.admin-mood').evaluate(node=>node.hidden),true,'anonymous visitors must not see the admin mood');
    await page.evaluate(()=>{S.auth={user_id:'sales-mood',role:'sales',views:['sales']};applyAccountAccess();});
    assert.equal(await page.locator('.admin-mood').isHidden(),true,'sales users must not see the admin mood');
    await page.evaluate(()=>{S.auth={user_id:'admin-mood',role:'admin',views:['sales','ops','config','account','monitor']};applyAccountAccess();});
    assert.equal(await page.locator('.admin-mood').isVisible(),true,'admin users must see the admin mood');
    const nextHourDelay=await page.evaluate(()=>nextAdminMoodDelay());
    assert(nextHourDelay>0&&nextHourDelay<=3600000,'mood timer must schedule within the next hour');
    const moodCatalog=await page.evaluate(()=>({statuses:Object.keys(ADMIN_MOOD_ICON_BY_TEXT).length,icons:Object.keys(ADMIN_MOOD_PIXELS).length,uniqueIcons:new Set(Object.values(ADMIN_MOOD_ICON_BY_TEXT)).size,fontWeight:Number(getComputedStyle(document.querySelector('[data-admin-mood-text]')).fontWeight)}));
    assert(moodCatalog.statuses>=15&&moodCatalog.icons>=15&&moodCatalog.uniqueIcons>=15,'admin mood must provide at least 15 status/icon sets');
    assert(moodCatalog.fontWeight>=600,'admin mood text must use a stronger weight');
    const initialMood=await page.locator('[data-admin-mood-text]').textContent();
    assert.match(initialMood,/咖啡续命中|正在核对运价|港口巡逻中|等你来问价|摸鱼中|偷偷看运价|键盘冒烟中|在线等你问|钓鱼中|准备收竿|晚风查价中|帆船返航中|环游异世界中|梦里也在看运价|夜航值班中|星光回复中/);
    const initialPixel=await page.locator('[data-admin-mood-pixel]').evaluate(pixel=>({icon:pixel.dataset.icon,cells:pixel.children.length,lit:pixel.querySelectorAll('.on,.accent').length}));
    assert.match(initialPixel.icon,/coffee|scan|lighthouse|chat|fish|eye|keyboard|signal|bobber|rod|wind|boat|planet|moon|star|spark/,'admin mood must choose a custom pixel sprite');
    assert.equal(initialPixel.cells,64,'pixel mood sprite must be an 8x8 grid');
    assert(initialPixel.lit>0,'pixel mood sprite must contain visible pixels');
    const moodAlignment=await page.evaluate(()=>{const link=document.querySelector('[data-admin-mood-link]'),admin=link.querySelector('span'),pixel=document.querySelector('[data-admin-mood-pixel]'),status=document.querySelector('[data-admin-mood-text]'),rect=node=>node.getBoundingClientRect(),center=node=>{const r=rect(node);return r.top+r.height/2};return{centers:[center(admin),center(pixel),center(status)],lineHeights:[getComputedStyle(admin).lineHeight,getComputedStyle(status).lineHeight],adminRight:rect(admin).right,statusLeft:rect(status).left,statusRight:rect(status).right,pixelLeft:rect(pixel).left};});
    assert(Math.max(...moodAlignment.centers)-Math.min(...moodAlignment.centers)<1,'admin label, pixel icon, and status text must share one vertical center line');
    assert.equal(moodAlignment.lineHeights[0],moodAlignment.lineHeights[1],'admin label and status text must share the same line height');
    assert(moodAlignment.statusLeft>=moodAlignment.adminRight&&moodAlignment.pixelLeft>=moodAlignment.statusRight,'status text and icon must follow the admin label in text-then-icon order');
    const nextMood=await page.evaluate(()=>advanceAdminMood());
    assert.notEqual(nextMood,initialMood,'admin mood must rotate to another status');
    assert.equal(await page.locator('[data-admin-mood-text]').textContent(),nextMood);
    assert.equal(await page.locator('.admin-mood-particles i').count(),6,'status line must keep its pixel particle set');
    const moodEffects=await page.evaluate(()=>({text:getComputedStyle(document.querySelector('[data-admin-mood-text]')).animationName,particle:getComputedStyle(document.querySelector('.admin-mood-particles i')).animationName,glint:getComputedStyle(document.querySelector('[data-admin-mood-pixel]'),'::after').animationName}));
    assert.match(moodEffects.text,/admin-mood-shimmer/,'status text must keep its shine animation');
    assert.match(moodEffects.particle,/admin-particle-float/,'pixel particles must keep their float animation');
    assert.match(moodEffects.glint,/admin-pixel-glint/,'pixel widget must keep its scan-light animation');
    assert.match(await page.locator('[data-admin-mood-link]').getAttribute('aria-label'),new RegExp(nextMood));
    assert.equal(await page.locator('[data-admin-mood-pixel] i').count(),64,'pixel sprite must remain complete after rotation');
    await page.evaluate(()=>{S.auth={user_id:'sales-mood',role:'sales',views:['sales']};applyAccountAccess();});
    assert.equal(await page.locator('.admin-mood').isHidden(),true,'mood must hide after switching to a non-admin role');
    const footerLayout=await page.evaluate(() => {
      const admin=document.querySelector('.test-feedback a').getBoundingClientRect();
      const bookmark=document.querySelector('.bookmark-page').getBoundingClientRect();
      return {adminBottom:admin.bottom,bookmarkTop:bookmark.top};
    });
    assert(footerLayout.bookmarkTop >= footerLayout.adminBottom,'bookmark action must stay below the admin contact');
    const multiPortTags=await page.evaluate(() => {
      S.sales.polTags=[];
      S.portIdx=new Map([['shanghai','Shanghai'],['ningbo','Ningbo'],['shenzhen','Shenzhen']]);
      addTag('pol','Shanghai,Ningbo,Shenzhen');
      return [...S.sales.polTags];
    });
    assert.deepEqual(multiPortTags,['Shanghai','Ningbo','Shenzhen'],'pasting multiple departure ports must create one tag per port');
    const boardHidden=await page.evaluate(() => {
      S.features={message_board:false};applyFeatureFlags();
      const board=document.querySelector('#cat-tabs [data-tab="board"]');
      setCatTab(board);
      return {hidden:board.hidden,current:currentCatTab()};
    });
    assert.deepEqual(boardHidden,{hidden:true,current:'rates'},'production must not expose or activate the dev message board');
    const bookmark=await page.evaluate(async () => {
      window.__bookmarkCopied='';
      writeClipboardText=async text=>{window.__bookmarkCopied=text;};
      await bookmarkCurrentPage();
      return {copied:window.__bookmarkCopied,url:location.href,toast:$('toast').textContent};
    });
    assert.equal(bookmark.copied,bookmark.url,'bookmark action must copy the exact current URL');
    assert.match(bookmark.toast,/收藏本网页/);
    await page.evaluate(() => {
      S.auth={user_id:'tab-fixture',role:'sales',views:['sales']};
      S.role='sales';
      $('auth-modal').hidden=true;
      switchRole('sales');
      S.sales.queried=false;
      window.navReplies=[];
      const realFetch=window.fetch;
      window.fetch=(input,options) => {
        const path=String(input);
        if (/^\/api\/(rates_grouped|space|notices)\?/.test(path)) {
          return new Promise(resolve => navReplies.push({path,reply:data=>resolve({ok:true,json:async()=>data})}));
        }
        return realFetch(input,options);
      };
      $('table-container').innerHTML='<table id="old-table"><tr><td>OLD TAB</td></tr></table>';
    });

    await page.evaluate(() => { salesLoad(); });
    await page.waitForFunction(() => navReplies.length===1);
    assert.match(await page.evaluate(() => navReplies[0].path),/^\/api\/rates_grouped\?/,'visible rates must use the rates endpoint');
    await page.evaluate(() => navReplies.shift().reply({ok:true,total:1,feedback_supported:true,groups:[{
      current:{content_key:'cached-rate',entry_id:'cached-rate',carrier:'MSC',pol:'SHANGHAI',pod:'SANTOS',route:'南美东',message_time:'2026-10-16 10:00',cab:{'20GP':2800}},history:[]
    }]}));
    await page.waitForFunction(() => document.querySelector('#table-container')?.textContent.includes('SANTOS'));
    assert.deepEqual((await page.locator('.sales-rate-table thead th').allInnerTexts()).slice(1,4),['船司（点击打开）','起运港','目的港'],'origin and destination must be separate headers');
    assert.deepEqual(await page.locator('.sales-rate-table .qrow').first().evaluate(row=>[row.querySelector('.sales-pol-cell')?.innerText.trim(),row.querySelector('.sales-pod-cell')?.innerText.trim()]),['SHANGHAI','SANTOS'],'origin and destination must render in separate cells');
    const alignedColumns=await page.evaluate(()=>{const table=document.querySelector('.sales-rate-table'),row=table.querySelector('.qrow');return{validity:[getComputedStyle(table.querySelector('th[data-sales-sort="validity"]')).textAlign,getComputedStyle(row.querySelector('.sales-validity-column')).textAlign],message:[getComputedStyle(table.querySelector('th.sales-message-head')).textAlign,getComputedStyle(row.querySelector('.sales-message-column')).textAlign]};});
    assert.deepEqual(alignedColumns,{validity:['center','center'],message:['center','center']},'centered field values require matching centered headers');
    const actionLayout=await page.evaluate(()=>{
      const table=document.querySelector('.sales-rate-table'),row=table.querySelector('.qrow'),cell=[...row.children].at(-1),buttons=[...cell.querySelectorAll('.sales-disclosure')].filter(button=>!button.hidden),left=Math.min(...buttons.map(button=>button.getBoundingClientRect().left)),right=Math.max(...buttons.map(button=>button.getBoundingClientRect().right));
      return {tableWidth:table.getBoundingClientRect().width,cellWidth:cell.getBoundingClientRect().width,contentWidth:right-left,hasHistory:table.classList.contains('sales-rate-has-history'),labels:buttons.map(button=>button.innerText)};
    });
    assert.equal(actionLayout.hasHistory,false,'history width mode must stay off when no history button is rendered');
    assert.equal(actionLayout.labels.length,2,'current action cell should contain detail and correction buttons');
    assert(actionLayout.cellWidth<=actionLayout.tableWidth*0.12,'action column without history must shrink instead of reserving a wide blank area');
    assert(actionLayout.cellWidth-actionLayout.contentWidth<=14,'action column should fit its visible buttons without extra blank space');
    const widthBalance=await page.evaluate(()=>{
      S.sales.groups[0].current.pod='PORT SAID EAST';
      renderSalesFolded();
      const table=document.querySelector('.sales-rate-table'),headers=[...table.querySelectorAll('thead th')],pod=headers.find(th=>th.innerText.trim()==='目的港'),message=table.querySelector('th.sales-message-head'),prices=headers.filter(th=>th.dataset.salesSort?.startsWith('price_')),podCell=table.querySelector('.sales-pod-cell'),priceWidth=Math.max(...prices.map(th=>th.getBoundingClientRect().width));
      return {podWidth:pod.getBoundingClientRect().width,messageWidth:message.getBoundingClientRect().width,priceWidth,podTextWidth:podCell.scrollWidth,podCellWidth:podCell.clientWidth};
    });
    assert(widthBalance.podWidth>=140,'destination column must reserve enough width for long port names');
    assert(widthBalance.podWidth>=widthBalance.priceWidth*1.7,'destination column must gain space from narrow price columns');
    assert(widthBalance.messageWidth<widthBalance.podWidth*.6,'message time must not keep a wide empty column beside prices');
    assert(widthBalance.podTextWidth<=widthBalance.podCellWidth,'long destination name must fit inside its column');
    await page.evaluate(()=>{S.sales.groups[0].current.pod='SANTOS';renderSalesFolded();});

    fs.mkdirSync('.work',{recursive:true});
    await page.screenshot({path:'.work/sales-navigation-rates-1440.png'});
    await page.setViewportSize({width:390,height:844});
    assert.match(await page.locator('#table-container').innerText(),/SANTOS/,'visible rates should remain usable on mobile');
    await page.screenshot({path:'.work/sales-navigation-rates-390.png'});
    console.log('PASS: production-only tabs stay hidden, announcements follow quote, and rates remain usable.');
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
