const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('web/route-updates.js', 'utf8');
const start = source.indexOf('function spreadChartMarkup');
const end = source.indexOf('function insightsMarkup');
assert.ok(start >= 0 && end > start, 'spread chart renderer is present');

const context = {
  escapeHtml: value => String(value == null ? '' : value).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'),
  priceText: (value, currency) => String(currency || 'USD') + ' ' + Number(value).toLocaleString('en-US'),
  routeLabel: offer => offer.pol + ' → ' + offer.pod,
  sortedContainers: keys => Array.from(keys).sort(),
};
vm.createContext(context);
vm.runInContext(source.slice(start, end), context);

const offers = [
  {carrier:'CMA', pol:'Ningbo', pod:'Santos', cabs:{'20GP':{price:1000,currency:'USD'}}},
  {carrier:'CMA', pol:'Ningbo', pod:'Santos', cabs:{'20GP':{price:1020,currency:'USD'}}},
  {carrier:'MSC', pol:'Ningbo', pod:'Santos', cabs:{'20GP':{price:1050,currency:'USD'}}},
  {carrier:'COSCO', pol:'Ningbo', pod:'Santos', cabs:{'20GP':{price:1100,currency:'USD'}}},
  {carrier:'ONE', pol:'Ningbo', pod:'Santos', cabs:{'20GP':{price:2000,currency:'USD'}}},
];
const html = context.spreadChartMarkup(offers);
assert.doesNotMatch(html, /ru-spread-carriers/, 'bottom carrier legend is removed');
for (const carrier of ['CMA','MSC','COSCO','ONE']) assert.equal((html.match(new RegExp('<b>' + carrier + '</b>', 'g')) || []).length, 1, carrier + ' appears once per container');
for (const position of ['8.00%','36.00%','64.00%','92.00%']) assert.ok(html.includes('left:' + position), 'points use the full track evenly: ' + position);
assert.match(html, /USD 1,000/);
assert.match(html, /USD 2,000/);
assert.match(html, /5 条报价 · 4 家船司/);
console.log('PASS: spread chart spaces points evenly, deduplicates carriers, and labels them directly.');
