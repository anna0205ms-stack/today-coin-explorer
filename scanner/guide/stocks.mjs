#!/usr/bin/env node
// 오주탐 내 종목: 국장(코스피·코스닥·ETF)과 미장(나스닥·뉴욕·아멕스·ETF)에 상장된 모든 종목의 이름, 마감 가격, 일봉, 지금 판정을 적는다.
// node scanner/guide/stocks.mjs kr|us <폴더>  → <폴더>/<시장>/list.json, <폴더>/<시장>/d/<코드>.json
// 파일이 많고 매일 바뀌어서 사이트 저장소의 기록이 아니라 stock-data 라는 따로 둔 자리에 마지막 것만 올린다.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { analyze } from './engine.mjs';
import { centerState } from './center.mjs';
import { DAY, SET, judge, supportOf } from './judge.mjs';
import { pool } from './guide.mjs';
import { pack, slim } from './coins.mjs';
import { closesOf, fix } from './krx_close.mjs';

export const LONG = 600;           // 판정에 쓰는 일봉 수. 거름망(oju_support.mjs)과 같은 길이
const SHOW = 120;                  // 화면에 주는 일봉 수. 그림(80개)과 20일선, 30일 변화에 충분하다
const MIN_US = 1e6;                // 미장은 하루 거래대금이 이만큼(달러)은 돼야 차트를 만든다. 이름과 가격은 모두 찾을 수 있다.
const read = (f, d) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch { return d; } };
const write = (f, x) => { fs.writeFileSync(f + '.tmp', JSON.stringify(x)); fs.renameSync(f + '.tmp', f); };
const num = x => { const v = typeof x === 'number' ? x : parseFloat(String(x ?? '').replace(/,/g, '')); return Number.isFinite(v) ? v : null; };
const dayOf = s => { const d = String(s).replace(/-/g, '').slice(0, 8); return Date.UTC(+d.slice(0, 4), +d.slice(4, 6) - 1, +d.slice(6)); };
const ymd = t => new Date(t).toISOString().slice(0, 10).replace(/-/g, '');
export const fileOf = k => `${k.replace(/[^A-Za-z0-9.-]/g, '_')}.json`;

async function get(url, text = false) {
  for (let n = 0; ; n++) try {
    const r = await fetch(url, { headers: { 'User-Agent': 'Mozilla/5.0' }, signal: AbortSignal.timeout(20000) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`); return await (text ? r.text() : r.json());
  } catch (e) { if (n >= 3) throw e; await new Promise(q => setTimeout(q, 800 * 2 ** n)); }
}
async function pages(url, size, rowsOf) {
  const one = p => get(`${url}?page=${p}&pageSize=${size}`), first = await one(1), n = Math.ceil(first.totalCount / size);
  const rest = await pool(Array.from({ length: Math.max(0, n - 1) }, (_, i) => ({ p: i + 2 })), 4, x => one(x.p)), bad = rest.find(x => x.error); if (bad) throw new Error(`목록 ${bad.p}쪽: ${bad.error}`);
  return [first, ...rest].flatMap(rowsOf);
}

// 거래소가 닫힌 뒤의 날짜만 쓴다. 장중에는 오늘 봉을 버린다.
export function closedDay(us, now) {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: us ? 'America/New_York' : 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(now).map(x => [x.type, x.value]));
  const today = Date.UTC(+p.year, +p.month - 1, +p.day); return +p.hour * 60 + +p.minute >= 16 * 60 + (us ? 15 : 0) ? today : today - DAY;
}
export const naverBars = s => [...s.matchAll(/\["(\d{8})",\s*([\d.]+),\s*([\d.]+),\s*([\d.]+),\s*([\d.]+)/g)].map(m => ({ t: dayOf(m[1]), o: +m[2], h: +m[3], l: +m[4], c: +m[5] }));
// 거래가 멈춘 날은 시·고·저가 0으로 온다. 그날은 종가로 채운다.
const clean = (b, last) => b.filter(x => x.c > 0 && x.t <= last).map(x => x.o > 0 && x.h > 0 && x.l > 0 ? { ...x, h: Math.max(x.h, x.o, x.c), l: Math.min(x.l, x.o, x.c) } : { ...x, o: x.c, h: x.c, l: x.c }).slice(-LONG);
async function krBars(code, last) { return clean(naverBars(await get(`https://api.finance.naver.com/siseJson.naver?symbol=${code}&requestType=1&startTime=${ymd(last - 900 * DAY)}&endTime=${ymd(last)}&timeframe=day`, true)), last); }
async function usBars(id, last, kind = 'item') { return clean((await get(`https://api.stock.naver.com/chart/foreign/${kind}/${encodeURIComponent(id)}/day?startDateTime=${ymd(last - 900 * DAY)}0000&endDateTime=${ymd(last + DAY)}0000`)).map(x => ({ t: dayOf(x.localDate), o: x.openPrice, h: x.highPrice, l: x.lowPrice, c: x.closePrice })), last); }

// 코인과 같은 함수로 판정한다. 신호등만 비트코인 대신 그 종목의 지수를 본다.
export function verdictOf(day, code, index) {
  const w = day.slice(-60), x = day.at(-1);
  if (w.length >= 60 && Math.max(...w.map(b => b.h)) / Math.min(...w.map(b => b.l)) < 1.03) return { verdict: 'peg', price: x.c, why: '가격이 거의 움직이지 않는 종목이라 사고팔 자리를 따지지 않아요' };
  const v = judge(day.slice(-SET.days), [{ t: x.t, c: x.c }], code, supportOf(day, x.c)); return slim({ ...v, why: v.why.replace('비트코인', index) });
}

async function names(us) {
  const seen = new Set(), keep = r => r.k && r.p > 0 && !seen.has(r.k) && seen.add(r.k);
  if (!us) {
    const at = (m, u) => pages(`https://m.stock.naver.com/api/stocks/${u}`, 100, x => x.stocks).then(q => q.map(x => ({ k: x.itemCode, n: x.stockName, m, p: num(x.closePrice), r: num(x.fluctuationsRatio), v: num(x.accumulatedTradingValueRaw) })));
    return (await Promise.all([at('ETF', 'etf'), at('코스피', 'marketValue/KOSPI'), at('코스닥', 'marketValue/KOSDAQ')])).flat().filter(keep).sort((a, b) => b.v - a.v);
  }
  const row = m => x => ({ k: x.symbolCode, id: x.reutersCode, n: x.stockName, e: x.stockNameEng === x.stockName ? '' : x.stockNameEng, m, p: num(x.closePrice), r: num(x.fluctuationsRatio), v: num(x.accumulatedTradingValueRaw) });
  const at = (m, u, size, key) => pages(`https://api.stock.naver.com/${u}`, size, x => x[key].map(row(m)));
  return (await Promise.all([at('나스닥', 'stock/exchange/NASDAQ/marketValue', 100, 'stocks'), at('뉴욕', 'stock/exchange/NYSE/marketValue', 100, 'stocks'), at('아멕스', 'stock/exchange/AMEX/marketValue', 100, 'stocks'), at('ETF', 'etf/priceTop', 60, 'etfs')])).flat().filter(keep).sort((a, b) => b.v - a.v);
}

export async function run(market, out, now = Date.now(), limit = Infinity) {
  const us = market === 'us', dir = path.join(out, market), max = closedDay(us, now); fs.mkdirSync(path.join(dir, 'd'), { recursive: true });
  const index = Object.fromEntries(await Promise.all((us ? [['나스닥', '.IXIC']] : [['코스피', 'KOSPI'], ['코스닥', 'KOSDAQ']]).map(async ([k, id]) => [k, us ? await usBars(id, max, 'index') : await krBars(id, max)])));
  const last = Math.max(...Object.values(index).map(b => b.at(-1)?.t ?? 0)); if (now - last > 12 * DAY) throw new Error('지수 일봉이 오래됨');
  const had = read(path.join(dir, 'list.json'), {}); // regular이 없는 국장 자료는 시간외 가격이 섞인 옛것이라 새로 만든다
  if (had.at === last && (us || had.regular) && limit === Infinity) return { day: ymd(last), skip: '이미 이날 것까지 있음' };
  const code = Object.fromEntries(Object.entries(index).map(([k, b]) => [k, centerState(analyze(b.slice(-SET.days))).code])), ix = m => us ? '나스닥' : code[m] ? m : '코스피';
  const list = (await names(us)).slice(0, limit); if (list.length < Math.min(limit, 2000)) throw new Error(`상장 목록이 너무 짧음: ${list.length}`);
  const symbol = c => `${c.k}.${c.m === '코스닥' ? 'KQ' : 'KS'}`, closes = us ? new Map() : await closesOf(list.map(symbol), now);
  if (!us && closes.size < list.length * 0.8) console.log(`::warning::정규장 마감 가격을 받지 못한 종목이 많음: ${list.length - closes.size}/${list.length}`);
  const got = await pool(list, 10, async c => {
    const f = path.join(dir, 'd', fileOf(c.k)); if (us && c.v < MIN_US * (fs.existsSync(f) ? 0.1 : 1)) return { ...c, none: true };
    const day = us ? await usBars(c.id, last) : fix(await krBars(c.k, last), closes.get(symbol(c))); if (!day.length) return { ...c, none: true };
    const v = verdictOf(day, code[ix(c.m)], ix(c.m)); write(f, { v, b: pack(day.slice(-SHOW)) });
    return { ...c, p: day.at(-1).c, r: day.length > 1 ? +((day.at(-1).c / day.at(-2).c - 1) * 100).toFixed(2) : c.r, s: v.verdict };
  });
  const bad = got.filter(x => x.error); if (bad.length > got.length * 0.1) throw new Error(`시세를 못 받은 종목이 많음: ${bad.length}/${got.length} ${bad[0].error}`);
  // 한 줄: [코드, 이름, 시장, 마감 가격, 하루 변화 %, 판정(차트가 없으면 빈칸), 영어 이름]
  write(path.join(dir, 'list.json'), { at: last, made: now, regular: closes.size >= list.length * 0.8, light: code, rows: got.map(c => [c.k, c.n, c.m, c.p, c.r, c.s ?? '', ...(c.e ? [c.e] : [])]) });
  const live = new Set(got.filter(c => !c.none).map(c => fileOf(c.k))); if (limit === Infinity) for (const f of fs.readdirSync(path.join(dir, 'd'))) if (!live.has(f)) fs.unlinkSync(path.join(dir, 'd', f)); // 상장폐지됐거나 거래가 거의 없는 종목
  return { n: got.length, chart: live.size, day: ymd(last), code, bad: bad.map(x => `${x.k} ${x.error}`) };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) try {
  const [, , market, out, limit] = process.argv; if (!['kr', 'us'].includes(market) || !out) throw new Error('kr 또는 us, 그리고 폴더');
  console.log(`모든 종목(${market}):`, JSON.stringify(await run(market, out, Date.now(), limit ? +limit : Infinity)).slice(0, 700));
} catch (e) { console.error(`모든 종목 목록 실패: ${e.stack}`); process.exit(1); }
