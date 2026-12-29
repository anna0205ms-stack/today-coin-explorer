// 길라잡이 판정과 성적표 계산. 자료를 받거나 파일을 쓰지 않는다. 봉은 모두 마감 봉 {t(시작, ms),o,h,l,c,v}.
import { analyze, atr, reversalUp, swings, zones, RULES } from './engine.mjs';
import { centerState } from './center.mjs';
import { alignLevels } from './levels.mjs';

export const DAY = 864e5, H4 = 144e5;
export const SET = { days: 400, long: 1000, freshDay: 2, wait: 5, chase: 0.5, stopPad: 0.5, sellLine: 20, third: 3, lowNear: 0.5, lowBack: 3, lowLife: 250, trendLine: 50, afterDays: 10, fee: 0.002 };
export const RULE = 3; // 사고파는 규칙이 바뀌면 올린다. 성적표는 규칙마다 새로 시작한다.
export const BLOCK = ['CLEAR', 'TRIM', 'RISK', 'DOWN'];

// 마지막 봉까지 n일 평균값. back 은 며칠 전 기준인지.
export const lineOf = (day, n, back = 0) => { const a = day.slice(0, day.length - back).slice(-n); return a.length < n ? null : a.reduce((s, x) => s + x.c, 0) / n; };
// 신호등 코드: 비트코인이 50일 평균선 아래에서 마감했으면 박스 안이어도 새로 사지 않는다(DOWN).
export function gate(state, btcDay) { const m = lineOf(btcDay, SET.trendLine); return !BLOCK.includes(state.code) && m != null && btcDay.at(-1).c <= m ? 'DOWN' : state.code; }

// 비트코인 자리 → 신호등. 매수존에 왔을 때는 두 단계다: 도착하면 고르기만, 반전이 확인되면(turned) 나눠서 사기.
export function lightOf(state, turned = false, code = state.code) {
  const low = state.code === 'NORMAL' && state.boxes.some(b => b.pos <= RULES.buy);
  return {
    CLEAR: { color: 'red', title: '새로 사지 않기 (맨 위)', text: '비트코인이 박스 맨 위예요. 새로 사지 않아요. 가진 코인은 전고점에 닿으면 절반 이상 팔고, 나머지는 20일선 아래로 마감하면 팔아요.' },
    TRIM: { color: 'red', title: '새로 사지 않기 (위쪽)', text: '비트코인이 매도존에 왔어요. 새로 사지 않아요. 가진 코인은 전고점에 닿으면 절반 이상 팔고, 나머지는 20일선 아래로 마감하면 팔아요.' },
    RISK: { color: 'red', title: '새로 사지 않기', text: '비트코인 박스가 아래로 깨졌어요. 알트의 반등도 믿지 않고, 가진 코인은 20일선 아래로 마감하면 팔아요.' },
    DOWN: low ? { color: 'red', title: '살 코인만 고르는 때', text: '비트코인이 매수존에 왔지만 아직 50일선 아래예요. 고르기만 하고, 비트코인이 50일선 위로 마감하면 사기 시작해요.' }
      : { color: 'red', title: '새로 사지 않기', text: '비트코인이 50일선 아래예요. 지난 기록에서 이때 산 알트는 성적이 나빴어요. 50일선 위로 마감할 때까지 기다려요.' },
    BREAK: { color: 'yellow', title: '쫓아 사지 않기', text: '비트코인이 박스 위로 나갔어요. 내려왔을 때 그 가격을 지키는지 먼저 봐요.' },
    NONE: { color: 'yellow', title: '판단 보류', text: '비트코인에 뚜렷한 박스가 없어요. 새로 사는 것은 서두르지 않아요.' },
    NORMAL: turned ? { color: 'green', title: '나눠서 사는 때', text: '비트코인이 지지선에서 반전 캔들을 만들고 다음 봉이 확인했어요. 골라 둔 코인을 나눠서 사요. 박스 저점이 깨지면 멈춰요.' }
      : low ? { color: 'yellow', title: '살 코인만 고르는 때', text: '비트코인이 매수존에 왔어요. 아직 사지 않고 고르기만 해요. 반전 캔들이 나오고 다음 봉이 확인하면 나눠서 사요.' }
      : { color: 'green', title: '코인별로 보기', text: '비트코인이 매도존이 아니에요. 코인마다 자기 지지선에서 반전이 확인된 것만 봐요.' },
  }[code];
}

// 화면과 계산에 쓸 박스 하나를 고른다. 매도존에 닿은 박스가 먼저, 다음은 매수존, 다음은 큰 박스.
const pick = s => s.hot ?? s.boxes.find(b => b.pos <= RULES.buy) ?? s.boxes[0] ?? null;

// 코인 자기 지지선: 박스 저점(0~15%)과 예전에 크게 돌아선 가격대. 지지선은 늘 그 전날까지의 봉으로만 정한다.
// 닿은 뒤 5봉 안에 반전 캔들이 나오고 다음 봉이 그 고가 위에서 마감하면 확인. memo 는 같은 날의 지지선을 다시 계산하지 않으려는 것.
export function supportOf(b, price, memo = new Map()) {
  const n = b.length - 1; if (n < 120) return null;
  const a = atr(b), piv = swings(b, a, 3);
  const known = i => { // i번째 봉이 시작되기 전에 알 수 있던 지지선
    const key = b[i].t; if (memo.has(key)) return memo.get(key);
    const out = centerState(analyze(b.slice(Math.max(0, i - SET.days), i))).boxes.filter(x => x.pos > RULES.buy)
      .map(x => ({ kind: '박스 저점', bottom: x.bottom, top: x.bottom + RULES.buy * (x.top - x.bottom) }));
    out.push(...zones(b, { a, piv, upto: i - 1 }).below.map(z => ({ kind: '예전 지지대', bottom: z.bottom, top: z.top })));
    memo.set(key, out); return out;
  };
  let act = null, hit = null;
  for (let i = Math.max(100, n - 12); i <= n; i++) {
    const x = b[i];
    if (act && (x.c < act.bottom || i - act.i > SET.wait)) act = null;
    if (!act) { const z = known(i).find(q => x.l <= q.top); if (z && x.c >= z.bottom) act = { ...z, i }; }
    if (act && i - 1 >= act.i && x.c > b[i - 1].h && reversalUp(b, i - 1)) { hit = { ...act, i, t: x.t, entry: x.c, stop: act.bottom - SET.stopPad * a[i] }; act = null; }
  }
  const live = hit && n - hit.i <= SET.freshDay && price > hit.stop && price <= hit.entry + SET.chase * (hit.entry - hit.stop) ? hit : null;
  const z = zones(b, { a, piv }), near = [...z.inside, ...z.below].find(q => q.bottom <= price);
  const wait = !live && act && price >= act.bottom && price <= act.top + a[n] ? act : null;
  const now = live ?? wait ?? (near ? { kind: '예전 지지대', bottom: near.bottom, top: near.top } : null);
  return { atr: a[n], live, wait, now: now && { kind: now.kind, bottom: now.bottom, top: now.top } };
}

// 같은 저점에 몇 번째 왔는지 센다. 처음 생긴 저점이 1번째이고, 하루 평균 움직임의 3배 넘게 반등했다가 다시 오면 하나 늘어난다.
// 저점보다 0.5배 넘게 아래로 마감하면 깨진 것으로 보고 지운다. 며칠 붙어 있는 것은 한 번이다.
export function lowsOf(b) {
  const a = atr(b, 20); let act = [];
  for (let i = 30; i < b.length; i++) {
    const x = b[i];
    act = act.filter(z => {
      if (x.c < z.p - SET.lowNear * z.a) return false;
      if (z.now) { if (x.h >= z.p + SET.lowBack * z.a && i > z.i) z.now = false; }
      else if (x.l <= z.p + SET.lowNear * z.a) { if (i - z.from > SET.lowLife) return false; z.n++; z.now = true; z.i = i; }
      return true;
    });
    const q = i - 5; if (q < 25 || act.some(z => Math.abs(b[q].l - z.p) < z.a)) continue;
    if (b.slice(q - 5, i + 1).every(k => k.l >= b[q].l)) act.push({ p: b[q].l, a: a[q], n: 1, from: q, i: q, t: b[q].t, now: Math.max(...b.slice(q, i + 1).map(k => k.h)) < b[q].l + SET.lowBack * a[q] });
  }
  return act.filter(z => z.now || b.length - 1 - z.from <= SET.lowLife);
}

// 카드에 쓸 저점 하나. 사는 자리(area)에 걸친 저점이 먼저, 없으면 지금 가격 바로 아래 저점. n 은 지금(또는 다음에 왔을 때) 몇 번째인지.
export function lowOf(day, price, area) {
  const live = lowsOf(day).filter(z => price >= z.p - SET.lowNear * z.a).map(z => { const come = !z.now && price <= z.p + SET.lowNear * z.a; return { ...z, now: z.now || come, n: z.now ? z.n : z.n + 1 }; });
  const at = area ? live.filter(z => z.p >= area.bottom - z.a && z.p <= area.top + z.a) : [], best = a => [...a].sort((x, y) => y.now - x.now || y.p - x.p)[0], z = best(at) ?? best(live);
  return z ? { price: z.p, n: z.n, now: z.now, near: price <= z.p + z.a, stop: at.includes(z) && z.n >= SET.third } : null;
}

// 절반 이상 팔 전고점. 살아 있는 박스면 그 위 끝, 아니면 지금 가격보다 위에 있는 가장 최근의 큰 고점. 없으면 null.
export function highOf(day, price, box) {
  if (box && !box.ended && !box.ref && box.top > price) return box.top;
  return swings(day, atr(day), 3).filter(x => x.type === 'high' && x.price > price).at(-1)?.price ?? (box?.top > price ? box.top : null);
}

// 자리 판정 위에 파는 규칙을 얹는다. 위쪽에 닿았다고 팔지 않고, 20일 평균선 아래로 마감했을 때 판다.
export function judge(day, h4, btcCode, sup = null) {
  const v = place(day, h4, btcCode, sup), n = SET.sellLine, m = lineOf(day, n); if (v.verdict === 'none' && !v.box || m == null) return alignLevels(v);
  const area = v.sup ?? (v.box && !v.box.ended ? { bottom: v.box.bottom, top: v.buy } : null), low = lowOf(day, v.price, area), out = { ...v, line: m, low, half: highOf(day, v.price, v.box) };
  if (low?.now && low.stop && (v.verdict === 'buy' || v.verdict === 'wait')) return alignLevels({ ...out, verdict: v.verdict === 'buy' ? 'third' : 'skip', why: `같은 저점에 ${low.n}번째 왔어요. ${SET.third}번째부터는 깨지기 쉬워서 ${v.verdict === 'buy' ? '반전 캔들이 나왔어도 ' : ''}새로 사지 않아요` });
  if (v.verdict === 'buy' || v.verdict === 'held') return alignLevels(out);
  const c = day.at(-1).c, m1 = lineOf(day, n, 1), m2 = lineOf(day, n, 2);
  const broke = c < m && v.price < m && m2 != null && (day.at(-2).c >= m1 || day.at(-3).c >= m2);
  return alignLevels(broke ? { ...out, verdict: 'sell', why: '20일선 아래로 마감했어요. 가진 것은 파는 자리예요' } : out);
}

function place(day, h4, btcCode, sup) {
  if (day.length < 60 || !h4.length) return { verdict: 'none', why: '상장한 지 얼마 안 돼 봉이 부족해요', price: h4.at(-1)?.c ?? day.at(-1)?.c ?? null };
  const price = h4.at(-1).c, r = analyze(day), s = centerState(r, price), box = pick(s), base = { price, trend: s.trend, code: s.code, ...(sup?.now ? { sup: sup.now } : {}) };
  // 매도존이 아니면 자기 지지선의 신호를 먼저 본다. 박스가 끝났거나 없어도 예전 지지대에서는 살 수 있다.
  const own = shape => {
    if (sup?.live) {
      const k = sup.live, v = { ...shape, buy: k.top, bad: k.stop, signal: { tf: '일봉', t: k.t, entry: k.entry, stop: k.stop, kind: k.kind } };
      return BLOCK.includes(btcCode) ? { ...v, verdict: 'held', why: '살 자리 모양은 나왔지만, 비트코인 신호등이 빨간불이라 보류해요' }
        : { ...v, verdict: 'buy', why: `${k.kind}에서 반전 캔들이 나오고 다음 봉이 확인했어요` };
    }
    if (sup?.wait) return { ...shape, buy: sup.wait.top, bad: sup.wait.bottom - SET.stopPad * sup.atr, verdict: 'wait', why: `${sup.wait.kind}에 왔어요. 반전 캔들과 다음 봉 확인을 기다려요` };
    return null;
  };
  if (!box) {
    const old = (s.code === 'BREAK' ? s.over : s.under).at(-1);
    if (s.code === 'NONE') { // 확인된 박스가 없으면 최근 60일의 저점과 고점을 참고로만 보여준다. 신호는 내지 않는다.
      const w = [...day.slice(-60), h4.at(-1)], bottom = Math.min(...w.map(x => x.l)), top = Math.max(...w.map(x => x.h)), span = top - bottom;
      const ref = { ...base, box: { kind: '최근 60일', bottom, top, ref: true }, pos: (price - bottom) / span, buy: bottom + span * RULES.buy, sell: bottom + span * RULES.sell };
      return own(ref) ?? { ...ref, verdict: 'none', why: '확인된 박스가 아직 없어요. 최근 60일의 저점과 고점을 참고로만 보여줘요' };
    }
    const back = price >= old.bottom && price <= old.top;
    const gone = { ...base, box: { kind: old.kind, bottom: old.bottom, top: old.top, ended: true } };
    return own(gone) ?? { ...gone, verdict: s.code === 'BREAK' ? 'break' : 'risk',
      why: back ? (s.code === 'BREAK' ? '박스 위로 나갔다가 다시 안으로 내려왔어요. 가짜 돌파일 수 있어 새 박스를 기다려요' : '박스 아래로 깨졌다가 다시 안으로 올라왔어요. 새 박스가 만들어지는지 기다려요')
        : s.code === 'BREAK' ? '박스 위로 나갔어요. 쫓아 사지 않고, 내려와서 예전 고점을 지키는지 봐요' : '박스 아래로 깨졌어요. 반등해도 예전 저점 위로 돌아오기 전에는 안 사요' };
  }
  const span = box.top - box.bottom, buy = box.bottom + span * RULES.buy, bad = box.bottom - SET.stopPad * r.atr;
  const out = { ...base, box: { kind: box.kind, bottom: box.bottom, top: box.top }, pos: box.pos, buy, sell: box.sell, bad };
  if (s.hot) return { ...out, verdict: 'hot', deep: box.pos >= RULES.deepSell, why: `${box.pos >= RULES.deepSell ? '박스 맨 위예요' : '매도존에 왔어요'}. 새로 사지 않아요. 전고점에 닿으면 절반 이상 팔고, 나머지는 20일선 아래로 마감할 때 팔아요` };
  const mine = own(out); if (mine) return mine;
  if (box.pos <= RULES.buy) return { ...out, verdict: 'wait', why: '매수존에 내려왔어요. 반전 캔들이 나올 때까지 기다려요' };
  return { ...out, verdict: 'mid', why: '박스 중간이에요. 매수존까지 내려오기를 기다려요' };
}

// 성적표 기록 하나를 만든다. 같은 코인의 같은 신호는 앞 기록이 끝나야 다시 적는다.
export function record(rows, key, x, before, t) {
  const kind = { buy: 'buy', held: 'held', third: 'third', sell: 'sell' }[x.verdict];
  if (!kind || before === x.verdict || rows.some(r => r.key === key && r.kind === kind && (!r.done || r.done.t > t))) return null;
  const row = { key, kind, t, px: x.price, trend: x.trend, ...(kind === 'sell' ? {} : { stop: x.bad }), done: null };
  rows.push(row); return row;
}

// 신호가 난 시각부터 새로 시작한 4시간봉만으로 결과를 매긴다. 틀린 가격에 닿으면 바로, 20일선 위로 올라갔다가
// 그 아래로 마감하면 다음 봉 시작 가격에 판 것으로 센다. day 는 마감한 일봉.
export function settle(row, h4, day = []) {
  const after = h4.filter(x => x.t >= row.t);
  if (row.kind === 'sell') {
    const x = after.find(k => k.t + H4 >= row.t + SET.afterDays * DAY); if (!x) return row;
    return { ...row, done: { t: x.t + H4, ret: x.c / row.px - 1, how: `${SET.afterDays}일 뒤` } };
  }
  let up = false, out = Infinity;
  for (let i = Math.max(SET.sellLine - 1, day.findIndex(x => x.t + 2 * DAY > row.t)); i < day.length && out === Infinity; i++) {
    const end = day[i].t + DAY; if (end <= row.t - DAY) continue;
    if (day[i].c >= lineOf(day.slice(i - SET.sellLine + 1, i + 1), SET.sellLine)) up = true; else if (up && end > row.t) out = end;
  }
  for (const x of after) {
    if (x.t >= out) return { ...row, done: { t: x.t, ret: x.o / row.px - 1 - SET.fee, how: '20일선 아래 마감' } };
    const end = (px, how) => ({ ...row, done: { t: x.t + H4, ret: px / row.px - 1 - SET.fee, how } });
    if (x.l <= row.stop) return end(Math.min(x.o, row.stop), '틀린 가격 닿음');
  }
  return row;
}

const avg = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : null;
export function score(rows) {
  const by = k => rows.filter(r => r.kind === k), one = k => {
    const a = by(k), d = a.filter(r => r.done), v = d.map(r => r.done.ret), good = v.filter(x => k === 'sell' ? x < 0 : x > 0).length;
    return { total: a.length, done: d.length, good, avg: avg(v), best: v.length ? Math.max(...v) : null, worst: v.length ? Math.min(...v) : null };
  };
  return { buy: one('buy'), held: one('held'), third: one('third'), sell: one('sell') };
}
