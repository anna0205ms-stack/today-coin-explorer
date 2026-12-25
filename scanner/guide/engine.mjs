// 박스권, 추세, 변곡점 캔들 판정. 마감된 봉만 넣는다. 외부 패키지 없음.
export const RULES = { atr: 14, swing: 1.5, buy: 0.15, deepBuy: 0.05, sell: 0.7, deepSell: 0.9, minHeightAtr: 3, maxHeightAtr: 12, maxWidth: 0.6, extend: 3, minBars: 15, lookback: 150, maxExit: 15 };
const mean = a => a.reduce((x, y) => x + y, 0) / (a.length || 1);

export function atr(b, n = RULES.atr) {
  const out = []; let prev = null; const tr = [];
  b.forEach((x, i) => {
    const t = i ? Math.max(x.h - x.l, Math.abs(x.h - b[i - 1].c), Math.abs(x.l - b[i - 1].c)) : x.h - x.l;
    tr.push(t);
    prev = i < n ? mean(tr) : (prev * (n - 1) + t) / n;
    out.push(prev);
  });
  return out;
}

// 반대 방향으로 ATR 1.5배 움직여야 고점/저점으로 확정한다. confirmed = 확정된 봉 번호.
export function swings(b, a = atr(b), mult = RULES.swing) {
  const out = []; if (b.length < 3) return out;
  let dir = 0, hi = 0, lo = 0;
  for (let i = 1; i < b.length; i++) {
    const need = mult * a[i];
    if (dir >= 0 && b[i].h > b[hi].h) hi = i;
    if (dir <= 0 && b[i].l < b[lo].l) lo = i;
    if (dir >= 0 && hi < i && b[hi].h - b[i].c >= need) {
      out.push({ type: 'high', i: hi, price: b[hi].h, confirmed: i }); dir = -1; lo = i;
      for (let k = hi + 1; k <= i; k++) if (b[k].l < b[lo].l) lo = k;
    } else if (dir <= 0 && lo < i && b[i].c - b[lo].l >= need) {
      out.push({ type: 'low', i: lo, price: b[lo].l, confirmed: i }); dir = 1; hi = i;
      for (let k = lo + 1; k <= i; k++) if (b[k].h > b[hi].h) hi = k;
    }
  }
  return out;
}

export function findBox(b, sw, a) {
  const n = b.length, from = Math.max(0, n - RULES.lookback);
  const p = sw.filter(s => s.i >= from); let best = null;
  for (let s = 0; s < p.length - 2; s++) {
    const w = p.slice(s), hs = w.filter(x => x.type === 'high'), ls = w.filter(x => x.type === 'low');
    for (const H of hs) for (const L of ls) {
      const top = H.price, bottom = L.price, span = top - bottom;
      if (span < RULES.minHeightAtr * a[n - 1]) continue;
      const ht = hs.filter(x => x.price <= top && x.price >= top - RULES.buy * span);
      const lt = ls.filter(x => x.price >= bottom && x.price <= bottom + RULES.buy * span);
      if (ht.length + lt.length < 3 || !ht.length || !lt.length) continue;
      const t = [...ht, ...lt].sort((x, y) => x.i - y.i);
      if (t[0] !== w[0] || span > RULES.maxWidth * bottom || span > RULES.maxHeightAtr * mean(a.slice(t[0].i, t.at(-1).i + 1))) continue;
      // 위아래를 번갈아 오가야 박스다. 위에서만 놀다 아래로 떨어진 것은 하락이지 박스가 아니다.
      const turns = t.filter((x, k) => k && x.type !== t[k - 1].type).length;
      if (turns < 2) continue;
      let end = n - 1; const side = b[end].c > top ? 1 : b[end].c < bottom ? -1 : 0;
      if (side) while (end > 0 && (side > 0 ? b[end].c > top : b[end].c < bottom)) end--;
      const exit = side ? { side: side > 0 ? 'up' : 'down', i: end + 1, bars: n - 1 - end } : null;
      if (exit?.bars > RULES.maxExit) continue;
      if (exit && t.at(-1).i >= exit.i) continue;
      const start = t[0].i, len = end - start + 1;
      if (len < RULES.minBars) continue;
      let outC = 0, outW = 0;
      for (let i = start; i <= end; i++) {
        if (b[i].c > top || b[i].c < bottom) outC++;
        else if (b[i].h > top || b[i].l < bottom) outW++;
      }
      if (outC / len > 0.05) continue;
      const sure = ht.length >= 2 && lt.length >= 2 && turns >= 3;
      const score = Math.min(t.length, 6) + (sure ? 2 : 0) + Math.min(len, 90) / 30 - (outC / len) * 20 - outW * 0.2 - Math.max(0, end - t.at(-1).i - 30) / 15;
      if (!best || score > best.score) best = { top, bottom, start, end, bars: len, topTouches: ht.length, bottomTouches: lt.length, wickOut: outW, status: sure ? '확정' : '후보', exit, score };
    }
  }
  return best;
}

export function zoneOf(price, box) {
  const pos = (price - box.bottom) / (box.top - box.bottom);
  const name = pos < 0 ? '하단 이탈' : pos <= RULES.deepBuy ? '진한 매수존' : pos <= RULES.buy ? '매수존' : pos < RULES.sell ? '중간 (기다림)' : pos < RULES.deepSell ? '매도존' : pos <= 1 ? '진한 매도존' : '상단 돌파';
  return { pos, name };
}

// 봉을 하나씩 지나가며 판정한다. 그 시점에 확정된 고점/저점만 쓴다.
export function trendOf(b, sw, a) {
  let trend = '없음', cand = null, last = null, since = null; const known = [];
  let q = 0;
  for (let i = 0; i < b.length; i++) {
    let fresh = false;
    while (q < sw.length && sw[q].confirmed <= i) { known.push(sw[q++]); fresh = true; }
    const H = known.filter(x => x.type === 'high').slice(-2), L = known.filter(x => x.type === 'low').slice(-2);
    if (H.length < 2 || L.length < 2) continue;
    const c = b[i].c, eq = 0.25 * a[i];
    const up = H[1].price > H[0].price + eq && L[1].price > L[0].price + eq;
    const down = H[1].price < H[0].price - eq && L[1].price < L[0].price - eq;
    const set = t => { last = { from: trend, to: t, i }; trend = t; since = i; cand = null; };
    if (trend === '없음') { if (up) set('상승'); else if (down) set('하락'); continue; }
    const s = trend === '하락' ? 1 : -1, level = (s > 0 ? H : L)[1], guard = (s > 0 ? L : H)[1];
    if (!cand && s * (c - level.price) > 0) cand = { to: s > 0 ? '상승' : '하락', level: level.price, guard: guard.price, i, state: s > 0 ? '종가 돌파' : '종가 이탈' };
    else if (cand) {
      if (s * (c - cand.guard) < 0) { cand = null; continue; }
      const back = s * (c - cand.level) < 0;
      cand.state = back ? '실패 중 (다시 안으로 들어옴)' : cand.state.startsWith('실패') ? '다시 넘어섬' : cand.state;
      if (s * (c - cand.level) >= RULES.extend * a[i]) { const lv = cand.level; set(cand.to); last.level = lv; last.how = '되돌림 없이 크게 뻗음'; continue; }
      const test = known.findLast(x => x.type === (s > 0 ? 'low' : 'high') && x.i > cand.i);
      if (test && s * (test.price - cand.guard) > eq && !back) { const lv = cand.level; set(cand.to); last.level = lv; last.how = '되돌림에서 지켜짐'; continue; }
    }
    if (fresh && (s > 0 ? up : down)) set(s > 0 ? '상승' : '하락');
  }
  const H = known.filter(x => x.type === 'high').slice(-2), L = known.filter(x => x.type === 'low').slice(-2);
  const cmp = (p, up, dn) => p.length < 2 ? '자료 부족' : Math.abs(p[1].price - p[0].price) <= 0.25 * a.at(-1) ? '비슷함' : p[1].price > p[0].price ? up : dn;
  return { trend, since, candidate: cand, lastChange: last, highs: H, lows: L, highNote: cmp(H, '높아짐', '낮아짐'), lowNote: cmp(L, '높아짐', '낮아짐') };
}

export function candle(b, i) {
  const x = b[i], y = b[i - 1], r = x.h - x.l || 1e-12, body = Math.abs(x.c - x.o);
  const up = x.c > x.o, tags = []; let force = 0;
  const base = b.slice(Math.max(0, i - 20), i), avgBody = mean(base.map(k => Math.abs(k.c - k.o))), avgV = mean(base.map(k => k.v ?? 0));
  const lw = (Math.min(x.o, x.c) - x.l) / r, uw = (x.h - Math.max(x.o, x.c)) / r;
  let recover = null;
  if (y) {
    const yb = Math.abs(y.c - y.o), yup = y.c > y.o;
    if (yb > avgBody * 0.3 && up !== yup && body > 0) {
      recover = Math.abs(x.c - y.c) / yb * ((up ? x.c > y.c : x.c < y.c) ? 1 : -1);
      const s = up ? 1 : -1, tol = yb * 0.1, name = up ? '양봉' : '음봉';
      if (recover >= 1 && s * (y.c - x.o) >= -tol) { tags.push(`${name}장악형`); force += 2 * s; }
      else if (recover >= 1) { tags.push(`${name}이 앞 몸통을 전부 덮음 (시가 차이로 장악형은 아님)`); force += s; }
      else if (recover >= 0.5) { tags.push(`${name}관통형 (앞 몸통 ${Math.floor(Math.min(recover, 1) * 100)}% 덮음)`); force += s; }
      else if (recover > 0) tags.push(`앞 몸통 절반도 못 덮음 (${Math.floor(recover * 100)}%)`);
    }
  }
  if (body <= r * 0.2) tags.push('몸통이 작은 팽이/도지');
  if (avgBody && body >= avgBody * 1.8) { tags.push(up ? '장대양봉' : '장대음봉'); force += up ? 1 : -1; }
  if (lw >= 0.5) { tags.push('긴 아래꼬리 (아래에서 받아냄)'); force += 1; }
  if (uw >= 0.5) { tags.push('긴 윗꼬리 (위에서 팔림)'); force -= 1; }
  if (y && x.l > y.l && x.h > y.h) tags.push('고점과 저점 모두 높임');
  if (y && x.l < y.l && x.h < y.h) tags.push('고점과 저점 모두 낮춤');
  const vPrev = y?.v ? x.v / y.v : null, vAvg = avgV ? x.v / avgV : null;
  const weak = force !== 0 && vPrev != null && vPrev < 0.5;
  if (weak) tags.push('거래량이 앞 봉의 절반도 안 돼 힘이 약함');
  return { i, tags, force, side: force > 0 ? '매수세' : force < 0 ? '매도세' : '중립', weak, recover, vPrev, vAvg };
}

// 전고점을 새로 넘고도 고점에서 5봉 안에 종가가 그 전고점 아래로 돌아온 경우. 최근 고점부터 연속 횟수를 센다.
export function failedHighs(b, sw) {
  const H = sw.filter(x => x.type === 'high'); let n = 0;
  for (let k = H.length - 1; k > 0; k--) {
    if (H[k].price <= H[k - 1].price || !b.slice(H[k].i, H[k].i + 6).some(x => x.c < H[k - 1].price)) break;
    n++;
  }
  return n;
}

// 와일더 방식 RSI(14). 트레이딩뷰 기본값과 같은 계산이다.
export function rsi(b, n = 14) {
  let g = 0, l = 0; const out = [null];
  for (let i = 1; i < b.length; i++) {
    const d = b[i].c - b[i - 1].c, u = Math.max(d, 0), v = Math.max(-d, 0);
    if (i <= n) { g += u / n; l += v / n; } else { g = (g * (n - 1) + u) / n; l = (l * (n - 1) + v) / n; }
    out.push(i < n ? null : g + l === 0 ? 50 : 100 * g / (g + l));
  }
  return out;
}

// 같은 종류의 이웃한 고점 둘, 저점 둘에서 가격과 RSI의 방향을 비교한다. 일반형은 힘 약화, 히든형은 추세 지속 신호다.
export function divergences(b, sw, a, rs = rsi(b)) {
  const n = b.length - 1, out = [], piv = [...sw], z = sw.at(-1);
  if (z && z.i < n) { // 아직 확정되지 않은 지금의 고점/저점
    const type = z.type === 'high' ? 'low' : 'high'; let e = z.i + 1;
    for (let i = e; i <= n; i++) if (type === 'high' ? b[i].h > b[e].h : b[i].l < b[e].l) e = i;
    piv.push({ type, i: e, price: type === 'high' ? b[e].h : b[e].l, confirmed: null });
  }
  for (const type of ['high', 'low']) {
    const p = piv.filter(x => x.type === type), s = type === 'high' ? 1 : -1;
    const at = x => { const v = rs.slice(Math.max(0, x.i - 1), Math.min(x.confirmed ?? n, x.i + 1) + 1).filter(k => k != null); return v.length ? s * Math.max(...v.map(k => s * k)) : null; };
    for (let k = 1; k < p.length; k++) {
      const [x, y] = [p[k - 1], p[k]], r1 = at(x), r2 = at(y), gap = y.i - x.i;
      if (r1 == null || r2 == null || gap < 5 || gap > 60) continue;
      const dp = s * (y.price - x.price), dr = s * (r2 - r1), eq = 0.25 * a[y.i];
      const kind = dp > eq && dr < -2 ? '일반' : dp < -eq && dr > 2 ? '히든' : null;
      if (!kind) continue;
      const mid = b.slice(x.i, y.i + 1), neck = type === 'high' ? Math.min(...mid.map(k => k.l)) : Math.max(...mid.map(k => k.h));
      let state = y.confirmed == null ? '형성 중' : '후보', end = null;
      if (y.confirmed != null) for (let i = y.i + 1; i <= n; i++) {
        if (s * (b[i].c - y.price) > 0) { state = '실패'; end = i; break; }
        if (s * (b[i].c - neck) < 0) { state = '확인'; end = i; break; }
      }
      out.push({ dir: type === 'high' ? '하락' : '상승', kind, type, from: x, to: y, r1, r2, neck, state, end, extreme: type === 'high' ? r1 >= 70 : r1 <= 30 });
    }
  }
  return out.sort((x, y) => x.to.i - y.to.i);
}

// 새 가격대(앞 60봉의 최저 또는 최고를 갱신)에서 첫 반등이나 첫 눌림으로 생기는 초기 박스.
// stage 2 첫 반등 진행, 3 초기 박스, 4 재시험 지킴. end 는 끝난 이유. 확정된 고점/저점만 쓴다.
export function earlyBox(b, sw, look = 60) {
  const n = b.length - 1;
  const isNew = (i, type, p) => i >= look && b.slice(i - look, i).every(x => type === 'low' ? x.l > p : x.h < p);
  let k = sw.length - 1; while (k >= 0 && !isNew(sw[k].i, sw[k].type, sw[k].price)) k--;
  const z = sw.at(-1); let entering = null;
  if (z) {
    const type = z.type === 'high' ? 'low' : 'high'; let e = z.i + 1;
    for (let i = e; i <= n; i++) if (type === 'low' ? b[i].l < b[e].l : b[i].h > b[e].h) e = i;
    if (e <= n) { const p = type === 'low' ? b[e].l : b[e].h; if (isNew(e, type, p)) entering = { type, i: e, price: p, t: b[e].t }; }
  }
  if (k < 0 || n - sw[k].i > look) return { box: null, entering };
  const E = sw[k], s = E.type === 'low' ? 1 : -1, H = sw[k + 1], T = sw[k + 2];
  const after = b.slice(E.i + 1), far = H ? H.price : s > 0 ? Math.max(...after.map(x => x.h)) : Math.min(...after.map(x => x.l));
  const span = Math.abs(far - E.price); let stage = H ? 3 : 2, end = null, endAt = null;
  if (T && s * (T.price - E.price) >= 0 && s * (T.price - E.price) <= 0.35 * span) stage = 4;
  for (let i = E.i + 1; i <= n && !end; i++) {
    if (s * (b[i].c - E.price) < 0) { end = s > 0 ? '하단 깨짐' : '상단 넘음'; endAt = i; }
    else if (H && i > H.i && s * (b[i].c - H.price) > 0) { end = s > 0 ? '상단 돌파' : '하단 이탈'; endAt = i; }
  }
  return { entering, box: { side: E.type, stage, end, endAt, start: E.i, t: b[E.i].t, top: Math.max(far, E.price), bottom: Math.min(far, E.price) } };
}

// 과거에 크게 돌아선 고점과 저점(3 ATR 이상)이 모인 가격대. 길게 받은 일봉으로 구한다.
// upto 봉까지 확정된 것만 쓰고, 최근 old 봉에 생긴 것은 뺀다. 그래야 "예전 지지대"가 된다.
export function zones(b, { a = atr(b), piv = swings(b, a, 3), upto = b.length - 1, old = 30, single = 5 } = {}) {
  const c = b[upto].c, half = Math.min(0.025, Math.max(0.01, a[upto] / c / 2));
  const p = piv.map((x, k) => ({ ...x, move: piv[k + 1] ? Math.abs(piv[k + 1].price - x.price) / a[x.i] : 3 }))
    .filter(x => x.confirmed <= upto && x.i <= upto - old).map(x => ({ ...x, move: Math.min(x.move, 10) }));
  const cand = p.map(m => {
    const g = p.filter(x => Math.abs(x.price / m.price - 1) <= half);
    const lows = g.filter(x => x.type === 'low').length, highs = g.length - lows;
    return { g, lows, highs, score: g.reduce((s, x) => s + 0.5 + x.move / 10, 0) + (lows && highs ? 1 : 0) };
  }).filter(z => z.g.length >= 2 || z.g[0].move >= single).sort((x, y) => y.score - x.score);
  const out = [];
  for (const z of cand) {
    let lo = Math.min(...z.g.map(x => x.price)), hi = Math.max(...z.g.map(x => x.price)); const mid = (lo + hi) / 2;
    lo = Math.min(lo, mid * (1 - half / 2)); hi = Math.max(hi, mid * (1 + half / 2));
    if (out.some(o => lo <= o.top * (1 + half / 2) && hi >= o.bottom * (1 - half / 2))) continue;
    out.push({ bottom: lo, top: hi, touches: z.g.length, lows: z.lows, highs: z.highs, score: +z.score.toFixed(1), last: Math.max(...z.g.map(x => x.i)), dates: z.g.map(x => b[x.i].t).sort((x, y) => x - y) });
  }
  return { below: out.filter(z => z.top < c).sort((x, y) => y.top - x.top), inside: out.filter(z => z.bottom <= c && z.top >= c), above: out.filter(z => z.bottom > c).sort((x, y) => x.bottom - y.bottom) };
}

// 지지대에서 나온 상승 반전 캔들. 장악형, 관통형, 긴 아래꼬리 가운데 하나이고 매수세여야 한다.
export function reversalUp(b, i) {
  const k = candle(b, i);
  return k.force > 0 && !k.weak && k.tags.some(t => /양봉장악형|양봉관통형|긴 아래꼬리/.test(t)) ? k : null;
}

// 저항대에서 나온 하락 반전 캔들. reversalUp의 반대다.
export function reversalDown(b, i) {
  const k = candle(b, i);
  return k.force < 0 && !k.weak && k.tags.some(t => /음봉장악형|음봉관통형|긴 윗꼬리/.test(t)) ? k : null;
}

// 마감된 일봉으로 "아직 안 내려온 예전 지지대"를 찾는다. fresh는 최근 60일 저가보다 아래에 있어 미리 기다릴 수 있는 곳이다.
// up은 위쪽 저항대다. 최근 60일 최저점이 나온 뒤로 아직 다시 올라가 보지 않은 곳만 가까운 순서로 담는다. reach는 그 뒤로 올라온 최고가.
export function waitZones(d, price = d.at(-1).c) {
  const a = atr(d), z = zones(d, { a }), all = [...z.below, ...z.inside, ...z.above].map(({ last, ...q }) => q).sort((x, y) => y.top - x.top);
  const low = Math.min(...d.slice(-60).map(x => x.l));
  const w60 = d.slice(-60), at = w60.map(x => x.l).lastIndexOf(low), reach = Math.max(price, ...w60.slice(at + 1).map(x => x.h));
  return { price, low, reach, up: all.filter(q => q.bottom > reach).reverse(), dATR: a.at(-1), fresh: all.filter(q => q.top < low), used: all.filter(q => q.top >= low && q.top < price), above: all.filter(q => q.bottom > price).at(-1) ?? null };
}

// 지지대에서 기다리는 단계. 1 접근, 2 도착, 3 반전 캔들, 4 다음 봉 확인. 끝: 깨짐(일봉 마감, 또는 하단에서 일봉 ATR 절반 넘게 이탈), 떠남.
// 깨진 뒤 이틀은 stage 0으로 기억해 같은 자리를 다시 알리지 않고 더 아래 지지대만 본다.
// w = { fresh, dATR, price, live: {l}|null, frames: { 이름: [{t, h, l, c, rev}] }, daily: [{t, h, l, c}] }, 봉은 모두 마감 봉, t는 봉이 끝난 시각.
export function waitStep(act, w, now = Date.now()) {
  const say = [];
  if (!act?.stage) {
    if (act && now > act.t + 2 * 864e5) act = null;
    const z = w.fresh.find(q => (!act || q.top < act.bottom) && w.price <= q.top + w.dATR && w.price >= q.bottom);
    if (!z) return { act, say };
    act = { bottom: z.bottom, top: z.top, touches: z.touches, dates: z.dates, since: now, stage: 1, hit: null, sig: null, seen: {} };
    say.push('접근');
  } else act = { ...act, seen: { ...act.seen } };
  const broke = w.daily.find(x => x.t > act.since && x.c < act.bottom);
  if (broke || w.price < act.bottom - w.dATR / 2) return { act: { stage: 0, bottom: act.bottom, t: now }, say: ['깨짐'], was: act };
  if (act.stage === 1) {
    const t = Object.values(w.frames).flat().filter(x => x.t > act.since && x.l <= act.top).map(x => x.t);
    if (w.price <= act.top || (w.live && w.live.l <= act.top && w.live.t >= act.since) || t.length) { act.stage = 2; act.hit = t.length ? Math.min(...t) : now; say[0] === '접근' ? say.splice(0, 1, '도착') : say.push('도착'); }
    else if (w.price > act.top + 2 * w.dATR) return { act: null, say: [] };
  }
  if (act.stage >= 2) for (const [tf, b] of Object.entries(w.frames)) for (let i = 0; i < b.length; i++) {
    const x = b[i]; if (x.t < act.hit || x.t <= (act.seen[tf] ?? 0)) continue;
    act.seen[tf] = x.t;
    if (act.sig?.tf === tf && act.stage === 3) {
      const ok = x.c > act.sig.high; say.push(ok ? '확인' : '확인 실패');
      if (ok) { act.stage = 4; act.sig = { ...act.sig, ok: x.t }; } else { act.stage = 2; act.sig = null; }
    }
    if (act.stage === 2 && x.rev && x.l <= act.top + Math.abs(act.top) * 0.01 && x.c >= act.bottom) { act.stage = 3; act.sig = { tf, t: x.t, tags: x.rev, high: x.h, low: x.l, close: x.c }; say.push('반전 캔들'); }
  }
  if (act.stage >= 2 && w.price > act.top + 3 * w.dATR) return { act: null, say, was: act };
  return { act, say };
}

// 저항대에서 기다리는 단계. 가격의 위아래를 뒤집어 waitStep을 그대로 쓴다. 깨짐 대신 돌파라고 한다.
const neg = x => x == null ? x : -x;
const flip = a => a && { ...a, bottom: neg(a.top), top: neg(a.bottom), ...(a.sig ? { sig: { ...a.sig, high: neg(a.sig.low), low: neg(a.sig.high), close: neg(a.sig.close) } } : {}) };
export function resistStep(act, w, now = Date.now()) {
  const bar = x => ({ t: x.t, h: -x.l, l: -x.h, c: -x.c, rev: x.revDown ?? null });
  const s = waitStep(flip(act), { fresh: w.up.map(flip), dATR: w.dATR, price: -w.price, live: w.live && { t: w.live.t, l: -w.live.h }, daily: w.daily.map(bar), frames: Object.fromEntries(Object.entries(w.frames).map(([k, b]) => [k, b.map(bar)])) }, now);
  return { act: flip(s.act), say: s.say.map(x => x === '깨짐' ? '돌파' : x), ...(s.was ? { was: flip(s.was) } : {}) };
}

export function analyze(b) {
  if (b.length < 60) throw new Error(`마감 봉이 ${b.length}개뿐입니다. 60개 이상 필요합니다.`);
  const a = atr(b), sw = swings(b, a), n = b.length - 1, x = b[n], A = a[n];
  const box = findBox(b, sw, a), trend = trendOf(b, sw, a), zone = box && zoneOf(x.c, box);
  const levels = [];
  if (box) levels.push({ name: '박스 상단 전고점', price: box.top, kind: 'top' }, { name: '박스 하단 전저점', price: box.bottom, kind: 'bottom' });
  if (trend.highs.at(-1)) levels.push({ name: '최근 전고점', price: trend.highs.at(-1).price, kind: 'top' });
  if (trend.lows.at(-1)) levels.push({ name: '최근 전저점', price: trend.lows.at(-1).price, kind: 'bottom' });
  const near = i => levels.filter(l => b[i].h >= l.price - 0.5 * A && b[i].l <= l.price + 0.5 * A);
  const recent = [n - 2, n - 1, n].map(i => {
    const k = candle(b, i); k.at = near(i).map(l => l.name);
    if (box && !k.at.length) { const z = zoneOf(b[i].c, box).name; if (z.includes('매')) k.at = [z]; }
    if (i < n && k.force) k.next = k.force > 0 ? (b[i + 1].c > b[i].h ? '다음 봉이 고가 위에서 마감, 확인됨' : b[i + 1].c < b[i].l ? '다음 봉이 저가 아래 마감, 실패' : '다음 봉 확인 안 됨') : (b[i + 1].c < b[i].l ? '다음 봉이 저가 아래 마감, 확인됨' : b[i + 1].c > b[i].h ? '다음 봉이 고가 위에서 마감, 실패' : '다음 봉 확인 안 됨');
    return k;
  });
  const turns = sw.slice(-6).map(s => ({ ...s, candles: [s.i, s.i + 1].filter(i => i > 0 && i <= n).map(i => candle(b, i)) }));
  let test = null; const ph = trend.highs.at(-1)?.price, pl = trend.lows.at(-1)?.price;
  if (ph && x.h > ph && x.c <= ph) test = `꼬리만 전고점(${ph})을 넘고 종가는 아래. 돌파로 보지 않음`;
  if (pl && x.l < pl && x.c >= pl) test = `꼬리만 전저점(${pl})을 깨고 종가는 위. 이탈로 보지 않음`;
  return { bars: b.length, last: x, atr: A, swings: sw, box, zone, trend, recent, turns, wickTest: test, failedHighs: failedHighs(b, sw), rsi: rsi(b), div: divergences(b, sw, a), early: earlyBox(b, sw) };
}
