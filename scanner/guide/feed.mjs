// 공개 시세만 받는다. 열쇠나 로그인이 필요 없다. 마감된 봉만 돌려준다.
import { DAY, H4 } from './judge.mjs';
const nap = ms => new Promise(r => setTimeout(r, ms));
export async function get(url) {
  for (let k = 0; ; k++) {
    try {
      const r = await fetch(url, { signal: AbortSignal.timeout(15000) });
      if (r.ok) return await r.json();
      if (r.status === 404 || r.status === 400) throw Object.assign(new Error(`${r.status}`), { stop: true });
      throw new Error(`응답 ${r.status}`);
    } catch (e) { if (e.stop || k >= 3) throw e; await nap(700 * 2 ** k); }
  }
}
const LEN = { day: DAY, h4: H4 };
export async function binance(symbol, tf, count, now = Date.now()) {
  let out = [], end = '';
  while (out.length < count) {
    const q = await get(`https://data-api.binance.vision/api/v3/klines?symbol=${symbol}&interval=${tf === 'day' ? '1d' : '4h'}&limit=${Math.min(1000, count + 1 - out.length)}${end}`);
    if (!q.length) break;
    out = [...q.map(k => ({ t: k[0], o: +k[1], h: +k[2], l: +k[3], c: +k[4], v: +k[5] })), ...out];
    if (q.length < 2) break; end = `&endTime=${q[0][0] - 1}`;
    if (out.length >= count) break;
  }
  return out.filter(x => x.t + LEN[tf] <= now).slice(-count);
}
let turn = Promise.resolve(); // 업비트는 초당 요청 수가 정해져 있어 0.13초 간격으로 하나씩 시작한다
const paced = f => { const p = turn.then(f); turn = turn.then(() => nap(130)); return p; };
export async function upbit(market, tf, count, now = Date.now()) {
  let out = [], to = '';
  while (out.length < count) {
    const q = await paced(() => get(`https://api.upbit.com/v1/candles/${tf === 'day' ? 'days' : 'minutes/240'}?market=${market}&count=200${to}`));
    out = [...q.map(k => ({ t: Date.parse(k.candle_date_time_utc + 'Z'), o: k.opening_price, h: k.high_price, l: k.low_price, c: k.trade_price, v: k.candle_acc_trade_volume })).reverse(), ...out];
    if (q.length < 200) break; to = `&to=${q.at(-1).candle_date_time_utc}Z`;
  }
  return out.filter(x => x.t + LEN[tf] <= now).slice(-count);
}
