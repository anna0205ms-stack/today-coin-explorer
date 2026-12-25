#!/usr/bin/env node
// 시장의 중심 지표(비트코인, 나스닥, 코스피와 코스닥)가 박스 어디에 있는지 보고, 개별 종목을 어떻게 다룰지 정한다.
// 사용: node center.mjs --market coin|us|kr [--main 파일.json[,파일.json]] [--side 파일.json] [--json]
// coin 은 비트코인을 바이낸스에서 스스로 받는다. 나머지는 일봉 파일({"bars":[{t,o,h,l,c,v}]})을 준다.
import { analyze, RULES } from './engine.mjs';

const f = x => x >= 1000 ? Math.round(x).toLocaleString('en-US') : String(+x.toPrecision(5));
const spot = (bottom, top, c) => (c - bottom) / (top - bottom);

// 확정·후보 박스(큰 박스)와 초기 박스(작은 박스)를 따로 본다. 끝난 박스는 쓰지 않는다.
export function centerState(r, price = r.last.c) {
  const boxes = [], over = [], under = [];
  const put = (kind, bottom, top) => {
    const pos = spot(bottom, top, price), b = { kind, bottom, top, pos, sell: bottom + (top - bottom) * RULES.sell };
    (pos > 1 ? over : pos < 0 ? under : boxes).push(b);
  };
  if (r.box) r.box.exit ? (r.box.exit.side === 'up' ? over : under).push({ kind: r.box.status, bottom: r.box.bottom, top: r.box.top }) : put(r.box.status, r.box.bottom, r.box.top);
  const e = r.early?.box;
  if (e && e.stage >= 3) {
    if (!e.end) put('초기', e.bottom, e.top);
    else if (/상단/.test(e.end)) over.push({ kind: '초기', bottom: e.bottom, top: e.top });
    else under.push({ kind: '초기', bottom: e.bottom, top: e.top });
  }
  const hot = boxes.filter(b => b.pos >= RULES.sell).sort((x, y) => y.pos - x.pos)[0] ?? null;
  const code = hot ? (hot.pos >= RULES.deepSell ? 'CLEAR' : 'TRIM') : boxes.length ? 'NORMAL' : over.length ? 'BREAK' : under.length ? 'RISK' : 'NONE';
  return { code, hot, boxes, over, under, trend: r.trend.trend, price };
}

export const ACTION = {
  CLEAR: ['정리', '중심 지표가 박스 맨 위. 개별 종목이 오르고 있어도 새로 사지 않고 대부분 정리한다'],
  TRIM: ['나눠서 정리 시작', '중심 지표가 매도존. 개별 종목이 오르고 있어도 새로 사지 않고 보유분을 나눠서 줄인다'],
  NORMAL: ['개별 종목 규칙대로', '중심 지표가 매도존이 아님. 개별 종목의 자리와 타점을 본다'],
  BREAK: ['돌파 확인', '중심 지표가 박스 위로 나감. 되돌림에서 그 가격을 지키는지 보기 전에는 쫓아 사지 않는다'],
  RISK: ['위험, 새로 사지 않기', '중심 지표가 박스 아래로 깨짐. 개별 종목의 반등도 믿지 않는다'],
  NONE: ['판단 보류', '중심 지표에 뚜렷한 박스가 없음. 추세와 위 저항대를 본다'],
};
const RANK = ['CLEAR', 'TRIM', 'RISK', 'BREAK', 'NONE', 'NORMAL'];
export const strictest = xs => RANK.find(c => xs.includes(c)) ?? 'NONE';

export function centerLine(name, s) {
  const where = s.hot ? `${s.hot.kind} 박스 ${f(s.hot.bottom)} ~ ${f(s.hot.top)}의 ${(s.hot.pos * 100).toFixed(0)}%, 매도존은 ${f(s.hot.sell)}부터`
    : s.boxes.length ? s.boxes.map(b => `${b.kind} 박스 ${f(b.bottom)} ~ ${f(b.top)}의 ${(b.pos * 100).toFixed(0)}%`).join(', ')
    : s.over.length ? `박스 상단 ${f(s.over.at(-1).top)} 위로 나감` : s.under.length ? `박스 하단 ${f(s.under.at(-1).bottom)} 아래로 깨짐` : '박스 없음';
  return `- ${name} ${f(s.price)}: ${where}, ${s.trend} 추세 → ${ACTION[s.code][0]}`;
}

if (process.argv[1]?.replaceAll('\\', '/').endsWith('/center.mjs')) try {
  const { default: fs } = await import('node:fs');
  const arg = k => { const i = process.argv.indexOf(`--${k}`); return i < 0 ? null : process.argv[i + 1]; };
  const m = arg('market'), NAME = { coin: ['비트코인', '도미넌스'], us: ['나스닥', '달러'], kr: ['코스피', '코스닥', '원달러'] }[m];
  if (!NAME) throw new Error('--market 은 coin, us, kr 중 하나입니다.');
  const { fromFile, binance, closed } = await import('./chart.mjs');
  const load = p => closed(fromFile(p), false, 'day'), mains = (arg('main') ?? '').split(',').filter(Boolean);
  if (!mains.length && m !== 'coin') throw new Error('--main 에 일봉 파일을 주세요.');
  const bars = mains.length ? mains.map(load) : [closed(await binance('BTCUSDT', 1, 'day'), false, 'day')];
  const st = bars.map(b => centerState(analyze(b))), code = strictest(st.map(s => s.code)), names = m === 'kr' ? ['코스피', '코스닥'] : [NAME[0]];
  let side = null;
  if (arg('side')) {
    const s = analyze(load(arg('side'))), c = s.last.c; const w = centerState(s);
    side = { name: NAME.at(-1), price: c, trend: s.trend.trend, bad: s.trend.trend === '상승', state: w };
  }
  if (process.argv.includes('--json')) console.log(JSON.stringify({ market: m, code, action: ACTION[code], main: st.map((s, i) => ({ name: names[i], ...s })), side }));
  else console.log(['[중심 지표 먼저] 일봉 마감 기준', ...st.map((s, i) => centerLine(names[i], s)),
    side ? `- 짝 지표 ${side.name} ${f(side.price)}: ${side.trend} 추세 → 개별 종목에 ${side.bad ? '불리' : side.trend === '하락' ? '유리' : '중립'}` : `- 짝 지표 ${NAME.at(-1)}: 확인 못 함`,
    ...(m === 'kr' && st.length === 2 ? ['- 코스피 종목은 코스피, 코스닥 종목은 코스닥 줄을 먼저 따른다'] : []),
    `결론: ${ACTION[code][0]}. ${ACTION[code][1]}`, '', '참고용이며 매매 추천이 아님.'].join('\n'));
} catch (e) { console.error(`오류: ${e.message}`); process.exit(1); }
