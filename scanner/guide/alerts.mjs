#!/usr/bin/env node
// 판단 알림 JSON과 차트 재료를 쓴다.
// node scanner/guide/alerts.mjs coins
// node scanner/guide/alerts.mjs stocks
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { analyze } from './engine.mjs';
import { centerState } from './center.mjs';
import { DAY, H4, SET, BLOCK, gate, lightOf, supportOf, judge } from './judge.mjs';
import { binance, upbit, get } from './feed.mjs';
import { look, pool } from './guide.mjs';
import { evaluate, stableId, NAMES, RULE_TEXT, sizeRule, KIND } from './confluence.mjs';
const evKind = id => KIND[id];

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const OUT = path.join(ROOT, 'outputs');
const SITE = {
  coin: 'https://anna0205ms-stack.github.io/today-coin-explorer/',
  stock: 'https://anna0205ms-stack.github.io/today-coin-explorer/ojutam/',
};
const read = (f, d) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch { return d; } };
const write = (f, x) => { fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f + '.tmp', JSON.stringify(x)); fs.renameSync(f + '.tmp', f); };

function loadHist(file) {
  return read(file, { ids: {} });
}

function keepCreated(hist, id, now) {
  if (!hist.ids[id]) hist.ids[id] = now;
  return hist.ids[id];
}

function chartPack(day, ev) {
  const bars = day.slice(-80).map(x => [x.t, x.o, x.h, x.l, x.c, x.v ?? 0]);
  return {
    bars,
    box: ev.box ? { bottom: ev.box.bottom, top: ev.box.top, ended: !!ev.box.ended } : null,
    ma20: ev.ma20, ma50: ev.ma50,
    entry: ev.entry, stop: ev.stop, target: ev.target,
    grade: ev.grade, response: ev.response, pos: ev.pos,
    oversold: ev.oversold, overbought: ev.overbought,
  };
}

function alertRow({ id, site, market, symbol, name, timeframe, ev, created, href, currency }) {
  return {
    id, site, market, symbol, name, timeframe,
    grade: ev.grade,
    conditions_passed: ev.passed.map(k => ({ id: k, name: NAMES[k] })),
    conditions_failed: ev.failed.map(k => ({ id: k, name: NAMES[k] })),
    checklist: ev.checklist,
    entry_rules: ev.rules,
    oversold: ev.oversold,
    overbought: ev.overbought,
    response: ev.response,
    entry_zone: ev.entryZone,
    entry: ev.entry,
    stop: ev.stop,
    target: ev.target,
    rr: ev.rr,
    size_rule: ev.sizeRule,
    created,
    href,
    currency,
    price: ev.price,
    forbid: ev.forbid,
    card: `alerts/cards/${id.replaceAll(':', '_')}.png`,
  };
}

async function yahooDaily(sym) {
  const j = await get(`https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(sym)}?range=8mo&interval=1d`);
  const r = j.chart.result[0], q = r.indicators.quote[0];
  return r.timestamp.map((t, i) => ({ t: t * 1000, o: q.open[i], h: q.high[i], l: q.low[i], c: q.close[i], v: q.volume[i] ?? 0 })).filter(x => x.c != null);
}

function frameDaily(frames, key) {
  return ((frames[key] || {}).D?.rows || []).map(r => ({ t: Date.parse(r.time), o: r.open, h: r.high, l: r.low, c: r.close, v: 0 }));
}

function boxOf(day) {
  if (day.length < 60) return null;
  const s = centerState(analyze(day.slice(-SET.days)), day.at(-1).c);
  const b = s.hot ?? s.boxes[0] ?? null;
  if (!b) return { code: s.code, box: null, pos: null, price: day.at(-1).c };
  return { code: s.code, box: { bottom: b.bottom, top: b.top }, pos: b.pos, price: day.at(-1).c };
}

function stockBars(rows) {
  return (rows || []).map(b => ({ t: Date.parse(String(b[0]).length === 8 ? `${b[0].slice(0, 4)}-${b[0].slice(4, 6)}-${b[0].slice(6)}` : b[0]), o: +b[1], h: +b[2], l: +b[3], c: +b[4], v: +b[5] || 0 })).filter(x => x.c > 0);
}

async function buildCoins(now = Date.now()) {
  const guide = read(path.join(OUT, 'guide/guide.json'), null);
  if (!guide?.coins?.length) throw new Error('길라잡이 결과가 없음');
  const past = read(path.join(OUT, 'alerts/backtest.json'), null);
  const edge = past?.edge ?? null;
  const histFile = path.join(ROOT, 'history/alerts_coin.json');
  const hist = loadHist(histFile);
  const alerts = [], blocked = [], charts = {}, watch = [];
  const [bd, bh] = await Promise.all([binance('BTCUSDT', 'day', SET.long, now), binance('BTCUSDT', 'h4', 180, now)]);
  const state = centerState(analyze(bd.slice(-SET.days)), bh.at(-1).c);
  const code = gate(state, bd);
  const got = await pool(guide.coins, 6, async c => {
    const f = c.ex === 'up' ? upbit : binance;
    const day = await f(c.key, 'day', SET.long, now);
    const h4 = await f(c.key, 'h4', 300, now);
    return { ...c, day, h4 };
  });
  for (const c of got) {
    if (c.error || !c.day?.length) continue;
    const v = look(c.day, c.h4, code);
    const ev = evaluate(c.day, v, code, { edgeByGrade: edge });
    if (ev.forbid) blocked.push({ symbol: c.key, name: c.name, label: '매수 금지', why: ev.response, site: 'oco', market: c.ex });
    if (ev.oversold?.show || ev.overbought?.show) watch.push({ symbol: c.key, name: c.name, market: c.ex === 'up' ? 'upbit' : 'binance', oversold: ev.oversold, overbought: ev.overbought });
    if (!ev.fire) continue;
    const signalT = v.signal?.t ?? c.day.at(-1).t;
    const id = stableId('oco', c.key, '1d', signalT);
    const created = keepCreated(hist, id, now);
    const href = `${SITE.coin}#alert-${encodeURIComponent(id)}`;
    alerts.push(alertRow({ id, site: 'oco', market: c.ex === 'up' ? 'upbit' : 'binance', symbol: c.key, name: c.name, timeframe: '1d', ev, created, href, currency: c.cur }));
    charts[id] = { ...chartPack(c.day, ev), name: c.name, symbol: c.key, timeframe: '1d' };
  }
  const payload = {
    version: 1,
    site: 'oco',
    generated: now,
    at: guide.at,
    regime: { code, title: lightOf(state, false, code).title, block: BLOCK.includes(code) },
    conditions: Object.entries(NAMES).map(([id, name]) => ({ id, name, kind: evKind(id) })),
    rules: RULE_TEXT,
    size_rule: sizeRule(1),
    backtest: past,
    alerts,
    blocked,
    watch,
  };
  write(path.join(OUT, 'alerts/latest.json'), payload);
  write(path.join(OUT, 'alerts/charts.json'), charts);
  write(histFile, hist);
  await writeMarket(now, bd, bh);
  console.log(`코인 판단 알림 ${alerts.length}건, 매수 금지 ${blocked.length}건`);
  return payload;
}

async function writeMarket(now, btcDay, btcH4) {
  const kr = frameDaily(read(path.join(OUT, 'ojutam/index_timeframes.json'), {}), 'kospi');
  let nasdaq = [];
  try { nasdaq = await yahooDaily('^IXIC'); } catch { nasdaq = frameDaily(read(path.join(OUT, 'ojutam/us/index_timeframes.json'), {}), 'us100'); }
  const pack = (name, sub, day, fmt, n) => {
    const info = boxOf(day);
    return { name, sub, fmt, bars: day.slice(-n).map(x => [x.t, x.o, x.h, x.l, x.c]), box: info?.box ?? null, pos: info?.pos ?? null, price: info?.price ?? day.at(-1)?.c ?? null };
  };
  const market = {
    generated: now,
    title: '차트 감시 · 시장 3종',
    note: '박스 = 사이트와 같은 박스 규칙 · 데이터: 야후 파이낸스, 바이낸스, 오주탐 지수',
    panels: [
      pack('코스피', '일봉 · 최근 3개월', kr, 'krw', 63),
      pack('나스닥', '일봉 · 최근 3개월', nasdaq, 'usd', 63),
      pack('비트코인', '4시간봉 · 최근 20일', btcH4, 'btc', 120),
    ],
  };
  write(path.join(OUT, 'alerts/market.json'), market);
  write(path.join(OUT, 'ojutam/alerts/market.json'), market);
}

async function buildStocks(now = Date.now()) {
  const past = read(path.join(OUT, 'ojutam/alerts/backtest.json'), null);
  const histFile = path.join(ROOT, 'history/alerts_stock.json');
  const hist = loadHist(histFile);
  const alerts = [], blocked = [], charts = {}, watch = [];
  for (const market of ['kr', 'us']) {
    const file = market === 'us' ? path.join(OUT, 'ojutam/us/scan_data.json') : path.join(OUT, 'ojutam/scan_data.json');
    const frames = read(market === 'us' ? path.join(OUT, 'ojutam/us/index_timeframes.json') : path.join(OUT, 'ojutam/index_timeframes.json'), {});
    const data = read(file, null);
    if (!data?.candidates?.length) continue;
    const indexDay = frameDaily(frames, market === 'us' ? 'us100' : 'kospi');
    const code = indexDay.length >= 60 ? centerState(analyze(indexDay.slice(-SET.days)), indexDay.at(-1).c).code : 'NONE';
    const edge = past?.[market]?.edge ?? null;
    const seen = new Set();
    for (const cand of data.candidates) {
      if (seen.has(cand.code)) continue;
      seen.add(cand.code);
      const day = stockBars(cand.charts?.day);
      if (day.length < 80) continue;
      let v, ev;
      try {
        v = judge(day.slice(-SET.days), [{ t: day.at(-1).t, c: day.at(-1).c }], code, supportOf(day, day.at(-1).c));
        ev = evaluate(day, v, code, { edgeByGrade: edge });
      } catch { continue; }
      if (ev.forbid) blocked.push({ symbol: cand.code, name: cand.name, label: '매수 금지', why: ev.response, site: 'oju', market });
      if (ev.oversold?.show || ev.overbought?.show) watch.push({ symbol: cand.code, name: cand.name, market, oversold: ev.oversold, overbought: ev.overbought });
      if (!ev.fire) continue;
      const signalT = v.signal?.t ?? day.at(-1).t;
      const id = stableId(`oju-${market}`, cand.code, '1d', signalT);
      const created = keepCreated(hist, id, now);
      const base = market === 'us' ? `${SITE.stock}us/` : SITE.stock;
      const href = `${base}#alert-${encodeURIComponent(id)}`;
      alerts.push(alertRow({
        id, site: 'oju', market, symbol: cand.code, name: cand.name, timeframe: '1d', ev, created, href,
        currency: market === 'us' ? '$' : '원',
      }));
      charts[id] = { ...chartPack(day, ev), name: cand.name, symbol: cand.code, timeframe: '1d' };
    }
  }
  const payload = {
    version: 1,
    site: 'oju',
    generated: now,
    conditions: Object.entries(NAMES).map(([id, name]) => ({ id, name, kind: evKind(id) })),
    rules: RULE_TEXT,
    size_rule: sizeRule(1),
    backtest: past,
    alerts,
    blocked,
    watch,
  };
  write(path.join(OUT, 'ojutam/alerts/latest.json'), payload);
  write(path.join(OUT, 'ojutam/alerts/charts.json'), charts);
  write(histFile, hist);
  const btcH4 = await binance('BTCUSDT', 'h4', 180, now).catch(() => []);
  const btcDay = await binance('BTCUSDT', 'day', 80, now).catch(() => []);
  if (btcH4.length) await writeMarket(now, btcDay, btcH4);
  console.log(`주식 판단 알림 ${alerts.length}건, 매수 금지 ${blocked.length}건`);
  return payload;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const arg = process.argv[2];
  try {
    if (arg === 'coins') await buildCoins();
    else if (arg === 'stocks') await buildStocks();
    else throw new Error('coins 또는 stocks');
  } catch (e) {
    console.error(e.stack || e);
    process.exit(1);
  }
}
