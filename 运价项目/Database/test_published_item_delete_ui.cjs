const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const source = fs.readFileSync('web/index.html', 'utf8');
assert(source.includes('/api/sales/items/delete'));
assert(source.includes("const deleteButton = salesItemDeleteButton('rates', q, true);"));
assert(source.includes("const deleteButton = salesItemDeleteButton('space', r, true);"));
assert(source.includes('detailBtn+feedbackBtn+histBtn'));
assert(!source.includes('detailBtn+feedbackBtn+deleteBtn+histBtn'));
assert(source.includes('sales-detail-header-actions'));
assert(source.includes('#view-sales .sales-item-delete-button'));

const helperStart = source.indexOf('const SALES_TRASH_ICON=');
const helperEnd = source.indexOf('function salesRowsWithDgMock(');
assert(helperStart >= 0 && helperEnd > helperStart);
const context = {
  S: {sales: {feedbackEnabled: true}},
  jsArg: value => JSON.stringify(value).replace(/"/g, '&quot;'),
};
vm.createContext(context);
vm.runInContext(source.slice(helperStart, helperEnd), context);

const button = context.salesItemDeleteButton('rates', {
  entry_id: 'frt_1', content_key: 'quote-1', carrier: 'MSC', pol: 'Shanghai', pod: 'Hamburg',
  container_type: '40HQ',
});
assert(button.includes('aria-label="删除该条目"'));
assert(button.includes('class="sales-disclosure sales-item-delete-button"'));
assert(button.includes('<svg'));
assert(button.includes('deletePublishedItem(this,&quot;rates&quot;,&quot;frt_1&quot;,&quot;quote-1&quot;'));
assert(button.includes('MSC Shanghai→Hamburg 40HQ'));
const hiddenButton = context.salesItemDeleteButton('rates', {
  entry_id: 'frt_1', content_key: 'quote-1', carrier: 'MSC', pol: 'Shanghai', pod: 'Hamburg', container_type: '40HQ',
}, true);
assert(hiddenButton.includes(' hidden onclick='),'delete action starts hidden until correction mode opens');
context.S.sales.feedbackEnabled = false;
assert.equal(context.salesItemDeleteButton('rates', {entry_id: 'frt_1', content_key: 'quote-1'}), '');

const deleteStart = source.indexOf('async function deletePublishedItem(');
const deleteEnd = source.indexOf('async function dismissItemFeedback(');
assert(deleteStart >= 0 && deleteEnd > deleteStart);
let posted = null;
let refreshed = null;
let tracked = null;
context.confirmQuoteDelete = async () => true;
context.closeFeedbackEditor = () => {};
context.postJSON = async (path, payload) => { posted = {path, payload}; return {ok: true, deleted: 2}; };
context.enqueueInteraction = event => { tracked = event; };
context.toast = () => {};
context.salesLoad = async options => { refreshed = options; };
vm.runInContext(source.slice(deleteStart, deleteEnd), context);

(async () => {
  const actionButton = {disabled: false, isConnected: true};
  await context.deletePublishedItem(actionButton, 'rates', 'frt_1', 'quote-1', 'MSC Shanghai→Hamburg 40HQ');
  assert.deepEqual(posted, {
    path: '/api/sales/items/delete',
    payload: {kind: 'rates', entry_id: 'frt_1', content_key: 'quote-1'},
  });
  assert.equal(tracked.component, 'published_item_delete');
  assert.deepEqual(tracked.metadata, {quote_item_id: 'frt_1', quote_source: 'published'});
  assert.deepEqual(refreshed, {intentional: false, reuseCache: false});
  console.log('PASS: published quote deletion is available inside correction details and refreshes after guarded deletion.');
})().catch(error => {console.error(error); process.exitCode = 1;});
