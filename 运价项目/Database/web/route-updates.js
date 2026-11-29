(function () {
  'use strict';

  const UPDATES_API = '/api/sales/route-updates?days=7&limit=100';
  const WATCH_API = '/api/sales/route-watches';
  const WATCH_DELETE_API = '/api/sales/route-watches/delete';
  const READ_API = '/api/sales/route-updates/read';
  const COMPANY_QUERY_API = '/api/company-rates/query';
  const COMPANY_TASK_API = '/api/company-rates/tasks';
  const COMPANY_FRESH_CACHE_SECONDS = 15 * 60;
  const COMPANY_REFRESH_POLL_MS = 1500;
  const COMPANY_REFRESH_MAX_POLLS = 40;
  const CONTAINER_ORDER = ['20GP', '40GP', '40HQ/HC', '40NOR', '45HQ/HC'];
  const EVENT_LABELS = {
    price_down: '降价',
    new: '最新',
    price_up: '涨价',
    expiring: '即将失效',
    no_change: '价格稳定',
  };
  const EVENT_ORDER = {price_down: 0, new: 1, price_up: 2, expiring: 3, no_change: 4};
  const CHART_COLORS = ['#0f766e', '#2563a6', '#d97706', '#b42318', '#7c3aed', '#0e7490', '#4d7c0f', '#9a3412'];
  const FILTERS = [
    ['all', '全部'],
    ['new', '最新'],
    ['changed', '价格变化'],
    ['expiring', '即将失效'],
  ];
  const STATE = {
    user: '',
    data: null,
    filter: 'all',
    chartStates: new Map(),
    inquiryGroupModes: new Map(),
    inquiryGroupOpen: new Set(),
    visibleOffers: [],
    visibleGroups: [],
    detailSelections: {},
    rateDetailCache: new Map(),
    inquiryTaskCache: new Map(),
    inquiryRefresh: new Map(),
    busy: false,
    sequence: 0,
    mounted: false,
    root: null,
  };

  const root = () => document.getElementById('route-update-page');
  const escapeHtml = value => String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  const text = value => String(value == null ? '' : value).trim();
  const displayPort = value => String(value == null ? '' : value).replace(/\s*[（(][A-Za-z]{2}[)）]\s*$/, '');
  const watchKey = watch => [watch.kind, watch.pol || '', watch.pod || '', watch.route || ''].join('\u0000');
  const laneKey = row => [row.pol || '', row.pod || '', row.route || ''].join('\u0000');
  const validText = value => {
    const raw = text(value);
    return raw ? raw.slice(5, 10).replace('-', '/') : '未标';
  };
  const updatedText = value => {
    const raw = text(value);
    return raw ? raw.slice(5, 16).replace('-', '/') : '未标';
  };
  const scoreText = value => {
    const score = Number(value) || 0;
    if (score >= 10) return score.toFixed(0);
    if (score >= 1) return score.toFixed(1).replace(/\.0$/, '');
    return score.toFixed(2);
  };
  const priceText = (value, currency) => {
    const number = Number(value);
    if (!Number.isFinite(number)) return '—';
    return (text(currency) || 'USD') + ' ' + number.toLocaleString('en-US', {maximumFractionDigits: 2});
  };
  const sortedContainers = keys => Array.from(keys).sort((left, right) => {
    const li = CONTAINER_ORDER.indexOf(left), ri = CONTAINER_ORDER.indexOf(right);
    return (li < 0 ? 99 : li) - (ri < 0 ? 99 : ri) || left.localeCompare(right);
  });

  async function requestJson(path, options) {
    const response = await fetch(path, options);
    const result = await response.json().catch(() => null);
    if (!response.ok || !result || result.ok !== true) throw new Error(result?.error || '请求失败');
    return result.data ?? result;
  }

  function showToast(message, type) {
    if (typeof toast === 'function') toast(message, type);
  }

  function loadingMarkup() {
    return '<div class="ru-shell" aria-busy="true"><div class="ru-loading">'
      + '<span class="skeleton"></span><span class="skeleton"></span><span class="skeleton"></span>'
      + '</div></div>';
  }

  function errorMarkup(message) {
    return '<div class="state-card ru-error"><strong>暂时读不到航线</strong><p>' + escapeHtml(message)
      + '</p><button type="button" data-ru-action="refresh">重试</button></div>';
  }

  function headerMarkup(data) {
    const total = Number(data.total) || 0;
    const unread = Number(data.unread) || 0;
    return '<header class="ru-page-head">'
      + '<div><h1 id="route-update-title">我的航线</h1><p>' + total + ' 条当前报价'
      + (unread ? ' · <strong>' + unread + ' 条新变化</strong>' : '') + '</p></div>'
      + '<div class="ru-page-actions"><button type="button" class="ru-copy-button" data-ru-action="copy-all">'
      + '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="11" height="11" rx="1.5"/><path d="M16 8V5.5A1.5 1.5 0 0 0 14.5 4h-9A1.5 1.5 0 0 0 4 5.5v9A1.5 1.5 0 0 0 5.5 16H8"/></svg>复制报价表</button>'
      + '<button type="button" class="ru-icon-button" data-ru-action="refresh" title="刷新航线报价" aria-label="刷新航线报价">'
      + '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7"/></svg></button>'
      + '</div></header>';
  }

  function suggestionMarkup(suggestions, watches) {
    suggestions = (suggestions || []).filter(item => item.kind === 'lane' && item.pol && item.pod);
    const watched = new Set(watches.map(watchKey));
    if (!suggestions.length) return '';
    return '<section class="ru-suggestions" aria-labelledby="ru-suggest-title">'
      + '<div class="ru-suggest-head"><h2 id="ru-suggest-title">常用航线建议</h2><span>近 30 天主动查询 · 实时重算</span></div>'
      + '<div class="ru-suggest-list">' + suggestions.map((item, index) => {
        const isWatched = watched.has(watchKey(item));
        return '<button type="button" class="ru-suggest-item' + (isWatched ? ' is-watched' : '') + '"'
          + ' data-ru-action="suggest-watch" data-suggest-index="' + index + '"' + (isWatched ? ' disabled' : '') + '>'
          + '<span><b>' + escapeHtml(item.label) + '</b><small>' + escapeHtml(item.kind === 'lane' ? '常用航线' : item.kind === 'pol' ? '起运港' : item.kind === 'pod' ? '目的港' : '航线') + '</small></span>'
          + '<span class="ru-suggest-score">' + (isWatched ? '已关注' : '＋ 关注') + '<small title="近 30 天出现 ' + escapeHtml(item.count) + ' 次">t½ ' + scoreText(item.score) + '</small></span>'
          + '</button>';
      }).join('') + '</div></section>';
  }

  function watchTypeLabel(kind) {
    return {lane: '航线', pol: '起运港', pod: '目的港', route: '航线范围'}[kind] || kind;
  }

  function watchesMarkup(watches) {
    return '<section class="ru-watch-section" aria-labelledby="ru-watch-title">'
      + '<div class="ru-watch-cards">' + (watches.length ? watches.map(watch => '<article class="ru-watch-card" data-watch-id="' + escapeHtml(watch.watch_id) + '">'
        + '<div class="ru-watch-card-copy"><span class="ru-watch-kind">' + escapeHtml(watchTypeLabel(watch.kind)) + '</span><strong>' + escapeHtml(watch.label) + '</strong></div>'
        + '<button type="button" data-ru-action="delete-watch" data-watch-id="' + escapeHtml(watch.watch_id) + '" aria-label="取消关注 ' + escapeHtml(watch.label) + '" title="取消关注">×</button>'
        + '</article>').join('') : '<span class="ru-watch-empty">还没有关注航线</span>') + '</div>'
      + '<form class="ru-watch-form" data-ru-form="watch">'
      + '<label><span>起运港</span><input data-ac="pol" data-nogroup="1" data-open-on-focus="1" autocomplete="off" placeholder="输入起运港"></label>'
      + '<label><span>目的港</span><input data-ac="pod" data-nogroup="1" data-open-on-focus="1" autocomplete="off" placeholder="输入目的港"></label>'
      + '<button type="submit">添加关注</button>'
      + '</form></section>';
  }

  function offerMatchesFilter(offer, filter) {
    if (filter === 'new') return offer.event_type === 'new';
    if (filter === 'changed') return ['price_down', 'price_up'].includes(offer.event_type);
    if (filter === 'expiring') return Number.isFinite(Number(offer.expiring_days)) && Number(offer.expiring_days) <= 7;
    return true;
  }

  function buildGroups(data, filter) {
    const groups = new Map();
    const ensure = (pol, pod, route) => {
      const key = laneKey({pol, pod, route});
      if (!groups.has(key)) groups.set(key, {key, pol, pod, route, offers: [], placeholder: false});
      return groups.get(key);
    };
    for (const watch of data.watches || []) {
      if (watch.kind === 'lane') ensure(watch.pol, watch.pod, watch.route || '').placeholder = true;
    }
    for (const offer of data.rows || []) {
      if (!offerMatchesFilter(offer, filter)) continue;
      ensure(offer.pol, offer.pod, offer.route).offers.push(offer);
    }
    const list = Array.from(groups.values()).filter(group => group.offers.length || (filter === 'all' && group.placeholder));
    list.forEach(group => {
      group.offers.sort((left, right) => {
        const status = (EVENT_ORDER[left.event_type] ?? 9) - (EVENT_ORDER[right.event_type] ?? 9);
        return status || text(right.updated_at).localeCompare(text(left.updated_at)) || text(left.carrier).localeCompare(text(right.carrier));
      });
      group.updated = group.offers.reduce((value, offer) => text(offer.updated_at) > value ? text(offer.updated_at) : value, '');
      group.placeholder = !group.offers.length;
    });
    return list.sort((left, right) => text(right.updated).localeCompare(text(left.updated)) || left.key.localeCompare(right.key));
  }

  function filterCounts(data) {
    const rows = data.rows || [];
    return {
      all: rows.length,
      new: rows.filter(row => offerMatchesFilter(row, 'new')).length,
      changed: rows.filter(row => offerMatchesFilter(row, 'changed')).length,
      expiring: rows.filter(row => offerMatchesFilter(row, 'expiring')).length,
    };
  }

  function filterMarkup(data) {
    const counts = filterCounts(data);
    return '<div class="ru-filters" role="tablist" aria-label="航线状态">' + FILTERS.map(([key, label]) =>
      '<button type="button" role="tab" aria-selected="' + (STATE.filter === key ? 'true' : 'false') + '"'
      + ' class="' + (STATE.filter === key ? 'active' : '') + '" data-ru-action="filter" data-filter="' + key + '">'
      + label + '<span>' + counts[key] + '</span></button>').join('') + '</div>';
  }

  function routeLabel(offer) {
    return displayPort(offer.pol) + ' → ' + displayPort(offer.pod) + (offer.carrier ? ' · ' + offer.carrier : '');
  }

  function offerQuoteKey(offer) {
    const reference = offer.entry_ids?.length
      ? offer.entry_ids.slice().sort().join('|')
      : [offer.pol, offer.pod, offer.carrier, offer.valid_to, offer.etd].join('|');
    return 'route-update:' + reference;
  }

  function historyFor(offer, container) {
    const history = Array.isArray(offer.price_history?.[container]) ? offer.price_history[container] : [];
    if (history.length) return history.map(point => ({...point}));
    const cab = offer.cabs?.[container];
    return cab && Number.isFinite(Number(cab.price))
      ? [{at:offer.updated_at || offer.valid_from || '', price:cab.price, currency:cab.currency || 'USD', entry_id:cab.entry_id || '', is_current:true}]
      : [];
  }

  function weekStart(time) {
    const date = new Date(time);
    date.setHours(0, 0, 0, 0);
    const daysFromMonday = (date.getDay() + 6) % 7;
    date.setDate(date.getDate() - daysFromMonday);
    return date.getTime();
  }

  function lineSeries(offers, container, currency) {
    const groups = new Map();
    for (const offer of offers) {
      const history = historyFor(offer, container);
      if (!history.length) continue;
      const points = history.map(point => ({
        time: Date.parse(String(point.at || '').replace(' ', 'T')),
        at: point.at,
        price: Number(point.price),
        currency: point.currency || currency || 'USD',
        entry_id: point.entry_id || '',
        is_current: point.is_current === true,
      })).filter(point => Number.isFinite(point.time) && Number.isFinite(point.price) && point.currency === currency)
        .sort((left, right) => left.time - right.time);
      if (!points.length) continue;
      const key = [offer.pol || '', offer.pod || '', offer.route || '', offer.carrier || '未标船司'].join('\u0000');
      const group = groups.get(key) || {offer, points: []};
      group.points.push(...points);
      groups.set(key, group);
    }
    const weeklyGroups = Array.from(groups.values()).map(group => {
      const buckets = new Map();
      for (const point of group.points) {
        const key = weekStart(point.time);
        const bucket = buckets.get(key) || [];
        bucket.push(point);
        buckets.set(key, bucket);
      }
      return {group, buckets, first:buckets.size ? Math.min(...buckets.keys()) : 0};
    });
    const latestWeek = Math.max(...weeklyGroups.map(group => Math.max(...group.buckets.keys())), -Infinity);
    const series = [];
    for (const item of weeklyGroups) {
      const points = [];
      let carried = null;
      for (let week = item.first; week <= latestWeek; week += 7 * 24 * 60 * 60 * 1000) {
        const bucket = item.buckets.get(week) || [];
        if (bucket.length) {
          const prices = bucket.map(point => point.price);
          const low = Math.min(...prices), high = Math.max(...prices);
          carried = {time:week, at:new Date(week).toISOString(), price:(low + high) / 2,
            low, high, sample_count:bucket.length, carried:false};
        } else if (carried) {
          carried = {...carried, time:week, at:new Date(week).toISOString(), carried:true};
        }
        if (carried) points.push({...carried});
      }
      if (!points.length) continue;
      const offer = item.group.offer;
      const carrier = offer.carrier || '未标船司';
      series.push({label:carrier, offer, points, current:points[points.length - 1].price});
    }
    return series.sort((left, right) => left.current - right.current || left.label.localeCompare(right.label)).slice(0, 8);
  }

  function lineChartCurrencies(offers, container) {
    const values = new Set();
    for (const offer of offers) {
      for (const point of historyFor(offer, container)) {
        if (Number.isFinite(Number(point.price))) values.add(point.currency || 'USD');
      }
    }
    return Array.from(values).sort((left, right) => left === 'USD' ? -1 : right === 'USD' ? 1 : left.localeCompare(right));
  }

  function niceAxis(minimum, maximum, tickCount = 5) {
    const span = Math.max(1, maximum - minimum);
    const rough = span / Math.max(2, tickCount - 1);
    const power = Math.pow(10, Math.floor(Math.log10(rough)));
    const normalized = rough / power;
    const factor = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10;
    const step = factor * power;
    const min = Math.max(0, Math.floor((minimum - span * .08) / step) * step);
    const max = Math.ceil((maximum + span * .08) / step) * step;
    const ticks = [];
    for (let value = min; value <= max + step / 2; value += step) ticks.push(Number(value.toFixed(6)));
    return {min, max, ticks};
  }

  function chartStateFor(watchKey) {
    const key = String(watchKey || 'default');
    if (!STATE.chartStates.has(key)) STATE.chartStates.set(key, {container:'', currency:''});
    return STATE.chartStates.get(key);
  }

  function changeChartMarkup(offers, chartState, sourceLabel = '内询单') {
    const containers = sortedContainers(new Set(offers.flatMap(offer => Object.keys(offer.cabs || {}))));
    if (!containers.includes(chartState.container)) chartState.container = containers[0] || '';
    const currencies = lineChartCurrencies(offers, chartState.container);
    if (!currencies.includes(chartState.currency)) chartState.currency = currencies.includes('USD') ? 'USD' : currencies[0] || 'USD';
    const series = lineSeries(offers, chartState.container, chartState.currency);
    const controls = '<div class="ru-line-controls"><div class="ru-chart-tabs" role="tablist" aria-label="柜型">'
      + containers.map(container => '<button type="button" role="tab" aria-selected="' + (container === chartState.container ? 'true' : 'false') + '" class="' + (container === chartState.container ? 'active' : '') + '" data-ru-action="chart-container" data-container="' + escapeHtml(container) + '">' + escapeHtml(container) + '</button>').join('')
      + '</div>' + (currencies.length > 1 ? '<div class="ru-chart-tabs ru-currency-tabs" role="tablist" aria-label="币种">' + currencies.map(currency => '<button type="button" role="tab" aria-selected="' + (currency === chartState.currency ? 'true' : 'false') + '" class="' + (currency === chartState.currency ? 'active' : '') + '" data-ru-action="chart-currency" data-currency="' + escapeHtml(currency) + '">' + escapeHtml(currency) + '</button>').join('') + '</div>' : '') + '</div>';
    if (!series.length) return '<article class="ru-chart ru-chart-line"><header><div><h3>价格走势</h3><span>' + escapeHtml(sourceLabel) + ' · 周中间价 · 按船司</span></div>' + controls + '</header><div class="ru-chart-empty">当前柜型还没有可绘制的' + escapeHtml(sourceLabel) + '历史</div></article>';
    const allPoints = series.flatMap(item => item.points);
    const times = Array.from(new Set(allPoints.map(point => point.time))).sort((left, right) => left - right);
    const minTime = times[0], maxTime = times[times.length - 1];
    const prices = allPoints.map(point => point.price);
    const axis = niceAxis(Math.min(...prices), Math.max(...prices));
    const width = 860, height = 286, left = 66, right = 78, top = 16, bottom = 44;
    const plotWidth = width - left - right, plotHeight = height - top - bottom;
    const xFor = time => times.length === 1 ? left + plotWidth / 2 : left + (time - minTime) / Math.max(1, maxTime - minTime) * plotWidth;
    const yFor = price => top + (axis.max - price) / Math.max(1, axis.max - axis.min) * plotHeight;
    const dateLabel = time => {
      const date = new Date(time);
      return String(date.getMonth() + 1).padStart(2, '0') + '-' + String(date.getDate()).padStart(2, '0');
    };
    const tickIndexes = Array.from(new Set([0, Math.round((times.length - 1) * .25), Math.round((times.length - 1) * .5), Math.round((times.length - 1) * .75), times.length - 1]));
    const grid = axis.ticks.map(value => {
      const y = yFor(value);
      return '<line class="ru-chart-grid-line" x1="' + left + '" y1="' + y.toFixed(2) + '" x2="' + (width - right) + '" y2="' + y.toFixed(2) + '"></line>'
        + '<text class="ru-chart-y-label" x="' + (left - 9) + '" y="' + (y + 3).toFixed(2) + '" text-anchor="end">$' + Number(value).toLocaleString('en-US') + '</text>';
    }).join('');
    const verticalGrid = tickIndexes.map(index => {
      const x = xFor(times[index]);
      return '<line class="ru-chart-grid-line is-vertical" x1="' + x.toFixed(2) + '" y1="' + top + '" x2="' + x.toFixed(2) + '" y2="' + (height - bottom) + '"></line>'
        + '<text class="ru-chart-x-label" x="' + x.toFixed(2) + '" y="' + (height - 18) + '" text-anchor="middle">' + escapeHtml(dateLabel(times[index])) + '</text>';
    }).join('');
    const paths = series.map((item, seriesIndex) => {
      const color = CHART_COLORS[seriesIndex % CHART_COLORS.length];
      const path = item.points.map((point, index) => (index ? 'L' : 'M') + xFor(point.time).toFixed(2) + ' ' + yFor(point.price).toFixed(2)).join(' ');
      const points = item.points.map(point => {
        const detail = point.carried
          ? '当周无报价 · 沿用 ' + priceText(point.price, chartState.currency)
          : '周中间价 ' + priceText(point.price, chartState.currency) + ' · 低 ' + priceText(point.low, chartState.currency) + ' / 高 ' + priceText(point.high, chartState.currency) + ' · ' + point.sample_count + ' 个点';
        return '<circle class="ru-chart-point" cx="' + xFor(point.time).toFixed(2) + '" cy="' + yFor(point.price).toFixed(2) + '" r="3.6" fill="' + color + '"><title>' + escapeHtml(dateLabel(point.time) + ' · ' + detail) + '</title></circle>';
      }).join('');
      return '<g class="ru-chart-series" data-series-index="' + seriesIndex + '"><path d="' + path + '" fill="none" stroke="' + color + '" stroke-width="2.2" vector-effect="non-scaling-stroke"></path>' + points + '</g>';
    }).join('');
    const endpointLabels = series.map((item, index) => {
      const point = item.points[item.points.length - 1];
      return '<text class="ru-chart-end-label" x="' + (width - right + 8) + '" y="' + (yFor(point.price) + 3).toFixed(2) + '" fill="' + CHART_COLORS[index % CHART_COLORS.length] + '">' + escapeHtml(priceText(point.price, chartState.currency)) + '</text>';
    }).join('');
    const legend = series.map((item, index) => '<div class="ru-line-legend-item"><i style="background:' + CHART_COLORS[index % CHART_COLORS.length] + '"></i><span>' + escapeHtml(item.label) + '</span></div>').join('');
    return '<article class="ru-chart ru-chart-line"><header><div><h3>价格走势</h3><span>' + escapeHtml(sourceLabel) + ' · ' + escapeHtml(chartState.container) + ' · ' + escapeHtml(chartState.currency) + ' · 周中间价 · 按船司</span></div>' + controls + '</header>'
      + '<div class="ru-line-chart"><svg class="ru-price-chart" viewBox="0 0 ' + width + ' ' + height + '" role="img" aria-label="' + escapeHtml(chartState.container + ' 价格历史折线图') + '">'
      + '<text class="ru-chart-axis-title" x="' + left + '" y="10">' + escapeHtml(chartState.currency) + '</text>'
      + grid + verticalGrid + '<line class="ru-chart-axis" x1="' + left + '" y1="' + (height - bottom) + '" x2="' + (width - right) + '" y2="' + (height - bottom) + '"></line>' + paths + endpointLabels + '</svg>'
      + '<div class="ru-line-legend">' + legend + '</div></div></article>';
  }

  function spreadChartMarkup(offers) {
    const byContainer = new Map();
    for (const offer of offers) {
      for (const [container, cab] of Object.entries(offer.cabs || {})) {
        const price = Number(cab.price);
        if (!Number.isFinite(price)) continue;
        if (!byContainer.has(container)) byContainer.set(container, []);
        byContainer.get(container).push({price, currency:cab.currency || 'USD', carrier:offer.carrier || '未标船司', route:routeLabel(offer)});
      }
    }
    const rows = sortedContainers(byContainer.keys()).map(container => {
      const byCarrier = new Map();
      for (const entry of byContainer.get(container)) {
        const current = byCarrier.get(entry.carrier);
        if (!current || entry.price < current.price) byCarrier.set(entry.carrier, entry);
      }
      const carrierCount = byCarrier.size;
      const entries = Array.from(byCarrier.values()).sort((left, right) => left.price - right.price);
      const low = entries[0], high = entries[entries.length - 1];
      const points = entries.map((entry, index) => {
        const position = entries.length === 1 ? 50 : 8 + index / (entries.length - 1) * 84;
        return '<span class="ru-spread-point ru-tone-' + (index % 4) + (index % 2 ? ' is-below' : '') + '" style="left:' + position.toFixed(2) + '%" title="' + escapeHtml(entry.carrier + ' · ' + priceText(entry.price, entry.currency)) + '"><b>' + escapeHtml(entry.carrier) + '</b><i></i></span>';
      }).join('');
      return '<div class="ru-spread-row"><div class="ru-spread-row-head"><div class="ru-spread-label"><strong>' + escapeHtml(container) + '</strong><small>' + byContainer.get(container).length + ' 条报价 · ' + carrierCount + ' 家船司</small></div>'
        + '<div class="ru-spread-range"><span>' + escapeHtml(priceText(low.price, low.currency)) + '</span><i></i><span>' + escapeHtml(priceText(high.price, high.currency)) + '</span></div></div>'
        + '<div class="ru-spread-plot"><span class="ru-spread-track"></span>' + points + '</div></div>';
    }).join('');
    return '<article class="ru-chart ru-chart-spread"><header><div><h3>柜型价差</h3><span>最低价到最高价</span></div><b>' + byContainer.size + '</b></header>'
      + (rows ? '<div class="ru-spread-chart">' + rows + '</div>' : '<div class="ru-chart-empty">当前报价没有可比柜型价</div>') + '</article>';
  }

  function insightsMarkup(card) {
    const source = chartSource(card);
    if (!source.offers.length) return '';
    return '<details class="ru-analysis" data-watch-key="' + escapeHtml(card.key) + '"><summary><span>价格走势与柜型价差</span><small>展开分析</small></summary>'
      + '<section class="ru-insights" aria-label="航线报价图表">'
      + '<div class="ru-chart-grid">' + changeChartMarkup(source.offers, chartStateFor(card.key), source.label) + spreadChartMarkup(source.offers) + '</div></section></details>';
  }

  function eventBadge(offer, changes) {
    if (!EVENT_LABELS[offer.event_type]) return '';
    const latestDate = offer.event_type === 'new' && offer.updated_at ? validText(offer.updated_at) : '';
    return '<span class="ru-event-chip is-' + escapeHtml(offer.event_type) + '"' + (changes ? ' title="' + escapeHtml(changes) + '"' : '') + '>'
      + escapeHtml(EVENT_LABELS[offer.event_type]) + (latestDate ? '<time class="ru-event-date">' + escapeHtml(latestDate) + '</time>' : '') + '</span>';
  }

  function validFromText(value) {
    const raw = text(value);
    return raw ? raw.slice(5, 10).replace('-', '/') : '—';
  }

  function routeCards(data, filter) {
    const rows = data.rows || [];
    return (data.watches || []).map((watch, groupIndex) => ({
      key: watch.watch_id || watch.label,
      title: watch.label,
      kind: watch.kind,
      pol: watch.pol || '',
      pod: watch.pod || '',
      route: watch.route || '',
      groupIndex,
      inquiry: watch.inquiry || {prices: [], lowest_by_container: {}, queried_at: ''},
      offers: rows.filter(offer => (offer.matches || []).includes(watch.label) && offerMatchesFilter(offer, filter)),
    }));
  }

  function lowestPublished(offers) {
    const found = {};
    offers.forEach(offer => {
      Object.entries(offer.cabs || {}).forEach(([container, cab]) => {
        const price = Number(cab?.price);
        if (!Number.isFinite(price)) return;
        const current = found[container];
        if (!current || price < current.price) {
          found[container] = {container, price, currency:cab.currency || 'USD', carrier:offer.carrier || '未标船司', offer};
        }
      });
    });
    Object.values(found).forEach(item => {
      item.change = (item.offer?.changes || []).find(change => change.container_type === item.container) || null;
    });
    return found;
  }

  function inquiryPriceChange(price, prices) {
    const history = (prices || []).filter(row =>
      String(row.container_type || '') === String(price.container_type || price.container || '') &&
      String(row.carrier || '') === String(price.carrier || '') &&
      String(row.currency || 'USD') === String(price.currency || 'USD') &&
      Number.isFinite(Number(row.price)))
      .sort((left, right) => text(right.queried_at).localeCompare(text(left.queried_at)));
    const currentIndex = history.findIndex(row => Number(row.price) === Number(price.price));
    if (currentIndex < 0) return null;
    const previous = history.slice(currentIndex + 1).find(row => Number(row.price) !== Number(price.price));
    if (!previous) return null;
    return {before:Number(previous.price), after:Number(price.price),
      direction:Number(price.price) < Number(previous.price) ? 'down' : 'up',
      currency:price.currency || 'USD'};
  }

  function detailSelection(card) {
    return STATE.detailSelections[card.key] || null;
  }

  function selectionMatches(card, source, container, price) {
    const selected = detailSelection(card);
    return selected && selected.source === source && selected.container === container &&
      Number(selected.price) === Number(price);
  }

  function minSummaryMarkup(card) {
    const published = lowestPublished(card.offers);
    const inquiry = card.inquiry?.lowest_by_container || {};
    Object.values(inquiry).forEach(item => {
      item.change = inquiryPriceChange(item, card.inquiry?.prices || []);
    });
    const containers = sortedContainers(new Set([...Object.keys(published), ...Object.keys(inquiry)]));
    if (!containers.length) return '<div class="ru-route-empty">暂无可用价格</div>';
    const priceMarkup = (price, fallback, source, container) => {
      const available = Number.isFinite(Number(price?.price));
      const value = available ? priceText(price.price, price.currency) : '—';
      const note = available ? price.carrier : fallback;
      const direction = price?.change?.direction === 'down' ? 'down' : price?.change?.direction === 'up' ? 'up' : '';
      const previous = available && Number.isFinite(Number(price?.change?.before)) && Number(price.change.before) !== Number(price.price)
        ? '<span class="ru-summary-price-old">' + escapeHtml(priceText(price.change.before, price.currency)) + '<i aria-hidden="true">→</i></span>' : '<span class="ru-summary-price-old"></span>';
      const content = '<span class="ru-route-summary-price' + (available ? '' : ' is-empty') + (direction ? ' is-' + direction : '') + '">' + previous + '<b class="ru-summary-current">' + escapeHtml(value) + '</b><small>' + escapeHtml(note || '') + '</small></span>';
      if (!available) return content;
      const selected = selectionMatches(card, source, container, price.price);
      return '<button type="button" class="ru-summary-price-button' + (selected ? ' is-selected' : '') + '" data-ru-action="select-price" data-watch-key="' + escapeHtml(card.key) + '" data-source="' + source + '" data-container="' + escapeHtml(container) + '" data-price="' + escapeHtml(Number(price.price)) + '" aria-pressed="' + String(selected) + '" title="查看 ' + escapeHtml(container) + ' 对应条目">' + content + '</button>';
    };
    const sources = [
      {key:'market', label:'群运价', fallback:'无报价', prices:published},
      {key:'inquiry', label:'内询单', fallback:'暂无', prices:inquiry},
    ];
    const desktop = '<table class="data-table sales-rate-table ru-rate-table ru-route-summary-table is-desktop" style="--ru-summary-columns:' + containers.length + '">'
      + '<colgroup><col class="ru-route-summary-source-col" style="width:132px">' + containers.map(() => '<col class="ru-route-summary-price-col">').join('') + '</colgroup><thead><tr>'
      + '<th>价格来源</th>' + containers.map(container => '<th class="ru-route-summary-container-head" data-container="' + escapeHtml(container) + '">' + escapeHtml(container) + '</th>').join('') + '</tr></thead><tbody>'
      + sources.map(source => '<tr class="qrow" data-source="' + source.key + '">'
        + '<td class="ru-route-summary-source" data-label="价格来源"><span class="ru-min-source is-' + source.key + '">' + source.label + '</span></td>'
        + containers.map(container => '<td class="price ru-summary-price-cell' + (selectionMatches(card, source.key, container, source.prices[container]?.price) ? ' is-selected' : '') + '" data-label="' + escapeHtml(container) + '">' + priceMarkup(source.prices[container], source.fallback, source.key, container) + '</td>').join('')
        + '</tr>').join('') + '</tbody></table>';
    const mobile = '<table class="data-table sales-rate-table ru-rate-table ru-route-summary-table is-mobile">'
      + '<colgroup><col class="ru-route-summary-container-col"><col class="ru-route-summary-price-col"><col class="ru-route-summary-price-col"></colgroup><thead><tr>'
      + '<th>柜型</th><th>群运价</th><th>内询单</th></tr></thead><tbody>' + containers.map(container => {
      const market = published[container];
      const asked = inquiry[container];
      return '<tr class="qrow" data-container="' + escapeHtml(container) + '">'
        + '<td data-label="柜型"><span class="badge badge-type">' + escapeHtml(container) + '</span></td>'
        + '<td class="price ru-summary-price-cell' + (selectionMatches(card, 'market', container, market?.price) ? ' is-selected' : '') + '" data-label="群运价">' + priceMarkup(market, '无报价', 'market', container) + '</td>'
        + '<td class="price ru-summary-price-cell' + (selectionMatches(card, 'inquiry', container, asked?.price) ? ' is-selected' : '') + '" data-label="内询单">' + priceMarkup(asked, '暂无', 'inquiry', container) + '</td>'
        + '</tr>';
    }).join('') + '</tbody></table>';
    return '<div class="ru-route-summary-table-wrap">' + desktop + mobile + '</div>';
  }

  function offerTableMarkup(card, allRows, selection) {
    const rows = card.offers.map(offer => ({offer, groupIndex:card.groupIndex}))
      .filter(({offer}) => !selection || (offer.cabs?.[selection.container] &&
        Number(offer.cabs[selection.container].price) === Number(selection.price)));
    if (!rows.length) return '<div class="ru-route-empty">当前筛选没有群运价</div>';
    // 联动筛选只收窄条目，不能收窄柜型列；否则只有 40HQ 的条目会把表压成单列。
    const containers = sortedContainers(new Set(card.offers.flatMap(offer => Object.keys(offer.cabs || {}))));
    const priceCell = (offer, container) => {
      const cab = offer.cabs?.[container];
      const price = Number(cab?.price);
      if (!cab || !Number.isFinite(price)) return '<td class="price" data-label="' + escapeHtml(container) + '">—</td>';
      const change = (offer.changes || []).find(item => item.container_type === container);
      const direction = change?.direction === 'down' ? 'down' : change?.direction === 'up' ? 'up' : '';
      const hasChange = direction && change.before != null && Number(change.before) !== price;
      const previous = hasChange
        ? '<small class="ru-price-previous">' + escapeHtml(priceText(change.before, cab.currency || 'USD')) + '<i aria-hidden="true">→</i></small>' : '';
      return '<td class="price sales-price-cell' + (selection?.container === container ? ' is-linked' : '') + '" data-label="' + escapeHtml(container) + '"><span class="ru-price-stack"><b class="ru-price-current' + (direction ? ' is-' + direction : '') + '">' + escapeHtml(currencyPriceText(cab.currency || 'USD', String(price))) + '</b>' + previous + '</span></td>';
    };
    const body = rows.map(({offer, groupIndex}) => {
      const index = allRows.findIndex(row => row.offer === offer && row.groupIndex === groupIndex);
      const quoteKey = offerQuoteKey(offer);
      const selected = S.sales.quoteSelection.has(quoteKey);
      const detailEntryId = String(offer.cabs?.[selection?.container]?.entry_id || offer.entry_ids?.[0] || '');
      const changes = (offer.changes || []).map(change => change.container_type + ' ' + priceText(change.before) + ' → ' + priceText(change.after)).join('；');
      const validity = offer.valid_from || offer.valid_to
        ? '<div class="sales-validity"><span>' + escapeHtml(validFromText(offer.valid_from)) + '</span><span>至 ' + escapeHtml(validText(offer.valid_to)) + '</span></div>'
        : '<span class="ru-no-price">未标</span>';
      const detailButton = detailEntryId ? '<button type="button" class="sales-disclosure" data-ru-action="detail-rate" data-entry-id="' + escapeHtml(detailEntryId) + '" aria-expanded="false"><span class="sales-disclosure-arrow" aria-hidden="true">▸</span>详情</button>' : '<span class="ru-no-action">—</span>';
      const detailRow = detailEntryId ? '<tr class="drow ru-lazy-detail-row" data-ru-detail-row="' + escapeHtml(detailEntryId) + '" hidden><td colspan="' + (8 + containers.length) + '"><div class="ru-detail-loading" data-ru-detail-host="' + escapeHtml(detailEntryId) + '">正在读取条目详情...</div></td></tr>' : '';
      return '<tr class="qrow" data-ru-offer-index="' + index + '">'
        + '<td class="quote-pick-cell"><input type="checkbox" class="quote-pick" data-ru-action="add-quote" data-offer-index="' + index + '" aria-label="加入报价表：' + escapeHtml(offer.pol) + ' 至 ' + escapeHtml(offer.pod) + '"' + (selected ? ' checked' : '') + ' title="加入报价表"></td>'
        + '<td class="quote-45-host" data-label="船司（点击打开）"><b>' + carrierWebsite(offer.carrier || '—') + '</b><div class="ru-rate-badges">' + eventBadge(offer, changes) + '</div></td>'
        + '<td class="sales-port-cell sales-pol-cell" data-label="起运港"><span class="sales-route-name">' + escapeHtml(displayPort(offer.pol) || '—') + '</span></td>'
        + '<td class="sales-port-cell sales-pod-cell" data-label="目的港"><span class="sales-route-name">' + escapeHtml(displayPort(offer.pod) || '—') + '</span></td>'
        + '<td class="sales-etd-cell" data-label="船期ETD">' + escapeHtml(offer.etd || '—') + '</td>'
        + '<td class="sales-validity-column" data-label="有效期"><div class="sales-validity-cell">' + validity + '</div></td>'
        + containers.map(container => priceCell(offer, container)).join('')
        + '<td class="sales-message-time sales-message-column" data-label="消息时间">' + escapeHtml(updatedText(offer.updated_at)) + '</td>'
        + '<td class="sales-action-column" data-label="操作"><div class="sales-rate-actions ru-rate-actions">' + detailButton + '</div></td></tr>' + detailRow;
    }).join('');
    const priceColumns = containers.map(() => '<col class="ru-price-col">').join('');
    return '<div class="ru-rate-table-wrap ru-route-detail-table-wrap"><table class="data-table sales-rate-table sales-source-rate-table ru-rate-table ru-route-detail-table" style="--ru-price-columns:' + containers.length + '"><colgroup>'
      + '<col class="ru-pick-col"><col class="ru-carrier-col"><col class="ru-pol-col"><col class="ru-pod-col"><col class="ru-etd-col"><col class="ru-validity-col">'
      + priceColumns + '<col class="ru-message-col"><col class="ru-action-col"></colgroup><thead><tr>'
      + '<th class="quote-pick-head"><input type="checkbox" class="quote-pick quote-pick-all" data-ru-action="add-all-quotes" aria-label="加入全部当前报价" title="加入全部当前报价"></th>'
      + '<th>船司（点击打开）</th><th>起运港</th><th>目的港</th><th class="sales-etd-head">船期ETD</th><th class="sales-validity-head">有效期</th>'
      + containers.map(container => '<th class="sales-rate-price-head">' + escapeHtml(container) + '</th>').join('')
      + '<th class="sales-message-head">消息时间</th><th class="sales-action-head">操作</th></tr></thead><tbody>' + body + '</tbody></table></div>';
  }

  function inquiryCarrierGroups(prices) {
    const buckets = new Map();
    prices.forEach((row, index) => {
      const carrier = text(row.carrier) || '未标船司';
      if (!buckets.has(carrier)) buckets.set(carrier, {carrier, entries: []});
      buckets.get(carrier).entries.push({row, index});
    });
    return Array.from(buckets.values()).map(group => {
      const entries = group.entries.sort((left, right) => text(right.row.queried_at).localeCompare(text(left.row.queried_at)));
      const latest = entries[0]?.row || {};
      const lowest = entries.reduce((best, entry) => {
        const value = Number(entry.row.price);
        return !best || (Number.isFinite(value) && value < best.value) ? {value, row:entry.row} : best;
      }, null);
      return {...group, entries, latest, lowest};
    }).sort((left, right) => text(right.latest.queried_at).localeCompare(text(left.latest.queried_at)));
  }

  function inquiryActivePrices(card) {
    return card.inquiry?.active_prices || card.inquiry?.prices || [];
  }

  function inquiryChartOffers(card) {
    const groups = new Map();
    for (const point of card.inquiry?.prices || []) {
      const at = text(point.queried_at);
      const price = Number(point.price);
      const container = text(point.container_type);
      if (!at || !container || !Number.isFinite(price)) continue;
      const key = [point.pol || '', point.pod || '', point.route || '', point.carrier || '未标船司', container, point.currency || 'USD'].join('\u0000');
      if (!groups.has(key)) {
        groups.set(key, {pol:point.pol || '', pod:point.pod || '', route:point.route || '',
          carrier:point.carrier || '未标船司', container, currency:point.currency || 'USD', history:[]});
      }
      groups.get(key).history.push({at, price, currency:point.currency || 'USD', entry_id:point.task_id || ''});
    }
    return Array.from(groups.values()).map(group => {
      group.history.sort((left, right) => text(left.at).localeCompare(text(right.at)));
      const latest = group.history[group.history.length - 1];
      return {pol:group.pol, pod:group.pod, route:group.route, carrier:group.carrier,
        updated_at:latest.at, cabs:{[group.container]:{price:latest.price, currency:group.currency}},
        price_history:{[group.container]:group.history}};
    });
  }

  function chartSource(card) {
    if ((card.offers || []).length) return {offers:card.offers, label:'群运价'};
    const inquiry = inquiryChartOffers(card);
    return {offers:inquiry, label:inquiry.length ? '内询单' : '航线'};
  }

  function inquiryRowsMarkup(card, prices, prefix) {
    return prices.map((row, index) => {
      const detailKey = 'inquiry:' + String(row.task_id || '') + ':' + prefix + ':' + index;
      const attrs = ' data-task-id="' + escapeHtml(row.task_id || '') + '" data-container="' + escapeHtml(row.container_type || '') + '" data-price="' + escapeHtml(Number(row.price)) + '" data-carrier="' + escapeHtml(row.carrier || '') + '" data-pol="' + escapeHtml(row.pol || '') + '" data-pod="' + escapeHtml(row.pod || '') + '" data-route="' + escapeHtml(row.route || '') + '" data-valid-from="' + escapeHtml(row.valid_from || '') + '" data-valid-to="' + escapeHtml(row.valid_to || '') + '" data-queried-at="' + escapeHtml(row.queried_at || '') + '" data-watch-key="' + escapeHtml(card.key) + '"';
      return '<tr>'
        + '<td data-label="船司"><b>' + escapeHtml(row.carrier || '未标船司') + '</b></td>'
        + '<td data-label="起运港">' + escapeHtml(displayPort(row.pol) || '—') + '</td>'
        + '<td data-label="目的港">' + escapeHtml(displayPort(row.pod) || '—') + '</td>'
        + '<td data-label="柜型">' + escapeHtml(row.container_type || '—') + '</td>'
        + '<td data-label="价格" class="price">' + escapeHtml(priceText(row.price, row.currency || 'USD')) + '</td>'
        + '<td data-label="有效期">' + escapeHtml(validText(row.valid_from) + ' 至 ' + validText(row.valid_to)) + '</td>'
        + '<td data-label="内询时间">' + escapeHtml(updatedText(row.queried_at)) + '</td>'
        + '<td data-label="操作"><div class="sales-rate-actions ru-inquiry-actions"><button type="button" class="sales-disclosure" data-ru-action="detail-inquiry"' + attrs + ' data-detail-key="' + escapeHtml(detailKey) + '" aria-expanded="false"><span class="sales-disclosure-arrow" aria-hidden="true">▸</span>详情</button><button type="button" class="sales-disclosure" data-ru-action="refresh-inquiry"' + attrs + ' title="仅查询当前港口组合和船司，15 分钟内优先复用已有结果">重新查询</button></div></td></tr>'
        + '<tr class="drow ru-lazy-detail-row" data-ru-detail-row="' + escapeHtml(detailKey) + '" hidden><td colspan="8"><div class="ru-detail-loading" data-ru-detail-host="' + escapeHtml(detailKey) + '">正在读取内询单详情...</div></td></tr>';
    }).join('');
  }

  function inquiryTableMarkup(card, selection) {
    const prices = inquiryActivePrices(card).filter(row => !selection ||
      String(row.container_type || '') === String(selection.container || ''));
    if (!prices.length) return '<div class="ru-route-empty">暂无匹配的内询单价格</div>';
    const groups = inquiryCarrierGroups(prices);
    const grouped = groups.length > 1 && STATE.inquiryGroupModes.get(card.key) === true;
    let body;
    if (grouped) {
      body = groups.map((group, groupIndex) => {
        const openKey = card.key + '\u0000' + group.carrier;
        const open = STATE.inquiryGroupOpen.has(openKey);
        const low = group.lowest?.row || group.latest;
        return '<tr class="sales-rate-group-row ru-inquiry-carrier-row" data-inquiry-carrier="' + escapeHtml(group.carrier) + '">'
          + '<td data-label="船司"><button type="button" class="sales-rate-group-label-button ru-inquiry-group-toggle" data-ru-action="toggle-inquiry-carrier" data-watch-key="' + escapeHtml(card.key) + '" data-carrier-key="' + escapeHtml(group.carrier) + '" aria-expanded="' + String(open) + '"><span><span class="sales-rate-group-arrow" aria-hidden="true">▸</span><b>' + escapeHtml(group.carrier) + '</b></span><small>' + group.entries.length + ' 条内询</small></button></td>'
          + '<td data-label="起运港">' + escapeHtml(displayPort(group.latest.pol) || '—') + '</td>'
          + '<td data-label="目的港">' + escapeHtml(displayPort(group.latest.pod) || '—') + '</td>'
          + '<td data-label="柜型">' + escapeHtml(group.latest.container_type || '—') + '</td>'
          + '<td data-label="最低价" class="price">' + escapeHtml(priceText(low.price, low.currency || 'USD')) + '</td>'
          + '<td data-label="有效期">' + escapeHtml(validText(group.latest.valid_from) + ' 至 ' + validText(group.latest.valid_to)) + '</td>'
          + '<td data-label="内询时间">' + escapeHtml(updatedText(group.latest.queried_at)) + '</td>'
          + '<td data-label="操作"><button type="button" class="sales-disclosure" data-ru-action="toggle-inquiry-carrier" data-watch-key="' + escapeHtml(card.key) + '" data-carrier-key="' + escapeHtml(group.carrier) + '" aria-expanded="' + String(open) + '">' + (open ? '收起' : '展开') + '</button></td></tr>'
          + (open ? '<tr class="sales-rate-group-detail ru-inquiry-group-detail"><td colspan="8"><div class="sales-rate-group-detail-wrap"><table class="data-table sales-rate-table ru-rate-table ru-inquiry-table ru-inquiry-group-detail-table"><thead><tr><th>船司</th><th>起运港</th><th>目的港</th><th>柜型</th><th>价格</th><th>有效期</th><th>内询时间</th><th>操作</th></tr></thead><tbody>' + inquiryRowsMarkup(card, group.entries.map(entry => entry.row), 'group-' + groupIndex) + '</tbody></table></div></td></tr>' : '');
      }).join('');
    } else {
      body = inquiryRowsMarkup(card, prices, 'all');
    }
    return '<div class="ru-rate-table-wrap"><table class="data-table sales-rate-table ru-rate-table ru-inquiry-table' + (grouped ? ' ru-inquiry-group-table' : '') + '"><thead><tr>'
      + '<th>船司</th><th>起运港</th><th>目的港</th><th>柜型</th><th>' + (grouped ? '最低价' : '价格') + '</th><th>有效期</th><th>内询时间</th><th>操作</th>'
      + '</tr></thead><tbody>' + body + '</tbody></table></div>';
  }

  function linkedDetailMarkup(card) {
    const selection = detailSelection(card);
    if (!selection) return '<div class="ru-linked-detail-empty">点击上方柜型价格，查看对应条目详情</div>';
    const allRows = (STATE.visibleGroups || []).flatMap(item => item.offers.map(offer => ({offer, groupIndex:item.groupIndex})));
    if (selection.source === 'inquiry') {
      const carriers = new Set(inquiryActivePrices(card)
        .filter(row => String(row.container_type || '') === String(selection.container || ''))
        .map(row => text(row.carrier) || '未标船司'));
      const grouped = STATE.inquiryGroupModes.get(card.key) === true;
      const groupButton = carriers.size > 1
        ? '<button type="button" class="sales-rate-group-button ru-inquiry-group-mode" data-ru-action="toggle-inquiry-group-mode" data-watch-key="' + escapeHtml(card.key) + '" aria-pressed="' + String(grouped) + '" title="按船司聚合内询单，再点击一次恢复平铺">按船司聚合</button>'
        : '';
      return '<section class="ru-route-detail-section is-inquiry"><div class="ru-detail-section-head"><h4>' + escapeHtml(selection.container) + ' · 内询单条目</h4>' + groupButton + '</div>'
        + inquiryTableMarkup(card, selection) + '</section>';
    }
    return '<section class="ru-route-detail-section"><h4>' + escapeHtml(selection.container) + ' · 群运价条目</h4>'
      + offerTableMarkup(card, allRows, selection) + '</section>';
  }

  function refreshCardDetail(card) {
    const cardElement = Array.from(root()?.querySelectorAll('.ru-route-card') || [])
      .find(element => element.dataset.watchId === String(card.key));
    const body = cardElement?.querySelector('.ru-linked-detail-body');
    if (body) body.innerHTML = linkedDetailMarkup(card) + insightsMarkup(card);
  }

  function detailItem(label, value) {
    const shown = value == null || value === '' ? '—' : value;
    return '<div class="detail-item"><span class="lbl">' + escapeHtml(label) + '</span><span class="val">' + escapeHtml(shown) + '</span></div>';
  }

  function rateDetailMarkup(record) {
    if (typeof window.detailRow === 'function') {
      try {
        const holder = document.createElement('tbody');
        holder.innerHTML = window.detailRow(record, -1, false, 'ru-route-' + String(record?.entry_id || 'detail'));
        const detail = holder.querySelector('.sales-detail');
        if (detail) {
          detail.querySelector('.company-detail-close')?.remove();
          return detail.outerHTML;
        }
      } catch (error) {
        console.warn('[route-updates] Shared rate detail renderer unavailable', error);
      }
    }
    const raw = String(record?.message_text || '');
    const terms = typeof window.salesTransferTermsCard === 'function'
      ? window.salesTransferTermsCard('rates', record, [])
      : '<div class="detail-grid">' + [
        detailItem('有效期起', record?.valid_from), detailItem('有效期止', record?.valid_to),
        detailItem('ETD', record?.etd), detailItem('运输方式', record?.transport_mode),
        detailItem('T/T', record?.transit_days), detailItem('目免', record?.free_days),
        detailItem('海运费', priceText(record?.price_usd, record?.currency || 'USD')),
      ].join('') + '</div>';
    const source = '<section class="company-detail-section sales-rate-source"><h4>来源信息</h4><div class="detail-grid">'
      + detailItem('来源群', record?.source_group) + detailItem('发送人', record?.sender)
      + detailItem('入库时间', updatedText(record?.synced_at)) + detailItem('消息时间', updatedText(record?.message_time)) + '</div></section>';
    const rawHtml = typeof window.highlightSalesMatches === 'function'
      ? window.highlightSalesMatches(raw, record, 'rates') : escapeHtml(raw);
    const rawBlock = raw ? '<section class="company-detail-section detail-raw"><h4>消息原文</h4><pre>'
      + rawHtml + '</pre></section>' : '';
    const files = typeof window.salesSourceFilesBlock === 'function' ? window.salesSourceFilesBlock(record) : '';
    const images = Array.isArray(record?.images) && record.images.length
      ? '<section class="company-detail-section sales-detail-media detail-raw"><h4>图片（' + record.images.length + '）</h4><div class="sales-detail-images">'
        + (typeof window.imagesBlock === 'function' ? window.imagesBlock(record.images, 200) : record.images.map(image => image.url ? '<img src="' + escapeHtml(image.url) + '" alt="' + escapeHtml(image.name || '报价图片') + '">' : escapeHtml(image.name || '图片未同步')).join(''))
        + '</div></section>' : '';
    const remark = String(record?.remark || '').trim()
      ? '<section class="company-detail-section"><h4>备注</h4><div class="sales-detail-note">' + escapeHtml(record.remark) + '</div></section>' : '';
    const entry = record?.entry_id ? '<section class="company-detail-section"><h4>条目 ID</h4><code>' + escapeHtml(record.entry_id) + '</code></section>' : '';
    return '<div class="sales-detail sales-local-rate-detail"><div class="company-detail-header"><div class="company-detail-meta"><strong>详情</strong></div><div class="company-detail-origin"><span><strong>群聊：</strong>' + escapeHtml(record?.source_group || '—') + '</span><span><strong>发送人：</strong>' + escapeHtml(record?.sender || '—') + '</span><span><strong>消息时间：</strong>' + escapeHtml(updatedText(record?.message_time)) + '</span></div></div>'
      + '<div class="company-detail-body">' + terms + rawBlock + source + files + images + remark + entry + '</div></div>';
  }

  function companyContainer(unit) {
    const value = String(unit || '').trim().toUpperCase();
    if (value === '40DC' || value === '40DV') return '40GP';
    if (value === '40HQ' || value === '40HC') return '40HQ/HC';
    if (value === 'NOR') return '40NOR';
    if (value === '45HQ' || value === '45HC') return '45HQ/HC';
    return value;
  }

  function companyTerminal(info) {
    return String(info?.terminalEnName || info?.terminalName || info?.name || '').trim();
  }

  function companyItemMatches(item, target) {
    const wantedContainer = companyContainer(target.dataset.container);
    const wantedPrice = Number(target.dataset.price);
    const hasPrice = (item?.product_price || []).some(price => companyContainer(price.price_unit) === wantedContainer && Number(String(price.show_price || '').replace(/,/g, '')) === wantedPrice);
    if (!hasPrice) return false;
    const carrier = item?.carrier_info || {};
    const carrierName = String(carrier.carrier_code || carrier.carrierCode || carrier.name || item?.line_code || '');
    if (target.dataset.carrier && carrierName && !carrierName.includes(target.dataset.carrier) && !target.dataset.carrier.includes(carrierName)) return false;
    const pol = companyTerminal(item?.from_terminal_info), pod = companyTerminal(item?.to_terminal_info);
    return (!target.dataset.pol || !pol || pol === target.dataset.pol) && (!target.dataset.pod || !pod || pod === target.dataset.pod);
  }

  function findCompanyItem(task, target) {
    const items = (task?.results || []).flatMap(result => Array.isArray(result.items) ? result.items : []);
    return items.find(item => companyItemMatches(item, target)) || null;
  }

  function inquiryFallbackMarkup(target) {
    return '<div class="sales-detail"><div class="company-detail-header"><div class="company-detail-meta"><strong>内询单详情</strong></div></div><div class="company-detail-body"><div class="detail-grid">'
      + detailItem('船司', target.dataset.carrier) + detailItem('起运港', target.dataset.pol)
      + detailItem('目的港', target.dataset.pod) + detailItem('柜型', target.dataset.container)
      + detailItem('价格', priceText(target.dataset.price)) + detailItem('有效期', validText(target.dataset.validFrom) + ' 至 ' + validText(target.dataset.validTo))
      + '</div></div></div>';
  }

  async function rateDetail(entryId) {
    if (STATE.rateDetailCache.has(entryId)) return STATE.rateDetailCache.get(entryId);
    const payload = await requestJson('/api/rates?entry_id=' + encodeURIComponent(entryId) + '&limit=1&activity=0', {cache:'no-store'});
    const record = payload?.rows?.[0] || null;
    if (record) STATE.rateDetailCache.set(entryId, record);
    return record;
  }

  async function toggleRateDetail(button) {
    const row = button.closest('tr')?.nextElementSibling;
    const host = row?.querySelector('[data-ru-detail-host]');
    if (!row || !host) return;
    const opening = row.hidden;
    row.hidden = !opening;
    button.setAttribute('aria-expanded', String(opening));
    if (!opening || host.dataset.loaded === '1') return;
    let loaded = false;
    try {
      const record = await rateDetail(button.dataset.entryId);
      host.innerHTML = record ? rateDetailMarkup(record) : '<div class="ru-route-empty">条目详情已不存在</div>';
      loaded = true;
    } catch (error) {
      host.innerHTML = '<div class="ru-route-empty">详情加载失败：' + escapeHtml(error.message) + '</div>';
    }
    host.dataset.loaded = loaded ? '1' : '0';
  }

  async function toggleInquiryDetail(button) {
    const row = button.closest('tr')?.nextElementSibling;
    const host = row?.querySelector('[data-ru-detail-host]');
    if (!row || !host) return;
    const opening = row.hidden;
    row.hidden = !opening;
    button.setAttribute('aria-expanded', String(opening));
    if (!opening || host.dataset.loaded === '1') return;
    let loaded = false;
    try {
      const taskId = button.dataset.taskId;
      if (!STATE.inquiryTaskCache.has(taskId)) {
        STATE.inquiryTaskCache.set(taskId, await requestJson('/api/company-rates/tasks?id=' + encodeURIComponent(taskId), {cache:'no-store'}));
      }
      const item = findCompanyItem(STATE.inquiryTaskCache.get(taskId), button);
      host.innerHTML = item && typeof window.companyRateDetails === 'function' ? window.companyRateDetails(item) : inquiryFallbackMarkup(button);
      loaded = true;
    } catch (error) {
      host.innerHTML = '<div class="ru-route-empty">内询单详情加载失败：' + escapeHtml(error.message) + '</div>';
    }
    host.dataset.loaded = loaded ? '1' : '0';
  }

  function queryAgeSeconds(value) {
    const time = Date.parse(String(value || '').replace(' ', 'T'));
    return Number.isFinite(time) ? Math.max(0, (Date.now() - time) / 1000) : Infinity;
  }

  function companyTaskTerminal(task) {
    return ['complete', 'partial', 'failed', 'timeout', 'skipped'].includes(String(task?.status || ''));
  }

  async function pollCompanyTask(taskId) {
    for (let attempt = 0; attempt < COMPANY_REFRESH_MAX_POLLS; attempt += 1) {
      await new Promise(resolve => setTimeout(resolve, COMPANY_REFRESH_POLL_MS));
      const task = await requestJson(COMPANY_TASK_API + '?id=' + encodeURIComponent(taskId), {cache:'no-store'});
      if (companyTaskTerminal(task)) return task;
    }
    throw new Error('内询任务仍在运行，请稍后刷新');
  }

  async function reloadUpdatedInquiry(watchKey, container) {
    await load();
    const card = (STATE.visibleGroups || []).find(item => String(item.key) === String(watchKey));
    const point = card?.inquiry?.lowest_by_container?.[container];
    if (card && point) {
      STATE.detailSelections[card.key] = {source:'inquiry', container, price:Number(point.price)};
      const rootElement = root();
      if (rootElement && STATE.data) rootElement.innerHTML = contentMarkup(STATE.data);
    }
  }

  async function refreshInquiry(button) {
    const key = [button.dataset.taskId, button.dataset.container, button.dataset.carrier, button.dataset.pol, button.dataset.pod].join('\u0000');
    if (STATE.inquiryRefresh.has(key)) return;
    if (queryAgeSeconds(button.dataset.queriedAt) < COMPANY_FRESH_CACHE_SECONDS) {
      showToast('15 分钟内已有查询结果，已刷新当前数据');
      await load();
      return;
    }
    STATE.inquiryRefresh.set(key, true);
    const original = button.textContent;
    button.disabled = true;
    button.textContent = '查询中…';
    try {
      const created = await requestJson(COMPANY_QUERY_API, {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({
          pol:button.dataset.pol ? [button.dataset.pol] : [],
          pod:button.dataset.pod ? [button.dataset.pod] : [],
          carriers:button.dataset.carrier ? [button.dataset.carrier] : [],
        }),
      });
      let task = created?.cached && companyTaskTerminal(created.cached) ? created.cached : null;
      if (!task) task = await pollCompanyTask(created.task_id);
      if (!['complete', 'partial'].includes(String(task.status || ''))) {
        throw new Error(task.error || '内询没有返回可用结果');
      }
      await reloadUpdatedInquiry(button.dataset.watchKey, button.dataset.container);
      showToast('内询单已更新', 'success');
    } catch (error) {
      showToast(error.message || '内询更新失败', 'error');
    } finally {
      STATE.inquiryRefresh.delete(key);
      if (button.isConnected) {
        button.disabled = false;
        button.textContent = original;
      }
    }
  }

  function routeCardsMarkup(cards) {
    const allRows = cards.flatMap(card => card.offers.map(offer => ({offer, groupIndex:card.groupIndex})));
    STATE.visibleOffers = allRows.map(row => row.offer);
    STATE.visibleGroups = cards;
    if (!cards.length) return '';
    return '<div class="ru-route-cards">' + cards.map(card => {
      const updated = card.offers.reduce((value, offer) => text(offer.updated_at) > value ? text(offer.updated_at) : value, text(card.inquiry?.queried_at));
      const laneTitle = card.pol && card.pod ? displayPort(card.pol) + ' → ' + displayPort(card.pod) : card.title;
      return '<article class="ru-route-card" data-watch-id="' + escapeHtml(card.key) + '">'
        + '<header class="ru-route-card-summary"><div class="ru-route-card-head"><div>' + (card.route ? '<span class="ru-route-kind">' + escapeHtml(card.route) + '</span>' : '') + '<h3>' + escapeHtml(laneTitle) + '</h3><p>'
        + (updated ? escapeHtml(updated.slice(5, 10).replace('-', '/')) : '') + '</p></div>'
        + '</div>' + minSummaryMarkup(card) + '</header>'
        + '<div class="ru-route-card-body ru-linked-detail-body">' + linkedDetailMarkup(card) + insightsMarkup(card) + '</div></article>';
    }).join('') + '</div>';
  }

  function contentMarkup(data) {
    const cards = routeCards(data, STATE.filter);
    const table = routeCardsMarkup(cards);
    const noWatches = !(data.watches || []).length;
    return '<div class="ru-shell">' + headerMarkup(data)
      + '<details class="ru-watch-disclosure"' + ((data.watches || []).length ? '' : ' open') + '><summary><span>关注航线</span><b>' + (data.watches || []).length + '</b><small>' + ((data.watches || []).length ? '调整关注与建议' : '添加第一条关注') + '</small></summary>'
      + watchesMarkup(data.watches || []) + suggestionMarkup(data.suggestions || [], data.watches || []) + '</details>'
      + '<section class="ru-results" aria-labelledby="ru-results-title">'
      + '<div class="ru-results-head"><div><h2 id="ru-results-title">当前航线报价</h2><span>只显示已发布、当前生效的运价；价格变化对比同产品上一条发布版本</span></div>' + filterMarkup(data) + '</div>'
      + (table || '<div class="ru-empty"><strong>' + (noWatches ? '先关注一条航线' : '当前筛选没有报价') + '</strong><span>'
        + (noWatches ? '从上方建议或关注范围开始。' : '换一个状态，或继续关注其他航线。') + '</span></div>')
      + '</section></div>';
  }

  function replaceTrendChart(target) {
    if (!STATE.data) return false;
    const analysis = target.closest?.('.ru-analysis');
    const current = analysis?.querySelector('.ru-chart-line');
    if (!current) return false;
    const watchKey = String(analysis.dataset.watchKey || '');
    const card = (STATE.visibleGroups || []).find(item => String(item.key) === watchKey);
    if (!card) return false;
    const chartState = chartStateFor(watchKey);
    if (target.dataset.container) chartState.container = target.dataset.container;
    if (target.dataset.currency) chartState.currency = target.dataset.currency;
    const template = document.createElement('template');
    const source = chartSource(card);
    template.innerHTML = changeChartMarkup(source.offers, chartState, source.label);
    const next = template.content.firstElementChild;
    if (!next) return false;
    current.replaceWith(next);
    return true;
  }

  function bind(rootElement) {
    if (STATE.mounted || !rootElement) return;
    STATE.mounted = true;
    STATE.root = rootElement;
    rootElement.addEventListener('click', event => {
      const target = event.target.closest('[data-ru-action]');
      if (!target || target.disabled) return;
      const action = target.dataset.ruAction;
      if (action === 'refresh') mount({user:STATE.user});
      else if (action === 'filter') {STATE.filter = target.dataset.filter || 'all'; STATE.detailSelections = {}; if (STATE.data) rootElement.innerHTML = contentMarkup(STATE.data);}
      else if (action === 'select-price') {
        event.preventDefault(); event.stopPropagation();
        const card = (STATE.visibleGroups || []).find(item => String(item.key) === String(target.dataset.watchKey));
        if (!card) return;
        const current = detailSelection(card);
        const same = current && current.source === target.dataset.source && current.container === target.dataset.container && Number(current.price) === Number(target.dataset.price);
        if (same) delete STATE.detailSelections[card.key];
        else STATE.detailSelections[card.key] = {source:target.dataset.source || 'market', container:target.dataset.container || '', price:Number(target.dataset.price)};
        const cardElement = Array.from(rootElement.querySelectorAll('.ru-route-card')).find(element => element.dataset.watchId === String(card.key));
        if (!cardElement) return;
        cardElement.querySelectorAll('[data-ru-action="select-price"]').forEach(button => {
          const selected = current && current.source === target.dataset.source && current.container === target.dataset.container && Number(current.price) === Number(target.dataset.price);
          const nextSelected = selected ? false : button === target;
          button.classList.toggle('is-selected', nextSelected);
          button.setAttribute('aria-pressed', String(nextSelected));
          const cell = button.closest('.ru-summary-price-cell');
          if (cell) cell.classList.toggle('is-selected', nextSelected);
        });
        refreshCardDetail(card);
      }
      else if (action === 'detail-rate') toggleRateDetail(target);
      else if (action === 'detail-inquiry') toggleInquiryDetail(target);
      else if (action === 'refresh-inquiry') refreshInquiry(target);
      else if (action === 'toggle-inquiry-group-mode') {
        const card = (STATE.visibleGroups || []).find(item => String(item.key) === String(target.dataset.watchKey));
        if (!card) return;
        STATE.inquiryGroupModes.set(card.key, STATE.inquiryGroupModes.get(card.key) !== true);
        STATE.inquiryGroupOpen.forEach(key => { if (key.startsWith(card.key + '\u0000')) STATE.inquiryGroupOpen.delete(key); });
        refreshCardDetail(card);
      }
      else if (action === 'toggle-inquiry-carrier') {
        const card = (STATE.visibleGroups || []).find(item => String(item.key) === String(target.dataset.watchKey));
        if (!card) return;
        const key = card.key + '\u0000' + String(target.dataset.carrierKey || '');
        const open = STATE.inquiryGroupOpen.has(key);
        STATE.inquiryGroupOpen.forEach(value => { if (value.startsWith(card.key + '\u0000')) STATE.inquiryGroupOpen.delete(value); });
        if (!open) STATE.inquiryGroupOpen.add(key);
        refreshCardDetail(card);
      }
      else if (action === 'chart-container' || action === 'chart-currency') replaceTrendChart(target);
      else if (action === 'suggest-watch') addSuggestion(Number(target.dataset.suggestIndex));
      else if (action === 'delete-watch') deleteWatch(target.dataset.watchId || '');
      else if (action === 'copy-all') copyOffers(STATE.visibleOffers, '关注航线报价');
      else if (action === 'copy-lane') copyOffers(STATE.visibleGroups[Number(target.dataset.groupIndex)]?.offers || [], '航线报价');
      else if (action === 'add-quote') addOfferToQuote(Number(target.dataset.offerIndex));
      else if (action === 'add-all-quotes') addOffersToQuote(STATE.visibleOffers);
      else if (action === 'continue') continueQuery(Number(target.dataset.offerIndex));
    });
    rootElement.addEventListener('submit', event => {
      const form = event.target.closest('[data-ru-form="watch"]');
      if (!form) return;
      event.preventDefault();
      addManualWatch(form);
    });
  }

  async function load() {
    const sequence = ++STATE.sequence;
    const rootElement = root();
    if (!rootElement) return;
    bind(rootElement);
    rootElement.innerHTML = loadingMarkup();
    try {
      if (!S.master) await loadMasterData();
      const data = await requestJson(UPDATES_API, {cache:'no-store'});
      if (sequence !== STATE.sequence || !rootElement.isConnected) return;
      STATE.data = data;
      rootElement.innerHTML = contentMarkup(data);
      if (Number(data.unread) > 0) requestJson(READ_API, {method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).catch(error => {
        console.warn('[route-updates] Read watermark was not saved', error);
      });
    } catch (error) {
      if (sequence === STATE.sequence) rootElement.innerHTML = errorMarkup(error.message);
    }
  }

  async function mount(options) {
    const user = text(options?.user || S.auth?.user_id || '');
    const changedUser = STATE.user !== user;
    STATE.user = user;
    if (changedUser) {
      STATE.data = null;
      STATE.filter = 'all';
      STATE.chartStates = new Map();
      STATE.inquiryGroupModes = new Map();
      STATE.inquiryGroupOpen = new Set();
      STATE.visibleOffers = [];
      STATE.detailSelections = {};
      STATE.sequence += 1;
    }
    const rootElement = root();
    if (!rootElement) return;
    if (!STATE.mounted) bind(rootElement);
    return load();
  }

  async function addWatch(body) {
    if (STATE.busy) return;
    STATE.busy = true;
    const fields = root()?.querySelectorAll('.ru-watch-form input') || [];
    fields.forEach(field => field.disabled = true);
    try {
      const watch = await requestJson(WATCH_API, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      showToast('已关注 ' + watch.label, 'success');
      await load();
    } catch (error) {
      showToast(error.message, 'error');
    } finally {
      STATE.busy = false;
      (root()?.querySelectorAll('.ru-watch-form input') || []).forEach(field => field.disabled = false);
    }
  }

  function addSuggestion(index) {
    const suggestion = STATE.data?.suggestions?.[index];
    if (!suggestion) return;
    return addWatch({kind:suggestion.kind,pol:suggestion.pol || '',pod:suggestion.pod || '',route:suggestion.route || ''});
  }

  function addManualWatch(form) {
    const [polInput, podInput, routeInput] = form.querySelectorAll('input');
    const pol = text(polInput?.value), pod = text(podInput?.value), route = text(routeInput?.value);
    let kind = '';
    if (pol && pod) kind = 'lane';
    else if (pol) kind = 'pol';
    else if (pod) kind = 'pod';
    else if (route) kind = 'route';
    if (!kind) {showToast('先选择一个港口或航线', 'error'); return;}
    if (route && !(pol && pod)) {showToast('按航线关注时，请同时选择起运港和目的港', 'error'); return;}
    return addWatch({kind,pol,pod,route:kind === 'lane' ? route : kind === 'route' ? route : ''});
  }

  async function deleteWatch(watchId) {
    if (!watchId || STATE.busy) return;
    const watch = (STATE.data?.watches || []).find(item => item.watch_id === watchId);
    if (watch && typeof confirm === 'function' && !confirm('取消关注 ' + watch.label + '？')) return;
    STATE.busy = true;
    try {
      await requestJson(WATCH_DELETE_API, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({watch_id:watchId})});
      showToast('已取消关注', 'success');
      await load();
    } catch (error) {
      showToast(error.message, 'error');
    } finally {
      STATE.busy = false;
    }
  }

  function quoteItemFromOffer(offer) {
    const cabs = Object.fromEntries(Object.entries(offer.cabs || {}).filter(([, cab]) => Number.isFinite(Number(cab.price))));
    const containers = sortedContainers(Object.keys(cabs));
    if (!containers.length) throw new Error('这条报价没有可加入报价表的柜型价');
    const currencies = Array.from(new Set(Object.values(cabs).map(cab => text(cab.currency) || 'USD')));
    if (currencies.length > 1) throw new Error('这条报价包含多个币种，请先继续查询后核对');
    return {
      quoteKey: offerQuoteKey(offer),
      quoteSource: 'route_update',
      id: offer.entry_ids?.[0] || '',
      quote_item_id: offer.entry_ids?.[0] || '',
      pol: offer.pol || '',
      pod: offer.pod || '',
      carrier: offer.carrier || '',
      route: offer.route || '',
      etd: offer.etd || '',
      currency: currencies[0],
      cab: Object.fromEntries(containers.map(container => [container, cabs[container].price])),
      selected_ctypes: containers,
      selected_ctype: containers.length === 1 ? containers[0] : '',
    };
  }

  async function addOffersToQuote(offers) {
    const added = [];
    for (const offer of offers || []) {
      try { added.push(quoteItemFromOffer(offer)); }
      catch (error) { console.warn('[route-updates] Quote item skipped', error); }
    }
    if (!added.length) {showToast('当前没有可加入报价表的柜型价', 'error'); return;}
    try {
      for (const item of added) {
        S.sales.quoteSelection.set(item.quoteKey, item);
        quoteEditorSelect('rates', item, true);
      }
      S.sales.quoteView = 'rates';
      updateQuoteSelectionCount();
      const quoteTab = document.querySelector('#cat-tabs button[data-tab="quote"]');
      if (quoteTab) await setCatTab(quoteTab);
      showToast(added.length === 1 ? '已加入报价表' : '已加入 ' + added.length + ' 条报价', 'success');
    } catch (error) {
      showToast(error.message, 'error');
    }
  }

  function addOfferToQuote(index) {
    const offer = STATE.visibleOffers[index];
    return offer ? addOffersToQuote([offer]) : Promise.resolve();
  }

  function exportColumns() {
    return ['起运港', '目的港', '船司', '航线', '20GP', '40HQ/HC', '40NOR', '45HQ/HC', '有效期至', '更新时间', '状态'];
  }

  function exportValue(offer, key) {
    if (key === '有效期至') return text(offer.valid_to);
    if (key === '更新时间') return text(offer.updated_at);
    if (key === '状态') return EVENT_LABELS[offer.event_type] || '价格稳定';
    if (['20GP', '40GP', '40HQ/HC', '40NOR', '45HQ/HC'].includes(key)) {
      const cab = offer.cabs?.[key];
      return cab && Number.isFinite(Number(cab.price)) ? priceText(cab.price, cab.currency) : '';
    }
    return {起运港:offer.pol || '', 目的港:offer.pod || '', 船司:offer.carrier || '', 航线:offer.route || ''}[key] || '';
  }

  async function writeClipboard(html, plain, successMessage) {
    if (!plain) throw new Error('当前没有可复制的报价');
    try {
      if (navigator.clipboard?.write && typeof ClipboardItem !== 'undefined') {
        await navigator.clipboard.write([new ClipboardItem({
          'text/html': new Blob([html], {type:'text/html'}),
          'text/plain': new Blob([plain], {type:'text/plain'}),
        })]);
      } else {
        const handler = event => {
          event.preventDefault();
          event.clipboardData.setData('text/html', html);
          event.clipboardData.setData('text/plain', plain);
        };
        document.addEventListener('copy', handler);
        let copied;
        try { copied = document.execCommand('copy'); } finally { document.removeEventListener('copy', handler); }
        if (!copied) throw new Error('Clipboard unavailable');
      }
      showToast(successMessage, 'success');
    } catch (error) {
      console.error('[route-updates] Copy failed', error);
      showToast('复制失败，请允许浏览器访问剪贴板后重试', 'error');
    }
  }

  function copyOffers(offers, title) {
    if (!offers?.length) {showToast('当前没有可复制的报价', 'error'); return Promise.resolve();}
    const columns = exportColumns();
    const rows = offers.map(offer => columns.map(column => exportValue(offer, column)));
    const htmlRows = rows.map(row => '<tr>' + row.map((value, index) => '<td style="border:1px solid #d7e0e8;padding:7px 9px;white-space:nowrap;' + (index < 4 ? 'color:#0f2b46;font-weight:600' : '') + '">' + escapeHtml(value) + '</td>').join('') + '</tr>').join('');
    const html = '<table cellspacing="0" cellpadding="0" style="border-collapse:collapse;font:12px Segoe UI,Microsoft YaHei,Arial,sans-serif;color:#172b42">'
      + '<thead><tr><th colspan="' + columns.length + '" style="border:1px solid #0f2b46;padding:10px;background:#0f2b46;color:#fff;text-align:left;font-size:14px">' + escapeHtml(title) + '</th></tr>'
      + '<tr>' + columns.map(column => '<th style="border:1px solid #cbd6e2;padding:7px 9px;background:#edf3f8;color:#33465b;text-align:left;white-space:nowrap">' + escapeHtml(column) + '</th>').join('') + '</tr></thead><tbody>' + htmlRows + '</tbody></table>';
    const plain = [title, columns.join('\t'), ...rows.map(row => row.join('\t'))].join('\n');
    return writeClipboard(html, plain, '航线报价表已复制，可直接粘贴');
  }

  async function continueQuery(index) {
    const offer = STATE.visibleOffers[index];
    if (!offer) return;
    S.sales.polTags = offer.pol ? [offer.pol] : [];
    S.sales.podTags = offer.pod ? [offer.pod] : [];
    S.sales.carrierTags = offer.carrier ? [offer.carrier] : [];
    S.sales.carrier = offer.carrier || '';
    S.sales.groupScope = null;
    S.sales.groupJumpName = null;
    S.sales.queryId = newSalesQueryId();
    S.sales.queried = true;
    S.sales.page = 1;
    S.useDefaults = false;
    ['pol','pod','carrier'].forEach(field => {
      const input = document.getElementById('sf-' + field);
      if (input) input.value = '';
      renderTags(field);
    });
    if (document.getElementById('sf-route')) document.getElementById('sf-route').value = offer.route || '';
    if (document.getElementById('sf-group')) document.getElementById('sf-group').value = '';
    const cabs = new Set(Object.keys(offer.cabs || {}));
    document.querySelectorAll('.sales-ctype-options input').forEach(input => {
      input.checked = cabs.has(input.value);
    });
    syncSalesCtypes();
    renderSourceGroupScope();
    renderPersonalScope();
    document.querySelectorAll('#cat-tabs button').forEach(button => button.classList.toggle('active', button.dataset.tab === 'rates'));
    await onTabChange({intentional:true});
    if (typeof startCompanyLookups === 'function') startCompanyLookups();
  }

  window.RouteUpdates = Object.freeze({mount});
})();
