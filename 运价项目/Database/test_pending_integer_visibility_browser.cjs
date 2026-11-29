const {chromium}=require('playwright');
const assert=require('assert');

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page=await browser.newPage({viewport:{width:1440,height:1000}});
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'networkidle'});
    const result=await page.evaluate(()=>{
      const host=document.createElement('div');
      host.innerHTML=fieldHtml({key:'transit_days',label:'T/T 航程（天）',type:'int'},{transit_days:'18-25'});
      const input=host.querySelector('input');
      return {type:input.type,value:input.value,inputmode:input.inputMode};
    });
    assert.equal(result.type,'text');
    assert.equal(result.value,'18-25');
    assert.equal(result.inputmode,'numeric');
    const unresolved=await page.evaluate(()=>{
      const base={kind:'rates',review_status:'awaiting',check_status:'passed',resolved:{},warnings:[],edit_log:'',created_at:'2026-10-31 10:00:00',
        payload:{起运港:'Qingdao',目的港:'Chittagong',船司:'MCC',柜型:'20GP',海运费USD:'2800',币种:'USD',有效期起:'2026-10-01',有效期止:'2026-11-08',消息ID:'msg-test',来源群:'测试群',发送人:'测试员',消息时间:'2026-10-31 09:00:00'},errors:[]};
      const gp={...base,id:99999,payload:{...base.payload,柜型:'40GP',海运费USD:'3550'}};
      const bad={...base,id:99997,check_status:'failed',payload:{...base.payload,柜型:'40OT',海运费USD:'3660'},errors:[{field:'柜型',input:'40OT',msg:'柜型只四档：20GP / 40HQ/HC / 40NOR / 45HQ/HC'}]};
      const html=pdGroupCardHtml([{...base,id:99998},gp,bad]);
      const host=document.createElement('div');host.innerHTML=html;
      return {unresolvedRows:host.querySelectorAll('.pd-unresolved-row').length,rateRows:host.querySelectorAll('tr[data-rate-ids]').length,text:host.textContent};
    });
    assert.equal(unresolved.rateRows,2,'40GP and 40HC must render as separate price rows in the shared 40HQ/HC bucket');
    assert.equal(unresolved.unresolvedRows,1,'truly unsupported container rows must remain visible');
    assert(unresolved.text.includes('柜型未识别'));
    assert(unresolved.text.includes('40GP'));
    assert(unresolved.text.includes('40OT'));
    assert(unresolved.text.includes('$3550'), JSON.stringify(unresolved));
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exit(1)});
