const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const html = fs.readFileSync("web/index.html", "utf8");
const match = html.match(/function notificationTime\(value\) \{[\s\S]*?\n\}/);
assert.ok(match, "notificationTime must exist");

const context = vm.createContext({});
vm.runInContext(match[0], context);

assert.equal(context.notificationTime("2026-10-28T16:04:03+08:00"), "2026-10-28 16:04");
assert.equal(context.notificationTime("2026-10-28 16:04:03"), "2026-10-28 16:04");
assert.equal(context.notificationTime(""), "");
assert.match(html, /NOTIFICATION_STATE\s*=\s*\{[^\r\n]*filter:'unread'/);
assert.match(html, /id="notification-filter-unread" class="active"[^>]*>未读/);
assert.match(html, /id="notification-filter-read"[^>]*>已读/);
assert.doesNotMatch(html, /id="notification-group-account"/);
assert.match(html, /function notificationAccountGroups\(rows\)/);
assert.match(html, /notificationToggleAccount\(/);
assert.match(html, /NOTIFICATION_AGGREGATE_LIMIT = 200/);
assert.match(html, /params\.set\('status',NOTIFICATION_STATE\.filter\)/);
assert.match(html, /notificationApi\('\/api\/notifications\/read',\{id\}\)/);
assert.match(html, /onclick="notificationOpen\(/);
assert.match(html, /notification-account-alert/);
assert.match(html, /id="notification-publish-toggle"[^>]*hidden>发布通知/);
assert.match(html, /id="notification-update-audience"/);
assert.match(html, /id="notification-update-tag"/);
assert.match(html, /name="notification-update-color"/);
assert.doesNotMatch(html, /notification-update-target/);
assert.match(html, /submitNotificationUpdate\(event\)/);
assert.match(html, /\/api\/admin\/notifications\/publish/);
assert.match(html, /row\.kind==='admin_update'/);
assert.match(html, /notification-update-tag/);
assert.match(html, /data-tone=/);
assert.doesNotMatch(html, /点击复刻/);
assert.doesNotMatch(html, /notification-replay/);

const accountStart=html.indexOf('function notificationAccountKey');
const accountEnd=html.indexOf('async function notificationToggleAccount',accountStart);
assert.ok(accountStart>=0&&accountEnd>accountStart);
const accountContext=vm.createContext({
  NOTIFICATION_STATE:{expandedAccounts:new Set()},
  notificationSummaryText:row=>row.summary||row.title||'',
  notificationRowHtml:()=>'',
  notificationTime:()=> '',
  accountRoleLabel:value=>value,
  esc:value=>String(value),
  jsArg:value=>JSON.stringify(value),
});
vm.runInContext(html.slice(accountStart,accountEnd),accountContext);
const accountGroups=accountContext.notificationAccountGroups([
  {actor_id:'u1',actor_name:'xj2278',payload:{event_type:'sales_search',missing_rate_report:true},unread:true,title:'用户报告未查到预期价格'},
  {actor_id:'u2',actor_name:'other',payload:{event_type:'sales_search',missing_rate_report:true},unread:false,title:'用户报告未查到预期价格'},
]);
assert.equal(accountGroups.find(group=>group.name==='xj2278').missingRate,true);
assert.equal(accountGroups.find(group=>group.name==='other').missingRate,false);
const missingRateGroupHtml=accountContext.notificationAccountGroupHtml(accountGroups[0]);
const normalGroupHtml=accountContext.notificationAccountGroupHtml(accountGroups[1]);
assert.match(missingRateGroupHtml,/notification-account-alert/);
assert.doesNotMatch(normalGroupHtml,/notification-account-alert/);
const toggleMatch=html.match(/async function notificationToggleAccount\(key\) \{[\s\S]*?\n\}/);
assert.ok(toggleMatch,'notificationToggleAccount must remain async');
assert.match(toggleMatch[0],/notificationApi\('\/api\/notifications\/read',\{id:row\.notification_id\}\)/);
assert.match(toggleMatch[0],/row\.unread=false/);

const replayMatch = html.match(/function notificationReplayPayload\(row\) \{[\s\S]*?\n\}/);
assert.ok(replayMatch, "notificationReplayPayload must exist");
const replayContext = vm.createContext({S:{auth:{role:"superadmin"}}, isAdminRole:()=>["admin","superadmin"].includes(replayContext.S.auth.role)});
vm.runInContext(replayMatch[0], replayContext);
const replayRow = {replayable:true,payload:{event_type:"sales_search",pol:"Nansha",pod:"Buenaventura"}};
assert.equal(replayContext.notificationReplayPayload(replayRow).eventType, "sales_search");
assert.equal(replayContext.notificationReplayPayload({replayable:true,payload:{event_type:"api_request"}}), null);
replayContext.S.auth.role = "admin";
assert.equal(replayContext.notificationReplayPayload(replayRow).eventType, "sales_search");
replayContext.S.auth.role = "operator";
assert.equal(replayContext.notificationReplayPayload(replayRow), null);

const replayHelpersStart = html.indexOf('function notificationReplayValues');
const replayHelpersEnd = html.indexOf('async function replayNotificationSales', replayHelpersStart);
assert.ok(replayHelpersStart >= 0 && replayHelpersEnd > replayHelpersStart);
const queryContext = vm.createContext({SALES_PORT_FILTER_MAX:3});
vm.runInContext(html.slice(replayHelpersStart, replayHelpersEnd) + '\nglobalThis.notificationReplayQuery = notificationReplayQuery;', queryContext);
const replayQuery = queryContext.notificationReplayQuery({
  endpoint:'/api/space',pol:'Nansha,CNSHA',pod:'Buenaventura',carriers:'MAERSK,CMA',
  group:'华南舱位群',ctype:'40HQ/HC',stype:'现舱',global_query:'1',valid_since:'2026-10-30',sort:'synced_at',direction:'desc'
});
assert.equal(replayQuery.tab, 'space');
assert.deepEqual(Array.from(replayQuery.pol), ['Nansha','CNSHA']);
assert.deepEqual(Array.from(replayQuery.carrierTags), ['MAERSK','CMA']);
assert.equal(replayQuery.group, '华南舱位群');
assert.equal(replayQuery.globalQuery, true);

console.log("PASS: notification time, admin replay, query field normalization and read/unread views");
