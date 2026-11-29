const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const html = fs.readFileSync('web/index.html', 'utf8');

const foldStart = html.indexOf('function foldKey');
const foldEnd = html.indexOf('function buildAliasIndex', foldStart);
const habitStart = html.indexOf('function portHabitsCacheKey');
const habitEnd = html.indexOf('async function loadPortHabits', habitStart);
const autocompleteStart = html.indexOf('const AC_MAX = 12');
const autocompleteEnd = html.indexOf('function acQuery(kind', autocompleteStart);
assert.ok(foldStart >= 0 && foldEnd > foldStart, 'missing foldKey');
assert.ok(habitStart >= 0 && habitEnd > habitStart, 'missing port habit cache');
assert.ok(autocompleteStart >= 0 && autocompleteEnd > autocompleteStart, 'missing autocomplete ranking');

const store = new Map();
const localStorage = {
  getItem: key => store.has(key) ? store.get(key) : null,
  setItem: (key, value) => store.set(key, String(value)),
  removeItem: key => store.delete(key),
};
const habitContext = vm.createContext({
  S: { auth: { user_id: 'usr_one' }, portHabits: { user: 'usr_one', fetchedAt: 0, pol: [], pod: [], carrier: [] } },
  localStorage,
  console,
  Date,
  JSON,
  Number,
  String,
  PORT_HABITS_CACHE_PREFIX: 'freightboard.portHabits.v4.',
  PORT_HABITS_CACHE_TTL_MS: 86400000,
  PORT_HABITS_LIMIT: 8,
  portHabitsRevision: 0,
});
vm.runInContext(html.slice(foldStart, foldEnd) + html.slice(habitStart, habitEnd), habitContext);
habitContext.writePortHabitsCache({
  user: 'usr_one',
  fetchedAt: Date.now(),
  pol: [{ name: 'Shanghai', kind: 'port', count: 3, recent_count: 2, score: 2.5, last_searched_at: '2026-10-29T10:00:00+08:00' }],
  pod: [],
  carrier: [],
});
assert.equal(habitContext.readPortHabitsCache('usr_one').pol[0].name, 'Shanghai');
assert.equal(habitContext.readPortHabitsCache('usr_two'), null, 'cache is isolated by account');
habitContext.clearPortHabits();
assert.equal(store.size, 0, 'logout clears the current account cache');

const state = {
  master: {
    ports: [
      { n: 'Ningbo', c: 'Ningbo', e: 'Ningbo', y: 'ningbo', a: '', rs: [], k: 'both' },
      { n: 'Shanghai', c: 'Shanghai', e: 'Shanghai', y: 'shanghai', a: '', rs: [], k: 'both' },
      { n: 'Santos', c: 'Santos', e: 'Santos', y: 'santos', a: '', rs: [], k: 'pod' },
    ],
    portGroups: [],
    carriers: [
      { n: 'CMA', c: 'CMA', e: 'CMA CGM', a: '', k: 'both' },
      { n: 'MSK', c: 'MSK', e: 'MAERSK', a: '马士基', k: 'both' },
    ],
    routes: [],
  },
  portHabits: {
    user: 'usr_one',
    fetchedAt: Date.now(),
    pol: [{ name: 'Shanghai', kind: 'port', count: 5, recent_count: 3, score: 4.8, last_searched_at: '' }],
    pod: [{ name: 'Santos', kind: 'port', count: 5, recent_count: 4, score: 4.8, last_searched_at: '' }],
    carrier: [{ name: 'MSK', kind: 'carrier', count: 6, recent_count: 5, score: 5.2, last_searched_at: '' }],
  },
};
const autocompleteContext = vm.createContext({
  S: state,
  AC_MAX: 12,
  Intl,
  Number,
  String,
  Set,
  Map,
  splitAliases: value => String(value || '').split(',').map(item => item.trim()).filter(Boolean),
});
vm.runInContext(html.slice(foldStart, foldEnd) + html.slice(autocompleteStart, autocompleteEnd), autocompleteContext);
const salesPol = { dataset: { tags: 'pol' } };
const idle = autocompleteContext.acSource('pol', salesPol);
assert.equal(idle[0].v, 'Shanghai', 'frequent ports lead when the sales input is empty');
const typed = autocompleteContext.acQueryItems(idle, 'ning');
assert.equal(typed[0].v, 'Ningbo', 'exact and prefix relevance beats frequency');
const pod = autocompleteContext.acSource('pod', { dataset: { tags: 'pod' } });
assert.equal(pod[0].v, 'Santos', 'origin and destination habits are independent');
const carriers = autocompleteContext.acSource('carrier', { dataset: { tags: 'carrier' } });
assert.equal(carriers[0].v, 'MSK', 'carrier selection frequency uses the same personal ordering');
assert.equal(carriers[0].habit_score, 5.2, 'candidate carries its decayed selection score');
assert.equal(carriers[0].habit_recent_count, 5, 'candidate carries its recent-20 search count');
const otherInput = autocompleteContext.acSource('pol', { dataset: {} });
assert.equal(otherInput[0].v, 'Ningbo', 'non-sales port inputs keep master-data order');

console.log('PASS: port habits stay account-scoped, cached locally, and order candidates without overriding text relevance.');
