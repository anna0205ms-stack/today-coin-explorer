#!/usr/bin/env node
// 오코탐 길라잡이: 비트코인 신호등, 코인별 박스 그림, 성적표를 outputs/guide 에 쓴다.
// node scanner/guide/guide.mjs            새 판정 (4시간마다)
// node scanner/guide/guide.mjs --backfill  지난 봉으로 성적을 다시 계산 (규칙을 바꿨을 때만)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { analyze, atr, swings } from './engine.mjs';
import { centerState } from './center.mjs';
import { DAY, H4, SET, BLOCK, lightOf, liveBuy, judge, record, settle, score } from './judge.mjs';
import { binance, upbit } from './feed.mjs';
import { picture } from './picture.mjs';

const OUT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../outputs');
const read = (f, d) => { try { return JSON.parse(fs.readFileSync(path.join(OUT, f), 'utf8')); } catch { return d; } };
const write = (f, x) => { const p = path.join(OUT, 'guide', f); fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p + '.tmp', JSON.stringify(x)); fs.renameSync(p + '.tmp', p); };
export const MAJOR = { ETH: '이더리움', XRP: '리플', SOL: '솔라나', DOGE: '도지코인', ADA: '에이다', LINK: '체인링크', AVAX: '아발란체', TRX: '트론', DOT: '폴카닷', SUI: '수이' };

// SOXSB, NVDAB처럼 끝에 B가 붙은 주식 토큰으로 보이는 것은 비트코인을 따라가는 알트가 아니라서 뺀다
export const stockToken = m => { const k = m.replace(/USDT$/, ''); return k.length >= 4 && k.endsWith('B') && k !== 'SHIB'; };

export const toolsFor = h4 => ({
  day: r => ({ atr: r.dayAtr, sw: r.swings }),
  h4: (box, price) => { const b = h4.slice(-SET.h4Look), a = atr(b); return b.length < 60 ? null : liveBuy(b, { atr: a, sw: swings(b, a) }, box, price, SET.freshH4, '4시간봉'); },
});
export function look(day, h4, code) {
  const d = day.slice(-SET.days), t = toolsFor(h4);
  return judge(d, h4, code, { ...t, day: r => ({ atr: atr(d), sw: r.swings }) });
}

async function pool(items, n, f) { const out = []; let i = 0; await Promise.all(Array.from({ length: n }, async () => { while (i < items.length) { const k = i++; out[k] = await f(items[k]).catch(e => ({ ...items[k], error: String(e.message ?? e) })); } })); return out; }

export async function live(now = Date.now()) {
  const [bd, bh] = await Promise.all([binance('BTCUSDT', 'day', SET.days, now), binance('BTCUSDT', 'h4', SET.h4Look, now)]);
  if (bd.length < 60 || !bh.length || now - (bh.at(-1).t + H4) > 2 * H4) throw new Error('비트코인 시세가 최신이 아님');
  const state = centerState(analyze(bd), bh.at(-1).c), light = lightOf(state), at = bh.at(-1).t + H4;
  const btc = look(bd, bh, 'NORMAL'); btc.code = state.code;

  const best = (rows, code, sc) => { const m = new Map(); for (const r of rows) if (!(m.get(r[code]) >= +r[sc])) m.set(r[code], +r[sc]); return [...m].sort((x, y) => y[1] - x[1]).slice(0, 10).map(x => x[0]); };
  const scan = read('latest_scan.json', []), bscan = (read('binance/latest.json', {}).candidates ?? []).filter(r => !stockToken(r.market));
  const kname = Object.fromEntries(scan.map(r => [r['코드'], r['종목명']]));
  const list = [
    ...[...new Set([...Object.keys(MAJOR).map(k => `KRW-${k}`), ...best(scan, '코드', '점수').filter(c => c.startsWith('KRW-') && c !== 'KRW-BTC')])].map(key => ({ ex: 'up', key, name: MAJOR[key.slice(4)] ?? kname[key] ?? key.slice(4), cur: '원' })),
    ...[...new Set([...Object.keys(MAJOR).map(k => `${k}USDT`), ...best(bscan, 'market', 'score').filter(c => c !== 'BTCUSDT')])].map(key => ({ ex: 'bn', key, name: MAJOR[key.slice(0, -4)] ?? key.slice(0, -4), cur: 'USDT' })),
  ];
  const old = read('guide/signals.json', { rows: [], last: {}, lights: [] });
  // 목록에서 빠진 코인도 성적은 끝까지 매긴다
  for (const r of old.rows) if (!r.done && !list.some(c => c.key === r.key)) list.push({ ex: r.key.startsWith('KRW-') ? 'up' : 'bn', key: r.key, name: r.name, cur: r.key.startsWith('KRW-') ? '원' : 'USDT', hidden: true });
  const got = await pool(list, 8, async c => {
    const f = c.ex === 'up' ? upbit : binance, day = await f(c.key, 'day', SET.days, now), h4 = await f(c.key, 'h4', 400, now);
    if (!h4.length || now - (h4.at(-1).t + H4) > 6 * H4) throw new Error('시세가 최신이 아님');
    const v = look(day, h4, state.code);
    return { ...c, h4, v, svg: c.hidden ? '' : picture(c.name, day, v) };
  });
  const ok = got.filter(x => !x.error), rows = old.rows.map(r => { const c = ok.find(x => x.key === r.key); return r.done || !c ? r : settle(r, c.h4); }), last = { ...old.last };
  // 두 거래소에 다 있는 코인은 업비트 쪽만 적어, 같은 신호를 두 번 세지 않는다
  const inUp = new Set(ok.filter(c => c.ex === 'up').map(c => `${c.key.slice(4)}USDT`));
  for (const c of ok) if (!c.hidden && !inUp.has(c.key)) { const row = record(rows, c.key, c.v, last[c.key], at); if (row) row.name = c.name; last[c.key] = c.v.verdict; }
  const lights = old.lights.at(-1)?.code === state.code ? old.lights : [...old.lights, { t: at, code: state.code, title: light.title, px: btc.price }].slice(-60);
  const ledger = { since: old.since ?? at, rows, last, lights };
  const dom = read('global_market_data.json', {}).btc_d;
  const guide = { version: 1, at, made: now, code: state.code, block: BLOCK.includes(state.code), light, dominance: dom?.value != null ? { value: dom.value, change: dom.change_24h_pct_point ?? null } : null,
    btc: { ...btc, svg: picture('비트코인', bd, btc) }, coins: ok.filter(c => !c.hidden).map(({ h4, ...c }) => c), failed: got.filter(x => x.error).map(x => ({ key: x.key, error: x.error })),
    score: { since: ledger.since, ...score(rows), recent: rows.slice(-12).reverse() }, lights: lights.slice(-6) };
  if (!guide.coins.length) throw new Error('코인 시세를 하나도 못 받음');
  write('signals.json', ledger); write('guide.json', guide);
  return guide;
}

// 지난 날마다 "그날 화면이 있었다면" 무엇이라고 했을지 똑같은 함수로 판정한다. 그날 뒤의 봉은 넘기지 않는다.
export function replay(data, from) {
  const B = data.BTC, rows = [], base = [], byLight = {}, last = {}, idx = {};
  const cut = (h, k, t) => { let i = idx[k] ?? 0; while (i < h.length && h[i].t + H4 <= t) i++; idx[k] = i; return h.slice(Math.max(0, i - 400), i); };
  for (let i = from; i < B.day.length; i++) {
    const t = B.day[i].t + DAY, st = centerState(analyze(B.day.slice(Math.max(0, i - SET.days + 1), i + 1)));
    for (const [k, { day, h4 }] of Object.entries(data)) {
      if (k === 'BTC') continue;
      const j = day.findIndex(x => x.t + DAY === t); if (j < 60) continue;
      const hs = cut(h4, k, t); if (hs.at(-1)?.t + H4 !== t) continue;
      const v = look(day.slice(Math.max(0, j - SET.days + 1), j + 1), hs, st.code), row = record(rows, k, v, last[k], t);
      if (row) { row.name = MAJOR[k]; row.btc = st.trend; row.light = st.code; Object.assign(row, settle(row, h4)); } // 결과는 신호를 적은 뒤에만 매긴다
      last[k] = v.verdict;
      const z = day[j + SET.afterDays]; if (z) { const r = z.c / day[j].c - 1; base.push(r); (byLight[st.code] ??= []).push(r); }
    }
  }
  return { rows, base, byLight };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) try {
  if (process.argv.includes('--backfill')) {
    const names = ['BTC', ...Object.keys(MAJOR)], from = 200, now = Date.now();
    const got = await pool(names.map(k => ({ k })), 6, async ({ k }) => ({ k, day: await binance(`${k}USDT`, 'day', 1000, now), h4: await binance(`${k}USDT`, 'h4', 6000, now) }));
    const bad = got.filter(x => x.error); if (bad.length) throw new Error(`시세를 못 받음: ${bad.map(x => x.k)}`);
    const { rows, base, byLight } = replay(Object.fromEntries(got.map(x => [x.k, x])), from), m = a => a.reduce((x, y) => x + y, 0) / a.length, B = got[0].day;
    write('past.json', { made: now, from: B[from].t + DAY, to: B.at(-1).t + DAY, coins: Object.values(MAJOR), ...score(rows), base: m(base), light: Object.fromEntries(Object.entries(byLight).map(([k, a]) => [k, { n: a.length, avg: m(a) }])), rows });
    console.log(JSON.stringify({ ...score(rows), base: m(base), light: Object.fromEntries(Object.entries(byLight).map(([k, a]) => [k, [a.length, m(a)]])) }, null, 1));
  } else {
    const g = await live(), n = {}; for (const c of g.coins) n[c.v.verdict] = (n[c.v.verdict] ?? 0) + 1;
    console.log(`길라잡이: ${g.light.title} (${g.code}), 코인 ${g.coins.length}개 ${JSON.stringify(n)}, 못 받은 것 ${g.failed.length}개`);
  }
} catch (e) { console.error(`길라잡이 실패: ${e.stack}`); process.exit(1); }
