import test from 'node:test';
import assert from 'node:assert/strict';
import { closedDay, fileOf, naverBars, verdictOf } from '../scanner/guide/stocks.mjs';
import { movesAt, pack, search, stock, unpack } from '../scanner/guide/my.mjs';
import { closesOf, fix, span } from '../scanner/guide/krx_close.mjs';
const D = 864e5, day = (y, m, d) => Date.UTC(y, m - 1, d);

test('장이 끝나기 전에는 오늘 봉을 쓰지 않는다', () => {
  assert.equal(closedDay(false, Date.parse('2026-12-24T15:59:00+09:00')), day(2026, 12, 23));
  assert.equal(closedDay(false, Date.parse('2026-12-24T16:01:00+09:00')), day(2026, 12, 24));
  assert.equal(closedDay(true, Date.parse('2026-12-24T20:00:00Z')), day(2026, 12, 23));
  assert.equal(closedDay(true, Date.parse('2026-12-24T21:20:00Z')), day(2026, 12, 24));
});
test('국장 일봉을 읽는다', () => assert.deepEqual(naverBars('[["날짜"],\n["20261224", 100, 110, 90, 105, 1234, 5.1]]'), [{ t: day(2026, 12, 24), o: 100, h: 110, l: 90, c: 105 }]));
test('쉬는 날이 끼어도 마지막 거래일 기준으로 변화를 센다', () => {
  const b = [[2026, 11, 20, 50], [2026, 12, 16, 80], [2026, 12, 23, 100], [2026, 12, 24, 110]].map(([y, m, d, c]) => ({ t: day(y, m, d), c }));
  assert.deepEqual(movesAt(b).map(x => +x.toFixed(3)), [0.1, 0.375, 1.2]); assert.deepEqual(movesAt([]), [null, null, null]); assert.deepEqual(movesAt(b.slice(-1)), [null, null, null]);
});
test('이름, 코드, 영어 이름으로 찾는다', () => {
  const rows = [['005935', '삼성전자우', '코스피', 1, 0, ''], ['005930', '삼성전자', '코스피', 1, 0, 'mid'], ['AAPL', '애플', '나스닥', 1, 0, 'mid', 'Apple Inc']].map(stock);
  assert.equal(search(rows, '삼성전자')[0].k, '005930'); assert.equal(search(rows, 'apple')[0].k, 'AAPL'); assert.equal(search(rows, '005930')[0].n, '삼성전자');
});
test('다른 기기로 옮길 때 시장에 맞는 코드만 받는다', () => {
  const s = pack([['005930', { at: 1, px: 2, buy: 3 }], ['BRK.B', { px: 5 }], ['<img>', {}], ['0000D0', {}]]);
  assert.deepEqual(unpack(s, 'kr').map(x => x[0]), ['005930', '0000D0']); assert.deepEqual(unpack(s, 'us').map(x => x[0]), ['005930', 'BRK.B', '0000D0']);
});
test('주식 판정에는 비트코인이라는 말이 없고, 거의 안 움직이는 종목은 따지지 않는다', () => {
  const b = Array.from({ length: 200 }, (_, i) => { const c = 100 + 15 * Math.sin(i / 8); return { t: i * D, o: c - 1, h: c + 2, l: c - 2, c }; });
  for (const code of ['up', 'down', 'block', 'go', 'wait']) assert.ok(!JSON.stringify(verdictOf(b, code, '코스닥')).includes('비트'));
  assert.equal(verdictOf(b.map(x => ({ ...x, o: 100, h: 100.1, l: 100, c: 100 })), 'up', '코스피').verdict, 'peg');
});
test('파일 이름에 못 쓰는 글자를 바꾼다', () => assert.equal(fileOf('BRK/B'), 'BRK_B.json'));
test('국장 종가를 정규장 마감 가격으로 바로잡는다', async () => {
  const b = [[2026, 9, 11, 100], [2026, 9, 14, 104], [2026, 9, 15, 99]].map(([y, m, d, c]) => ({ t: day(y, m, d), o: 100, h: 105, l: 95, c }));
  const reply = { spark: { result: [{ symbol: 'A.KS', response: [{ timestamp: [Date.parse('2026-09-14T09:00:00+09:00') / 1000, Date.parse('2026-09-15T15:30:00+09:00') / 1000], indicators: { quote: [{ close: [103, 106] }] } }] }] } };
  const got = await closesOf(['A.KS'], day(2026, 12, 26), async () => ({ ok: true, json: async () => reply }));
  const out = fix(b, got.get('A.KS')); assert.deepEqual(out.map(x => x.c), [100, 103, 106]); assert.equal(out[2].h, 106);
  assert.equal(fix(b, undefined), b); assert.equal(fix(b, new Map([[b[1].t, 52], [b[2].t, 49]])), b); assert.equal(span(day(2026, 12, 26)), '6mo');
});
