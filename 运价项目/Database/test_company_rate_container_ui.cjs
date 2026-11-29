const assert=require('assert');
const fs=require('fs');
const vm=require('vm');

const html=fs.readFileSync('web/index.html','utf8');
const mapStart=html.indexOf('function companyPriceMap');
const mapEnd=html.indexOf('function quoteSelectionKey',mapStart);
const visibleStart=html.indexOf('function companyVisiblePriceUnits');
const visibleEnd=html.indexOf('function companyPriceValue',visibleStart);
const valueStart=visibleEnd;
const valueEnd=html.indexOf('const COMPANY_DEFAULT_SORT',valueStart);
assert.ok(mapStart>=0 && mapEnd>mapStart);
assert.ok(visibleStart>=0 && visibleEnd>visibleStart);
assert.ok(valueStart>=0 && valueEnd>valueStart);

const context={
  selected:'',
  currencyPriceText:(currency,value)=>String(currency||'')+' '+String(value??''),
  COMPANY_PRICE_SORT_FIELDS:{'20GP':'price_20gp','40HQ/HC':'price_40hq','40GP':'price_40gp','40NOR':'price_40nor','45HQ/HC':'price_45hq'},
};
context.$=id=>id==='sf-ctype'?{value:context.selected}:null;
vm.createContext(context);
vm.runInContext(html.slice(mapStart,mapEnd)+html.slice(visibleStart,visibleEnd)+html.slice(valueStart,valueEnd),context);

const full={
  item:{product_price:[
    {price_unit:'20GP',currency_code:'USD',show_price:1000},
    {price_unit:'40GP',currency_code:'USD',show_price:1500},
    {price_unit:'40HC',currency_code:'USD',show_price:1800},
    {price_unit:'NOR',currency_code:'USD',show_price:2500},
    {price_unit:'45HQ',currency_code:'USD',show_price:3200},
  ]},
};
const norOnly={item:{product_price:[{price_unit:'NOR',currency_code:'USD',show_price:2500}]}};
assert.deepStrictEqual(Array.from(context.companyRowsForPriceUnit([full,norOnly],'40HQ/HC')),[full]);
assert.deepStrictEqual(Array.from(context.companyRowsForPriceUnits([full,norOnly],['20GP','40NOR'])),[full,norOnly]);
assert.deepStrictEqual(Array.from(context.companyRowsForPriceUnit([full,norOnly],'')),[full,norOnly]);
assert.deepStrictEqual(Array.from(context.companyVisiblePriceUnits()),['20GP','40HQ/HC','40GP','40NOR','45HQ/HC']);
context.selected='40HQ/HC,40GP';
assert.deepStrictEqual(Array.from(context.companyVisiblePriceUnits()),['40HQ/HC','40GP']);
context.selected='20GP,40HQ/HC';
assert.deepStrictEqual(Array.from(context.companyVisiblePriceUnits()),['20GP','40HQ/HC']);
assert.deepStrictEqual(JSON.parse(JSON.stringify(context.companyPriceMap(full.item))),{
  '20GP':'USD 1000','40GP':'USD 1500','40HQ/HC':'USD 1800','40NOR':'USD 2500','45HQ/HC':'USD 3200',
});
const gridStart=html.indexOf('function companyRateGrid');
const gridEnd=html.indexOf('function toggleCompanyDetail',gridStart);
assert.ok(gridStart>=0 && gridEnd>gridStart);
assert.ok(!html.slice(gridStart,gridEnd).includes("style=\"visibility:hidden\""));
assert.ok(html.slice(gridStart,gridEnd).includes('const priceUnits=visiblePriceUnits.slice()'));
assert.ok(html.slice(gridStart,gridEnd).includes("visiblePriceUnits.length===1?' sales-rate-single-ctype':'"));
assert.ok(html.slice(visibleStart,visibleEnd).includes('companySelectedPriceUnit'));
const syncStart=html.indexOf('function syncSalesCtypes');
const syncEnd=html.indexOf('function salesExactFilters',syncStart);
assert.ok(html.slice(syncStart,syncEnd).includes("renderCompanyTask('company'"));
assert.ok(!html.slice(syncStart,syncEnd).includes("renderCompanyTask('realtime'"),'main cabinet filters do not rewrite the realtime component');
assert.ok(html.includes('function realtimeSelectedContainerType()'),'realtime owns its own cabinet state');
assert.ok(html.includes("payload.container_id=REALTIME_CONTAINER_IDS[realtimeSelectedContainerType()]||0"),'realtime query reads the independent cabinet');
assert.ok(html.includes('柜型已变化，请重新查询船司线上价格'));
console.log('PASS: company quote rows and columns follow one or more selected cabinets');
