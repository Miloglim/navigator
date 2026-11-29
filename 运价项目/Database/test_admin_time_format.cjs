const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const source = fs.readFileSync("web/admin-terminal.js", "utf8");
const lines = source.split(/\r?\n/);
const formatter = lines.find(line => line.includes("const ADMIN_TIME_FORMATTER="));
const format = lines.find(line => line.includes("function formatAdminTime("));
assert.ok(formatter, "admin time formatter must exist");
assert.ok(format, "formatAdminTime must exist");

const context = vm.createContext({});
vm.runInContext(formatter, context);
vm.runInContext(format, context);

assert.equal(context.formatAdminTime("2026-11-06T09:50:48.020Z"), "2026-11-06 17:50:48");
assert.equal(context.formatAdminTime("2026-11-06T17:50:48+08:00"), "2026-11-06 17:50:48");
assert.equal(context.formatAdminTime("2026-11-06 09:50:48"), "2026-11-06 09:50:48");
assert.equal(context.formatAdminTime("2026-11-06T09:50:48.020Z", false), "2026-11-06 17:50");
assert.equal(context.formatAdminTime(""), "—");
console.log("PASS: admin time formatting");
