const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const html = fs.readFileSync("web/index.html", "utf8");
assert.ok(html.includes('id="sales-query-submit" data-activity-self="1"'));
function functionSource(name) {
  const match = html.match(new RegExp("(?:async )?function " + name + "\\([^]*?\\n\\}"));
  assert.ok(match, name + " must exist");
  return match[0];
}

const requests = [];
const context = vm.createContext({
  S: { auth: { user_id: "usr_sales" }, role: "sales" },
  location: { pathname: "/", hash: "#quote" },
  currentCatTab: () => "quote",
  crypto: { randomUUID: () => "fixture-uuid" },
  fetch: async (url, options) => { requests.push({ url, body: JSON.parse(options.body) }); return { ok: true, json: async () => ({ ok: true }) }; },
  setTimeout: () => 1,
});
vm.runInContext(`
const INTERACTION_FLUSH_DELAY_MS=5000, INTERACTION_BATCH_LIMIT=100;
let interactionQueue=[], interactionFlushTimer=null, interactionFlushBusy=false, interactionSequence=0;
const interactionFieldBefore=new WeakMap();
globalThis.getInteractionState=()=>({queue:interactionQueue,timer:interactionFlushTimer});
globalThis.setInteractionFieldBefore=(element,value)=>interactionFieldBefore.set(element,value);
`, context);
for (const name of ["interactionPage", "interactionId", "interactionSensitive", "interactionText", "interactionComponent", "interactionTarget", "interactionElementLabel", "enqueueInteraction", "scheduleInteractionFlush", "flushInteractionEvents", "interactionClickable", "interactionFieldValue", "interactionQueryField", "trackInteractionField"]) {
  vm.runInContext(functionSource(name), context);
}

function fakeElement(values = {}) {
  return {
    tagName: values.tagName || "INPUT", type: values.type || "text", name: values.name || "field",
    id: values.id || "", value: values.value || "", innerText: values.innerText || "", placeholder: values.placeholder || "",
    dataset: values.dataset || {}, checked: Boolean(values.checked),
    matches: selector => {
      if (values.matches) return values.matches(selector);
      if (selector.includes("checkbox")) return values.type === "checkbox";
      if (selector.includes("radio")) return values.type === "radio";
      return selector.includes("input") && values.type !== "checkbox" && values.type !== "radio";
    },
    closest: selector => values.closest ? values.closest(selector) : null,
    querySelector: selector => values.querySelector ? values.querySelector(selector) : null,
    getAttribute: key => values.attributes?.[key] || "",
  };
}

assert.equal(context.interactionSensitive(fakeElement({ type: "password" })), true);
assert.equal(context.interactionSensitive(fakeElement({ name: "api_token" })), true);
assert.equal(context.interactionSensitive(fakeElement({ type: "text", name: "pol" })), false);
assert.ok(html.includes('data-activity-label="移除筛选条件：'), 'filter removal chips expose a human-readable activity label');
assert.ok(html.includes('.x[data-ti],.x[data-rti]'), 'filter removal chips are tracked as the nearest clickable target');

const button = fakeElement({ tagName: "BUTTON", innerText: "复制报价表", id: "copy-quotation", matches: () => false });
assert.equal(context.interactionElementLabel(button), "复制报价表");
context.enqueueInteraction({ event_type: "ui_click", component: "button", component_label: "复制报价表", action: "click", target: "copy-quotation" });
assert.equal(context.getInteractionState().queue.length, 1);
assert.equal(context.getInteractionState().queue[0].event_type, "ui_click");
assert.match(context.getInteractionState().queue[0].client_event_id, /^ui:usr_sales:/);

const notice = fakeElement({
  tagName: "ARTICLE", dataset: { noticeId: "notice-1" },
  matches: selector => selector === "article.notice-post",
  querySelector: selector => selector === ".notice-story h2" ? { textContent: "南美东航线周报" } : null,
});
assert.equal(context.interactionElementLabel(notice), "查看公告：南美东航线周报");
assert.equal(context.interactionTarget(notice), "notice-1");
assert.equal(context.interactionClickable({closest: selector => selector.includes("article.notice-post") ? notice : null}), notice);

const field = fakeElement({ name: "pol", id: "sf-pol", value: "Qingdao" });
context.setInteractionFieldBefore(field, "Ningbo");
context.trackInteractionField(field);
const change = context.getInteractionState().queue.at(-1);
assert.equal(change.event_type, "field_change");
assert.equal(change.before, "Ningbo");
assert.equal(change.after, "Qingdao");
assert.equal(change.field_label, "pol");

const queryField = fakeElement({
  name: "pod", id: "sf-pod", value: "Santos",
  closest: selector => selector.includes("#sales-query-rail") ? {} : null,
});
const beforeQueryField = context.getInteractionState().queue.length;
context.trackInteractionField(queryField);
assert.equal(context.getInteractionState().queue.length, beforeQueryField, "query inputs must not create field_change noise");

(async () => {
  await context.flushInteractionEvents();
  assert.equal(requests.length, 1);
  assert.equal(requests[0].url, "/api/activity/interactions");
  assert.equal(requests[0].body.events.length, 2);
  console.log("PASS: click and non-query field tracking; announcement cards are clickable; query inputs are deferred");
})().catch(error => { console.error(error); process.exitCode = 1; });
