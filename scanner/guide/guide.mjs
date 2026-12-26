#!/usr/bin/env node
// 오코탐 길라잡이: 비트코인 신호등, 코인별 박스 그림, 성적표를 outputs/guide 에 쓴다.
// node scanner/guide/guide.mjs            새 판정 (4시간마다)
// node scanner/guide/guide.mjs --backfill  지난 봉으로 성적을 다시 계산 (규칙을 바꿨을 때만)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { analyze, reversalUp, RULES } from './engine.mjs';
import { centerState } from './center.mjs';
import { DAY, H4, SET, BLOCK, RULE, lineOf, gate, lightOf, supportOf, judge, record, settle, score } from './judge.mjs';
import { binance, upbit } from './feed.mjs';
import { picture } from './picture.mjs';

const OUT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../outputs');
const read = (f, d) => { try { return JSON.parse(fs.readFileSync(path.join(OUT, f), 'utf8')); } catch { return d; } };
const write = (f, x) => { const p = path.join(OUT, 'guide', f); fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p + '.tmp', JSON.stringify(x)); fs.renameSync(p + '.tmp', p); };
export const MAJOR = { ETH: '이더리움', XRP: '리플', SOL: '솔라나', DOGE: '도지코인', ADA: '에이다', LINK: '체인링크', AVAX: '아발란체', TRX: '트론', DOT: '폴카닷', SUI: '수이' };

// SOXSB, NVDAB처럼 끝에 B가 붙은 주식 토큰으로 보이는 것은 비트코인을 따라가는 알트가 아니라서 뺀다
export const stockToken = m => { const k = m.replace(/USDT$/, ''); return k.length >= 4 && k.endsWith('B') && k !== 'SHIB'; };

export function look(day, h4, code, memo) {
  return judge(day.slice(-SET.days), h4, code, h4.length ? supportOf(day.slice(-SET.long), h4.at(-1).c, memo) : null);
}

export async function pool(items, n, f) { const out = []; let i = 0; await Promise.all(Array.from({ length: n }, async () => { while (i < items.length) { const k = i++; out[k] = await f(items[k]).catch(e => ({ ...items[k], error: String(e.message ?? e) })); } })); return out; }

export async function live(now = Date.now()) {
  const [bd, bh] = await Promise.all([binance('BTCUSDT', 'day', SET.long, now), binance('BTCUSDT', 'h4', 300, now)]);
  if (bd.length < 60 || !bh.length || now - (bh.at(-1).t + H4) > 2 * H4) throw new Error('비트코인 시세가 최신이 아님');
  const state = centerState(analyze(bd.slice(-SET.days)), bh.at(-1).c), at = bh.at(-1).t + H4;
  const btc = look(bd, bh, 'NORMAL'); btc.code = state.code; btc.trendLine = lineOf(bd, SET.trendLine);
  const code = gate(state, bd), light = lightOf(state, btc.verdict === 'buy', code);

  const best = (rows, code, sc) => { const m = new Map(); for (const r of rows) if (!(m.get(r[code]) >= +r[sc])) m.set(r[code], +r[sc]); return [...m].sort((x, y) => y[1] - x[1]).slice(0, 10).map(x => x[0]); };
  const scan = read('latest_scan.json', []), bscan = (read('binance/latest.json', {}).candidates ?? []).filter(r => !stockToken(r.market));
  const kname = Object.fromEntries(scan.map(r => [r['코드'], r['종목명']]));
  const list = [
    ...[...new Set([...Object.keys(MAJOR).map(k => `KRW-${k}`), ...best(scan, '코드', '점수').filter(c => c.startsWith('KRW-') && c !== 'KRW-BTC')])].map(key => ({ ex: 'up', key, name: MAJOR[key.slice(4)] ?? kname[key] ?? key.slice(4), cur: '원' })),
    ...[...new Set([...Object.keys(MAJOR).map(k => `${k}USDT`), ...best(bscan, 'market', 'score').filter(c => c !== 'BTCUSDT')])].map(key => ({ ex: 'bn', key, name: MAJOR[key.slice(0, -4)] ?? key.slice(0, -4), cur: 'USDT' })),
  ];
  let old = read('guide/signals.json', { rows: [], last: {}, lights: [], rule: RULE });
  if (old.rule !== RULE) old = { rows: [], last: {}, lights: old.lights ?? [], before: [...(old.before ?? []), { rule: old.rule ?? 1, since: old.since, rows: old.rows }] }; // 옛 규칙의 기록은 지우지 않고 따로 둔다
  // 목록에서 빠진 코인도 성적은 끝까지 매긴다
  for (const r of old.rows) if (!r.done && !list.some(c => c.key === r.key)) list.push({ ex: r.key.startsWith('KRW-') ? 'up' : 'bn', key: r.key, name: r.name, cur: r.key.startsWith('KRW-') ? '원' : 'USDT', hidden: true });
  const got = await pool(list, 8, async c => {
    const f = c.ex === 'up' ? upbit : binance, day = await f(c.key, 'day', SET.long, now), h4 = await f(c.key, 'h4', 400, now);
    if (!h4.length || now - (h4.at(-1).t + H4) > 6 * H4) throw new Error('시세가 최신이 아님');
    const v = look(day, h4, code);
    return { ...c, h4, day, v, svg: c.hidden ? '' : picture(c.name, day, v) };
  });
  const ok = got.filter(x => !x.error), rows = old.rows.map(r => { const c = ok.find(x => x.key === r.key); return r.done || !c ? r : settle(r, c.h4, c.day); }), last = { ...old.last };
  // 두 거래소에 다 있는 코인은 업비트 쪽만 적어, 같은 신호를 두 번 세지 않는다
  const inUp = new Set(ok.filter(c => c.ex === 'up').map(c => `${c.key.slice(4)}USDT`));
  for (const c of ok) if (!c.hidden && !inUp.has(c.key)) { const row = record(rows, c.key, c.v, last[c.key], at); if (row) row.name = c.name; last[c.key] = c.v.verdict; }
  const lights = old.lights.at(-1)?.code === code ? old.lights : [...old.lights, { t: at, code, title: light.title, px: btc.price }].slice(-60);
  const ledger = { rule: RULE, before: old.before ?? [], since: old.since ?? at, rows, last, lights };
  const dom = read('global_market_data.json', {}).btc_d;
  const guide = { version: 1, at, made: now, code, block: BLOCK.includes(code), light, dominance: dom?.value != null ? { value: dom.value, change: dom.change_24h_pct_point ?? null } : null,
    btc: { ...btc, svg: picture('비트코인', bd, btc) }, coins: ok.filter(c => !c.hidden).map(({ h4, day, ...c }) => c), failed: got.filter(x => x.error).map(x => ({ key: x.key, error: x.error })),
    score: { since: ledger.since, ...score(rows), recent: rows.slice(-12).reverse() }, lights: lights.slice(-6) };
  if (!guide.coins.length) throw new Error('코인 시세를 하나도 못 받음');
  write('signals.json', ledger); write('guide.json', guide);
  return guide;
}

// 지난 날마다 "그날 화면이 있었다면" 무엇이라고 했을지 똑같은 함수로 판정한다. 그날 뒤의 봉은 넘기지 않는다.
export function replay(data, from) {
  const B = data.BTC, rows = [], base = [], byLight = {}, last = {}, idx = {}, memo = {};
  const cut = (h, k, t) => { let i = idx[k] ?? 0; while (i < h.length && h[i].t + H4 <= t) i++; idx[k] = i; return h.slice(Math.max(0, i - 400), i); };
  for (let i = from; i < B.day.length; i++) {
    const t = B.day[i].t + DAY, st = centerState(analyze(B.day.slice(Math.max(0, i - SET.days + 1), i + 1))), code = gate(st, B.day.slice(0, i + 1));
    for (const [k, { day, h4 }] of Object.entries(data)) {
      if (k === 'BTC') continue;
      const j = day.findIndex(x => x.t + DAY === t); if (j < 60) continue;
      const hs = cut(h4, k, t); if (hs.at(-1)?.t + H4 !== t) continue;
      const v = look(day.slice(Math.max(0, j - SET.long + 1), j + 1), hs, code, memo[k] ??= new Map()), row = record(rows, k, v, last[k], t);
      if (row) { row.name = MAJOR[k]; row.btc = st.trend; row.light = code; Object.assign(row, settle(row, h4, day)); } // 결과는 신호를 적은 뒤에만 매긴다
      last[k] = v.verdict;
      const z = day[j + SET.afterDays]; if (z) { const r = z.c / day[j].c - 1; base.push(r); (byLight[code] ??= []).push(r); }
    }
  }
  return { rows, base, byLight };
}

// 매수 신호를 다섯 자리로 나눠 따라 샀을 때 돈이 어떻게 됐을지. 하루에 한 번 평가하고, 자리가 없으면 건너뛴다. 끝나지 않은 것은 그날 가격으로 센다.
export function account(rows, data, from, slots = 5) {
  const px = Object.fromEntries(Object.entries(data).map(([k, x]) => [k, new Map(x.day.map(b => [b.t + DAY, b.c]))])), buys = rows.filter(r => r.kind === 'buy').sort((a, b) => a.t - b.t || (a.px / a.stop) - (b.px / b.stop));
  let cash = 1, hold = [], top = 1, down = 0, n = 0; const eq = [];
  for (const { t: t0 } of data.BTC.day) {
    const t = t0 + DAY; if (t < from) continue;
    hold = hold.filter(h => { if (h.r.done && h.r.done.t <= t) { cash += h.a * (1 + h.r.done.ret); return false; } h.v = px[h.r.key].get(t) ?? h.v; return true; });
    const all = cash + hold.reduce((s, h) => s + h.a * h.v / h.r.px, 0);
    for (const r of buys) if (r.t === t && hold.length < slots) { const a = Math.min(all / slots, cash); if (a > 0) { cash -= a; hold.push({ r, a, v: r.px }); n++; } }
    eq.push([t, all]); top = Math.max(top, all); down = Math.min(down, all / top - 1);
  }
  const years = (eq.at(-1)[0] - eq[0][0]) / (365.25 * DAY), B = data.BTC.day.filter(x => x.t + DAY >= from); let bt = 0, bd = 0; for (const x of B) { bt = Math.max(bt, x.c); bd = Math.min(bd, x.c / bt - 1); }
  return { from, n, year: eq.at(-1)[1] ** (1 / years) - 1, down, btcYear: (B.at(-1).c / B[0].c) ** (1 / years) - 1, btcDown: bd };
}

// 비트코인이 매수존에 오면 큰 알트를 똑같이 나눠 사고, 그 박스의 매도존에 닿거나 저점 아래로 마감하면 다음 날 시가에 모두 판다.
// turned: 도착한 날 바로가 아니라 반전 캔들과 다음 봉 확인까지 본 다음에 산다.
export function centerTrades(data, from, turned) {
  const B = data.BTC.day, maps = Object.entries(data).filter(([k]) => k !== 'BTC').map(([, x]) => new Map(x.day.map(k => [k.t, k.o]))), out = []; let hold = null;
  const basket = (i, j) => { const a = maps.map(q => [q.get(B[i].t), q.get(B[j].t)]).filter(x => x[0] && x[1]).map(x => x[1] / x[0] - 1); return a.length >= 3 ? a.reduce((x, y) => x + y, 0) / a.length - SET.fee : null; };
  for (let i = from; i + 1 < B.length; i++) {
    const x = B[i];
    if (hold) {
      const pos = (x.c - hold.bottom) / (hold.top - hold.bottom);
      if (pos >= RULES.sell || pos < 0) { const r = basket(hold.i, i + 1); if (r != null) out.push({ r, broke: pos < 0 }); hold = null; }
      continue;
    }
    const s = centerState(analyze(B.slice(Math.max(0, i - SET.days + 1), i + 1))); if (s.hot) continue;
    const b = turned ? s.boxes.find(q => q.pos <= 0.35 && B[i - 1].l <= q.bottom + RULES.buy * (q.top - q.bottom)) : s.boxes.find(q => q.pos <= RULES.buy);
    if (b && (!turned || (reversalUp(B, i - 1) && x.c > B[i - 1].h))) hold = { i: i + 1, bottom: b.bottom, top: b.top };
  }
  return { total: out.length, done: out.length, good: out.filter(x => x.r > 0).length, broke: out.filter(x => x.broke).length, avg: out.length ? out.reduce((q, x) => q + x.r, 0) / out.length : null };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) try {
  if (process.argv.includes('--backfill')) {
    const names = ['BTC', ...Object.keys(MAJOR)], from = 200, now = Date.now();
    const got = await pool(names.map(k => ({ k })), 6, async ({ k }) => ({ k, day: await binance(`${k}USDT`, 'day', 5000, now), h4: await binance(`${k}USDT`, 'h4', 30000, now) }));
    const bad = got.filter(x => x.error); if (bad.length) throw new Error(`시세를 못 받음: ${bad.map(x => x.k)}`);
    const data = Object.fromEntries(got.map(x => [x.k, x])), { rows, base, byLight } = replay(data, from), center = { touch: centerTrades(data, from, false), turned: centerTrades(data, from, true) }, m = a => a.reduce((x, y) => x + y, 0) / a.length, B = got[0].day, acc = [B[from].t + DAY, Date.UTC(2022, 0, 1)].map(t => account(rows, data, t));
    write('past.json', { rule: RULE, account: acc, made: now, from: B[from].t + DAY, to: B.at(-1).t + DAY, coins: Object.values(MAJOR), ...score(rows), base: m(base), center, light: Object.fromEntries(Object.entries(byLight).map(([k, a]) => [k, { n: a.length, avg: m(a) }])), rows: rows.map(({ key, kind, t, done }) => ({ key, kind, t, done })) });
    console.log(JSON.stringify({ ...score(rows), acc, center, base: m(base), light: Object.fromEntries(Object.entries(byLight).map(([k, a]) => [k, [a.length, m(a)]])) }, null, 1));
  } else {
    const g = await live(), n = {}; for (const c of g.coins) n[c.v.verdict] = (n[c.v.verdict] ?? 0) + 1;
    console.log(`길라잡이: ${g.light.title} (${g.code}), 코인 ${g.coins.length}개 ${JSON.stringify(n)}, 못 받은 것 ${g.failed.length}개`);
  }
} catch (e) { console.error(`길라잡이 실패: ${e.stack}`); process.exit(1); }
