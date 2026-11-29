const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright');

const BASE = 'http://127.0.0.1:8795/';
const output = path.join(__dirname, '.work');
const html = fs.readFileSync(path.join(__dirname, 'web/index.html'));
const weekly = [
  {
    id: 'weekly-latam', title: '拉美航线周报｜南美西 · 南美东 · 墨西哥',
    routes: ['南美西','南美东','墨西哥','加勒比','中美洲'], tags: ['航线周报','拉美航线'],
    groups: ['华南-拉美','天津拉美询价群','青岛拉美运价（海外）'],
    images: ['latam-01.png','latam-02.png','latam-03.png','latam-04.png','latam-05.png'],
  },
  {
    id: 'weekly-seasia', title: '东南亚航线周报｜泰国 · 越南 · 印尼 · 菲律宾',
    routes: ['东南亚','印东'], tags: ['航线周报','东南亚航线'],
    groups: ['东南亚航线-华南航销群','上海出口-东南亚航线-华东华南华北华中销售'],
    images: ['southeast-asia-01.png','southeast-asia-02.png','southeast-asia-03.png'],
  },
  {
    id: 'weekly-mee', title: '中东红海印巴欧地航线周报',
    routes: ['中东','红海','印巴','地中海','地东','欧基港'], tags: ['航线周报','中东印巴欧地'],
    groups: ['MESA-宁波中印红询价群','欧洲价格更新'],
    images: ['middle-east-europe-01.png','middle-east-europe-02.png','middle-east-europe-03.png'],
  },
  {
    id: 'weekly-th-my', title: '泰国 · 马来西亚站点航线周报',
    routes: ['东南亚','印巴','南美西','南美东','加勒比','地东','红海','澳新'], tags: ['航线周报','泰国马来西亚'],
    groups: ['YQN Overseas Unit / Thailand + Malaysia拉美沟通群'],
    images: ['thailand-malaysia-01.png','thailand-malaysia-02.png'],
  },
].map((row, index) => ({
  ...row,
  body_html: '<p><strong>本周速览</strong></p><ul><li>本周舱位与运价出现新的变化。</li><li>重点航线需要提前确认船期。</li><li>完整内容请按页查看原图。</li></ul>' + row.images.map((name, imageIndex) =>
    `<h3>第 ${imageIndex + 1} 页</h3><img src="/assets/notice-weekly/${name}" alt="${row.title} 第 ${imageIndex + 1} 页">`).join(''),
  target_groups: row.groups, target_routes: row.routes, group_name: '',
  author_id: 'notice-weekly-test', author_name: '航线资讯', avatar_id: null,
  created_at: `2026-11-02 10:0${3-index}:00`, updated_at: `2026-11-02 10:0${3-index}:00`,
  expires_on: null, pin_state: 'none', revision: index === 0 ? 2 : 1,
}));
const routes = [...new Set(weekly.flatMap(row => row.routes))];
const groups = [...new Set(weekly.flatMap(row => row.groups))];
const groupRegions = {
  '华南-拉美':'拉美', '天津拉美询价群':'拉美', '青岛拉美运价（海外）':'拉美',
  '东南亚航线-华南航销群':'东南亚', '上海出口-东南亚航线-华东华南华北华中销售':'东南亚',
  'MESA-宁波中印红询价群':'中印红', '欧洲价格更新':'欧洲',
  'YQN Overseas Unit / Thailand + Malaysia拉美沟通群':'拉美',
};
const tags = [...new Set(weekly.flatMap(row => row.tags))];

async function imageLayout(page, label) {
  await page.locator('.notice-weekly-details').evaluateAll(details => details.forEach(item => { item.open=true; }));
  await page.waitForFunction(() => Array.from(document.querySelectorAll('.notice-content img')).every(image => image.complete && image.naturalWidth > 0));
  const bodyListIndent = await page.locator('.notice-content ul').first().evaluate(list => parseFloat(getComputedStyle(list).paddingInlineStart));
  assert.ok(bodyListIndent >= 18, `${label}: expanded weekly bullets keep readable indentation`);
  const rows = await page.locator('.notice-content img').evaluateAll(images => images.map(image => {
    const rect = image.getBoundingClientRect();
    const content = image.closest('.notice-content');
    return {
      alt: image.alt,
      naturalRatio: image.naturalWidth / image.naturalHeight,
      displayRatio: rect.width / rect.height,
      width: rect.width,
      height: rect.height,
      contentWidth: content.clientWidth,
      objectFit: getComputedStyle(image).objectFit,
    };
  }));
  assert.equal(rows.length, 13, `${label}: all weekly source images render`);
  for (const image of rows) {
    assert.ok(Math.abs(image.naturalRatio - image.displayRatio) < .02, `${label}: ${image.alt} preserves its original aspect ratio`);
    assert.equal(image.objectFit, 'contain', `${label}: ${image.alt} must not crop`);
    assert.ok(image.width <= image.contentWidth + 1, `${label}: ${image.alt} fits its article width`);
    assert.ok(image.height >= 120, `${label}: ${image.alt} remains readable`);
  }
  assert.ok(new Set(rows.map(image => Math.round(image.height))).size > 1, `${label}: images are not forced to one fixed height`);
}

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    fs.mkdirSync(output, {recursive:true});
    const page = await browser.newPage({viewport:{width:1440,height:1000}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route(BASE, route => route.fulfill({contentType:'text/html; charset=utf-8', body:html}));
    for (const [name, type] of [['notices.js','text/javascript; charset=utf-8'],['notices.css','text/css; charset=utf-8'],['notice-icons.svg','image/svg+xml']]) {
      await page.route(`**/assets/${name}`, route => route.fulfill({contentType:type, body:fs.readFileSync(path.join(__dirname,'web',name))}));
    }
    await page.route('**/assets/notice-weekly/**', route => {
      const asset = path.join(__dirname, 'web/notice-weekly', path.basename(new URL(route.request().url()).pathname));
      return route.fulfill({contentType:'image/png', body:fs.readFileSync(asset)});
    });
    await page.route('**/api/**', route => {
      const request = new URL(route.request().url());
      if (request.pathname !== '/api/notices') return route.fulfill({json:{ok:false,error:'unexpected fixture request'}});
      const selectedRoutes = JSON.parse(request.searchParams.get('routes') || '[]');
      const selectedGroups = JSON.parse(request.searchParams.get('groups') || '[]');
      const tag = request.searchParams.get('tag') || '';
      const pending = request.searchParams.get('pending') === '1';
      const rows = pending ? [] : weekly.filter(row =>
        (!tag || row.tags.includes(tag)) &&
        (!selectedRoutes.length || row.target_routes.some(value => selectedRoutes.includes(value))) &&
        (!selectedGroups.length || row.target_groups.some(value => selectedGroups.includes(value))))
        .sort((a,b) => b.created_at.localeCompare(a.created_at));
      return route.fulfill({json:{ok:true,data:{rows,groups,group_regions:groupRegions,routes,tags,total:rows.length,expiry_supported:true}}});
    });

    await page.goto(BASE, {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => typeof S !== 'undefined');
    assert.equal(await page.locator('.notice-post').count(), 0, 'announcement view is not opened automatically');
    await page.evaluate(async () => {
      S.auth={user_id:'notice-layout-test',display_name:'公告管理员',role:'admin',views:['sales','ops','config','account','monitor']};
      S.role='sales';
      applyAccountAccess();
      document.getElementById('auth-modal').hidden=true;
      await setCatTab(document.querySelector('#cat-tabs [data-tab="dyn"]'));
    });
    await page.waitForFunction(() => typeof NOTICE_UI !== 'undefined' && NOTICE_UI.total === 4);
    assert.equal(await page.locator('.notice-post').count(), 4);
    assert.equal(await page.locator('.notice-summary-copy').count(), 4);
    const summaryCopy = page.locator('.notice-summary-copy').first();
    const summaryText = await summaryCopy.textContent();
    for (const text of ['本周舱位与运价出现新的变化','重点航线需要提前确认船期','完整内容请按页查看原图']) assert.ok(summaryText.includes(text), `summary keeps full information: ${text}`);
    const summaryFont = await summaryCopy.locator('p').evaluate(node => getComputedStyle(node).fontFamily);
    const titleFont = await page.locator('.notice-post h2').first().evaluate(node => getComputedStyle(node).fontFamily);
    assert.equal(summaryFont, titleFont, 'announcement body and title use the same font family');
    const authorLayout = await page.locator('.notice-post').first().evaluate(post => {
      const name=post.querySelector('.notice-author-main b').getBoundingClientRect();
      const time=post.querySelector('.notice-meta-row time').getBoundingClientRect();
      return {timeBelowName:time.top >= name.bottom - 1, hasUpdated:post.textContent.includes('已更新')};
    });
    assert.deepEqual(authorLayout, {timeBelowName:true, hasUpdated:false});
    const desktopGrid = await page.evaluate(() => ({
      columns:getComputedStyle(document.querySelector('.notice-weekly-grid')).gridTemplateColumns.split(' ').length,
      groupFilter:!!document.querySelector('[data-scope-context="filter"][data-scope-dimension="groups"]'),
      routeFilter:!!document.querySelector('[data-scope-context="filter"][data-scope-dimension="routes"]'),
      groupButtons:document.querySelectorAll('.notice-groups button').length,
    }));
    assert.deepEqual(desktopGrid, {columns:2, groupFilter:true, routeFilter:false, groupButtons:8});
    await page.screenshot({path:path.join(output,'notice-weekly-desktop.png'), fullPage:true});

    const groupFilter = page.locator('[data-scope-context="filter"][data-scope-dimension="groups"]');
    await groupFilter.locator('summary').click();
    await groupFilter.getByLabel('华南-拉美', {exact:true}).check();
    await groupFilter.getByLabel('东南亚航线-华南航销群', {exact:true}).check();
    await groupFilter.locator('summary').click();
    await page.getByRole('button', {name:'应用筛选并搜索', exact:true}).click();
    await page.waitForFunction(() => NOTICE_UI.total === 2);
    assert.deepEqual(await page.locator('.notice-post h2').allTextContents(), ['拉美航线周报｜南美西 · 南美东 · 墨西哥','东南亚航线周报｜泰国 · 越南 · 印尼 · 菲律宾']);
    assert.match(await page.locator('.notice-group-filter-state').textContent(), /华南-拉美/);
    assert.match(await page.locator('.notice-group-filter-state').textContent(), /东南亚航线-华南航销群/);
    assert.deepEqual((await page.evaluate(() => JSON.parse(localStorage.getItem('freightboard.noticeGroups.notice-layout-test')))).sort(), ['华南-拉美','东南亚航线-华南航销群'].sort());

    await page.reload({waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => typeof S !== 'undefined');
    await page.evaluate(async () => {
      S.auth={user_id:'notice-layout-test',display_name:'公告管理员',role:'admin',views:['sales','ops','config','account','monitor']};
      S.role='sales';
      applyAccountAccess();
      document.getElementById('auth-modal').hidden=true;
      await setCatTab(document.querySelector('#cat-tabs [data-tab="dyn"]'));
    });
    await page.waitForFunction(() => typeof NOTICE_UI !== 'undefined' && NOTICE_UI.total === 2);
    assert.match(await page.locator('.notice-group-filter-state').textContent(), /华南-拉美/, 'group selection is restored after reload');
    await page.locator('.notice-group-filter-clear').click();
    await page.waitForFunction(() => NOTICE_UI.total === 4);

    await page.locator('#notice-tag-filter').selectOption('拉美航线');
    await page.waitForFunction(() => NOTICE_UI.total === 1);
    await page.getByRole('button', {name:'清除全部筛选', exact:true}).click();
    await page.waitForFunction(() => NOTICE_UI.total === 4);
    await imageLayout(page, 'desktop-expanded');
    await page.screenshot({path:path.join(output,'notice-weekly-desktop-expanded.png'), fullPage:true});
    await page.setViewportSize({width:390,height:844});
    await imageLayout(page, 'mobile');
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false, 'notice layout does not overflow on mobile');
    await page.screenshot({path:path.join(output,'notice-weekly-mobile.png'), fullPage:true});
    assert.deepEqual(errors, []);
    console.log('PASS: group-first weekly reports render cleanly, group filters persist per account, and all images remain complete.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;});
