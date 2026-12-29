// 실행: node --test tests/guide.test.mjs  (인터넷 없이 돈다)
import test from 'node:test';
import assert from 'node:assert/strict';
import { judge, record, settle, score, lightOf, gate, lineOf, supportOf, lowsOf, lowOf, highOf, DAY, H4, SET } from '../scanner/guide/judge.mjs';
import { alignLevels, levelIssues, shown } from '../scanner/guide/levels.mjs';
import { picture } from '../scanner/guide/picture.mjs';
import { replay, stockToken, look, centerTrades, account } from '../scanner/guide/guide.mjs';

const wave = (n, len, f, amp = 10) => { let s = 7, p = null; const rnd = () => (s = s * 16807 % 2147483647) / 2147483647; return Array.from({ length: n }, (_, i) => { const c = 100 + amp * Math.sin(i / f) + rnd() * 2, o = p ?? c; p = c; return { t: i * len, o, c, h: Math.max(o, c) + rnd() * 1.5, l: Math.min(o, c) - rnd() * 1.5, v: 100 + rnd() * 50 }; }); };
const none = null;
const at = p => [{ t: 0, o: p, h: p, l: p, c: p, v: 1 }];
const day = wave(300, DAY, 6);

test('자리 이름: 위는 들고 가기, 아래는 기다림, 밖은 이탈과 돌파', () => {
  const box = judge(day, at(100), 'NORMAL', none);
  assert.ok(box.box.top > box.sell && box.sell > box.buy && box.buy > box.box.bottom && box.box.bottom > box.bad);
  const { bottom, top } = box.box, go = k => judge(day, at(bottom + (top - bottom) * k), 'NORMAL', none).verdict;
  assert.equal(go(0.5), 'mid'); assert.equal(go(0.8), 'hot'); assert.equal(go(0.95), 'hot');
});
test('파는 자리: 위쪽에 닿은 것만으로는 아니고, 20일선 아래로 마감한 날부터 이틀', () => {
  const mk = tail => [...day.slice(0, 280), ...tail].map((k, i) => ({ ...k, t: i * DAY })), bar = c => ({ o: c, h: c + 0.5, l: c - 0.5, c, v: 1 }), v = tail => judge(mk(tail), at(tail.at(-1).c), 'NORMAL', none).verdict;
  const rise = Array.from({ length: 25 }, (_, i) => bar(100 + i * 0.3));
  assert.notEqual(v(rise), 'sell'); assert.equal(v([...rise, bar(98)]), 'sell'); assert.equal(v([...rise, bar(98), bar(97.5)]), 'sell');
  assert.notEqual(v([...rise, bar(98), bar(97.5), bar(97)]), 'sell');
  assert.notEqual(judge(mk([...rise, bar(98)]), at(120), 'NORMAL', none).verdict, 'sell', '그 뒤 다시 올라왔으면 아니다');
});
test('비트코인이 50일선 아래면 새로 사지 않는다', () => {
  const b = c => Array.from({ length: 60 }, (_, i) => ({ t: i * DAY, c: i === 59 ? c : 100 }));
  assert.equal(gate({ code: 'NORMAL' }, b(90)), 'DOWN'); assert.equal(gate({ code: 'BREAK' }, b(90)), 'DOWN'); assert.equal(gate({ code: 'NORMAL' }, b(110)), 'NORMAL');
  assert.equal(gate({ code: 'RISK' }, b(90)), 'RISK'); assert.equal(gate({ code: 'TRIM' }, b(110)), 'TRIM');
  for (const p of [0.1, 0.5]) for (const t of [true, false]) assert.equal(lightOf({ code: 'NORMAL', boxes: [{ pos: p }] }, t, 'DOWN').color, 'red');
  assert.equal(lineOf(b(100), 50), 100); assert.equal(lineOf(b(100).slice(0, 10), 50), null);
});
test('비트코인이 빨간불이면 살 자리가 보류로 바뀐다', () => {
  const k = { kind: '예전 지지대', bottom: 89, top: 91, stop: 80, entry: 91, t: 0 }, t = { atr: 1, live: k, wait: null, now: k };
  const b = judge(day, at(100), 'NORMAL', none).box, p = b.bottom + (b.top - b.bottom) * 0.1;
  for (const c of ['NORMAL', 'BREAK', 'NONE']) assert.equal(judge(day, at(p), c, t).verdict, 'buy');
  for (const c of ['TRIM', 'CLEAR', 'RISK', 'DOWN']) assert.equal(judge(day, at(p), c, t).verdict, 'held');
});
test('봉이 모자라면 신호를 내지 않는다', () => assert.equal(judge(day.slice(0, 40), at(100), 'NORMAL', none).verdict, 'none'));
test('신호등 다섯 가지', () => {
  const s = (code, pos = 0.5) => lightOf({ code, boxes: [{ pos }] });
  assert.deepEqual(['CLEAR', 'TRIM', 'RISK', 'BREAK', 'NONE', 'NORMAL'].map(c => s(c).color), ['red', 'red', 'red', 'yellow', 'yellow', 'green']);
  assert.equal(s('NORMAL', 0.1).color, 'yellow'); assert.match(s('NORMAL', 0.1).title, /고르는/);
  assert.equal(lightOf({ code: 'NORMAL', boxes: [{ pos: 0.2 }] }, true).title, '나눠서 사는 때'); assert.equal(lightOf({ code: 'TRIM', boxes: [] }, true).color, 'red');
});
test('지지선: 닿으면 기다리고, 반전 캔들 다음 봉이 확인해야 산다. 깨지면 사라진다', () => {
  const b = [], bar = (o, h, l, c) => b.push({ t: b.length * DAY, o, h, l, c, v: 100 });
  let p = 130; const to = (q, n) => { const d = (q - p) / n; for (let i = 0; i < n; i++) { const o = p; p += d; bar(o, Math.max(o, p) + 0.8, Math.min(o, p) - 0.8, p); } };
  to(100, 30); to(150, 40); to(120, 25); to(160, 35); to(103, 30);
  const last = b.at(-1).c, base = b.length;
  bar(last, last + 0.3, 99.6, 102.8);                       // 예전 저점 근처까지 내려온 긴 아래꼬리
  const w = supportOf(b, 102.8); assert.ok(w.wait && !w.live, '닿은 날은 기다림');
  assert.equal(judge(b, at(102.8), 'NORMAL', w).verdict, 'wait');
  bar(102.8, 106, 102.5, 105.5); const y = supportOf(b, 105.5); assert.ok(y.live, '다음 봉이 확인');
  assert.ok(y.live.stop < y.live.bottom && y.live.bottom < 105.5); assert.equal(supportOf(b, y.live.stop - 1).live, null);
  b.length = base; bar(last, last + 0.3, 90, 91); const z = supportOf(b, 91); assert.ok(!z.live && !(z.wait && z.wait.bottom > 91));
});
test('비트코인 3단계 계산: 깨지면 손해, 매도존이면 끝', () => {
  const B = wave(500, DAY, 9, 18), d = { BTC: { day: B }, A: { day: B }, C: { day: B }, D: { day: B } }, a = centerTrades(d, 200, false), t = centerTrades(d, 200, true);
  assert.ok(a.total > 0 && a.good <= a.total && a.broke <= a.total && Number.isFinite(a.avg) && t.total <= a.total + 1);
});
test('같은 신호는 끝나기 전에 두 번 적지 않는다', () => {
  const rows = [], v = { verdict: 'buy', price: 100, bad: 90 };
  assert.ok(record(rows, 'A', v, undefined, 0)); assert.equal(record(rows, 'A', v, 'buy', 1), null); assert.equal(record(rows, 'A', v, 'mid', 2), null);
  rows[0].done = {}; assert.ok(record(rows, 'A', v, 'mid', 3)); assert.equal(record(rows, 'A', { verdict: 'mid' }, 'buy', 4), null);
});
test('성적: 신호 뒤 봉만 보고, 틀린 가격이 먼저, 갭은 시가로, 20일선 아래 마감은 다음 봉 시가로', () => {
  const r = { key: 'A', kind: 'buy', t: H4, px: 100, stop: 90, done: null }, k = (i, o, h, l, c) => ({ t: i * H4, o, h, l, c, v: 1 });
  assert.equal(settle(r, [k(0, 100, 140, 80, 100), k(1, 100, 105, 95, 100)]).done, null);
  assert.equal(settle(r, [k(1, 100, 140, 85, 100)]).done.how, '틀린 가격 닿음');
  assert.ok(Math.abs(settle(r, [k(1, 80, 85, 75, 84)]).done.ret - (-0.2 - SET.fee)) < 1e-9);
  const flat = Array.from({ length: 200 }, (_, i) => k(i, 100, 101, 99, 100));
  assert.equal(settle(r, flat).done, null, '파는 선이 안 깨졌으면 끝나지 않는다');
  const D = [...Array.from({ length: 30 }, () => 100), 98, 97, 105, 110, 99].map((c, i) => ({ t: i * DAY, c })), q = { ...r, t: 31 * DAY }, h = Array.from({ length: 60 }, (_, i) => ({ t: 31 * DAY + i * H4, o: 101 + i, h: 170, l: 95, c: 101 + i }));
  const z = settle(q, h, D).done; assert.equal(z.how, '20일선 아래 마감'); assert.equal(z.t, 35 * DAY, '아래에서 산 뒤 아직 못 올라왔을 때는 팔지 않는다');
  assert.ok(Math.abs(z.ret - (1.25 - 1 - SET.fee)) < 1e-9); assert.equal(settle(q, h, D.slice(0, 34)).done, null);
  assert.equal(settle({ ...r, kind: 'sell' }, flat).done.t, r.t + 10 * DAY);
});
test('성적 합계', () => { const q = (kind, ret) => ({ kind, done: { ret } }), s = score([q('buy', 0.1), q('buy', -0.2), q('sell', -0.1), { kind: 'buy', done: null }]); assert.deepEqual([s.buy.total, s.buy.done, s.buy.good, s.sell.good], [3, 2, 1, 1]); assert.equal(s.held.avg, null); });
test('그날 뒤의 봉이 바뀌어도 그날의 판정은 같다', () => {
  const mk = f => ({ day: wave(420, DAY, f, 18), h4: null }), d = { BTC: mk(9), ETH: mk(7) };
  for (const x of Object.values(d)) x.h4 = x.day.flatMap(k => Array.from({ length: 6 }, (_, i) => { const a = k.o + (k.c - k.o) * i / 6, z = k.o + (k.c - k.o) * (i + 1) / 6; return { t: k.t + i * H4, o: a, c: z, h: i === 2 ? k.h : Math.max(a, z), l: i === 3 ? k.l : Math.min(a, z), v: k.v }; }));
  const cut = 360 * DAY, bend = b => b.map(k => k.t < cut ? k : { ...k, o: k.o * 3, h: k.h * 3, l: k.l * 3, c: k.c * 3 });
  const a = replay(d, 200).rows, z = replay(Object.fromEntries(Object.entries(d).map(([k, x]) => [k, { day: bend(x.day), h4: bend(x.h4) }])), 200).rows;
  const f = r => r.filter(x => x.t <= cut).map(({ key, kind, t, px, stop }) => ({ key, kind, t, px, stop }));
  assert.ok(f(a).length > 0); assert.deepEqual(f(a), f(z));
});
test('계좌 계산: 빈자리만큼만 사고 판 돈으로 다시 산다', () => {
  const B = Array.from({ length: 11 }, (_, i) => ({ t: i * DAY, c: 100 })), d = { BTC: { day: B }, A: { day: B } }, row = (t, ret) => ({ key: 'A', kind: 'buy', t, px: 100, stop: 90, done: { t: t + 2 * DAY, ret } });
  const a = account([row(2 * DAY, 0.5), row(2 * DAY, 9), row(5 * DAY, -0.5)], d, DAY, 1); assert.equal(a.n, 2); assert.ok(Math.abs((1 + a.year) ** (10 / 365.25) - 0.75) < 1e-9); assert.ok(Math.abs(a.down + 0.5) < 1e-9); assert.equal(a.btcYear, 0);
});
test('그림: 이름표가 서로 겹치지 않고 숫자가 깨지지 않는다', () => {
  const h4 = wave(300, H4, 30), v = look(day, h4, 'NORMAL'), s = picture('<코인>', day, v);
  assert.ok(!/NaN|undefined|<코인>/.test(s));
  const y = [...s.matchAll(/<text x="350" y="([\d.]+)"/g)].map(m => +m[1]); assert.ok(y.length >= 5);
  y.slice(1).forEach((q, i) => assert.ok(q - y[i] >= 14.8)); assert.ok(y.every(q => q > 5 && q < 270));
});
test('주식 토큰만 뺀다', () => { assert.ok(stockToken('NVDABUSDT') && stockToken('SOXSBUSDT')); assert.ok(!stockToken('BNBUSDT') && !stockToken('SHIBUSDT') && !stockToken('ARBUSDT') && !stockToken('ETHUSDT')); });
test('지지선은 가격 아래, 손절은 지키는 저점 아래, 매수점은 매도존 아래', () => {
  const btc = alignLevels({ price: 49144.53, box: { bottom: 40832.87, top: 51100.24 }, buy: 42372.97, sell: 48020.03, bad: 39538.92, sup: { kind: '예전 지지대', bottom: 48387.5, top: 49612.5 } });
  assert.deepEqual(levelIssues(btc), []); assert.ok(shown(btc).support < btc.price);
  const eth = alignLevels({ price: 2130000, box: { bottom: 1744000, top: 2069000, ended: true }, buy: 2122200, bad: 2014732, sup: { kind: '예전 지지대', bottom: 2069800, top: 2122200 } });
  assert.deepEqual(levelIssues(eth), []); assert.equal(shown(eth).highLabel, '예전 고점'); assert.ok(eth.bad < eth.sup.bottom);
  const sol = alignLevels({ price: 59.54, box: { bottom: 52, top: 63.27 }, buy: 60.881625, sell: 59.889, bad: 57.63, sup: { kind: '예전 지지대', bottom: 59.378, top: 60.882 } });
  assert.deepEqual(levelIssues(sol), []); assert.ok(sol.buy < sol.sell);
});

// 저점을 세는 시험용 봉. 가격 길을 따라 하루에 하나씩 만든다.
const path = (...pts) => { const out = []; for (let k = 1; k < pts.length; k++) { const [n, to] = pts[k], from = pts[k - 1][1]; for (let i = 1; i <= n; i++) { const c = from + (to - from) * i / n; out.push(c); } } return out.map((c, i) => ({ t: i * 86400000, o: c, h: c + 1, l: c - 1, c, v: 1 })); };
const down = [[0, 130], [40, 100]], up = [15, 125], back = [15, 100];

test('저점 세기: 크게 반등했다가 다시 오면 하나씩 늘고, 깨지면 지운다', () => {
  assert.equal(lowOf(path(...down, up), 125).n, 2);
  assert.equal(lowOf(path(...down, up), 125).now, false);
  const two = lowOf(path(...down, up, back), 100), three = lowOf(path(...down, up, back, up, back), 100, { bottom: 99, top: 101 });
  assert.deepEqual([two.n, two.now, two.stop], [2, true, false]);
  assert.deepEqual([three.n, three.now, three.stop], [3, true, true]);
  assert.ok(!lowsOf(path(...down, up, back, up, back, [5, 85])).some(z => z.p === 99));
});

test('저점 세기: 뒤에 온 봉이 앞날의 숫자를 바꾸지 않는다', () => {
  const b = path(...down, up, back, up, back, [5, 85]);
  assert.deepEqual(lowsOf(b.slice(0, 85)), lowsOf([...b].slice(0, 85)));
  assert.equal(lowOf(b.slice(0, 70), 100).n, 2);
});

test('전고점: 살아 있는 박스는 위 끝, 아니면 지금보다 위의 최근 고점, 없으면 없음', () => {
  const b = path(...down, up, back);
  assert.equal(highOf(b, 100, { bottom: 99, top: 120 }), 120);
  assert.equal(highOf(b, 100, { bottom: 99, top: 120, ended: true }), 126);
  assert.equal(highOf(b, 100, { bottom: 99, top: 140, ref: true }), 126);
  assert.equal(highOf(b, 200, null), null);
});
