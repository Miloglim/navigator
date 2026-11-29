const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require('playwright');

const BASE='http://127.0.0.1:8795/';
const indexHtml=fs.readFileSync('web/index.html','utf8');
const accountHtml=fs.readFileSync('web/views/account.html','utf8');

function api(path){
  if(path==='/api/auth/status')return {ok:true,authenticated:true,auth_mode:'center',setup_required:false,features:{message_board:false},user:{user_id:'sales-account',role:'sales',views:['sales','account'],display_name:'销售测试'}};
  if(path==='/api/master')return {ok:true,ports:[],portGroups:[],carriers:[],routes:[],senders:[],portGroupIndex:{pol:{},pod:{}},groupFreq:[],senderFreq:[],carrierFreq:[]};
  if(path==='/api/bootstrap')return {ok:true,options:{rates:{},space:{}},operators:[],chatGroups:[],stats:{latestMessage:''}};
  if(path==='/api/account/profile')return {ok:true,data:{display_name:'销售测试',preferences:{routes:[],groups:[],ctypes:[],start_tab:'rates'}}};
  if(path==='/api/sales/port-habits')return {ok:true,data:{pol:[],pod:[],carrier:[]}};
  if(path==='/api/rates_grouped'||path==='/api/space_grouped')return {ok:true,total:0,groups:[],feedback_supported:false};
  if(path==='/api/queue-stats')return {ok:true,pending_awaiting:0,candidates_pending:0,sugg_awaiting:0};
  if(path==='/api/group-stats')return {ok:true,groups:[]};
  return {ok:true,data:{rows:[],groups:[],total:0},rows:[],groups:[],total:0};
}

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    const errors=[],restrictedCalls=[];
    page.on('pageerror',error=>errors.push(error.message));
    page.on('request',request=>{
      const path=new URL(request.url()).pathname;
      if(path.startsWith('/api/admin/')||path==='/api/publishers/accounts')restrictedCalls.push(path);
    });
    if(process.env.NAVIGATOR_LIVE_HTML!=='1')await page.route(BASE,route=>route.fulfill({contentType:'text/html',body:indexHtml}));
    await page.route('**/assets/views/account.html',route=>route.fulfill({contentType:'text/html',body:accountHtml}));
    await page.route('**/api/**',route=>route.fulfill({json:api(new URL(route.request().url()).pathname)}));
    await page.goto(BASE,{waitUntil:'domcontentloaded'});
    await page.waitForFunction(()=>typeof switchRole==='function');
    await page.evaluate(()=>switchRole('account'));
    await page.locator('#view-account #profile-content').waitFor({state:'attached'});
    const state=await page.evaluate(()=>{
      const tabs=document.querySelector('#view-account > .ops-tabs');
      const buttons=Array.from(tabs.querySelectorAll('button'));
      switchAccountTab('system');switchAccountTab('publishers');
      return {
        tabsHidden:tabs.hidden,
        buttons:buttons.map(button=>({tab:button.dataset.tab,hidden:button.hidden})),
        accountTab:S.accountTab,
        profile:document.getElementById('panel-profile').classList.contains('active'),
        system:document.getElementById('panel-system').classList.contains('active'),
        publishers:document.getElementById('panel-publishers').classList.contains('active'),
      };
    });
    assert.equal(state.tabsHidden,true,'sales account navigation is hidden');
    assert.deepEqual(state.buttons.filter(button=>['system','publishers'].includes(button.tab)).map(button=>button.hidden),[true,true]);
    assert.equal(state.accountTab,'profile');
    assert.equal(state.profile,true);
    assert.equal(state.system,false);
    assert.equal(state.publishers,false);
    assert.deepEqual(restrictedCalls,[],'sales account must not request admin or publisher APIs');
    assert.deepEqual(errors,[]);
    console.log('PASS: sales account view hides and cannot activate admin/publisher tabs.');
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
