const assert=require('assert');
const fs=require('fs');
const vm=require('vm');

const source=fs.readFileSync('web/index.html','utf8');
for(const marker of [
  'id="sales-rate-group-actions"',
  'data-rate-group-mode="carrier"',
  'data-rate-group-mode="sender_group"',
  'function toggleSalesRateGroupMode',
  'function toggleSalesRateGroup',
  'function renderSalesRateGroups',
]) assert.ok(source.includes(marker),`missing rate grouping marker: ${marker}`);
assert.ok(source.includes("const groupActions=$('sales-rate-group-actions'), groupAllowed=tab==='rates';"), 'grouping controls are available on the rates tab');
assert.ok(source.includes('if(groupActions) groupActions.hidden=!groupAllowed;'), 'grouping controls follow the visible sales tab');

const groupStart=source.indexOf('function salesRateMessageTime');
const groupEnd=source.indexOf('function renderSalesRateGroups',groupStart);
assert.ok(groupStart>=0&&groupEnd>groupStart,'rate grouping aggregation functions missing');
const context={S:{sales:{rateGroupMode:'carrier',rateGroupOpen:new Set()}},foldKey:value=>String(value||'').trim().toLowerCase(),isHazCategory:value=>/HAZ|危险品|DG/i.test(String(value||''))};
vm.createContext(context);
vm.runInContext(source.slice(groupStart,groupEnd),context);
const groups=[
  {current:{carrier:'CMA',sender:'Alice',source_group:'Group A',message_time:'2026-11-10 09:00:00',etd:'2026-11-12',valid_to:'2026-11-25',cab:{'20GP':'100','40HQ/HC':'200'}}},
  {current:{carrier:'CMA',sender:'Bob',source_group:'Group A',message_time:'2026-11-10 10:00:00',etd:'2026-11-15',valid_to:'2026-12-01',cab:{'20GP':'90','40HQ/HC':'210'}}},
  {current:{carrier:'MSC',sender:'Alice',source_group:'Group A',message_time:'2026-11-10 08:00:00',etd:'2026-11-13',valid_to:'2026-11-28',cab:{'20GP':'95','40HQ/HC':'190'}}},
];
const carrierGroups=context.salesRateGroups(groups,'carrier');
assert.equal(carrierGroups.length,2);
assert.equal(carrierGroups[0].primary,'CMA');
assert.equal(carrierGroups[0].entries[0].row.sender,'Bob','group entries are newest first');
assert.equal(context.salesRateGroupLowest(carrierGroups[0].entries,'20GP').value,90,'lowest 20GP price is selected');
assert.equal(context.salesRateGroupLowest(carrierGroups[0].entries,'40HQ/HC').value,200,'lowest 40HQ price is selected');
assert.equal(context.salesRateGroupEarliest(carrierGroups[0].entries,'etd').sender,'Alice','group ETD uses the earliest sailing');
assert.equal(context.salesRateGroupEarliest(carrierGroups[0].entries,'valid_to').sender,'Alice','group validity uses the earliest expiry');
assert.equal(context.salesRateGroupSorted(carrierGroups,{field:'price',container:'20GP',direction:'desc'})[0].primary,'MSC');
assert.equal(context.salesRateGroupDetailSorted(carrierGroups[0].entries,{field:'message_time',direction:'asc'})[0].row.sender,'Alice');
assert.equal(context.salesRateNextSort(null,'price','20GP').direction,'asc');
assert.equal(context.salesRateNextSort({key:'price:20GP',field:'price',container:'20GP',direction:'asc'},'price','20GP').direction,'desc');
assert.equal(context.salesRateNextSort({key:'price:20GP',field:'price',container:'20GP',direction:'desc'},'price','20GP'),null);
const senderGroups=context.salesRateGroups(groups,'sender_group');
assert.equal(senderGroups.length,2,'sender + source group is the aggregation key');
assert.ok(senderGroups.every(group=>group.primary&&group.source==='Group A'),'sender and source group are stored separately');

const toggleStart=source.indexOf('function toggleSalesRateGroupMode');
const toggleEnd=source.indexOf('\nfunction toggleSalesRateGroup(',toggleStart);
const toggleContext={S:{sales:{rateGroupMode:null,rateGroupOpen:new Set(['old'])}},currentCatTab:()=> 'rates',renderSalesFolded:()=>{toggleContext.rendered=(toggleContext.rendered||0)+1;},updateSalesRateGroupButtons:()=>{},document:{querySelectorAll:()=>[]}};
vm.createContext(toggleContext);
vm.runInContext(source.slice(toggleStart,toggleEnd),toggleContext);
toggleContext.toggleSalesRateGroupMode('carrier');
assert.equal(toggleContext.S.sales.rateGroupMode,'carrier');
assert.equal(toggleContext.S.sales.rateGroupOpen.size,0);
assert.equal(toggleContext.rendered,1);
toggleContext.toggleSalesRateGroupMode('carrier');
assert.equal(toggleContext.S.sales.rateGroupMode,null,'clicking active mode restores default');

const groupToggleStart=source.indexOf('function toggleSalesRateGroup(');
const groupToggleEnd=source.indexOf('\nfunction toggleLocalSpaceRow',groupToggleStart);
const groupToggleContext={S:{sales:{rateGroupOpen:new Set()}},renderSalesFolded:()=>{groupToggleContext.rendered=(groupToggleContext.rendered||0)+1;}};
vm.createContext(groupToggleContext);
vm.runInContext(source.slice(groupToggleStart,groupToggleEnd),groupToggleContext);
groupToggleContext.toggleSalesRateGroup('carrier:cma');
assert.deepEqual([...groupToggleContext.S.sales.rateGroupOpen],['carrier:cma']);
groupToggleContext.toggleSalesRateGroup('carrier:msc');
assert.deepEqual([...groupToggleContext.S.sales.rateGroupOpen],['carrier:msc'],'opening another aggregate closes the previous one');
groupToggleContext.toggleSalesRateGroup('carrier:msc');
assert.equal(groupToggleContext.S.sales.rateGroupOpen.size,0,'clicking the open aggregate closes it');

const renderStart=source.indexOf('function renderSalesRateGroups');
const renderEnd=source.indexOf('function renderSalesFolded',renderStart);
const container={innerHTML:'',querySelectorAll:()=>[]};
const renderContext={
  S:{sales:{rateGroupMode:'carrier',rateGroupOpen:new Set()}},$:id=>id==='table-container'?container:null,
  esc:value=>String(value??''),jsArg:value=>JSON.stringify(value),quoteSelectAllHeader:()=>'<th>pick</th>',
  quoteRow:(row,gi)=>`<tr data-quote-row="${gi}"></tr>`,quotePortCell:(row,side)=>`<td data-label="${side==='pol'?'起运港':'目的港'}">${row[side]||''}</td>`,
  foldValid:()=>'valid',fmtEtd:value=>value||'—',currencyCode:()=> 'USD',currencyPriceText:(currency,value)=>currency+' '+value,
  salesTableTimeHtml:value=>value||'—',syncQuoteTableSelectAll:()=>{},addOverflowTitles:()=>{},
  updateSalesRateGroupButtons:()=>{},document:{querySelectorAll:()=>[]},foldKey:value=>String(value||'').trim().toLowerCase(),
  isHazCategory:value=>/HAZ|危险品|DG/i.test(String(value||'')),
};
vm.createContext(renderContext);
vm.runInContext(source.slice(groupStart,renderEnd),renderContext);
renderContext.renderSalesRateGroups(groups,['20GP','40HQ/HC']);
assert.match(container.innerHTML,/CMA/);
assert.match(container.innerHTML,/USD 90/);
assert.match(container.innerHTML,/data-rate-group-sort="group"/);
assert.match(container.innerHTML,/data-rate-group-sort="etd"/);
assert.match(container.innerHTML,/data-rate-group-sort="validity"/);
assert.match(container.innerHTML,/data-rate-group-sort="price:20GP"/);
assert.match(container.innerHTML,/data-rate-group-sort="message_time"/);
assert.doesNotMatch(container.innerHTML,/data-quote-row=/, 'collapsed aggregate rows do not render the detail list');
assert.doesNotMatch(container.innerHTML,/覆盖报价/);
assert.match(container.innerHTML,/sales-carrier-cell/);
assert.doesNotMatch(container.innerHTML,/data-label="起运港"/,'main aggregate rows omit origin to leave room for grouping text');
assert.doesNotMatch(container.innerHTML,/data-label="目的港"/,'main aggregate rows omit destination to leave room for grouping text');
assert.ok(container.innerHTML.includes('class="price" style="color:var(--price-red);"'));
renderContext.S.sales.rateGroupOpen.add('carrier:cma\u0001general');
renderContext.renderSalesRateGroups(groups,['20GP','40HQ/HC']);
assert.match(container.innerHTML,/data-quote-row=/, 'expanded aggregate rows render the detail list');
assert.match(container.innerHTML,/sales-rate-group-detail-wrap/);
assert.match(container.innerHTML,/data-rate-group-sort="carrier"/);
assert.match(container.innerHTML,/data-rate-group-sort="pol"/);
assert.match(container.innerHTML,/data-rate-group-sort="pod"/);
assert.equal((container.innerHTML.match(/class="sales-price-col"/g)||[]).length,2,'expanded detail table reuses one equal-width column per container type');
assert.match(source,/\.sales-rate-group-detail-wrap\s*\{[^}]*border-left:3px solid #567087/,'expanded rows keep a compact hierarchy guide');
assert.match(source,/\.sales-rate-group-detail-table\s*\{[^}]*width:100%!important/,'expanded detail table uses the full available width');
assert.match(source,/#view-sales \.sales-rate-group-detail-table col\.sales-price-col\s*\{\s*width:8%;/,'detail container price columns use an equal width');
assert.ok(source.includes('#view-sales .sales-rate-group-detail-table th.sales-rate-price-head,'), 'detail price headers share the centered alignment');
assert.doesNotMatch(container.innerHTML,/组内报价/);
assert.ok(source.includes('.sales-rate-group-label-button small { margin-left:12px; color:var(--ink-muted); font:500 10.5px/1.3 var(--font-body); }'));

console.log('PASS: all-user rate grouping, one-open aggregate details, lowest prices and message ordering.');
