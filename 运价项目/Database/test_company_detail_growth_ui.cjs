const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const source = fs.readFileSync('web/index.html', 'utf8');
const toggleStart = source.indexOf('function toggleCompanyCardDetail(');
const toggleEnd = source.indexOf('function closeCompanyDetail(', toggleStart);
const trackStart = source.indexOf('function trackRateDetailOpen(');
const trackEnd = source.indexOf('function toggleDetail(', trackStart);
assert(toggleStart >= 0 && toggleEnd > toggleStart);
assert(trackStart >= 0 && trackEnd > trackStart);
assert(source.includes("'sales_rate_detail:open':1"));

const opened = [];
const context = {
  trackRateDetailOpen: (target, label) => opened.push({target, label}),
  companyDetailItems: Array.from({length: 10}, (_, index) => ({price: String(1000 + index)})),
  companyRateDetails: item => '<div>' + item.price + '</div>',
  document: {querySelectorAll: selector => selector.includes('.cq-sub-detail-row') ? [cardDetail] : [cardOpener]},
};

const cardPanel = {innerHTML: ''};
const cardDetail = {hidden: true, querySelector: () => cardPanel};
const cardOpener = {setAttribute() {}};
const cardButton = {
  dataset: {companyDetail: '7'},
  closest(selector) {
    if (selector === '.cq-card') return card;
    if (selector === 'tr[data-company-entry]') return cardSource;
    return null;
  },
  setAttribute(name, value) {this[name] = value;},
};
const cardSource = {nextElementSibling: cardDetail};
const card = {};
cardDetail.matches = selector => selector === '.cq-sub-detail-row';

vm.createContext(context);
vm.runInContext(source.slice(toggleStart, toggleEnd), context);
context.toggleCompanyCardDetail(cardButton);
assert.deepStrictEqual(opened, [{target: 'company-card:7', label: '查看内询单详情'}]);
assert.equal(cardButton['aria-expanded'], 'true');
context.toggleCompanyCardDetail(cardButton);
assert.equal(opened.length, 1, 'closing the company card detail must not award experience');

const gridDetail = {hidden: true};
const gridHost = {dataset: {companyDetail: '9'}, innerHTML: ''};
const gridButton = {
  closest: selector => selector === 'tr' ? {nextElementSibling: gridDetail} : null,
  setAttribute(name, value) {this[name] = value;},
};
gridDetail.querySelector = () => gridHost;
context.toggleCompanyDetail(gridButton);
assert.deepStrictEqual(opened[1], {target: 'company-grid:9', label: '查看内询单详情'});
context.toggleCompanyDetail(gridButton);
assert.equal(opened.length, 2, 'closing the company grid detail must not award experience');

const events = [];
const trackContext = {
  S: {auth: {user_id: 'usr_sales'}},
  enqueueInteraction: event => events.push(event),
};
vm.createContext(trackContext);
vm.runInContext(source.slice(trackStart, trackEnd), trackContext);
trackContext.trackRateDetailOpen('company-card:7', '查看内询单详情');
assert.deepStrictEqual(JSON.parse(JSON.stringify(events)), [{
  event_type: 'ui_click', component: 'sales_rate_detail', component_label: '查看内询单详情',
  action: 'open', target: 'company-card:7',
}]);

trackContext.S.auth.user_id = '';
trackContext.trackRateDetailOpen('company-card:8', '查看内询单详情');
assert.equal(events.length, 1, 'anonymous detail opening must not queue growth');
console.log('PASS: company inquiry detail opening reuses rate-detail XP and closing is not awarded.');
