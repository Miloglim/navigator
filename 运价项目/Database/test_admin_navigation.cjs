// Behavioral regressions using the shipped module with disposable DOM/fetch adapters.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync('web/admin-terminal.js','utf8');
const stylesheet=fs.readFileSync('web/admin-terminal.css','utf8');
const indexHtml=fs.readFileSync('web/index.html','utf8');
const opsHtml=fs.readFileSync('web/views/ops.html','utf8');
function fixture(){
  const elements=new Map();
  const element=id=>{if(!elements.has(id))elements.set(id,{innerHTML:'',value:'old-filter',classList:{add(){},remove(){},toggle(){}},addEventListener(){},before(){},replaceChildren(){},remove(){}});return elements.get(id);};
  const pending=[];const roles=[];const profileCalls=[];
  const context={window:{addEventListener(){}},document:{hidden:false,addEventListener(){},removeEventListener(){},getElementById:element,querySelectorAll:()=>[],createComment:()=>({}),activeElement:null},
    S:{auth:{role:'admin',user_id:'admin'},role:'account',accountTab:'system'},
    URLSearchParams,DOMException,console,setTimeout,clearTimeout,
    fetch:url=>new Promise(resolve=>pending.push({url,resolve:data=>resolve({ok:true,json:async()=>({ok:true,data})})})),
    switchRole:role=>{roles.push(role);context.S.role=role;},loadAccountProfile:async()=>{profileCalls.push("profile");},loadGrowth:async()=>{profileCalls.push("growth");},toast(){}};
  vm.createContext(context);
  // Test-only access to closures; production public surface is unchanged.
  vm.runInContext(source.replace('return {enter:module=>','window.testHooks={enter,navigate,loadEvents,loadPersonActivity,loadPersonGrowth,loadList,loadApiMonitor,loadRuntimeHealth,getState:()=>state};return {enter:module=>'),context);
  return {context,element,pending,roles,profileCalls,h:context.window.testHooks};
}
async function run(){
  const summary={dau:2,daily:[{page_opens:5,searches:3,zero_result_searches:1}]};
  const timeline={rows:[],total:0};
  {
    const f=fixture();f.h.getState().detail={user_id:'usr_sales',display_name:'销售测试'};f.h.getState().tab='growth';f.element('at-main').innerHTML='<div id="at-person-growth"></div>';
    const loading=f.h.loadPersonGrowth();
    f.pending[0].resolve({summary:{total_xp:6866,level:2,cycle:8,level_progress:66,level_cost:80},history:[{created_at:'2026-11-09T10:00:00+08:00',event_label:'单条放行',points:8}]});
    await loading;
    assert.match(f.element('at-person-growth').innerHTML,/Lv\.86/);
    assert.match(f.element('at-person-growth').innerHTML,/66 \/ 80/);
    assert.match(f.element('at-person-growth').innerHTML,/单条放行/);
  }
  {
    const order=["['profile','我的账号']","['overview','管理概览']","['people','人员与账号']","['roles','角色与权限']","['publishers','报价发布人']","['events','安全与操作记录',true]","['runtime','运行监控',true]"];
    for(let i=1;i<order.length;i++)assert.ok(source.indexOf(order[i-1])<source.indexOf(order[i]),'admin navigation order');
    assert.match(source,/at-nav-separate/);
    assert.doesNotMatch(source,/<th>涉及航线<\/th>/);
    assert.doesNotMatch(source,/<h3>实际涉及航线<\/h3>/);
    assert.doesNotMatch(source,/人员与工作资料/);
    assert.doesNotMatch(source,/experience:'业务经验'/);
    assert.match(source,/data-at-action="rename_login"/);
    assert.match(source,/activityTimeline:'\/api\/admin\/activity\/timeline'/);
    assert.match(source,/apiEvents:'\/api\/admin\/monitor\/api-events'/);
    assert.match(source,/pageSessions:'\/api\/admin\/page-sessions'/);
    assert.match(source,/runtimeHealth:'\/api\/admin\/monitor\/health'/);
    assert.match(source,/id="at-event-search"/);
    assert.match(source,/id="at-event-days"/);
    assert.match(source,/id="at-event-category"/);
    assert.match(source,/activity:'用户记录'/);
    assert.match(source,/growth:'经验成长'/);
    assert.match(source,/growth:'\/api\/admin\/account\/growth'/);
    assert.match(source,/id="at-person-growth"/);
    assert.match(source,/固定 80 XP\/级，12 级为一个周期/);
    assert.match(source,/id="at-person-activity-search"/);
    assert.match(source,/id="at-person-activity-days"/);
    assert.match(source,/id="at-person-activity-category"/);
    assert.match(source,/data-at-action="person-activity-prev"/);
    assert.match(source,/user_id:id/);
    assert.match(source,/eventFilters:\{days:'30',category:'',q:'',hideAdmin:true\}/);
    assert.match(source,/class="at-table at-activity-table"/);
    assert.match(source,/class="at-activity-detail" data-event-detail=/);
    assert.match(source,/data-at-event-toggle=/);
    assert.match(source,/查询结果/);
    assert.match(source,/筛选条件/);
    assert.match(source,/sales:'销售端'/);
    assert.match(source,/rates:'运价表'/);
    assert.match(stylesheet,/\.at-toolbar \.at-check input\[type="checkbox"\]\{flex:none;min-width:0;width:14px;height:14px;margin:0;padding:0\}/);
    assert.match(stylesheet,/\.at-activity-table-wrap/);
    assert.match(stylesheet,/\.at-activity-row\[aria-expanded="true"\]/);
    for(const label of ['访问记录','业务查询','报价表','点击与修改','账号安全','管理操作'])assert.match(source,new RegExp(label));
    assert.match(source,/点击组件/);assert.match(source,/修改字段/);
    assert.match(source,/页面停留/);assert.match(source,/版本落后/);assert.match(source,/数据落后/);
    assert.match(source,/cell_edited:'编辑报价字段'/);
    assert.match(indexHtml,/\/api\/activity\/quote-usage/);
    assert.match(indexHtml,/Telemetry must never interrupt local quotation editing/);
    assert.match(indexHtml,/\(\(t === 'system' \|\| t === 'publishers'\) && !isAdminRole\(\)\)/);
    assert.match(indexHtml,/const allowedTabs = \['profile', \.\.\.\(isAdminRole\(\) \? \['system', 'publishers'\] : \[\]\)\]/);
    assert.match(indexHtml,/let dismissedPasswordPromptUser = ''/);
    assert.match(indexHtml,/S\.auth\?\.must_change_password && dismissedPasswordPromptUser !==/);
    assert.match(indexHtml,/function closeAuthModal\(\) \{[^\n]*dismissedPasswordPromptUser=/);
    assert.match(indexHtml,/async function loadPublisherAccounts\(\) \{\s+if \(!isAdminRole\(\)\) return;/);
    assert.match(indexHtml,/data-role="ops"[^>]*>航管端<span class="pending-dot" data-q="any"/);
    assert.match(opsHtml,/data-tab="pending"[^>]*>待审核<span class="pending-dot"/);
  }
  {
    const f=fixture();const loading=f.h.navigate('runtime');
    assert.equal(f.roles.length,0);assert.equal(f.pending.length,2,'runtime defaults to the user-activity tab');
    f.pending[0].resolve(summary);f.pending[1].resolve(timeline);await loading;
    assert.match(f.element('at-main').innerHTML,/运行监控/);
  }
  {const f=fixture();await f.h.navigate('settings');assert.equal(f.roles.length,0);assert.equal(f.pending.length,0);}
  {
    const f=fixture();const slow=f.h.navigate('events');await f.h.navigate('roles');
    const expected=f.element('at-main').innerHTML;
    assert.equal(f.pending.length,2,'events page loads summary and unified timeline');
    f.pending[0].resolve(summary);f.pending[1].resolve(timeline);await slow;
    assert.equal(f.element('at-main').innerHTML,expected,'late event response must not replace roles');
  }
  {
    const f=fixture();f.h.getState().module='events';
    const first=f.h.loadEvents();f.h.getState().eventsOffset=20;const second=f.h.loadEvents();
    assert.equal(f.pending.length,4,'each timeline load makes two requests');
    f.pending[2].resolve(summary);f.pending[3].resolve({...timeline,total:22});await second;
    const expected=f.element('at-main').innerHTML;
    f.pending[0].resolve(summary);f.pending[1].resolve({...timeline,total:99});await first;
    assert.equal(f.element('at-main').innerHTML,expected,'old page must not overwrite newer event page');
  }
  {
    const f=fixture();f.h.getState().module='events';const loaded=f.h.loadEvents();
    f.pending[0].resolve(summary);f.pending[1].resolve({rows:[{event_id:'act_1',source:'activity',category:'query',action:'sales_search',user_id:'usr_sales',display_name:'销售测试',role:'sales',actor_name:'销售测试',details:{pol:'Nansha',pod:'Buenaventura',ctype:'40HQ/HC',global_query:'1',query_id:'7b4964f4-4b80-4a72-a1a3-5f93a173eb9d'},result_counts:{local:{status:'complete',count:0},company:{status:'complete',count:3},realtime:{status:'not_requested',count:null}},result_count:0,client_ip:'10.0.0.8',created_at:'2026-10-10T09:30:00+08:00'}],total:1});await loaded;
    const output=f.element('at-main').innerHTML;
    assert.match(output,/今日活跃/);assert.match(output,/业务查询/);assert.match(output,/Nansha → Buenaventura/);assert.match(output,/起运港/);assert.match(output,/Nansha/);assert.match(output,/Buenaventura/);assert.match(output,/40HQ\/HC/);assert.match(output,/全局查询/);assert.match(output,/筛选条件/);assert.match(output,/查询结果/);assert.match(output,/钉钉群聊/);assert.match(output,/公司内询/);assert.match(output,/0 条 · 完成/);assert.match(output,/3 条 · 完成/);assert.match(output,/客户端地址/);assert.match(output,/10\.0\.0\.8/);assert.match(output,/查询编号/);assert.match(output,/7b4964f4-4b80-4a72-a1a3-5f93a173eb9d/);assert.match(output,/data-event-detail="act_1" hidden/);
  }
  {
    const f=fixture();f.h.getState().module='events';const loaded=f.h.loadEvents();
    f.pending[0].resolve(summary);f.pending[1].resolve({rows:[{event_id:'act_click',source:'interaction',category:'interaction',action:'ui_click',user_id:'usr_sales',display_name:'销售测试',role:'sales',actor_name:'销售测试',details:{page:'/',tab:'rates',component:'button',component_label:'运行监控',target:'runtime',action:'click',role:'account'},client_ip:'10.0.0.9',created_at:'2026-10-10T09:31:00+08:00'},{event_id:'act_pod',source:'interaction',category:'interaction',action:'ui_click',user_id:'usr_sales',display_name:'销售测试',role:'sales',actor_name:'销售测试',details:{page:'/',tab:'rates',component:'input',component_label:'sf-pod',target:'目的港输入框',action:'click',role:'sales'},client_ip:'10.0.0.9',created_at:'2026-10-10T09:32:00+08:00'}],total:2});await loaded;
    const output=f.element('at-main').innerHTML;
    assert.match(output,/运价库首页 · 点击运行监控/);assert.match(output,/运价库首页 · 点击目的港输入框/);assert.match(output,/组件<\/span><strong>目的港输入框/);assert.match(output,/原始控件 ID/);assert.match(output,/sf-pod/);assert.match(source,/details\.forEach\(node=>\{node\.hidden=true;\}\)/);assert.match(output,/操作位置/);assert.match(output,/页面标签/);assert.match(output,/运价/);assert.match(output,/账号管理/);assert.match(output,/技术信息/);assert.match(output,/客户端地址/);assert.match(output,/10\.0\.0\.9/);
  }
  {
    const f=fixture();const state=f.h.getState();
    const first=f.h.navigate('events');f.pending[0].resolve(summary);f.pending[1].resolve(timeline);await first;
    assert.match(f.element('at-main').innerHTML,/id="at-event-hide-admin" checked/);
    assert.match(f.pending[0].url,/hide_admin=1/);
    assert.match(f.pending[1].url,/hide_admin=1/);
    state.eventsOffset=20;
    f.element('admin-terminal-root').onchange({target:{id:'at-event-hide-admin',checked:false}});
    assert.equal(state.eventsOffset,0);
    assert.doesNotMatch(f.pending[2].url,/hide_admin=1/);
    assert.doesNotMatch(f.pending[3].url,/hide_admin=1/);
    f.pending[2].resolve(summary);f.pending[3].resolve(timeline);
    await new Promise(setImmediate);
    assert.doesNotMatch(f.element('at-main').innerHTML,/id="at-event-hide-admin" checked/);
    state.module='runtime';state.runtimeTab='users';
    const second=f.h.loadEvents();
    assert.doesNotMatch(f.pending[4].url,/hide_admin=1/);
    assert.doesNotMatch(f.pending[5].url,/hide_admin=1/);
    f.pending[4].resolve(summary);f.pending[5].resolve(timeline);await second;
    assert.match(f.element('at-main').innerHTML,/隐藏管理员记录/);
  }
  {
    const f=fixture();const state=f.h.getState();
    state.module='people';state.tab='activity';state.detail={user_id:'usr_sales',display_name:'销售测试',role:'sales'};state.personActivityFilters={days:'7',category:'query',q:'Ningbo'};state.personActivityOffset=20;
    const loaded=f.h.loadPersonActivity();assert.equal(f.pending.length,1);
    assert.match(f.pending[0].url,/user_id=usr_sales/);assert.match(f.pending[0].url,/days=7/);assert.match(f.pending[0].url,/category=query/);assert.match(f.pending[0].url,/q=Ningbo/);assert.match(f.pending[0].url,/offset=20/);
    f.pending[0].resolve({rows:[{event_id:'person_page',source:'activity',category:'access',action:'page_open',user_id:'usr_sales',display_name:'销售测试',role:'sales',actor_name:'销售测试',details:{page:'/'},client_ip:'10.0.0.8',created_at:'2026-10-29T14:20:00+08:00'}],total:21});await loaded;
    const output=f.element('at-person-activity').innerHTML;
    assert.match(output,/运价库首页/);assert.match(output,/共 21 条 · 第 2 页/);assert.match(output,/person-activity-prev/);
  }
  {
    const f=fixture();const state=f.h.getState();state.module='runtime';state.runtimeTab='api';
    const loaded=f.h.loadApiMonitor();assert.equal(f.pending.length,2);
    f.pending[0].resolve({requests:2,failures:1,users:1,average_ms:34});
    f.pending[1].resolve({rows:[{request_id:'r1',created_at:'2026-10-15T09:30:00+08:00',method:'POST',path:'/api/pending/approve',status_code:500,duration_ms:34,user_id:'usr_sales',role:'sales',display_name:'销售测试',client_ip:'10.0.0.8'}],total:1});await loaded;
    const output=f.element('at-main').innerHTML;
    assert.match(output,/用户行为/);assert.match(output,/接口调用/);assert.match(output,/POST/);assert.match(output,/api\/pending\/approve/);assert.match(output,/500/);assert.match(output,/失败调用/);
  }
  {
    const f=fixture();const state=f.h.getState();state.module='runtime';state.runtimeTab='health';
    const loaded=f.h.loadRuntimeHealth();f.pending[0].resolve({status:'ok',service:'online',uptime_seconds:3660,database:{connected:true,engine:'postgresql',probe_ms:12}});await loaded;
    const output=f.element('at-main').innerHTML;
    assert.match(output,/服务与数据库/);assert.match(output,/连接正常/);assert.match(output,/PostgreSQL/);assert.match(output,/1小时/);
  }
  {
    const f=fixture();await f.h.navigate('profile');
    assert.deepEqual(f.profileCalls,['profile','growth'],'admin profile must load growth after mounting the card');
  }
  {
    const f=fixture();f.h.getState().module='events';await f.h.enter();
    assert.equal(f.h.getState().module,'profile','opening account management must default to my account');
    assert.deepEqual(f.profileCalls,['profile','growth']);
  }
  console.log('PASS: navigation order/divider, simplified account file, rename control, stale requests');
}
run().catch(error=>{console.error(error);process.exitCode=1;});
