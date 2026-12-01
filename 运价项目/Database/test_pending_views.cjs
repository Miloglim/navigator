// Isolated dashboard checks: no auth, server or database writes.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname, 'web/index.html'), 'utf8');
const opsHtml = fs.readFileSync(path.join(__dirname, 'web/views/ops.html'), 'utf8');
assert.ok(opsHtml.includes('placeholder="组 / 数字行号 / 条目 ID、群名、航管"'), 'pending search explains numeric row and business IDs');
assert.ok(opsHtml.includes('aria-label="组、数字行号、条目 ID、群名或航管查询"'), 'pending search is accessible by all supported terms');
assert.ok(html.includes('#pd-kind-tabs button:not(.active):hover'), 'pending type tabs need hover feedback');
assert.ok(html.includes('if (a !== b) out.push({ field: f, old: a, new: b, res: null })'), 'empty pending fields must remain visible to bulk sync');
assert.ok(html.includes('function pdSourceFilesBlock'), 'development source-file preview block must exist');
assert.ok(!html.includes('正在读取文件预览'), 'source-file hydration must not flash a loading placeholder');
assert.ok(html.includes(`data-source-file-message="' + esc(messageId) + '" hidden`) && html.includes('box.hidden = false;'), 'source-file content must stay hidden until files are confirmed');
assert.ok(html.includes('class="company-detail-section sales-detail-source-files" hidden') && html.includes('if (section) section.hidden = false;'), 'sales source-file sections must stay hidden until files are confirmed');
assert.ok(html.includes('if (loadSeq !== PD.loadSeq) return;'), 'pending loads ignore stale responses');
assert.ok(html.includes("action==='duplicate_review'"), 'duplicate review action has a visible pending badge');
assert.ok(html.includes("payload['_重复标记']"), 'duplicate review reason is rendered in pending cards');
assert.ok(html.includes('senderCarrierMap && senderCarrierMap[sender]'), 'empty carriers can use sender carrier history');
assert.ok(html.includes("label: '该航管历史船司'"), 'sender carrier history is clearly labelled');
assert.ok(html.includes('const sequence = (PD.bulkSeq || 0) + 1; PD.bulkSeq = sequence;'), 'bulk count ignores out-of-order responses');
assert.ok(html.includes('if (previousCheckStatus !== row.check_status) pdScheduleBulkCount();'), 'saved validation changes refresh the bulk count');
assert.ok(html.includes('rowsHtml += pdRateSummaryRowHtml(row);'), 'rate summary rows share one live renderer');
assert.ok(html.includes('function salesSourceFilesBlock'), 'sales detail must reuse the development source-file preview');
assert.ok(html.includes('salesSourceFilesBlock(r)') && html.includes('salesSourceFilesBlock(q)'), 'flat and grouped sales details must both expose source files');
assert.ok(html.includes('hydratePendingSourceFiles(row.nextElementSibling)'), 'flat sales detail must hydrate source files after expansion');
assert.ok(html.includes('hydratePendingSourceFiles(tr)'), 'grouped sales detail must hydrate source files after expansion');
assert.ok(html.includes('data-xlsx-zoom') && html.includes('pdBindSpreadsheetZoom'), 'worksheet preview must expose Ctrl-wheel zoom controls');
assert.ok(html.includes('if (!(event.ctrlKey || event.metaKey) || !event.deltaY) return;') && html.includes('event.preventDefault();'), 'Ctrl-wheel must zoom the worksheet without zooming the whole page');
assert.ok(html.includes('.sales-detail-source-files .pd-xlsx-viewport { max-height:320px; }'), 'sales source preview must keep a compact internal viewport');
assert.ok(html.includes('function salesSourceFilesBlock'), 'sales detail must reuse the development source-file preview');
assert.ok(html.includes('salesSourceFilesBlock(r)') && html.includes('salesSourceFilesBlock(q)'), 'flat and grouped sales details must both expose source files');
assert.ok(html.includes('hydratePendingSourceFiles(row.nextElementSibling)'), 'flat sales detail must hydrate source files after expansion');
assert.ok(html.includes('hydratePendingSourceFiles(tr)'), 'grouped sales detail must hydrate source files after expansion');
assert.ok(/\.pd-xlsx-table\s*\{[^}]*border-collapse:collapse/.test(html), 'worksheet preview must collapse adjacent cell borders without seams');
assert.ok(html.includes('inset -1px 0 0 #60758a, inset 0 -1px 0 #60758a'), 'worksheet column header separators must be drawn inside cells without white gaps');
assert.ok(html.includes('hydratePendingSourceFiles(box)'), 'pending render must hydrate source-file previews');
assert.ok(html.includes('S.features?.dev_source_files'), 'source-file preview must be feature-gated');
assert.ok(html.includes("STRICT_CN[k] && String(fields[k] ?? '').trim() && !cnResolves"), 'clearing a strict pending field must be sent instead of silently restored');
assert.ok(!html.includes('function syncFilled'), 'bulk sync must not discard empty new values');
assert.ok(!html.includes('pdSchedulePendingReload'), 'identity edits must not trigger a full pending reload');
assert.ok(html.includes('Promise.all(pending.map'), 'pending sync previews run in parallel');
assert.ok(html.includes("if (host.dataset.viewBaseline === JSON.stringify(collectCardFields(id))) return true;"), 'sync must not resubmit an already saved editor');
assert.ok(html.includes('if (!await pdFlushSave(id)) return;'), 'sync toggle flushes only when the editor is dirty');
assert.ok(html.includes('PD_SYNC_CONFIRM_WINDOW_MS = 10 * 60 * 1000'), 'pending sync confirmation can be suppressed for ten minutes');
assert.ok(html.includes('function pdApplySyncResult') && !html.includes('delete PD.sync[id];\n  loadPending();'), 'successful sync must reconcile the current card without reloading the page');
assert.ok(html.includes('.pd-kind-switch button.active') && html.includes('font-weight:700; box-shadow:inset 0 0 0 1px var(--navy)'), 'pending selected type needs a stronger active state');
for (const selector of ['#pd-view-tabs button:not(.active):hover', '.pd-child-kind button:not(.active):hover', '.pd-kind-switch button:not(.active):hover']) {
  assert.ok(html.includes(selector), `pending group/item switches need the same hover feedback: ${selector}`);
}
function source(name) {
  const compact = html.match(new RegExp('(?:async )?function ' + name + '\\([^\n]*\\}'));
  if (compact) return compact[0];
  const re = new RegExp('(?:async )?function ' + name + '\\([^]*?\\n}');
  const m = html.match(re); assert.ok(m, name); return m[0];
}
const zoomCtx=vm.createContext({XLSX_ZOOM_MIN:0.5,XLSX_ZOOM_MAX:2,XLSX_ZOOM_STEP:0.1});
vm.runInContext(source('pdClampSpreadsheetZoom'),zoomCtx);
vm.runInContext(source('pdSetSpreadsheetZoom'),zoomCtx);
vm.runInContext(source('pdBindSpreadsheetZoom'),zoomCtx);
assert.equal(zoomCtx.pdClampSpreadsheetZoom(0.1),0.5,'worksheet zoom minimum is 50%');
assert.equal(zoomCtx.pdClampSpreadsheetZoom(3),2,'worksheet zoom maximum is 200%');
assert.equal(zoomCtx.pdClampSpreadsheetZoom(1.44),1.4,'worksheet zoom is rounded to 10% steps');
const zoomTable={style:{}};
let zoomWheel,zoomReset,zoomPrevented=false;
const zoomBadge={textContent:'100%',setAttribute(){},addEventListener(type,handler){if(type==='click')zoomReset=handler;}};
const zoomPreview={dataset:{},querySelector(selector){if(selector==='[data-xlsx-zoom]')return zoomBadge;return null;},querySelectorAll(){return [zoomTable];}};
zoomCtx.pdSetSpreadsheetZoom(zoomPreview,1.2);
assert.equal(zoomTable.style.zoom,'1.2','worksheet table applies the selected zoom');
assert.equal(zoomPreview.dataset.xlsxZoom,'1.2','worksheet preview stores its zoom level');
assert.equal(zoomBadge.textContent,'120%','worksheet zoom badge reflects the selected level');
zoomPreview.dataset={};zoomTable.style={};zoomBadge.textContent='100%';
zoomPreview.addEventListener=(type,handler)=>{if(type==='wheel')zoomWheel=handler;if(type==='click')zoomReset=handler;};
zoomCtx.pdBindSpreadsheetZoom(zoomPreview);
zoomWheel({ctrlKey:true,metaKey:false,deltaY:-120,clientX:0,clientY:0,preventDefault(){zoomPrevented=true;}});
assert.equal(zoomPrevented,true,'Ctrl-wheel is intercepted inside the worksheet');
assert.equal(zoomPreview.dataset.xlsxZoom,'1.1','Ctrl-wheel up increases worksheet zoom by 10%');
zoomReset();
assert.equal(zoomBadge.textContent,'100%','clicking the zoom badge restores 100%');
const elements = {};
const el = id => elements[id] ||= {value:'',innerHTML:'',textContent:'',dataset:{},classList:{toggle(){}},addEventListener(type,fn){this[type]=fn;}};
el('pd-status').value='awaiting';
const calls=[];
const ctx = vm.createContext({S:{auth:{role:'admin'}},opsOwnership:()=> 'all',opsUrl:url=>url,console, CSS:{escape:String},
  setTimeout,clearTimeout,
  liveRevisionPendingTimer:null,
  esc: s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])),
  $:el, document:{querySelector(){return el('layout');},querySelectorAll(){return [];}},
  localStorage:{setItem(k,v){calls.push(['store',k,v]);}},
  fmtValidRange:(a,b)=>[a,b].join(' / '),fmtEtd:s=>s,dispName:s=>s,
  fmtTime:s=>s,pdConfBadge:()=>'',groupConfRank:()=>0,pdImagesBlock:()=>'',carrierWebsite:s=>s,
  isHazCategory:value=>/HAZ|危险品|DG/i.test(String(value||'')),
  PD_SAVE_PENDING:{},collectCardFields:()=>({}),PD_VIEW_KEY:'view',PD_VIEW_SOURCE:'source',PD_VIEW_ENTRIES:'entries',PD_PAGE:50,PD_SOURCE_PAGE:10,
  PD:{kind:'',byid:{},open:{},snap:{},sync:{},view:'entries',page:3},
  CTYPE_UI_ORDER:['20GP','40HQ/HC','40GP','40NOR','45HQ/HC'],
  pdFlushSave:async id=>{calls.push(['flush',id]);return true;},
  pdBindLive(){},pdEditRow(){},pdPaintCur(){},pdFocusAfterRender(){},
  renderHintsBar:async()=>{},renderPdPager:n=>calls.push(['pager',n]),pdBulkCount(){},refreshQueueDots(){},loadGroupStats(){},schedulePendingGroupStats(){},
  loadReviewIssues:async()=>{},
  showGrowthFeedback(){},
  hydratePendingSourceFiles(){},
  approveRow:id=>calls.push(['approve',id]),rejectPending:id=>calls.push(['reject',id]),pdSwitchKind(){},
});
for (const fn of ['pdGroupPriceTokens','pdPriceSourceHtml']) vm.runInContext(source(fn),ctx);
for (const fn of ['visibleBusinessRemark','normalizeTransportMode','pdActionBadge','currencyCode','currencyPriceText','explicitCurrencyCode','nonUsdPriceCurrency','nonUsdPricePlaceholder','pdRatePriceText','pdPriceTokens','pdPriceHitHtml','has45HighCube','quote45CornerHtml','pdSourceFilesBlock','pdFitTables','addOverflowTitles','opsIdParams','opsIdSearch','opsIdClear','idChip','idCode','pdIsoDateMs','pdValidityDoubt','pdValidityDoubtBadge','pdConfRank','pdGroupCellsHtml','pdEntryCellsHtml','pdEntriesHtml','pdCardHtml','pdRateFreeTimeText','pdRateSummaryRowHtml','pdGroupCardHtml','pdSourceView','pdPageSize','renderPdPager','pdViewControls','pdSaveBeforeDisplayChange','pdSetView','loadPending','pdBindGroup','renderPending']) vm.runInContext(source(fn),ctx);
for (const fn of ['visibleBusinessRemark','normalizeTransportMode','pdActionBadge','currencyCode','currencyPriceText','explicitCurrencyCode','nonUsdPriceCurrency','nonUsdPricePlaceholder','pdRatePriceText','pdPriceTokens','pdPriceHitHtml','has45HighCube','quote45CornerHtml','pdSourceFilesBlock','pdFitTables','addOverflowTitles','opsIdParams','isPendingIdentityQuery','opsIdSearch','opsIdClear','idChip','idCode','pdIsoDateMs','pdValidityDoubt','pdValidityDoubtBadge','pdConfRank','pdGroupCellsHtml','pdEntryCellsHtml','pdEntriesHtml','pdCardHtml','pdRateFreeTimeText','pdRateSummaryRowHtml','pdGroupCardHtml','pdSourceView','pdPageSize','renderPdPager','pdViewControls','pdSaveBeforeDisplayChange','pdSetView','loadPending','pdBindGroup','pdSourceGroupKey','renderPending']) vm.runInContext(source(fn),ctx);
vm.runInContext('const PD_VALIDITY_DOUBT_DAYS=3; const PD_DAY_MS=86400000;',ctx);
ctx.foldKey=value=>String(value||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').trim().toLowerCase();
const record = (id,status='passed',review='awaiting')=>({id,entry_id:'frt_'+id,kind:'rates',check_status:status,review_status:review,errors:[],payload:{'消息ID':'same','起运港':'A','目的港':'B','柜型':'40HQ/HC','海运费USD':id===1?0:1900,'来源群':'<img src=x onerror=alert(1)>'}});
const sourceRate = record(7); const sourceSpace = record(8); sourceSpace.kind = 'space';
assert.notEqual(ctx.pdSourceGroupKey(sourceRate),ctx.pdSourceGroupKey(sourceSpace),'same message must split rate and space source cards');
for (const fn of ['normalizeTransportMode','pdNormCtype','pdRateMergeKey','pdRatesByRow']) vm.runInContext(source(fn),ctx);
const products = ['Ipanema','Carioca','Santana'].map((service,i)=>{
  const r=record(i+10); r.payload['航线服务']=service; return r;
});
for (const terminal of ['PUERTO SEGURO FLUVIAL','TERPORT VILLETA']) {
  const r=record(products.length+10);r.payload['目的码头']=terminal;products.push(r);
}
assert.equal(Object.keys(ctx.pdRatesByRow(products)).length,5,'source view preserves same-port service and terminal products');
assert.equal(Object.values(ctx.pdRatesByRow(products)).reduce((n,r)=>n+Object.keys(r.cabs).length,0),5,'no container cell overwritten');
const fiveCabin = ['20GP','40GP','40HQ/HC'].map((ctype,index)=>{
  const row=record(70+index);
  row.payload['起运港']='Ningbo';row.payload['目的港']='Caucedo';row.payload['船司']='COSCO';
  row.payload['航线']='加勒比';row.payload['柜型']=ctype;
  row.payload['有效期起']='2026-11-08';row.payload['有效期止']='2026-11-14';
  return row;
});
const fiveCabinRows=Object.values(ctx.pdRatesByRow(fiveCabin));
assert.equal(fiveCabinRows.length,1,'independent 40GP stays in the same pending summary row as 20GP/40HQ');
assert.deepEqual(Object.keys(fiveCabinRows[0].cabs).sort(),['20GP','40GP','40HQ/HC'].sort(),'all three canonical container columns share one summary row');
const pinnedA=record(75); pinnedA.payload['柜型']='20GP';
const pinnedB=record(76); pinnedB.payload['柜型']='40HQ/HC';
const pinnedSummary=Object.values(ctx.pdRatesByRow([pinnedA,pinnedB]))[0];
pinnedA.payload['起运港']='Edited Origin';
assert.equal(Object.keys(ctx.pdRatesByRow([pinnedA,pinnedB])).length,2,'editing one identity field normally splits the summary row');
Object.values(pinnedSummary.cabs).forEach(row=>{row._pdMergeKey=pinnedSummary.key;});
assert.equal(Object.keys(ctx.pdRatesByRow([pinnedA,pinnedB])).length,1,'open editor keeps the original summary group until sync completes');
pinnedA._pdMergeDisplay=true;
assert.equal(Object.values(ctx.pdRatesByRow([pinnedA,pinnedB]))[0].pol,'Edited Origin','pinned summary displays the edited shared field without splitting the group');
const ft20=record(60);ft20.payload['柜型']='20GP';ft20.payload['目免']='21';
const ft40=record(61);ft40.payload['柜型']='40NOR';ft40.payload['目免']='14';
const ftRow=Object.values(ctx.pdRatesByRow([ft20,ft40]))[0];
assert.equal(ctx.pdRateFreeTimeText(ftRow),'21天/14天','rate summary reflects edited per-container free time values');
assert.ok(ctx.pdRateSummaryRowHtml(ftRow).includes('21天/14天'),'full rate summary rerender keeps free time visible');
const emptyContainer = record(90,'failed'); emptyContainer.payload['柜型']='';
const emptyContainerGroup = Object.values(ctx.pdRatesByRow([emptyContainer]))[0];
assert.deepEqual(Array.from(emptyContainerGroup.extras || [],r=>r.id),[90],'unrecognized container rows stay addressable outside fixed container cells');
assert.equal(Object.keys(emptyContainerGroup.cabs).length,0,'empty container cannot occupy a normal quote slot');
assert.equal(ctx.pdActionBadge('extension_review'),'','legacy extension actions render without a visible feature badge');
assert.ok(!html.includes('pdPriceExtensionHtml')&&!html.includes('pdSelectExtensionTarget')&&!html.includes('pdCancelExtension'),'price-extension candidate controls are disabled in the pending UI');
emptyContainer._gkey='same'; emptyContainer.group={total:1,bad:1};
const emptyContainerHtml=ctx.pdGroupCardHtml([emptyContainer]);
assert.ok(emptyContainerHtml.includes('class="pd-unresolved-row"'),'empty container renders as an explicit unresolved row');
assert.ok(emptyContainerHtml.includes('data-ract="delete" data-rid="90"'),'empty container row exposes single-record delete');
assert.ok(!emptyContainerHtml.includes('title="点击添加 20GP 价格"'),'empty container row no longer impersonates an empty quote matrix');
const mixedStandard=record(91);
mixedStandard.payload['柜型']='20GP';
const mixedExtra=record(92,'failed');
mixedExtra.payload['柜型']='';
mixedExtra.errors=[{field:'柜型',msg:'柜型不得为空'}];
mixedStandard._gkey='mixed';mixedExtra._gkey='mixed';
mixedStandard.group={total:2,bad:1};mixedExtra.group=mixedStandard.group;
const mixedHtml=ctx.pdGroupCardHtml([mixedStandard,mixedExtra]);
assert.ok(mixedHtml.includes('data-ract="add_ct" data-ct="40NOR"'),'missing-container error must not cover interactive cabinet cells');
assert.ok(mixedHtml.includes('class="pd-unresolved-row"')&&mixedHtml.includes('data-rid="92"'),'unresolved cabinet record keeps explicit edit actions');
assert.ok(mixedHtml.includes('柜型未识别'),'unresolved cabinet record is visibly marked');
const invalidValidity=record(93);invalidValidity.payload['有效期起']='2026-11-10';invalidValidity.payload['有效期止']='2026-11-08';
assert.equal(ctx.pdValidityDoubt([invalidValidity]).invalid,1,'invalid parsed validity must be marked');
const shortNoAi=record(94);shortNoAi.payload['有效期起']='2026-11-01';shortNoAi.payload['有效期止']='2026-11-03';
assert.equal(ctx.pdValidityDoubt([shortNoAi]).short,1,'non-AI validity below three days must be marked');
const shortWithAi=record(95);shortWithAi.payload['有效期起']='2026-11-01';shortWithAi.payload['有效期止']='2026-11-03';shortWithAi.payload['AI判断']='是';
assert.equal(ctx.pdValidityDoubt([shortWithAi]).short,0,'AI-labelled short validity is not marked');
assert.ok(ctx.pdValidityDoubtBadge([shortNoAi]).includes('有效期存疑'),'group header exposes the validity review badge');
const childHeaderSource=source('pdCardHtml');
assert.ok(childHeaderSource.includes('pd-child-head'),'expanded entry uses a subordinate header style');
assert.ok(childHeaderSource.includes('pd-child-kind'),'entry type control has a stable width hook');
assert.ok(childHeaderSource.includes('pd-child-title'),'entry identity has a stable width hook');
assert.ok(childHeaderSource.includes('idChip(idCode(r), idCode(r))'),'entry identity remains copyable after moving into the child header');
(async()=>{
  el('pd-id-query').value='  组：shared % / ?  ';
  assert.equal(ctx.opsIdParams('pd').id_query,'组：shared % / ?');
  el('pd-id-query').value='frt_test';
  assert.equal(ctx.opsIdParams('pd').id_query,'frt_test');
  for (const value of ['65715','frt_test','msgABC','组:msgABC','消息：msgABC']) assert.equal(ctx.isPendingIdentityQuery(value),true,'identity query must search all review states: '+value);
  for (const value of ['青岛群','王晨']) assert.equal(ctx.isPendingIdentityQuery(value),false,'name query keeps current review-state filter: '+value);
  el('pd-id-query').value='';

  const rows=[record(1),record(2,'failed'),record(3,'passed','approved')];
  ctx.fetch=async url=>{calls.push(['fetch',url]);return {json:async()=>ctx.PD.view==='source'?{ok:true,rows,total:1,record_total:3,pagination_unit:'groups'}:{ok:true,rows,total:103}};};
  const snapshot=JSON.stringify(rows.map(r=>[r.payload,r.check_status,r.review_status]));
  await ctx.renderPending({ok:true,total:103,rows});
  const output=el('pd-cards').innerHTML;
  assert.equal((output.match(/class="pd-entry-row"/g)||[]).length,3,'same container/source records remain independent');
  assert.ok(output.includes('$0'),'zero is not missing and carries the default currency symbol');
  assert.ok(output.includes('&lt;img'),'source escaped');
  assert.ok(!output.includes('<img src=x'),'source cannot inject markup');
  const variant = record(4);
  variant.payload['航线服务'] = 'Ipanema';
  variant.payload['目的码头'] = '<Terminal>';
  assert.ok(ctx.pdEntryCellsHtml(variant).includes('服务：Ipanema'));
  assert.ok(ctx.pdEntryCellsHtml(variant).includes('码头：&lt;Terminal&gt;'));
  const unresolvedCode=record(96,'failed');
  unresolvedCode.payload['目的港']=''; unresolvedCode.payload['目的码头']='ESE';
  unresolvedCode.errors=[{field:'目的港',msg:'目的港不得为空'}];
  assert.ok(ctx.pdGroupCellsHtml(unresolvedCode).includes('ESE</b>'),'unresolved destination code is shown instead of an empty dash');
  assert.ok(ctx.pdEntryCellsHtml(unresolvedCode).includes('ESE'),'entry view shows the unresolved destination code');
  assert.ok(ctx.pdEntryCellsHtml(rows[1]).includes('disabled title="校验通过后才能放行"'));
  assert.ok(!ctx.pdEntryCellsHtml(rows[2]).includes('data-ract="approve"'));
  assert.ok(ctx.pdGroupCellsHtml(rows[1]).includes('data-ract="delete"'),'merged view exposes row delete for an empty or invalid pending row');
  assert.ok(!ctx.pdGroupCellsHtml(rows[2]).includes('data-ract="delete"'),'approved history stays protected from row delete');
  assert.equal(snapshot,JSON.stringify(rows.map(r=>[r.payload,r.check_status,r.review_status])),'display preserves business state');
  assert.equal(el('pd-count').textContent,'共 103 条 · 本页 3 条');
  ctx.PD.open={1:1}; ctx.PD.page=3;
  ctx.pdGroupCardHtml=()=>'<div>source</div>';
  await ctx.pdSetView('source');
  assert.equal(ctx.PD.page,1,'new pagination unit starts at first page');
  assert.ok(calls.find(c=>c[0]==='flush'),'saves settle before repaint');
  assert.equal(ctx.PD.view,'source');
  assert.ok(el('pd-cards').innerHTML.includes('source'));
  assert.equal(el('pd-count').textContent,'共 3 条 / 1 组');
  await ctx.pdSetView('entries');
  assert.equal((el('pd-cards').innerHTML.match(/class="pd-entry-row"/g)||[]).length,3);
  el('pd-gedit-1').dataset.viewBaseline='{}';
  const flushes=calls.filter(c=>c[0]==='flush').length;
  await ctx.pdSetView('source');
  assert.equal(calls.filter(c=>c[0]==='flush').length,flushes,'unchanged editor never forces save');
  const loadRenders=[],loadRequests=[];
  const loadCtx=vm.createContext({
    setTimeout,clearTimeout,liveRevisionPendingTimer:null,
    PD:{page:1,view:'source',pagerJump:false},
    $:id=>({value:id==='pd-status'?'awaiting':''}),
    loadReviewIssues:async()=>{},pdPageSize:()=>10,pdSourceView:()=>false,opsIdParams:()=>[],
    renderPending:d=>loadRenders.push(d.marker),renderPdPager:()=>{},pdBulkCount:()=>{},refreshQueueDots:()=>{},loadGroupStats:()=>{},schedulePendingGroupStats:()=>{},
    fetch:()=>new Promise(resolve=>loadRequests.push(resolve)),
  });
  vm.runInContext(source('loadPending'),loadCtx);
  const oldLoad=loadCtx.loadPending();
  const newLoad=loadCtx.loadPending();
  loadRequests[1]({json:async()=>({ok:true,rows:[],total:2,marker:'new'})});
  await newLoad;
  loadRequests[0]({json:async()=>({ok:true,rows:[],total:1,marker:'old'})});
  await oldLoad;
  assert.deepEqual(loadRenders,['new'],'an older pending response cannot repaint over a newer filter result');
  ctx.PD.open={}; ctx.PD.kind='group_suggestion';ctx.pdViewControls();assert.equal(el('pd-view-tabs').hidden,true);assert.equal(el('pd-view-control').hidden,true);
  ctx.PD.kind='';el('pd-status').value='rejected';ctx.pdViewControls();assert.equal(el('pd-view-tabs').hidden,true);assert.equal(el('pd-view-control').hidden,true);
  el('pd-status').value='awaiting';el('pd-check').value='failed';
  el('pd-id-query').value='组:shared %';
  ctx.fetch=async url=>{calls.push(['fetch',url]);return {json:async()=>({ok:true,rows:[],total:103})};};
  ctx.PD.page=3;
  await ctx.loadPending();
  const url=calls.filter(c=>c[0]==='fetch').at(-1)[1];
  assert.ok(url.includes('id_query='+encodeURIComponent('组:shared %')),'encoded exact identity reaches API');
  assert.ok(url.includes('limit=10') && url.includes('offset=20') && url.includes('view=source') && url.includes('check=failed'),'source view pages groups');
  assert.ok(el('pd-pager').innerHTML.includes('第 3 / 11 页'));
  ctx.PD.view='entries';await ctx.loadPending();
  const entryUrl=calls.filter(c=>c[0]==='fetch').at(-1)[1];
  assert.ok(entryUrl.includes('limit=50') && entryUrl.includes('offset=100') && !entryUrl.includes('view=source'));
  assert.ok(el('pd-pager').innerHTML.includes('第 3 / 3 页'));
  const rb={getAttribute:k=>k==='data-ract'?'approve':'2'};
  const t={closest:s=>s==='[data-ract]'?rb:s==='[data-entry-id]'?{dataset:{entryId:'2'}}:null};
  el('pd-cards').click({target:t});
  assert.deepEqual(calls.filter(c=>c[0]==='approve'),[['approve',2]],'only clicked row dispatched');
  vm.runInContext(source('pdRejectAll'),ctx);
  ctx.ensureToken=async()=>{};ctx.requireToken=()=>true;
  ctx._reviewer=()=> 'test-reviewer';ctx.pdAfterAct=()=>{};
  ctx.toast=(...args)=>calls.push(['toast',...args]);
  ctx.pdRejectionReason=async()=> '目的港需核对';
  ctx.PD.groups={source:rows};
  ctx.postJSON=async(url,body)=>{calls.push(['post',url,JSON.parse(JSON.stringify(body))]);return {ok:true,rejected:[1,2],skipped:[]};};
  await ctx.pdRejectAll('source');
  const rejection=calls.filter(c=>c[0]==='post').at(-1);
  assert.equal(rejection[1],'/api/pending/reject_group');
  assert.deepEqual(rejection[2].ids,[1,2],'all awaiting rows including failed, excluding approved');
  assert.equal(rejection[2].group_key,undefined,'no first-row group key');
  const posts=calls.filter(c=>c[0]==='post').length;
  ctx.pdRejectionReason=async()=>null;await ctx.pdRejectAll('source');
  vm.runInContext(source('rejectPending'),ctx);
  ctx.pdRejectionReason=async()=> '原图无NOR报价，误生成条目，不重建';
  await ctx.rejectPending(1413);
  const singleRejection=calls.filter(c=>c[0]==='post').at(-1);
  assert.equal(singleRejection[1],'/api/pending/reject');
  assert.equal(singleRejection[2].id,1413,'single rejection never expands to source group');
  assert.equal(singleRejection[2].note,'原图无NOR报价，误生成条目，不重建');
  const singlePosts=calls.filter(c=>c[0]==='post').length;
  ctx.pdRejectionReason=async()=>null;await ctx.rejectPending(1413);
  const rejectionSource=source('pdRejectionReason');
  assert.ok(rejectionSource.includes('可选') && rejectionSource.includes('可留空'),'rejection reason is optional');
  const rejectEvents={input:{},form:{},dialog:{}};
  let enterPrevented=false;
  const rejectInput={value:'  目的港需核对  ',focus(){},addEventListener(type,fn){rejectEvents.input[type]=fn;}};
  const rejectForm={
    addEventListener(type,fn){rejectEvents.form[type]=fn;},
    requestSubmit(){rejectEvents.form.submit({preventDefault(){}});}
  };
  const rejectDialog={
    className:'',innerHTML:'',removed:false,
    setAttribute(){},showModal(){},remove(){this.removed=true;},
    addEventListener(type,fn){rejectEvents.dialog[type]=fn;},
    querySelector(selector){
      if(selector==='h2') return {textContent:''};
      if(selector==='input') return rejectInput;
      if(selector==='form') return rejectForm;
      if(selector==='button[type="button"]') return {addEventListener(){}};
      return null;
    }
  };
  const rejectCtx=vm.createContext({document:{createElement:()=>rejectDialog,body:{appendChild(){}}}});
  vm.runInContext(source('pdRejectionReason'),rejectCtx);
  const rejectPromise=rejectCtx.pdRejectionReason('驳回原因');
  rejectEvents.input.keydown({key:'Enter',preventDefault(){enterPrevented=true;}});
  assert.equal(await rejectPromise,'目的港需核对','Enter confirms the trimmed single-line reason');
  assert.equal(enterPrevented,true,'Enter cannot create a newline');
  assert.equal(rejectDialog.removed,true,'confirmed dialog closes');
  const bulkButton={disabled:false,textContent:''};
  const bulkUrls=[];
  const bulkCtx=vm.createContext({opsUrl:url=>url,console:{error(){}},$:()=>bulkButton,PD:{},fetch:async url=>{
    bulkUrls.push(url);
    const kind=new URL(url,'http://fixture').searchParams.get('kind');
    return {json:async()=>({ok:true,total:kind==='rates'?20:kind==='space'?8:99})};
  }});
  vm.runInContext(source('pdBulkCount'),bulkCtx);
  await bulkCtx.pdBulkCount();
  assert.equal(bulkButton.textContent,'一键放行整组全通过 (28 条)');
  assert.equal(bulkButton.disabled,false);
  assert.equal(bulkUrls.length,2,'only rates and space count; group suggestions excluded');
  assert.ok(bulkUrls.every(url=>new URL(url,'http://fixture').searchParams.get('whole_passed')==='1'),'count uses complete-source gate');
  bulkCtx.fetch=async()=>({json:async()=>({ok:false,error:'offline'})});
  await bulkCtx.pdBulkCount();
  assert.equal(bulkButton.disabled,true,'failed counts cannot leave an actionable stale button');
  const raceButton={disabled:false,textContent:''},raceRequests=[];
  const raceCtx=vm.createContext({opsUrl:url=>url,console:{error(){}},$:()=>raceButton,PD:{},fetch:url=>new Promise(resolve=>raceRequests.push({url,resolve}))});
  vm.runInContext(source('pdBulkCount'),raceCtx);
  const olderCount=raceCtx.pdBulkCount();
  const newerCount=raceCtx.pdBulkCount();
  const newerRate=raceRequests[2];
  const newerSpace=raceRequests[3];
  newerRate.resolve({json:async()=>({ok:true,total:2})});
  newerSpace.resolve({json:async()=>({ok:true,total:3})});
  await newerCount;
  raceRequests[0].resolve({json:async()=>({ok:true,total:20})});
  raceRequests[1].resolve({json:async()=>({ok:true,total:8})});
  await olderCount;
  assert.equal(raceButton.textContent,'一键放行整组全通过 (5 条)','older count responses cannot overwrite a newer result');
  ctx.PD_FAILED_GROUP_COPY_PAGE_SIZE=2;
  vm.runInContext(source('pdCopyFailedGroupIds'),ctx);
  let copiedFailedGroups='';
  const failedGroupUrls=[];
  ctx.opsUrl=url=>url+'&ownership=all';
  ctx.writeClipboardText=async text=>{copiedFailedGroups=text;};
  ctx.fetch=async url=>{
    failedGroupUrls.push(url);
    const offset=Number(new URL(url,'http://fixture').searchParams.get('offset'));
    const rows=offset===0
      ? [{payload:{'消息ID':'msgA=='}},{payload:{'消息ID':'msgA=='}},{payload:{'消息ID':'msgB+/=='}}]
      : [{payload:{'消息ID':'msgC=='}},{payload:{}}];
    return {json:async()=>({ok:true,total:4,rows})};
  };
  await ctx.pdCopyFailedGroupIds();
  assert.equal(copiedFailedGroups,'组:msgA==\n组:msgB+/==\n组:msgC==','copies unique failed source IDs one per line');
  assert.equal(failedGroupUrls.length,2,'copies failed groups across every source page');
  assert.ok(failedGroupUrls.every(url=>url.includes('status=awaiting')&&url.includes('check=failed')&&url.includes('view=source')),'copy uses failed source-group semantics');
  assert.ok(failedGroupUrls.every(url=>url.includes('ownership=all')),'copy respects current ownership scope');
  assert.ok(calls.filter(c=>c[0]==='toast').at(-1).slice(1).join(' ').includes('跳过 1 组'),'copy reports groups without message IDs');
  const issueEls={'pd-review-issues':{open:false},'pd-review-issues-new':{hidden:true,textContent:''},'pd-review-issues-read':{hidden:true}};
  const issueStorage={};
  const issueRows=[{
    source_group:'<script>',message_id:'msg-1',message_text:'<img onerror=x>',
    reasons:['<bad>'],images:[],updated_at:'2026-10-13 08:00:00'
  }];
  const issueCtx=vm.createContext({
    $:id=>issueEls[id] ||= {textContent:'',innerHTML:''},
    S:{auth:{user_id:'usr-reviewer'}},PD:{reviewIssueRows:[]},REVIEW_ISSUE_RESOLVE_CONCURRENCY:4,esc:ctx.esc,imagesBlock:()=>'',toast(){},
    localStorage:{getItem:key=>issueStorage[key]||null,setItem:(key,value)=>{issueStorage[key]=value;}},
    fetch:async()=>({json:async()=>({ok:true,data:{total:1,rows:issueRows}})}),
    postJSON:async(path,body)=>{calls.push(['issue-post',path,body]);return {ok:true,data:{resolved:true}};}
  });
  for (const fn of ['reviewIssueSeenKey','reviewIssueIdentity','loadReviewIssueSeen','saveReviewIssueSeen','reviewIssueNewRows']) vm.runInContext(source(fn),issueCtx);
  vm.runInContext(source('loadReviewIssues'),issueCtx);
  vm.runInContext(source('pdMarkAllReviewIssuesRead'),issueCtx);
  vm.runInContext(source('resolveReviewIssue'),issueCtx);
  await issueCtx.loadReviewIssues();
  assert.equal(issueEls['pd-review-issues-title'].textContent,'解析异常 · 1 条');
  assert.equal(issueEls['pd-review-issues-new'].textContent,'新增 1');
  assert.equal(issueEls['pd-review-issues-new'].hidden,false,'collapsed panel highlights unseen issues');
  assert.equal(issueEls['pd-review-issues-read'].hidden,false,'mark-all-processed action is visible with open issues');
  let readPrevented=false,readStopped=false;
  await issueCtx.pdMarkAllReviewIssuesRead({preventDefault(){readPrevented=true;},stopPropagation(){readStopped=true;}});
  const bulkResolved=calls.filter(c=>c[0]==='issue-post').at(-1);
  assert.equal(bulkResolved[1],'/api/review-issues/resolve','one-click action resolves the issue instead of only changing local state');
  assert.equal(JSON.stringify(bulkResolved[2]),JSON.stringify({source_group:'<script>',message_id:'msg-1'}));
  assert.equal(readPrevented&&readStopped,true,'mark-all-processed does not toggle the details panel');
  issueRows[0].updated_at='2026-10-13 08:30:00';
  issueEls['pd-review-issues'].open=true;
  await issueCtx.loadReviewIssues();
  assert.ok(issueEls['pd-review-issues-list'].innerHTML.includes('&lt;img onerror=x&gt;'));
  assert.ok(!issueEls['pd-review-issues-list'].innerHTML.includes('<script>'));
  assert.ok(issueEls['pd-review-issues-list'].innerHTML.includes('pd-issue-new'),'unseen issue is visibly marked when opened');
  issueEls['pd-review-issues'].open=false;
  await issueCtx.loadReviewIssues();
  assert.equal(issueEls['pd-review-issues-new'].hidden,true,'opening the panel marks the current issue version as seen');
  issueRows[0].updated_at='2026-10-13 09:00:00';
  await issueCtx.loadReviewIssues();
  assert.equal(issueEls['pd-review-issues-new'].hidden,false,'updated issue becomes new again');
  await issueCtx.resolveReviewIssue({disabled:false,dataset:{group:'turkey_price',message:'msg-1'}});
  assert.equal(calls.filter(c=>c[0]==='issue-post').at(-1)[1],'/api/review-issues/resolve');
  console.log('PASS: independent rows, state preservation, escaping, actions, view switch and filtered pagination');
})().catch(e=>{console.error(e);process.exitCode=1;});
