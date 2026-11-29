(() => {
  'use strict';

  const topics = {
    rates: {
      label: '运价教程',
      subtitle: '跟着页面完成一次查价',
      steps: [
        { targets:['#sf-pol','#sf-pod'], fallback:'#filter-panel', label:'起运港与目的港', title:'先确定运输范围', body:'起运港和目的港是主要查询条件。点击输入框后从候选港口中选择。' },
        { target:'#filter-panel .sales-carrier-route', fallback:'#filter-panel', label:'船司与航线', title:'需要精确结果时再补充条件', body:'可以继续选择船司和航线。留空表示不按这些字段限制。' },
        { target:'.sales-ctype-filter', fallback:'#filter-panel', label:'柜型多选', title:'柜型可以多选', body:'结果只显示所选的柜型价格。进入报价表时，也只带入所选柜型的可用价格。', note:'船司线上查价组件有自己的单柜型设置。' },
        { target:'#sales-query-submit', fallback:'.sales-query-actions', label:'查询按钮', title:'提交当前条件', body:'设置完成后点击查询。查询会产生三种条目来源：群聊运价、内询单和可选的船司线上查价。' },
        { target:'#sales-source-local', fallback:'#table-container', label:'钉钉群聊运价', title:'先看群聊运价', body:'这是已收录来源群中的报价。重点核对船司、港口、所选柜型价格和有效期。' },
        { target:'#company-rate-company', fallback:'#company-rate-results', label:'内询单', title:'内询单由公司接口返回', body:'有起运港和目的港后，系统会自动查询内询单。它和群聊运价分别显示，便于交叉比较。' },
        { target:'#company-realtime-controls', fallback:'#company-source-controls', label:'船司线上查价', title:'线上查价是独立查询', body:'展开后单独填写船司、柜型、ETD 和重量，再点击查询船司价格。' },
        { target:'#table-container thead', fallback:'#table-container', label:'可排序表头', title:'表头可以排序', body:'点击可排序表头：第一次升序，第二次降序，第三次恢复默认。箭头显示当前排序方向。' },
        { target:'.sales-disclosure', fallback:'#table-container', label:'详情入口', title:'详情总览', body:'展开详情可以查看本条报价的来源和补充信息。具体字段按实际业务需要核对。' },
        { target:'.sales-feedback-button', fallback:'#table-container', label:'修改订正', title:'发现错误可以订正', body:'从报价行的铅笔入口发起修订，填写正确值并确认提交；修订会留下记录。' },
        { target:'.carrier-link', fallback:'#table-container', label:'船司官网', title:'虚线船司可以打开官网', body:'船司名称带虚线时表示已配置官网，点击会在新窗口打开；无虚线则暂无官网入口。' },
        { target:'.quote-pick', fallback:'#table-container', label:'选入报价表', title:'勾选进入报价表', body:'勾选条目后，运价会进入运价表，舱位会进入舱位表。' }
      ]
    },
    groups: {
      label: '来源群教程',
      subtitle: '理解来源范围与更新时间',
      steps: [
        { target:'#table-container', label:'来源群列表', title:'这里是报价来源群', body:'来源群列表展示当前采集覆盖的群，以及每个群的区域、最近更新时间和收录条数。' },
        { target:'.sales-source-history', fallback:'#table-container', label:'历史选择', title:'常用群可以快速返回', body:'最近进入过的群会保留在上方。点击历史项可直接回到该群范围。' },
        { target:'.sales-source-filter', fallback:'#table-container', label:'区域筛选', title:'按区域缩小群列表', body:'区域可以多选；一个都不选表示显示全部区域。' },
        { target:'.sales-source-card', fallback:'#table-container', label:'来源群卡片', title:'点击群卡片进入范围查询', body:'进入某个来源群后，销售查询会限定为这个群中的报价。' },
        { target:'.sales-source-enter', fallback:'.sales-source-card', label:'进入筛选', title:'群范围会显示在结果上方', body:'进入群范围后，结果标题下方会显示“群聊筛选中”和群名。' },
        { target:'#sales-group-scope', fallback:'.sales-source-card', label:'清除群范围', title:'红色×只清除群范围', body:'点击群名旁的红色×退出群聊筛选，其他港口、柜型和日期条件会保留。' },
        { target:'.source-group-legend', fallback:'#table-container', label:'更新时间提示', title:'颜色表示更新时间', body:'黄色表示满 1 天未更新，红色表示满 3 天未更新；它提示采集新鲜度，不代表条目已经失效。' }
      ]
    },
    quote: {
      label: '报价表教程',
      subtitle: '从选入条目到复制发送',
      steps: [
        { target:'#cat-tabs [data-tab="quote"]', label:'报价表页签', title:'报价表在这里', body:'在运价或舱位结果中勾选条目后，可以切换到报价表继续整理。' },
        { target:'#quote-table-page', label:'报价表工作区', title:'编辑与预览在同一页', body:'上半部分是报价操作，下面是对应的运价表和舱位表。' },
        { target:'#quote-table-page .quote-main-actions', fallback:'#quote-table-page', label:'表格操作', title:'先认识顶部操作', body:'这里管理合并、复制尺寸、默认格式和最终复制。' },
        { target:'#quote-table-page .quote-editor-section, #quote-table-page .quote-single-editor', fallback:'#quote-table-page', label:'报价表格', title:'字段可以直接编辑', body:'点击价格、港口、船期和备注单元格即可修改，离开单元格后自动保存。' },
        { target:'#quote-table-page .quote-field-row th[data-quote-col-id]', fallback:'#quote-table-page', label:'列工具', title:'整列工具跟随鼠标', body:'鼠标进入某列任意单元格时，表头会显示添加、隐藏、删除和拖动工具。' },
        { target:'#quote-table-page .quote-merge-toggle', fallback:'#quote-table-page .quote-main-actions', label:'自动合并', title:'自动合并相邻相同内容', body:'开启后只改变显示和复制效果，不修改原始字段。' },
        { target:'#quote-table-page [data-quote-library-open]', fallback:'#quote-table-page .quote-main-actions', label:'历史与模板', title:'历史和模板分开管理', body:'历史用于恢复最近编辑内容，模板用于重复使用固定格式。' },
        { target:'#quote-table-page button[onclick="copyQuotation()"]', fallback:'#quote-table-page .quote-main-actions', label:'复制报价表', title:'检查后复制到邮件', body:'确认字段和备注后复制报价表，再粘贴到邮件或聊天窗口。' }
      ]
    }
  };

  let state = null;
  const root = () => document.getElementById('tutorial-root');
  const app = () => document.querySelector('.app');
  const visible = element => Boolean(element && element.isConnected && element.getClientRects().length && getComputedStyle(element).visibility !== 'hidden');

  function resolve(step) {
    const selectors = step.targets || (step.target ? [step.target] : []);
    let elements = selectors.map(selector => document.querySelector(selector)).filter(visible);
    if (!elements.length) elements = (step.fallback ? [document.querySelector(step.fallback)] : []).filter(visible);
    if (!elements.length) elements = [document.querySelector('#view-sales')].filter(Boolean);
    return elements;
  }

  function targetRect(elements) {
    const rects = elements.map(element => element.getBoundingClientRect()).filter(rect => rect.width && rect.height);
    if (!rects.length) return {left:innerWidth/2-80,top:innerHeight/2-40,width:160,height:80,right:innerWidth/2+80,bottom:innerHeight/2+40};
    const left=Math.max(8,Math.min(...rects.map(rect=>rect.left))-5);
    const top=Math.max(8,Math.min(...rects.map(rect=>rect.top))-5);
    const right=Math.min(innerWidth-8,Math.max(...rects.map(rect=>rect.right))+5);
    const bottom=Math.min(innerHeight-8,Math.max(...rects.map(rect=>rect.bottom))+5);
    return {left,top,right,bottom,width:Math.max(1,right-left),height:Math.max(1,bottom-top)};
  }

  function markup() {
    return `<div class="tutorial-overlay"><div class="tutorial-blocker" data-tutorial-blocker></div><div class="tutorial-focus" data-tutorial-focus><span class="tutorial-focus-label" data-tutorial-label></span></div><aside class="tutorial-tooltip" data-tutorial-tooltip role="dialog" aria-modal="true" aria-labelledby="tutorial-title" aria-describedby="tutorial-copy"><div class="tutorial-tooltip-head"><span class="tutorial-tooltip-kicker">PAGE GUIDE</span><span class="tutorial-tooltip-step" data-tutorial-step></span><button type="button" class="icon-only" data-tutorial-action="close" aria-label="退出教程">×</button></div><h2 id="tutorial-title"></h2><p id="tutorial-copy"></p><div class="tutorial-tooltip-note" hidden></div><div class="tutorial-progress"></div><div class="tutorial-tooltip-foot"><button type="button" data-tutorial-action="prev">上一步</button><button type="button" class="primary" data-tutorial-action="next">下一步</button></div></aside></div>`;
  }

  function place(step, elements) {
    if(!state)return;
    const focus=root().querySelector('[data-tutorial-focus]');
    const tooltip=root().querySelector('[data-tutorial-tooltip]');
    if(!focus||!tooltip)return;
    const rect=targetRect(elements);
    focus.style.left=rect.left+'px'; focus.style.top=rect.top+'px'; focus.style.width=rect.width+'px'; focus.style.height=rect.height+'px';
    root().querySelector('[data-tutorial-label]').textContent=step.label||'';
    if(innerWidth<=700){tooltip.dataset.placement='bottom';return;}
    const width=340,gap=18;
    let left,top=Math.max(12,Math.min(rect.top,innerHeight-330)),placement='right';
    if(rect.right+gap+width<=innerWidth-12) left=rect.right+gap;
    else if(rect.left-gap-width>=12){left=rect.left-gap-width;placement='left';}
    else{left=Math.min(innerWidth-width-12,Math.max(12,rect.left));top=rect.bottom+gap;placement='bottom';if(top+300>innerHeight-12)top=Math.max(12,rect.top-300-gap);}
    tooltip.dataset.placement=placement; tooltip.style.left=left+'px'; tooltip.style.top=top+'px';
  }

  function render(index) {
    if(!state)return;
    const config=topics[state.topic];
    state.index=Math.max(0,Math.min(index,config.steps.length-1));
    const step=config.steps[state.index];
    const elements=resolve(step);
    const target=elements[0];
    target?.scrollIntoView({block:target.getBoundingClientRect().height>innerHeight*.68?'start':'center',inline:'nearest',behavior:state.instant?'auto':'smooth'});
    state.instant=false;
    const host=root();
    host.querySelector('#tutorial-title').textContent=step.title;
    host.querySelector('#tutorial-copy').textContent=step.body;
    const note=host.querySelector('.tutorial-tooltip-note');
    note.hidden=!step.note; note.textContent=step.note||'';
    host.querySelector('[data-tutorial-step]').textContent=`${state.index+1} / ${config.steps.length}`;
    host.querySelector('[data-tutorial-action="prev"]').disabled=state.index===0;
    host.querySelector('[data-tutorial-action="next"]').textContent=state.index===config.steps.length-1?'完成教程':'下一步';
    host.querySelector('.tutorial-progress').innerHTML=config.steps.map((_,i)=>`<i class="${i<state.index?'done':i===state.index?'current':''}"></i>`).join('');
    requestAnimationFrame(()=>place(step,resolve(step)));
  }

  function close(completed=false) {
    if(!state)return;
    const before=state; state=null;
    const host=root(); if(host){host.hidden=true;host.innerHTML='';}
    document.body.classList.remove('tutorial-open');
    const page=app(); if(page){page.inert=false;page.removeAttribute('inert');}
    if(completed&&typeof before.onComplete==='function')before.onComplete(before.topic);
    window.dispatchEvent(new CustomEvent('navigator:tutorial-close',{detail:{topic:before.topic,completed}}));
    before.opener?.focus?.();
  }

  function complete(){if(!state)return;const topic=state.topic;close(true);window.dispatchEvent(new CustomEvent('navigator:tutorial-complete',{detail:{topic}}));}

  function open(topic,options={}) {
    const config=topics[topic],host=root(); if(!config||!host)return false;
    if(state)close(false);
    state={topic,index:0,opener:options.opener||document.activeElement,onComplete:options.onComplete,instant:true};
    host.hidden=false;host.innerHTML=markup();document.body.classList.add('tutorial-open');
    const page=app();if(page){page.inert=true;page.setAttribute('inert','');}
    render(0);
    requestAnimationFrame(()=>host.querySelector('[data-tutorial-action="next"]')?.focus());
    return true;
  }

  document.addEventListener('click',event=>{
    if(!state)return;
    const action=event.target.closest?.('[data-tutorial-action]');
    if(!action)return;
    event.preventDefault();
    const kind=action.dataset.tutorialAction;
    if(kind==='close')close(false);
    else if(kind==='prev')render(state.index-1);
    else if(kind==='next')state.index===topics[state.topic].steps.length-1?complete():render(state.index+1);
  });

  document.addEventListener('keydown',event=>{
    if(!state)return;
    if(event.key==='Escape'){event.preventDefault();close(false);}
    else if(event.key==='ArrowRight'){event.preventDefault();state.index===topics[state.topic].steps.length-1?complete():render(state.index+1);}
    else if(event.key==='ArrowLeft'){event.preventDefault();render(state.index-1);}
  });

  const reposition=()=>{if(!state)return;const step=topics[state.topic].steps[state.index];place(step,resolve(step));};
  window.addEventListener('resize',reposition);
  window.addEventListener('scroll',reposition,true);
  document.getElementById('tutorial-root')?.addEventListener('wheel',event=>{if(!state)return;event.preventDefault();window.scrollBy({top:event.deltaY,left:event.deltaX,behavior:'auto'});requestAnimationFrame(reposition);},{passive:false});

  window.NavigatorTutorials=Object.freeze({open,close,complete,hasTopic:topic=>Boolean(topics[topic])});
})();
