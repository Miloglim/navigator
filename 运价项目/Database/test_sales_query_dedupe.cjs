const {chromium}=require('playwright');
const assert=require('assert');
const fs=require('fs');
const path=require('path');

(async()=>{
  const source=fs.readFileSync(path.join(__dirname,'web','index.html'),'utf8');
  assert(source.includes('SALES_AUTO_SEARCH_DEBOUNCE_MS = 420'),'automatic sales searches use a debounce window');
  assert(source.includes('performSalesSearch(false)'),'automatic filter changes do not record intentional searches');
  assert(source.includes("salesSearch({auto:true})"),'filter mutation paths use the automatic search coordinator');

  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1280,height:800}});
    await page.route('**/api/**',route=>route.fulfill({status:200,contentType:'application/json',body:'{"ok":true,"data":{}}'}));
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'domcontentloaded'});
    await page.evaluate(()=>{
      S.auth={user_id:'fixture-query-dedupe',role:'sales',views:['sales']};
      S.role='sales';
      S.sales.polTags=['Ningbo'];
      S.sales.podTags=['Nhava Sheva'];
      S.sales.queried=true;
      $('sf-pol').value='Qingdao';
      window.__salesSearchCalls=[];
      salesLoad=({intentional=false}={})=>{window.__salesSearchCalls.push({intentional,queryId:S.sales.queryId});};
      startCompanyLookups=()=>{};
      salesSearch({auto:true});
      salesSearch({auto:true});
      salesSearch({auto:true});
    });
    await page.waitForTimeout(650);
    let calls=await page.evaluate(()=>window.__salesSearchCalls);
    assert.equal(calls.length,1,'rapid automatic searches collapse to one load');
    assert.equal(calls[0].intentional,false,'automatic selection loads are not counted as intentional searches');
    assert.equal(await page.locator('#sf-pol').inputValue(),'Qingdao','automatic search does not commit another field still being edited');
    assert.deepEqual(await page.evaluate(()=>S.sales.polTags),['Ningbo'],'automatic search only uses already committed filter chips');

    await page.evaluate(()=>{
      salesSearch({auto:true});
      salesSearch();
    });
    await page.waitForTimeout(50);
    calls=await page.evaluate(()=>window.__salesSearchCalls);
    assert.equal(calls.length,2,'explicit query replaces the pending automatic load');
    assert.equal(calls[1].intentional,true,'explicit query remains an intentional load');
    assert.equal(await page.locator('#sf-pol').inputValue(),'','explicit query commits the finished filter input');
    assert.deepEqual(await page.evaluate(()=>S.sales.polTags),['Ningbo','Qingdao'],'explicit query keeps the finished filter');
    await page.waitForTimeout(500);
    assert.equal((await page.evaluate(()=>window.__salesSearchCalls)).length,2,'cancelled automatic query does not run later');

    await page.evaluate(()=>{window.__salesSearchCalls=[];salesSearch();salesSearch();});
    assert.equal((await page.evaluate(()=>window.__salesSearchCalls)).length,2,'explicit queries are not blocked for manual refresh');
    console.log('PASS: sales filter changes coalesce while explicit queries preserve intentional behavior.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
