const assert = require('node:assert/strict');
const {chromium} = require('playwright');

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport: {width: 1280, height: 800}});
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route('**/api/item-feedback?**', route => route.fulfill({json:{ok:true,data:{item:{price_usd:'100',pol:'Shanghai',pod:'Mundra',carrier:'OOCL',valid_from:'2026-11-02',valid_to:'2026-11-07'},feedback:[]}}}));
    await page.goto('http://127.0.0.1:8795/', {waitUntil: 'domcontentloaded'});
    await page.waitForFunction(() => typeof quoteRow === 'function');
    const before = await page.evaluate(() => {
      const host = document.createElement('div');
      host.id = 'feedback-style-fixture';
      host.style.cssText = 'position:fixed;left:20px;top:20px;background:#fff;padding:16px;z-index:99999';
      host.innerHTML = '<div class="sales-rate-actions"><button class="sales-disclosure sales-feedback-button" type="button" aria-label="修改订正" title="修改订正"><span class="sales-feedback-label" aria-hidden="true"><span>修改</span><span>订正</span></span></button><button class="sales-disclosure sales-space-detail-button" type="button">详情</button></div>';
      const salesView=document.getElementById('view-sales');
      if(salesView){salesView.hidden=false;salesView.classList.add('active');salesView.style.display='block';}
      (salesView || document.body).appendChild(host);
      const button = host.querySelector('button');
      const style = getComputedStyle(button);
      const detail = host.querySelector('.sales-space-detail-button');
      const detailStyle = getComputedStyle(detail);
      return {
        style: {background:style.backgroundColor,border:style.borderColor,opacity:style.opacity,width:style.width,height:style.height},
        detail: {background:detailStyle.backgroundColor,border:detailStyle.borderColor,color:detailStyle.color},
        labels:Array.from(button.querySelectorAll('.sales-feedback-label span'),node=>node.textContent),
        direction:getComputedStyle(button.querySelector('.sales-feedback-label')).flexDirection,
        whiteSpace:getComputedStyle(button.querySelector('.sales-feedback-label')).whiteSpace,
      };
    });
    const actionAlignment = await page.evaluate(() => {
      const view=document.getElementById('view-sales');
      const host=document.createElement('div');
      host.id='rate-action-alignment-fixture';
      host.style.cssText='position:fixed;left:10px;top:120px;width:760px;background:#fff;z-index:99999';
      const cells=Array.from({length:12},(_,i)=>'<td>'+i+'</td>').join('');
      host.innerHTML='<table class="data-table sales-rate-table"><tbody><tr class="qrow"><td class="quote-pick-cell"></td>'+cells+'<td class="rate-action-cell"><div class="sales-rate-actions"><button class="sales-disclosure" type="button"><span class="sales-disclosure-arrow">▸</span>详情</button><button class="sales-disclosure sales-feedback-button" type="button"><span class="sales-feedback-label"><span>修改</span><span>订正</span></span></button><button class="sales-disclosure sales-feedback-cancel" type="button" hidden>×</button></div></td></tr></tbody></table>';
      view.appendChild(host);
      const cell=host.querySelector('.rate-action-cell').getBoundingClientRect();
      const button=host.querySelector('.sales-feedback-button').getBoundingClientRect();
      const actions=getComputedStyle(host.querySelector('.sales-rate-actions'));
      return {gap:cell.right-button.right,paddingRight:getComputedStyle(host.querySelector('.rate-action-cell')).paddingRight,justify:actions.justifyContent};
    });
    await page.locator('#feedback-style-fixture .sales-feedback-button').hover();
    await page.waitForTimeout(180);
    const hovered = await page.locator('#feedback-style-fixture .sales-feedback-button').evaluate(button => {
      const style=getComputedStyle(button);
      return {background:style.backgroundColor,border:style.borderColor,opacity:style.opacity};
    });
    await page.locator('#feedback-style-fixture .sales-space-detail-button').hover();
    await page.waitForTimeout(180);
    const detailHovered = await page.locator('#feedback-style-fixture .sales-space-detail-button').evaluate(button => {
      const style=getComputedStyle(button);
      return {background:style.backgroundColor,border:style.borderColor,color:style.color};
    });
    assert.deepEqual(before.labels,['修改','订正']);
    assert.equal(before.direction,'column','feedback label must render as two lines');
    assert.equal(before.style.width,'30px','feedback button keeps the compact table-action width');
    assert.equal(before.style.height,'28px','feedback button keeps the compact table-action height');
    assert.equal(before.whiteSpace,'nowrap','feedback label must not auto-wrap beyond its two fixed lines');
    assert.equal(before.style.background,'rgb(255, 244, 223)');
    assert.equal(before.style.border,'rgb(232, 184, 95)');
    assert.equal(before.style.opacity,'0.72','feedback button starts in a pale translucent state');
    assert.equal(actionAlignment.gap,6,'feedback action must keep a balanced inset from the row border');
    assert.equal(actionAlignment.paddingRight,'6px','operation cell must reserve a balanced right inset');
    assert.equal(actionAlignment.justify,'flex-end','operation actions must align to the right edge');
    assert.deepEqual(hovered,{background:before.style.background,border:before.style.border,opacity:'1'},'hover restores the feedback button original colors');
    assert.notEqual(detailHovered.background,before.detail.background,'detail button gains a hover background');
    assert.notEqual(detailHovered.border,before.detail.border,'detail button gains a hover border');
    assert.notEqual(detailHovered.color,before.detail.color,'detail button gains a hover text color');
    await page.evaluate(() => {
      const button=document.querySelector('#feedback-style-fixture .sales-feedback-button');
      setFeedbackButtonState(button,true);
    });
    await page.waitForTimeout(180);
    const editing = await page.evaluate(() => {
      const button=document.querySelector('#feedback-style-fixture .sales-feedback-button');
      const style=getComputedStyle(button), label=button.querySelector('.sales-feedback-label');
      return {background:style.backgroundColor,border:style.borderColor,labels:Array.from(label.children).map(node=>node.textContent),direction:getComputedStyle(label).flexDirection};
    });
    assert.equal(editing.background,'rgb(234, 247, 237)','editing uses the pale green confirm state');
    assert.equal(editing.border,'rgb(139, 201, 156)');
    assert.deepEqual(editing.labels,['确定','保存']);
    assert.equal(editing.direction,'column','editing state keeps the compact two-line label');
    const guided = await page.evaluate(async () => {
      const authModal=document.getElementById('auth-modal'); if(authModal)authModal.hidden=true;
      const salesView=document.getElementById('view-sales');
      const wrap=document.createElement('div');
      wrap.id='feedback-flow-fixture';
      wrap.innerHTML='<table><tbody><tr class="qrow"><td id="feedback-price-target" data-feedback-field="price_usd"><span class="val">$100</span></td><td id="feedback-valid-to-target" data-feedback-field="valid_to"><span class="val">2026-11-07</span></td></tr><tr class="drow"><td><div class="feedback-editor-host" id="feedback-flow-host"></div></td></tr></tbody></table>';
      salesView.appendChild(wrap);
      const button=document.createElement('button');
      button.className='sales-disclosure sales-feedback-button';
      button.innerHTML='<span class="sales-feedback-label"><span>修改</span><span>订正</span></span>';
      button.onclick=submitItemFeedback;
      wrap.appendChild(button);
      const cancel=document.createElement('button');
      cancel.className='sales-disclosure sales-feedback-cancel';
      cancel.type='button'; cancel.hidden=true; cancel.textContent='×'; cancel.onclick=cancelItemFeedback;
      wrap.appendChild(cancel);
      await startFeedbackEditor(button,wrap.querySelector('#feedback-flow-host'),[['40HQ/HC','frt_flow']],null);
      const target=wrap.querySelector('#feedback-price-target'), style=getComputedStyle(button);
      return {hostHtml:wrap.querySelector('#feedback-flow-host').innerHTML,targetClass:target.className,
        background:style.backgroundColor,labels:Array.from(button.querySelectorAll('.sales-feedback-label span'),node=>node.textContent),
        cancelHidden:cancel.hidden};
    });
    assert.equal(guided.hostHtml,'','the old correction form must not render in the detail area');
    assert.match(guided.targetClass,/feedback-edit-target/);
    assert.match(guided.targetClass,/feedback-guide-pulse/,'editable fields receive the one-shot highlight');
    assert.equal(guided.background,'rgb(234, 247, 237)');
    assert.deepEqual(guided.labels,['确定','保存']);
    assert.equal(guided.cancelHidden,true,'unchanged edit mode hides the redundant discard control');
    await page.waitForTimeout(1100);
    const pulseCleared = await page.locator('#feedback-price-target').evaluate(target => !target.classList.contains('feedback-guide-pulse'));
    assert.equal(pulseCleared,true,'the guidance highlight runs once and clears itself');
    await page.locator('#feedback-price-target').click();
    const inlineInput=page.locator('#feedback-price-target input.feedback-inline-input');
    await inlineInput.fill('90');
    assert.equal(await page.locator('#feedback-flow-fixture .sales-feedback-cancel').isVisible(),true,'discard control appears after a real edit');
    await inlineInput.fill('100');
    assert.equal(await page.locator('#feedback-flow-fixture .sales-feedback-cancel').isHidden(),true,'reverting to the original value hides the discard control again');
    assert.match(await page.locator('#feedback-valid-to-target').getAttribute('class'),/feedback-edit-target/,'validity end is directly editable in correction mode');
    await page.evaluate(async () => editFeedbackTarget(document.querySelector('#feedback-valid-to-target')));
    const dateInput=page.locator('#feedback-valid-to-target input.feedback-inline-input');
    assert.equal(await dateInput.getAttribute('type'),'date','validity correction uses a date input');
    await dateInput.fill('2026-11-03');
    await page.locator('#feedback-flow-fixture .sales-feedback-cancel').click();
    const exited = await page.evaluate(() => {
      const button=document.querySelector('#feedback-flow-fixture .sales-feedback-button');
      const cancel=document.querySelector('#feedback-flow-fixture .sales-feedback-cancel');
      return {labels:Array.from(button.querySelectorAll('.sales-feedback-label span'),node=>node.textContent),
        editing:button.dataset.editing,cancelHidden:cancel.hidden,active:Boolean(activeFeedbackEditor)};
    });
    assert.deepEqual(exited.labels,['修改','订正']);
    assert.equal(exited.editing,'0');
    assert.equal(exited.cancelHidden,true);
    assert.equal(exited.active,false,'discard exits edit mode completely');
    await page.evaluate(async () => {
      const wrap=document.querySelector('#feedback-flow-fixture');
      await startFeedbackEditor(wrap.querySelector('.sales-feedback-button'),wrap.querySelector('#feedback-flow-host'),[['40HQ/HC','frt_flow']],null);
    });
    await page.locator('#feedback-flow-fixture .sales-feedback-button').click();
    const unchangedExit = await page.evaluate(() => ({active:Boolean(activeFeedbackEditor),
      labels:Array.from(document.querySelectorAll('#feedback-flow-fixture .sales-feedback-label span'),node=>node.textContent),
      cancelHidden:document.querySelector('#feedback-flow-fixture .sales-feedback-cancel').hidden,
      toast:document.querySelector('#toast').innerText}));
    assert.equal(unchangedExit.active,false,'confirm with no edits exits instead of trapping the user');
    assert.deepEqual(unchangedExit.labels,['修改','订正']);
    assert.equal(unchangedExit.cancelHidden,true);
    assert.match(unchangedExit.toast,/已退出修改订正/);

    const mobile = await browser.newPage({viewport: {width: 390, height: 844}});
    await mobile.route('https://fonts.googleapis.com/**', route => route.abort());
    await mobile.route('https://fonts.gstatic.com/**', route => route.abort());
    await mobile.goto('http://127.0.0.1:8795/', {waitUntil: 'domcontentloaded'});
    await mobile.waitForFunction(() => typeof quoteRow === 'function');
    const mobileFit = await mobile.evaluate(() => {
      const salesView=document.getElementById('view-sales');
      if(salesView){salesView.hidden=false;salesView.classList.add('active');salesView.style.display='block';}
      const host=document.createElement('div');
      host.id='feedback-mobile-fixture';
      host.innerHTML='<button class="sales-disclosure sales-feedback-button" type="button" data-editing="1"><span class="sales-feedback-label"><span>确定</span><span>保存</span></span></button>';
      (salesView || document.body).appendChild(host);
      const button=host.querySelector('button'), rect=button.getBoundingClientRect(), style=getComputedStyle(button);
      return {left:rect.left,right:rect.right,width:rect.width,height:rect.height,clientHeight:button.clientHeight,scrollHeight:button.scrollHeight,background:style.backgroundColor};
    });
    assert.equal(mobileFit.width,30);
    assert.equal(mobileFit.height,28);
    assert(mobileFit.left >= 0 && mobileFit.right <= 390,'mobile action remains inside the viewport');
    assert(mobileFit.scrollHeight <= mobileFit.clientHeight,'the two-line label does not overflow the compact button');
    assert.equal(mobileFit.background,'rgb(234, 247, 237)');
    await mobile.close();
    console.log('PASS: feedback action is compact, amber-to-green, and edits fields in place with a one-shot guided highlight on desktop and mobile.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;});
