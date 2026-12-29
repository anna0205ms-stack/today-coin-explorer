#!/usr/bin/env node
// 거래소에 상장된 모든 코인을 관심종목에서 찾고 볼 수 있게, 이름과 지금 판정을 적는다. 스캔 후보에 없는 코인도 들어간다.
// node scanner/guide/coins.mjs up  → outputs/coins/list.json 과 일봉 파일 d/<코드>.json
// node scanner/guide/coins.mjs bn  → outputs/binance/coins/list.json (일봉은 화면이 바이낸스에서 바로 받는다)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { analyze } from './engine.mjs';
import { centerState } from './center.mjs';
import { DAY, H4, SET, gate, lightOf } from './judge.mjs';
import { get, binance, upbit } from './feed.mjs';
import { look, pool, MAJOR } from './guide.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url)), OUT = path.resolve(HERE, '../../outputs');
const read = (f, d) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch { return d; } };
const write = (f, x) => { fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f + '.tmp', JSON.stringify(x)); fs.renameSync(f + '.tmp', f); };

export const pack = day => day.map(x => [x.t / DAY, x.o, x.h, x.l, x.c]);
export const unpack = rows => rows.map(([d, o, h, l, c]) => ({ t: d * DAY, o, h, l, c }));
// 저장해 둔 일봉 뒤에 새 일봉을 잇는다. 사이가 비었거나 겹치는 날의 종가가 다르면(액면 변경 등) null 을 주어 처음부터 다시 받게 한다.
export function join(old, fresh, long = SET.long) {
  if (!old.length || !fresh.length) return null;
  const at = new Map(old.map(x => [x.t, x])), same = fresh.filter(x => at.has(x.t));
  if (!same.length || same.some(x => Math.abs(at.get(x.t).c / x.c - 1) > 1e-6)) return null;
  return [...old.filter(x => x.t < fresh[0].t), ...fresh].slice(-long);
}
export const slim = v => JSON.parse(JSON.stringify(v, (k, x) => typeof x === 'number' && k !== 't' ? +x.toPrecision(8) : x));

async function upbitDay(key, file, now) {
  const old = unpack(read(file, [])), fresh = await upbit(key, 'day', 199, now), day = (fresh.length < 199 ? fresh : join(old, fresh)) ?? await upbit(key, 'day', SET.long, now);
  const next = JSON.stringify(pack(day)); if (next !== JSON.stringify(read(file, null))) write(file, JSON.parse(next));
  return day;
}

export async function run(ex, now = Date.now()) {
  const up = ex === 'up', dir = path.join(OUT, up ? 'coins' : 'binance/coins');
  if (up) { fs.mkdirSync(dir, { recursive: true }); for (const f of ['my.mjs', 'picture.mjs', 'levels.mjs']) fs.copyFileSync(path.join(HERE, f), path.join(dir, f)); }
  const [bd, bh] = await Promise.all([binance('BTCUSDT', 'day', SET.long, now), binance('BTCUSDT', 'h4', 2, now)]);
  if (bd.length < 60 || !bh.length || now - (bh.at(-1).t + H4) > 2 * H4) throw new Error('비트코인 시세가 최신이 아님');
  const state = centerState(analyze(bd.slice(-SET.days)), bh.at(-1).c), code = gate(state, bd);
  let list;
  if (up) list = (await get('https://api.upbit.com/v1/market/all?is_details=true')).filter(x => x.market.startsWith('KRW-')).map(x => ({ k: x.market, n: x.korean_name, e: x.english_name, ...(x.market_event?.warning ? { w: 1 } : {}) }));
  else {
    const won = new Map(read(path.join(OUT, 'coins/list.json'), { coins: [] }).coins.map(c => [c.k.slice(4), c]));
    list = (await get('https://data-api.binance.vision/api/v3/exchangeInfo?permissions=SPOT&symbolStatus=TRADING')).symbols.filter(s => s.quoteAsset === 'USDT' && s.status === 'TRADING')
      .map(s => ({ k: s.symbol, n: MAJOR[s.baseAsset] ?? won.get(s.baseAsset)?.n ?? s.baseAsset, e: won.get(s.baseAsset)?.e ?? '' }));
  }
  if (list.length < 100) throw new Error(`상장 목록이 너무 짧음: ${list.length}`);
  const got = await pool(list, 8, async c => {
    const [day, h4] = await Promise.all([up ? upbitDay(c.k, path.join(dir, 'd', `${c.k}.json`), now) : binance(c.k, 'day', SET.long, now), (up ? upbit : binance)(c.k, 'h4', 2, now)]);
    return { ...c, v: slim(look(day, h4, code)) }; // 거래가 드문 코인은 마지막 4시간봉이 오래됐을 수 있다
  });
  const bad = got.filter(x => x.error); if (bad.length > got.length * 0.2) throw new Error(`시세를 못 받은 코인이 많음: ${bad.length}/${got.length} ${bad[0].error}`);
  write(path.join(dir, 'list.json'), { at: bh.at(-1).t + H4, code, light: lightOf(state, false, code).title, coins: got.map(({ error, ...c }) => c) });
  if (up) for (const f of fs.readdirSync(path.join(dir, 'd'))) if (!list.some(c => `${c.k}.json` === f)) fs.unlinkSync(path.join(dir, 'd', f)); // 상장폐지된 코인
  return { n: got.length, bad: bad.map(x => `${x.k} ${x.error}`) };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) try {
  const ex = process.argv[2]; if (!['up', 'bn'].includes(ex)) throw new Error('up 또는 bn');
  const r = await run(ex); console.log(`모든 코인(${ex}): ${r.n}개, 못 받은 것 ${r.bad.length}개 ${r.bad.slice(0, 5).join(', ')}`);
} catch (e) { console.error(`모든 코인 목록 실패: ${e.stack}`); process.exit(1); }
