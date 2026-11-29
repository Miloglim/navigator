const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const html=fs.readFileSync(__dirname+'/web/index.html','utf8');

assert.doesNotMatch(html,/id="growth-panel"|growth-liquid-toggle|growthLiquidChanged|profile-avatar-edit/);
assert.doesNotMatch(html,/>我的成长</);
assert.match(html,/class="profile-avatar"[^>]+onclick="openProfileAvatarPicker\(\)"/);
assert.match(html,/class="profile-avatar-hover">更换头像/);
assert.doesNotMatch(html,/account-avatar|syncAccountAvatar/);
assert.match(html,/id="profile-growth-compact"/);
assert.match(html,/profile-growth-line \{[^}]*display:flex[^}]*flex-direction:column[^}]*align-items:center/);
assert.match(html,/<div class="profile-growth-line \x27\+growthCycleClass\(s\.cycle\)\+\x27"><div class="profile-growth-rank">[\s\S]*<div class="profile-growth-track"><div class="growth-meter"/);
assert.match(html,/profile-layout \{[^}]*grid-template-columns:minmax\(0,1fr\) 270px[^}]*grid-template-areas:"main identity"/);
assert.match(html,/<aside class="profile-identity-panel">[\s\S]*<div class="profile-name-line"><h2>\$\{esc\(p\.display_name\)\}<\/h2><span class="profile-badge[\s\S]*<\/span><\/div>[\s\S]*<div class="profile-growth-compact/);
assert.match(html,/<div class="profile-main"><form id="profile-form"/);
assert.match(html,/<dl class="profile-technical"><div><dt>账号编号<\/dt><dd>\$\{esc\(p\.user_id\)\}<\/dd><\/div><div><dt>创建时间<\/dt>/);
assert.doesNotMatch(html,/<footer class="profile-technical">/);
assert.match(html,/class="profile-growth-level"/);
assert.match(html,/class="profile-growth-cycle \x27\+\(s\.cycle>1\?/);
assert.match(html,/profile-growth-cycle \x27\+\(s\.cycle>1\?\x27\x27:\x27is-first-cycle\x27\)\+\x27"><span class="profile-growth-level-unit"><strong class="profile-growth-level">/);
assert.match(html,/class="profile-growth-cycle-mark"><span class="profile-growth-diamond" aria-hidden="true"><\/span><b>/);
assert.match(html,/const cycleMark=s\.cycle>1\?/);
assert.match(html,/s\.cycle>1\?\x27\x27:\x27is-first-cycle\x27/);
assert.match(html,/profile-growth-cycle\.is-first-cycle \{[^}]*grid-template-columns:auto[^}]*column-gap:0/);
assert.doesNotMatch(html,/profile-growth-cycle"><span>Ⅰ<\/span>/);
assert.match(html,/profile-growth-level,.profile-growth-cycle-mark b \{[^}]*color:#fff/);
assert.match(html,/profile-growth-level \{[^}]*font-size:18px[^}]*line-height:18px[^}]*translateX\(4px\)[^}]*scaleY\(\.94\)[^}]*tabular-nums/);
assert.match(html,/profile-growth-cycle-mark b \{[^}]*font-size:14px[^}]*line-height:16px[^}]*scaleY\(\.9\)/);
assert.match(html,/profile-growth-level-unit,.profile-growth-cycle-mark \{[^}]*align-items:center[^}]*height:18px/);
assert.match(html,/profile-growth-cycle \{[^}]*column-gap:12px/);
assert.match(html,/profile-growth-cycle-mark \{ gap:3px; \}/);
assert.match(html,/profile-growth-diamond \{[^}]+background:#fff/);
assert.match(html,/growth-cycle-1 \{ --growth-fill:#2563eb; \}/);
assert.match(html,/growth-cycle-3 \{ --growth-fill:linear-gradient\(115deg,#3b82f6,#7c3aed\); \}/);
assert.match(html,/growth-cycle-8 \{[^}]*#a85d00[^}]*#ffd363[^}]*--growth-edge:#ffe29a[^}]*--growth-shadow:/);
assert.match(html,/profile-growth-cycle \{[^}]*border:1px solid var\(--growth-edge\)[^}]*background:var\(--growth-fill\)[^}]*box-shadow:var\(--growth-shadow\)/);
assert.match(html,/function growthCycleClass\(value\) \{ return 'growth-cycle-'\+Math\.min\(8,Math\.max\(1,Number\(value\)\|\|1\)\); \}/);
assert.match(html,/profile-growth-line '\+growthCycleClass\(s\.cycle\)/);
assert.match(html,/role="progressbar" aria-label="当前周期内距离下一级的经验进度"/);
assert.match(html,/<strong>Lv\.'\+\s*currentLevel\+'<\/strong> · 第 '\+growthRoman\(s\.cycle\)\+' 周期（'\+\s*s\.cycle\+' 周期）/);
assert.match(html,/<span>'\+\s*s\.level_progress\+' \/ '\+s\.level_cost\+' XP<\/span>/);
assert.match(html,/最近经验记录/);
assert.match(html,/function growthHistoryTable\(history\)/);
assert.match(html,/pending_group_approved:'组内一键放行'/);
assert.match(html,/profile-growth-caption \{[^}]*font-size:11px[^}]*line-height:16px[^}]*letter-spacing:0/);
assert.match(html,/growth_liquid_enabled:true/);
assert.match(html,/id="growth-feedback"[^>]+onclick="switchRole\('account'\)"/);
assert.match(html,/function showGrowthFeedback\(award,label\)/);
assert.match(html,/if \(!data\.summary \|\| !Number\.isFinite\(Number\(data\.summary\.total_xp\)\)\)/);
assert.match(html,/等级信息暂不可用，不影响账号资料保存/);
assert.match(html,/award\.level_up\?'等级提升至 Lv\.'\+growthCurrentLevel\(s\)/);
assert.match(html,/function animateGrowthFeedbackNumbers\(award,label,remaining\)/);
assert.match(html,/detail\.textContent=label\+' · 今日 '\+todayNow\+' XP · 距下一级 '\+remainingNow\+' XP'/);
assert.match(html,/GROWTH_FEEDBACK_ADMIN_ONLY = true/);
assert.match(html,/GROWTH_FEEDBACK_ADMIN_PERSIST = true/);
assert.match(html,/feedback\.animate\(\[\{transform:'translate\('\+\s*dx/);
assert.match(html,/growth-feedback-progress span \{[^}]*transition:width \.58s cubic-bezier/);
assert.match(html,/width:min\(280px,calc\(100vw - 24px\)\)/);
assert.match(html,/showGrowthFeedback\(d\.data\.growth_award,'有效查询'\)/);
assert.match(html,/showGrowthFeedback\(r\.growth_award,'审核贡献'\)/);
assert.match(html,/showGrowthFeedback\(r\.growth_award,'候选治理'\)/);
assert.match(html,/@media\(prefers-reduced-motion:reduce\)/);

const growthStart=html.indexOf('const GROWTH_HISTORY_PAGE_SIZE');
const growthEnd=html.indexOf('\nasync function loadGrowth()',growthStart);
assert.ok(growthStart>=0&&growthEnd>growthStart,'renderGrowth source missing');
const panel={innerHTML:''};
const context={S:{growth:{summary:null}},$:id=>id==='profile-growth-compact'?panel:null};
vm.runInNewContext(html.slice(growthStart,growthEnd)+'\nrenderGrowth();',context);
assert.match(panel.innerHTML,/等级信息暂不可用，不影响账号资料保存/);

const validPanel={innerHTML:''};
const validContext={S:{growth:{summary:{total_xp:6866,level:2,cycle:8,level_start:6800,next_threshold:6880,level_cost:80,level_progress:66,cycle_start:6720,cycle_xp:960},history:[{event_type:'pending_approved',event_label:'单条放行',points:8,created_at:'2026-11-09T10:00:00+08:00'}]}},
  $:id=>id==='profile-growth-compact'?validPanel:null,isAdminRole:()=>false,
  esc:value=>String(value).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch])),
  displayMinuteTime:()=> '11-09 10:00'};
vm.runInNewContext(html.slice(growthStart,growthEnd)+'\nrenderGrowth();',validContext);
assert.match(validPanel.innerHTML,/>2<\/strong>/);
assert.match(validPanel.innerHTML,/Lv\.2<\/strong> · 第 VIII 周期（8 周期）/);
assert.match(validPanel.innerHTML,/<span>66 \/ 80 XP<\/span>/);
assert.match(validPanel.innerHTML,/单条放行/);

const highCyclePanel={innerHTML:''};
const highCycleContext={S:{growth:{summary:{total_xp:128709,level:2,cycle:135,level_start:128640,next_threshold:128720,level_cost:80,level_progress:69,cycle_start:128640,cycle_xp:960},history:[]}},
  $:id=>id==='profile-growth-compact'?highCyclePanel:null,isAdminRole:()=>false,
  esc:value=>String(value).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch])),
  displayMinuteTime:()=> '11-09 10:00'};
vm.runInNewContext(html.slice(growthStart,growthEnd)+'\nrenderGrowth();',highCycleContext);
assert.match(highCyclePanel.innerHTML,/>2<\/strong>/);
assert.match(highCyclePanel.innerHTML,/Lv\.2<\/strong> · 第 CXXXV 周期（135 周期）/);
assert.match(highCyclePanel.innerHTML,/<span>69 \/ 80 XP<\/span>/);
assert.doesNotMatch(highCyclePanel.innerHTML,/Lv\.1610|本级|距下一级/);

console.log('PASS: compact account growth and verified XP feedback');













