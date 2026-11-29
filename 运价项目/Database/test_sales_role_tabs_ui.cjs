const assert=require('assert');
const fs=require('fs');
const vm=require('vm');

const html=fs.readFileSync('web/index.html','utf8');
assert.match(html,/data-tab="space" hidden onclick="setCatTab\(this\)">舱位表（测试）/);
assert.ok(html.includes("const SALES_ADMIN_TABS = new Set(['updates', 'space'])"));
assert.ok(html.includes("const SALES_SUPERADMIN_TABS = new Set()"));
assert.ok(html.includes('data-tab="updates" hidden'));
assert.ok(!html.includes('SALES_COMPATIBILITY_HIDDEN_TABS'));
assert.ok(!html.includes('SALES_HIDDEN_TABS'));
assert.ok(!html.includes('id="space-test-notice"'));
assert.ok(!html.includes('舱位问题较为复杂，现舱查询目前正在积极测试中'));

const constantsStart=html.indexOf('const SALES_ADMIN_TABS');
const constantsEnd=html.indexOf('function onTabChange',constantsStart);
const functionStart=html.indexOf('function canOpenSalesTab');
const functionEnd=html.indexOf('function canView',functionStart);
assert.ok(constantsStart>=0 && constantsEnd>constantsStart);
assert.ok(functionStart>=0 && functionEnd>functionStart);

function load(role) {
  const context={
    Set,
    messageBoardEnabled:()=>true,
    isAdminRole:()=>role==='admin' || role==='superadmin',
    isSuperAdmin:()=>role==='superadmin',
  };
  vm.createContext(context);
  vm.runInContext(html.slice(constantsStart,constantsEnd)+html.slice(functionStart,functionEnd),context);
  return context.canOpenSalesTab;
}

assert.equal(load('sales')('space'),false);
assert.equal(load('operator')('space'),false);
assert.equal(load('admin')('space'),true);
assert.equal(load('superadmin')('space'),true);
assert.equal(load('sales')('dyn'),true);
assert.equal(load('admin')('dyn'),true);
assert.equal(load('sales')('updates'),false);
assert.equal(load('operator')('updates'),false);
assert.equal(load('admin')('updates'),true);
assert.equal(load('superadmin')('updates'),true);
console.log('PASS: my-routes and the standalone space table are limited to admin and superadmin accounts');
