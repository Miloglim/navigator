const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const html = fs.readFileSync("web/index.html", "utf8");
function functionSource(name) {
  const match = html.match(new RegExp("(?:async )?function " + name + "\\([^]*?\\n\\}"));
  assert.ok(match, name + " must exist");
  return match[0];
}

const elements = {};
const scheduled = [];
const statsQueue = [];
const calls = { sales: 0, pending: 0, manage: 0, reload: 0 };
const context = vm.createContext({
  window: { location: { reload: () => { calls.reload += 1; } } },
  S: { auth: { user_id: "usr_test" }, role: "sales", sales: { companyTasks: {} } },
  document: { hidden: false, activeElement: null, querySelector: () => null },
  currentCatTab: () => "rates",
  displayMinuteTime: value => value,
  esc: value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch])),
  $: id => elements[id] ||= { textContent: "", title: "", classList: { values: new Set(), toggle(name, on) { on ? this.values.add(name) : this.values.delete(name); } } },
  fetch: async () => ({ json: async () => statsQueue.shift() }),
  setTimeout: (fn, delay) => { scheduled.push([fn, delay]); return scheduled.length; },
  clearTimeout: () => {},
  refreshQueueDots: () => {},
  refreshNotificationCount: () => {},
  salesLoad: async () => { calls.sales += 1; },
  loadPending: async () => { calls.pending += 1; },
  loadManage: async () => { calls.manage += 1; },
});
vm.runInContext(`
const AUTO_REFRESH_POLL_MS=600000;
const AUTO_REFRESH_IDLE_MS=60000;
let _autoRefreshSignature='', _autoRefreshDataSignature='', _autoRefreshPending=false, _autoRefreshBusy=false;
let _autoRefreshTimer=null, _autoRefreshLastActivity=${Date.now() - 61000}, _autoRefreshLatestStats=null;
let _rfBusy=false;
function autoRefreshSchedule(){globalThis.scheduledCount=(globalThis.scheduledCount||0)+1;}
globalThis.getAutoState=()=>({signature:_autoRefreshSignature,pending:_autoRefreshPending});
`, context);
for (const name of ["autoRefreshDataSignature", "autoRefreshSignature", "autoRefreshBlocked", "autoRefreshShowPending", "autoRefreshUpdateLatest", "checkForDataUpdates", "autoRefreshApply"]) {
  vm.runInContext(functionSource(name), context);
}
for (const name of ["displayMinuteTime", "isoWeekNumber", "currentIsoWeekNumber", "displayLatestMessageTime", "latestMessageMetaHtml"]) {
  vm.runInContext(functionSource(name), context);
}

assert.equal(context.autoRefreshSignature({ latest_synced_at: "2026-10-28 10:02", latest_message: "2026-10-28 10:00", counts: { rates: 1, space: 2 }, web_version: { digest: "abcdef123456" } }), "2026-10-28 10:02|2026-10-28 10:00|1|2|abcdef123456");
assert.equal(context.autoRefreshDataSignature({ latest_synced_at: "2026-10-28 10:02", latest_message: "2026-10-28 10:00", counts: { rates: 1, space: 2 } }), "2026-10-28 10:02|2026-10-28 10:00|1|2");
assert.equal(context.currentIsoWeekNumber(new Date("2026-11-09T12:00:00+08:00")), 46);
assert.equal(context.currentIsoWeekNumber(new Date("2027-01-01T12:00:00+08:00")), 53);
vm.runInContext("currentIsoWeekNumber=()=>46", context);
assert.equal(context.displayLatestMessageTime("2026-11-06 17:09:42"), "2026-11-06 17:09 WK46");
assert.equal(context.displayLatestMessageTime("2027-01-01 09:05:00"), "2027-01-01 09:05 WK46");
assert.equal(context.displayLatestMessageTime(""), "");
assert.equal(context.latestMessageMetaHtml("2026-11-06 17:09:42"), "最新消息: 2026-11-06 17:09 <span class=\"latest-week\">WK46</span>");
assert.equal(context.autoRefreshBlocked(), false);
assert.match(html, /AUTO_REFRESH_POLL_MS=600000/);
assert.match(html, /AUTO_REFRESH_IDLE_MS=60000/);
assert.match(html, /refreshNotificationCount\(\);[\s\S]*?checkForDataUpdates\(\); \}, AUTO_REFRESH_POLL_MS\)/);
context.document.activeElement = { matches: selector => selector.includes("input"), closest: () => null };
assert.equal(context.autoRefreshBlocked(), true);
context.document.activeElement = null;
context.currentCatTab = () => "quote";
assert.equal(context.autoRefreshBlocked(), true, "quote editor must never be auto-refreshed");
context.currentCatTab = () => "rates";

(async () => {
  statsQueue.push({ ok: true, data: { latest_synced_at: "2026-10-28 10:02", latest_message: "2026-10-28 10:00", counts: { rates: 1, space: 2 }, web_version: { digest: "abcdef123456" } } });
  await context.checkForDataUpdates({ reset: true });
  statsQueue.push({ ok: true, data: { latest_synced_at: "2026-10-28 10:02", latest_message: "2026-10-28 10:00", counts: { rates: 1, space: 2 }, web_version: { digest: "fedcba654321" } } });
  await context.checkForDataUpdates();
  assert.equal(context.getAutoState().pending, true);
  assert.equal(context.getAutoState().signature, "2026-10-28 10:02|2026-10-28 10:00|1|2|abcdef123456");
  assert.equal(context.scheduledCount, 1);
  assert.equal(elements["nav-refresh"].classList.values.has("has-update"), true);
  assert.equal(elements["nav-meta"].textContent, "有新数据·点击更新");
  await context.autoRefreshApply();
  assert.equal(calls.reload, 1, "idle refresh must reload the whole page");
  assert.equal(calls.sales, 0, "idle refresh must not run a partial sales reload");
  assert.equal(calls.pending, 0, "idle refresh must not run a partial pending reload");
  assert.equal(calls.manage, 0, "idle refresh must not run a partial manage reload");
  assert.match(html, /visibilitychange/);
  assert.match(html, /\/api\/content-version',\{cache:'no-store'\}/);
assert.match(html, /async function refreshApp\(\)\{[\s\S]*?if\(_autoRefreshPending\)\{[\s\S]*?window\.location\.reload\(\);[\s\S]*?return;/);
  console.log("PASS: non-disruptive auto refresh");
})().catch(error => { console.error(error); process.exitCode = 1; });
