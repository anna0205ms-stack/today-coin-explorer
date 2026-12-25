// 실행: node --test tests/guide.test.mjs  (인터넷 없이 돈다)
import test from 'node:test';
import assert from 'node:assert/strict';
import { judge, record, settle, score, lightOf, liveBuy, DAY, H4, SET } from '../scanner/guide/judge.mjs';
import { picture } from '../scanner/guide/picture.mjs';
import { replay, stockToken, look } from '../scanner/guide/guide.mjs';

const wave = (n, len, f, amp = 10) => { let s = 7, p = null; const rnd = () => (s = s * 16807 % 2147483647) / 2147483647; return Array.from({ length: n }, (_, i) => { const c = 100 + amp * Math.sin(i / f) + rnd() * 2, o = p ?? c; p = c; return { t: i * len, o, c, h: Math.max(o, c) + rnd() * 1.5, l: Math.min(o, c) - rnd() * 1.5, v: 100 + rnd() * 50 }; }); };
const none = { day: () => ({ atr: [], sw: [] }), h4: () => null };
const at = p => [{ t: 0, o: p, h: p, l: p, c: p, v: 1 }];
const day = wave(300, DAY, 6);

test('자리 이름: 위는 정리, 아래는 기다림, 밖은 이탈과 돌파', () => {
  const box = judge(day, at(100), 'NORMAL', { day: () => ({ atr: [1], sw: [] }), h4: () => null });
  assert.ok(box.box.top > box.sell && box.sell > box.buy && box.buy > box.box.bottom && box.box.bottom > box.bad);
  const { bottom, top } = box.box, go = k => judge(day, at(bottom + (top - bottom) * k), 'NORMAL', none).verdict;
  assert.equal(go(0.5), 'mid'); assert.equal(go(0.8), 'sell'); assert.equal(go(0.95), 'sell');
});
test('비트코인이 빨간불이면 살 자리가 보류로 바뀐다', () => {
  const sig = { tf: '4시간봉', t: 0, entry: 91, stop: 88, tags: [], kind: '' }, t = { ...none, h4: () => sig };
  const b = judge(day, at(100), 'NORMAL', none).box, p = b.bottom + (b.top - b.bottom) * 0.1;
  for (const c of ['NORMAL', 'BREAK', 'NONE']) assert.equal(judge(day, at(p), c, t).verdict, 'buy');
  for (const c of ['TRIM', 'CLEAR', 'RISK']) assert.equal(judge(day, at(p), c, t).verdict, 'held');
});
test('봉이 모자라면 신호를 내지 않는다', () => assert.equal(judge(day.slice(0, 40), at(100), 'NORMAL', none).verdict, 'none'));
test('신호등 다섯 가지', () => {
  const s = (code, pos = 0.5) => lightOf({ code, boxes: [{ pos }] });
  assert.deepEqual(['CLEAR', 'TRIM', 'RISK', 'BREAK', 'NONE', 'NORMAL'].map(c => s(c).color), ['red', 'red', 'red', 'yellow', 'yellow', 'green']);
  assert.match(s('NORMAL', 0.1).title, /살 자리/);
});
test('같은 신호는 끝나기 전에 두 번 적지 않는다', () => {
  const rows = [], v = { verdict: 'buy', price: 100, bad: 90, sell: 130 };
  assert.ok(record(rows, 'A', v, undefined, 0)); assert.equal(record(rows, 'A', v, 'buy', 1), null); assert.equal(record(rows, 'A', v, 'mid', 2), null);
  rows[0].done = {}; assert.ok(record(rows, 'A', v, 'mid', 3)); assert.equal(record(rows, 'A', { verdict: 'mid' }, 'buy', 4), null);
});
test('성적: 신호 뒤 봉만 보고, 둘 다 닿으면 나쁜 쪽, 갭은 시가로', () => {
  const r = { key: 'A', kind: 'buy', t: H4, px: 100, stop: 90, target: 130, done: null }, k = (i, o, h, l, c) => ({ t: i * H4, o, h, l, c, v: 1 });
  assert.equal(settle(r, [k(0, 100, 140, 80, 100), k(1, 100, 105, 95, 100)]).done, null);
  assert.equal(settle(r, [k(1, 100, 140, 85, 100)]).done.how, '틀린 가격 닿음');
  assert.ok(Math.abs(settle(r, [k(1, 80, 85, 75, 84)]).done.ret - (-0.2 - SET.fee)) < 1e-9);
  assert.ok(Math.abs(settle(r, [k(1, 100, 131, 95, 128)]).done.ret - (0.3 - SET.fee)) < 1e-9);
  const flat = Array.from({ length: 200 }, (_, i) => k(i, 100, 101, 99, 100)), d = settle(r, flat).done;
  assert.match(d.how, /20일/); assert.equal(d.t, r.t + 20 * DAY);
  assert.equal(settle({ ...r, kind: 'sell' }, flat).done.t, r.t + 10 * DAY);
});
test('성적 합계', () => { const q = (kind, ret) => ({ kind, done: { ret } }), s = score([q('buy', 0.1), q('buy', -0.2), q('sell', -0.1), { kind: 'buy', done: null }]); assert.deepEqual([s.buy.total, s.buy.done, s.buy.good, s.sell.good], [3, 2, 1, 1]); assert.equal(s.held.avg, null); });
test('그날 뒤의 봉이 바뀌어도 그날의 판정은 같다', () => {
  const mk = f => ({ day: wave(420, DAY, f, 18), h4: null }), d = { BTC: mk(9), ETH: mk(7) };
  for (const x of Object.values(d)) x.h4 = x.day.flatMap(k => Array.from({ length: 6 }, (_, i) => { const a = k.o + (k.c - k.o) * i / 6, z = k.o + (k.c - k.o) * (i + 1) / 6; return { t: k.t + i * H4, o: a, c: z, h: i === 2 ? k.h : Math.max(a, z), l: i === 3 ? k.l : Math.min(a, z), v: k.v }; }));
  const cut = 360 * DAY, bend = b => b.map(k => k.t < cut ? k : { ...k, o: k.o * 3, h: k.h * 3, l: k.l * 3, c: k.c * 3 });
  const a = replay(d, 200).rows, z = replay(Object.fromEntries(Object.entries(d).map(([k, x]) => [k, { day: bend(x.day), h4: bend(x.h4) }])), 200).rows;
  const f = r => r.filter(x => x.t <= cut).map(({ key, kind, t, px, stop, target }) => ({ key, kind, t, px, stop, target }));
  assert.ok(f(a).length > 0); assert.deepEqual(f(a), f(z));
});
test('그림: 이름표가 서로 겹치지 않고 숫자가 깨지지 않는다', () => {
  const h4 = wave(300, H4, 30), v = look(day, h4, 'NORMAL'), s = picture('<코인>', day, v);
  assert.ok(!/NaN|undefined|<코인>/.test(s));
  const y = [...s.matchAll(/<text x="350" y="([\d.]+)"/g)].map(m => +m[1]); assert.ok(y.length >= 5);
  y.slice(1).forEach((q, i) => assert.ok(q - y[i] >= 14.8)); assert.ok(y.every(q => q > 5 && q < 270));
});
test('주식 토큰만 뺀다', () => { assert.ok(stockToken('NVDABUSDT') && stockToken('SOXSBUSDT')); assert.ok(!stockToken('BNBUSDT') && !stockToken('SHIBUSDT') && !stockToken('ARBUSDT') && !stockToken('ETHUSDT')); });
