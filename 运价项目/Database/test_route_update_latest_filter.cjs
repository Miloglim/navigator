const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('web/route-updates.js', 'utf8');
const badgeStart = source.indexOf('function eventBadge');
const badgeEnd = source.indexOf('function validFromText', badgeStart);
const filterStart = source.indexOf('function offerMatchesFilter');
const filterEnd = source.indexOf('function buildGroups', filterStart);
assert.ok(badgeStart >= 0 && badgeEnd > badgeStart && filterStart >= 0 && filterEnd > filterStart);

const context = {
  EVENT_LABELS: {price_down:'降价', new:'最新', price_up:'涨价', expiring:'即将失效', no_change:'价格稳定'},
  escapeHtml: value => String(value == null ? '' : value),
  validText: value => String(value || '').slice(5, 10).replace('-', '/'),
};
vm.createContext(context);
vm.runInContext(source.slice(badgeStart, badgeEnd) + source.slice(filterStart, filterEnd), context);

const badge = context.eventBadge({event_type:'new', updated_at:'2026-10-31 10:20:00'}, '');
assert.match(badge, />最新</);
assert.match(badge, /10\/31/);
assert.equal(context.offerMatchesFilter({event_type:'new'}, 'new'), true);
assert.equal(context.offerMatchesFilter({event_type:'price_down'}, 'new'), false);
console.log('PASS: latest filter uses the new-entry classification and its badge includes the date.');
