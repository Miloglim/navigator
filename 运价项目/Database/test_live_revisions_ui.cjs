const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const html = fs.readFileSync("web/index.html", "utf8");
assert.match(html, /const LIVE_REVISION_ROUTE = '\/api\/live-revision'/);
assert.match(html, /startLiveRevisions\(\);/);
assert.match(html, /fetch\(LIVE_REVISION_ROUTE,\{cache:'no-store',signal:/);
assert.match(html, /LIVE_REVISION_POLL_MS = 3000/);
assert.doesNotMatch(html, /new EventSource\(/);
assert.match(html, /Object\.keys\(PD\.open\|\|\{\}\)\.length\|\|Object\.keys\(PD_SAVE_PENDING\|\|\{\}\)\.length/);

function functionSource(name) {
  const match = html.match(new RegExp("(?:async )?function " + name + "\\([^]*?\\n\\}"));
  assert.ok(match, name + " must exist");
  return match[0];
}

const loadPendingSource = functionSource("loadPending");
assert.match(loadPendingSource, /refreshQueueDots\(\);/);
assert.doesNotMatch(loadPendingSource, /loadGroupStats\(|schedulePendingGroupStats\(/,
  "pending refreshes must wait for an explicit group-health load");
const groupStatsSource = functionSource("loadGroupStats");
assert.match(groupStatsSource, /if \(arguments\.length\) PD\.groupHours =/,
  "automatic health refreshes must preserve the selected time window");
assert.match(groupStatsSource, /PD_GROUP_STATS_CACHE_MS/,
  "health refreshes must reuse a short cache instead of rescanning history");
assert.match(groupStatsSource, /sequence !== PD\.groupLoadSeq/,
  "health refreshes must discard stale responses");

const scheduled = [];
const calls = { notificationLoad: 0, loadPending: 0, refreshQueueDots: 0, counts: [] };
const modal = {hidden: false};
const view = {classList: {contains: name => name === "active"}};
const context = vm.createContext({
  S: {auth: {user_id: "usr_admin"}, role: "ops", opsTab: "pending"},
  PD: {open: {7: true}, _unused: null},
  PD_SAVE_PENDING: {},
  document: {hidden: false, activeElement: null, querySelector: () => null},
  $: id => id === "notification-modal" ? modal : id === "view-ops" ? view : null,
  setNotificationCount: count => calls.counts.push(count),
  refreshQueueDots: () => { calls.refreshQueueDots += 1; },
  notificationLoad: async () => { calls.notificationLoad += 1; },
  loadPending: async () => { calls.loadPending += 1; },
  toast: () => {},
  clearTimeout: () => {},
  setTimeout: (fn, delay) => { scheduled.push([fn, delay]); return scheduled.length; },
});
vm.runInContext(`
const LIVE_PENDING_REFRESH_RETRY_MS=2000;
let liveRevisionPendingApply=false,liveRevisionPendingTimer=null,liveRevisionPending='',liveRevisionNotifications='';
${functionSource("stopLiveRevisions")}
${functionSource("applyLiveRevisionSnapshot")}
${functionSource("liveRevisionPendingCanRefresh")}
${functionSource("scheduleLiveRevisionPendingRefresh")}
globalThis.applySnapshot = applyLiveRevisionSnapshot;
globalThis.canRefreshPending = liveRevisionPendingCanRefresh;
globalThis.clearPendingEditor = () => { PD.open = {}; };
`, context);

(async () => {
  context.applySnapshot({
    pending: {revision: "p1", awaiting_count: 2},
    notifications: {revision: "n1", unread_count: 3},
  });
  assert.deepEqual(calls.counts, [3]);
  assert.equal(calls.loadPending, 0, "the initial snapshot establishes a baseline");

  context.applySnapshot({
    pending: {revision: "p2", awaiting_count: 3},
    notifications: {revision: "n2", unread_count: 4},
  });
  assert.deepEqual(calls.counts, [3, 4]);
  assert.equal(calls.notificationLoad, 1, "an open notification center refreshes immediately");
  assert.equal(calls.refreshQueueDots, 1);
  assert.equal(calls.loadPending, 0, "pending content is deferred while a card is open");
  assert.equal(scheduled.length, 1);

  context.clearPendingEditor();
  assert.equal(context.canRefreshPending(), true);
  await scheduled.shift()[0]();
  assert.equal(calls.loadPending, 1, "pending content refreshes once editing becomes safe");
  console.log("PASS: live revisions update counts immediately and defer pending list redraws while editing");
})().catch(error => { console.error(error); process.exitCode = 1; });
