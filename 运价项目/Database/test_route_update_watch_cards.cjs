const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('web/route-updates.js', 'utf8');
const stylesheet = fs.readFileSync('web/route-updates.css', 'utf8');
const index = fs.readFileSync('web/index.html', 'utf8');
const start = source.indexOf('function watchTypeLabel');
const end = source.indexOf('function offerMatchesFilter', start);
assert.ok(start >= 0 && end > start, 'watch card renderer is present');

const context = {
  escapeHtml: value => String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;'),
};
vm.createContext(context);
vm.runInContext(source.slice(start, end), context);

const html = context.watchesMarkup([
  {watch_id:'watch-lane',kind:'lane',label:'Ningbo → Santos · ECSA'},
  {watch_id:'watch-pol',kind:'pol',label:'Shanghai'},
]);
assert.equal((html.match(/class="ru-watch-card"/g) || []).length, 2, 'each followed route uses its own card');
assert.equal((html.match(/data-ru-action="delete-watch"/g) || []).length, 2, 'each card keeps its own remove action');
assert.doesNotMatch(html, /ru-watch-tag/, 'old watch tag markup is removed');
assert.match(html, />关注航线</);
assert.match(source, /insightsMarkup\(card\)/);
assert.doesNotMatch(source, /insightsMarkup\(card\.offers, card\.key\)/);
assert.match(source, /data-watch-key=/);
assert.doesNotMatch(source, /insightsMarkup\(data\)/);
assert.match(source, /return '<article class="ru-route-card"/);
assert.match(source, /class="ru-route-card-summary"/);
assert.doesNotMatch(source, /ru-route-expand/);
assert.match(source, /ru-route-summary-table is-desktop/);
assert.match(source, /ru-route-summary-table is-mobile/);
assert.match(source, /ru-summary-price-old/);
assert.match(source, /ru-summary-current/);
const offerStart = source.indexOf('function offerTableMarkup');
const offerEnd = source.indexOf('function inquiryTableMarkup', offerStart);
assert.ok(offerStart >= 0 && offerEnd > offerStart, 'route detail table renderer is present');
const offerSource = source.slice(offerStart, offerEnd);
assert.match(offerSource, /data-ru-action="detail-rate"/);
assert.doesNotMatch(offerSource, />加入报价</);
assert.doesNotMatch(offerSource, />继续查询</);
assert.doesNotMatch(offerSource, />复制航线</);
assert.match(stylesheet, /\.ru-route-cards \{ display:grid; grid-template-columns:minmax\(0,1fr\);/);
assert.match(stylesheet, /th\.sales-rate-price-head,[\s\S]*th\.sales-action-head \{ text-align:center;/);
assert.match(stylesheet, /td\.sales-action-column > \.ru-rate-actions \{ justify-content:center;/);
assert.match(stylesheet, /\.ru-route-summary-table\.is-mobile \{ display:none;/);
assert.match(stylesheet, /\.ru-route-summary-table\.is-desktop \{ display:none !important;/);
assert.doesNotMatch(stylesheet, /\.ru-route-summary-table \.qrow:hover/);
assert.match(stylesheet, /td\.ru-summary-price-cell:hover/);
assert.match(stylesheet, /\.ru-watch-card \{ display:flex;/);
assert.match(source, /data-ru-action="toggle-inquiry-group-mode"/);
assert.match(source, /ru-inquiry-group-detail-table/);
const groupStart = source.indexOf('function inquiryCarrierGroups');
const groupEnd = source.indexOf('function inquiryRowsMarkup', groupStart);
assert.ok(groupStart >= 0 && groupEnd > groupStart, 'inquiry carrier grouping exists');
const groupContext = {text:value => String(value == null ? '' : value).trim()};
vm.createContext(groupContext);
vm.runInContext(source.slice(groupStart, groupEnd), groupContext);
const groups = groupContext.inquiryCarrierGroups([
  {carrier:'CMA',price:3200,queried_at:'2026-11-11 10:00:00'},
  {carrier:'CMA',price:3100,queried_at:'2026-11-11 11:00:00'},
  {carrier:'MSC',price:3050,queried_at:'2026-11-11 09:00:00'},
]);
assert.deepEqual(Array.from(groups, group => group.carrier), ['CMA','MSC']);
assert.equal(groups[0].entries.length, 2);
assert.equal(groups[0].lowest.row.price, 3100);
const chartStart = source.indexOf('function inquiryActivePrices');
const chartEnd = source.indexOf('function inquiryRowsMarkup', chartStart);
assert.ok(chartStart >= 0 && chartEnd > chartStart, 'inquiry chart source helpers exist');
const chartContext = {text:value => String(value == null ? '' : value).trim()};
vm.createContext(chartContext);
vm.runInContext(source.slice(chartStart, chartEnd), chartContext);
const chartCard = {
  inquiry: {
    active_prices: [{carrier:'MSC',container_type:'20GP',price:2850,queried_at:'2026-11-11 09:00:00',currency:'USD'}],
    prices: [
      {carrier:'MSC',container_type:'20GP',price:2500,queried_at:'2026-02-01 09:00:00',currency:'USD',task_id:'old'},
      {carrier:'MSC',container_type:'20GP',price:2850,queried_at:'2026-11-11 09:00:00',currency:'USD',task_id:'new'},
    ],
  },
};
assert.equal(chartContext.inquiryActivePrices(chartCard).length, 1);
assert.match(source, /changeChartMarkup\(card\.offers, chartStateFor\(card\.key\), '群运价'\)/);
assert.match(source, /changeChartMarkup\(card\.offers \|\| \[\], chartState, '群运价'\)/);
assert.doesNotMatch(source, /inquiryChartOffers/);
assert.match(index, /if \(currentCatTab\(\) === 'rates'\) \{\s*if \(!S\.sales\.queried\)/);
assert.match(index, /currentCatTab\(\)==='updates'/);
console.log('PASS: followed routes stay expanded and startup profile loading does not remount the route page.');
