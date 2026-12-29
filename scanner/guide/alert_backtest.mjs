#!/usr/bin/env node
// 판단 알림 등급을 지난 봉으로 다시 계산한다. 결과는 outputs/alerts/backtest.json 과 outputs/ojutam/alerts/backtest.json.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { analyze } from './engine.mjs';
import { centerState } from './center.mjs';
import { DAY, H4, SET, gate, supportOf, judge, settle } from './judge.mjs';
import { binance } from './feed.mjs';
import { look, pool, MAJOR } from './guide.mjs';
import { evaluate } from './confluence.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const OUT = path.join(ROOT, 'outputs');
const read = (f, d) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch { return d; } };
const write = (f, x) => { fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f + '.tmp', JSON.stringify(x, null, 2)); fs.renameSync(f + '.tmp', f); };

const empty = () => ({ total: 0, done: 0, good: 0, avg: null, best: null, worst: null });
function tally(rows) {
  const d = rows.filter(r => r.done), v = d.map(r => r.done.ret);
  const avg = v.length ? v.reduce((s, x) => s + x, 0) / v.length : null;
  return { total: rows.length, done: d.length, good: v.filter(x => x > 0).length, avg, best: v.length ? Math.max(...v) : null, worst: v.length ? Math.min(...v) : null };
}

function byGrade(rows) {
  return { A: tally(rows.filter(r => r.grade === 'A')), B: tally(rows.filter(r => r.grade === 'B')), C: tally(rows.filter(r => r.grade === 'C')), all: tally(rows) };
}

function edgeOf(stats, base) {
  const out = {};
  for (const g of ['A', 'B', 'C']) {
    const s = stats[g];
    out[g] = s.done >= 8 && s.avg != null && base != null ? s.avg > base && s.avg > 0 : null;
  }
  return out;
}

async function coinData(now = Date.now()) {
  const names = ['BTC', ...Object.keys(MAJOR)];
  const got = await pool(names.map(k => ({ k })), 4, async ({ k }) => ({ k, day: await binance(`${k}USDT`, 'day', 1800, now), h4: await binance(`${k}USDT`, 'h4', 8000, now) }));
  const bad = got.filter(x => x.error);
  if (bad.length) throw new Error(`코인 시세를 못 받음: ${bad.map(x => x.k + ' ' + x.error)}`);
  return Object.fromEntries(got.map(x => [x.k, x]));
}

async function coinBacktest(now = Date.now(), gateOn = true, data = null) {
  data = data ?? await coinData(now);
  const B = data.BTC, rows = [], last = {}, idx = {}, memo = {}, base = [];
  const from = 220;
  const cut = (h, k, t) => { let i = idx[k] ?? 0; while (i < h.length && h[i].t + H4 <= t) i++; idx[k] = i; return h.slice(Math.max(0, i - 400), i); };
  for (let i = from; i < B.day.length; i++) {
    const t = B.day[i].t + DAY, st = centerState(analyze(B.day.slice(Math.max(0, i - SET.days + 1), i + 1))), code = gate(st, B.day.slice(0, i + 1));
    for (const [k, { day, h4 }] of Object.entries(data)) {
      if (k === 'BTC') continue;
      const j = day.findIndex(x => x.t + DAY === t); if (j < 60) continue;
      const hs = cut(h4, k, t); if (hs.at(-1)?.t + H4 !== t) continue;
      const slice = day.slice(Math.max(0, j - SET.long + 1), j + 1);
      const v = look(slice, hs, code, memo[k] ??= new Map());
      const ev = evaluate(slice, v, code, { breakdownGateOn: gateOn });
      const key = `${k}:${v.verdict}`;
      if (ev.fire && last[k] !== 'alert') {
        const row = { key: k, grade: ev.grade, t, px: v.price, stop: ev.stop, target: ev.target, rr: ev.rr, passed: ev.passed, failed: ev.failed, rules: ev.rules, done: null };
        Object.assign(row, settle({ kind: 'buy', t, px: v.price, stop: ev.stop, done: null }, h4, day));
        rows.push(row);
        last[k] = 'alert';
      } else if (!ev.fire) last[k] = v.verdict;
      const z = day[j + SET.afterDays]; if (z) base.push(z.c / day[j].c - 1);
    }
  }
  const stats = byGrade(rows);
  const baseAvg = base.length ? base.reduce((s, x) => s + x, 0) / base.length : null;
  return {
    market: 'coin',
    from: B.day[from].t + DAY,
    to: B.day.at(-1).t + DAY,
    coins: Object.values(MAJOR),
    note: '큰 알트 10개, 바이낸스 일봉·4시간봉. 판단 알림이 난 날 사고, 틀린 가격 또는 20일선 규칙으로 판 성적. 수수료 0.2% 포함.',
    gate: gateOn,
    base: baseAvg,
    grades: stats,
    edge: edgeOf(stats, baseAvg),
    rules: ruleTally(rows),
    n: rows.length,
  };
}

function ruleTally(rows) {
  const one = key => tally(rows.filter(r => (r.rules || []).includes(key)));
  return { box_rebound: one('box_rebound'), rsi_retest: one('rsi_retest'), level_candle: one('level_candle') };
}

function stockBars(rows) {
  return rows.map(b => ({ t: Date.parse(b[0]), o: +b[1], h: +b[2], l: +b[3], c: +b[4], v: +b[5] || 0 }));
}

function stockSettle(row, day) {
  const after = day.filter(x => x.t > row.t);
  for (const x of after) {
    if (x.l <= row.stop) return { ...row, done: { t: x.t, ret: Math.min(x.o, row.stop) / row.px - 1, how: '틀린 가격 닿음' } };
    if (row.target && x.h >= row.target) return { ...row, done: { t: x.t, ret: Math.max(x.o, row.target) / row.px - 1, how: '1차 목표 닿음' } };
  }
  const last = after.at(-1);
  if (after.length >= 10 && last) return { ...row, done: { t: last.t, ret: last.c / row.px - 1, how: '10일 뒤' } };
  return row;
}

function indexCodes(indexDay) {
  const map = new Map();
  if (indexDay.length < 60) return map;
  for (let i = 59; i < indexDay.length; i++) {
    map.set(indexDay[i].t, centerState(analyze(indexDay.slice(Math.max(0, i - 399), i + 1))).code);
  }
  return map;
}

function stockBacktest(market, gateOn = true) {
  const file = market === 'us' ? path.join(OUT, 'ojutam/us/scan_data.json') : path.join(OUT, 'ojutam/scan_data.json');
  const framesFile = market === 'us' ? path.join(OUT, 'ojutam/us/index_timeframes.json') : path.join(OUT, 'ojutam/index_timeframes.json');
  const data = read(file, null), frames = read(framesFile, {});
  if (!data?.candidates?.length) return { market, error: '스캔 자료 없음', grades: { A: empty(), B: empty(), C: empty(), all: empty() }, edge: { A: null, B: null, C: null }, n: 0 };
  const idxKey = market === 'us' ? 'us100' : 'kospi';
  const indexDay = ((frames[idxKey] || {}).D?.rows || []).map(r => ({ t: Date.parse(r.time), o: r.open, h: r.high, l: r.low, c: r.close, v: 0 }));
  const codes = indexCodes(indexDay);
  const rows = [], base = [];
  const seen = new Set(), used = new Set();
  let n = 0;
  for (const cand of data.candidates) {
    if (used.has(cand.code)) continue;
    used.add(cand.code);
    const day = stockBars(cand.charts?.day || []);
    if (day.length < 80) continue;
    let lastFire = false;
    const memo = new Map();
    const start = Math.max(70, day.length - 50);
    for (let i = start; i < day.length - 1; i++) {
      const slice = day.slice(0, i + 1);
      const code = codes.get(slice.at(-1).t) || 'NORMAL';
      let v, ev;
      try {
        v = judge(slice.slice(-SET.days), [{ t: slice.at(-1).t, c: slice.at(-1).c }], code, supportOf(slice, slice.at(-1).c, memo));
        ev = evaluate(slice, v, code, { breakdownGateOn: gateOn, lite: true });
      } catch {
        continue;
      }
      if (ev.fire && !lastFire) {
        const id = `${cand.code}:${slice.at(-1).t}`;
        if (!seen.has(id)) {
          seen.add(id);
          rows.push(stockSettle({ key: cand.code, grade: ev.grade, t: slice.at(-1).t, px: v.price, stop: ev.stop, target: ev.target, rr: ev.rr, rules: ev.rules, done: null }, day));
        }
        lastFire = true;
      } else if (!ev.fire) lastFire = false;
      if (i + 10 < day.length) base.push(day[i + 10].c / day[i].c - 1);
    }
    if (++n % 50 === 0) console.error(`${market} ${gateOn ? 'gate' : 'open'} ${n}`);
  }
  const stats = byGrade(rows);
  const baseAvg = base.length ? base.reduce((s, x) => s + x, 0) / base.length : null;
  return {
    market,
    from: data.market_date,
    note: `${market === 'us' ? '나스닥' : '국장'} 스캔 후보의 최근 약 50거래일. 판단 알림이 난 다음 날부터 틀린 가격·1차 목표·10일 규칙으로 본 성적. 수수료·세금 제외. 후보만 골라 계산해서 실제보다 좋게 나왔을 수 있어요.`,
    gate: gateOn,
    base: baseAvg,
    grades: stats,
    edge: edgeOf(stats, baseAvg),
    rules: ruleTally(rows),
    n: rows.length,
    universe: used.size,
  };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const arg = process.argv[2] || 'all';
  try {
    if (arg === 'coin' || arg === 'all') {
      const data = await coinData();
      const withGate = await coinBacktest(Date.now(), true, data);
      const without = await coinBacktest(Date.now(), false, data);
      const coin = { ...withGate, withoutGate: { n: without.n, base: without.base, grades: without.grades, edge: without.edge } };
      write(path.join(OUT, 'alerts/backtest.json'), coin);
      console.log('coin-with-gate', JSON.stringify({ n: coin.n, base: coin.base, grades: coin.grades, edge: coin.edge }, null, 1));
      console.log('coin-without-gate', JSON.stringify(coin.withoutGate, null, 1));
    }
    if (arg === 'stock' || arg === 'all') {
      const kr = stockBacktest('kr', true), us = stockBacktest('us', true);
      const krOff = stockBacktest('kr', false), usOff = stockBacktest('us', false);
      write(path.join(OUT, 'ojutam/alerts/backtest.json'), {
        kr: { ...kr, withoutGate: { n: krOff.n, grades: krOff.grades, edge: krOff.edge, base: krOff.base } },
        us: { ...us, withoutGate: { n: usOff.n, grades: usOff.grades, edge: usOff.edge, base: usOff.base } },
        made: Date.now(),
      });
      console.log('kr-with-gate', JSON.stringify({ n: kr.n, base: kr.base, grades: kr.grades, edge: kr.edge }, null, 1));
      console.log('kr-without-gate', JSON.stringify({ n: krOff.n, grades: krOff.grades, edge: krOff.edge }, null, 1));
      console.log('us-with-gate', JSON.stringify({ n: us.n, base: us.base, grades: us.grades, edge: us.edge }, null, 1));
      console.log('us-without-gate', JSON.stringify({ n: usOff.n, grades: usOff.grades, edge: usOff.edge }, null, 1));
    }
  } catch (e) {
    console.error(e.stack || e);
    process.exit(1);
  }
}
