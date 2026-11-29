const assert = require('node:assert/strict');
const {chromium} = require('playwright');

async function pickMember(page, text, canonical) {
  const input = page.locator('#md-member-input');
  await input.fill(text);
  const option = page.locator(`#ac-pop li[data-v="${canonical}"]`);
  await option.waitFor({state: 'visible'});
  await option.click();
}

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport: {width: 1280, height: 800}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.goto('http://127.0.0.1:8795/', {waitUntil: 'domcontentloaded'});
    await page.waitForFunction(() => typeof mdFormHtml === 'function');
    await page.evaluate(() => {
      S.master = {
        ports: [
          {n:'Fuzhou', c:'福州', e:'Fuzhou', y:'fuzhou', a:'福州,CNFZG', k:'both'},
          {n:'Xiamen', c:'厦门', e:'Xiamen', y:'xiamen', a:'厦门,CNXMG', k:'both'},
          {n:'Ningbo', c:'宁波', e:'Ningbo', y:'ningbo', a:'宁波,CNNGB', k:'both'},
        ],
        portGroups: [], routes: [], carriers: [], groupRows: [], portsById: {},
      };
      S.portIdx = new Map([['fuzhou','Fuzhou'],['福州','Fuzhou'],['cnfzg','Fuzhou'],['xiamen','Xiamen'],['厦门','Xiamen'],['cnxmg','Xiamen']]);
      mdTable = 'port_groups';
      if (document.getElementById('auth-modal')) document.getElementById('auth-modal').hidden = true;
      document.getElementById('view-config').hidden = false;
      document.getElementById('view-config').classList.add('active');
      if (!document.getElementById('md-form')) {
        const form = document.createElement('form');
        form.id = 'md-form';
        document.getElementById('view-config').appendChild(form);
      }
      mdFormHtml();
      resetMdForm();
    });

    await pickMember(page, '福州', 'Fuzhou');
    await pickMember(page, 'xiamen', 'Xiamen');
    const selected = await page.evaluate(() => ({
      chips: Array.from(document.querySelectorAll('#md-member-tags .tag-label'), node => node.textContent),
      value: fldVal(document.querySelector('[data-md="members"]')),
      input: document.querySelector('#md-member-input').value,
    }));
    assert.deepEqual(selected.chips, ['Fuzhou', 'Xiamen']);
    assert.equal(selected.value, 'Fuzhou|Xiamen');
    assert.equal(selected.input, '');

    await page.evaluate(() => {
      mdMemberTags = [];
      renderMdMemberTags();
      fldSet(document.querySelector('[data-md="members"]'), 'Fuzhou|Xiamen');
    });
    assert.deepEqual(await page.locator('#md-member-tags .tag-label').allInnerTexts(), ['Fuzhou', 'Xiamen']);
    await page.locator('#md-member-tags [data-md-member-remove="0"]').click();
    assert.equal(await page.evaluate(() => fldVal(document.querySelector('[data-md="members"]'))), 'Xiamen');
    assert.deepEqual(errors, []);
    console.log('PASS: port-group members are selected from canonical port matches, shown as tags, and saved with pipe separators.');
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
