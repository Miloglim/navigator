const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const source = fs.readFileSync('web/index.html', 'utf8');
assert(/#view-sales \.feedback-old \{ position:relative; display:inline-block; width:fit-content; max-width:100%;/.test(source));
assert(/#view-sales \.feedback-price \{[^}]*align-items:center/.test(source),'revised prices align with centered price columns');
const helpers = source.slice(source.indexOf('const FEEDBACK_FIELDS ='), source.indexOf('function salesFlatDetailHtml('));
const cabinet = source.slice(source.indexOf('function currencyCode('), source.indexOf('function addOverflowTitles('));
const context = {
  S: {auth: {user_id: 'usr_a', role: 'sales'}},
  esc: value => String(value).replace(/&/g, '&amp;').replace(/</g, '&lt;'),
  jsArg: value => JSON.stringify(value).replace(/"/g, '&quot;'),
  displayMinuteTime: value => value,
  isAdminRole: () => false,
  salesSelectedCtypes: () => [],
  document: {addEventListener() {}, getElementById() { return null; }},
  window: {addEventListener() {}},
  clearTimeout() {},
};
vm.createContext(context);
vm.runInContext(helpers + cabinet, context);
const row = {entry_id: 'frt_1', cab: {'40HQ/HC': 2650}, cab_entry_id: {'40HQ/HC': 'frt_1'},
  feedback_by_entry: {frt_1: [{id:'fbc_1', submission_id:'fb_1', field:'price_usd', old_value:'2650', suggested_value:'2550',
    author_user_id:'usr_a', author_name:'销售甲', note:'客户确认', created_at:'2026-09-30 12:00:00'}]}};
const price = context.foldCabCell(row, '40HQ/HC');
assert(price.includes('feedback-old') && price.includes('$2650'));
assert(price.includes('feedback-new') && price.includes('$2550'));
assert(price.includes('class="feedback-dot"') && !price.includes('>用户修订</span>'));
assert(price.includes('data-feedback-id="fbc_1"'));
assert(price.includes('data-feedback-field="price_usd"') && price.includes('data-feedback-entry="frt_1"'));
assert(!price.includes('建议 $') && !price.includes('待航管核实'));
const other = {entry_id:'frt_2', cab:{'20GP':1800, '40HQ/HC':2600},
  cab_entry_id:{'20GP':'frt_2', '40HQ/HC':'frt_3'}, feedback_by_entry:{
    frt_2:[{id:'fbc_2',field:'price_usd',old_value:'1800',suggested_value:'1750'}],
    frt_3:[{id:'fbc_3',field:'price_usd',old_value:'2600',suggested_value:'2500'}]}};
assert(context.foldCabCell(other,'20GP').includes('data-feedback-id="fbc_2"'));
assert(!context.foldCabCell(other,'20GP').includes('fbc_3'));
assert(context.foldCabCell(other,'40HQ/HC').includes('data-feedback-id="fbc_3"'));
assert(context.feedbackFieldHtml('old','route',[{id:'fbc_4',field:'route',old_value:'old',suggested_value:'new'}]).includes('data-feedback-id="fbc_4"'));
assert(context.feedbackFieldHtml('old','route',[{id:'fbc_4',field:'route',stale:true}]).includes('data-feedback-id="fbc_4"'));
assert(context.foldCabCell({cab:{'20GP':1800},cab_entry_id:{'20GP':'frt_2'},feedback_by_entry:{frt_2:[
  {id:'fbc_stale',field:'price_usd',stale:true}]}},'20GP').includes('data-feedback-id="fbc_stale"'));
assert(context.foldCabCell({cab:{'20GP':null},cab_entry_id:{'20GP':'frt_2'},feedback_by_entry:{frt_2:[
  {id:'fbc_added',field:'price_usd',old_value:'',suggested_value:'1800'}]}},'20GP').includes('data-feedback-id="fbc_added"'));
assert(context.foldCabCell({pod:'Beirut',cab:{'20GP':3250},cab_entry_id:{'20GP':'frt_eur'},
  feedback_by_entry:{frt_eur:[{id:'fbc_eur',field:'price_usd',old_value:'3250',suggested_value:'3200'}]}},'20GP').includes('见原图（EUR）'));
assert(!context.foldCabCell({pod:'Beirut',cab:{'20GP':3250}},'20GP').includes('$3250'));
assert(source.includes('function editFeedbackTarget(target)'));
assert(source.includes('decorateFeedbackTargets(state,occupied,result.data.feedback)'));
assert(!source.includes('function addFeedbackField(field)'),'direct edit mode does not add fields through a secondary form');
assert(!source.includes('class="feedback-editor-grid"'));
assert(!source.includes('feedback-extra-fields'));
assert(source.includes("'validity_raw','free_days'"),'free time remains registered as an editable feedback field');
const flatDetail = source.slice(source.indexOf('function salesFlatDetailHtml('), source.indexOf('function renderSalesTable('));
const rateDetail = source.slice(source.indexOf('function detailRow('), source.indexOf('function rowByDid('));
assert(flatDetail.includes("${extraFields}${salesTransferTermsCard('space',r,rows)}"),'flat detail keeps feedback fields and transfer terms');
assert(!flatDetail.includes('feedbackSectionHtml'));
assert(rateDetail.includes('<div class="feedback-editor-host"></div>'),'rate detail keeps the inline feedback editor host');
assert(rateDetail.includes("+termsBlock+rawBlock+srcBlock+filesBlock+imgBlock+remarkBlock"),'rate detail keeps feedback and all existing detail sections');
assert(!rateDetail.includes('feedbackSectionHtml'));
assert(!source.includes('function feedbackSectionHtml('));
assert(source.slice(source.indexOf('function quoteRow('),source.indexOf('function detailRow(')).includes("' '+FEEDBACK_DOT_HTML"));
assert(source.includes('sales-feedback-button') && source.includes('openRateFeedback(this') && source.includes('openSpaceFeedback(this'));
assert(source.includes('aria-label="修改订正"') && source.includes('<span>修改</span><span>订正</span>'),'feedback entry is a two-line clear action label');
assert(source.includes('background:#fff4df') && source.includes('background:#eaf7ed'),'feedback entry switches from amber to pale green');
assert(source.includes('sales-feedback-cancel') && source.includes('function cancelItemFeedback()'),'editing exposes an explicit discard-and-exit action');
assert(source.includes("if (!Object.keys(draft.changes).length) {closeFeedbackEditor();toast('已退出修改订正');return;}"),'confirm without edits exits the editor');
assert(source.includes("const FEEDBACK_DATE_FIELDS = new Set(['valid_from','valid_to']);"),'validity dates are available in correction mode');
assert(source.includes("const inputType=FEEDBACK_DATE_FIELDS.has(field)?'date':'text';"),'validity corrections use native date inputs');
assert(source.includes("item('有效期起',r.valid_from||'—','valid_from')")&&source.includes("item('有效期止',r.valid_to||'—','valid_to')"),'published rate and space details expose editable validity endpoints');
const feedbackHoverRule=(source.match(/#view-sales \.sales-feedback-button:hover[^}]*}/)||[''])[0];
assert(feedbackHoverRule&&!/background|border/.test(feedbackHoverRule),'feedback hover may restore opacity without replacing the amber identity');
assert(!source.includes('sales-feedback-button { opacity:0'),'feedback entry is always visible instead of hover-only');
assert(!source.includes('修订草稿') && !source.includes('修改依据') && !source.includes('showFeedbackConfirmation'),'sales review must not ask for a written reason or a second confirmation');
assert(source.includes('feedback-guide-pulse') && source.includes('pulseFeedbackTargets(state)'),'editable fields receive the one-shot guidance highlight');
assert(!source.includes('>反馈</button>'));
let popover;
context.document.body = {appendChild(element) { popover=element; }};
context.document.getElementById = () => popover;
context.document.createElement = () => ({dataset:{},style:{setProperty() {}},listeners:{},
  setAttribute() {},addEventListener(name,handler) { this.listeners[name]=handler; },
  getBoundingClientRect() { return {width:300,height:160}; }});
context.window.innerWidth=800;
context.window.innerHeight=600;
const anchor = {dataset:{feedbackId:'fbc_1'},getBoundingClientRect() { return {left:150,top:250,width:70,bottom:275}; }};
context.indexSalesFeedback([row]);
context.showFeedbackPopover(anchor);
assert(popover.innerHTML.includes('客户确认') && popover.innerHTML.includes('销售甲'));
assert(popover.innerHTML.includes('>销</span>') && popover.innerHTML.includes('>撤回</button>'));
assert(!popover.innerHTML.includes('>驳回</button>'));
row.feedback_by_entry.frt_1[0].author_avatar_id = 'av2-w01-1';
context.showFeedbackPopover(anchor);
assert(popover.innerHTML.includes('/assets/avatars/av2-w01-1.png'));
context.S.auth.role = 'operator';
context.showFeedbackPopover(anchor);
assert(popover.innerHTML.includes('>驳回</button>'));
context.S.auth = {user_id:'usr_b',role:'sales'};
context.showFeedbackPopover(anchor);
assert(!popover.innerHTML.includes('data-feedback-action='));
assert(context.feedbackExtraFieldsHtml({entry_id:'frt_1',feedback:row.feedback_by_entry.frt_1},
  [['40HQ/HC','frt_1']],[],[]).includes('data-feedback-id="fbc_1"'));
assert(context.feedbackExtraFieldsHtml({entry_id:'sp_1',feedback:[{id:'fbc_valid',field:'validity_raw',
  old_value:'本周',suggested_value:'下周'}]},[['舱位','sp_1']],['pol','pod'],[]).includes('data-feedback-id="fbc_valid"'));
assert(source.includes("event.target.closest('input,button,a,.feedback-anchor')"));

const submitSource = source.slice(source.indexOf('function feedbackDraft()'), source.indexOf('async function dismissItemFeedback('));
const posts = [], interactions = [], toasts = [];
let closedCount = 0;
const submitState = {button:{disabled:false,isConnected:true},host:{isConnected:true,closest:()=>null},
  entryId:'frt_1',item:{price_usd:'2650'},changes:{price_usd:'2550'},saving:false,did:'did-1'};
const submitCtx = vm.createContext({
  activeFeedbackEditor:submitState,
  postJSON:async(path,body)=>{posts.push([path,body]);return {ok:true};},
  enqueueInteraction:event=>interactions.push(event),
  closeFeedbackEditor:()=>{closedCount++;},
  toast:(message,type)=>toasts.push([message,type]),
  refreshFeedbackView:async()=>{},
  salesLoad:async()=>{},
  document:{querySelector:()=>null},
});
vm.runInContext(submitSource,submitCtx);
(async()=>{
  await submitCtx.submitItemFeedback();
  assert.equal(posts[0][0],'/api/item-feedback');
  assert.equal(posts[0][1].note,undefined,'sales submission no longer sends a reason');
  assert.deepEqual(JSON.parse(JSON.stringify(posts[0][1].changes)),{price_usd:'2550'});
  assert.equal(interactions.at(-1).action,'submit','successful correction is written to user behavior records');
  assert.equal(closedCount,1,'successful correction exits edit mode immediately');
  assert.deepEqual(toasts.at(-1),['修改订正已提交','success']);
  submitState.changes={};submitState.saving=false;
  await submitCtx.submitItemFeedback();
  assert.equal(posts.length,1,'an unchanged editor does not submit an empty correction');
  assert.equal(closedCount,2,'confirm without edits exits instead of trapping the user');
  assert.deepEqual(toasts.at(-1),['已退出修改订正',undefined]);
})().catch(error=>{console.error(error);process.exitCode=1;});

const buttonState = source.slice(source.indexOf('function setFeedbackButtonState('), source.indexOf('async function startFeedbackEditor('));
const label = {innerHTML: ''};
const cancel = {hidden:true};
const button = {isConnected: true, dataset: {}, title: '', labels: {}, parentElement:{querySelector:()=>cancel},
  setAttribute(name,value) { this.labels[name]=value; }, querySelector() { return label; }};
const iconContext = {};
vm.createContext(iconContext);
vm.runInContext(buttonState, iconContext);
iconContext.setFeedbackButtonState(button,true);
assert.strictEqual(button.dataset.editing, '1');
assert.strictEqual(button.labels['aria-label'], '确定保存');
assert.strictEqual(label.innerHTML, '<span>确定</span><span>保存</span>');
assert.strictEqual(cancel.hidden, true,'unchanged edit mode hides the redundant discard control');
iconContext.setFeedbackButtonState(button,true,true);
assert.strictEqual(cancel.hidden, false,'dirty edit mode exposes discard-and-exit');
iconContext.setFeedbackButtonState(button,false);
assert.strictEqual(button.dataset.editing, '0');
assert.strictEqual(button.labels['aria-label'], '修改订正');
assert.strictEqual(label.innerHTML, '<span>修改</span><span>订正</span>');
assert.strictEqual(cancel.hidden, true);
const dismissed = [];
context.dismissItemFeedback = async (submissionId,action) => dismissed.push([submissionId,action]);
const withdrawButton = {dataset:{submissionId:'fb_1',feedbackAction:'withdraw'},disabled:false,isConnected:true};
popover.listeners.click({target:{closest:()=>withdrawButton}}).then(() => {
  assert.deepStrictEqual(dismissed,[['fb_1','withdraw']]);
  assert.strictEqual(withdrawButton.disabled,false);
  console.log('PASS: direct correction flow, guided field highlight, popover actions, and permissions');
}).catch(error => { console.error(error); process.exitCode=1; });
