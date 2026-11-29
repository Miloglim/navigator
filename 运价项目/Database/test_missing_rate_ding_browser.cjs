const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');

const BASE = 'http://127.0.0.1:8795/';
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const html = fs.readFileSync('web/index.html', 'utf8');

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:CHROME});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:1000}});
    const interactions = [];
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route(BASE, route => route.fulfill({contentType:'text/html', body:html}));
    await page.route('**/api/**', route => {
      const path = new URL(route.request().url()).pathname;
      if (path === '/api/auth/status') return route.fulfill({json:{ok:true,authenticated:false,setup_required:false,features:{message_board:false}}});
      if (path === '/api/activity/interactions') {
        interactions.push(JSON.parse(route.request().postData() || '{}'));
        return route.fulfill({json:{ok:true,data:{recorded:1,received:1}}});
      }
      return route.fulfill({json:{ok:true,data:{rows:[],groups:[],total:0},rows:[],groups:[],total:0}});
    });

    await page.goto(BASE, {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => typeof notifyMissingRate === 'function');
    await page.evaluate(() => {
      S.auth={user_id:'ding-sales',role:'sales',views:['sales']};
      S.role='sales';
      applyAccountAccess();
      $('auth-modal').hidden=true;
      S.sales.queryId='query-missing-rate-1';
      S.sales.polTags=['Shanghai']; S.sales.podTags=['Jeddah']; S.sales.carrier='MSK';
      S.sales.routeTags=['MED']; renderTags('route'); $('sf-ctype').value='40HQ/HC'; $('sf-global-query').checked=true;
    });

    const button = page.locator('#sales-missing-rate-ding');
    await assert.doesNotReject(() => button.waitFor({state:'visible'}));
    assert.equal(await page.locator('.sales-missing-rate-prompt > span').innerText(), '如果您没有查到预期价格，请“叮”我一下 :D');
    assert.equal(await page.locator('.sales-ctype-note').count(), 0, 'the obsolete cabinet note is removed');
    const style = await button.evaluate(node => {
      const computed=getComputedStyle(node), rect=node.getBoundingClientRect();
      const prompt=node.closest('.sales-missing-rate-prompt');
      const labelNode=prompt.querySelector(':scope > span'), label=labelNode.getBoundingClientRect();
      const query=document.getElementById('sales-query-submit').getBoundingClientRect();
      return {background:computed.backgroundColor,border:computed.borderColor,display:computed.display,
        borderWidth:computed.borderTopWidth,width:rect.width,height:rect.height,right:rect.right,top:rect.top,bottom:rect.bottom,
        boxShadow:computed.boxShadow,color:computed.color,labelColor:getComputedStyle(labelNode).color,
        labelRight:label.right,labelCenterY:label.top+label.height/2,bellLeft:rect.left,bellCenterY:rect.top+rect.height/2,
        queryRight:query.right,queryTop:query.top,queryBottom:query.bottom,
        childCount:node.children.length,svg:Boolean(node.querySelector('svg')),burstCount:document.querySelectorAll('.sales-missing-rate-burst').length};
    });
    assert.equal(style.background, 'rgba(0, 0, 0, 0)','bell button has a transparent background');
    assert.equal(style.borderWidth, '0px','bell has no outline');
    assert.equal(style.display, 'grid');
    assert.equal(style.svg, true);
    assert.equal(style.width, 24);
    assert.equal(style.height, 24);
    assert.equal(style.childCount,1,'the transparent hit area contains only the bell SVG');
    assert.equal(style.burstCount,0,'there is no decorative ding bubble');
    assert.equal(style.boxShadow,'none','the bell has no shadow');
    assert.equal(style.color,'rgb(226, 138, 0)','the bell itself is yellow-orange');
    assert.equal(style.labelColor,'rgb(183, 121, 31)','prompt copy uses a lighter readable yellow');
    assert(style.labelRight <= style.bellLeft,'prompt text stays left of the bell');
    assert(Math.abs(style.labelCenterY-style.bellCenterY) <= 1,'bell and prompt text share the same horizontal center line');
    assert(Math.abs(style.right-style.queryRight) <= 1.5,'bell aligns with the query button right edge');
    assert(style.top > style.queryBottom,'the prompt component sits below the query button');
    assert(Math.abs(style.top-style.queryBottom-3) <= 1.5,'the prompt keeps a compact 3px gap below the query button');

    const idleMotion = await button.evaluate(node => ({
      svgAnimation:getComputedStyle(node.querySelector('svg')).animationName,
      particlesBefore:getComputedStyle(node,'::before').animationName,
      particlesAfter:getComputedStyle(node,'::after').animationName,
      iterations:getComputedStyle(node.querySelector('svg')).animationIterationCount,
      duration:getComputedStyle(node.querySelector('svg')).animationDuration,
      width:getComputedStyle(node.querySelector('svg')).width,
      height:getComputedStyle(node.querySelector('svg')).height,
      beforeContent:getComputedStyle(node,'::before').content,
    }));
    assert.match(idleMotion.svgAnimation,/missing-rate-swing/,'the bell keeps a subtle attention animation');
    assert.match(idleMotion.particlesBefore,/missing-rate-particle-orbit/,'the bell has persistent ambient particles');
    assert.match(idleMotion.particlesAfter,/missing-rate-particle-orbit/,'the bell has a second staggered particle group');
    assert.equal(idleMotion.iterations,'infinite');
    assert.equal(idleMotion.duration,'4.6s');
    assert.equal(idleMotion.width,'16px');
    assert.equal(idleMotion.height,'16px');
    assert(['none','normal','""'].includes(idleMotion.beforeContent),'no decorative pseudo element is rendered');

    await button.hover();
    await page.waitForTimeout(220);
    const hovered = await button.evaluate(node => {
      const style=getComputedStyle(node), svg=getComputedStyle(node.querySelector('svg'));
      return {background:style.backgroundColor,transform:style.transform,shadow:style.boxShadow,svgAnimation:svg.animationName};
    });
    assert.equal(hovered.background,'rgba(0, 0, 0, 0)','hover keeps the background transparent');
    assert.notEqual(hovered.transform,'none','hover prepares the bell by lifting it slightly');
    assert.equal(hovered.shadow,'none','hover adds no shadow');
    assert.match(hovered.svgAnimation,/missing-rate-prehover/,'hover gives the bell a quick anticipatory wiggle');

    await button.click();
    const clicked = await button.evaluate(node => ({
      active:node.classList.contains('is-dinged'),
      blockAnimation:getComputedStyle(node).animationName,
      bellAnimation:getComputedStyle(node.querySelector('svg')).animationName,
      background:getComputedStyle(node).backgroundColor,
      childCount:node.children.length,
      confettiCount:document.querySelectorAll('.sales-missing-rate-confetti').length,
    }));
    assert.equal(clicked.active,true,'click starts the lively feedback state');
    assert.match(clicked.blockAnimation,/missing-rate-click-block/);
    assert.match(clicked.bellAnimation,/missing-rate-click-bell/);
    assert.equal(clicked.background,'rgba(0, 0, 0, 0)','click feedback remains transparent');
    assert.equal(clicked.childCount,1,'click feedback adds no visual decoration');
    assert.equal(clicked.confettiCount,0,'clicking no longer creates confetti particles');
    await page.evaluate(async () => { await flushInteractionEvents(); });
    assert.equal(interactions.length, 1);
    const event = interactions[0].events.find(item => item.component === 'sales_missing_rate');
    assert.ok(event, 'clicking the bell writes a user behavior interaction');
    assert.equal(event.component_label, '报告没查到预期价格');
    assert.equal(event.action, 'report_missing_rate');
    assert.equal(event.target, 'sales-missing-rate-ding');
    assert.equal(event.metadata.query_id, 'query-missing-rate-1');
    assert.equal(event.metadata.pol, 'Shanghai');
    assert.equal(event.metadata.pod, 'Jeddah');
    assert.equal(event.metadata.carrier, 'MSK');
    assert.equal(event.metadata.route, 'MED');
    assert.equal(event.metadata.ctype, '40HQ/HC');
    assert.equal(event.metadata.global_query, '1');
    assert.equal(await page.locator('#toast').innerText(), '已记录这次缺价报告，管理员会快马加鞭向您反馈结果');
    await page.waitForTimeout(350);
    const toastStyle = await page.locator('#toast').evaluate(node => {
      const style=getComputedStyle(node);
      return {classes:node.className,background:style.backgroundColor,color:style.color,border:style.borderColor};
    });
    assert.match(toastStyle.classes,/warning/,'the report feedback uses the warning toast');
    assert.equal(toastStyle.background,'rgb(255, 243, 205)','the report feedback has a yellow background');
    assert.equal(toastStyle.color,'rgb(107, 74, 0)');
    assert.equal(toastStyle.border,'rgb(229, 185, 79)');
    await page.waitForTimeout(1250);
    assert.equal(await button.evaluate(node => node.classList.contains('is-dinged')),false,'click feedback clears after the animation');

    await page.mouse.move(0,0);
    await page.setViewportSize({width:390,height:844});
    const mobile = await page.locator('.sales-missing-rate-prompt').evaluate(node => {
      const rect=node.getBoundingClientRect(), parent=node.parentElement.getBoundingClientRect();
      const bell=node.querySelector('button').getBoundingClientRect(), labelNode=node.querySelector(':scope > span'), label=labelNode.getBoundingClientRect();
      return {left:rect.left,right:rect.right,parentLeft:parent.left,parentRight:parent.right,
        labelClientWidth:labelNode.clientWidth,labelScrollWidth:labelNode.scrollWidth,labelRight:label.right,bellLeft:bell.left,whiteSpace:getComputedStyle(node).whiteSpace};
    });
    assert(mobile.left >= mobile.parentLeft && mobile.right <= mobile.parentRight, 'mobile prompt stays inside the query action group');
    assert(mobile.labelScrollWidth <= mobile.labelClientWidth + 1, 'mobile prompt text wraps instead of overflowing');
    assert(mobile.labelRight <= mobile.bellLeft,'mobile prompt keeps text left of the bell');
    assert.equal(mobile.whiteSpace, 'normal');
    await page.emulateMedia({reducedMotion:'reduce'});
    const reducedMotion = await button.evaluate(node => ({bell:getComputedStyle(node.querySelector('svg')).animationName,
      particles:getComputedStyle(node,'::before').animationName}));
    assert.equal(reducedMotion.bell,'none');
    assert.equal(reducedMotion.particles,'none');
    assert.deepEqual(errors, []);
    console.log('PASS: missing-rate bell is a transparent yellow-orange icon beside the copy, with no container, and records a user behavior click.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;});
