/* 运行中心 / 发布人管理：仅管理员进入监控或发布人页签时按需加载。 */
function publisherLabel(a) {
  if (a.basis === 'user_confirmed_account') return '航管 · 人工确认';
  if (a.basis === 'user_confirmed_name') return '航管 · 姓名证据';
  if (a.status === 'excluded') return '已排除';
  return {publisher:'航管 · 规则识别', candidate:'候选观察', insufficient:'证据不足'}[a.status] || '证据不足';
}
async function loadPublisherAccounts() {
  if (!isAdminRole()) return;
  if (!$('publisher-error') || !$('publisher-list')) return;
  const request = ++publisherRequestSeq;
  $('publisher-error').hidden = true;
  try {
    const response = await fetch(PUBLISHER_ACCOUNTS_API);
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error(result.error || '账号数据加载失败');
    if (request !== publisherRequestSeq || !canView('account') || (S.accountTab !== 'publishers' && !window.AdminTerminal?.isModule('publishers'))) return;
    publisherData = result.data;
    const previous = $('publisher-group').value;
    $('publisher-group').innerHTML = '<option value="">全部来源群</option>' + publisherData.groups.map(g => '<option value="'+esc(g.cid)+'">'+esc(g.name)+'</option>').join('');
    if (publisherData.groups.some(g=>g.cid === previous)) $('publisher-group').value = previous;
    $('publisher-meta').textContent = publisherData.groups.length+' 个来源群 · 规则 '+publisherData.rule_version+' · 名单 r'+publisherData.roster_revision+' · 更新于 '+monitorTime(publisherData.generated_at);
    const candidates = publisherData.candidates;
    const stable = candidates.filter(c=>!c.identity_key.startsWith('name:') && !c.identity_conflict);
    const recognized = candidates.filter(c=>c.assessment.status === 'publisher');
    const managed = candidates.filter(c=>c.assessment.basis === 'user_confirmed_account');
    const managedAccounts = managed.filter(c=>c.account_library?.registered);
    const exclusions=publisherData.exclusions || [], globalExclusions=exclusions.filter(item=>item.scope==='global').length;
    const items = [['覆盖来源群',publisherData.groups.length,'每群可登记多个账号',''],['已识别航管账号',recognized.length,'规则或人工确认','green'],['人工确认账号',managed.length,managedAccounts.length+' 个已入人员与账号','green'],['待确认账号',stable.filter(c=>!['publisher','excluded'].includes(c.assessment.status)).length,'管理员可直接确认','amber'],['排除规则',exclusions.length,globalExclusions+' 个全局 · '+(exclusions.length-globalExclusions)+' 个当前群','red']];
    $('publisher-kpis').innerHTML = items.map(([label,n,hint,color])=>'<div class="publisher-kpi '+color+'"><span>'+label+'</span><b>'+n+'</b><span>'+hint+'</span></div>').join('');
    $('publisher-history').innerHTML = publisherData.audit.length ? publisherData.audit.slice(0,PUBLISHER_HISTORY_LIMIT).map(a=>'<div class="publisher-history-row"><span>'+esc(monitorTime(a.at))+'<br><small>名单 r'+a.revision+'</small></span><span>'+esc(a.actor)+'<br>'+({confirm:'确认航管',exclude:'排除账号',reset:'恢复规则识别'}[a.action]||esc(a.action))+'</span><span>'+esc(a.name)+'<br>'+esc(a.group)+'</span><span>'+esc(a.note)+'</span></div>').join('') : '<div class="publisher-empty">暂无页面操作记录；初始业务确认已在名单中保留。</div>';
    $('publisher-collection').innerHTML = (publisherData.collection_runs || []).length ? publisherData.collection_runs.map(r=>'<div class="publisher-history-row"><span>'+esc(monitorTime(r.generated_at))+'</span><span>名单 r'+r.roster_revision+'<br><span class="publisher-pill '+(r.current?'publisher':'candidate')+'">'+(r.current?'已应用当前名单':'等待本轮重新读取')+'</span></span><span>识别 '+r.counts.recognized+' · 观察 '+r.counts.identity_review+' · 排除 '+r.counts.excluded+'</span><span>'+esc(r.run)+'<br><small>'+esc(r.file)+'</small></span></div>').join('') : '<div class="publisher-empty">尚无新版采集应用记录。下一轮解析会自动读取当前名单并记录识别结果。</div>';
    $('publisher-warning-detail').innerHTML = '<p>同群同名且只有一个账号时，历史姓名消息并入该账号的行为统计；没有匹配账号的姓名仍单列。无账号 ID 的原始消息不会按账号跳过解析。斜纹图表示当天没有完整采集证据，不能当作零消息。频率依据只统计完整工作日。</p><p>'+publisherData.warnings.length+' 份历史证据读取失败，未用于认定完整采集。</p>' + publisherData.warnings.slice(0,PUBLISHER_HISTORY_LIMIT).map(w=>'<div>'+esc(w.source)+' · '+esc(w.reason)+'</div>').join('');
    renderPublisherAccounts();
  } catch(error) {
    if (request !== publisherRequestSeq || (S.accountTab !== 'publishers' && !window.AdminTerminal?.isModule('publishers'))) return;
    publisherData = null; $('publisher-list').innerHTML=''; $('publisher-kpis').innerHTML=''; $('publisher-history').innerHTML=''; $('publisher-collection').innerHTML='';
    $('publisher-error').textContent='航管账号加载失败：'+error.message; $('publisher-error').hidden=false;
  }
}
function renderPublisherAccounts() {
  if (!publisherData) return;
  const query = $('publisher-search').value.trim().toLowerCase(), group = $('publisher-group').value, status = $('publisher-status').value;
  if (status === 'excluded') {
    renderPublisherExclusions(query,group);
    return;
  }
  const matches = publisherData.candidates.filter(c=>{
    const a=c.assessment;
    return a.status!=='excluded' && (!group || group===c.cid) && (!query || [c.name,...c.names,c.sender_id,c.sender_open_id].join(' ').toLowerCase().includes(query)) &&
      (!status || (status==='managed' ? a.basis==='user_confirmed_account' :
        status==='accounted' ? Boolean(c.account_library?.registered) :
        status==='account_pending' ? a.basis==='user_confirmed_account' && !c.account_library?.registered :
        status==='missing' ? c.identity_key.startsWith('name:') : a.status===status));
  });
  const namedOnly = c => c.identity_key.startsWith('name:');
  $('publisher-match').textContent=matches.filter(c=>!namedOnly(c)).length+' 个账号 · '+matches.filter(namedOnly).length+' 条未绑定姓名';
  const groups=publisherData.groups.filter(g=>!group || g.cid===group);
  $('publisher-list').innerHTML=groups.map(g=>{
    const rows=matches.filter(c=>c.cid===g.cid).sort((a,b)=>Number(namedOnly(a))-Number(namedOnly(b)));
    if (!rows.length && (query || status)) return '';
    return '<section class="publisher-group"><div class="publisher-group-head"><b>'+esc(g.name)+'</b><small>'+rows.filter(c=>c.assessment.status==='publisher').length+' 个航管账号 · '+g.covered_workdays+' 个完整工作日</small></div>'+(rows.length?'<div class="publisher-row labels"><div>发送人 / 账号</div><div>识别结果</div><div>消息量 / 群发</div><div>工作日活跃</div><div>每日消息趋势</div><div>依据</div></div>'+rows.map(publisherRow).join(''):'<div class="publisher-empty">尚无可用的发送人证据，采集到新账号后自动显示。</div>')+'</section>';
  }).join('') || '<div class="publisher-empty">没有匹配的账号。</div>';
}
function renderPublisherExclusions(query,group) {
  const groupName=publisherData.groups.find(item=>item.cid===group)?.name || '';
  const rows=(publisherData.exclusions || []).filter(item=>(!groupName || item.observed_groups.includes(groupName)) &&
    (!query || [item.name,item.sender_id,item.sender_open_id,...item.observed_groups].join(' ').toLowerCase().includes(query)));
  $('publisher-match').textContent=rows.length+' 人';
  $('publisher-list').innerHTML='<section class="publisher-group"><div class="publisher-group-head"><b>排除名单</b><small>有账号 ID 时全局生效 · 按姓名仅对当前来源群生效</small></div>'+
    (rows.length?'<div class="publisher-exclusion-row labels"><div>人员 / 账号</div><div>已覆盖来源群</div><div>排除记录</div><div>操作</div></div>'+rows.map(item=>{
      const groups=item.observed_groups.length?item.observed_groups.map(name=>'<span>'+esc(name)+'</span>').join(''):'<span>等待新群消息自动匹配</span>';
      const global=item.scope==='global', identity=global?'账号 '+esc(item.sender_open_id || item.sender_id):'姓名匹配 · 暂无钉钉 ID';
      return '<div class="publisher-exclusion-row"><div class="publisher-person"><b>'+esc(item.name || '未标发送人')+'</b><small title="'+esc(item.identity_key)+'">'+identity+'</small></div><div class="publisher-exclusion-groups">'+groups+'</div><div><span class="publisher-pill excluded">'+(global?'全局排除':'当前群排除')+'</span><div class="publisher-reason">'+esc(item.excluded_on?monitorTime(item.excluded_on):'历史名单迁移')+'</div></div><div><button class="publisher-action" onclick="openPublisherDecision(&quot;'+item.candidate_id+'&quot;,&quot;reset&quot;)">恢复识别</button></div></div>';
    }).join(''):'<div class="publisher-empty">排除名单中没有匹配人员。</div>')+'</section>';
}
function publisherAccountState(c) {
  const account=c.account_library || {};
  if (account.ambiguous) return {label:'人员与账号：存在重名，待绑定',kind:'candidate'};
  if (!account.registered) return {label:'人员与账号：未录入',kind:'legacy'};
  if (account.login_enabled) return {label:'人员与账号：已录入，可登录',kind:'publisher'};
  return {label:'人员与账号：已录入，待开通',kind:'candidate'};
}
function publisherActions(c,id) {
  if (!isAdminRole()) return '';
  const a=c.assessment, namedOnly=c.identity_key.startsWith('name:'), account=c.account_library || {};
  if (namedOnly) {
    if (a.basis==='user_excluded_name') return '<div class="publisher-reason">已按完整姓名排除当前群，其他群不受影响。</div><div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px"><button class="publisher-action" onclick="openPublisherDecision(&quot;'+id+'&quot;,&quot;reset&quot;)">恢复识别</button></div>';
    return '<div class="publisher-reason">没有钉钉 ID，只能按完整姓名排除当前群。</div><div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px"><button class="publisher-action danger" onclick="excludePublisherAccount(&quot;'+id+'&quot;,this)">排除当前群</button></div>';
  }
  if (c.identity_conflict) return '<div class="publisher-reason">账号证据冲突，需先核对身份字段。</div>';
  if (!(c.sender_open_id || c.sender_id)) return '<div class="publisher-reason">缺少稳定账号 ID，不能执行账号决定。</div>';
  const managed=a.basis==='user_confirmed_account', excluded=a.basis==='user_excluded_account';
  const buttons=[];
  if (managed) {
    if (!account.registered) buttons.push('<button class="publisher-action primary" onclick="confirmPublisherAccount(&quot;'+id+'&quot;,this)">补录人员与账号</button>');
    buttons.push('<button class="publisher-action danger" onclick="excludePublisherAccount(&quot;'+id+'&quot;,this)">改为排除</button>');
    buttons.push('<button class="publisher-action" onclick="openPublisherDecision(&quot;'+id+'&quot;,&quot;reset&quot;)">恢复规则识别</button>');
  } else if (excluded) {
    buttons.push('<button class="publisher-action primary" onclick="confirmPublisherAccount(&quot;'+id+'&quot;,this)">改为航管</button>');
    buttons.push('<button class="publisher-action" onclick="openPublisherDecision(&quot;'+id+'&quot;,&quot;reset&quot;)">恢复规则识别</button>');
  } else {
    buttons.push('<button class="publisher-action primary" onclick="confirmPublisherAccount(&quot;'+id+'&quot;,this)">确认航管</button>');
    buttons.push('<button class="publisher-action danger" onclick="excludePublisherAccount(&quot;'+id+'&quot;,this)">排除账号</button>');
  }
  return '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">'+buttons.join('')+'</div>';
}
function publisherRow(c) {
  const a=c.assessment, ratio=a.activity_ratio, id=c.candidate_id;
  const namedOnly=c.identity_key.startsWith('name:'), managed=a.basis==='user_confirmed_account';
  const historicalCount=a.historical_message_count || 0;
  const days=a.daily_counts || [], maximum=Math.max(1,...days.map(d=>d.count ?? d.observed ?? 0));
  const bars=days.map(d=>{
    const count=d.count ?? d.observed ?? 0, height=Math.max(PUBLISHER_CHART_MIN_PERCENT,count/maximum*PUBLISHER_CHART_HEIGHT_PERCENT);
    const label=d.date+' · '+(d.covered?'完整采集：'+count+' 条':'采集覆盖未知，已观察 '+count+' 条');
    return '<span class="publisher-day '+(d.covered?'':'unknown')+'" tabindex="0" title="'+esc(label)+'"><span style="height:'+height+'%;'+(!count?'opacity:0':'')+'"></span></span>';
  }).join('');
  const action=publisherActions(c,id), accountState=publisherAccountState(c);
  const identity=namedOnly?'历史姓名 · 未绑定账号':'账号 '+esc(c.sender_open_id || c.sender_id)+(c.identity_conflict?' · 证据冲突':'');
  const label=namedOnly?'姓名线索 · 未绑定':publisherLabel(a);
  const result=namedOnly?(a.basis==='user_excluded_name'?'当前群采集跳过解析':'保持观察和解析'):a.basis==='user_excluded_account'?'采集跳过解析':managed?'已人工确认，名单已生效':a.status==='publisher'?'规则识别为航管':'管理员可人工确认';
  const historyNote=historicalCount && !namedOnly?'<div class="publisher-reason">其中同名历史消息 '+historicalCount+' 条（合并统计）</div>':'';
  return '<div class="publisher-row"><div class="publisher-person"><b>'+esc(c.name || '未标发送人')+'</b><small title="'+esc(c.identity_key)+'">'+identity+'</small></div>'
    +'<div><span class="publisher-pill '+(namedOnly?'legacy':a.status)+'" title="'+esc(a.reasons.join('；'))+'">'+label+'</span><div class="publisher-reason">'+result+'</div><div><span class="publisher-pill '+accountState.kind+'">'+accountState.label+'</span></div></div>'
    +'<div><span class="publisher-num">'+a.message_count+'</span><small> 条</small>'+historyNote+'<div class="publisher-reason">本人 @所有人 '+a.mention_all_count+' 次</div></div>'
    +'<div><span class="publisher-num">'+(ratio===null || ratio===undefined?'—':Math.round(ratio*PUBLISHER_PERCENT_SCALE)+'%')+'</span><div class="publisher-reason">'+a.covered_workdays+'/'+publisherData.minimum_workdays+' 个完整工作日</div></div>'
    +'<div><div class="publisher-days">'+bars+'</div><small>'+esc(c.last ? '最近 '+monitorTime(c.last) : '观察窗口暂无消息')+'</small></div>'
    +'<div><button class="publisher-action" aria-expanded="false" onclick="togglePublisherEvidence(&quot;'+id+'&quot;,this)">查看 / 管理</button></div></div>'
    +'<div id="publisher-evidence-'+id+'" class="publisher-evidence"><div class="publisher-evidence-grid"><div><b>识别依据</b><ul>'+a.reasons.map(r=>'<li>'+esc(r)+'</li>').join('')+'</ul><div class="publisher-reason">观察消息量 / 普通成员基线：'+(a.observed_volume_ratio==null?'样本不足':a.observed_volume_ratio.toFixed(1))+' 倍；工作日日量波动：'+(a.daily_cv==null?'样本不足':a.daily_cv.toFixed(2))+'</div><code>群 ID：'+esc(c.cid)+'</code><code>发送人 ID：'+esc(c.sender_id||'尚未取得')+'</code><code>Open ID：'+esc(c.sender_open_id||'尚未取得')+'</code>'+action+'</div><div><b>近期本人消息</b>'+c.samples.map(m=>'<small>'+esc(monitorTime(m.time))+' · '+esc(m.message_id)+'</small><pre>'+esc(m.content || '图片或附件消息')+'</pre>').join('')+'</div></div></div>';
}
function togglePublisherEvidence(id,button) { const element=$('publisher-evidence-'+id); element.classList.toggle('open'); button.setAttribute('aria-expanded',String(element.classList.contains('open'))); }
function openPublisherDecision(id,action) {
  const candidate=publisherData?.candidates.find(c=>c.candidate_id===id) || publisherData?.exclusions.find(c=>c.candidate_id===id);
  if (!candidate || !isAdminRole() || action!=='reset') return;
  publisherEdit={candidate_id:id,action,expected_revision:publisherData.roster_revision};
  $('publisher-dialog-title').textContent='恢复自动规则识别';
  const scope=candidate.scope || (candidate.identity_key.startsWith('name:')?'group':'global');
  $('publisher-dialog-summary').textContent=candidate.name+'。'+(scope==='global'?'移出全局排除名单后，各群重新使用自动特征':'恢复后，当前来源群重新使用自动特征')+'；已排除的历史消息不会自动补投。';
  $('publisher-decision-note').value=''; $('publisher-dialog-error').textContent=''; $('publisher-dialog').hidden=false; $('publisher-decision-note').focus();
}
function closePublisherDecision() { if ($('publisher-dialog')) $('publisher-dialog').hidden=true; publisherEdit=null; }
async function confirmPublisherAccount(id,button) {
  const candidate=publisherData?.candidates.find(c=>c.candidate_id===id);
  if (!candidate || !isAdminRole() || !button) return;
  const original=button.textContent; button.disabled=true; button.textContent='确认中…';
  try {
    const result=await postJSON(PUBLISHER_ACCOUNTS_API,{
      candidate_id:id,action:'confirm',expected_revision:publisherData.roster_revision
    });
    if (!result.ok) throw new Error(result.error || '确认失败');
    await loadPublisherAccounts();
    if (result.data.account_sync_pending) toast('航管已确认，但人员账号库同步失败','error');
    else if (result.data.account_created && result.data.unchanged) toast('人员与账号已补录','success');
    else if (result.data.account_created) toast('航管已确认，并已录入人员与账号','success');
    else if (result.data.unchanged) toast('当前状态没有变化','success');
    else toast('航管账号已确认','success');
  } catch(error) {
    button.disabled=false; button.textContent=original; toast(error.message || '确认失败','error');
  }
}
async function excludePublisherAccount(id,button) {
  const candidate=publisherData?.candidates.find(c=>c.candidate_id===id);
  if (!candidate || !isAdminRole() || !button) return;
  const original=button.textContent; button.disabled=true; button.textContent='排除中…';
  try {
    const result=await postJSON(PUBLISHER_ACCOUNTS_API,{
      candidate_id:id,action:'exclude',expected_revision:publisherData.roster_revision
    });
    if (!result.ok) throw new Error(result.error || '排除失败');
    await loadPublisherAccounts();
    if (result.data.account_cleanup_pending) toast('账号已排除，占位账号清理失败，请查看系统日志','error');
    else toast(result.data.account_removed?'账号已排除，待开通占位账号已移除':'账号已排除','success');
  } catch(error) {
    button.disabled=false; button.textContent=original; toast(error.message || '排除失败','error');
  }
}
async function savePublisherDecision(event) {
  event.preventDefault(); if (!publisherEdit) return;
  const note=$('publisher-decision-note').value.trim(); if (!note) return;
  $('publisher-save').disabled=true;
  try {
    const result=await postJSON(PUBLISHER_ACCOUNTS_API,{...publisherEdit,note});
    if (!result.ok) throw new Error(result.error || '保存失败');
    closePublisherDecision(); await loadPublisherAccounts();
    if (result.data.account_sync_pending) toast('航管名单已保存，但人员账号库同步失败','error');
    else if (result.data.account_created && result.data.unchanged) toast('人员与账号已补录；采集名单未重复执行','success');
    else if (result.data.account_created) toast('航管已确认，并已录入人员与账号','success');
    else if (result.data.unchanged) toast('当前状态没有变化，未重复执行名单链路','success');
    else toast('名单 r'+result.data.revision+' 已保存','success');
  } catch(error) { $('publisher-dialog-error').textContent=error.message; }
  finally { $('publisher-save').disabled=false; }
}

async function openHealthReview() {
  if (!(await switchRole('ops'))) return;
  switchOpsTab('pending');
  loadGroupStats(PD.groupHours,true);
  requestAnimationFrame(function () { $('pd-group-stats')?.scrollIntoView({behavior:'smooth', block:'start'}); });
}
function monitorEsc(v) { return esc(v === undefined || v === null || v === '' ? '—' : v); }
function monitorTime(v) {
  if (v === undefined || v === null || v === '') return '—';
  const s = String(v).trim();
  const m = s.match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}:\d{2})(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?$/);
  return m ? (m[1] + ' ' + m[2]) : s;
}
const MONITOR_HEALTH_GOOD_RATE = 95;
const MONITOR_HEALTH_ATTENTION_RATE = 80;
const MONITOR_FAILURE_WARNING_RATE = 10;
function monitorHealthLevel(group) {
  if (!group || !(group.total > 0) || group.clean_rate == null) return {key:'unknown', label:'样本不足', rank:3};
  if ((group.failed_rate || 0) > MONITOR_FAILURE_WARNING_RATE || (group.clean_rate || 0) < MONITOR_HEALTH_ATTENTION_RATE) return {key:'risk', label:'风险', rank:0};
  if ((group.failed || 0) > 0 || (group.clean_rate || 0) < MONITOR_HEALTH_GOOD_RATE) return {key:'attention', label:'关注', rank:1};
  return {key:'good', label:'健康', rank:2};
}
function monitorHealthBadge(level) {
  const cls=level.key==='good'?'badge-ok':level.key==='attention'?'badge-over':level.key==='risk'?'badge-coral':'badge-type';
  return '<span class="badge '+cls+'">'+level.label+'</span>';
}
function monitorAge(minutes) {
  if (minutes === undefined || minutes === null || minutes < 0) return '暂无';
  if (minutes < 60) return minutes + ' 分钟前';
  if (minutes < 1440) return Math.floor(minutes / 60) + ' 小时前';
  return Math.floor(minutes / 1440) + ' 天前';
}
function monitorStatus(v) { return v === 'ok' ? '<span class="badge badge-type">正常</span>' : '<span class="badge badge-over">需关注</span>'; }
async function loadMonitorCenter() {
  const kpis=$('monitor-kpis'), trend=$('monitor-trend'), activity=$('monitor-activity'), health=$('monitor-health'), groups=$('monitor-groups'), runs=$('monitor-runs'), quality=$('monitor-quality'), error=$('monitor-error');
  if (!kpis || !trend || !activity || !health || !groups || !runs || !quality || !error) return;
  kpis.innerHTML='<div class="empty-state" style="grid-column:1/-1">加载运行指标...</div>'; error.style.display='none';
  trend.innerHTML='<div class="empty-state">加载趋势...</div>'; activity.innerHTML='<div class="empty-state">加载群活跃度...</div>'; health.innerHTML='<div class="empty-state" style="grid-column:1/-1">加载健康度...</div>';
  try {
    const [sumRes,groupRes,runRes,queueRes,healthRes,statsRes] = await Promise.all([fetch('/api/monitoring/summary'),fetch('/api/monitoring/groups'),fetch('/api/monitoring/runs?limit=12'),fetch('/api/queue-stats'),fetch('/api/group-stats'),fetch('/api/stats', {cache:'no-store'})]);
    const [sum,gd,rd,qd,hd,stats] = await Promise.all([sumRes.json(),groupRes.json(),runRes.json(),queueRes.json(),healthRes.json(),statsRes.json()]);
    if (!sum.ok) throw new Error(sum.error || '无权限或运行中心不可用');
    if (!stats.ok) throw new Error(stats.error || '最新消息时间读取失败');
    $('nav-meta').innerHTML = latestMessageMetaHtml(stats.latestMessage);
    const t=sum.data.totals || {}, latest=sum.data.latest_run || {}, lm=sum.data.latest || {}, day=sum.data.recent_24h || {};
    const attention=(t.attention_groups || 0) + (t.unknown_groups || 0);
    const waiting=(qd.pending_awaiting || 0) + (qd.candidates_pending || 0) + (qd.sugg_awaiting || 0);
    const cards=[
      ['最近回执',latest.created_at ? monitorTime(latest.created_at) : '暂无'],
      ['回执时效',monitorAge(lm.age_minutes)],
      ['本次覆盖',monitorEsc(lm.group_count || 0)+' 群'],
      ['本次 DWS 返回',lm.returned || 0],
      ['本次新增消息',lm.new || 0],
      ['本次水位推进',lm.watermark_advanced || 0],
      ['近 24h 运行',day.run_count || 0],
      ['近 24h DWS 返回',day.returned || 0],
      ['异常 / 未知群',attention],
      ['待审队列',waiting]
    ];
    kpis.innerHTML=cards.map(c=>'<div class="monitor-kpi"><div class="monitor-kpi-label">'+c[0]+'</div><b class="monitor-kpi-value">'+monitorEsc(c[1])+'</b></div>').join('');
    const gl=(gd.data&&gd.data.groups)||[];
    const rl=(rd.data&&rd.data.runs)||[];
    const trendRows=rl.slice(0,12).reverse().map(r=>{const a=Object.values(r.groups||{});return {label:monitorTime(r.created_at).slice(5,16),returned:a.reduce((n,x)=>n+(x.returned||0),0),added:a.reduce((n,x)=>n+(x.new||0),0)};});
    const trendMax=Math.max(1,...trendRows.map(r=>r.returned));
    trend.innerHTML=trendRows.length ? '<div class="monitor-trend">'+trendRows.map(r=>{const added=Math.min(r.added,r.returned), existing=Math.max(0,r.returned-added); return '<div class="monitor-trend-item" title="'+monitorEsc(r.label)+'：返回 '+r.returned+'，新增 '+r.added+'"><div class="monitor-trend-stack"><div class="monitor-trend-returned" style="height:'+Math.max(0,existing/trendMax*100)+'%"></div><div class="monitor-trend-new" style="height:'+Math.max(0,added/trendMax*100)+'%"></div></div><div class="monitor-trend-label">'+monitorEsc(r.label)+'</div></div>';}).join('')+'</div><div class="monitor-trend-legend"><span class="monitor-key"><i></i>DWS 返回</span><span class="monitor-key"><i class="new"></i>其中新增</span></div>' : '<div class="empty-state">暂无可绘制的运行回执</div>';
    const latestGroups=Object.entries(latest.groups||{}).map(([slug,item])=>{const found=gl.find(g=>g.group===slug);return {name:(found&&found.group_name)||slug,returned:item.returned||0,added:item.new||0};}).sort((a,b)=>b.returned-a.returned).slice(0,6);
    const activityMax=Math.max(1,...latestGroups.map(g=>g.returned));
    activity.innerHTML=latestGroups.length ? '<div class="monitor-activity">'+latestGroups.map(g=>'<div class="monitor-activity-row" title="'+monitorEsc(g.name)+'：返回 '+g.returned+'，新增 '+g.added+'"><span class="monitor-activity-name">'+monitorEsc(g.name)+'</span><span class="monitor-activity-track"><span class="monitor-activity-fill" style="width:'+Math.max(0,g.returned/activityMax*100)+'%"></span></span><span class="monitor-activity-value">'+g.returned+' / '+g.added+'</span></div>').join('')+'</div>' : '<div class="empty-state">最近分片暂无群级回执</div>';
    groups.innerHTML=gl.length ? '<div class="monitor-table-wrap"><table class="data-table monitor-table"><thead><tr><th>群</th><th>状态</th><th>最后检查</th><th>距今</th><th>返回</th><th>新增</th><th>水位前 → 后</th><th>推进</th></tr></thead><tbody>'+gl.map(g=>'<tr><td class="monitor-group">'+monitorEsc(g.group_name || g.group)+'</td><td>'+monitorStatus(g.status)+'</td><td>'+monitorEsc(monitorTime(g.last_checked_at))+'</td><td>'+monitorEsc(monitorAge(g.age_minutes))+'</td><td class="monitor-number">'+monitorEsc(g.returned)+'</td><td class="monitor-number">'+monitorEsc(g.new)+'</td><td class="monitor-watermark">'+monitorEsc(g.watermark_before)+' → '+monitorEsc(g.watermark_after)+'</td><td>'+ (g.watermark_advanced?'已推进':'未推进')+'</td></tr>').join('')+'</tbody></table></div>' : '<div class="empty-state">尚未收到机器回执；下一轮心跳完成后会显示。</div>';
    runs.innerHTML=rl.length ? '<div class="monitor-table-wrap"><table class="data-table monitor-table"><thead><tr><th>回执时间</th><th>分片</th><th>群数</th><th>返回</th><th>新增</th><th>水位推进</th><th>结果</th></tr></thead><tbody>'+rl.map(r=>{const a=Object.values(r.groups||{});return '<tr><td>'+monitorEsc(monitorTime(r.created_at))+'</td><td>'+monitorEsc(r.shard||'全量')+'</td><td class="monitor-number">'+a.length+'</td><td class="monitor-number">'+a.reduce((n,x)=>n+(x.returned||0),0)+'</td><td class="monitor-number">'+a.reduce((n,x)=>n+(x.new||0),0)+'</td><td class="monitor-number">'+a.reduce((n,x)=>n+(x.watermark_advanced?1:0),0)+'</td><td>'+monitorEsc(r.outcome || '已验证拉取')+'</td></tr>';}).join('')+'</tbody></table></div>' : '<div class="empty-state">暂无历史回执</div>';
    const hs=(hd.groups||[]), sampleTotal=hs.reduce((n,g)=>n+(g.total||0),0), cleanTotal=hs.reduce((n,g)=>n+(g.clean||0),0), failedTotal=hs.reduce((n,g)=>n+(g.failed||0),0), reviewedTotal=hs.reduce((n,g)=>n+(g.reviewed_total||0),0), avg=reviewedTotal ? Math.round(cleanTotal/reviewedTotal*100) : null, failedRate=sampleTotal ? Math.round(failedTotal/sampleTotal*100) : null;
    const healthGroups=hs.map(g=>Object.assign({},g,{level:monitorHealthLevel(g)}));
    const healthCounts={good:healthGroups.filter(g=>g.level.key==='good').length,attention:healthGroups.filter(g=>g.level.key==='attention').length,risk:healthGroups.filter(g=>g.level.key==='risk').length};
    const healthAttention=healthCounts.attention+healthCounts.risk, overallLevel=monitorHealthLevel({total:sampleTotal,clean_rate:avg,failed_rate:failedRate||0,failed:failedTotal});
    const healthRows=healthGroups.sort((a,b)=>a.level.rank-b.level.rank || b.total-a.total);
    const visual=healthGroups.length ? '<div class="monitor-health-visual"><div class="monitor-health-summary"><b>总体状态 '+monitorHealthBadge(overallLevel)+'</b><span>健康 '+healthCounts.good+' 群 · 关注 '+healthCounts.attention+' 群 · 风险 '+healthCounts.risk+' 群</span></div><div class="monitor-health-distribution"><span class="monitor-health-segment good" tabindex="0" role="img" title="健康 '+healthCounts.good+' 群：无修改放行率 ≥ '+MONITOR_HEALTH_GOOD_RATE+'% 且无失败" data-tooltip="健康 '+healthCounts.good+' 群：无修改放行率 ≥ '+MONITOR_HEALTH_GOOD_RATE+'% 且无失败" style="flex:'+healthCounts.good+'"></span><span class="monitor-health-segment attention" tabindex="0" role="img" title="关注 '+healthCounts.attention+' 群：存在失败或无修改放行率 '+MONITOR_HEALTH_ATTENTION_RATE+'% 至 '+(MONITOR_HEALTH_GOOD_RATE-1)+'%" data-tooltip="关注 '+healthCounts.attention+' 群：存在失败或无修改放行率 '+MONITOR_HEALTH_ATTENTION_RATE+'% 至 '+(MONITOR_HEALTH_GOOD_RATE-1)+'%" style="flex:'+healthCounts.attention+'"></span><span class="monitor-health-segment risk" tabindex="0" role="img" title="风险 '+healthCounts.risk+' 群：失败率 ＞ '+MONITOR_FAILURE_WARNING_RATE+'% 或无修改放行率 ＜ '+MONITOR_HEALTH_ATTENTION_RATE+'%" data-tooltip="风险 '+healthCounts.risk+' 群：失败率 ＞ '+MONITOR_FAILURE_WARNING_RATE+'% 或无修改放行率 ＜ '+MONITOR_HEALTH_ATTENTION_RATE+'%" style="flex:'+healthCounts.risk+'"></span></div>'+(healthRows.length?'<div class="monitor-watch-list"><div class="monitor-watch-title">库内来源群明细（'+healthRows.length+'）</div>'+healthRows.map(g=>'<div class="monitor-watch-row"><span class="monitor-watch-name" title="'+monitorEsc(g.group)+'">'+monitorEsc(g.group)+'</span><span>'+monitorHealthBadge(g.level)+'</span><span class="monitor-watch-rate"><span class="monitor-watch-track"><span class="monitor-watch-fill '+g.level.key+'" style="width:'+Math.max(0,Math.min(100,g.clean_rate||0))+'%"></span></span><b>'+(g.clean_rate==null?'暂无已审样本':monitorEsc(g.clean_rate)+'%')+'</b></span><span class="monitor-watch-detail" title="失败 '+monitorEsc(g.failed)+' / 样本 '+monitorEsc(g.total)+'">失败 '+monitorEsc(g.failed)+' / '+monitorEsc(g.total)+'</span></div>').join('')+'</div>':'')+'</div>' : '<div class="monitor-health-visual"><div class="empty-state">库内暂无审核样本，健康度将在产生审核记录后计算。</div></div>';
    health.innerHTML='<div class="monitor-health-metric health-tone-'+overallLevel.key+'"><span class="monitor-health-label">一次通过率</span><b class="monitor-health-value">'+(avg===null?'暂无':avg+'%')+'</b><span class="monitor-health-note">无人工修改即通过</span></div><div class="monitor-health-metric health-tone-'+(failedRate===null?'unknown':failedRate>MONITOR_FAILURE_WARNING_RATE?'risk':failedRate>0?'attention':'good')+'"><span class="monitor-health-label">校验失败率</span><b class="monitor-health-value">'+(failedRate===null?'暂无':failedRate+'%')+'</b><span class="monitor-health-note">机械校验未通过占比</span></div><div class="monitor-health-metric"><span class="monitor-health-label">审核样本</span><b class="monitor-health-value">'+sampleTotal+'</b><span class="monitor-health-note">库内已有待审核记录</span></div><div class="monitor-health-metric health-tone-'+(healthAttention?'attention':'good')+'"><span class="monitor-health-label">需关注来源群</span><b class="monitor-health-value">'+healthAttention+'</b><span class="monitor-health-note">关注 '+healthCounts.attention+' · 风险 '+healthCounts.risk+'</span></div>'+visual;
    quality.innerHTML='<div class="monitor-quality-item"><div class="monitor-quality-label">待审核报价与舱位</div><b class="monitor-quality-value">'+monitorEsc(qd.pending_awaiting||0)+'</b><div class="monitor-quality-note">需人工确认后才允许写入正式台账</div></div><div class="monitor-quality-item"><div class="monitor-quality-label">规则候选</div><b class="monitor-quality-value">'+monitorEsc(qd.candidates_pending||0)+'</b><div class="monitor-quality-note">待确认的别名、标准化规则</div></div><div class="monitor-quality-item"><div class="monitor-quality-label">港群建议</div><b class="monitor-quality-value">'+monitorEsc(qd.sugg_awaiting||0)+'</b><div class="monitor-quality-note">待确认的来源群归属建议</div></div><div class="monitor-quality-item"><div class="monitor-quality-label">已审无修改放行率</div><b class="monitor-quality-value">'+(avg===null?'暂无':'约 '+avg+'%')+'</b><div class="monitor-quality-note">有审核历史的群 '+hs.filter(g=>g.reviewed_total>0).length+' 个</div></div>';
    $('monitor-updated').textContent=latest.created_at ? '更新于 '+monitorTime(latest.created_at) : '';
  } catch(e) { error.textContent='运行中心加载失败：'+e.message; error.style.display='block'; kpis.innerHTML=''; trend.innerHTML=''; activity.innerHTML=''; health.innerHTML=''; groups.innerHTML=''; runs.innerHTML=''; quality.innerHTML=''; }
}
