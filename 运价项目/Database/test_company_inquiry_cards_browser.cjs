const {chromium}=require('playwright');
const assert=require('assert');
const fs=require('fs');

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    fs.mkdirSync('.work',{recursive:true});
    const page=await browser.newPage({viewport:{width:1440,height:900}});
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'networkidle'});
    await page.evaluate(()=>{
      window.__detailGrowthEvents=[];
      window.__originalEnqueueInteraction=window.enqueueInteraction;
      window.enqueueInteraction=event=>{
        if(event?.component==='sales_rate_detail')window.__detailGrowthEvents.push(event);
        else window.__originalEnqueueInteraction(event);
      };
    });
    await page.evaluate(()=>{
      S.auth={user_id:'company-card-fixture',role:'sales',views:['sales']};
      S.role='sales';
      applyAccountAccess();
      $('auth-modal').hidden=true;
      $('tutorial-launch').hidden=true;
      switchRole('sales');
      $('sales-table-wrap').hidden=false;
      $('company-rate-results').hidden=false;
      $('sales-source-local').hidden=true;
      $('sf-ctype').value='';
      const base={
        carrier_info:{carrier_code:'MAERSK'},
        line_code:'ASAS2',
        from_terminal_info:{terminal_en_name:'SHANGHAI'},
        to_terminal_info:{terminal_en_name:'CALLAO'},
        trans_day:45,schedule_week:'周五',via_way_name:'直达',schedule_count:1,
        valid_from:1796112000000,valid_to:1796630400000,
        business_update_date:1791535440000,
        wonUser:{userName:'王嘉欣',branchShortName:'经济舱',dingAccount:'wang-jiaxin'},
      };
      renderCompanyTask('company',{status:'complete',results:[{fresh:true,items:[
        {...base,product_id:42,business_update_date:1796108100000,etd_list:[{cutoffDate:4,openDate:6,remark:'洋一'}],product_price:[
          {price_unit:'20GP',currency_code:'USD',show_price:4500},
          {price_unit:'40GP',currency_code:'USD',show_price:4802},
          {price_unit:'40HC',currency_code:'USD',show_price:4802},
          {price_unit:'NOR',currency_code:'USD',show_price:4329},
        ],comments_list:[{productId:42,comments:'Price subject to space confirmation',commentsSchedule:[{schedule:5,line_code:'ASAS2'}]}]},
        {...base,product_id:43,business_update_date:1791535440000,trans_day:42,schedule_week:'',etd_list:[{displayText:'6开'}],product_price:[
          {price_unit:'20GP',currency_code:'USD',show_price:4302},
          {price_unit:'40HC',currency_code:'USD',show_price:4900},
        ],comments_list:[{productId:43,comments:'Cheapest valid sailing',commentsSchedule:[{schedule:5}]}]},
        {...base,product_id:44,trans_day:20,valid_from:1767225600000,valid_to:1769904000000,product_price:[
          {price_unit:'20GP',currency_code:'USD',show_price:1000},
        ],comments_list:[{productId:44,comments:'Expired cheapest sailing'}]},
        {...base,product_id:45,line_code:'ASAS3',carrier_info:{carrier_code:'MSC'},trans_day:16,schedule_week:'周六 / 周四 / 周一 / 周五 / 周三 / 周二 / 周日',schedule_count:5,product_price:[
          {price_unit:'20GP',currency_code:'USD',show_price:4700},
        ],comments_list:[{productId:45,comments:'Another grouped sailing'}]},
      ]}]});
      setSalesSourceCollapsed('company',false);
    });
    assert.equal(await page.evaluate(()=>companyEtdText({etd_list:[{cutoffTime:'2026-12-04',startTime:'2026-12-06',terminalName:'洋一'}]})),'4截 6开(洋一)','alternate company ETD keys normalize without object text');

    const card=page.locator('#company-rate-company .cq-card').first();
    assert.equal(await card.count(),1,'first grouped internal-inquiry card renders');
    assert.equal(await page.locator('#company-rate-company .cq-card').count(),2,'both grouped cards render');
    const headerGap=await page.evaluate(()=>{
      const header=document.querySelector('#company-rate-company .cq-header').getBoundingClientRect();
      const card=document.querySelector('#company-rate-company .cq-card').getBoundingClientRect();
      return Math.round(card.top-header.bottom);
    });
    assert(headerGap>=5,`first inquiry card is separated from the header: ${headerGap}px`);
    const text=await card.innerText();
    assert(text.includes('SHANGHAI')&&text.includes('CALLAO'));
    assert(text.includes('42 天/周五\n直达\n共1个船期'),'main card uses the cheapest valid sailing with three stable lines: '+text);
    assert(text.includes('$4302'),'main card shows the cheapest valid price row');
    assert(!text.includes('预计开船日'),'the sailing-date field is removed');
    assert(!text.includes('保价'),'redundant guaranteed-price badge is removed');
    assert(!text.includes('全部船期'),'the schedule tab label is removed');
    assert(!text.includes('USD'),'USD text is omitted from card prices');
    assert.equal(await card.locator('.cq-tag,.cq-tabs,.cq-cur,.cq-btn').count(),0,'removed card decorations do not render');

    const align=await page.evaluate(()=>{
      const card=document.querySelector('#company-rate-company .cq-card');
      const pick=selector=>card.querySelector(selector);
      const centers=['.cq-carrier','.cq-route','.cq-schedule','.cq-validity','.cq-price-col','.cq-owner'].map(selector=>{
        const rect=pick(selector).getBoundingClientRect();return rect.top+rect.height/2;
      });
      return {
        carrierAlign:getComputedStyle(pick('.cq-carrier')).textAlign,
        routeAlign:getComputedStyle(pick('.cq-route')).textAlign,
        scheduleAlign:getComputedStyle(pick('.cq-schedule')).textAlign,
        validityAlign:getComputedStyle(pick('.cq-validity')).textAlign,
        carrierWeight:Number(getComputedStyle(pick('.cq-carrier')).fontWeight),
        routeWeight:Number(getComputedStyle(pick('.cq-route')).fontWeight),
        validityWeight:Number(getComputedStyle(pick('.cq-validity')).fontWeight),
        headerAlign:getComputedStyle(document.querySelector('#company-rate-company .cq-header')).textAlign,
        verticalSpread:Math.max(...centers)-Math.min(...centers),
        subVerticalAlign:getComputedStyle(card.querySelector('.cq-sub td')).verticalAlign,
        detailBackground:getComputedStyle(card.querySelector('.cq-sub-detail-row > td')).backgroundColor,
        detailPanelBackground:getComputedStyle(card.querySelector('.cq-sub-detail-row .cq-detail')).backgroundColor,
      };
    });
    for(const key of ['carrierAlign','routeAlign','scheduleAlign','validityAlign','headerAlign']) assert.equal(align[key],'center',`${key} must be centered: ${JSON.stringify(align)}`);
    for(const key of ['carrierWeight','routeWeight','validityWeight']) assert(align[key]>=700,`${key} must be bold: ${JSON.stringify(align)}`);
    assert(align.verticalSpread<=2,`main card fields are not vertically centered: ${JSON.stringify(align)}`);
    assert.equal(align.subVerticalAlign,'middle','expanded quote fields are vertically centered');
    assert.equal(align.detailBackground,'rgb(248, 250, 252)','expanded detail row matches the other lists gray surface');
    assert.equal(align.detailPanelBackground,'rgba(0, 0, 0, 0)','expanded detail block sits directly on the gray row');
    const headerSync=await page.evaluate(()=>{
      const table=document.createElement('table');
      table.className='data-table';
      table.innerHTML='<thead><tr><th>运价库表头</th></tr></thead>';
      document.body.appendChild(table);
      const rate=getComputedStyle(table.querySelector('th'));
      const header=getComputedStyle(document.querySelector('#company-rate-company .cq-header'));
      const result={rateBackground:getComputedStyle(table.querySelector('thead')).backgroundColor,headerBackground:header.backgroundColor,rateColor:rate.color,headerColor:header.color,rateSize:rate.fontSize,headerSize:header.fontSize,rateWeight:rate.fontWeight,headerWeight:header.fontWeight};
      table.remove();
      return result;
    });
    assert.equal(headerSync.headerBackground,headerSync.rateBackground,'inquiry header background matches the rate library header');
    assert.equal(headerSync.headerColor,headerSync.rateColor,'inquiry header text color matches the rate library header');
    assert.equal(headerSync.headerSize,headerSync.rateSize,'inquiry header font size matches the rate library header');
    assert.equal(headerSync.headerWeight,headerSync.rateWeight,'inquiry header font weight matches the rate library header');
    const truncation=await page.evaluate(()=>{
      const cards=Array.from(document.querySelectorAll('#company-rate-company .cq-card'));
      const line=cards[1].querySelector('.cq-schedule .company-schedule-line');
      const style=getComputedStyle(line);
      return {heights:cards.map(card=>Math.round(card.querySelector('.cq-main').getBoundingClientRect().height)),whiteSpace:style.whiteSpace,overflow:style.overflow,textOverflow:style.textOverflow,clipped:line.scrollWidth>line.clientWidth,title:line.parentElement.title,routeTitle:cards[1].querySelector('.cq-route').title};
    });
    assert.deepEqual(truncation.heights,[74,74],'all main inquiry rows keep the same fixed height');
    assert.equal(truncation.whiteSpace,'nowrap','long schedule content stays on one line');
    assert.equal(truncation.overflow,'hidden');
    assert.equal(truncation.textOverflow,'ellipsis');
    assert(truncation.clipped,'long schedule content is visibly truncated');
    assert(truncation.title.includes('周六 / 周四 / 周一 / 周五'),'schedule hover keeps the full content');
    assert(truncation.routeTitle.includes('SHANGHAI')&&truncation.routeTitle.includes('CALLAO'),'route hover keeps the full origin and destination');
    const sortable=await page.locator('#company-rate-company .company-card-sort-head').count();
    assert.equal(sortable,8,'carrier, validity, five prices and operator headers are sortable');
    const carrierSort=page.locator('#company-rate-company .cq-h-carrier');
    assert.equal(await carrierSort.getAttribute('aria-sort'),'ascending');
    const sortAlignment=await carrierSort.locator('button').evaluate(button=>{
      const b=button.getBoundingClientRect(),a=button.querySelector('.sales-sort-arrow').getBoundingClientRect(),range=document.createRange();range.selectNodeContents(button);const r=range.getBoundingClientRect();
      return {align:getComputedStyle(button).alignItems,justify:getComputedStyle(button).justifyContent,vertical:Math.abs((a.top+a.height/2)-(b.top+b.height/2)),horizontal:Math.abs((r.left+r.width/2)-(b.left+b.width/2))};
    });
    assert.equal(sortAlignment.align,'center');
    assert.equal(sortAlignment.justify,'center');
    assert(sortAlignment.vertical<=1&&sortAlignment.horizontal<=1,`sort label and icon are centered: ${JSON.stringify(sortAlignment)}`);
    await carrierSort.locator('button').click();
    assert.equal(await carrierSort.getAttribute('aria-sort'),'descending');
    assert((await page.locator('#company-rate-company .cq-card').first().locator('.cq-carrier').innerText()).includes('MSC'),'carrier sorting reorders inquiry groups');
    await carrierSort.locator('button').click();
    assert.equal(await carrierSort.getAttribute('aria-sort'),'ascending');
    assert((await page.locator('#company-rate-company .cq-card').first().locator('.cq-carrier').innerText()).includes('MAERSK'),'second click restores default carrier order');
    const routeGap=await card.locator('.cq-route-lines b').evaluateAll(nodes=>Math.round(nodes[1].getBoundingClientRect().top-nodes[0].getBoundingClientRect().bottom));
    assert(routeGap>=0&&routeGap<=4,`origin and destination keep one compact line gap: ${routeGap}`);

    const moreButton=card.locator('.cq-ops .sales-disclosure');
    assert.equal((await moreButton.innerText()).replace(/\s+/g,' ').trim(),'▸ 更多运价','main card exposes only the group expander');
    assert.equal(await card.locator('.cq-ops [data-company-detail],.cq-ops .quote-pick').count(),0,'the synthetic main row has no per-entry detail or quote-selection attribute');
    assert.equal(await moreButton.getAttribute('aria-expanded'),'false');
    await moreButton.click();
    assert.equal(await moreButton.getAttribute('aria-expanded'),'true');
    assert(await card.locator('.cq-sub').isVisible(),'more schedules expand inline');
    assert.equal(await card.locator('.cq-sub tr[data-company-entry]').count(),3,'expanded rows are the real quote entries');
    assert.equal(await card.locator('.cq-sub-detail-row').count(),3,'each real entry owns a detail row');
    assert.equal(await card.locator('.cq-sub-detail-row:visible').count(),0,'all per-entry details start collapsed');
    assert.equal(await card.locator('.cq-sub thead').count(),0,'expanded rows do not repeat the header');
    const lastEntryBorder=await card.locator('.cq-sub tr[data-company-entry]').last().locator('td').first().evaluate(node=>getComputedStyle(node).borderBottomWidth);
    assert.equal(lastEntryBorder,'0px','the final real entry does not duplicate the card bottom border');
    const updateStamp=(await card.locator('.cq-sub tr[data-company-entry]').first().locator('td').nth(1).innerText()).replace(/\s+/g,' ').trim();
    assert.equal(updateStamp,'12-01 14:55 更新','expanded rows default to newest business update first');
    const updateOrder=await card.locator('.cq-sub tr[data-company-entry] td:nth-child(2)').allInnerTexts();
    assert(updateOrder[0].includes('12-01 14:55')&&updateOrder.slice(1).every(text=>text.includes('10-09 16:44')),'expanded real entries stay sorted newest update first: '+JSON.stringify(updateOrder));
    const mainSchedule=(await card.locator('.cq-schedule').innerText()).trim();
    const subSchedule=(await card.locator('.cq-sub tr[data-company-entry]').first().locator('.company-schedule-cell').innerText()).trim();
    assert.equal(mainSchedule.split('\n').length,3,'main inquiry schedule keeps its three-line summary');
    assert.equal(subSchedule,'45 天/周五/直达\n共1个船期','real quote schedule uses the compact two-line wrapping rule');
    assert.equal(await card.locator('.cq-sub tr[data-company-entry]').first().locator('.company-schedule-line').first().evaluate(node=>getComputedStyle(node).fontSize),'11px','real quote schedule uses the smaller font');
    const fieldFonts=await card.evaluate(node=>{
      const row=node.querySelector('.cq-sub tr[data-company-entry]');
      const size=selector=>getComputedStyle(node.querySelector(selector)).fontSize;
      const rowSize=selector=>getComputedStyle(row.querySelector(selector)).fontSize;
      return {mainValidity:size('.cq-validity'),mainPrice:size('.cq-price'),mainOwner:size('.cq-owner'),subUpdate:rowSize('.company-update-stamp'),subValidity:rowSize('td:nth-child(4) .sales-validity'),subPrice:rowSize('.cq-price'),subOwner:rowSize('td:nth-child(10)')};
    });
    assert.equal(fieldFonts.subUpdate,'12px','expanded update time keeps the main field size');
    assert.equal(fieldFonts.subValidity,fieldFonts.mainValidity,'expanded validity keeps the main field size');
    assert.equal(fieldFonts.subPrice,fieldFonts.mainPrice,'expanded price keeps the main price size');
    assert.equal(fieldFonts.subOwner,fieldFonts.mainOwner,'expanded operator keeps the main field size');
    assert.notEqual(await card.locator('.cq-sub').evaluate(node=>getComputedStyle(node).boxShadow),'none','expanded rows use the standard dropdown shadow');
    const columnAlignment=await page.evaluate(()=>{
      const card=document.querySelector('#company-rate-company .cq-card');
      const row=card.querySelector('.cq-sub tr[data-company-entry]');
      const main=[card.querySelector('.cq-schedule'),card.querySelector('.cq-validity'),...card.querySelectorAll('.cq-price-col'),card.querySelector('.cq-owner')];
      const sub=[row.children[2],row.children[3],...Array.from(row.children).slice(4,9),row.children[9]];
      const delta=main.map((node,index)=>{const a=node.getBoundingClientRect(),b=sub[index].getBoundingClientRect();return {left:Math.round(a.left-b.left),right:Math.round(a.right-b.right)};});
      const center=node=>{const r=node.getBoundingClientRect();return r.left+r.width/2;};
      return {delta,carrierCenterDelta:Math.round(center(card.querySelector('.cq-carrier'))-center(row.children[0])),routeCenterDelta:Math.round(center(card.querySelector('.cq-route'))-center(row.children[1])),mainHeight:Math.round(card.querySelector('.cq-main').getBoundingClientRect().height),subHeight:Math.round(row.getBoundingClientRect().height)};
    });
    assert(columnAlignment.delta.every(item=>Math.abs(item.left)<=3&&Math.abs(item.right)<=3),`expanded fields align with the main card columns: ${JSON.stringify(columnAlignment)}`);
    assert(Math.abs(columnAlignment.carrierCenterDelta)<=2&&Math.abs(columnAlignment.routeCenterDelta)<=2,`selection and update columns align with carrier and route: ${JSON.stringify(columnAlignment)}`);
    assert(columnAlignment.subHeight<columnAlignment.mainHeight,`expanded quote rows are tighter than the main row: ${JSON.stringify(columnAlignment)}`);
    const actionAlignment=await card.evaluate(node=>{
      const more=node.querySelector('.cq-ops .sales-disclosure').getBoundingClientRect();
      const detail=node.querySelector('.cq-sub .sales-disclosure').getBoundingClientRect();
      return {moreRight:Math.round(more.right),detailRight:Math.round(detail.right)};
    });
    assert(Math.abs(actionAlignment.moreRight-actionAlignment.detailRight)<=1,`more-rates and detail buttons share the same right edge: ${JSON.stringify(actionAlignment)}`);
    const moreStyle=await page.evaluate(()=>{
      const card=document.querySelector('#company-rate-company .cq-card');
      const pick=node=>{const s=getComputedStyle(node);return {background:s.backgroundColor,border:s.borderColor,color:s.color,height:s.height,fontSize:s.fontSize,fontWeight:s.fontWeight};};
      return {more:pick(card.querySelector('.cq-ops .sales-disclosure')),detail:pick(card.querySelector('.cq-sub .sales-disclosure'))};
    });
    assert.deepEqual(moreStyle.more,moreStyle.detail,'more-rates button uses the same disclosure style as detail');
    const fontSync=await page.evaluate(()=>{
      const inquiry=document.querySelector('#company-rate-company .cq-td');
      const host=document.createElement('div');
      host.id='rate-font-fixture';
      host.innerHTML='<table class="data-table sales-rate-table sales-source-rate-table"><tbody><tr class="qrow"><td>Shanghai</td><td>Santos</td></tr></tbody></table>';
      document.querySelector('#view-sales').appendChild(host);
      const rate=host.querySelector('td');
      const a=getComputedStyle(inquiry),b=getComputedStyle(rate);
      const result={inquirySize:a.fontSize,rateSize:b.fontSize,inquiryFamily:a.fontFamily,rateFamily:b.fontFamily};
      host.remove();
      return result;
    });
    assert.equal(fontSync.rateSize,fontSync.inquirySize,'rate entries use the inquiry font size');
    assert.equal(fontSync.rateFamily,fontSync.inquiryFamily,'rate entries use the inquiry font family');
    assert.equal(await card.locator('.cq-sub .quote-pick').count(),3,'only real quote entries are selectable');
    assert.equal(await card.locator('.cq-sub th', {hasText:'预计开船日'}).count(),0,'expanded entries do not show the sailing-date field');
    const subStyle=await card.locator('.cq-sub-body').evaluate(node=>({background:getComputedStyle(node).backgroundColor,align:getComputedStyle(node.querySelector('td')).textAlign}));
    assert.equal(subStyle.background,'rgb(248, 250, 252)','expanded schedules use a softer gray surface');
    assert.equal(subStyle.align,'center','expanded schedule fields are centered');
    assert(!(await card.locator('.cq-sub').innerText()).includes('USD'));

    const detailButtons=card.locator('.cq-sub .sales-disclosure');
    assert.equal(await detailButtons.count(),3,'each real entry keeps its own detail action');
    const secondDetailTarget=await detailButtons.nth(1).getAttribute('data-company-detail');
    const firstDetailTarget=await detailButtons.nth(0).getAttribute('data-company-detail');
    await detailButtons.nth(1).click();
    assert.equal(await detailButtons.nth(1).getAttribute('aria-expanded'),'true');
    assert.deepEqual(await page.evaluate(()=>window.__detailGrowthEvents.map(event=>event.target)),['company-card:'+secondDetailTarget],'opening an internal detail awards once');
    assert.equal(await card.locator('.cq-sub-detail-row:visible').count(),1,'only one entry detail can be open');
    assert(await card.locator('.cq-sub-detail-row').nth(1).locator('.company-inquiry-detail').isVisible(),'the open detail stays directly below its own entry');
    assert((await card.locator('.cq-sub-detail-row').nth(1).locator('.cq-detail').innerText()).includes('Cheapest valid sailing'));
    assert.equal(await card.locator('.cq-sub-detail-row').nth(1).locator('.company-inquiry-detail').evaluate(node=>getComputedStyle(node).backgroundColor),'rgb(255, 255, 255)','detail card reuses the previous white component surface');
    assert.equal(await card.locator('.cq-sub-detail-row').nth(1).locator('.sales-detail-terms-card').evaluate(node=>getComputedStyle(node).backgroundColor),'rgb(238, 245, 252)','detail card starts with the same pale-blue terms card as other lists');
    const termsLayout=await card.locator('.cq-sub-detail-row').nth(1).locator('.sales-detail-terms-card').evaluate(node=>({columns:getComputedStyle(node.querySelector('.sales-detail-terms')).gridTemplateColumns.split(' ').length,height:Math.round(node.getBoundingClientRect().height),rowPadding:getComputedStyle(node.querySelector('.sales-detail-terms > div')).paddingTop}));
    assert.equal(termsLayout.columns,2,'inquiry key information keeps the previous two-column layout');
    assert(termsLayout.height<100,`inquiry key information card remains compact: ${JSON.stringify(termsLayout)}`);
    assert.equal(termsLayout.rowPadding,'2px','inquiry key information rows use tight padding');
    const detail=card.locator('.cq-sub-detail-row').nth(1);
    const systemTrigger=detail.locator('.detail-system-trigger');
    assert.equal(await systemTrigger.count(),1,'detail exposes one system-info trigger');
    assert.equal(await detail.locator('.detail-system-popover').isHidden(),true,'system info starts collapsed');
    assert(!(await detail.innerText()).includes('来源信息')&&!(await detail.innerText()).includes('条目 ID'),'body no longer repeats system information');
    await systemTrigger.hover();
    assert(await detail.locator('.detail-system-popover').isVisible(),'hovering the exclamation shows system information');
    const systemText=await detail.locator('.detail-system-popover').innerText();
    assert(systemText.includes('来源系统')&&systemText.includes('产品 ID')&&systemText.includes('条目 ID'),'system popover contains source and entry identifiers: '+systemText);
    await detail.screenshot({path:'.work/company-system-info-popover.png'});
    assert.notEqual(await card.locator('.cq-sub-detail-row').nth(1).evaluate(node=>getComputedStyle(node.querySelector('td')).boxShadow),'none','expanded detail row keeps the standard top and bottom shadow');
    await detailButtons.nth(0).click();
    assert.equal(await card.locator('.cq-sub-detail-row:visible').count(),1,'opening another entry closes the previous detail');
    assert.deepEqual(await page.evaluate(()=>window.__detailGrowthEvents.map(event=>event.target)),['company-card:'+secondDetailTarget,'company-card:'+firstDetailTarget],'switching details awards the newly opened detail');
    assert(await card.locator('.cq-sub-detail-row').nth(1).isHidden(),'the previous entry detail row is hidden');
    assert((await card.locator('.cq-sub-detail-row').nth(0).locator('.cq-detail').innerText()).includes('Price subject to space confirmation'),'each entry loads its own detail payload');
    await detailButtons.nth(0).click();
    assert.equal(await card.locator('.cq-sub-detail-row:visible').count(),0,'clicking the same detail button closes its row');
    assert.deepEqual(await page.evaluate(()=>window.__detailGrowthEvents.map(event=>event.target)),['company-card:'+secondDetailTarget,'company-card:'+firstDetailTarget],'closing a detail does not award experience');

    const secondCard=page.locator('#company-rate-company .cq-card').nth(1);
    const firstMore=card.locator('.cq-ops .sales-disclosure');
    const secondMore=secondCard.locator('.cq-ops .sales-disclosure');
    await secondMore.click();
    assert(await card.locator('.cq-sub').isHidden(),'opening another main group closes the previous group');
    assert(await secondCard.locator('.cq-sub').isVisible(),'the newly selected main group stays open');
    assert.equal(await firstMore.getAttribute('aria-expanded'),'false');
    assert.equal(await secondMore.getAttribute('aria-expanded'),'true');
    assert.equal(await card.locator('.cq-sub-detail-row:visible').count(),0,'switching main group closes its entry details');
    await firstMore.click();
    assert(await secondCard.locator('.cq-sub').isHidden(),'only one main group can stay expanded');
    assert(await card.locator('.cq-sub').isVisible(),'the selected main group reopens');
    await detailButtons.nth(1).click();

    await page.screenshot({path:'.work/company-inquiry-cards-1440.png',fullPage:true});
    await page.setViewportSize({width:390,height:900});
    const mobile=await page.evaluate(()=>{
      const card=document.querySelector('#company-rate-company .cq-card');
      return {
        pageOverflow:document.documentElement.scrollWidth>innerWidth+1,
        cardVisible:card.getBoundingClientRect().width>0,
        grid:Array.from(getComputedStyle(card.querySelector('.cq-tds')).gridTemplateColumns.split(' ')),
        fields:Array.from(card.querySelectorAll('.cq-tds > *'),node=>{const rect=node.getBoundingClientRect();return {cls:node.className,text:node.innerText.trim(),left:Math.round(rect.left),top:Math.round(rect.top),width:Math.round(rect.width),height:Math.round(rect.height)}}),
      };
    });
    assert(!mobile.pageOverflow,`mobile page overflows: ${JSON.stringify(mobile)}`);
    assert(mobile.cardVisible,`mobile card stays visible: ${JSON.stringify(mobile)}`);
    assert(mobile.fields.every(field=>field.width>0&&field.height>0),`mobile card fields collapse: ${JSON.stringify(mobile.fields)}`);
    const cardRight=await card.evaluate(node=>node.getBoundingClientRect().right);
    assert(mobile.fields.every(field=>field.left+field.width<=cardRight+1),`mobile card fields overflow horizontally: ${JSON.stringify({cardRight,fields:mobile.fields})}`);
    for(const expected of ['MAERSK','SHANGHAI','CALLAO','42 天/周五','起 12-01','$4302','王嘉欣']) {
      assert(mobile.fields.some(field=>field.text.includes(expected)),`mobile card lost ${expected}: ${JSON.stringify(mobile.fields)}`);
    }
    await card.screenshot({path:'.work/company-inquiry-card-mobile.png'});
    await page.screenshot({path:'.work/company-inquiry-cards-390.png',fullPage:true});
    assert.deepEqual(errors,[]);
    console.log('PASS: internal-inquiry cards match the centered, three-line schedule and disclosure patterns.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
