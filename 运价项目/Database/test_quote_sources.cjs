const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync('web/index.html','utf8');
function functionSource(name){
 const start=source.indexOf('function '+name);
 const end=source.indexOf('\nfunction ',start+1);
 return source.slice(start,end<0?undefined:end);
}
const context={
 REALTIME_CONTAINER_LABELS:{1:'20GP',12:'40HQ/HC',11:'40GP',20:'40NOR'},
 REALTIME_VIA_DIRECT:1,REALTIME_VIA_TRANSFER:2,
 COMPANY_PRICE_SORT_FIELDS:{'20GP':'price_20gp','40HQ/HC':'price_40hq','40GP':'price_40gp','40NOR':'price_40nor','45HQ/HC':'price_45hq'},
 $:()=>({value:''}),
 companySelectedPriceUnits:()=>[],
 companyPriceMap:item=>Object.fromEntries((item.product_price||[]).map(price=>[price.price_unit,price.currency_code+' '+price.show_price])),
 companyTerminalName:info=>info.terminal_en_name,
 companyIsoDate:value=>'2026-10-20',
  currencyPriceText:(currency,value)=>String(currency||'USD')+' '+String(value),
  S:{sales:{quoteSelection:new Map(),quoteSpaceSelection:new Map(),companyQuoteItems:new Map(),realtimeQuoteItems:new Map(),localSpaceQuoteItems:new Map()}},
};
vm.createContext(context);vm.runInContext(functionSource('normalizeTransportMode')+functionSource('companyVisiblePriceUnits')+functionSource('companyPriceValue')+functionSource('realtimeContainerLabel')+functionSource('realtimeRouteMode')+functionSource('quoteEditorContainerType')+functionSource('companyQuoteSelection')+functionSource('realtimeQuoteSelection'),context);
assert(source.includes('data-quote-source="company"'),'company freight rows expose a selection control');
assert(source.includes('data-quote-source="realtime"'),'live capacity rows expose a selection control');
assert(source.includes('id="sales-source-space"'),'local capacity has its own result section');
assert(!source.includes('id="sales-source-space" hidden'),'local capacity section stays visible on the rates page');
assert(source.includes('id="sales-source-space-body" hidden'),'local capacity body starts collapsed');
assert(source.includes('data-quote-source="local-space"'),'local capacity rows expose a selection control');
const companyItem=context.companyQuoteSelection({pair:'p1',fresh:true,item:{
 carrier_info:{carrier_code:'MSK'},from_terminal_info:{terminal_en_name:'Shanghai'},to_terminal_info:{terminal_en_name:'Santos'},
 etd_list:['2026-10-20'],line_code:'ASAS2',via_way_name:'直达',product_price:[{price_unit:'20GP',currency_code:'USD',show_price:4500}]
}},'company-key');
assert.equal(companyItem.quoteKey,'company-key');
assert.equal(companyItem.carrier,'MSK');
assert.equal(companyItem.pol,'Shanghai');
assert.equal(companyItem.pod,'Santos');
assert.equal(companyItem.service_name,'ASAS2');
assert.equal(companyItem.transport_mode,'DIRECT');
assert.equal(companyItem.cab['20GP'],'USD 4500');
assert.deepEqual(Array.from(companyItem.quotePriceLines),['USD 4500 / 20GP']);

const slot=context.realtimeQuoteSelection({row:{pair:'p2',fresh:true,item:{}},containerId:1,quote:{
 carrierName:'CMA',pol:{terminalEnName:'Ningbo'},pod:{terminalEnName:'Santos'},etd:'2026-10-21',eta:'2026-11-18',
 vessel:'VESSEL',voyage:'V001',totalOceanPriceUsd:1800,totalPrice:'USD 2050',scheduleWeek:'W43',viaWay:1,
 transDay:28,cutOffTime:'2026-10-19 18:00',inventory:6,obtainDate:1792560000000
}},'slot-key');
assert.equal(slot.quoteKey,'slot-key');
assert.equal(slot.pol,'Ningbo');
assert.equal(slot.pod,'Santos');
assert.equal(slot.vesselVoyage,'VESSEL / V001');
assert.equal(slot.inventory,6);
assert.equal(slot.totalOceanPriceUsd,1800);
assert.equal(slot.totalPrice,'USD 2050');
assert.equal(slot.transportMode,'DIRECT');
assert.equal(slot.containerType,'20GP');

const transferSlot=context.realtimeQuoteSelection({row:{pair:'p3',fresh:true,item:{}},quote:{
 carrierName:'HMM',pol:{terminalEnName:'Dalian'},pod:{terminalEnName:'Pecem'},viaWay:2,
 viaTerminals:[{terminalName:'Ulsan',terminalCode:'KRUSN'}]
}},'transfer-key');
assert.equal(transferSlot.transportMode,'VIA Ulsan','viaWay=2 and terminalName must be shown as a transfer route');

const fallbackType=context.realtimeQuoteSelection({row:{pair:'p4',fresh:true,item:{}},containerId:0,quote:{carrierName:'CMA',containerType:'40HC'}},'fallback-type');
assert.equal(fallbackType.containerType,'40HQ/HC','realtime selection must normalize container_type aliases when container_id is absent');

const detailContext={
 REALTIME_CONTAINER_LABELS:{1:'20GP',12:'40HQ/HC',11:'40GP',20:'40NOR'},
 REALTIME_VIA_DIRECT:1,REALTIME_VIA_TRANSFER:2,
 esc:value=>String(value),
 companyIsoDate:value=>String(value||''),
 realtimeFields:(title,fields)=>title+':'+fields.map(([label,value])=>label+':'+(value==null||value===''?'—':value)).join('|'),
};
vm.createContext(detailContext);vm.runInContext(functionSource('realtimeContainerLabel')+functionSource('realtimeRouteMode')+functionSource('realtimeQuoteDetails'),detailContext);
const transferDetails=detailContext.realtimeQuoteDetails({viaWay:2,viaTerminals:[{terminalName:'Ulsan'}]});
assert(transferDetails.includes('中转/直达:VIA Ulsan'),'expanded details must identify transfer mode and port');

const keyContext={S:{sales:{quoteKeyRegistry:new Map(),quoteKeySequence:0}}};
vm.createContext(keyContext);vm.runInContext(functionSource('quoteSelectionKey'),keyContext);
const opaqueKey=keyContext.quoteSelectionKey('realtime','internal-content-identifier');
assert.equal(opaqueKey,'realtime-1');
assert.equal(keyContext.quoteSelectionKey('realtime','internal-content-identifier'),opaqueKey,'row keys remain stable across result rerenders');
assert(!opaqueKey.includes('internal-content-identifier'),'row keys do not expose quote details in markup attributes');

const collapseContext={sessionStorage:{getItem:()=> '0'}};
vm.createContext(collapseContext);
vm.runInContext(functionSource('salesSourceCollapseKey')+functionSource('salesSourceIsCollapsed'),collapseContext);
assert.equal(collapseContext.salesSourceIsCollapsed('space'),true,'local capacity ignores session memory and resets collapsed');
assert.equal(collapseContext.salesSourceIsCollapsed('local'),false,'local rates keep their existing default');
assert(source.includes("setSalesSourceCollapsed('space',true)"),'each intentional sales query collapses local capacity');

const actions={quoteEditorSelect(){},quoteEditorSelectedCtypes:()=>[],quotePortForSelection:item=>item,quotePortMatches:()=>[],
 quotePickRows:()=>[],syncQuoteTableSelectAll(){},updateQuoteSelectionCount(){},currentCatTab:()=> 'rates',renderQuotePage(){},quotePickAnchor:null};
const localSpaceItem={quoteKey:'space-local',pol:'Ningbo',pod:'Santos',carrier:'MSC',vessel_voyage:'MSC TEST / 001W',container_type:'40HQ/HC',price_usd:1200,valid_from:'2026-10-20',valid_to:'2026-10-31'};
const toggleContext={...context,...actions,S:{sales:{byKey:{local:{pol:'Shanghai',pod:'Santos'}},quoteSelection:new Map(),quoteSpaceSelection:new Map(),companyQuoteItems:new Map([['company',companyItem]]),realtimeQuoteItems:new Map([['slot',slot]]),localSpaceQuoteItems:new Map([['space-local',localSpaceItem]]),quoteView:'rates'}}};
vm.createContext(toggleContext);vm.runInContext(functionSource('toggleQuoteSelection'),toggleContext);
vm.runInContext(functionSource('applyQuoteSelection'),toggleContext);
const checkbox=dataset=>({dataset,checked:true,closest:()=>({})});
toggleContext.toggleQuoteSelection(checkbox({quoteSource:'company',quoteKey:'company'}));
toggleContext.toggleQuoteSelection(checkbox({quoteSource:'realtime',quoteKey:'slot'}));
toggleContext.toggleQuoteSelection(checkbox({quoteSource:'local-space',quoteKey:'space-local'}));
assert.equal(toggleContext.S.sales.quoteSelection.size,1,'company-system rates enter the freight table');
assert.equal(toggleContext.S.sales.quoteSpaceSelection.size,2,'live and local capacity enter the independent capacity table');
assert.deepEqual(Array.from(toggleContext.S.sales.quoteSpaceSelection.get('slot').selected_ctypes),['20GP'],'live capacity must use the container type from its own selected quote row');
assert.equal(toggleContext.S.sales.quoteView,'space','selecting live capacity opens its table view');
assert.equal(toggleContext.S.sales.quoteSpaceSelection.get('space-local').containerType,'40HQ/HC','local capacity keeps its container type');
assert.equal(toggleContext.S.sales.quoteSpaceSelection.get('space-local').vesselVoyage,'MSC TEST / 001W','local capacity keeps vessel/voyage');
assert.equal(toggleContext.S.sales.quoteSpaceSelection.get('space-local').totalOceanPriceUsd,1200,'local capacity keeps its price');
console.log('PASS: company freight and live capacity rows normalize into their distinct quotation records.');
