const {chromium}=require('playwright');
const fs=require('fs');
const assert=require('assert');

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const token=fs.readFileSync('token_manual.txt','utf8').trim();
    const page=await browser.newPage({viewport:{width:1440,height:1000}});
    const errors=[];page.on('pageerror',error=>errors.push(error.message));
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'domcontentloaded'});
    await page.waitForFunction(()=>typeof loadPending==='function');
    const result=await page.evaluate(async token=>{
      const nativeFetch=window.fetch.bind(window);
      window.fetch=(input,init={})=>{
        const headers=new Headers(init.headers||{});
        headers.set('x-push-token',token);
        return nativeFetch(input,{...init,headers});
      };
      S.auth={user_id:'transport-extension-browser',role:'ops',views:['ops']};
      S.role='ops';applyAccountAccess();$('auth-modal').hidden=true;
      await switchRole('ops');
      for(let i=0;i<50&&!document.querySelector('#pd-id-query');i++)await new Promise(resolve=>setTimeout(resolve,100));
      $('pd-id-query').value='msgG9V13fpSL81vU5QrhPp61A==';PD.page=1;await loadPending();PD.view=PD_VIEW_ENTRIES;renderPending(PD.data);
      const sampleRows=Object.values(PD.byid).filter(row=>String((row.payload||{})['消息ID']||'')==='msgG9V13fpSL81vU5QrhPp61A==');
      const sample={pendingText:$('pd-cards').innerText,count:document.querySelectorAll('.pd-entry-row').length,hasChoice:typeof pdPriceExtensionHtml==='function',groupHtml:pdSourceGroupHtml(sampleRows,'sample-group')};
      const company=companyRateDetails({product_id:1,carrier_info:{carrier_code:'CULINES'},from_terminal_info:{terminal_en_name:'Dalian'},to_terminal_info:{terminal_en_name:'Chittagong'},valid_from:1790812800000,valid_to:1793491200000,business_update_date:1791535440000,via_way_name:'直达',route:'东南亚',comments_list:[]});
      return {sample,companyText:company};
    },token);
    assert(!result.sample.pendingText.includes('沿用待确认')&&!result.sample.pendingText.includes('沿用上一期'),'pending rows no longer show price-extension badges');
    assert(!result.sample.hasChoice&&!result.sample.groupHtml.includes('一键全选'),'pending page no longer exposes candidate selection controls');
    assert(result.companyText.includes('<strong>运输方式：</strong><span>DIRECT</span>'),'company detail shows DIRECT in transport mode');
    assert.deepEqual(errors,[]);
    console.log('PASS: formal browser has no price-extension controls and company DIRECT transport mode still renders.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
