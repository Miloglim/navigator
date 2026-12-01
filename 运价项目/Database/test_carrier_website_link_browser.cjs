const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');

const BASE = 'http://127.0.0.1:8795/';
const html = fs.readFileSync('web/index.html', 'utf8');
assert.ok(html.includes('<th title="点击船司名称可打开官网">船司</th>'), 'sales rate header keeps the carrier-link tooltip with a compact label');

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport:{width:1280,height:800}});
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route(BASE, route => route.fulfill({contentType:'text/html', body:html}));
    await page.route('**/api/**', route => {
      const pathname = new URL(route.request().url()).pathname;
      if (pathname === '/api/master') {
        return route.fulfill({json:{ok:true,ports:[],carriers:[{n:'TRL',c:'TRL',e:'TRITON',a:'',u:'http://www.tritonshipping.cn/'}],routes:[],senders:[],carrierFreq:[],senderFreq:[]}});
      }
      return route.fulfill({json:{ok:true,data:{rows:[],groups:[],total:0},rows:[],groups:[],total:0}});
    });
    await page.goto(BASE, {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => typeof carrierWebsite === 'function');

    const delayedMaster = await page.evaluate(async () => {
      masterDataLoaded=false; masterDataLoading=false; S.carrierList=[];
      const host=document.createElement('div');
      host.innerHTML='<b>'+carrierWebsite('TRL')+'</b>';
      document.body.appendChild(host);
      const before=host.querySelector('b').firstElementChild;
      await loadMasterData();
      const after=host.querySelector('a');
      const result={
        beforeTag:before?.tagName.toLowerCase(),
        afterTag:after?.tagName.toLowerCase()||'',
        afterHref:after?.getAttribute('href')||'',
      };
      host.remove();
      return result;
    });
    assert.deepEqual(delayedMaster,{beforeTag:'span',afterTag:'a',afterHref:'http://www.tritonshipping.cn/'});

    const result = await page.evaluate(() => {
      const render = website => {
        S.carrierList = [{n:'TRL',u:website}];
        const host=document.createElement('div'); host.innerHTML=carrierWebsite('TRL');
        const link=host.querySelector('a');
        return link ? {tag:'a',href:link.getAttribute('href'),target:link.target,rel:link.rel,referrerpolicy:link.referrerPolicy,text:link.textContent} : {tag:'span',text:host.textContent};
      };
      return {
        http:render('http://www.tritonshipping.cn/'),
        https:render('https://www.example.com/'),
        unsafe:render('javascript:alert(1)'),
      };
    });
    assert.deepEqual(result.http,{tag:'a',href:'http://www.tritonshipping.cn/',target:'_blank',rel:'noopener noreferrer',referrerpolicy:'no-referrer',text:'TRL'});
    assert.equal(result.https.tag,'a');
    assert.equal(result.https.href,'https://www.example.com/');
    assert.deepEqual(result.unsafe,{tag:'span',text:'TRL'});
    console.log('PASS: delayed master data hydrates existing carrier placeholders; configured HTTP and HTTPS carrier websites render as isolated external links.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;});
