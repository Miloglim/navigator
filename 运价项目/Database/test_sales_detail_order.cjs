const fs = require('fs');
const assert = require('assert');

const source = fs.readFileSync('web/index.html', 'utf8');
const flatStart = source.indexOf('function salesFlatDetailHtml');
const flatEnd = source.indexOf('function renderSalesTable', flatStart);
const flat = source.slice(flatStart, flatEnd);
assert.ok(flatStart >= 0 && flatEnd > flatStart);
assert.ok(flat.indexOf("imagesBlock(r.images,120)") < flat.indexOf("fieldValue('remark',r.remark)"));
assert.ok(flat.includes("salesSystemInfoButton([['来源群',r.source_group]"), 'space system metadata moves into the corner info trigger');
assert.ok(!flat.includes('<span class="lbl">条目 ID</span>'), 'space detail body no longer repeats the system ID block');

const tableStart = source.indexOf('function renderSalesTable');
const tableEnd = source.indexOf('function highlightPorts', tableStart);
const table = source.slice(tableStart, tableEnd);
assert.match(table, /<th>消息时间<\/th>/, 'flat sales table labels the primary timestamp as message time');
assert.match(table, /data-label="消息时间"[^\n]*salesTableTimeHtml\(r\.message_time\)/, 'space summary renders message time');
assert.doesNotMatch(table, /data-label="入库"[^\n]*salesTableTimeHtml\(r\.synced_at\)/, 'space summary no longer renders entry time');

const groupedStart = source.indexOf('function detailRow');
const groupedEnd = source.indexOf('function rowByDid', groupedStart);
const grouped = source.slice(groupedStart, groupedEnd);
assert.ok(groupedStart >= 0 && groupedEnd > groupedStart);
assert.match(grouped, /termsBlock\+rawBlock\+filesBlock/, 'rate detail keeps business content directly below route-service terms');
assert.ok(grouped.includes('salesSystemInfoButton('), 'rate detail moves source metadata into the corner info trigger');
assert.ok(!grouped.includes('kv(\'条目 ID\''), 'rate detail body no longer repeats the system ID block');

const foldedStart = source.indexOf('function renderSalesFolded');
const foldedEnd = source.indexOf('function detailRow', foldedStart);
const folded = source.slice(foldedStart, foldedEnd);
assert.match(folded, /salesSortHeader\('message_time','消息时间'\)/, 'grouped rate table labels the primary timestamp as message time');
assert.match(folded, /sales-source-rate-table\{table-layout:fixed!important;width:min\(100%,1440px\)!important;min-width:0!important;max-width:1440px;/, 'grouped rate table fills the available width without horizontal scrolling');
assert.match(folded, /white-space:nowrap;overflow:hidden;text-overflow:ellipsis/, 'rate cells use single-line ellipsis instead of wrapping');
assert.ok(source.includes('<div id="table-container" style="overflow-x:hidden"></div>'), 'rate container never exposes horizontal scrolling');
assert.match(folded, /<th>起运港<\/th>/, 'grouped rate table renders origin as its own column');
assert.match(folded, /<th>目的港<\/th>/, 'grouped rate table renders destination as its own column');
assert.doesNotMatch(folded, /<th>起运港 \/ 目的港<\/th>/, 'origin and destination must not share a combined header');
assert.match(folded, /quotePortCell\(q,'pol'\)/, 'grouped rate rows render origin separately');
assert.match(folded, /quotePortCell\(q,'pod'\)/, 'grouped rate rows render destination separately');
assert.match(folded, /data-label="消息时间"[^\n]*salesTableTimeHtml\(q\.message_time\)/, 'rate summary renders message time');
assert.doesNotMatch(folded, /data-label="入库"[^\n]*salesTableTimeHtml\(q\.synced_at\)/, 'rate summary no longer renders entry time');

const highlightStart = source.indexOf('function highlightPorts');
const highlightEnd = source.indexOf('function toggleRow', highlightStart);
assert.ok(highlightStart >= 0 && highlightEnd > highlightStart);
const highlightContext = {
  S:{sales:{polTags:[],podTags:['Jeddah']},master:{ports:[]}},
  $:id=>id==='sf-global-query'?{checked:true}:null,
  splitAliases:()=>[],
  esc:value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'),
};
require('vm').runInNewContext(source.slice(highlightStart,highlightEnd),highlightContext);
const highlighted=highlightContext.highlightPorts('Shanghai to Jeddah','Shanghai','Jeddah');
assert.ok(highlighted.includes('<mark')&&highlighted.includes('Jeddah'),'active global-query port is highlighted');
assert.ok(!highlighted.includes('<mark style="background:#ffe58f;padding:0 2px;border-radius:2px">Shanghai</mark>'),'unselected row origin is not highlighted');
const highlightedRates=highlightContext.highlightSalesMatches('Shanghai to Jeddah USD 4900/6400',{pol:'Shanghai',pod:'Jeddah',cab:{'20GP':'4900','40HQ/HC':'6400'}},'rates');
assert.ok(highlightedRates.includes('>4900</mark>')&&highlightedRates.includes('>6400</mark>'),'opened rate highlights matching price amounts in the source message');
const unrelatedRate=highlightContext.highlightSalesMatches('Shanghai to Jeddah USD 14900/9999',{pol:'Shanghai',pod:'Jeddah',cab:{'20GP':'4900','40HQ/HC':'6400'}},'rates');
assert.ok(!unrelatedRate.includes('>4900</mark>'),'rate highlighting respects numeric boundaries');

console.log('PASS: sales rate and space prioritize message time, rate highlighting, and readable details.');
