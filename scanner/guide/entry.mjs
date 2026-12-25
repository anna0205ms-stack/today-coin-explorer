// 캔들 타점: 전저점/전고점 자리에서 나온 반전 캔들과 다음 봉 확인, 그리고 틀린 가격과 목표. 외부 패키지 없음.
// 판정 아이디어와 시험 결과는 references/entry.md. 모든 판정은 그 봉 마감까지의 자료만 쓴다.
import { reversalUp, reversalDown } from './engine.mjs';
export const ENTRY = { pad: 0.1, minRisk: 0.5, maxRisk: 4, reward: 2, hold: 60, near: 0.5 };
const bd = x => x.c - x.o, ext = (x, s) => s > 0 ? x.l : x.h, far = (x, s) => s > 0 ? x.h : x.l;
const worst = (q, s) => s > 0 ? Math.min(...q.map(x => x.l)) : Math.max(...q.map(x => x.h));

// 장악형 뒤 다음 봉이 같은 방향으로 더 나아가 마감 (three outside up/down)
export function outside(b, i, s) {
  const [x, y, z] = [b[i - 2], b[i - 1], b[i]];
  return s * bd(x) < 0 && s * bd(y) > 0 && s * (y.c - x.o) > 0 && s * (y.o - x.c) <= Math.abs(bd(x)) * 0.1 && s * (z.c - y.c) > 0;
}
// 가짜 이탈: 꼬리만 아직 안 깨진 전저점(전고점)을 넘고 종가는 안쪽
export const sweep = (x, s, levels) => levels.find(p => s * (ext(x, s) - p) < 0 && s * (x.c - p) > 0) ?? null;

export function planOf(c, bad, A, s) {
  const risk = Math.max(s * (c - bad) + ENTRY.pad * A, ENTRY.minRisk * A);
  return risk > ENTRY.maxRisk * A ? null : { entry: c, stop: c - s * risk, target: c + s * ENTRY.reward * risk, risk };
}

// 매수(s=1)와 매도(s=-1) 타점을 시간 순서로 낸다. waiting 은 마지막 봉이 반전 캔들이라 다음 봉을 기다리는 경우.
export function entries(b, a, sw, from = 20) {
  const out = [], waiting = [], n = b.length;
  for (const s of [1, -1]) {
    const rev = s > 0 ? reversalUp : reversalDown, type = s > 0 ? 'low' : 'high'; let q = 0, lv = [], busy = -1;
    for (let i = 2; i < n; i++) {
      for (; q < sw.length && sw[q].confirmed < i; q++) if (sw[q].type === type) lv = [sw[q].price, ...lv].slice(0, 4);
      lv = lv.filter(p => s * (b[i - 1].c - p) > 0);
      if (i < from) continue;
      const near = m => { const w = b.slice(i - m + 1, i + 1), lo = Math.min(...w.map(x => x.l)), hi = Math.max(...w.map(x => x.h)), g = ENTRY.near * a[i]; return lv.find(p => lo <= p + g && hi >= p - g) ?? null; };
      if (i === n - 1 && near(2) != null && s * bd(b[i]) !== 0) { const k = rev(b, i); if (k) waiting.push({ s, i, tags: k.tags, level: near(2), trigger: far(b[i], s), bad: ext(b[i], s), sweep: sweep(b[i], s, lv) != null }); }
      const level = near(3); if (level == null || i <= busy) continue;
      const k = rev(b, i - 1), conf = k && s * (b[i].c - far(b[i - 1], s)) > 0, out3 = outside(b, i, s);
      if (!conf && !out3) continue;
      const p = planOf(b[i].c, worst(b.slice(i - (out3 ? 2 : 1), i + 1), s), a[i], s); if (!p) continue;
      let state = '진행 중', end = n - 1;
      for (let j = i + 1; j < Math.min(n, i + ENTRY.hold + 1); j++) {
        if (s * (ext(b[j], s) - p.stop) <= 0) { state = '틀린 가격 닿음'; end = j; break; }
        if (s * (far(b[j], s) - p.target) >= 0) { state = '목표 닿음'; end = j; break; }
        if (j === i + ENTRY.hold) { state = '시간 지남'; end = j; }
      }
      busy = end;
      out.push({ s, i, t: b[i].t, kind: out3 ? '장악형 뒤 이어짐' : '반전 캔들 확인', tags: k?.tags ?? [], level, sweep: sweep(b[i - 1], s, lv) != null, ...p, state, end });
    }
  }
  return { list: out.sort((x, y) => x.i - y.i), waiting };
}
