// 네이버 일봉의 종가를 정규장(15:30) 마감 가격으로 바로잡는다. 까닭과 규칙은 ../krx_close.py와 같다.
export const SINCE = Date.UTC(2026, 8, 14);
const DAY = 864e5, KST = 9 * 36e5, BATCH = 20;
export const span = now => { const d = (now - SINCE) / DAY; return [['6mo', 150], ['1y', 330], ['2y', 700], ['5y', 1800]].find(x => d < x[1])?.[0] ?? '10y'; };

export async function closesOf(symbols, now = Date.now(), fetcher = fetch) {
  const groups = []; for (let i = 0; i < symbols.length; i += BATCH) groups.push(symbols.slice(i, i + BATCH));
  const out = new Map(), one = async g => {
    for (let n = 0; n < 3; n++) try {
      const r = await fetcher(`https://query1.finance.yahoo.com/v7/finance/spark?symbols=${encodeURIComponent(g.join(','))}&range=${span(now)}&interval=1d`, { headers: { 'User-Agent': 'Mozilla/5.0' }, signal: AbortSignal.timeout(30000) });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      for (const x of (await r.json()).spark.result ?? []) { const q = x.response[0], c = q.indicators?.quote?.[0]?.close ?? []; out.set(x.symbol, new Map((q.timestamp ?? []).map((t, i) => [Math.floor((t * 1000 + KST) / DAY) * DAY, c[i]]).filter(y => y[1] > 0))); }
      return;
    } catch { await new Promise(q => setTimeout(q, 2000 * (n + 1))); }
  };
  let i = 0; await Promise.all(Array.from({ length: 4 }, async () => { while (i < groups.length) await one(groups[i++]); }));
  return out;
}

export function fix(bars, closes) {
  if (!closes) return bars;
  const q = bars.filter(b => b.t >= SINCE && closes.get(b.t)).map(b => b.c / closes.get(b.t)).sort((a, b) => a - b);
  if (!q.length || Math.abs(q[q.length >> 1] - 1) > 0.02) return bars;
  return bars.map(b => { const c = b.t >= SINCE && closes.get(b.t); return c && b.c / c > 0.7 && b.c / c < 1.3 ? { ...b, h: Math.max(b.h, c), l: Math.min(b.l, c), c } : b; });
}
