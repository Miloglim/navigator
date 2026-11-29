const {chromium}=require('playwright');
const assert=require('assert');
const fs=require('fs');

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    fs.mkdirSync('.work/carrier-persistent-list',{recursive:true});
    const page=await browser.newPage({viewport:{width:1440,height:1000}});
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'networkidle'});
    await page.evaluate(()=>{
      S.auth={user_id:'fixture',role:'sales',views:['sales']};
      S.role='sales';
      S.master={ports:[],port_groups:[],routes:[],carriers:[],groups:[]};
      S.carrierList=['CMA','COSCO','MAERSK','MSC','ONE','ZIM','OOCL','EMC','HPL','YML']
        .map((name,index)=>({n:name,c:'C'+index,e:name,a:'',o:''}));
      S.carrierIdx=new Map(S.carrierList.map(carrier=>[foldKey(carrier.n),carrier.n]));
      applyAccountAccess();
      const auth=$('auth-modal');if(auth)auth.hidden=true;
      switchRole('sales');
      const table=$('sales-table-wrap');if(table)table.hidden=false;
      S.sales.carrierTags=[];S.sales.carrier='';renderTags('carrier');
      realtimeQueryState().carrierTags=[];renderRealtimeTags('carrier');
    });

    async function exercise(inputSelector, tagSelector, stateKind, screenshot){
      await page.locator(inputSelector).click();
      assert.equal(await page.locator('#ac-pop').isVisible(),true,'carrier list opens from the field');
      const scrollbars=await page.evaluate(()=>Object.fromEntries(['#sales-query-rail','#sales-search-hero','#filter-panel','.tagbox','#ac-pop'].map(selector=>{
        const el=document.querySelector(selector),style=getComputedStyle(el);
        return [selector,{width:style.scrollbarWidth,overflowY:style.overflowY}];
      })));
      Object.entries(scrollbars).forEach(([selector,style])=>assert.equal(style.width,'none',selector+' hides its scrollbar'));
      assert.equal(scrollbars['#ac-pop'].overflowY,'auto','carrier list remains scrollable without a visible scrollbar');
      const firstName=(await page.locator('#ac-pop li').first().locator('.ac-option-copy').textContent()).trim();
      await page.locator('#ac-pop li').first().click();
      assert.equal(await page.locator('#ac-pop').isVisible(),true,'carrier list stays open after one selection');
      assert.equal(await page.locator(tagSelector+' .tag-chip').count(),1,'first carrier becomes a tag');
      assert.equal(await page.locator('#ac-pop li.selected').count(),1,'selected carrier remains visible in the list');
      assert.equal((await page.locator('#ac-pop li.selected .ac-check').textContent()).trim(),'✓','selected carrier uses a right-side check mark');
      assert.equal(await page.locator('#ac-pop input[type="checkbox"]').count(),0,'carrier list has no checkbox controls');

      const secondName=(await page.locator('#ac-pop li').nth(1).locator('.ac-option-copy').textContent()).trim();
      await page.locator('#ac-pop li').nth(1).click();
      assert.equal(await page.locator('#ac-pop').isVisible(),true,'carrier list stays open for repeated multi-select');
      assert.equal(await page.locator(tagSelector+' .tag-chip').count(),2,'two carriers become tags');
      assert.equal(await page.locator('#ac-pop li.selected').count(),2,'both selected carriers remain checked');
      const selectedState=await page.evaluate(kind=>kind==='main'?S.sales.carrier:realtimeQueryState().carrier,stateKind);
      assert.equal(selectedState,[firstName,secondName].join(','),'selected carriers sync to query state');
      await page.screenshot({path:'.work/carrier-persistent-list/'+screenshot+'-open.png',fullPage:true});

      await page.locator('#ac-pop li.selected').first().click();
      assert.equal(await page.locator('#ac-pop').isVisible(),true,'clicking a checked carrier keeps the list open');
      assert.equal(await page.locator(tagSelector+' .tag-chip').count(),1,'clicking a checked carrier removes it');
      const toggledState=await page.evaluate(kind=>kind==='main'?S.sales.carrier:realtimeQueryState().carrier,stateKind);
      assert.equal(toggledState,secondName,'query state follows carrier deselection');

      await page.locator('#table-title').click();
      assert.equal(await page.locator('#ac-pop').isVisible(),false,'outside interaction closes the carrier list');
    }

    await exercise('#sf-carrier','#tags-carrier','main','main');
    await page.evaluate(()=>{
      const details=$('company-realtime-controls');
      details.hidden=false;
      details.open=true;
      onRealtimeToggle(details);
    });
    await exercise('#realtime-carrier','#realtime-carrier-tags','realtime','realtime');
    console.log('PASS: both carrier fields stay open for repeated multi-select, toggle checked values, and close on outside interaction.');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
