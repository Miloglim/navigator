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
      S.auth={user_id:'company-metadata-fixture',role:'sales',views:['sales']};
      S.role='sales';
      applyAccountAccess();
      $('auth-modal').hidden=true;
      switchRole('sales');
      $('sales-table-wrap').hidden=false;
      $('company-rate-results').hidden=false;
      $('sales-source-local').hidden=true;
      $('sf-ctype').value='';
      renderCompanyTask('company',{status:'complete',results:[{fresh:true,items:[{
        product_id:42,
        carrier_info:{carrier_code:'CULINES'},
        from_terminal_info:{terminal_en_name:'DALIAN'},
        to_terminal_info:{terminal_en_name:'CHITTAGONG'},
        valid_from:1790812800000,
        valid_to:1793491200000,
        trans_day:10,schedule_week:'周四',via_way_name:'直达',schedule_count:1,
        business_update_date:1791535440000,
        wonUser:{userName:'王嘉欣',branchShortName:'经济舱',dingAccount:'wang-jiaxin'},
        product_price:[
          {price_unit:'20GP',currency_code:'USD',show_price:2675},
          {price_unit:'40HQ',currency_code:'USD',show_price:3450},
        ],
      }]}]});
      setSalesSourceCollapsed('company',false);
    });

    const update=page.locator('#company-rate-company .company-updated-cell');
    const operator=page.locator('#company-rate-company .company-operator-link');
    const carrierCell=page.locator('#company-rate-company td[data-label="承运人"]');
    const scheduleCell=page.locator('#company-rate-company td[data-label="班期"]');
    assert.equal(await update.count(),1,'internal inquiry renders one business update cell');
    assert((await update.innerText()).includes('10-09')&&(await update.innerText()).includes('16:44'));
    assert.equal(await update.evaluate(node=>getComputedStyle(node).fontWeight),'700','business update time matches local rate time emphasis');
    assert(await update.evaluate(node=>node.dataset.label==='更新时间'));
    assert.equal(await operator.count(),1,'internal inquiry renders the operator contact link');
    assert.equal((await operator.innerText()).trim(),'王嘉欣','operator cell shows only the contact name');
    assert.equal(await operator.getAttribute('href'),'dingtalk://dingtalkclient/action/sendmsg?dingtalk_id=wang-jiaxin');
    assert.equal(await operator.getAttribute('title'),'通过钉钉联系 王嘉欣（公司组：经济舱）');
    assert.equal((await carrierCell.innerText()).trim(),'CULINES','carrier code remains fully readable');
    assert.equal(await carrierCell.getAttribute('title'),'CULINES');
    const carrierLayout=await carrierCell.evaluate(node=>({whiteSpace:getComputedStyle(node).whiteSpace,
      clientWidth:node.clientWidth,scrollWidth:node.scrollWidth}));
    assert.notEqual(carrierLayout.whiteSpace,'nowrap','non-port fields may wrap instead of truncating');
    assert(carrierLayout.scrollWidth<=carrierLayout.clientWidth+1,'carrier code is not clipped');
    assert.equal((await scheduleCell.innerText()).trim(),'最快10天/周四\n直达 · 共1个船期');
    const routeCell=page.locator('#company-rate-company .company-route-cell');
    const routeLines=(await routeCell.locator('.company-route-line').allInnerTexts()).map(text=>text.replace(/\s+/g,' ').trim());
    assert.deepEqual(routeLines,['DALIAN','CHITTAGONG'],'origin and destination render as two stacked field lines without labels: '+JSON.stringify(routeLines));
    const routeLineBoxes=await routeCell.locator('.company-route-line').evaluateAll(nodes=>nodes.map(node=>node.getBoundingClientRect().toJSON()));
    assert(routeLineBoxes.length===2&&routeLineBoxes[1].top>=routeLineBoxes[0].bottom-1,'destination must render below origin, not beside it');
    assert.equal(await page.locator('#company-rate-company .company-operator-branch').count(),0,'organization subtitle is not rendered below operator');

    await page.locator('#company-rate-company .sales-disclosure').click();
    const detailHeader=await page.locator('#company-rate-company .company-detail-header').innerText();
    assert(detailHeader.includes('10-09'));
    assert(detailHeader.includes('王嘉欣'));
    assert(/运输方式：\s*DIRECT/.test(detailHeader),'company via_way_name is normalized into transport mode: '+detailHeader);
    assert(!detailHeader.includes('经济舱'),'detail does not render company organization as a visible subtitle');
    const detailAlignment=await page.evaluate(()=>{
      const metas=Array.from(document.querySelectorAll('#company-rate-company .company-detail-meta'));
      const labels=metas.map(meta=>meta.querySelector('strong')?.getBoundingClientRect().top).filter(value=>value!=null);
      const updateValue=metas.find(meta=>meta.querySelector('strong')?.textContent.includes('更新时间'))?.querySelector('.sales-validity');
      return {labelTopSpread:Math.max(...labels)-Math.min(...labels),updateDirection:getComputedStyle(updateValue).flexDirection,updateHeight:updateValue.getBoundingClientRect().height};
    });
    assert(detailAlignment.labelTopSpread<=2,`detail labels are not baseline aligned: ${JSON.stringify(detailAlignment)}`);
    assert.equal(detailAlignment.updateDirection,'row','detail update date and time stay on one line');
    assert(detailAlignment.updateHeight<24,`detail update time wraps into multiple lines: ${JSON.stringify(detailAlignment)}`);

    for(const width of [1440,1200,390]){
      await page.setViewportSize({width,height:900});
      const layout=await page.evaluate(()=>{
        const table=document.querySelector('#company-rate-company .company-rate-table');
        const operator=document.querySelector('#company-rate-company .company-operator-link');
        const pod=table.querySelector('.company-route-cell');
        const updated=table.querySelector('.company-updated-cell');
        return {
          pageOverflow:document.documentElement.scrollWidth>innerWidth+1,
          tableOverflow:table.scrollWidth>table.clientWidth+1,
          operatorVisible:operator.getBoundingClientRect().width>0&&getComputedStyle(operator).visibility==='visible',
          rowDisplay:getComputedStyle(document.querySelector('#company-rate-company .qrow')).display,
          widths:Object.fromEntries(Array.from(table.querySelectorAll('thead th')).map(th=>[(th.innerText.trim().split('\n')[0]||'选择'),Math.round(th.getBoundingClientRect().width)])),
          podClipped:pod.scrollWidth>pod.clientWidth+1,
          updateClipped:updated.scrollWidth>updated.clientWidth+1,
        };
      });
      assert(!layout.pageOverflow,`page overflows at ${width}px`);
      assert(layout.operatorVisible,`operator contact is not visible at ${width}px`);
      if(width>840){
        assert(!layout.tableOverflow,`internal inquiry table must not scroll horizontally at ${width}px: ${JSON.stringify(layout.widths)}`);
        assert(layout.widths['起运港 / 目的港']>=110,`combined port column is compressed: ${JSON.stringify(layout.widths)}`);
        assert(layout.widths['更新时间']>=58&&layout.widths['更新时间']<=115&&layout.widths['起运港 / 目的港']>layout.widths['更新时间'],`update column is out of balance: ${JSON.stringify(layout.widths)}`);
        assert(!layout.podClipped&&!layout.updateClipped,`compact columns must not clip fields: ${JSON.stringify(layout)}`);
      }
      if(width===390) assert.equal(layout.rowDisplay,'grid','mobile internal inquiry uses the stacked row layout');
      await page.screenshot({path:`.work/company-inquiry-metadata-${width}.png`,fullPage:true});
    }
    assert.deepEqual(errors,[]);
    console.log('PASS: internal inquiry carries business update time and operator contact link.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
