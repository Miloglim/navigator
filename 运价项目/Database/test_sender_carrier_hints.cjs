const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const html = fs.readFileSync("web/index.html", "utf8");
const applyable = html.match(/const PD_APPLYABLE = \{[\s\S]*?\};/);
const hint = html.match(/function pdHintBlock\(r\) \{[\s\S]*?\n\}/);
assert.ok(applyable, "PD_APPLYABLE must exist");
assert.ok(hint, "pdHintBlock must exist");

const context = vm.createContext({
  PD: {
    hints: {
      "青岛群": {
        field_stats: {},
        defaults: [],
        sender_carriers_all: {
          "韩琦": [
            { carrier: "MSK", message_count: 7, entry_count: 21 },
            { carrier: "CMA", message_count: 3, entry_count: 8 },
          ],
        },
      },
    },
  },
  _alEsc: value => String(value ?? "").replace(/[&<>"']/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])),
});
vm.runInContext(applyable[0], context);
vm.runInContext(hint[0], context);

const rendered = context.pdHintBlock({
  id: 88,
  payload: { 来源群: "青岛群", 发送人: "韩琦", 船司: "" },
});
assert.match(rendered, /该航管历史船司/);
assert.match(rendered, /MSK/);
assert.match(rendered, /CMA/);
assert.match(rendered, /data-hf="船司"/);
assert.equal(context.pdHintBlock({
  id: 89,
  payload: { 来源群: "青岛群", 发送人: "韩琦", 船司: "MSK" },
}), "");
console.log("PASS: sender carrier hints");
