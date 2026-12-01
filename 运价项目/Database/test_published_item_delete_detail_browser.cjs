const {chromium}=require('playwright');
const assert=require('assert');

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    await page.route('**/api/item-feedback?**',route=>route.fulfill({json:{ok:true,data:{item:{price_usd:'3500',pol:'Qingdao',pod:'Bangalore',carrier:'KMTC',valid_from:'2026-11-30',valid_to:'2026-12-06'},feedback:[]}}}));
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'networkidle'});
    await page.evaluate(()=>{
      S.auth={user_id:'delete-detail-fixture',role:'sales',views:['sales']};
      S.role='sales';
      S.sales.feedbackEnabled=true;
      applyAccountAccess();
      $('auth-modal').hidden=true;
      $('tutorial-launch').hidden=true;
      switchRole('sales');
      $('sales-table-wrap').hidden=false;
      const q={entry_id:'rate-delete-1',content_key:'quote-delete-1',carrier:'KMTC',pol:'Qingdao',pod:'Bangalore',
        etd:'2026-12-06',valid_from:'2026-11-30',valid_to:'2026-12-06',cab:{'40HQ/HC':'3500'},
        cab_entry_id:{'40HQ/HC':'rate-delete-1'},source_group:'测试群',sender:'航管',message_time:'2026-11-30 18:38:00'};
      S.sales.groups=[{current:q,history:[]}];
      $('table-container').innerHTML='<table class="data-table sales-rate-table"><tbody>'+quoteRow(q,0,false,'0-c',['40HQ/HC'],0,null)+detailRow(q,0,false,'0-c')+'</tbody></table>';
    });
    const row=page.locator('#table-container .qrow');
    assert.equal(await row.locator('.sales-item-delete-button').count(),0,'row actions no longer contain a delete shortcut');
    assert.equal(await row.locator('.sales-feedback-button').count(),1,'correction remains available in row actions');
    await row.locator('button[data-did="0-c"]').click();
    const header=page.locator('#table-container .sales-local-rate-detail .company-detail-header');
    const deleteButton=header.locator('.sales-item-delete-button');
    assert(await deleteButton.isHidden(),'delete stays hidden when details open normally');
    await row.locator('.sales-feedback-button').click();
    await page.waitForFunction(()=>{const b=document.querySelector('#table-container .sales-local-rate-detail .sales-item-delete-button');return b&&!b.hidden});
    assert(await deleteButton.isVisible(),'delete appears after correction mode starts');
    const layout=await header.evaluate(node=>{
      const actions=node.querySelector('.sales-detail-header-actions');
      const del=actions.querySelector('.sales-item-delete-button');
      const close=actions.querySelector('.company-detail-close');
      const d=del.getBoundingClientRect(),c=close.getBoundingClientRect(),h=node.getBoundingClientRect();
      const a=actions.getBoundingClientRect();
      return {inside:a.left>=h.left-1&&a.right<=h.right+1,rightInset:Math.round(h.right-a.right),deleteBeforeClose:d.left<c.left,aligned:Math.abs((d.top+d.height/2)-(c.top+c.height/2))<2};
    });
    assert(layout.inside&&layout.rightInset<=16&&layout.deleteBeforeClose&&layout.aligned,`delete sits in the top-right action group: ${JSON.stringify(layout)}`);
    await page.locator('#table-container .sales-local-rate-detail').screenshot({path:'.work/delete-in-correction-detail.png'});
    await row.locator('.sales-feedback-button').click();
    await page.waitForTimeout(50);
    assert(await deleteButton.isHidden(),'leaving correction mode hides delete again');
    console.log('PASS: delete moves from row actions into the correction detail header and hides on exit.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
