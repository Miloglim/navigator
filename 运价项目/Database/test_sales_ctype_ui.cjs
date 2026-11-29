const assert=require('assert');
const fs=require('fs');
const vm=require('vm');

const html=fs.readFileSync('web/index.html','utf8');
assert.ok(html.includes('role="group" aria-label="柜型显示，可多选"'));
const filterStart=html.indexOf('class="sales-ctype-options"'),filterEnd=html.indexOf('</div>',filterStart);
assert.ok(!html.slice(filterStart,filterEnd).includes('value="40GP"'),'40GP is implicit under 40HQ/HC in the filter UI');
assert.ok(!html.includes('可多选；船司线上查价仅支持一种柜型，线上查价在下方独立选择'));
assert.ok(html.includes('id="sales-missing-rate-ding"'));
assert.ok(html.includes('如果您没有查到预期价格，请“叮”我一下 :D'));
assert.ok(!html.slice(html.indexOf('sales-ctype-filter'),html.indexOf('sales-query-action-group')).includes('sales-missing-rate-ding'));
assert.ok(html.includes('function notifyMissingRate(button)'));
const start=html.indexOf('function syncSalesCtypes');
const end=html.indexOf('function salesExactFilters',start);
assert.ok(start>=0 && end>start);
const source=html.slice(start,end);
assert.ok(!source.includes('input.checked=false'));
assert.ok(source.includes("const checked=inputs.filter(input=>input.checked).map(input=>input.value)"));
assert.ok(source.includes("$('sf-ctype').value=checked.length?normalizeSalesCtypes(checked.join(',')): ''"));

const keyStart=html.indexOf('const LOCAL_QUOTE_CTYPE_SEPARATOR');
const keyEnd=html.indexOf('const COMPANY_SORT_LABELS',keyStart);
assert.ok(keyStart>=0 && keyEnd>keyStart);
const keyContext={ctype:''};
keyContext.$=id=>id==='sf-ctype'?{value:keyContext.ctype}:null;
vm.createContext(keyContext);
vm.runInContext(html.slice(keyStart,keyEnd),keyContext);
const quote={content_key:'quote-base'};
keyContext.ctype='20GP';
const key20=keyContext.localQuoteSelectionKey(quote);
keyContext.ctype='40HQ/HC';
const key40=keyContext.localQuoteSelectionKey(quote);
assert.notEqual(key20,key40);
assert.equal(keyContext.localQuoteBaseKey(key20),'quote-base');
assert.equal(keyContext.localQuoteBaseKey(key40),'quote-base');
const cabStart=html.indexOf('function quoteEditorCab');
const cabEnd=html.indexOf('function quoteEditorValues',cabStart);
assert.ok(cabStart>=0 && cabEnd>cabStart);
vm.runInContext(html.slice(cabStart,cabEnd),keyContext);
assert.deepStrictEqual(JSON.parse(JSON.stringify(keyContext.quoteEditorCab({
  selected_ctype:'40HQ/HC',cab:{'20GP':1000,'40HQ/HC':1800,'40NOR':2500},
}))),{'40HQ/HC':1800});
assert.deepStrictEqual(JSON.parse(JSON.stringify(keyContext.quoteEditorCab({
  selected_ctypes:['20GP','40HQ/HC'],cab:{'20GP':1000,'40HQ/HC':1800,'40NOR':2500},
}))),{'20GP':1000,'40HQ/HC':1800});
assert.deepStrictEqual(JSON.parse(JSON.stringify(keyContext.quoteEditorCab({
  cab:{'20GP':1000,'40HQ/HC':1800},
}))),{'20GP':1000,'40HQ/HC':1800});
const mergeStart=html.indexOf('function quoteEditorIdentity(item)');
const mergeEnd=html.indexOf('function quoteEditorSelect',mergeStart);
assert.ok(mergeStart>=0 && mergeEnd>mergeStart);
keyContext.quoteEditorValues=(kind,item)=>item.values;
vm.runInContext(html.slice(mergeStart,mergeEnd),keyContext);
const item20={quoteSource:'local',quoteKey:'base::ctype:20GP',values:['CMA','Ningbo','Santos','$1000','','']};
const item40={quoteSource:'local',quoteKey:'base::ctype:40HQ/HC',values:['CMA','Ningbo','Santos','','$1800','Nov-6']};
assert.equal(keyContext.quoteEditorIdentity(item20),keyContext.quoteEditorIdentity(item40));
assert.deepStrictEqual(Array.from(keyContext.quoteEditorMergedValues('rates',[item20,item40])),['CMA','Ningbo','Santos','$1000','$1800','Nov-6']);
const visibleStart=html.indexOf('const SALES_FILTER_CTYPES');
const visibleEnd=html.indexOf('function salesExactFilters',visibleStart);
assert.ok(visibleStart>=0 && visibleEnd>visibleStart);
vm.runInContext(html.slice(visibleStart,visibleEnd),keyContext);
keyContext.ctype='40HQ/HC';
assert.deepStrictEqual(Array.from(keyContext.salesVisibleCtypes()),['40HQ/HC','40GP']);
keyContext.ctype='20GP,40HQ/HC';
assert.deepStrictEqual(Array.from(keyContext.salesVisibleCtypes()),['20GP','40HQ/HC','40GP']);
keyContext.ctype='';
assert.deepStrictEqual(Array.from(keyContext.salesVisibleCtypes()),['20GP','40HQ/HC','40GP','40NOR','45HQ/HC']);
assert.ok(html.includes('.sales-rate-table.sales-rate-single-ctype'));
assert.ok(html.includes('width:100%; min-width:0; max-width:none'));
assert.ok(html.includes("COLS.length===1?' sales-rate-single-ctype':'"));
const detailStart=html.indexOf('function detailRow');
const detailEnd=html.indexOf('function closeLocalRateDetail',detailStart);
assert.ok(detailStart>=0 && detailEnd>detailStart);
assert.ok(html.slice(detailStart,detailEnd).includes("8+salesVisibleCtypes().length"));
assert.ok(!html.slice(detailStart,detailEnd).includes('colspan="12"'));
console.log('PASS: container filter supports multi-select and passes only chosen cabinets');
