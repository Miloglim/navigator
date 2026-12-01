const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync('web/index.html','utf8');

assert(!source.includes('id="company-rates-enabled"'),'company rates should no longer require an optional selection');
assert(source.includes('<label for="sf-carrier">船司</label>'),'sales carrier filter should be labeled 船司');
assert(!source.includes('id="carrier-realtime-enabled"'));
assert(source.includes('id="company-rate-results"'));
assert(source.includes('.toast.warning'),'standard-port validation uses the warning toast style');
assert(source.includes('const TOAST_DURATION_MS = 5000;'),'all bottom-right toasts stay visible for five seconds');
assert(!source.includes("if (!retry) toastTimer"),'retry toasts also dismiss after the shared timeout');
assert(source.includes('id="sales-source-local"'));
assert(source.includes('id="sales-source-local-body"'));
assert(source.indexOf('id="sales-query-submit"')<source.indexOf('id="sf-global-query"'),'query action appears before global-query option');
assert(source.indexOf('id="company-realtime-controls"')<source.indexOf('id="sf-global-query"'),'realtime inquiry appears before global-query option');
assert(!source.includes('#sf-route { background:var(--bg); }'),'route input does not create a nested gray field');
assert(source.includes('.search-hero > .company-source-controls { margin-top:8px; padding-top:0; border-top:0; }'),'realtime inquiry sits directly below the missing-rate prompt without a divider');
assert(source.includes('钉钉群聊运价'));
assert(source.includes('id="realtime-ctype"'),'realtime inquiry owns its container selector');
assert(source.includes('aria-label="柜型显示，可多选"'));
assert(source.includes('onchange="syncSalesCtypes(this)"'));
assert(source.includes('id="company-credential-token" type="password"'));
assert(source.includes('/api/admin/company-credentials'));
assert(source.includes('function setCompanyCredentialManagement(enabled)'));
assert(source.includes('令牌不会因此丢失'));
assert(source.includes("if(data.can_manage===false){setCompanyCredentialManagement(false)"));
assert(!source.includes("if(data.can_manage===false){$('company-credential-card').hidden=true"));
assert(source.includes("token.value=''"));
assert(source.includes('<details class="company-realtime-controls" id="company-realtime-controls" hidden>'),'realtime inquiry is a collapsed disclosure control');
assert(source.includes(".company-realtime-action::after { content:'展开查询'; }"),'realtime inquiry exposes an explicit expand action');
assert(source.includes('button, summary, [role="button"] { -webkit-user-select:none; user-select:none;'),'interactive controls must not enter text selection state');
assert(source.includes('function collapseCompanySourceSections(){'),'company query sources must share one collapse transition');
const taskStart=source.indexOf('async function startCompanyRateTask');
const taskEnd=source.indexOf('function startCompanyLookups',taskStart);
assert.ok(taskStart>=0&&taskEnd>taskStart);
assert(source.slice(taskStart,taskEnd).includes('collapseCompanySourceSections();'),'starting either company query must collapse both company source sections');
assert(!source.slice(taskStart,taskEnd).includes(".open=true"),'company queries must never force the realtime inquiry panel open');

const company=source.slice(source.indexOf('function companyDateRange'),source.indexOf('/* =================== ROLE SWITCH'));
const salesSearchSource=source.slice(source.indexOf('function salesSearch()'),source.indexOf('function clearSalesSearch()'));
const elements=new Map();
function element(id){
  if(!elements.has(id)) elements.set(id,{id,value:'',checked:false,hidden:false,innerHTML:'',textContent:'',disabled:false,dataset:{},attributes:{},querySelector:()=>null,querySelectorAll:()=>[],classList:{toggle(){}},setAttribute(key,value){this.attributes[key]=value;}});
  return elements.get(id);
}
const calls=[];
const sessionValues={};
const ctypeInputs=[{value:'20GP',checked:false},{value:'40HQ/HC',checked:false},{value:'40NOR',checked:false},{value:'45HQ/HC',checked:false}];
const context={
  URL,
  SALES_PORT_FILTER_MAX:3,
  REALTIME_CONTAINER_IDS:Object.freeze({'20GP':1,'40GP':11,'40HQ/HC':12,'40NOR':20}),
  REALTIME_CONTAINER_LABELS:Object.freeze({1:'20GP',11:'40GP',12:'40HQ/HC',20:'40NOR'}),
  S:{auth:{user_id:'usr-1'},profile:{display_name:'Sales',preferences:{routes:[],groups:[],ctypes:[],start_tab:'rates'}},
     carrierList:[{n:'MAERSK',c:'MAERSK',e:'MAERSK',a:'MSK',u:'https://www.maersk.com/'}],
     master:{ports:[{n:'CNSHA'},{n:'USLAX'}],portGroups:[{n:'全国基本港',l:'全国',a:'全口岸',k:'pol'}]},
     sales:{tab:'rates',polTags:['CNSHA'],podTags:['USLAX'],carrier:'COSCO',sorts:{rates:null,space:null},queried:false,page:2,groupScope:null,realtimeSort:null,companyTasks:{},quoteSelection:new Map(),quoteSpaceSelection:new Map(),companyQuoteItems:new Map(),realtimeQuoteItems:new Map(),quoteKeyRegistry:new Map(),quoteKeySequence:0,realtimeQuery:{polTags:['CNSHA'],podTags:['USLAX'],carrierTags:['COSCO'],carrier:'COSCO',container:'40HQ/HC',syncPorts:false}}},
  $:element,esc:v=>String(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'),currentCatTab:()=> 'rates',toast:(message,type)=>calls.push(['toast',message,type]),
  fetch:async(url,options)=>{calls.push(['fetch',url,options]);return {json:async()=>({ok:true,data:{task_id:'crt-1',cached:null}})};},
  setTimeout:()=>{},salesExactFilters:()=>true,commitAllTags:()=>{},renderPersonalScope:()=>{},renderSourceGroupScope:()=>{},
  cancelScheduledSalesPreview:()=>{},
  newSalesQueryId:()=> 'q-test-company-0123456789abcdef',
  salesLoad:()=>calls.push(['local']),startCompanyLookups:()=>calls.push(['company']),
  sessionStorage:{getItem:key=>sessionValues[key]||null,setItem:(key,value)=>{sessionValues[key]=value;}},
  document:{getElementById:id=>element(id),querySelector:()=>null,querySelectorAll:selector=>selector==='.sales-ctype-options input'?ctypeInputs:[]},window:{addEventListener:()=>{}},Date,JSON,Promise,URLSearchParams,
};
element('carrier-realtime-enabled').checked=true;
element('sf-valid').value='2026-10-13';
element('sf-ctype').value='40HQ/HC';
element('realtime-weight').value='10000';
vm.createContext(context);
const validity=source.slice(source.indexOf('function salesValidityHtml'),source.indexOf('const ETD_MON'));
const ctypeSync=source.slice(source.indexOf('function syncSalesCtypes'),source.indexOf('function salesExactFilters'));
const salesQuery=source.slice(source.indexOf('function salesQueryParams'),source.indexOf('function salesRequestParams'));
const selectionHeaders=source.slice(source.indexOf('function quoteSelectAllHeader('),source.indexOf('function quotePickClick('));
const quoteEditorContainerTypeSource=source.slice(source.indexOf('function quoteEditorContainerType('),source.indexOf('function quoteEditorValues('));
const currencyHelpers=source.slice(source.indexOf('function currencyCode'),source.indexOf('function explicitCurrencyCode'));
const carrierLink=source.slice(source.indexOf('function carrierWebsite'),source.indexOf('function currencyCode'));
vm.runInContext(currencyHelpers+selectionHeaders+carrierLink+quoteEditorContainerTypeSource+company+validity+salesSearchSource+ctypeSync+salesQuery,context);


(async()=>{
  ctypeInputs[0].checked=true;
  context.syncSalesCtypes(ctypeInputs[0]);
  assert.equal(element('sf-ctype').value,'20GP');
  ctypeInputs[1].checked=true;
  context.syncSalesCtypes(ctypeInputs[1]);
  assert.equal(ctypeInputs[0].checked,true,'selecting another container keeps the previous selection');
  assert.equal(element('sf-ctype').value,'20GP,40HQ/HC,40GP','40HQ automatically carries 40GP while other selections remain');
  ctypeInputs[1].checked=false;
  context.syncSalesCtypes(ctypeInputs[1]);
  assert.equal(element('sf-ctype').value,'20GP','clearing one container keeps the remaining selection');
  ctypeInputs[0].checked=false;
  context.syncSalesCtypes(ctypeInputs[0]);
  assert.equal(element('sf-ctype').value,'','clearing all containers means no filter');
  assert.equal(context.salesQueryParams().has('ctype'),false,'no selected container means no query filter');
  element('sf-ctype').value='20GP,40HQ/HC';
  assert.equal(context.salesQueryParams().get('ctype'),'20GP,40HQ/HC','the query carries every selected container');
  const payload=context.companyQueryPayload(false);
  context.S.sales.carrier='COSCO,MAERSK';
  context.S.sales.realtimeQuery.carrierTags=['COSCO','MAERSK']; context.S.sales.realtimeQuery.carrier='COSCO,MAERSK';
  assert.deepEqual(Array.from(context.companyQueryPayload(false).carriers),['COSCO','MAERSK']);
  assert.deepEqual(Array.from(context.companyQueryPayload(true).carriers),['COSCO','MAERSK']);
  context.S.sales.carrier='COSCO';
  assert.deepEqual(Array.from(payload.pol),['CNSHA']);
  assert.deepEqual(Array.from(payload.pod),['USLAX']);
  assert.deepEqual(Array.from(payload.carriers),['COSCO']);
  assert.equal(payload.valid_from,1791820800000);
  assert.equal(payload.valid_to,undefined,'company validity includes selected date and later dates');
  element('realtime-etd').value='2026-10-17';
  element('sf-ctype').value='20GP';
  context.S.sales.realtimeQuery.container='40HQ/HC';
  const realtimePayload=context.companyQueryPayload(true);
  assert.equal(realtimePayload.container_id,12,'realtime payload uses its own selected container type');
  assert.equal(realtimePayload.valid_from,1792166400000,'realtime ETD must not borrow rate validity');
  assert.equal(realtimePayload.valid_to,undefined,'realtime includes selected ETD and later sailings');
  element('realtime-etd').value='';
  assert.equal(context.companyQueryPayload(true).valid_from,undefined,'missing ETD must not silently use validity');
  element('realtime-etd').value='2026-10-17';
  context.salesSearch();
  assert.equal(calls[0][0],'local','local query must start first');
  assert.equal(calls[1][1],'/api/company-rates/query','company lookup starts independently after local query');
  assert.equal(context.S.sales.queryId,'q-test-company-0123456789abcdef','manual search owns the activity query id');
  const auditedCompanyPayload=JSON.parse(calls[1][2].body);
  assert.equal(auditedCompanyPayload.query_id,context.S.sales.queryId,'company task must use the same query id');
  calls.length=0;
  await context.startCompanyRateTask('company');
  assert.equal(calls[0][1],'/api/company-rates/query');
  context.S.sales.polTags=['全口岸'];
  calls.length=0;
  await context.startCompanyRateTask('company');
  assert.equal(calls[0][0],'toast','port groups are explained before creating a company task');
  assert(calls[0][1].includes('请改填标准港口'),'port-group message names the required correction');
  assert.equal(calls[0][2],'warning','standard-port validation is a yellow warning');
  assert.equal(calls.some(call=>call[0]==='fetch'),false,'port groups must not be submitted as company ports');
  context.renderCompanyTask('company',{status:'skipped',error:calls[0][1],results:[]});
  assert(element('company-rate-company').innerHTML.includes('请改填标准港口'),'port-group correction remains visible in the company result section');
  context.S.sales.polTags=['CNSHA'];
  calls.length=0;
  await context.startCompanyRateTask('realtime');
  assert.equal(calls[0][1],'/api/company-rates/realtime','realtime uses its own query state');
  assert.equal(JSON.parse(calls[0][2].body).container_id,12);
  context.S.sales.realtimeQuery.container='20GP'; element('sf-ctype').value='40HQ/HC';
  calls.length=0;
  await context.startCompanyRateTask('realtime');
  assert.equal(JSON.parse(calls[0][2].body).container_id,1,'main cabinet changes must not alter realtime cabinet');
  calls.length=0;
  context.startCompanyLookups();
  assert.equal(calls[0][0],'fetch','company lookup starts automatically without a selection control');
  assert.equal(calls[0][1],'/api/company-rates/query','automatic company lookup uses the company freight endpoint');
  context.S.sales.podTags=[];
  calls.length=0;
  context.startCompanyLookups();
  assert.equal(calls.length,0,'company query is skipped when a required port is missing');
  assert(element('company-rate-company').innerHTML.includes('需同时选择起运港和目的港'),'missing company query scope is explained in its source section');
  context.S.sales.podTags=['USLAX'];
  element('sf-ctype').value='';
  context.renderCompanyTask('company',{status:'complete',query:{resolved_mappings:[{kind:'船司',input:'MSK',code:'MAERSK',id:4550}]},updated_at:1791942720,results:[{pair_key:'8951:8760',fresh:true,items:[{
    carrier_info:{carrier_code:'MAERSK'},from_terminal_info:{terminal_en_name:'SHANGHAI'},to_terminal_info:{terminal_en_name:'SANTOS'},
    line_code:'ASAS2',valid_from:1791993600000,valid_to:1792512000000,business_update_date:1791535440000,
    trans_day:10,schedule_week:'周四',via_way_name:'直达',schedule_count:2,
    wonUser:{userName:'王嘉欣',branchShortName:'经济舱',dingAccount:'wang-jiaxin'},product_price:[
      {price_unit:'20GP',currency_code:'USD',show_price:5002},{price_unit:'40GP',currency_code:'USD',show_price:5302},
      {price_unit:'40HQ',currency_code:'USD',show_price:5302},{price_unit:'NOR',currency_code:'USD',show_price:5229}
    ]}]}]});
  const rendered=element('company-rate-company').innerHTML;
  assert(rendered.includes('SHANGHAI')&&rendered.includes('SANTOS'));
  assert(rendered.includes('20GP')&&rendered.includes('40HQ/HC')&&rendered.includes('40NOR'));
  assert(rendered.includes('$5002')&&rendered.includes('$5302')&&rendered.includes('$5229'));
  assert(!rendered.includes('>船期ETD')&&!rendered.includes('data-label="船期ETD"'),'empty ETD column is removed from internal inquiry rows');
  assert(rendered.includes('>更新时间')&&rendered.includes('>航管'),'internal inquiry exposes business update and operator columns');
  assert(rendered.includes('>班期</th>'),'internal inquiry exposes the schedule summary column');
  assert(rendered.includes('10 天/周四')&&rendered.includes('直达')&&rendered.includes('共2个船期'),'schedule summary splits transit, weekday, routing and count into three lines');
  assert(rendered.includes('data-label="更新时间"'),'business update cell uses the full column label');
  assert(rendered.includes('10-09 16:44')&&rendered.includes('更新'),'business update timestamp matches the company system');
  assert(rendered.includes('王嘉欣')&&!rendered.includes('company-operator-branch'),'operator name is shown without an organization subtitle');
  assert(rendered.includes('公司组：经济舱'),'company organization remains available as link context');
  assert(rendered.includes('dingtalk://dingtalkclient/action/sendmsg?dingtalk_id=wang-jiaxin'),'operator links to a DingTalk conversation');
  assert(rendered.includes('class="data-table sales-rate-table company-rate-table"'));
  assert(rendered.includes('<colgroup>')&&rendered.includes('company-carrier-col')&&rendered.includes('company-route-col')&&rendered.includes('company-schedule-col'),'internal inquiry uses stable column widths');
  assert(rendered.includes('data-label="起运港 / 目的港"')&&rendered.includes('company-route-name">SHANGHAI')&&rendered.includes('company-route-name">SANTOS'),'origin and destination share one stacked field without text labels');
  assert(source.includes(".company-rate-table { table-layout:fixed; width:100%; min-width:0; }"),'internal inquiry fits its container instead of forcing a horizontal scrollbar');
  assert(rendered.includes('class="carrier-link" href="https://www.maersk.com/"')&&rendered.includes('>MAERSK</a>'),'carrier code links to configured website');
  assert(rendered.includes('sales-source-toggle')&&rendered.includes('内询单'),'company results have a collapsible internal inquiry heading');
  assert(rendered.includes('已完成 · 1 条'),'source heading summarizes status and result count');
  assert(rendered.includes('sales-source-head-summary is-complete'),'complete company status uses the completed state style');
  assert(!rendered.includes('8951:8760'),'internal port IDs must not be shown');
  assert(rendered.includes('查看港口与船司对应关系')&&rendered.includes('4550')&&rendered.includes('MSK'));
  assert(!rendered.includes('ASAS2'),'details are rendered only when opened');
  context.renderCompanyTask('company',{status:'complete',results:[{pair_key:'8951:8760',items:[
    {product_id:1,carrier_info:{carrier_code:'CULINES'},from_terminal_info:{terminal_en_name:'SHANGHAI'},to_terminal_info:{terminal_en_name:'CHITTAGONG'},product_price:[{price_unit:'40HQ',show_price:1000}]},
    {product_id:2,carrier_info:{carrier_code:'MAERSK'},from_terminal_info:{terminal_en_name:'SHANGHAI'},to_terminal_info:{terminal_en_name:'CHITTAGONG'},product_price:[{price_unit:'40HQ',show_price:1100}]}
  ]}]});
  const grouped=element('company-rate-company').innerHTML;
  assert.equal((grouped.match(/company-carrier-group-start/g)||[]).length,1,'carrier changes receive one separator');
  assert(source.includes('company-carrier-group-start > td { border-top:1px solid #d8e2ea; }'),'carrier separators remain low contrast');
  context.renderCompanyTask('company',{status:'complete',results:[{pair_key:'8951:8760',items:[{
    product_id:195045140,product_price:[{price_unit:'40HQ',currency_code:'USD',show_price:5600}],
    _company_associated_unpriced_products:['195045128','195148795','195150111']
  }]}]});
  const associatedNotice=element('company-rate-company').innerHTML;
  assert(!associatedNotice.includes('班期编号仅关联到有价记录'),'associated schedule details stay out of the sales result view');
  assert(associatedNotice.includes('已完成 · 1 条'),'unpriced associated details do not degrade the main result status');
  assert(associatedNotice.includes('sales-source-head-summary is-complete'),'company status uses the completed state style');
  context.renderCompanyTask('company',{status:'complete',results:[{pair_key:'8951:8760',items:[
    {product_id:195045140,carrier_info:{carrier_code:'MCC'},from_terminal_info:{terminal_en_name:'SHANGHAI'},to_terminal_info:{terminal_en_name:'CHITTAGONG'},product_price:[{price_unit:'40HQ',currency_code:'USD',show_price:5600}]},
    {product_id:195045128,carrier_info:{carrier_code:'MCC'},from_terminal_info:{terminal_en_name:'SHANGHAI'},to_terminal_info:{terminal_en_name:'CHITTAGONG'},product_price:[],_company_price_unavailable:true,_company_parent_product_id:195045140}
  ]}]});
  const placeholderResult=element('company-rate-company').innerHTML;
  assert(placeholderResult.includes('已完成 · 2 条'),'associated schedule products appear as separate rows');
  assert(placeholderResult.includes('待补价'),'row without an independent price is visibly marked');
  assert(placeholderResult.includes('company接口未返回')||placeholderResult.includes('公司接口未返回'),'missing price keeps its provenance in the row title');
  assert(/class="quote-pick"[^>]*disabled/.test(placeholderResult),'unpriced placeholder rows cannot be added to the quotation table');
  context.renderCompanyTask('company',{status:'partial',results:[{pair_key:'8951:8760',items:[{
    product_id:195045140,product_price:[{price_unit:'40HQ',currency_code:'USD',show_price:5600}],
    schedule_list:[{product_id:'195045128'}],_company_missing_products:['195045128','999']
  }]}]});
  const cachedNotice=element('company-rate-company').innerHTML;
  assert(!cachedNotice.includes('班期编号仅关联到有价记录'),'legacy cached tasks also hide association details');
  assert(cachedNotice.includes('另有 1 个班期产品尚未取得价格'),'legacy cached tasks must keep truly unassociated products marked missing');
  element('sf-ctype').value='20GP';
  context.renderCompanyTask('company',{status:'partial',results:[{pair_key:'8951:8760',items:[
    {carrier_info:{carrier_code:'ONE'},from_terminal_info:{terminal_en_name:'SHANGHAI'},to_terminal_info:{terminal_en_name:'SANTOS'},product_price:[{price_unit:'40HQ',currency_code:'USD',show_price:5302}]},
    {carrier_info:{carrier_code:'CMA'},from_terminal_info:{terminal_en_name:'SHANGHAI'},to_terminal_info:{terminal_en_name:'SANTOS'},product_price:[{price_unit:'20GP',currency_code:'USD',show_price:5002}]}
  ]}]});
  const partialRows=element('company-rate-company').innerHTML;
  assert.equal((partialRows.match(/class="qrow(?:\s[^"]*)?"/g)||[]).length,2,'partial company results must render every returned item');
  assert(partialRows.includes('部分完成 · 2 条'),'partial heading counts every returned item');
  assert(partialRows.includes('ONE')&&partialRows.includes('CMA'),'partial results do not hide rows missing the selected cabinet price');
  const selectedContainerGrid=context.companyRateGrid([{fresh:true,item:{carrier_info:{carrier_code:'MAERSK'},from_terminal_info:{terminal_en_name:'SHANGHAI'},to_terminal_info:{terminal_en_name:'SANTOS'},product_price:[
    {price_unit:'20GP',currency_code:'USD',show_price:5002},{price_unit:'40HQ',currency_code:'USD',show_price:5302}
  ]}}]);
  assert(selectedContainerGrid.includes('data-company-sort="price_20gp"'));
  assert.equal((selectedContainerGrid.match(/data-company-sort="price_/g)||[]).length,1,'single-container queries render only the selected price column');
  assert(!selectedContainerGrid.includes('style="visibility:hidden"'),'unselected price columns are not retained as hidden spacers');
  assert(source.includes('padding-inline:0; overflow-x:auto; overflow-y:hidden; scrollbar-gutter:auto;'),'company table body uses the same full-width layout as the local results table');
  assert(source.includes("sales-source-head-summary'+statusClass"),'company status uses the shared source-title treatment');
  assert(source.includes("status==='complete'?' is-complete'"),'company status uses the shared completed state');
  assert.deepEqual(Object.keys(Array.from(context.S.sales.companyQuoteItems.values())[0].cab),['20GP'],'company quotation keeps only the selected container');
  element('sf-ctype').value='';
  context.setSalesSourceCollapsed('company',true);
  assert.equal(element('company-rate-company-body').hidden,true,'company source can collapse independently');
  assert.equal(sessionValues['sales-source-collapsed-company'],'1','collapse state stays in the page session');
  context.setSalesSourceCollapsed('local',true);
  context.toggleSalesSourceSection('local');
  assert.equal(element('sales-source-local-body').hidden,false,'local source can reopen from its actual visible state');
  assert.equal(sessionValues['sales-source-collapsed-local'],'0','local collapse state persists for the page session');
  element('company-realtime-controls').open=true;
  context.setSalesSourceCollapsed('company',false);
  context.setSalesSourceCollapsed('realtime',false);
  context.collapseCompanySourceSections();
  assert.equal(element('company-realtime-controls').open,false,'a started company query collapses the realtime inquiry controls');
  assert.equal(sessionValues['sales-source-collapsed-company'],'1','company results collapse with a started query');
  assert.equal(sessionValues['sales-source-collapsed-realtime'],'1','realtime results collapse with a started query');
  const realtimeRows=context.realtimeRateList([{fresh:true,item:{carrier:{carrierCode:'MAERSK'},result:[
    {etd:1792166400000,vessel:'Vessel A',voyage:'641W',totalOceanPriceUsd:4650},
    {etd:1792944000000,vessel:'Vessel B',voyage:'644W',totalOceanPriceUsd:5005}
  ]}}],1);
  assert(realtimeRows.includes(context.quoteSelectAllHeader('舱位')),'live-capacity selection header uses the shared select-all control');
  assert(!realtimeRows.includes('<th style="width:8%"'),'live-capacity selection column must not use a percentage width');
  assert(!realtimeRows.includes('<th style="width:9%"'),'live-capacity data columns must not add widths beyond the shared table width');
  assert.equal((realtimeRows.match(/class="qrow"/g)||[]).length,2);
  assert(realtimeRows.includes('sales-rate-table realtime-rate-table'));
  assert(realtimeRows.includes('2026-10-17')&&realtimeRows.includes('2026-10-26'));
  assert(realtimeRows.includes('$4650')&&realtimeRows.includes('$5005'));
  assert(realtimeRows.includes('class="price realtime-ocean-price has-price"'),'returned ocean price receives the emphasis style');
  assert(realtimeRows.includes('20GP海运费')&&!realtimeRows.includes('40HQ海运费'));
  assert.equal((realtimeRows.match(/data-realtime-sort=/g)||[]).length,9,'live-capacity exposes every data field as a sortable header');
  assert(realtimeRows.includes('data-realtime-sort="ocean_price" aria-sort="ascending"'),'live-capacity defaults to ocean price ascending');
  const sortEntries=[
    {quote:{carrierName:'ZIM',totalOceanPriceUsd:5100,totalPrice:'5100USD',obtainDate:100,etd:30,eta:40},row:{fresh:true,created_at:1,item:{}}},
    {quote:{carrierName:'CMA',totalOceanPriceUsd:4800,totalPrice:'4800USD',obtainDate:200,etd:20,eta:30},row:{fresh:true,created_at:2,item:{}}},
    {quote:{carrierName:'ONE',totalOceanPriceUsd:null,totalPrice:null,obtainDate:null,etd:10,eta:20},row:{fresh:true,created_at:null,item:{}}}
  ];
  context.S.sales.realtimeSort={field:'ocean_price',direction:'asc'};
  assert.deepEqual(context.realtimeSortedEntries(sortEntries).map(entry=>entry.quote.carrierName),['CMA','ZIM','ONE'],'live-capacity prices sort numerically with missing values last');
  context.S.sales.realtimeSort={field:'ocean_price',direction:'desc'};
  assert.deepEqual(context.realtimeSortedEntries(sortEntries).map(entry=>entry.quote.carrierName),['ZIM','CMA','ONE'],'live-capacity descending prices keep missing values last');
  context.S.sales.realtimeSort=null;
  assert.deepEqual(context.realtimeSortedEntries(sortEntries).map(entry=>entry.quote.carrierName),['CMA','ZIM','ONE'],'live-capacity default sort uses ocean price ascending');
  assert(context.realtimeSortHeader('ocean_price','海运费').includes('aria-sort="ascending"'),'default live-capacity price order is visible in its header');
  context.S.sales.realtimeSort=null;context.realtimeToggleSort('ocean_price');assert.equal(context.S.sales.realtimeSort.direction,'desc','clicking the default price header first reverses it');
  context.realtimeToggleSort('ocean_price');assert.equal(context.S.sales.realtimeSort,null,'second price click restores low-price first');
  context.realtimeToggleSort('carrier');assert.equal(context.S.sales.realtimeSort.direction,'asc');
  context.realtimeToggleSort('carrier');assert.equal(context.S.sales.realtimeSort.direction,'desc');
  context.realtimeToggleSort('carrier');assert.equal(context.S.sales.realtimeSort,null,'third non-default header click restores the default order');
  const noOceanPrice=context.realtimeRateList([{fresh:true,item:{result:[{vessel:'No price'}]}}],1);
  assert(noOceanPrice.includes('class="price realtime-ocean-price"'),'missing ocean price keeps the column layout without the price highlight');
  assert(!noOceanPrice.includes('class="price realtime-ocean-price has-price"'),'missing ocean price is not highlighted as a quote');
  element('sf-ctype').value='20GP';
  context.renderCompanyTask('realtime',{status:'complete',query:{container_id:1},results:[{pair_key:'8951:8760',fresh:true,items:[{
    carrier:{carrierCode:'MAERSK'},result:[
      {etd:1792166400000,vessel:'Vessel A',voyage:'641W',totalOceanPriceUsd:4650},
      {etd:1792944000000,vessel:'Vessel B',voyage:'644W',totalOceanPriceUsd:5005}
    ]
  }]}]});
  const realtimeResult=element('company-rate-realtime').innerHTML;
  assert(realtimeResult.includes('已完成 · 2 条'),'live-capacity heading counts visible sailing quotes, not result containers');
  assert.equal(element('company-rate-realtime-body').hidden,true,'completed live-capacity results stay collapsed');
  assert.equal((realtimeResult.match(/class="qrow"/g)||[]).length,2,'live-capacity heading matches rendered rows');
  const detail=context.companyRateDetails({product_id:42,line_code:'ASAS2',trans_day:0,valid_from:1792627200000,valid_to:1793404800000,business_update_date:1791535440000,wonUser:{userName:'王嘉欣',branchShortName:'经济舱',dingAccount:'wang-jiaxin'},comments_list:[
    {productId:42,commentsSchedule:'周一(EF4) 周四(EL2)',comments:'CURRENT <script>bad()</script>\nsecond line',internal_comments:'internal',defaultFreeTime:'14 days'},
    {productId:41,comments:'OTHER'}],future_field:'new field retained'});
  assert(detail.includes('company-detail-header')&&detail.includes('company-detail-body'),'company detail uses a compact header and readable body');
  assert(detail.includes('有效期')&&detail.includes('班期')&&detail.includes('周一(EF4) 周四(EL2)'));
  assert(detail.includes('对外通知')&&detail.includes('内部备注'),'company detail separates external and internal copy');
  assert(detail.includes('Free Time相关')&&detail.includes('默认免费Free Time：14 days'),'free-time terms stay under one heading');
  assert(detail.includes('收起'),'expanded company detail can be closed from its header');
  assert(detail.includes('更新时间')&&detail.includes('10-09')&&detail.includes('航管')&&detail.includes('dingtalk_id=wang-jiaxin'),'detail keeps update and operator contact');
  assert(detail.includes('公司组：经济舱')&&!detail.includes('company-operator-branch'),'detail keeps company group as context only');
  const noContact=context.companyOperatorHtml({wonUser:{userName:'无账号航管'}});
  assert(noContact.includes('无账号航管')&&!noContact.includes('<a '),'operator without a DingTalk identifier stays plain text');
  const missingOperator=context.companyOperatorHtml({wonUser:null,item_create_user_id:204425});
  assert(missingOperator.includes('company-operator-empty')&&missingOperator.includes('>-</span>'),'missing upstream operator uses a compact dash placeholder');
  assert(detail.includes('14 days')&&detail.includes('内部备注'));
  assert(detail.includes('&lt;script&gt;')&&!detail.includes('<script>'));
  assert(detail.includes('CURRENT')&&!detail.includes('OTHER'),'only the current product note appears in the detail');
  const unownedDetail=context.companyRateDetails({product_id:42,comments_list:[{productId:null,prepaidSurcharge:'LSS must be prepaid'}]});
  assert(unownedDetail.includes('LSS must be prepaid'),'a single unowned note remains visible for legacy cached results');
  const ambiguousDetail=context.companyRateDetails({product_id:42,comments_list:[{prepaidSurcharge:'A'},{prepaidSurcharge:'B'}]});
  assert(!ambiguousDetail.includes('prepaidSurcharge')&&!ambiguousDetail.includes('>A<')&&!ambiguousDetail.includes('>B<'),'multiple unowned notes are not guessed onto one product');
  assert(!detail.includes('其他产品或未明确归属的备注')&&!detail.includes('更多产品信息'));
  assert(!detail.includes('new field retained')&&!detail.includes('company-detail-more'));
  const structuredSchedule=context.companyRateDetails({product_id:42,comments_list:[{productId:42,commentsSchedule:[
    {schedule:6,line_code:'ASAS2'},{schedule:2,line_code:'NEOASAS'},{schedule:2,line_code:'NEOASAS'}
  ]}]});
  assert(structuredSchedule.includes('周六(ASAS2) · 周二(NEOASAS)'),'structured weekdays and service names remain readable without duplicates');
  assert(!structuredSchedule.includes('[object Object]'),'structured schedule never leaks object text');
  assert(source.includes('#view-sales .realtime-rate-table .qrow > td.realtime-ocean-price'),'ocean price has its own layout priority');
  assert(source.includes('@container sales-results (max-width:1080px)'),'live-capacity table switches layout before price is clipped');
  assert(context.salesValidityHtml({valid_from:'2099-01-01',valid_to:'2099-02-01'},true).includes('sales-validity-future'));
  assert(!context.salesValidityHtml({valid_from:'2000-01-01',valid_to:'2099-02-01'},true).includes('sales-validity-future'));
  for(const tab of ['space','group','dyn']) {
    context.currentCatTab=()=>tab;
    context.syncCompanySourceControls();
    assert(element('company-rate-results').hidden,'company results must be hidden on '+tab);
    context.renderCompanyTask('company',{status:'complete',results:[]});
    assert(element('company-rate-results').hidden,'late results must not reopen on '+tab);
  }
  console.log('PASS: automatic company lookup, required scope, query payload, and local-first ordering.');
})().catch(error=>{console.error(error);process.exitCode=1;});
