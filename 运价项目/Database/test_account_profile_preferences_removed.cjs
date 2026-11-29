const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const html = fs.readFileSync(path.join(__dirname, 'web/index.html'), 'utf8');
assert.doesNotMatch(html, /默认展示偏好|id="profile-start"|profileChoices\(|profilePreferenceChanged\(/);
assert.match(html, /<section class="profile-card"><h3>基本信息<\/h3>/);
assert.match(html, /<section class="profile-card profile-security"/);
assert.match(html, /groups:Array\.isArray\(current\.groups\)\?current\.groups:\[\]/);
console.log('PASS: account profile display-preference controls are removed while stored preferences remain untouched.');
