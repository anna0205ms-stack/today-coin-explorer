// 박스 그림: 최근 일봉 80개와 고점, 매도존, 매수점, 저점, 20일선, 틀린 가격.
import { alignLevels, shown } from './levels.mjs';
export const show = x => x == null ? '-' : x >= 1000 ? Math.round(x).toLocaleString('en-US') : String(+x.toPrecision(x >= 1 ? 4 : 3));
export function picture(name, day, raw) {
  const v = alignLevels(raw), lv = shown(v);
  const W = 440, H = 270, T = 10, B = 20, b = day.slice(-80), n = b.length; if (n < 5) return '';
  const bx = v.box, lines = [];
  if (bx) {
    lines.push([bx.top, bx.ended || bx.top !== v.half ? lv.highLabel : '절반 팔기', '#ff7468'], [bx.bottom, lv.lowLabel, '#4df5ae']);
    if (!bx.ended && lv.sell != null && lv.buy != null) lines.push([lv.sell, '매도존', '#ff9d94'], [lv.buy, '매수점', '#8dfbcb']);
    if (lv.stop != null) lines.push([lv.stop, '틀린 가격', '#c7a6ff']);
  }
  const sp = lv.support != null && v.sup && v.sup.kind !== '박스 저점' && !v.sup.hide && lv.support >= v.price * 0.8 ? v.sup : null;
  if (sp && lv.supportLabel) lines.push([lv.support, lv.supportLabel, lv.supportLabel === '지지선' ? '#66cbff' : '#ff9d94']);
  if (v.half != null && v.half !== bx?.top && v.half <= v.price * 1.4) lines.push([v.half, '절반 팔기', '#ff7468']);
  if (v.line != null) lines.push([v.line, '20일선', '#ff9f43']);
  if (v.mine != null && v.mine > v.price * 0.6 && v.mine < v.price * 1.6) lines.push([v.mine, '산 가격', '#ffffff']);
  lines.push([v.price, '지금', '#ffd23f']);
  for (let i = lines.length - 1; i >= 0; i--) if (lines[i][0] == null) lines.splice(i, 1);
  const wide = s => [...s].reduce((a, c) => a + (c > '~' ? 10.4 : c >= '0' && c <= '9' ? 6.7 : 3), 0), R = Math.max(98, Math.ceil(Math.max(...lines.map(([p, t]) => wide(`${t} ${show(p)}`))) + 10)); // 가격이 길면 글자 자리를 넓힌다
  let lo = Math.min(...b.map(x => x.l), ...lines.map(x => x[0])), hi = Math.max(...b.map(x => x.h), ...lines.map(x => x[0]));
  const g = (hi - lo) * 0.03; lo -= g; hi += g;
  const y = p => +(T + (hi - p) / (hi - lo) * (H - T - B)).toFixed(1), step = (W - R) / n, x = i => +((i + 0.5) * step).toFixed(1), w = Math.max(1.5, step * 0.64);
  let up = '', dn = '';
  b.forEach((k, i) => {
    const a = y(Math.max(k.o, k.c)), z = Math.max(a + 0.8, y(Math.min(k.o, k.c))), l = +(x(i) - w / 2).toFixed(1);
    const p = `M${x(i)} ${y(k.h)}V${y(k.l)}M${l} ${a}h${w.toFixed(1)}V${z.toFixed(1)}h-${w.toFixed(1)}z`;
    k.c >= k.o ? up += p : dn += p;
  });
  const band = (p, q, c) => `<rect x="0" y="${y(p)}" width="${W - R}" height="${Math.max(1, y(q) - y(p)).toFixed(1)}" fill="${c}"/>`;
  const k = bx?.ref ? '1a' : '33', zones = bx && !bx.ended && lv.sell != null && lv.buy != null ? band(bx.top, lv.sell, '#ff7468' + k) + band(lv.buy, bx.bottom, '#4df5ae' + k) : '';
  const all = day.length - n, avg = b.map((_, i) => all + i < 19 ? null : day.slice(all + i - 19, all + i + 1).reduce((s, q) => s + q.c, 0) / 20), pts = avg.map((q, i) => q == null || q < lo || q > hi ? '' : `${i && avg[i - 1] != null && avg[i - 1] >= lo && avg[i - 1] <= hi ? 'L' : 'M'}${x(i)} ${y(q)}`).join('');
  const ma = v.line != null && pts ? `<path d="${pts}" fill="none" stroke="#ff9f43" stroke-width="2"/>` : '';
  const wall = sp ? band(sp.top, sp.bottom, '#66cbff33') : '';
  const lab = lines.map(([p, t, c]) => ({ p, t, c, y: y(p) })).sort((a, c) => a.y - c.y);
  for (let i = 0; i < lab.length; i++) lab[i].at = Math.max(lab[i].y, i ? lab[i - 1].at + 15 : T + 5);
  let max = H - 8; for (let i = lab.length - 1; i >= 0; i--) { lab[i].at = Math.min(lab[i].at, max); max = lab[i].at - 15; }
  const draw = lab.map(l => `<path d="${l.t === '20일선' ? `M${W - R} ${l.y}` : `M0 ${l.y}H${W - R}`}L${W - R + 6} ${l.at.toFixed(1)}" fill="none" stroke="${l.c}" stroke-width="${l.t === '지금' ? 1.6 : 1.1}"${/고점|저점|절반/.test(l.t) && !bx?.ended && !bx?.ref ? '' : ' stroke-dasharray="4 3"'}/><text x="${W - R + 8}" y="${(l.at + 4).toFixed(1)}" fill="${l.c}">${l.t} ${show(l.p)}</text>`).join('');
  let dot = '';
  if (v.signal) { const i = b.findLastIndex(k => k.t <= v.signal.t); if (i >= 0) dot = `<path d="M${x(i)} ${y(b[i].l) + 5}l6 10h-12z" fill="#ffd23f"/>`; }
  const d = t => { const q = new Date(t); return `${q.getUTCMonth() + 1}/${q.getUTCDate()}`; };
  const days = [0, Math.floor(n / 2)].map(i => `<text x="${i ? x(i) : 2}" y="${H - 5}" fill="#bddccd">${d(b[i].t)}</text>`).join('') + `<text x="${W - R - 4}" y="${H - 5}" text-anchor="end" fill="#bddccd">${d(b[n - 1].t)}</text>`;
  return `<svg class="gd-pic" viewBox="0 0 ${W} ${H}" role="img" aria-label="${name.replace(/[<>&"]/g, '')} 일봉 박스 그림" font-size="11.5" font-weight="700">${zones}${wall}<path d="${up}" stroke="#4df5ae" fill="#4df5ae" stroke-width=".9"/><path d="${dn}" stroke="#ff7468" fill="#ff7468" stroke-width=".9"/>${ma}${draw}${dot}${days}</svg>`;
}
