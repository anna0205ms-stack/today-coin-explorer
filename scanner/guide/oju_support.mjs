// 오주탐 거름망 2단계. 표준입력 {index:{KOSPI:봉},stocks:{코드:봉}} → 지수 신호등과, 자기 지지선에서 반전이 확인된 종목.
// 봉은 [YYYYMMDD,시,고,저,종,거래량]. 판정은 길라잡이 엔진을 그대로 쓴다.
import { analyze } from './engine.mjs';
import { centerState } from './center.mjs';
import { supportOf, BLOCK } from './judge.mjs';

const bars = b => b.map(x => ({ d: x[0], t: Date.UTC(+x[0].slice(0, 4), +x[0].slice(4, 6) - 1, +x[0].slice(6)), o: x[1], h: x[2], l: x[3], c: x[4], v: x[5] }));
let s = ''; for await (const c of process.stdin) s += c;
const { index, stocks } = JSON.parse(s), light = {}, hits = {}, wait = {};
// 옛 큰 박스와 최근 박스가 같이 살아 있으면 좁은 쪽(최근)을 보여준다. 신호등 색은 두 박스를 모두 본 그대로다.
const tight = xs => [...xs].sort((p, q) => (p.top - p.bottom) - (q.top - q.bottom))[0];
for (const [k, v] of Object.entries(index)) {
  const x = centerState(analyze(bars(v).slice(-400))), b = x.hot ?? tight(x.boxes) ?? null;
  light[k] = { code: x.code, color: BLOCK.includes(x.code) ? 'red' : x.code === 'NORMAL' ? 'green' : 'yellow', box: b && { bottom: b.bottom, top: b.top, pos: b.pos } };
}
for (const [k, v] of Object.entries(stocks)) {
  const b = bars(v); if (b.length < 161) continue;
  const p = supportOf(b.slice(-600), b.at(-1).c); if (!p || centerState(analyze(b.slice(-400))).hot) continue;
  if (p.live) { const i = b.findIndex(x => x.t === p.live.t); hits[k] = { stop: p.live.stop, bottom: p.live.bottom, top: p.live.top, kind: p.live.kind, rev: b[i - 1].d, conf: b[i].d }; }
  else if (p.wait) wait[k] = { bottom: p.wait.bottom, top: p.wait.top, kind: p.wait.kind };
}
console.log(JSON.stringify({ light, hits, wait }));
