const assert=require('assert');
const fs=require('fs');
const vm=require('vm');

const html=fs.readFileSync('web/index.html','utf8');
assert(html.includes('.sales-source-region-head { position:relative;display:flex;align-items:center;gap:10px;padding:18px 16px 10px;'));
assert(html.includes('.sales-source-grid { display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,280px),1fr));gap:16px;padding:0 16px 24px; }'));
function source(name){
  const match=html.match(new RegExp('(?:async )?function '+name+'\\([^]*?\\n}'));
  assert.ok(match,name);
  return match[0];
}

const regionButtons=[];
const regionSections=[];
const groupButtons=[];
const entered=[];
let fetchedUrl='';
let clearPosts=[];
let clearRenders=0;
const historyClearButton={disabled:false,addEventListener(type,handler){this.click=handler;}};
for(const region of ['*','华东','未归属']){
  regionButtons.push({dataset:{sourceRegionFilter:region},attributes:{},setAttribute(key,value){this.attributes[key]=value;},addEventListener(type,handler){this.click=handler;}});
}
for(const region of ['华东','未归属']){
  regionSections.push({dataset:{sourceRegion:region},hidden:false});
}
for(const name of ['Group A','厦门运价总群']){
  groupButtons.push({dataset:{sourceGroup:name},addEventListener(type,handler){this.click=handler;}});
}
const table={
  innerHTML:'',
  querySelectorAll(selector){ if(selector==='[data-source-region-filter]')return regionButtons;if(selector==='[data-source-region]')return regionSections;if(selector==='[data-source-group]')return groupButtons;return []; },
  querySelector(selector){ return selector==='[data-clear-source-history]'?historyClearButton:null; },
};
const storage=new Map();
const context={
  S:{auth:{user_id:'user-one'},sales:{loadRevision:7,queried:false}},
  URLSearchParams,
  localStorage:{getItem:key=>storage.has(key)?storage.get(key):null,setItem:(key,value)=>storage.set(key,String(value))},
  fetch:async url=>{fetchedUrl=String(url);return {json:async()=>({ok:true,data:{rows:[
    {name:'Group A',region:'华东',rates:2,space:3,latest:'2026-10-28 09:30:00'},
    {name:'厦门运价总群',region:'未归属',rates:1,space:0,latest:null},
  ],history:[{name:'Group A',region:'华东',rates:2,space:3,latest:'2026-10-28 09:30:00'}]}})};},
  $:id=>id==='table-container'?table:{innerHTML:''},
  currentCatTab:()=> 'group',
  salesRequestParams:()=>new URLSearchParams('group=target'),
  esc:value=>String(value),
  displayMinuteTime:value=>String(value||''),
  enterSourceGroup:name=>entered.push(name),
  postJSON:async(path,body)=>{clearPosts.push([path,body]);return {ok:true,cleared:1};},
  toast:(message,type)=>context.toastArgs=[message,type],
  console,
};
vm.createContext(context);
const start=html.indexOf('const SOURCE_GROUP_COLLATOR');
const end=html.indexOf('async function renderGroupCards',start);
assert.ok(start>=0&&end>start);
vm.runInContext(html.slice(start,end),context);
vm.runInContext(source('renderGroupCards'),context);
vm.runInContext(source('clearSourceGroupHistory'),context);

(async()=>{
  await context.renderGroupCards();
  assert.ok(table.innerHTML.includes('sales-source-recorded-title">目前已收录群展示</div>'));
  assert.ok(table.innerHTML.includes('sales-source-history-head"><span>历史选择</span>'));
  assert.match(table.innerHTML,/data-clear-source-history/);
  assert.ok(fetchedUrl.includes('group=target')===false,'source group overview must ignore the active group query filter');
  assert.ok(table.innerHTML.includes('Group A')&&table.innerHTML.includes('厦门运价总群'));
  assert.ok(table.innerHTML.includes('5 条')&&table.innerHTML.includes('1 条'));
  assert.ok(table.innerHTML.includes('最近收录消息：暂无消息时间'));
  assert.ok(table.innerHTML.includes('data-source-group="Group A"'));
  assert.ok(table.innerHTML.includes('>进入筛选</button>'));
  assert.ok(!table.innerHTML.includes('data-source-kind'));
  assert.ok(table.innerHTML.includes('华东')&&table.innerHTML.includes('未归属'));
  assert.ok(!table.innerHTML.includes('sales-source-actions'));
  assert.ok(!table.innerHTML.includes('收录条目数'));
  assert.equal(regionButtons.length,3);
  regionButtons[1].click();
  assert.equal(regionButtons[0].attributes['aria-pressed'],'false');
  assert.equal(regionButtons[1].attributes['aria-pressed'],'true');
  assert.equal(regionButtons[2].attributes['aria-pressed'],'false');
  assert.equal(regionSections[0].hidden,false);
  assert.equal(regionSections[1].hidden,true);
  assert.deepEqual(JSON.parse(storage.get('freightboard.sourceGroupRegions.user-one')),['华东']);
  regionButtons[2].click();
  assert.equal(regionButtons[1].attributes['aria-pressed'],'true');
  assert.equal(regionButtons[2].attributes['aria-pressed'],'true');
  assert.equal(regionSections[0].hidden,false);
  assert.equal(regionSections[1].hidden,false);
  assert.deepEqual(JSON.parse(storage.get('freightboard.sourceGroupRegions.user-one')),['华东','未归属']);
  regionButtons[0].click();
  assert.equal(regionButtons[0].attributes['aria-pressed'],'true');
  assert.equal(regionButtons[1].attributes['aria-pressed'],'false');
  assert.equal(regionButtons[2].attributes['aria-pressed'],'false');
  assert.equal(regionSections[0].hidden,false);
  assert.equal(regionSections[1].hidden,false);
  assert.deepEqual(JSON.parse(storage.get('freightboard.sourceGroupRegions.user-one')),[]);
  storage.set('freightboard.sourceGroupRegions.user-one',JSON.stringify(['华东']));
  await context.renderGroupCards();
  assert.ok(table.innerHTML.includes('Group A'));
  assert.doesNotMatch(table.innerHTML,/data-source-region="华东"[^>]* hidden/);
  assert.match(table.innerHTML,/data-source-region="未归属"[^>]* hidden/);
  groupButtons[0].click();
  assert.deepEqual(entered,['Group A']);
  assert.equal(typeof historyClearButton.click,'function');
  context.renderGroupCards=async()=>{clearRenders++;};
  await context.clearSourceGroupHistory();
  assert.deepEqual(clearPosts,[['/api/sales/groups/history/clear',{}]]);
  assert.equal(clearRenders,1);
  assert.deepEqual(context.toastArgs,['历史选择已清除','success']);
  console.log('PASS: source groups use remembered multi-select region filters, recent history and enter-filter actions');
})().catch(error=>{console.error(error);process.exitCode=1;});
