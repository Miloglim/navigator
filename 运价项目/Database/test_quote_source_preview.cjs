const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('web/index.html', 'utf8');
function functionSource(name) {
  const start = source.indexOf('function ' + name);
  const end = source.indexOf('\nfunction ', start + 1);
  assert.ok(start >= 0, name + ' is present');
  return source.slice(start, end < 0 ? undefined : end);
}

const snapshot = {
  source_group:'', sender:'', message_time:'', message_id:'', message_text:'原文', remark:'',
  carrier:'ESL', pol:'Ningbo', pod:'Bahrain', valid_from:'2026-11-05', valid_to:'2026-11-14',
  etd:{etd:1794326400000}, free_days:'', transit_days:22, transport_mode:'DIRECT', route:'南美东', vessel_voyage:'',
  images:[{url:'https://example.invalid/source.png'}],
};
const context = {
  esc:value => String(value == null ? '' : value),
  companyIsoDate:value => '2026-11-10',
  displayMinuteTime:value => String(value || ''),
  imagesBlock:images => '<img src="'+images[0].url+'">',
  salesSourceFilesBlock:() => '',
  quoteEditorHydrateSourceSnapshot:() => snapshot,
  quoteEditorPreviewSourceLabel:sourceName => sourceName === 'company' ? '内询单' : '群聊运价',
  quoteEditorIdentityMeta:() => ({source:'local'}),
};
vm.createContext(context);
vm.runInContext(functionSource('quotePreviewFieldText') + functionSource('quoteEditorPreviewHtml'), context);

const inquiry = context.quoteEditorPreviewHtml('rates', {quoteSource:'company'}, false);
const pinned = context.quoteEditorPreviewHtml('rates', {quoteSource:'company'}, true);
assert.doesNotMatch(inquiry, /\[object Object\]/);
assert.match(inquiry, /<dt>ETD<\/dt><dd>2026-11-10<\/dd>/);
assert.match(inquiry, /<dt>FT<\/dt><dd>—<\/dd>/);
assert.match(inquiry, /<dt>ROUTE<\/dt><dd>DIRECT<\/dd>/);
assert.doesNotMatch(inquiry, /业务航线|南美东/);
assert.match(inquiry, /<img src="https:\/\/example\.invalid\/source\.png">/, 'images are present in hover preview');
assert.match(inquiry, /<dt>TT<\/dt><dd>22<\/dd>/);
assert.doesNotMatch(inquiry, /<dt>运输方式<\/dt>/);
assert.match(source, /pinned&&quoteSourcePreviewState\.key===key\)return;/, 'clicking a pinned preview keeps it pinned instead of closing');
assert.match(pinned, /quote-source-preview-close/, 'pinned preview exposes an explicit close button');
assert.doesNotMatch(source, /document\.addEventListener\('click',event=>\{if\(!quoteSourcePreviewState\.pinned\)/, 'pinned preview ignores outside clicks');
console.log('PASS: source preview formats object ETD, keeps empty fields, uses ROUTE, shows images, and pins without closing.');
