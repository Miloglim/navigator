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
      if (pathname === '/') return route.fulfill({status: 200, contentType: 'text/html; charset=utf-8', body: html});
      if (pathname.endsWith('.css')) return route.fulfill({status: 200, contentType: 'text/css', body: ''});
      if (pathname === '/api/activity/interactions') {
        return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({
          ok: true,
          growth_award: {
            awarded: true, awarded_points: 1, today_xp: 11,
            summary: {total_xp: 161, level: 3, cycle: 1, level_start: 160, next_threshold: 240, level_cost: 80, level_progress: 1, cycle_start: 0, cycle_xp: 960}
          }
        })});
      }
      return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({ok: true, data: {}})});
    });
    await page.goto('http://app.local/', {waitUntil: 'domcontentloaded'});
    const initial = await page.evaluate(async () => {
      S.auth = {user_id: 'growth-feedback-admin', role: 'admin', views: ['sales', 'account']};
      S.role = 'admin';
      S.growth = {summary: {total_xp: 80, level: 2, cycle: 1, level_start: 80, next_threshold: 160, level_cost: 80, level_progress: 0, cycle_start: 0, cycle_xp: 960}, history: []};
      window.__growthSecondaryCalls = 0;
      renderGrowth = () => { window.__growthSecondaryCalls += 1; };
      syncAccountLiquid = () => { window.__growthSecondaryCalls += 1; };
      showGrowthFeedback({
        awarded: true, awarded_points: 8, today_xp: 47,
        summary: {total_xp: 88, level: 2, cycle: 1, level_start: 80, next_threshold: 160, level_cost: 80, level_progress: 8, cycle_start: 0, cycle_xp: 960}
      }, '互动经验');
      const secondaryImmediate = window.__growthSecondaryCalls;
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const feedback = $('growth-feedback');
      return {
        node: feedback === $('growth-feedback'),
        visible: !feedback.hidden,
        persistent: feedback.dataset.adminPersistent,
        numberAnimating: feedback.dataset.numberAnimating,
        animations: feedback.getAnimations().length,
        width: feedback.getBoundingClientRect().width,
        top: feedback.getBoundingClientRect().top,
        secondaryImmediate,
      };
    });
    assert.equal(initial.visible, true);
    assert.equal(initial.persistent, '0');
    assert.equal(initial.numberAnimating, '1');
    assert.ok(initial.animations >= 1);
    assert.ok(initial.width <= 280);
    assert.ok(initial.top < 100);
    assert.equal(initial.secondaryImmediate, 0, 'popup visibility is not blocked by growth panel/liquid rendering');
    await page.screenshot({path: path.join(__dirname, '..', '.work', 'growth-feedback.png'), fullPage: false});
    await page.waitForTimeout(520);
    assert.equal(await page.locator('#growth-feedback-points').innerText(), '+8 XP');
    assert.match(await page.locator('#growth-feedback-detail').innerText(), /今日 47 XP/);
    assert.equal(await page.locator('#growth-feedback').getAttribute('data-number-animating'), '0');
    assert.ok(await page.evaluate(() => window.__growthSecondaryCalls) >= 2, 'secondary renders happen after the popup appears');

    const levelUp = await page.evaluate(async () => {
      S.auth = {user_id: 'growth-feedback-admin', role: 'admin', views: ['sales', 'account']};
      S.role = 'admin';
      showGrowthFeedback({awarded: true, awarded_points: 8, today_xp: 55, level_up: true,
        summary: {total_xp: 160, level: 3, cycle: 1, level_start: 160, next_threshold: 240, level_cost: 80, level_progress: 0, cycle_start: 0, cycle_xp: 960}}, '互动经验');
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const feedback = $('growth-feedback'), points = $('growth-feedback-points'), title = feedback.querySelector('.growth-feedback-title');
      return {
        classLevel: feedback.classList.contains('level-up'),
        ring: getComputedStyle(feedback, '::before').animationName,
        particles: getComputedStyle(feedback, '::after').animationName,
        badge: getComputedStyle(points).animationName,
        title: getComputedStyle(title).animationName,
        nav: getComputedStyle($('auth-nav')).animationName,
      };
    });
    assert.equal(levelUp.classLevel, true);
    assert.match(levelUp.ring, /growth-level-ring/);
    assert.match(levelUp.particles, /growth-level-particles/);
    assert.match(levelUp.badge, /growth-level-badge/);
    assert.match(levelUp.title, /growth-level-title/);
    assert.equal(levelUp.nav, 'none', 'level-up must not add a border animation to the account entry');
    await page.waitForTimeout(4600);
    assert.equal(await page.locator('#growth-feedback').isVisible(), false, 'growth feedback auto-dismisses outside debug mode');
    assert.equal(await page.evaluate(() => growthFeedbackSessionPoints), 0, 'feedback session resets after auto-dismiss');

    const nonAdmin = await page.evaluate(() => {
      const feedback = $('growth-feedback');
      feedback.hidden = true; feedback.classList.remove('show');
      S.auth = {user_id: 'growth-feedback-sales', role: 'sales', views: ['sales']};
      S.role = 'sales';
      showGrowthFeedback({awarded: true, awarded_points: 1, today_xp: 1, summary: {total_xp: 1, level: 1, cycle: 1, level_start: 0, next_threshold: 80, level_cost: 80, level_progress: 1, cycle_start: 0, cycle_xp: 960}}, '互动经验');
      return feedback.hidden;
    });
    assert.equal(nonAdmin, false, 'growth feedback is available to non-admin users');

    const cumulative = await page.evaluate(async () => {
      const feedback = $('growth-feedback');
      feedback.hidden = true; feedback.classList.remove('show');
      S.auth = {user_id: 'growth-feedback-admin', role: 'admin', views: ['sales', 'account']};
      S.role = 'admin';
      S.growth = {summary: {total_xp: 160, level: 3, cycle: 1, level_start: 160, next_threshold: 240, level_cost: 80, level_progress: 0, cycle_start: 0, cycle_xp: 960}, today_xp: 10, history: []};
      const revision = Number(feedback.dataset.feedbackRevision || 0);
      showGrowthFeedback({awarded: true, awarded_points: 1, today_xp: 11,
        summary: {total_xp: 161, level: 3, cycle: 1, level_start: 160, next_threshold: 240, level_cost: 80, level_progress: 1, cycle_start: 0, cycle_xp: 960}}, '互动经验');
      await new Promise(resolve => setTimeout(resolve, 500));
      const first = $('growth-feedback-points').textContent;
      const firstExpiry = growthFeedbackSessionExpiresAt;
      await new Promise(resolve => setTimeout(resolve, 180));
      showGrowthFeedback({awarded: true, awarded_points: 1, today_xp: 12,
        summary: {total_xp: 162, level: 3, cycle: 1, level_start: 160, next_threshold: 240, level_cost: 80, level_progress: 2, cycle_start: 0, cycle_xp: 960}}, '互动经验');
      const secondImmediate = $('growth-feedback-points').textContent;
      const secondExpiry = growthFeedbackSessionExpiresAt;
      await new Promise(resolve => setTimeout(resolve, 500));
      const second = $('growth-feedback-points').textContent;
      feedback.hidden = true; feedback.classList.remove('show');
      showGrowthFeedback({awarded: true, awarded_points: 1, today_xp: 13,
        summary: {total_xp: 163, level: 3, cycle: 1, level_start: 160, next_threshold: 240, level_cost: 80, level_progress: 3, cycle_start: 0, cycle_xp: 960}}, '互动经验');
      await new Promise(resolve => setTimeout(resolve, 500));
      const newSession = $('growth-feedback-points').textContent;
      return {
        first,
        secondImmediate,
        second,
        newSession,
        extended: secondExpiry > firstExpiry,
        revised: Number(feedback.dataset.feedbackRevision || 0) > revision,
      };
    });
    assert.equal(cumulative.first, '+1 XP');
    assert.equal(cumulative.secondImmediate, '+1 XP', 'a second award must continue from the visible total, not reset to zero');
    assert.equal(cumulative.second, '+2 XP');
    assert.equal(cumulative.newSession, '+1 XP', 'a new popup session starts from its own increment');
    assert.equal(cumulative.extended, true, 'each award extends the visible feedback duration');
    assert.equal(cumulative.revised, true);

    const optimistic = await page.evaluate(async () => {
      S.auth = {user_id: 'growth-feedback-admin', role: 'admin', views: ['sales', 'account']};
      S.role = 'admin';
      S.growth = {summary: {total_xp: 160, level: 3, cycle: 1, level_start: 160, next_threshold: 240, level_cost: 80, level_progress: 0, cycle_start: 0, cycle_xp: 960}, today_xp: 10, history: []};
      const feedback = $('growth-feedback');
      feedback.hidden = true; feedback.classList.remove('show');
      const revision = Number(feedback.dataset.feedbackRevision || 0);
      enqueueInteraction({event_type: 'ui_click', component: 'sales_rate_detail', component_label: '查看运价详情', action: 'open', target: 'optimistic-detail'});
      return {
        visible: !feedback.hidden,
        revision: Number(feedback.dataset.feedbackRevision || 0),
        previousRevision: revision,
        pendingAwards: optimisticInteractionAwards,
      };
    });
    assert.equal(optimistic.visible, true, 'awardable interaction renders locally before the server response');
    assert.ok(optimistic.revision > optimistic.previousRevision);
    assert.equal(optimistic.pendingAwards, 1);
    const optimisticRevision = optimistic.revision;
    await page.waitForTimeout(1500);
    assert.equal(await page.locator('#growth-feedback').getAttribute('data-feedback-revision'), String(optimisticRevision), 'server reconciliation must not replay the same feedback');
    assert.equal(await page.evaluate(() => S.growth.summary.total_xp), 161);
    assert.deepEqual(errors, []);
    console.log('PASS: growth feedback is available to all users, auto-dismisses, and keeps level-up effects.');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
