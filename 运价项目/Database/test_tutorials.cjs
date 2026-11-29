const assert = require('node:assert/strict');
const fs = require('node:fs');

const html = fs.readFileSync('web/index.html', 'utf8');
const js = fs.readFileSync('web/tutorials.js', 'utf8');
const css = fs.readFileSync('web/tutorials.css', 'utf8');
const server = fs.readFileSync('manual_server.py', 'utf8');

assert.match(html, /id="tutorial-launch"/);
assert.match(html, /id="tutorial-root" hidden/);
assert.match(html, /function loadTutorialModule\(\)/);
assert.match(html, /TUTORIAL_VERSION='2'/);
assert.match(html, /\/assets\/tutorials\.js\?v=20261030-2/);
assert.match(html, /\/assets\/tutorials\.css\?v=20261030-2/);
assert.match(html, /TUTORIAL_TOPIC_BY_TAB=Object\.freeze\(\{rates:'rates',group:'groups',quote:'quote'\}\)/);
assert.match(html, /onComplete:markTutorialCompleted/);
assert.match(html, /id="sales-query-submit"/);
assert.match(server, /\/assets\/tutorials\.js/);
assert.match(server, /\/assets\/tutorials\.css/);

for (const topic of ['rates:', 'groups:', 'quote:']) assert.match(js, new RegExp(topic));
for (const phrase of ['表头可以排序', '三种条目来源', '详情总览', '发现错误可以订正', '虚线船司可以打开官网', '这里是报价来源群', '历史与模板', '复制报价表']) {
  assert.match(js, new RegExp(phrase));
}
assert.match(js, /aria-modal="true"/);
assert.match(js, /page\.inert\s*=\s*true/);
assert.match(js, /scrollIntoView/);
assert.match(js, /tutorial-focus/);
assert.match(js, /tutorial-tooltip/);
assert.match(js, /\.carrier-link/);
assert.match(js, /\.sales-disclosure/);
assert.match(js, /ArrowRight/);
assert.match(js, /ArrowLeft/);
assert.match(js, /tutorial-complete/);
assert.doesNotMatch(js, /<iframe/i);
assert.doesNotMatch(js, /fetch\(|window\.open|location\.href\s*=/);
assert.match(css, /@media\s*\(max-width:\s*700px\)/);
assert.match(css, /\.tutorial-focus/);
assert.match(css, /\.tutorial-tooltip/);
assert.match(css, /bottom:calc\(10px \+ env\(safe-area-inset-bottom\)\)/);

console.log('PASS: tutorials focus real page components without triggering business actions');
