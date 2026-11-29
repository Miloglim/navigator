const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('web/route-updates.js', 'utf8');
const start = source.indexOf('function historyFor');
const end = source.indexOf('function lineChartCurrencies');
assert.ok(start >= 0 && end > start, 'weekly trend functions are present');

const context = {
  displayPort: value => String(value || '').replace(/\s*[（(][A-Za-z]{2}[)）]\s*$/, ''),
};
vm.createContext(context);
vm.runInContext(source.slice(start, end), context);

const offer = (carrier, history) => ({
  pol: 'Ningbo', pod: 'Santos', route: 'ECSA', carrier,
  updated_at: '2026-10-22 10:00:00', valid_from: '2026-10-01', valid_to: '2026-11-20',
  cabs: {'20GP': {price: history[history.length - 1].price, currency: 'USD'}},
  price_history: {'20GP': history},
});

const series = context.lineSeries([
  offer('MSC', [
    {at: '2026-10-05 09:00:00', price: 1000, currency: 'USD'},
    {at: '2026-10-08 09:00:00', price: 1200, currency: 'USD'},
    {at: '2026-10-22 09:00:00', price: 1100, currency: 'USD', is_current: true},
  ]),
  offer('COSCO', [
    {at: '2026-10-15 09:00:00', price: 1300, currency: 'USD'},
    {at: '2026-10-22 09:00:00', price: 1400, currency: 'USD', is_current: true},
  ]),
], '20GP', 'USD');

assert.equal(series.length, 2, 'each carrier keeps its own line');
const msc = series.find(item => item.label.includes('MSC'));
const cosco = series.find(item => item.label.includes('COSCO'));
assert.ok(msc && cosco);
assert.equal(msc.points[0].price, 1100, 'same-week low/high midpoint is used');
assert.equal(msc.points[0].low, 1000);
assert.equal(msc.points[0].high, 1200);
assert.equal(msc.points[1].carried, true, 'missing week carries the previous midpoint');
assert.equal(msc.points[1].price, 1100);
assert.equal(msc.points[msc.points.length - 1].time, cosco.points[cosco.points.length - 1].time, 'all carrier lines extend to the latest observed week');
assert.equal(msc.label, 'MSC', 'legend text is the carrier only');
assert.match(source, /ru-chart-end-label/, 'latest prices render inside the chart');
assert.doesNotMatch(source, /<b>' \+ escapeHtml\(priceText\(item\.current/, 'legend no longer renders current price');
console.log('PASS: route price trend uses weekly high-low midpoints, carrier lines, and carry-forward continuity.');
