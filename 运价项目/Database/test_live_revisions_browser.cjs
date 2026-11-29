const assert = require("node:assert/strict");
const {chromium} = require("playwright");

const BASE = "http://127.0.0.1:8795/";
const CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe";

(async () => {
  const browser = await chromium.launch({headless: true, executablePath: CHROME});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("https://fonts.googleapis.com/**", route => route.abort());
    await page.route("https://fonts.gstatic.com/**", route => route.abort());
    await page.goto(BASE, {waitUntil: "domcontentloaded"});
    await page.waitForFunction(() => typeof startLiveRevisions === "function");

    const result = await page.evaluate(async () => {
      const calls = {counts: [], pending: 0, notifications: 0, dots: 0, polls: 0};
      const snapshots = [
        {pending: {revision: "p1", awaiting_count: 2}, notifications: {revision: "n1", unread_count: 3}},
        {pending: {revision: "p2", awaiting_count: 3}, notifications: {revision: "n2", unread_count: 4}},
      ];
      const originalFetch = window.fetch.bind(window);
      window.fetch = async (url, options) => {
        if (url === "/api/live-revision") {
          calls.polls += 1;
          const data = snapshots[Math.min(calls.polls - 1, snapshots.length - 1)];
          return {ok: true, json: async () => ({ok: true, data})};
        }
        return originalFetch(url, options);
      };
      setNotificationCount = count => calls.counts.push(count);
      refreshQueueDots = () => { calls.dots += 1; };
      notificationLoad = async () => { calls.notifications += 1; };
      loadPending = async () => { calls.pending += 1; };
      toast = () => {};
      S.auth = {user_id: "usr-live-browser"};
      S.role = "ops";
      S.opsTab = "pending";
      PD.open = {7: true};
      Object.keys(PD_SAVE_PENDING).forEach(key => delete PD_SAVE_PENDING[key]);
      $("notification-modal").hidden = false;
      $("view-ops").classList.add("active");

      startLiveRevisions();
      await new Promise(resolve => setTimeout(resolve, 150));
      await new Promise(resolve => setTimeout(resolve, 3200));
      const before = {...calls, counts: [...calls.counts]};
      PD.open = {};
      const canAfter = liveRevisionPendingCanRefresh();
      await new Promise(resolve => setTimeout(resolve, 2200));
      const after = {...calls, counts: [...calls.counts]};
      const applyAfter = liveRevisionPendingApply;
      stopLiveRevisions();
      return {before, after, canAfter, applyAfter};
    });

    assert.equal(result.before.polls, 2, "visible browser should poll the revision snapshot every 3 seconds");
    assert.deepEqual(result.before.counts, [3, 4]);
    assert.equal(result.before.notifications, 1, "open notification center should refresh immediately");
    assert.equal(result.before.dots, 1);
    assert.equal(result.before.pending, 0, "pending list must not redraw while its card editor is open");
    assert.equal(result.canAfter, true, "pending refresh should be safe after the editor closes");
    assert.equal(result.after.pending, 1, "pending list should refresh after editing ends");
    assert.deepEqual(errors, []);
    console.log("PASS: browser revision polls update notifications and defer pending redraw while editing");
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
