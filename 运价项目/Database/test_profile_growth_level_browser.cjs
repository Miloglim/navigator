const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright');

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const html = fs.readFileSync(path.join(__dirname, 'web/index.html'), 'utf8');

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: CHROME});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 900}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
    await page.route('http://app.local/**', async route => {
      const pathname = new URL(route.request().url()).pathname;
      if (pathname === '/') {
        await route.fulfill({status: 200, contentType: 'text/html; charset=utf-8', body: html});
        return;
      }
      if (pathname.endsWith('.css')) {
        await route.fulfill({status: 200, contentType: 'text/css', body: ''});
        return;
      }
      await route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, rows: [], items: [], total: 0, data: {}})});
    });
    await page.goto('http://app.local/', {waitUntil: 'domcontentloaded'});
    await page.waitForFunction(() => typeof renderGrowth === 'function');
    await page.evaluate(() => {
      if (!$('profile-growth-compact')) document.body.insertAdjacentHTML('beforeend', '<div id="profile-growth-compact"></div>');
      S.growth = {summary: {
        total_xp: 128709, level: 2, cycle: 135,
        level_start: 128640, next_threshold: 128720, level_cost: 80, level_progress: 69,
        cycle_start: 128640, cycle_xp: 960
      }, history: []};
      renderGrowth();
    });
    const result = await page.evaluate(() => ({
      badge: document.querySelector('.profile-growth-level').textContent,
      lines: Array.from(document.querySelectorAll('.profile-growth-caption span')).map(node => node.textContent),
      caption: document.querySelector('.profile-growth-caption').textContent,
    }));
    assert.equal(result.badge, '2');
    assert.deepEqual(result.lines, ['Lv.2 · 第 CXXXV 周期（135 周期）', '69 / 80 XP']);
    assert.doesNotMatch(result.caption, /Lv\.1610|本级|距下一级/);
    const profile = await page.evaluate(() => {
      if (!$('profile-content')) document.body.insertAdjacentHTML('beforeend', '<div id="profile-content"></div>');
      if (!$('profile-error')) document.body.insertAdjacentHTML('beforeend', '<div id="profile-error" hidden></div>');
      S.profileDraft = null;
      S.profile = {
        display_name: 'Zayne', name: 'zayne@example.com', role: 'sales', user_id: 'usr_zayne',
        created_at: '2026-01-01', current_ip: '127.0.0.1', login_at: '2026-11-10 10:00', expires_at: 0,
        password_changed_at: '2026-01-01',
        preferences: {start_tab: 'rates', routes: [], groups: ['saved-group'], ctypes: [], avatar_id: null},
        options: {avatar_groups: [], avatar_ids: [], routes: [], groups: [], ctypes: []},
        unavailable: {groups: [], routes: [], ctypes: []}
      };
      renderAccountProfile();
      return {
        text: $('profile-content').textContent,
        preferenceControl: Boolean($('profile-start') || document.querySelector('[data-pref="groups"]')),
        savedGroups: S.profile.preferences.groups,
      };
    });
    assert.doesNotMatch(profile.text, /默认展示偏好/);
    assert.equal(profile.preferenceControl, false);
    assert.deepEqual(profile.savedGroups, ['saved-group']);
    assert.deepEqual(errors, []);
    console.log('PASS: profile growth uses cycle levels and profile display-preference controls are removed.');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
