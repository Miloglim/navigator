const assert=require('assert');
const fs=require('fs');
const vm=require('vm');

const html=fs.readFileSync('web/index.html','utf8');
assert.ok(!html.includes('来源群页面仅管理员可见'));
assert.match(html,/sourceGroupTab\.hidden=!canView\('sales'\)/);
assert.ok(html.includes('class="sales-source-filter"'));
assert.ok(html.includes('data-source-region-filter="'));
assert.ok(html.includes("SOURCE_GROUP_REGION_STORAGE_PREFIX = 'freightboard.sourceGroupRegions.'"));
assert.ok(html.includes('function sourceGroupRegionFilters(sections)'));
assert.ok(html.includes('function saveSourceGroupRegionFilters(regions)'));
assert.ok(html.includes('class="sales-source-history-head"><span>历史选择</span>'));
assert.ok(html.includes('data-clear-source-history'));
assert.ok(html.includes('async function clearSourceGroupHistory()'));
assert.ok(html.includes('class="sales-source-enter"'));
assert.ok(html.includes('id="sales-group-scope"'));
assert.ok(!html.includes('>群范围查询<'));
assert.ok(html.includes('class="sales-group-scope-label">群聊筛选中</span>'));
assert.ok(html.includes('class="sales-group-scope-help">仅显示该来源群报价</span>'));
assert.ok(html.includes('.sales-group-scope-copy { display:flex;align-items:center;gap:7px;flex:0 1 auto;'));
assert.ok(html.includes('<button type="button" onclick="clearSourceGroupScope()" aria-label="退出群范围" title="退出群范围">×</button>'));
assert.ok(html.indexOf('id="table-title"') < html.indexOf('id="sales-group-scope"'));
assert.ok(html.indexOf('id="sales-group-scope"') < html.indexOf('id="company-rate-results"'));
assert.ok(html.includes('sales-source-recorded-title">目前已收录群展示</div>'));
assert.ok(html.includes('class="sales-source-count"'));
assert.ok(html.includes('sales-source-stale-warning'));
assert.ok(html.includes('sales-source-stale-critical'));
assert.ok(html.includes('class="table-title-count"'));
assert.ok(html.includes('function salesTableTitleHTML(tab)'));
assert.ok(html.includes('class="source-group-legend"'));
assert.ok(html.includes('function salesTableActionsHTML(tab)'));
assert.ok(!html.includes('@keyframes sourceLetterSweep'));
assert.ok(!html.includes("classList.add('is-index-target')"));
assert.ok(!html.includes('data-source-kind="'));
assert.ok(!html.includes('收录条目数（含历史；运价列表仅展示当前可用报价）'));

const start=html.indexOf('const SOURCE_GROUP_COLLATOR');
const end=html.indexOf('async function renderGroupCards',start);
assert.ok(start>=0 && end>start,'source group index functions exist');
const context={Intl,console};
vm.createContext(context);
vm.runInContext(html.slice(start,end),context);
assert.equal(context.sourceGroupOverdueHours('2026-10-28 12:00:00',new Date('2026-10-29T11:59:59+08:00')),23);
assert.equal(context.sourceGroupOverdueHours('2026-10-28 12:00:00',new Date('2026-10-29T12:00:00+08:00')),24);
assert.equal(context.sourceGroupOverdueHours('2026-10-26 12:00:00',new Date('2026-10-29T11:59:59+08:00')),71);
assert.equal(context.sourceGroupOverdueHours('2026-10-26 12:00:00',new Date('2026-10-29T12:00:00+08:00')),72);
assert.equal(context.sourceGroupOverdueHours('2026-10-29T00:00:00+08:00',new Date('2026-10-29T12:00:00+08:00')),12);
assert.equal(context.sourceGroupStalenessClass('2026-10-28 12:00:00',new Date('2026-10-29T11:59:59+08:00')),'');
assert.equal(context.sourceGroupStalenessClass('2026-10-28 12:00:00',new Date('2026-10-29T12:00:00+08:00')),'sales-source-stale-warning');
assert.equal(context.sourceGroupStalenessClass('2026-10-26 12:00:00',new Date('2026-10-29T11:59:59+08:00')),'sales-source-stale-warning');
assert.equal(context.sourceGroupStalenessClass('2026-10-26 12:00:00',new Date('2026-10-29T12:00:00+08:00')),'sales-source-stale-critical');
assert.equal(context.sourceGroupStalenessClass(''),'');

const titleStart=html.indexOf('function salesTableTitleHTML(tab)');
const titleEnd=html.indexOf('async function salesLoad',titleStart);
assert.ok(titleStart>=0&&titleEnd>titleStart,'source group title function exists');
const titleContext={S:{chatGroups:Array.from({length:29},(_,i)=>({name:'g'+i}))},esc:value=>String(value)};
vm.createContext(titleContext);
vm.runInContext(html.slice(titleStart,titleEnd),titleContext);
assert.equal(titleContext.salesTableTitleHTML('group'),'来源群 <span class="table-title-count" aria-label="29 个来源群">29</span><span class="table-title-note">点击可进入特定群范围查询</span>');
assert.ok(html.includes('.table-title-note { margin-left:10px;'));
assert.equal(titleContext.salesTableTitleHTML('rates'),'运价记录');
assert.match(titleContext.salesTableActionsHTML('group'),/满 1 天未更新/);
assert.match(titleContext.salesTableActionsHTML('group'),/满 3 天未更新/);
assert.equal(titleContext.salesTableActionsHTML('rates'),'');

const sections=context.sourceGroupSections([
  {name:'厦门运价总群',region:'华东'},
  {name:'CMA/EMC/PIL 交流群',region:'华南'},
  {name:'天津拉美询价群',region:'华东'},
  {name:'MESA-青岛中印红询价群',region:''},
]);
assert.deepStrictEqual(Array.from(sections,s=>s.region),['华东','华南','未归属']);
assert.deepStrictEqual(Array.from(sections.find(s=>s.region==='华东').items,s=>s.name),['厦门运价总群','天津拉美询价群']);

const searchStart=html.indexOf('function salesSearch()');
const searchEnd=html.indexOf('\nfunction clearSalesSearch',searchStart);
assert.ok(searchStart>=0&&searchEnd>searchStart,'sales search function exists');
let loadOptions=null;
let companyLookups=0;
const searchContext={
  S:{sales:{groupScope:[['display_groups','["天津-MESA"]']],groupJumpName:'天津-MESA',queried:false,page:4}},
  fields:{'sf-group':{value:'天津-MESA'}},
  $:id=>searchContext.fields[id],
  salesExactFilters:()=>true,
  commitAllTags:()=>{},
  cancelScheduledSalesPreview:()=>{},
  newSalesQueryId:()=> 'q-test-0123456789abcdef',
  renderPersonalScope:()=>{},
  renderSalesClearAction:()=>{},
  salesLoad:options=>{loadOptions=options;},
  renderSourceGroupScope:()=>{},
  startCompanyLookups:()=>{companyLookups++;},
};
vm.createContext(searchContext);
vm.runInContext(html.slice(searchStart,searchEnd)+'\nsalesSearch();',searchContext);
assert.equal(searchContext.fields['sf-group'].value,'天津-MESA','search must preserve the active source-group filter');
assert.equal(searchContext.S.sales.groupJumpName,'天津-MESA','search must preserve group navigation identity');
assert.deepEqual(Array.from(searchContext.S.sales.groupScope), [['display_groups','["天津-MESA"]']], 'search must preserve group scope');
assert.ok(String(searchContext.S.sales.queryId||'').length>=16,'manual search must create a traceable query id');
assert.equal(loadOptions.intentional,true);
assert.deepEqual(Object.keys(loadOptions),['intentional']);
assert.equal(companyLookups,1);
assert.match(html,/p\.set\('query_id',S\.sales\.queryId\)/);
assert.match(html,/query_id:S\.sales\.queryId\|\|''/);

const scopeFields={};
const scopeContext={S:{sales:{groupScope:null,groupJumpName:null,queried:true,page:3,queryId:'old'}},fields:scopeFields,$:id=>scopeFields[id]||={value:'',hidden:true,textContent:''},newSalesQueryId:()=> 'q-group-0123456789abcdef',hasSalesFilter:()=>true,renderSalesClearAction:()=>{},salesLoad:options=>{scopeContext.loadOptions=options;},postJSON:async()=>({ok:true}),setCatTab:tab=>{scopeContext.rateTab=tab;},document:{querySelector:()=>scopeContext.rateButton},rateButton:{classList:{contains:()=>false}},console};
scopeContext.S.sales=Object.assign(scopeContext.S.sales,{});
scopeFields['sf-group']={value:'',hidden:true,textContent:''};scopeFields['sales-group-scope']={hidden:true};scopeFields['sales-group-scope-name']={textContent:''};
vm.createContext(scopeContext);
const scopeStart=html.indexOf('function renderSourceGroupScope()');
const scopeEnd=html.indexOf('\nfunction salesSearch()',scopeStart);
assert.ok(scopeStart>=0&&scopeEnd>scopeStart,'source group scope functions exist');
vm.runInContext(html.slice(scopeStart,scopeEnd),scopeContext);
scopeContext.enterSourceGroup('天津拉美询价群');
assert.equal(scopeFields['sf-group'].value,'天津拉美询价群');
assert.equal(scopeFields['sales-group-scope'].hidden,false);
assert.equal(scopeFields['sales-group-scope-name'].textContent,'天津拉美询价群');
assert.equal(scopeContext.rateTab,scopeContext.rateButton,'entering a group switches to rate results');
scopeContext.clearSourceGroupScope();
assert.equal(scopeFields['sf-group'].value,'');
assert.equal(scopeFields['sales-group-scope'].hidden,true);
assert.deepEqual(scopeContext.loadOptions,{intentional:false,reuseCache:true});

console.log('PASS: source groups use master regions, recent history, and explicit group-scope querying');
