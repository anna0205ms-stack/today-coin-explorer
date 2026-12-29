// 판단 알림의 합류 조건. 자료를 받거나 파일을 쓰지 않는다.
// 핵심은 지지선·저항선, 추세선, 캔들, RSI 네 가지다. 거래량·20·50일선·시장 신호등은 보조 거름망이다.
import { analyze, atr, rsi, divergences, candle, reversalUp, reversalDown, swings } from './engine.mjs';
import { BLOCK, SET, lineOf, lowOf } from './judge.mjs';
import { alignLevels } from './levels.mjs';

export const CORE = ['level', 'trendline', 'candle', 'rsi'];
export const ENTRY = ['box_rebound', 'rsi_retest'];
export const FILTER = ['regime', 'rr', 'low', 'slide'];
export const SECONDARY = ['ma', 'volume'];
export const HARD = [...CORE, ...ENTRY, ...FILTER];
export const EXTRA = SECONDARY;
export const NAMES = {
  level: '지지선·저항선',
  trendline: '추세선',
  candle: '캔들',
  rsi: 'RSI',
  box_rebound: '박스 하단 이탈 뒤 반등 확인',
  rsi_retest: '일봉 과매도 저점 재확인 후 회복 반전 봉 진입',
  regime: '시장 신호등',
  rr: '손익비 1:1',
  low: '3번째 저점 아님',
  slide: '미끄러지면 매수 금지',
  ma: '20·50일선',
  volume: '거래량',
};
export const KIND = Object.fromEntries([
  ...CORE.map(k => [k, 'core']),
  ...ENTRY.map(k => [k, 'entry']),
  ...FILTER.map(k => [k, 'filter']),
  ...SECONDARY.map(k => [k, 'secondary']),
]);
export const RULE_TEXT = {
  level: '박스 상단·하단과 예전 지지·저항 자리를 봐요. 매수 알림은 지지 자리에서만 나요.',
  trendline: '확정된 저점·고점을 이은 상승·하락 추세선을 보고, 선을 지키거나 깨고 다시 시험하는지를 봐요.',
  candle: '지지 자리에서 반전 캔들이 나오고 다음 봉이 그 고가 위에서 마감해야 해요. 이게 알림의 기본 방아쇠예요.',
  rsi: '일봉 RSI가 과매도·과매수인지, 가격과 RSI가 반대로 가는 다이버전스가 있는지 봐요.',
  box_rebound: '가격이 박스 하단 아래로 마감한 뒤에는, 이탈 다음 첫 마감 봉이 망치형·긴 아래꼬리·상승 장악형처럼 아래 가격을 거부하고 종가가 박스 하단 근처나 위로 돌아온 뒤에만 매수점을 봐요. 그다음 봉이 그 고가 위에서 마감해야 확인이에요.',
  rsi_retest: '일봉에서 RSI가 과매도인 저점이 나온 뒤, 가격이 그 저점을 다시 시험하고(같거나 더 높은 저점, 가능하면 RSI는 더 높은 저점), 회복 반전 봉이 마감하면 진입 후보예요. 다음 봉 확인과 미끄러짐 매수 금지는 그대로 적용해요.',
  slide: '연속 하락 마감, 긴 음봉, 저가 근처 마감처럼 아직 미끄러지는 중이면 등급과 상관없이 매수 금지예요.',
  regime: '보조 거름망. 비트코인·지수 신호등이 새로 사는 것을 막으면 알림을 내지 않아요.',
  ma: '보조 수정. 20일선·50일선과의 자리는 등급에만 반영해요.',
  volume: '보조 수정. 거래량은 등급에만 반영해요.',
};

export const sma = (bars, n, back = 0) => {
  const a = bars.slice(0, bars.length - back).slice(-n);
  return a.length < n ? null : a.reduce((s, x) => s + x.c, 0) / n;
};

export function gradeOf(flags) {
  const core = CORE.filter(k => flags[k]).length;
  const extra = SECONDARY.filter(k => flags[k]).length;
  if (core >= 4 && extra >= 1) return 'A';
  if (core >= 3) return 'B';
  return 'C';
}

export function responseOf(grade, lowN, edge, rules = []) {
  if (edge === false) {
    if (rules.includes('rsi_retest')) return '과매도 저점 재확인 자리는 나왔지만, 이 등급은 과거 성적이 없어 관찰만';
    if (lowN === 2) return '2번째 저점 반전은 확인됐지만, 이 등급은 과거 성적이 없어 관찰만';
    return '조건은 모였지만 이 등급은 과거 성적이 없어 관찰만';
  }
  if (rules.includes('rsi_retest') && rules.includes('box_rebound')) return '박스 하단 반등과 과매도 저점 재확인이 겹침, 계획한 금액만 진입 검토';
  if (rules.includes('rsi_retest')) return grade === 'A' ? '과매도 저점 재확인 뒤 회복 반전, 계획한 금액만 진입 검토' : '과매도 저점 재확인 뒤 회복 반전, 절반만 진입 검토';
  if (grade === 'A') return lowN === 2 ? '2번째 저점 반전 확인, 계획한 금액만 진입 검토' : '여러 조건이 겹친 자리, 계획한 금액만 진입 검토';
  if (grade === 'B') return lowN === 2 ? '2번째 저점 반전 확인, 절반만 진입 검토' : '반전은 확인됐지만 보조 조건이 덜함, 절반만 진입 검토';
  return '필수 조건만 맞음, 관찰만 하고 서두르지 않기';
}

export function sizeRule(riskPct = 1) {
  return `전체 돈의 ${riskPct}%를 잃도록, 살 금액 = 잃을 돈 ÷ ((살 가격 − 틀린 가격) ÷ 살 가격). 가진 돈보다 많이 사지 않음`;
}

export function positionSize(capital, riskPct, entry, stop) {
  if (!(capital > 0) || !(riskPct > 0) || !(entry > 0) || !(stop > 0) || stop >= entry) return 0;
  const lose = capital * riskPct / 100;
  return Math.min(lose / ((entry - stop) / entry), capital);
}

function boxPos(v) {
  if (v?.pos != null && v.box && !v.box.ended && !v.box.ref) return v.pos;
  if (v?.box && !v.box.ended && v.box.top > v.box.bottom && v.price != null) return (v.price - v.box.bottom) / (v.box.top - v.box.bottom);
  return null;
}

function nearSupport(v) {
  const pos = boxPos(v);
  if (pos != null && pos <= 0.35) return true;
  const sup = v?.sup;
  if (!sup || sup.hide || v.price == null) return false;
  return v.price >= sup.bottom && v.price <= sup.top + Math.max((sup.top - sup.bottom) * 0.5, Math.abs(v.price) * 0.01);
}

function lineAt(p, q, i) {
  if (!p || !q || q.i === p.i) return null;
  return p.price + (q.price - p.price) * (i - p.i) / (q.i - p.i);
}

export function trendlineOf(day) {
  if (!day?.length || day.length < 30) return { ok: false, rising: null, falling: null, why: '봉이 부족해요' };
  const a = atr(day), sw = swings(day, a), n = day.length - 1, px = day[n].c, pad = a[n] || px * 0.01;
  const lows = sw.filter(x => x.type === 'low').slice(-3), highs = sw.filter(x => x.type === 'high').slice(-3);
  const rising = lows.length >= 2 && lows.at(-1).price > lows.at(-2).price ? { a: lows.at(-2), b: lows.at(-1) } : null;
  const falling = highs.length >= 2 && highs.at(-1).price < highs.at(-2).price ? { a: highs.at(-2), b: highs.at(-1) } : null;
  const riseNow = rising ? lineAt(rising.a, rising.b, n) : null;
  const fallNow = falling ? lineAt(falling.a, falling.b, n) : null;
  const holdRise = riseNow != null && px >= riseNow - pad && day[n].l <= riseNow + pad * 1.5;
  const brokeFall = fallNow != null && px > fallNow && day.slice(-6).some(x => x.c > fallNow);
  const retestFall = fallNow != null && brokeFall && day[n].l <= fallNow + pad && px >= fallNow - pad * 0.3;
  const ok = !!(holdRise || retestFall || (riseNow != null && px >= riseNow - pad * 0.2));
  return { ok, rising: riseNow, falling: fallNow, holdRise, brokeFall, retestFall, why: ok ? '추세선을 지키거나 다시 시험하는 자리예요' : '추세선 지지·재시험이 아직 아니에요' };
}

function bullDiv(day) {
  if (day.length < 60) return false;
  const a = atr(day), sw = analyze(day).swings, rs = rsi(day);
  return divergences(day, sw, a, rs).some(d => d.dir === '상승' && d.state !== '실패' && d.to.i >= day.length - 18);
}

export function rsiState(day) {
  if (!day?.length || day.length < 20) return { ok: false, value: null, oversold: false, overbought: false, div: false };
  const rs = rsi(day), value = rs.at(-1);
  const recent = rs.slice(-12).filter(x => x != null);
  const oversold = recent.some(x => x <= 30);
  const overbought = value != null && value >= 70;
  const div = bullDiv(day);
  const recovering = oversold && value != null && value > 30 && value < 70;
  return { ok: !overbought && (oversold || div || recovering), value, oversold, overbought, div, recovering };
}

function volumeOk(day) {
  if (day.length < 21) return false;
  const last = day.at(-1).v ?? 0, prev = day.at(-2)?.v ?? 0;
  const avg = day.slice(-21, -1).reduce((s, x) => s + (x.v ?? 0), 0) / 20;
  if (!(avg > 0)) return false;
  return last >= avg || prev >= avg;
}

function maOk(day) {
  const c = day.at(-1)?.c, m20 = sma(day, 20), m50 = sma(day, 50), m20prev = sma(day, 20, 3);
  if (c == null || m20 == null) return false;
  if (c >= m20) return true;
  if (m50 != null && m20 >= m50) return true;
  return m20prev != null && m20 > m20prev;
}

export function firstTarget(v) {
  const price = v?.price;
  const cands = [v?.half, v?.sell, v?.box && !v.box.ended ? v.box.top : null].filter(x => x != null && price != null && x > price);
  return cands.length ? Math.min(...cands) : null;
}

export function rewardRisk(entry, stop, target) {
  if (!(entry > 0) || !(stop > 0) || !(target > 0) || stop >= entry || target <= entry) return null;
  return (target - entry) / (entry - stop);
}

const rangeOf = b => (b.h - b.l) || 1e-12;
const lowerWick = b => (Math.min(b.o, b.c) - b.l) / rangeOf(b);
const closePos = b => (b.c - b.l) / rangeOf(b);
const bodyFrac = b => Math.abs(b.c - b.o) / rangeOf(b);

export function isReboundShape(day, i, boxLow) {
  if (i < 1 || i >= day.length || boxLow == null) return false;
  const x = day[i], k = candle(day, i);
  const nearOrAbove = x.c >= boxLow * 0.995;
  const hammer = lowerWick(x) >= 0.5 && closePos(x) >= 0.55;
  const engulf = k.tags.some(t => /양봉장악형|양봉관통형/.test(t));
  const reject = lowerWick(x) >= 0.35 && x.c > x.o && closePos(x) >= 0.5;
  return nearOrAbove && (hammer || engulf || reject || x.c >= boxLow);
}

export function isSliding(day, i = day.length - 1) {
  if (i < 1) return false;
  const x = day[i], y = day[i - 1], z = day[i - 2];
  const lowerCloses = x.c < y.c && (!z || y.c < z.c);
  const longBear = x.c < x.o && bodyFrac(x) >= 0.55;
  const closeNearLow = closePos(x) <= 0.28;
  const noReject = lowerWick(x) < 0.25;
  return (lowerCloses && (longBear || closeNearLow || noReject)) || (longBear && closeNearLow && noReject);
}

function boxLowOf(v) {
  if (v?.box?.bottom != null) return v.box.bottom;
  if (v?.sup?.bottom != null) return v.sup.bottom;
  return null;
}

export function candleAtLevel(day, v) {
  if (!day?.length || day.length < 3) return { ok: false, at: null };
  const n = day.length - 1, level = v?.sup?.bottom ?? v?.box?.bottom ?? null;
  const pad = (atr(day)[n] || Math.abs(day[n].c) * 0.01) * 1.2;
  for (const i of [n - 1, n - 2]) {
    if (i < 1) continue;
    if (!reversalUp(day, i)) continue;
    if (!(day[i + 1].c > day[i].h)) continue;
    const atLevel = level == null || day[i].l <= level + pad || nearSupport(v);
    if (atLevel) return { ok: true, at: i, confirm: i + 1 };
  }
  if ((v?.verdict === 'buy' || v?.signal) && nearSupport(v)) return { ok: true, at: n - 1, confirm: n };
  return { ok: false, at: null };
}

export function breakdownGate(day, v, { enabled = true } = {}) {
  if (!enabled) return { ok: true, state: 'off', forbid: false, label: null, why: null, needed: false };
  const boxLow = boxLowOf(v);
  if (boxLow == null || !day?.length) return { ok: true, state: 'none', forbid: false, label: null, why: null, needed: false };

  let breakAt = -1;
  for (let i = day.length - 1; i >= 1; i--) {
    if (day[i].c < boxLow && day[i - 1].c >= boxLow) { breakAt = i; break; }
  }
  if (breakAt < 0 && day.at(-1).c < boxLow) {
    let i = day.length - 1;
    while (i > 0 && day[i - 1].c < boxLow) i--;
    breakAt = i;
  }
  if (breakAt < 0) return { ok: true, state: 'none', forbid: false, label: null, why: null, needed: false };

  const last = day.length - 1;
  if (last > breakAt && isSliding(day, last)) {
    return { ok: false, state: 'sliding', forbid: true, label: '매수 금지', why: '박스 하단 아래로 미끄러지는 중이라 매수 금지예요', needed: true };
  }

  const first = breakAt + 1;
  if (first > last) return { ok: false, state: 'wait', forbid: false, label: null, why: '박스 하단 이탈 다음 봉을 기다려요', needed: true };
  if (!isReboundShape(day, first, boxLow)) {
    const sliding = isSliding(day, first) || isSliding(day, last);
    return { ok: false, state: sliding ? 'sliding' : 'no_rebound', forbid: sliding, label: sliding ? '매수 금지' : null, why: sliding ? '박스 하단 아래로 미끄러지는 중이라 매수 금지예요' : '이탈 다음 첫 봉이 반등 모양이 아니라 매수점을 보지 않아요', needed: true };
  }
  if (first + 1 > last) return { ok: false, state: 'need_confirm', forbid: false, label: null, why: '반등 봉은 나왔지만 다음 봉 확인을 기다려요', needed: true };
  if (!(day[first + 1].c > day[first].h)) {
    return { ok: false, state: 'need_confirm', forbid: false, label: null, why: '반등 다음 봉이 고가 위에서 마감하지 않아 아직 확인 전이에요', needed: true };
  }
  return { ok: true, state: 'rebound_confirmed', forbid: false, label: null, why: '박스 하단 이탈 뒤 반등 봉과 다음 봉 확인이 났어요', needed: true };
}

// 일봉 과매도 저점 → 같거나 더 높은 저점 재시험 → 회복 반전 봉 → 다음 봉 확인.
export function rsiRetestRule(day) {
  if (!day?.length || day.length < 30) return { ok: false, state: 'none', forbid: false };
  const rs = rsi(day), n = day.length - 1;
  let lowI = -1;
  for (let i = n - 2; i >= 16; i--) {
    if (rs[i] == null || rs[i] > 30) continue;
    const window = day.slice(Math.max(0, i - 3), Math.min(n, i + 3) + 1);
    if (day[i].l <= Math.min(...window.map(x => x.l)) + 1e-12) { lowI = i; break; }
  }
  if (lowI < 0) return { ok: false, state: 'none', forbid: false };
  let retest = -1;
  for (let i = lowI + 2; i <= n - 1; i++) {
    if (day[i].l >= day[lowI].l * 0.995 && day[i].l <= day[lowI].l * 1.025) { retest = i; break; }
  }
  if (retest < 0) return { ok: false, state: 'wait_retest', forbid: false, lowI };
  if (isSliding(day, n)) return { ok: false, state: 'sliding', forbid: true, lowI, retest };
  let rec = -1;
  for (let i = retest; i < n; i++) if (reversalUp(day, i)) rec = i;
  if (rec < 0) for (let i = retest; i < n; i++) {
    const x = day[i], r = (x.h - x.l) || 1e-12;
    if (x.c > x.o && (Math.min(x.o, x.c) - x.l) / r >= 0.45 && (x.c - x.l) / r >= 0.55) rec = i;
  }
  if (rec < 0) return { ok: false, state: 'wait_candle', forbid: false, lowI, retest };
  if (!(day[rec + 1]?.c > day[rec].h)) return { ok: false, state: 'need_confirm', forbid: false, lowI, retest, rec };
  const rsiHL = rs[retest] != null && rs[lowI] != null && rs[retest] > rs[lowI];
  return { ok: true, state: 'confirmed', forbid: false, lowI, retest, rec, rsiHL, div: rsiHL };
}

function nearResist(v) {
  const pos = boxPos(v);
  if (pos != null && pos >= 0.7) return true;
  const box = v?.box;
  if (box && !box.ended && v.price != null && box.top != null) return v.price >= box.top * 0.985;
  return false;
}

function pushingUp(day, i = day.length - 1) {
  if (i < 1) return false;
  const x = day[i], y = day[i - 1], z = day[i - 2];
  const higher = x.c > y.c && (!z || y.c > z.c);
  const longBull = x.c > x.o && bodyFrac(x) >= 0.55;
  const closeNearHigh = closePos(x) >= 0.72;
  return higher && (longBull || closeNearHigh);
}

function packCheck(side, items, show) {
  return { side, show, n: items.filter(x => x.ok).length, of: 6, items };
}

// 바닥 반전 준비. 과매도일 때만 화면에 아이콘을 보여 준다.
export function oversoldChecklist(day, v) {
  const aligned = alignLevels(v || {});
  const rs = day?.length ? rsiState(day) : { oversold: false };
  const retest = day?.length ? rsiRetestRule(day) : { ok: false };
  const candle = day?.length ? candleAtLevel(day, aligned) : { ok: false };
  const items = [
    { id: 'rsi', name: 'RSI 과매도', ok: !!rs.oversold },
    { id: 'level', name: '지지·박스 하단', ok: nearSupport(aligned) },
    { id: 'retest', name: '저점 재확인', ok: retest.retest != null || !!retest.ok },
    { id: 'candle', name: '반전 캔들 마감', ok: !!candle.ok || retest.rec != null },
    { id: 'confirm', name: '다음 봉 확인', ok: !!candle.ok || !!retest.ok },
    { id: 'slide', name: '미끄러지지 않음', ok: !(day?.length && isSliding(day)) },
  ];
  return packCheck('oversold', items, !!rs.oversold);
}

// 천장 반전 준비. 익절·추격 금지·매도존 경고용이며 공매도 신호가 아니다.
export function overboughtChecklist(day, v) {
  const aligned = alignLevels(v || {});
  const rs = day?.length >= 20 ? rsi(day) : [];
  const value = rs.at(-1);
  const recent = rs.slice(-12).filter(x => x != null);
  const overbought = recent.some(x => x >= 70) || (value != null && value >= 70);
  let highI = -1, retest = false, div = false;
  if (day?.length >= 20) {
    const n = day.length - 1;
    for (let i = n - 2; i >= 16; i--) {
      if (rs[i] == null || rs[i] < 70) continue;
      const window = day.slice(Math.max(0, i - 3), Math.min(n, i + 3) + 1);
      if (day[i].h >= Math.max(...window.map(x => x.h)) - 1e-12) { highI = i; break; }
    }
    if (highI >= 0) {
      for (let i = highI + 2; i <= n; i++) {
        if (day[i].h <= day[highI].h * 1.005 && day[i].h >= day[highI].h * 0.975) {
          retest = true;
          if (rs[i] != null && rs[highI] != null && rs[i] < rs[highI]) div = true;
        }
      }
    }
  }
  let bear = false, confirm = false;
  if (day?.length >= 3) {
    for (const i of [day.length - 2, day.length - 3]) {
      if (i < 1 || !reversalDown(day, i)) continue;
      bear = true;
      if (day[i + 1] && day[i + 1].c < day[i].l) confirm = true;
    }
  }
  const items = [
    { id: 'rsi', name: 'RSI 과매수', ok: !!overbought },
    { id: 'level', name: '저항·박스 상단', ok: nearResist(aligned) },
    { id: 'retest', name: '고점 재확인', ok: retest || div },
    { id: 'candle', name: '하락 반전 캔들 마감', ok: bear },
    { id: 'confirm', name: '다음 봉 확인', ok: confirm },
    { id: 'push', name: '더 밀고 올라가지 않음', ok: !(day?.length && pushingUp(day)) },
  ];
  return packCheck('overbought', items, !!overbought);
}

export function evaluate(day, v, regimeCode, { riskPct = 1, edgeByGrade = null, breakdownGateOn = true, lite = false } = {}) {
  const aligned = alignLevels(v || {});
  const price = aligned.price;
  const stop = aligned.bad;
  const target = firstTarget(aligned);
  const rr = rewardRisk(price, stop, target);
  const low = aligned.low ?? (day?.length ? lowOf(day, price, aligned.sup ?? (aligned.box && !aligned.box.ended ? { bottom: aligned.box.bottom, top: aligned.buy ?? aligned.box.bottom } : null)) : null);
  const lowN = low?.n ?? 1;
  const gate = breakdownGate(day, aligned, { enabled: breakdownGateOn });
  const retest = day?.length ? rsiRetestRule(day) : { ok: false, state: 'none', forbid: false };
  const trend = day?.length ? trendlineOf(day) : { ok: false };
  const rsiNow = day?.length ? rsiState(day) : { ok: false };
  const candle = day?.length ? candleAtLevel(day, aligned) : { ok: false };
  const sliding = !!(gate.forbid || retest.forbid || (day?.length && isSliding(day) && (gate.needed || retest.state !== 'none')));
  const levelOk = nearSupport(aligned) || gate.state === 'rebound_confirmed' || retest.ok;
  const candleOk = candle.ok || gate.state === 'rebound_confirmed' || retest.ok;
  const passed = {
    level: levelOk,
    trendline: !!trend.ok,
    candle: candleOk,
    rsi: !!rsiNow.ok || !!retest.ok,
    box_rebound: gate.needed ? gate.state === 'rebound_confirmed' : true,
    rsi_retest: retest.ok,
    regime: !BLOCK.includes(regimeCode),
    rr: rr != null && rr >= 1,
    low: !(low?.stop) && lowN < SET.third,
    slide: !sliding,
    ma: day?.length ? maOk(day) : false,
    volume: day?.length ? volumeOk(day) : false,
  };
  const coreN = CORE.filter(k => passed[k]).length;
  const entryOk = gate.needed ? passed.box_rebound : (passed.candle && passed.level) || passed.rsi_retest;
  const fire = !sliding && passed.regime && passed.rr && passed.low && passed.candle && passed.level && coreN >= 3 && entryOk && passed.box_rebound;
  const grade = fire ? gradeOf(passed) : null;
  const edge = grade && edgeByGrade ? edgeByGrade[grade] : null;
  const rules = [];
  if (gate.state === 'rebound_confirmed') rules.push('box_rebound');
  if (retest.ok) rules.push('rsi_retest');
  if (!rules.length && fire) rules.push('level_candle');
  const entryLow = aligned.sup?.bottom ?? aligned.buy ?? (stop != null && price != null ? Math.min(price, aligned.buy ?? price) : price);
  const entryHigh = price;
  const checklist = Object.keys(NAMES).map(id => ({ id, name: NAMES[id], kind: KIND[id], ok: !!passed[id] }));
  return {
    fire,
    grade,
    score: Object.values(passed).filter(Boolean).length,
    coreN,
    passed: Object.keys(NAMES).filter(k => passed[k]),
    failed: Object.keys(NAMES).filter(k => !passed[k]),
    flags: passed,
    names: NAMES,
    kind: KIND,
    checklist,
    rules,
    price,
    stop,
    target,
    rr,
    lowN,
    entry: price,
    entryZone: entryLow != null && entryHigh != null ? [Math.min(entryLow, entryHigh), Math.max(entryLow, entryHigh)] : null,
    response: sliding ? '아직 미끄러지는 중이라 매수 금지' : grade ? responseOf(grade, lowN, edge, rules) : null,
    sizeRule: sizeRule(riskPct),
    ma20: day?.length ? sma(day, 20) : aligned.line ?? null,
    ma50: day?.length ? sma(day, 50) : lineOf(day || [], 50),
    pos: boxPos(aligned),
    box: aligned.box ?? null,
    forbid: sliding,
    forbidLabel: sliding ? '매수 금지' : null,
    breakdown: gate,
    retest,
    trend,
    rsi: rsiNow,
    oversold: lite ? null : oversoldChecklist(day, aligned),
    overbought: lite ? null : overboughtChecklist(day, aligned),
  };
}

export function stableId(site, symbol, timeframe, signalT) {
  const t = typeof signalT === 'number' ? signalT : Date.parse(signalT) || 0;
  return `${site}:${symbol}:${timeframe}:${t}`;
}
