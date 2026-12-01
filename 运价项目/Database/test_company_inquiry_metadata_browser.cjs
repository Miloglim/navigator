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

    const operator=page.locator('#company-rate-company .cq-owner .company-operator-link');
    const carrierCell=page.locator('#company-rate-company .cq-carrier');
    const scheduleCell=page.locator('#company-rate-company .cq-schedule');
    assert.equal(await operator.count(),1,'internal inquiry renders the operator contact link');
    assert.equal((await operator.innerText()).trim(),'王嘉欣','operator cell shows only the contact name');
    assert.equal(await operator.getAttribute('href'),'dingtalk://dingtalkclient/action/sendmsg?dingtalk_id=wang-jiaxin');
    assert.equal(await operator.getAttribute('title'),'通过钉钉联系 王嘉欣（公司组：经济舱）');
    assert.equal((await carrierCell.innerText()).trim(),'CULINES','carrier code remains fully readable');
    assert.equal(await carrierCell.evaluate(node=>getComputedStyle(node).textAlign),'center','carrier field is centered');
    assert.equal((await scheduleCell.innerText()).trim(),'10 天/周四\n直达\n共1个船期');
    const routeCell=page.locator('#company-rate-company .cq-route');
    const routeLines=(await routeCell.locator('b').allInnerTexts()).map(text=>text.replace(/\s+/g,' ').trim());
    assert.deepEqual(routeLines,['DALIAN','CHITTAGONG'],'origin and destination render as two stacked field lines without labels: '+JSON.stringify(routeLines));
    const routeLineBoxes=await routeCell.locator('b').evaluateAll(nodes=>nodes.map(node=>node.getBoundingClientRect().toJSON()));
    assert(routeLineBoxes.length===2&&routeLineBoxes[1].top>=routeLineBoxes[0].bottom-1,'destination must render below origin, not beside it');
    assert.equal(await page.locator('#company-rate-company .company-operator-branch').count(),0,'organization subtitle is not rendered below operator');

    await page.locator('#company-rate-company .cq-ops .sales-disclosure').click();
    await page.locator('#company-rate-company .cq-sub .sales-disclosure').click();
    const detailHeader=await page.locator('#company-rate-company .company-detail-header').innerText();
    assert(detailHeader.includes('10-09'));
    assert(detailHeader.includes('王嘉欣'));
    assert(/运输方式\s*DIRECT/.test(await page.locator('#company-rate-company .sales-detail-terms-card').innerText()),'company via_way_name is normalized into the standard terms card');
    assert(!detailHeader.includes('经济舱'),'detail does not render company organization as a visible subtitle');
    const detailAlignment=await page.evaluate(()=>{
      const metas=Array.from(document.querySelectorAll('#company-rate-company .company-detail-meta'));
      const labels=metas.map(meta=>meta.querySelector('strong')?.getBoundingClientRect().top).filter(value=>value!=null);
      const updateValue=document.querySelector('#company-rate-company .company-update-inline');
      return {labelTopSpread:Math.max(...labels)-Math.min(...labels),updateDisplay:getComputedStyle(updateValue).display,updateHeight:updateValue.getBoundingClientRect().height};
    });
    assert(detailAlignment.labelTopSpread<=2,`detail labels are not baseline aligned: ${JSON.stringify(detailAlignment)}`);
    assert.equal(detailAlignment.updateDisplay,'inline','detail header update stays on one line');
    assert(detailAlignment.updateHeight<20,`detail header update remains single-line: ${JSON.stringify(detailAlignment)}`);

    for(const width of [1440,1200,390]){
      await page.setViewportSize({width,height:900});
      const layout=await page.evaluate(()=>{
        const card=document.querySelector('#company-rate-company .cq-card');
        const operator=document.querySelector('#company-rate-company .cq-owner .company-operator-link');
        const route=card.querySelector('.cq-route');
        const prices=Array.from(card.querySelectorAll('.cq-price-col'));
        const cardRect=card.getBoundingClientRect();
        return {
          pageOverflow:document.documentElement.scrollWidth>innerWidth+1,
          operatorVisible:operator.getBoundingClientRect().width>0&&getComputedStyle(operator).visibility==='visible',
          cardDisplay:getComputedStyle(card.querySelector('.cq-tds')).display,
          routeWidth:Math.round(route.getBoundingClientRect().width),
          priceWidths:prices.map(node=>Math.round(node.getBoundingClientRect().width)),
          fieldsInside:Array.from(card.querySelectorAll('.cq-tds > *')).every(node=>{const rect=node.getBoundingClientRect();return rect.left>=cardRect.left-1&&rect.right<=cardRect.right+1}),
        };
      });
      assert(!layout.pageOverflow,`page overflows at ${width}px`);
      assert(layout.operatorVisible,`operator contact is not visible at ${width}px`);
      assert(layout.fieldsInside,`internal inquiry fields escape the card at ${width}px: ${JSON.stringify(layout)}`);
      if(width>840){
        assert.equal(layout.cardDisplay,'flex');
        assert(layout.routeWidth>=70,`route field is compressed: ${JSON.stringify(layout)}`);
        assert(new Set(layout.priceWidths).size<=2,`price fields lose equal alignment: ${JSON.stringify(layout)}`);
      }
      if(width===390) assert.equal(layout.cardDisplay,'grid','mobile internal inquiry uses a stable card grid');
      await page.screenshot({path:`.work/company-inquiry-metadata-${width}.png`,fullPage:true});
    }
    assert.deepEqual(errors,[]);
    console.log('PASS: internal inquiry carries business update time and operator contact link.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
