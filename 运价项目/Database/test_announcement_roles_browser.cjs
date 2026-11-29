const {chromium}=require('playwright');
const assert=require('assert');

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1280,height:800}});
    await page.goto('http://127.0.0.1:8795/',{waitUntil:'domcontentloaded'});
    const visibility=await page.evaluate(()=>{
      const roles={
        sales:{views:['sales','account'],role:'sales'},
        operator:{views:['sales','ops','account'],role:'operator'},
        admin:{views:['sales','ops','config','account','monitor'],role:'admin'},
        superadmin:{views:['sales','ops','config','account','monitor'],role:'superadmin'},
      };
      const result={};
      for(const [name,user] of Object.entries(roles)){
        S.auth={user_id:'fixture-'+name,display_name:name,...user};
        S.role='sales';
        applyAccountAccess();
        result[name]={
          announcementVisible:!document.querySelector('#cat-tabs [data-tab="dyn"]').hidden,
          announcementAllowed:canOpenSalesTab('dyn'),
          routesVisible:!document.querySelector('#cat-tabs [data-tab="updates"]').hidden,
          routesAllowed:canOpenSalesTab('updates'),
        };
      }
      result.order=Array.from(document.querySelectorAll('#cat-tabs button')).filter(button=>!button.hidden).map(button=>button.dataset.tab);
      return result;
    });
    for (const role of ['sales','operator']) {
      assert.equal(visibility[role].announcementVisible,true,`${role} can see announcements`);
      assert.equal(visibility[role].announcementAllowed,true,`${role} can open announcements`);
      assert.equal(visibility[role].routesVisible,false,`${role} cannot see my routes`);
      assert.equal(visibility[role].routesAllowed,false,`${role} cannot open my routes`);
    }
    for (const role of ['admin','superadmin']) {
      assert.equal(visibility[role].announcementVisible,true,`${role} can see announcements`);
      assert.equal(visibility[role].announcementAllowed,true);
      assert.equal(visibility[role].routesVisible,false,`${role} keeps my routes as a hidden compatibility entry`);
      assert.equal(visibility[role].routesAllowed,true);
    }
    const downgraded = await page.evaluate(()=>{
      S.auth={user_id:'fixture-admin',display_name:'admin',role:'admin',views:['sales','ops','config','account','monitor']};
      S.role='sales';
      applyAccountAccess();
      document.querySelectorAll('#cat-tabs button').forEach(button=>button.classList.toggle('active',button.dataset.tab==='updates'));
      S.auth={user_id:'fixture-sales',display_name:'sales',role:'sales',views:['sales','account']};
      applyAccountAccess();
      return {
        updatesHidden:document.querySelector('#cat-tabs [data-tab="updates"]').hidden,
        ratesActive:document.querySelector('#cat-tabs [data-tab="rates"]').classList.contains('active'),
        tab:S.sales.tab,
      };
    });
    assert.deepEqual(downgraded,{updatesHidden:true,ratesActive:true,tab:'rates'});
    assert.deepEqual(visibility.order,['rates','quote','group','dyn','space']);
    console.log('PASS: sales tabs follow common then function order; announcements stay public and my-routes remains a hidden compatibility entry.');
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
