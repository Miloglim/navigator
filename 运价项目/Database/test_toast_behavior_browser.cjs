const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require('playwright');

const html=fs.readFileSync('web/index.html','utf8');
const BASE='http://127.0.0.1:8795/';

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1200,height:800}});
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    if(process.env.NAVIGATOR_LIVE_HTML!=='1')await page.route(BASE,route=>route.fulfill({contentType:'text/html',body:html}));
    await page.route('**/api/**',route=>route.fulfill({json:{ok:true,data:{rows:[],groups:[]},rows:[],groups:[]}}));
    await page.goto(BASE,{waitUntil:'domcontentloaded'});
    await page.waitForFunction(()=>typeof toast==='function');
    const result=await page.evaluate(()=>{
      const original=window.setTimeout;
      const delays=[];
      window.setTimeout=(callback,delay)=>{delays.push(delay);return original(callback,delay);};
      toast('内询单和船司线上查价只支持标准港口名称，请改填标准港口：深圳','warning');
      const warningClass=document.getElementById('toast').className;
      const warningBackground=getComputedStyle(document.getElementById('toast')).backgroundColor;
      toast('重试测试','error',()=>{});
      return {warningClass,warningBackground,delays};
    });
    assert.match(result.warningClass,/warning/);
    assert.notEqual(result.warningBackground,'rgb(232, 97, 77)');
    assert.deepEqual(result.delays,[5000,5000],'warning and retry toasts both use the five-second timeout');
    assert.deepEqual(errors,[]);
    console.log('PASS: standard-port warning is yellow and all toasts use a five-second timeout.');
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
