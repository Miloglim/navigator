const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = __dirname;
const html = fs.readFileSync(path.join(root, 'web/index.html'), 'utf8');
const views = Object.fromEntries(['ops', 'config', 'account', 'monitor'].map(name => [
  name,
  fs.readFileSync(path.join(root, 'web/views', name + '.html'), 'utf8'),
]));

for (const name of Object.keys(views)) {
  assert.match(html, new RegExp(`<div class="view" id="view-${name}" data-view-src="/assets/views/${name}\\.html"></div>`));
}
assert.doesNotMatch(html, /id="pd-status"/);
assert.doesNotMatch(html, /id="panel-candidates"/);
assert.doesNotMatch(html, /id="profile-content"/);
assert.doesNotMatch(html, /id="monitor-kpis"/);
assert.match(views.ops, /id="pd-status"/);
assert.match(views.config, /id="panel-candidates"/);
assert.match(views.account, /id="profile-content"/);
assert.match(views.monitor, /id="monitor-kpis"/);

const server = fs.readFileSync(path.join(root, 'manual_server.py'), 'utf8');
assert.match(server, /ROLE_VIEW_ASSETS = frozenset\(\{"ops\.html", "config\.html", "account\.html", "monitor\.html"\}\)/);
assert.match(server, /p\.startswith\('\/assets\/views\/'\)/);

const start = html.indexOf('const ROLE_VIEW_SOURCES');
const end = html.indexOf('/* =================== STATE', start);
assert.ok(start >= 0 && end > start, 'role view loader source must exist');
const loaderSource = html.slice(start, end) + '\nglobalThis.__roleViewApi = {loadRoleView, clearRoleView, resetRoleViews};\n';

function loaderFixture({ allowed = true } = {}) {
  const hosts = Object.fromEntries(['ops', 'config', 'account', 'monitor'].map(name => [name, {
    innerHTML: '',
    dataset: {},
  }]));
  const calls = [];
  const pending = [];
  const context = {
    $: id => hosts[id.replace(/^view-/, '')],
    canView: () => allowed,
    zoneFoldInit: () => {},
    fetch: (src, options) => {
      calls.push({ src, options });
      return new Promise((resolve, reject) => pending.push({ resolve, reject }));
    },
    Promise,
    Map,
    Object,
    Error,
    String,
  };
  vm.createContext(context);
  vm.runInContext(loaderSource, context);
  return { hosts, calls, pending, api: context.__roleViewApi };
}

async function run() {
  {
    const fixture = loaderFixture({ allowed: false });
    await assert.rejects(fixture.api.loadRoleView('ops'), /无权访问/);
    assert.equal(fixture.calls.length, 0, 'unauthorized role must not fetch markup');
  }
  {
    const fixture = loaderFixture();
    const first = fixture.api.loadRoleView('ops');
    const second = fixture.api.loadRoleView('ops');
    assert.equal(fixture.calls.length, 1, 'concurrent loads must share one request');
    assert.equal(fixture.calls[0].options.cache, 'no-store');
    assert.equal(fixture.calls[0].options.credentials, 'same-origin');
    fixture.pending[0].resolve({ok: true, text: async () => '<section>ops</section>'});
    await Promise.all([first, second]);
    assert.equal(fixture.hosts.ops.dataset.viewLoaded, '1');
    assert.equal(fixture.hosts.ops.innerHTML, '<section>ops</section>');
    await fixture.api.loadRoleView('ops');
    assert.equal(fixture.calls.length, 1, 'loaded role must not be fetched again');
  }
  {
    const fixture = loaderFixture();
    const failed = fixture.api.loadRoleView('config');
    fixture.pending[0].reject(new Error('offline'));
    await assert.rejects(failed, /offline/);
    assert.equal(fixture.hosts.config.innerHTML, '');
    const retry = fixture.api.loadRoleView('config');
    assert.equal(fixture.calls.length, 2, 'failed role must be retryable');
    fixture.pending[1].resolve({ok: true, text: async () => '<section>config</section>'});
    await retry;
    assert.equal(fixture.hosts.config.dataset.viewLoaded, '1');
  }
  {
    const fixture = loaderFixture();
    fixture.hosts.account.innerHTML = '<section>stale</section>';
    fixture.hosts.account.dataset.viewLoaded = '1';
    fixture.api.clearRoleView('account');
    assert.equal(fixture.hosts.account.innerHTML, '');
    assert.equal(fixture.hosts.account.dataset.viewLoaded, undefined);
  }
  console.log('PASS: role views stay out of the initial DOM and load once by permission');
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
