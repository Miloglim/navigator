const assert = require('node:assert/strict');
const fs = require('node:fs');

const html = fs.readFileSync('web/index.html', 'utf8');
assert.doesNotMatch(html, /<script[^>]+src="\/assets\/admin-terminal\.js"/);
assert.doesNotMatch(html, /<link[^>]+href="\/assets\/admin-terminal\.css"/);
assert.doesNotMatch(html, /<script[^>]+src="\/assets\/notices\.js/);
assert.doesNotMatch(html, /<link[^>]+href="\/assets\/notices\.css/);
assert.match(html, /function loadAdminTerminal\(\)/);
assert.match(html, /function loadNoticeModule\(\)/);
assert.match(html, /loadAdminTerminal\(\)\.then\(terminal=>terminal\.enter\(\)\)/);
assert.match(html, /async function renderDynFeed\(\)\{\s+await loadNoticeModule\(\);\s+await noticeLoad\(\);/);
assert.match(html, /if\(currentCatTab\(\)==='dyn'\)await loadNoticeModule\(\);/);
assert.match(html, /if\(typeof noticeSetMode==='function'\)noticeSetMode\(currentCatTab\(\) === 'dyn'\);/);

console.log('PASS: usage-ranked admin and notice modules load on demand');
