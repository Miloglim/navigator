/* =================== 批量导入（固定列序的横排周表） =================== */
/* 一行的三个价格列 = 三个柜型，拆成多条记录；除船司/起运港/目的港/价格外留空=沿用上一行 */
const BT_COLS = ['船司', '起运港', '目的港', '20GP', '40HQ/HC', '40GP', '40NOR', '45HQ/HC', '有效期', 'Freetime',
                 '备注', '航线', '船期ETD', 'T/T航程', '亏舱费', '来源群', '发送人',
                 '消息原文', '序号', '更新目标'];
const BT_PRICE = { '20GP': '20GP', '40HQ/HC': '40HQ/HC', '40GP': '40GP', '40NOR': '40NOR', '45HQ/HC': '45HQ/HC' };
const BT_NEED_RECR = ['备注', '来源群', '发送人', '消息原文'];
/* 这些列留空就向上继承（价格、目的港这类逐行变的绝不继承） */
const BT_INHERIT = ['起运港', '航线', '来源群', '发送人', '有效期', 'Freetime', 'T/T航程',
                    '亏舱费', '备注', '消息原文'];
let BT = { rows: [], bad: [], mode: 'new', targets: ['rates'] };
function setBtMode(m) {
  BT.mode = m;
  document.querySelectorAll('#bt-mode-tabs button').forEach(b => b.classList.toggle('active', b.dataset.mode === m));
}
function toggleBtTarget(t) {
  const i = BT.targets.indexOf(t);
  if (i >= 0) {
    if (BT.targets.length === 1) { toast('至少选一个目标库', 'error'); return; }
    BT.targets.splice(i, 1);
  } else {
    BT.targets.push(t);
  }
  document.querySelectorAll('#bt-target-tabs button').forEach(b => b.classList.toggle('active', BT.targets.includes(b.dataset.t)));
}
const BT_DEFAULT_STATUS = { rates: '当前生效', space: '当前有效' };

function btDelim(lines) {
  return lines.some(l => l.indexOf('\t') >= 0) ? '\t' : ',';
}

/* 单行切分：支持双引号包裹（Excel 保存的 CSV 里带逗号的备注会被引号包起来） */
function btCells(line, d) {
  if (d !== ',') return line.split(d).map(s => s.trim());
  const out = []; let cur = '', q = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (q) {
      if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++; }
      else if (ch === '"') q = false;
      else cur += ch;
    } else if (ch === '"') q = true;
    else if (ch === ',') { out.push(cur.trim()); cur = ''; }
    else cur += ch;
  }
  out.push(cur.trim());
  return out;
}

function btIsHeader(cells) {
  const j = cells.slice(0, 6).join('');
  return /船司|起运港|目的港|20GP|40HQ|有效期|Freetime|备注/.test(j) && !/\d{3,}/.test(j);
}

/* 有效期解析：只产出 ISO 起止，数据库不存区间串 */
function btValidity(raw, etdHint) {
  const s = String(raw || '').trim();
  if (!s) return { from: '', to: '', note: '' };
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return { from: s, to: '', note: '只给了起始日，未填截止' };
  // ISO 日期对：日期本身含 '-'，必须用捕获组匹配，不能按分隔符 split
  const pair = s.match(/^(\d{4}-\d{2}-\d{2})\s*(?:→|~|-|\/|到|至)\s*(\d{4}-\d{2}-\d{2})$/);
  if (pair) return { from: pair[1], to: pair[2], note: '' };
  let nums = (s.replace(/[年月日.]/g, ' ').match(/\d+/g)) || [];
  nums = nums.map(x => x.trim()).filter(Boolean);
  if (!nums.length) return { from: '', to: '', note: '看不懂这个有效期写法' };
  const pad = n => String(n).padStart(2, '0');
  const iso = (y, m, d) => y + '-' + pad(m) + '-' + pad(d);
  const yHint = /^\d{4}-\d{2}-\d{2}$/.test(String(etdHint || '')) ? +String(etdHint).slice(0, 4) : 0;
  const yr = yHint || new Date(Date.now() + 8 * 3600e3).getUTCFullYear();
  const fix = (m, d) => (m >= 1 && m <= 12 && d >= 1 && d <= 31);
  if (nums.length === 2 && nums.every(n => n.length === 8)) {           // 20260910-20260916
    const f = n => iso(+n.slice(0, 4), +n.slice(4, 6), +n.slice(6, 8));
    return fix(+nums[0].slice(4, 6), +nums[0].slice(6, 8)) && fix(+nums[1].slice(4, 6), +nums[1].slice(6, 8))
      ? { from: f(nums[0]), to: f(nums[1]), note: '' }
      : { from: '', to: '', note: '看不懂这个有效期写法' };
  }
  if (nums.length === 2) {                                              // 9.20 单值
    const m = +nums[0], d = +nums[1];
    return fix(m, d) ? { from: iso(yr, m, d), to: '', note: '只给了起始日，未填截止' }
                     : { from: '', to: '', note: '看不懂这个有效期写法' };
  }
  if (nums.length === 3) {                                              // 9.10-16 同月
    const m = +nums[0], d1 = +nums[1], d2 = +nums[2];
    return fix(m, d1) && fix(m, d2) && d2 >= d1
      ? { from: iso(yr, m, d1), to: iso(yr, m, d2), note: '' }
      : { from: '', to: '', note: '看不懂这个有效期写法' };
  }
  if (nums.length >= 4) {                                               // 9.10-9.16 或带年
    let [m1, d1, m2, d2] = nums.map(Number), y1 = yr, y2 = yr;
    if (nums[0].length === 4) { y1 = +nums[0]; y2 = nums.length >= 5 ? +nums[3] : y1;
      const t = nums.map(Number); m1 = t[1]; d1 = t[2]; m2 = t[nums.length >= 5 ? 4 : 2]; d2 = t[nums.length >= 5 ? 5 : 3]; }
    if (!fix(m1, d1) || !fix(m2, d2)) return { from: '', to: '', note: '看不懂这个有效期写法' };
    if (m2 < m1) y2 = y1 + 1;                                           // 跨年区间 12.28-1.5
    const from = iso(y1, m1, d1), to0 = iso(y2, m2, d2);
    return to0 >= from ? { from: from, to: to0, note: '' }
                      : { from: '', to: '', note: '有效期截止早于起始' };
  }
  return { from: '', to: '', note: '看不懂这个有效期写法' };
}


/* 文本 → 待入库记录数组（含归一预览与错误清单） */
function btParse(text, mode) {
  const lines = String(text || '').split(/\r?\n/).map(l => l.replace(/^﻿/, '')).filter(l => l.trim());
  if (!lines.length) return { rows: [], bad: [{ line: 0, col: '', msg: '没有内容' }] };
  const d = btDelim(lines);
  let start = 0, order = BT_COLS.slice();      // 没表头时按固定列序
  const headCells = btCells(lines[0], d);
  if (btIsHeader(headCells)) {
    start = 1;
    const named = headCells.map(h => BT_COLS.find(k => k === h || h.indexOf(k) >= 0)).filter(Boolean);
    if (named.length >= 3) {                  // 至少认出 3 列才敢按名字走，否则退回位置
      order = named;
    }
  }
  const carry = {}, rows = [], bad = [];
  for (let i = start; i < lines.length; i++) {
    const cells = btCells(lines[i], d);
    if (!cells.join('').trim()) continue;
    const raw = {};
    order.forEach((k, j) => { raw[k] = (cells[j] || '').trim(); });
    BT_COLS.forEach(k => { if (raw[k] === undefined) raw[k] = ''; });
    BT_INHERIT.forEach(k => {
      if (!raw[k] && carry[k]) raw[k] = carry[k];
      else if (raw[k]) carry[k] = raw[k];
    });

    const row = { line: i + 1, raw: Object.assign({}, raw), rec: {}, errs: [] };
    // 主数据归一（与录入表单、服务端同一套索引）
    const one = (v, idx) => { const s = String(v || '').trim(); if (!s) return ''; return idx && (idx.get(foldKey(s)) || idx.get(foldKey(s.split(',')[0]))) || ''; };
    const portIdx = S.portIdx || new Map();
    const polRaw = raw['起运港'], podRaw = raw['目的港'];
    row.rec['起运港'] = groupCanonical(polRaw, 'pol') || one(polRaw, portIdx) || polRaw;
    row.rec['船司'] = one(raw['船司'], S.carrierIdx) || (raw['船司'] || '').toUpperCase();
    row.rec['航线'] = one(raw['航线'], S.routeIdx) || raw['航线'] || '';
    // 目的港原样传：剥国家、按 / 、 拆行、归一规范名都由服务端做
    row.rec['目的港'] = podRaw;
    if (polRaw && row.rec['起运港'] !== polRaw) row.preview_pol = row.rec['起运港'];
    if (raw['船司'] && row.rec['船司'] !== raw['船司']) row.preview_carrier = row.rec['船司'];

    const v = btValidity(raw['有效期'], raw['船期ETD']);
    row.rec['有效期起'] = v.from; row.rec['有效期止'] = v.to;
    row.rec['有效期船期'] = raw['有效期'] || '';
    if (v.note) row.notes = (row.notes || []).concat(v.note);
    if (!v.from && String(raw['有效期'] || '').trim()) row.errs.push(['有效期', raw['有效期'] + '：' + v.note]);
    row.rec['船期ETD'] = (raw['船期ETD'] || '').trim();

    // 校验：必填 + 整数
    ['船司', '起运港', '目的港'].forEach(k => { if (!row.rec[k]) row.errs.push([k, '不能为空']); });
    if (mode === 'revise' && /[/、]/.test(row.rec['目的港'] || '')) {
      row.errs.push(['目的港', '留痕更新要一行一个目的港（拆分写法只支持新增模式）']);
    }
    const prices = Object.keys(BT_PRICE).filter(k => raw[k]).map(k => [k, raw[k]]);
    if (!prices.length) row.errs.push(['20GP/40HQ/HC/40GP/40NOR/45HQ/HC', '至少填一个价格列']);
    prices.forEach(p => { if (!/^-?\d+$/.test(p[1])) row.errs.push([p[0], '价格必须是整数（现在填的是「' + p[1] + '」）']); });
    ['Freetime', 'T/T航程', '亏舱费'].forEach(k => {
      const cn = { Freetime: '目免', 'T/T航程': 'T/T航程', 亏舱费: '亏舱费' }[k];
      if (raw[k] && !/^-?\d+$/.test(raw[k])) row.errs.push([k, k + ' 必须是整数（现在填的是「' + raw[k] + '」）']);
      else if (raw[k]) row.rec[cn] = raw[k];
    });
    row.rec['备注'] = raw['备注'] || '';
    row.rec['来源群'] = raw['来源群'] || '';
    row.rec['发送人'] = raw['发送人'] || '';
    row.rec['消息原文'] = raw['消息原文'] || '';
    row.updateKey = raw['更新目标'] || '';
    if (!raw['消息原文']) row.notes = (row.notes || []).concat('未填消息原文（建议补上，原文是唯一核对源）');

    // 三列价格 → 多条柜型记录
    prices.forEach(p => {
      const r = Object.assign({}, row.rec);
      r['柜型'] = BT_PRICE[p[0]];
      r['海运费USD'] = p[1];
      rows.push({ line: row.line, col: p[0], rec: r, updateKey: row.updateKey,
                  notes: row.notes || [], from: { pol: polRaw, pod: podRaw, carrier: raw['船司'] } });
    });
    if (row.errs.length) row.errs.forEach(e => bad.push({ line: row.line, col: e[0], msg: e[1] }));
  }
  return { rows: rows, bad: bad };
}

async function previewBatch() {
  const text = $('bt-text').value;
  const res = btParse(text, BT.mode);
  BT.rows = res.rows; BT.bad = res.bad;
  $('bt-stat').textContent = '数据行 ' + res.rows.length + ' 条记录，结构报错 ' + res.bad.length + ' 处';
  const preview = '<table class="data-table"><thead><tr><th>行/列</th><th>归一后（船司 起运港→目的港 柜型 价格）</th><th>有效期</th><th>提示</th></tr></thead><tbody>'
    + res.rows.slice(0, 200).map(r => {
        const chg = [];
        if (r.from.carrier && r.rec['船司'] !== r.from.carrier) chg.push(r.from.carrier + '→' + r.rec['船司']);
        if (r.from.pol && r.rec['起运港'] !== r.from.pol) chg.push(r.from.pol + '→' + r.rec['起运港']);
        const p = r.rec['有效期起'] + (r.rec['有效期止'] ? ' ~ ' + r.rec['有效期止'] : '');
        return '<tr><td>' + r.line + ' / ' + esc(r.col) + '</td>'
          + '<td><b>' + esc(r.rec['船司']) + '</b> ' + esc(r.rec['起运港']) + '→' + esc(r.rec['目的港'])
          + ' ' + esc(r.rec['柜型']) + ' <b>' + esc(currencyPriceText(r.rec['币种'],r.rec['海运费USD'])) + '</b>'
          + (chg.length ? '<div style="font-size:11px;color:var(--accent)">归一：' + esc(chg.join('，')) + '</div>' : '') + '</td>'
          + '<td style="font-size:12px">' + esc(p || '—') + '</td>'
          + '<td style="font-size:11px;color:var(--ink-muted)">' + esc((r.notes || []).join('；') || '') + '</td></tr>';
      }).join('') + '</tbody></table>';
  const errs = res.bad.length ? ('<div style="margin-top:10px"><b style="color:#c2410c">结构报错 ' + res.bad.length
      + ' 处（这些行不会入库）</b><table class="data-table" style="margin-top:6px"><thead><tr><th>行</th><th>列</th><th>原因</th></tr></thead><tbody>'
      + res.bad.map(b => '<tr><td>' + b.line + '</td><td>' + esc(b.col) + '</td><td style="color:#c2410c">' + esc(b.msg) + '</td></tr>').join('')
      + '</tbody></table><button class="btn-ghost" style="margin-top:6px" onclick="downloadBatchErrors()">导出错误行 CSV</button></div>') : '';
  let stdBlock = '';
  if (res.rows.length) {
    const recs = res.rows.map(r => r.rec);
    try {
      const checks = await Promise.all(BT.targets.map(kind =>
        postJSON('/api/validate', { table: kind, records: recs }).then(d => ({ kind: kind, d: d }))));
      stdBlock = '<div style="margin-top:10px"><b>标准化预检</b>' + checks.map(c => {
        if (!c.d || !c.d.ok) return '<div style="font-size:12px;color:#c2410c;margin-top:4px">'
          + c.kind + ' 库校验失败：' + esc((c.d && c.d.error) || '') + '</div>';
        const badRows = (c.d.results || []).map((r, i) => r.ok ? null : { i: i, e: r.errors })
          .filter(Boolean).slice(0, 8);
        let s = '<div style="font-size:12px;margin-top:4px">' + (c.kind === 'rates' ? '运价' : '舱位')
          + '库：通过 <b style="color:var(--green)">' + c.d.good + '</b>'
          + (c.d.bad ? '，将被拒 <b style="color:#c2410c">' + c.d.bad + '</b>' : '');
        if (badRows.length) {
          s += '<div style="color:var(--ink-muted)">前 ' + badRows.length + ' 条：<div>' + badRows.map(x =>
            '第 ' + (res.rows[x.i] ? res.rows[x.i].line + '/' + res.rows[x.i].col : (x.i + 1)) + ' 行：'
            + esc((x.e[0] || {}).msg || '')).join('<br>') + '</div>';
        }
        return s + '</div>';
      }).join('') + '</div>';
    } catch (e) { stdBlock = '<div style="font-size:12px;color:#c2410c;margin-top:8px">标准化预检没跑起来：' + esc(e.message) + '</div>'; }
  }
  $('bt-report').innerHTML = preview + stdBlock + errs;
  $('bt-commit').disabled = !res.rows.length;
  toast(res.rows.length ? ('预检完成：结构可入库 ' + res.rows.length + ' 条，报错 ' + res.bad.length + ' 处')
                        : '没有可入库的行，看下面报错', res.bad.length ? 'error' : 'success');
}

function commitBatch() {
  if (!BT.rows.length) return;
  ensureToken().then(function () {
    if (!requireToken()) return;
    const btn = $('bt-commit');
    btn.disabled = true; btn.textContent = '入库中…';
    const t0 = Date.now();
    if (BT.mode === 'new') return btCommitNew(t0);
    btCommitRevise(t0);
  });
}

function btFinish(sum, errs, t0) {
  const btn = $('bt-commit');
  btn.textContent = '确认入库'; btn.disabled = !BT.rows.length;
  const added = Object.values(sum).reduce((a, s) => a + (s.accepted || 0), 0);
  const rev = Object.values(sum).reduce((a, s) => a + (s.revised || 0), 0);
  const rej = Object.values(sum).reduce((a, s) => a + (s.rejected || 0), 0);
  const perTarget = Object.keys(sum).map(k => (k === 'rates' ? '运价' : '舱位') + ' 新增' + (sum[k].accepted || 0) + '/更新' + (sum[k].revised || 0)).join('，');
  $('bt-stat').textContent = '入库完成：新增 ' + added + ' 更新 ' + rev + ' 拒绝 ' + rej + '，用时 ' + ((Date.now() - t0) / 1000).toFixed(1) + 's';
  let html = '<div style="padding:8px 10px;background:var(--accent-soft);border:1px solid var(--accent-border);border-radius:8px;font-size:13px">'
    + esc(perTarget) + (rej ? ' ｜ <b style="color:#c2410c">被标准化闸门拒绝 ' + rej + ' 条</b>' : '') + '</div>';
  if (errs.length) html += '<table class="data-table" style="margin-top:8px"><thead><tr><th>行/列</th><th>失败原因</th></tr></thead><tbody>'
    + errs.map(e => '<tr><td>' + esc(e.at) + '</td><td style="color:#c2410c">' + esc(e.msg) + '</td></tr>').join('') + '</tbody></table>';
  $('bt-report').innerHTML = html;
  toast(added + rev ? ('入库完成：新增 ' + added + '、更新 ' + rev + '，拒绝 ' + rej) : '一条都没进去，看下面原因',
        (rej || errs.length) ? 'error' : 'success');
  fetch('/api/stats').then(r => r.json()).then(st => {
    if (st && st.ok) $('nav-meta').innerHTML = latestMessageMetaHtml(st.latestMessage);
  }).catch(() => { /* 统计刷不到不影响入库结果 */ });
}

function btCommitNew(t0) {
  const recs = BT.rows.map(r => r.rec);
  const jobs = [];
  BT.targets.forEach(kind => {
    for (let i = 0; i < recs.length; i += 200) jobs.push({ kind: kind, off: i, part: recs.slice(i, i + 200) });
  });
  const sum = {}, errs = [];
  BT.targets.forEach(k => sum[k] = { accepted: 0, revised: 0, rejected: 0 });
  let k = 0;
  const next = () => {
    if (k >= jobs.length) return btFinish(sum, errs, t0);
    const job = jobs[k++];
    fetch('/api/push', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'x-push-token': S.token },
      body: JSON.stringify({ table: job.kind, records: job.part, origin: 'manual' }),
    }).then(r => r.json()).then(d => {
      if (d.ok) {
        sum[job.kind].accepted += d.accepted || 0;
        sum[job.kind].revised += d.revised || 0;
        sum[job.kind].rejected += (d.rejected || []).length;
        (d.rejected || []).forEach(rj => {
          const idx = job.part.indexOf(rj.record);
          const src = idx >= 0 ? BT.rows[job.off + idx] : null;
          errs.push({ at: (job.kind === 'rates' ? '运价 ' : '舱位 ') + (src ? src.line + ' / ' + src.col : '?'),
                      msg: ((rj.errors || [])[0] || {}).msg || '标准化校验未过' });
        });
      } else job.part.forEach((_, j) => errs.push({
        at: (job.kind === 'rates' ? '运价 ' : '舱位 ') + (BT.rows[job.off + j] ? BT.rows[job.off + j].line + ' / ' + BT.rows[job.off + j].col : '?'),
        msg: d.error || '入库失败' }));
      next();
    }).catch(e => { errs.push({ at: '批次' + k, msg: e.message }); next(); });
  };
  next();
}

/* 留痕更新：按 船司+起运港+目的港+ETD(+柜型) 定位当前生效行，匹配 0 条或多条一律报错不猜；对每个勾选的目标库各跑一遍 */
function btCommitRevise(t0) {
  const sum = {}, errs = [];
  BT.targets.forEach(k => sum[k] = { accepted: 0, revised: 0, rejected: 0 });
  const work = [];
  BT.targets.forEach(kind => BT.rows.forEach(item => work.push({ kind: kind, item: item })));
  let i = 0;
  const apiBase = kind => kind === 'rates' ? '/api/rates' : '/api/space';
  const step = () => {
    if (i >= work.length) return btFinish(sum, errs, t0);
    const { kind, item } = work[i++];
    const cur = BT_DEFAULT_STATUS[kind];
    const q = '?carrier=' + encodeURIComponent(item.rec['船司'])
            + '&pol=' + encodeURIComponent(item.rec['起运港'])
            + '&pod=' + encodeURIComponent(item.rec['目的港'])
            + '&status=' + encodeURIComponent(cur) + '&limit=50';
    $('bt-stat').textContent = '定位中 ' + i + '/' + work.length + ' …';
    fetch(apiBase(kind) + q).then(r => r.json()).then(d => {
      const hit = (d.rows || []).filter(x => (x.container_type || '') === item.rec['柜型']
                     && (!item.rec['船期ETD'] || (x.etd || '').slice(0, 10) === item.rec['船期ETD'].slice(0, 10)));
      if (item.updateKey) {
        const exact = (d.rows || []).filter(x => (x.content_key || '').startsWith(item.updateKey));
        if (exact.length === 1) return doRevise(exact[0]);
        return fail('指定指纹「' + item.updateKey + '」匹配到 ' + exact.length + ' 条');
      }
      if (hit.length !== 1) return fail('匹配到 ' + hit.length + ' 条当前生效记录，不敢猜');
      doRevise(hit[0]);
    }).catch(e => fail(e.message));
    function fail(msg) { errs.push({ at: (kind === 'rates' ? '运价 ' : '舱位 ') + item.line + ' / ' + item.col, msg: msg }); step(); }
    function doRevise(row) {
      const fields = Object.assign({}, item.rec);
      fields['记录状态'] = cur;
      fetch('/api/record/revise', {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'x-push-token': S.token },
        body: JSON.stringify({ table: kind, content_key: row.content_key, fields: fields }),
      }).then(r => r.json()).then(d => {
        if (d.ok) { sum[kind].revised += 1; }
        else errs.push({ at: (kind === 'rates' ? '运价 ' : '舱位 ') + item.line + ' / ' + item.col, msg: d.error || '更新失败' });
        step();
      }).catch(e => { errs.push({ at: (kind === 'rates' ? '运价 ' : '舱位 ') + item.line + ' / ' + item.col, msg: e.message }); step(); });
    }
  };
  step();
}

function downloadBatchErrors() {
  const body = BT.bad.map(b => '"' + b.line + '","' + b.col + '","' + String(b.msg).replace(/"/g, '""') + '"').join('\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff行,列,原因\n' + body, { type: 'text/csv' }]));
  a.download = '批量导入_错误行_' + new Date().toISOString().slice(0, 10) + '.csv';
  a.click();
}

function downloadBatchTemplate() {
  const demo = ['马士基', '南沙', 'Santos/Manzanillo', '2350', '2850', '', '9.10-9.16', '7', '滞期费另计', '南美东',
                '2026-09-18', '35', '300', '南沙-南美东运价群', '张三', 'MAERSK 南沙-Santos 20GP 2350 40HQ 2850 9.10-9.16', '1', ''];
  const csv = '\ufeff' + BT_COLS.join(',') + '\n"' + demo.join('","') + '"\n';
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
  a.download = '运价批量导入模板_' + new Date().toISOString().slice(0, 10) + '.csv';
  a.click();
  toast('模板已下载（带一行示例）；.xlsx 请在本机用 batch_import.py 转换', 'success');
}

$('bt-file') && $('bt-file').addEventListener('change', function (e) {
  const f = e.target.files && e.target.files[0];
  if (!f) return;
  const rd = new FileReader();
  rd.onload = function () { $('bt-text').value = String(rd.result || ''); previewBatch(); };
  rd.readAsText(f, 'utf-8');
});

function clearBatch() {
  $('bt-text').value = ''; $('bt-report').innerHTML = ''; $('bt-stat').textContent = '';
  BT.rows = []; BT.bad = [];
  document.querySelectorAll('#bt-mode-tabs button').forEach(b => b.classList.toggle('active', b.dataset.mode === BT.mode));
  document.querySelectorAll('#bt-target-tabs button').forEach(b => b.classList.toggle('active', BT.targets.includes(b.dataset.t)));
  $('bt-commit').disabled = true;
}


