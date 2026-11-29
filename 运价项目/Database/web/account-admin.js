/* 账号页管理扩展：伙伴接口凭证、公司查价令牌、自动刷新。仅管理员进入账号资料时按需加载。 */
function partnerCredentialTime(value) {
  if (!value) return '从未使用';
  const parsed=new Date(String(value).replace(' ','T'));
  return Number.isNaN(parsed.getTime()) ? String(value) : parsed.toLocaleString('zh-CN',{hour12:false});
}
function partnerPublicOrigin() {
  return ['127.0.0.1','localhost','::1'].includes(location.hostname)
    ? 'https://rates.47.96.159.26.sslip.io'
    : location.origin;
}
function partnerApiDialogMarkup() {
  if (S.partnerCredentialDialog==='create') return `<div class="partner-api-dialog-backdrop"><div class="partner-api-dialog" role="dialog" aria-modal="true" aria-labelledby="partner-api-dialog-title">
    <div class="partner-api-dialog-head"><div><div class="partner-api-eyebrow">新建密钥</div><h3 id="partner-api-dialog-title">创建接口凭证</h3></div><button type="button" class="partner-api-dialog-close" aria-label="关闭" onclick="closePartnerCredentialDialog()">×</button></div>
    <label class="profile-field"><span>密钥名称</span><input id="partner-api-name" maxlength="64" placeholder="例如：客户系统、测试环境" autocomplete="off"></label>
    <div class="partner-api-dialog-actions"><button type="button" class="btn-reset" onclick="closePartnerCredentialDialog()">取消</button><button type="button" class="btn-submit" onclick="createPartnerCredential()">创建并显示密钥</button></div>
  </div></div>`;
  if (S.partnerCredentialDialog==='secret') return `<div class="partner-api-dialog-backdrop"><div class="partner-api-dialog" role="dialog" aria-modal="true" aria-labelledby="partner-api-dialog-title">
    <div class="partner-api-dialog-head"><div><div class="partner-api-eyebrow">密钥已生成</div><h3 id="partner-api-dialog-title">立即保存客户端密钥</h3></div></div>
    <p class="partner-api-dialog-copy">关闭后将无法再次查看完整密钥。请不要通过聊天、截图或公开仓库传递。</p>
    <div class="partner-api-secret-row"><input id="partner-api-secret" readonly value="${esc(S.partnerCredentialSecret)}"><button type="button" class="btn-reset" onclick="copyPartnerCredentialSecret()">复制</button></div>
    <div class="partner-api-dialog-actions"><button type="button" class="btn-submit" onclick="closePartnerCredentialDialog()">我已保存</button></div>
  </div></div>`;
  return '';
}
function partnerApiCardMarkup() {
  const keys=S.partnerCredentials||[];
  const activeCount=keys.filter(item=>item.active).length;
  const rows=keys.length?`<div class="partner-api-key-row partner-api-key-head"><span>密钥名称</span><span>客户端编号</span><span>最近调用</span><span>请求次数</span><span>操作</span></div>`+keys.map(item=>`<div class="partner-api-key-row" data-credential-id="${esc(item.credential_id)}">
    <div class="partner-api-key-name"><strong>${esc(item.name||'未命名密钥')}</strong></div>
    <div class="partner-api-key-client"><code title="${esc(item.client_id||'')}">${esc(item.client_id||'—')}</code></div>
    <div><span>最近调用</span><b>${esc(partnerCredentialTime(item.last_used_at))}</b></div>
    <div><span>请求次数</span><b>${Number(item.request_count||0).toLocaleString('zh-CN')}</b></div>
    <div class="partner-api-key-actions"><button type="button" class="profile-link danger" onclick="revokePartnerCredential('${esc(item.credential_id)}')">撤销</button></div>
  </div>`).join(''):`<div class="partner-api-empty"><strong>还没有接口凭证</strong><span>创建后即可读取已发布运价。</span><button type="button" class="btn-submit" onclick="openPartnerCredentialCreate()">创建凭证</button></div>`;
  return `<section class="profile-card partner-api-card" id="partner-api-card">
    <div class="partner-api-head"><div><div class="partner-api-eyebrow">开发者访问</div><h3>接口接入</h3><p class="profile-muted">已启用 ${activeCount} / ${S.partnerCredentialMax} 个密钥</p></div><div class="partner-api-head-actions"><a class="btn-reset" href="/api/partner/v1/docs" target="_blank" rel="noopener">接口文档</a>${keys.length?`<button type="button" class="btn-submit" onclick="openPartnerCredentialCreate()" ${activeCount>=S.partnerCredentialMax?'disabled':''}>创建凭证</button>`:''}</div></div>
    <div class="partner-api-key-list">${rows}</div>
    <details class="partner-api-quickstart"><summary>快速调用</summary><pre>curl -H "Authorization: Bearer &lt;client-secret&gt;" \\\n  "${esc(partnerPublicOrigin())}/api/partner/v1/rates?limit=20"</pre></details>
    ${partnerApiDialogMarkup()}
  </section>`;
}
function openPartnerCredentialCreate() {
  S.partnerCredentialDialog='create';
  S.partnerCredentialSecret='';
  renderAccountProfile();
  requestAnimationFrame(()=>$('partner-api-name')?.focus());
}
function closePartnerCredentialDialog() {
  S.partnerCredentialDialog='';
  S.partnerCredentialSecret='';
  renderAccountProfile();
}
async function createPartnerCredential() {
  const input=$('partner-api-name'); const name=(input?.value||'').trim();
  if (!name) { toast('请输入密钥名称','error'); input?.focus(); return; }
  const result=await postJSON('/api/account/partner-credentials',{action:'create',name});
  if (!result.ok) { toast(result.error||'创建失败','error'); return; }
  S.partnerCredentials=[result.data.credential,...(S.partnerCredentials||[])];
  S.partnerCredentialSecret=result.data.secret;
  S.partnerCredentialDialog='secret';
  renderAccountProfile();
  toast('接口凭证已创建','success');
}
async function revokePartnerCredential(credentialId) {
  if (!confirm('撤销后该密钥会立即失效，是否继续？')) return;
  const result=await postJSON('/api/account/partner-credentials',{action:'revoke',credential_id:credentialId});
  if (!result.ok) { toast(result.error||'撤销失败','error'); return; }
  S.partnerCredentials=(S.partnerCredentials||[]).filter(item=>item.credential_id!==credentialId);
  renderAccountProfile();
  toast('密钥已撤销','success');
}
async function loadPartnerCredentials() {
  const result=await fetch('/api/account/partner-credentials').then(r=>r.json()).catch(()=>({ok:false}));
  if (!result.ok) return;
  S.partnerCredentials=result.data.items||[];
  S.partnerCredentialMax=result.data.max_keys||10;
  renderAccountProfile();
}
async function copyPartnerCredentialSecret() {
  const value=S.partnerCredentialSecret;
  if (!value) return;
  try { await navigator.clipboard.writeText(value); toast('客户端密钥已复制','success'); }
  catch (_) { const input=$('partner-api-secret'); if(input){input.focus();input.select();} toast('请手动选择并复制客户端密钥','error'); }
}
function setCompanyCredentialManagement(enabled) {
  const card=$('company-credential-card'); if(!card) return;
  card.hidden=false;
  ['company-credential-user-id','company-credential-token','company-refresh-check','company-refresh-now','company-refresh-connect','company-refresh-toggle'].forEach(id=>{const control=$(id);if(control)control.disabled=!enabled;});
  const save=card.querySelector('.company-credential-manual button'); if(save)save.disabled=!enabled;
}
async function loadCompanyCredentialStatus() {
  const status=$('company-credential-status'); if(!status) return;
  const card=$('company-credential-card'); if(card) card.hidden=false;
  const response=await fetch('/api/admin/company-credentials',{cache:'no-store'}).catch(()=>null);
  const result=response?await response.json().catch(()=>null):null;
  if(!response?.ok||!result?.ok){
    setCompanyCredentialManagement(false);
    status.textContent=(result?.error||'只能在服务器本机维护')+'。令牌不会因此丢失；请在服务器本机打开 http://127.0.0.1:8795 后进入“账号管理 → 我的账号”。';
    return;
  }
  const data=result.data||{};
  if(data.can_manage===false){setCompanyCredentialManagement(false);status.textContent='令牌已绑定其他管理员账号；当前账号只能查看状态，不能修改。';return;}
  const localManage=data.local_manage!==false;
  setCompanyCredentialManagement(localManage);
  const configuredText=data.configured?'已配置 · 最近更新 '+new Date(data.updated_at).toLocaleString('zh-CN',{hour12:false}):'尚未配置';
  status.textContent=configuredText+(localManage?'':' · 当前为远程只读；更换 Token 需从服务器本机操作');
  if(data.user_id) $('company-credential-user-id').value=String(data.user_id);
}
async function saveCompanyCredentials(event) {
  event.preventDefault();
  const token=$('company-credential-token'),userId=$('company-credential-user-id');
  const result=await postJSON('/api/admin/company-credentials',{token:token.value,user_id:userId.value});
  token.value='';
  if(!result.ok){toast(result.error||'凭据更新失败','error');return;}
  toast('公司查价凭据已更新','success');loadCompanyCredentialStatus();loadCompanyTokenRefreshStatus();
}
const COMPANY_TOKEN_LIFETIME_MS=24*60*60*1000;
const COMPANY_TOKEN_COUNTDOWN_INTERVAL_MS=1000;
const COMPANY_TOKEN_STATUS_POLL_INTERVAL_MS=30000;
const COMPANY_TOKEN_STATUS_IDLE_INTERVAL_MS=60000;
const COMPANY_TOKEN_SECONDS_PER_HOUR=3600;
const COMPANY_TOKEN_SECONDS_PER_MINUTE=60;
let companyTokenExpiry=null,companyTokenExpiryNote='',companyTokenConnecting=false,companyTokenCanResume=false,companyTokenLastStatusAt=0;
function companyTokenStatusVisible() {
  const status=$('company-token-refresh-status');
  return Boolean(status&&status.isConnected&&status.offsetParent!==null&&!status.closest?.('.view:not(.active)'));
}
function updateCompanyTokenCountdown() {
  const countdown=$('company-token-countdown'),note=$('company-token-expiry-note');
  if(!countdown||!note) return;
  note.textContent=companyTokenExpiryNote;
  if(!companyTokenExpiry){countdown.textContent='未知';return;}
  const seconds=Math.max(0,Math.floor((companyTokenExpiry-Date.now())/COMPANY_TOKEN_COUNTDOWN_INTERVAL_MS));
  if(!seconds){countdown.textContent='预计已到期';return;}
  const hours=Math.floor(seconds/COMPANY_TOKEN_SECONDS_PER_HOUR),
    minutes=Math.floor(seconds%COMPANY_TOKEN_SECONDS_PER_HOUR/COMPANY_TOKEN_SECONDS_PER_MINUTE),
    remain=seconds%COMPANY_TOKEN_SECONDS_PER_MINUTE;
  countdown.textContent=hours+'小时 '+String(minutes).padStart(2,'0')+'分 '+String(remain).padStart(2,'0')+'秒';
}
async function loadCompanyTokenRefreshStatus() {
  const status=$('company-token-refresh-status'); if(!status) return;
  companyTokenLastStatusAt=Date.now();
  const response=await fetch('/api/admin/company-token-refresh',{cache:'no-store'}).catch(()=>null);
  const result=response?await response.json().catch(()=>null):null;
  if(!response?.ok||!result?.ok){setCompanyCredentialManagement(false);status.textContent=result?.error||'自动刷新状态读取失败';return;}
  const data=result.data||{};
  const localManage=data.local_manage!==false;
  companyTokenLastStatusAt=Date.now();
  companyTokenConnecting=data.connection_state==='connecting';
  companyTokenCanResume=!!data.can_resume;
  const expiry=data.expires_at?Date.parse(data.expires_at):NaN;
  const saved=data.updated_at?Date.parse(data.updated_at):NaN;
  companyTokenExpiry=Number.isFinite(expiry)?expiry:(data.configured&&Number.isFinite(saved)?saved+COMPANY_TOKEN_LIFETIME_MS:null);
  companyTokenExpiryNote=Number.isFinite(expiry)
    ?(data.expiry_estimated?'按刷新时间估算':'知识库返回的到期时间')
    :(data.configured?'按保存时间估算，实际可能更早':'连接后显示');
  updateCompanyTokenCountdown();
  const time=value=>value?new Date(value).toLocaleString('zh-CN',{hour12:false}):'—';
  status.textContent=(companyTokenConnecting?'请在本人浏览器完成知识库登录，Navigator 正在等待授权…':data.connection_error?'连接失败：'+data.connection_error
    :data.auto_refresh?'自动刷新已开启 · 上次成功 '+time(data.last_success_at)+(data.last_error?' · 最近失败：'+data.last_error:'')
    :companyTokenCanResume?'自动刷新已暂停 · 当前令牌到期后不会续期':'尚未连接知识库，当前令牌不会自动续期')+(localManage?'':' · 当前为远程只读');
  $('company-refresh-toggle').checked=!!data.auto_refresh||companyTokenConnecting;
  $('company-refresh-toggle').disabled=!localManage||companyTokenConnecting;
  $('company-refresh-check').disabled=!localManage||companyTokenConnecting;
  $('company-refresh-connect').disabled=!localManage||companyTokenConnecting;
  $('company-refresh-connect').hidden=!data.auto_refresh||companyTokenConnecting;
  $('company-refresh-now').disabled=!localManage||!data.auto_refresh||companyTokenConnecting;
  const loginLink=$('company-refresh-login-link');
  if(loginLink&&!companyTokenConnecting) loginLink.hidden=true;
}
async function toggleCompanyTokenAutoRefresh(input) {
  input.disabled=true;
  if(input.checked && companyTokenCanResume) await resumeCompanyTokenRefresh();
  else if(input.checked) await connectCompanyTokenRefresh();
  else await disableCompanyTokenRefresh();
  await loadCompanyTokenRefreshStatus();
}
async function resumeCompanyTokenRefresh() {
  const result=await postJSON('/api/admin/company-token-refresh/enable',{});
  if(!result.ok){toast(result.error||'无法恢复自动刷新','error');return;}
  if(result.data?.last_error) toast(result.data.last_error,'error');
  else toast('自动刷新已开启','success');
}
async function connectCompanyTokenRefresh() {
  const button=$('company-refresh-connect');button.disabled=true;
  const loginWindow=window.open('about:blank','knowledge-login');
  const result=await postJSON('/api/admin/company-token-refresh/connect',{});
  if(!result.ok){button.disabled=false;if(loginWindow)loginWindow.close();toast(result.error||'无法打开知识库登录','error');return;}
  if(result.data?.auth_url) {
    companyTokenLastStatusAt=0;
    const loginLink=$('company-refresh-login-link');
    if(loginLink){loginLink.href=result.data.auth_url;loginLink.hidden=false;}
    if(loginWindow){loginWindow.opener=null;loginWindow.location.replace(result.data.auth_url);}
    else toast('浏览器阻止了自动弹窗，请点击“打开知识库登录”','error');
  }
  await loadCompanyTokenRefreshStatus();
}
async function checkCompanyKnowledgeLogin() {
  const button=$('company-refresh-check');button.disabled=true;
  const loginWindow=window.open('about:blank','knowledge-login');
  try {
    const result=await postJSON('/api/admin/company-token-refresh/connect',{});
    if(!result.ok){if(loginWindow)loginWindow.close();toast(result.error||'知识库登录状态检测失败','error');return;}
    if(result.data?.authenticated){if(loginWindow)loginWindow.close();toast('知识库登录有效，自动刷新正常','success');return;}
    const loginLink=$('company-refresh-login-link');
    if(result.data?.auth_url){
      if(loginLink){loginLink.href=result.data.auth_url;loginLink.hidden=false;}
      if(loginWindow){loginWindow.opener=null;loginWindow.location.replace(result.data.auth_url);}
      else toast('浏览器阻止了自动弹窗，请点击“打开知识库登录”','error');
      companyTokenLastStatusAt=0;
    } else if(loginWindow) loginWindow.close();
  } finally {
    button.disabled=false;
    await loadCompanyTokenRefreshStatus();
  }
}
async function refreshCompanyTokenNow() {
  const button=$('company-refresh-now'); if(button) button.disabled=true;
  try {
    const result=await postJSON('/api/admin/company-token-refresh/now',{});
    if(!result.ok||result.data?.last_error) toast(result.error||result.data?.last_error||'刷新失败','error');
    else {toast('测试令牌已刷新','success');loadCompanyCredentialStatus();}
  } finally {await loadCompanyTokenRefreshStatus();}
}
async function disableCompanyTokenRefresh() {
  const result=await postJSON('/api/admin/company-token-refresh/disable',{});
  if(!result.ok){toast(result.error||'关闭失败','error');return;}
  toast('自动刷新已暂停','success');loadCompanyTokenRefreshStatus();
}
setInterval(updateCompanyTokenCountdown,COMPANY_TOKEN_COUNTDOWN_INTERVAL_MS);
setInterval(() => { if (companyTokenStatusVisible() && (companyTokenConnecting || Date.now()-companyTokenLastStatusAt>=COMPANY_TOKEN_STATUS_IDLE_INTERVAL_MS)) loadCompanyTokenRefreshStatus(); },COMPANY_TOKEN_STATUS_POLL_INTERVAL_MS);
