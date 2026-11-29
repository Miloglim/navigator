const assert=require('node:assert/strict');
const path=require('node:path');
const {chromium}=require('playwright');

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    const errors=[]; page.on('pageerror',error=>errors.push(error.message));
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'domcontentloaded'});
    await page.waitForFunction(()=>typeof pdGroupCardHtml==='function'&&typeof pdBindGroup==='function');
    await page.evaluate(()=>{
      S.auth={user_id:'price-highlight-test',display_name:'测试航管',role:'operator',views:['sales','ops','account']};
      document.getElementById('auth-modal').hidden=true;
      if(!document.getElementById('pd-cards')) document.body.insertAdjacentHTML('beforeend','<div id="pd-cards"></div>');
      const base={
        kind:'rates',check_status:'passed',review_status:'awaiting',errors:[],warnings:[],action:'new',_gkey:'price-highlight-group',
        resolved:{起运港:'Shanghai',目的港:'Santos',船司:'MSC'},
        payload:{消息ID:'msg-price-highlight',起运港:'Shanghai',目的港:'Santos',船司:'MSC',航线:'南美东',币种:'USD',
          有效期起:'2026-11-01',有效期止:'2026-11-08',船期ETD:'2026-11-03',目免:'14',来源群:'测试群',发送人:'测试员',
          消息原文:'Shanghai to Santos\n20GP USD 2,800\n40HQ USD 3,600\n20GP repeat USD 2,800\nLocal fee: USD 280'},
      };
      const rows=[
        {...base,id:101,payload:{...base.payload,柜型:'20GP',海运费USD:'2800'}},
        {...base,id:102,payload:{...base.payload,柜型:'40HQ/HC',海运费USD:'3600'}},
      ];
      PD.byid={101:rows[0],102:rows[1]};PD.groups={[rows[0]._gkey]:rows};PD.cur=rows[0]._gkey;
      const box=$('pd-cards');box._grp=false;box.innerHTML=pdGroupCardHtml(rows);pdBindGroup();
    });
    assert.equal(await page.locator('.pd-price-match').count(),2,'each price exposes its own source locator');
    assert.deepEqual(await page.locator('.pd-graw .pd-number-unmatched').allTextContents(),['20','40','20','280'],'unmatched numbers are marked red directly in the source');
    assert.equal(await page.locator('.pd-unmatched-number').count(),0,'separate unmatched-number chips are removed');
    await page.locator('[data-pd-price-rid="101"]').click();
    await page.waitForFunction(()=>document.querySelectorAll('.pd-graw mark.pd-price-hit').length===2);
    assert.deepEqual(await page.locator('.pd-graw mark.pd-price-hit').allTextContents(),['2,800','2,800']);
    assert.deepEqual(await page.locator('.pd-graw .pd-number-unmatched').allTextContents(),['20','40','20','280']);
    assert.equal(await page.locator('#pd-gedit-101').isVisible(),true,'single click highlights and opens the editor');
    assert.equal(await page.locator('[data-pd-price-rid="101"]').getAttribute('aria-pressed'),'true');

    await page.locator('[data-pd-price-rid="102"]').click();
    await page.waitForFunction(()=>document.querySelectorAll('.pd-graw mark.pd-price-hit').length===1&&document.querySelector('.pd-graw mark.pd-price-hit')?.textContent==='3,600');
    assert.deepEqual(await page.locator('.pd-graw .pd-number-unmatched').allTextContents(),['20','40','20','280']);
    assert.equal(await page.locator('[data-pd-price-rid="101"]').getAttribute('aria-pressed'),'false');
    assert.equal(await page.locator('[data-pd-price-rid="102"]').getAttribute('aria-pressed'),'true');
    assert.equal(await page.locator('#pd-gedit-102').isVisible(),true,'the newly clicked price opens its own editor');
    assert.equal(await page.locator('#pd-gedit-101').isVisible(),false,'opening another price follows the existing single-editor rule');

    await page.locator('[data-pd-price-rid="101"]').focus();
    await page.keyboard.press('Enter');
    await page.waitForFunction(()=>document.querySelectorAll('.pd-graw mark.pd-price-hit').length===2&&document.querySelector('.pd-graw mark.pd-price-hit')?.textContent==='2,800');
    assert.equal(await page.locator('#pd-gedit-101').isVisible(),true,'keyboard activation also opens the editor');
    assert.deepEqual(errors,[]);
    await page.screenshot({path:path.join(__dirname,'.work','pending-price-highlight.png'),fullPage:false});
    console.log('PASS: clicking a pending price opens its editor and highlights matching amounts in the source text.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error.stack||error);process.exitCode=1;});
