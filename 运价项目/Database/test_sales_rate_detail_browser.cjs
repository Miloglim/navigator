const {chromium}=require('playwright');
const assert=require('assert');
const fs=require('fs');

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    fs.mkdirSync('.work',{recursive:true});
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'networkidle'});
    await page.evaluate(()=>{
      S.auth={user_id:'fixture',role:'sales',views:['sales']};
      S.role='sales';
      applyAccountAccess();
      $('auth-modal').hidden=true;
      switchRole('sales');
      S.sales.tab='rates';
      const q={entry_id:'rate-42',product_id:42,pol:'SHANGHAI',pod:'SANTOS',carrier:'CMA',
        service_name:'SEAS2',destination_terminal:'SANTOS',validity_raw:'10.22-10.31',
        free_days:'14',transit_days:'38',dead_freight:'USD 100',source_group:'华南运价群',
        sender:'航管',freight_usd:'2800',cab:{'40HQ/HC':'3800'},message_text:'SHANGHAI - SANTOS\nUSD 2800/3800',remark:'Subject to space'};
      S.sales.groups=[{current:q,history:[]}];
      $('sales-table-wrap').hidden=false;
      $('table-container').innerHTML='<table class="sales-rate-table"><tbody><tr class="qrow" data-did="0-c"><td><button class="sales-disclosure" data-did="0-c" data-open="0" aria-expanded="false" onclick="toggleDetail(this)">详情</button></td></tr>'+detailRow(q,0,false,'0-c')+'</tbody></table>';
    });
    await page.locator('#table-container .sales-disclosure').click();
    const detail=page.locator('#table-container .sales-local-rate-detail');
    const summary=page.locator('#table-container .qrow[data-did="0-c"]');
    assert(await detail.isVisible(),'local rate detail opens');
    assert(!(await summary.evaluate(node=>node.classList.contains('detail-open'))),'opening detail does not color the summary row');
    const markedRates=await detail.locator('.detail-raw pre mark').evaluateAll(nodes=>nodes.map(node=>node.textContent.trim()));
    assert(markedRates.includes('2800')&&markedRates.includes('3800'),'source message highlights the rate amounts for this item');
    const sections=await detail.locator('.company-detail-body > .company-detail-section, .company-detail-body > .sales-detail-terms-card').evaluateAll(nodes=>nodes.map(node=>node.className));
    assert(sections.findIndex(name=>name.includes('sales-detail-terms-card'))<sections.findIndex(name=>name.includes('detail-raw')),'route-service block stays above the original message');
    assert(!sections.some(name=>name.includes('sales-rate-source')),'source metadata is removed from the detail body');
    assert(await detail.locator('.company-detail-header').count()===1,'local detail has the same summary header as company rates');
    for(const width of [1440,390]) {
      await page.setViewportSize({width,height:900});
      const result=await detail.evaluate(node=>{
        const top=node.querySelector('.sales-detail-terms-card');
        const systemTrigger=node.querySelector('.detail-system-trigger');
        return {topBackground:getComputedStyle(top).backgroundColor,
          systemTriggerVisible:Boolean(systemTrigger&&systemTrigger.getBoundingClientRect().width>0),
          overflow:node.scrollWidth>node.clientWidth+1};
      });
      assert.equal(result.topBackground,'rgb(238, 245, 252)','route-service block keeps its existing blue background');
      assert(result.systemTriggerVisible,`system-info trigger stays visible at ${width}px`);
      assert(!result.overflow,`local rate detail overflows at ${width}px`);
      await detail.screenshot({path:`.work/local-rate-detail-${width}.png`});
    }
    assert((await detail.innerText()).includes('SHANGHAI - SANTOS'),'source message remains visible');
    assert((await detail.innerText()).includes('Subject to space'),'remark remains visible');
    assert(!(await detail.innerText()).includes('来源信息')&&!(await detail.innerText()).includes('条目 ID'),'system metadata stays out of the detail body');
    await detail.locator('.detail-system-trigger').hover();
    assert(await detail.locator('.detail-system-popover').isVisible(),'system metadata appears on hover');
    assert((await detail.locator('.detail-system-popover').innerText()).includes('来源群'),'system popover includes source details');
    await detail.locator('.company-detail-close').click();
    assert(await page.locator('#table-container .drow').isHidden(),'local summary header closes its detail');

    await page.evaluate(()=>{
      S.sales.tab='space';
      S.sales.openKey=null;
      S.sales.rows=[{content_key:'space-row-1',pol:'SHANGHAI',pod:'SANTOS',carrier:'CMA',vessel_voyage:'SEAS2',container_type:'40HQ/HC',entry_id:'space-1',price_usd:'5200',message_text:'SHANGHAI - SANTOS USD 5200'}];
      renderSalesTable();
    });
    const flatRow=page.locator('#table-container .sales-space-result-row');
    await flatRow.locator('.sales-space-detail-button').click();
    const markedSpaceRate=await page.locator('#table-container .sales-flat-detail .detail-raw pre mark').evaluateAll(nodes=>nodes.map(node=>node.textContent.trim()));
    assert(markedSpaceRate.includes('5200'),'space detail highlights its price in the source message');
    const spaceDetail=page.locator('#table-container .sales-flat-detail');
    assert.equal(await spaceDetail.locator('.detail-system-trigger').count(),1,'space detail exposes the system-info trigger');
    assert(!(await spaceDetail.innerText()).includes('来源群')&&!(await spaceDetail.innerText()).includes('条目 ID'),'space detail body hides repeated system fields');

    await page.evaluate(()=>{
      S.sales.tab='rates';
      S.sales.groups=[
        {current:{content_key:'single-port',carrier:'CUL',pol:'Shanghai',pod:'Sokhna',pol_matches:['Shanghai'],pod_matches:['Sokhna'],cab:{'20GP':'4600','40HQ/HC':'6600'},message_time:'2026-10-30T17:07:00+08:00'},history:[]},
        {current:{content_key:'multi-port',carrier:'CUL',pol:'South China',pod:'Sokhna',pol_matches:['Shekou','Yantian'],pod_matches:['Sokhna'],cab:{'20GP':'4600','40HQ/HC':'6600'},message_time:'2026-10-30T17:07:00+08:00'},history:[]},
      ];
      renderSalesFolded();
    });
    assert.equal(await page.locator('#table-container .sales-rate-table thead th').nth(1).innerText(),'船司',
      'local rate table identifies the clickable carrier column');
    assert.equal(await page.locator('#table-container .sales-rate-table thead th').nth(2).innerText(),'起运港');
    assert.equal(await page.locator('#table-container .sales-rate-table thead th').nth(3).innerText(),'目的港');
    assert.equal(await page.locator('#table-container .qrow td').nth(1).getAttribute('data-label'),'船司',
      'responsive carrier label matches the table heading');
    const ports=await page.locator('#table-container .qrow').evaluateAll(rows=>rows.map(row=>{
      const pol=row.querySelector('.sales-pol-cell'),pod=row.querySelector('.sales-pod-cell');
      return {key:row.dataset.did,pol:pol.querySelector('.sales-route-name').textContent.trim(),pod:pod.querySelector('.sales-route-name').textContent.trim(),
        separate:pol.getBoundingClientRect().right<=pod.getBoundingClientRect().left+1,
        matches:Array.from(pol.querySelectorAll('.sales-port-matches'),node=>node.textContent.trim())};
    }));
    assert.deepEqual(ports.map(row=>[row.key,row.pol,row.pod,row.separate]),[
      ['0-c','Shanghai','Sokhna',true],['1-c','South China','Sokhna',true]
    ],'origin and destination render as separate columns');
    assert.deepEqual(ports[1].matches,['Shekou/Yantian'],'matched ports remain visible below the origin port');

    await page.setViewportSize({width:1267,height:900});
    await page.evaluate(()=>{
      S.auth.role='superadmin';
      S.sales.feedbackEnabled=false;
      S.sales.rateGroupMode='carrier';
      S.sales.rateGroupOpen.clear();
      S.sales.rateGroupOpen.add('carrier:cma\u0001general');
      S.sales.groups=[{current:{content_key:'group-layout',carrier:'CMA',pol:'Ningbo',pod:'Buenaventura',
        etd:'2026-11-16',valid_from:'2026-11-10',valid_to:'2026-11-16',
        cab:{'20GP':'5150','40HQ/HC':'5400','40GP':'5400','40NOR':'4200','45HQ/HC':''},
        message_time:'2026-11-10T14:54:00+08:00'},history:[]}];
      renderSalesFolded();
    });
    const groupLayout=await page.locator('#table-container .sales-rate-group-detail-table').evaluate(table=>{
      const cells=Array.from(table.querySelectorAll('.qrow > td.price'));
      const headers=Array.from(table.querySelectorAll('th.sales-rate-price-head'));
      const rects=cells.map(cell=>cell.getBoundingClientRect());
      const wrap=table.closest('.sales-rate-group-detail-wrap');
      return {
        count:cells.length,
        values:cells.map(cell=>cell.textContent.trim()),
        overlaps:rects.some((rect,index)=>index<rects.length-1&&rect.right>rects[index+1].left+1),
        clipped:cells.some(cell=>cell.scrollWidth>cell.clientWidth+1),
        narrow:rects.some(rect=>rect.width<60),
        headerClipped:headers.some(cell=>cell.scrollWidth>cell.clientWidth+1),
        detailBackground:getComputedStyle(wrap).backgroundColor,
        wrapPadding:getComputedStyle(wrap).padding,
        wrapLeftInset:Math.round(table.getBoundingClientRect().left-wrap.getBoundingClientRect().left),
        wrapRightInset:Math.round(wrap.getBoundingClientRect().right-table.getBoundingClientRect().right),
        headerBackground:getComputedStyle(table.querySelector('thead')).backgroundColor,
        rowBackground:getComputedStyle(table.querySelector('.qrow > td')).backgroundColor
      };
    });
    assert.equal(groupLayout.count,5,'carrier group detail shows every selected container type');
    assert.deepEqual(groupLayout.values,['$5150','$5400','$5400','$4200','–'],'each container price stays in its own column');
    assert(!groupLayout.overlaps,'carrier group detail price columns do not overlap');
    assert(!groupLayout.clipped,'carrier group detail prices are not clipped');
    assert(!groupLayout.narrow,'carrier group detail price columns keep a readable width: '+JSON.stringify(groupLayout));
    assert(!groupLayout.headerClipped,'carrier group detail price headings are fully visible');
    assert.notEqual(groupLayout.detailBackground,'rgba(0, 0, 0, 0)','carrier group detail has a distinct dark surface');
    assert.notEqual(groupLayout.headerBackground,groupLayout.rowBackground,'carrier group detail header is darker than its rows');
    assert.equal(groupLayout.wrapPadding,'0px','carrier group detail table fills its inner border without padding');
    assert(groupLayout.wrapLeftInset<=3&&groupLayout.wrapRightInset<=1,'carrier group detail table stays flush with its bordered container');
    await page.locator('#table-container .sales-rate-group-detail-table').screenshot({path:'.work/sales-rate-group-layout-1267.png'});

    await page.evaluate(()=>{
      S.sales.rateGroupMode=null;
      S.sales.feedbackEnabled=true;
      S.sales.groups=[{current:{content_key:'normal-layout',carrier:'CMA',pol:'Shekou',pod:'Buenaventura',
        etd:'2026-11-16',valid_from:'2026-11-10',valid_to:'2026-11-16',
        cab:{'20GP':'5150','40HQ/HC':'5400','40GP':'5400','40NOR':'4200','45HQ/HC':''},
        message_time:'2026-11-10T14:54:00+08:00'},history:[]}];
      renderSalesFolded();
    });
    const normalLayout=await page.locator('#table-container .sales-source-rate-table:not(.sales-rate-group-table)').evaluate(table=>{
      const prices=Array.from(table.querySelectorAll('.qrow > td.price'));
      const headers=Array.from(table.querySelectorAll('th.sales-rate-price-head'));
      const action=table.querySelector('.qrow > td.sales-action-column');
      const actions=Array.from(action.querySelectorAll('button')).filter(button=>!button.hidden);
      const tableRect=table.getBoundingClientRect(),actionRect=action.getBoundingClientRect();
      return {
        priceOverlaps:prices.some((cell,index)=>index<prices.length-1&&cell.getBoundingClientRect().right>prices[index+1].getBoundingClientRect().left+1),
        priceClipped:prices.some(cell=>cell.scrollWidth>cell.clientWidth+1),
        headerClipped:headers.some(cell=>cell.scrollWidth>cell.clientWidth+1),
        actionInsideTable:actionRect.right<=tableRect.right+1,
        actionsInsideCell:actions.every(button=>button.getBoundingClientRect().right<=actionRect.right+1),
        actionCount:actions.length
      };
    });
    assert(!normalLayout.priceOverlaps,'normal rate table price columns do not overlap');
    assert(!normalLayout.priceClipped,'normal rate table prices are not clipped');
    assert(!normalLayout.headerClipped,'normal rate table container headings are fully visible');
    assert(normalLayout.actionInsideTable,'normal rate table action column stays inside the table boundary');
    assert(normalLayout.actionsInsideCell,'normal rate table detail and correction actions stay inside the action column');
    assert(normalLayout.actionCount>=2,'normal rate table exposes both detail and correction actions');
    await page.locator('#table-container .sales-source-rate-table:not(.sales-rate-group-table)').screenshot({path:'.work/sales-rate-normal-layout-1267.png'});
    console.log('PASS: local rate and space details highlight their price amounts in the source message.');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
