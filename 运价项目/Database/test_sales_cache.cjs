const assert=require('assert');
const fs=require('fs');
const vm=require('vm');

const html=fs.readFileSync('web/index.html','utf8');
const start=html.indexOf('const SALES_CACHE_MAX_ENTRIES');
const end=html.indexOf('async function salesLoad',start);
assert.ok(start>=0&&end>start,'sales cache helpers exist');

const context={S:{sales:{tabCache:{}}},URLSearchParams};
vm.createContext(context);
vm.runInContext(html.slice(start,end),context);

const first=new URLSearchParams('query_id=one&limit=50&offset=0&group=A');
const second=new URLSearchParams('query_id=two&activity=intentional&limit=50&offset=0&group=A');
const key=context.salesCacheKey('user-one','rates',first);
assert.equal(key,context.salesCacheKey('user-one','rates',second));
assert(!key.includes('query_id=')&&!key.includes('activity='));

context.saveSalesCachedResult('rates',key,{total:1,data:['cached'],feedbackEnabled:true});
assert.deepEqual(JSON.parse(JSON.stringify(context.salesCachedResult('rates',key))),{
  key,total:1,data:['cached'],feedbackEnabled:true
});
context.saveSalesCachedResult('rates',context.salesCacheKey('user-one','rates',new URLSearchParams('limit=50&offset=0&group=B')),{total:2,data:['second']});
assert.equal(context.S.sales.tabCache.rates.length,2);
for(let i=0;i<10;i++) context.saveSalesCachedResult('rates','key-'+i,{total:i,data:[]});
assert.equal(context.S.sales.tabCache.rates.length,8);
console.log('PASS: sales cache ignores query activity ids and retains multiple filter results');
