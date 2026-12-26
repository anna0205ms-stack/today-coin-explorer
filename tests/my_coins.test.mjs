// 실행: node --test tests/my_coins.test.mjs  (인터넷 없이 돈다)
import test from 'node:test';
import assert from 'node:assert/strict';
import { calm, search, moves, todo, pack, unpack } from '../scanner/guide/my.mjs';
import { join, slim, pack as days, unpack as undays } from '../scanner/guide/coins.mjs';
const DAY = 864e5, coins = [{ k: 'KRW-XRP', n: '엑스알피(리플)', e: 'XRP' }, { k: 'KRW-RPL', n: '로켓풀', e: 'Rocket Pool' }, { k: 'KRW-BTC', n: '비트코인', e: 'Bitcoin' }, { k: 'KRW-BCH', n: '비트코인캐시', e: 'Bitcoin Cash' }];
const bar = (i, c) => ({ t: i * DAY, o: c, h: c + 1, l: c - 1, c });

test('모든 코인에서 한글, 영어, 기호로 찾고 똑같은 이름이 먼저 나온다', () => {
  assert.deepEqual(search(coins, '리플').map(c => c.k), ['KRW-XRP']);
  assert.deepEqual(search(coins, ' rocketpool').map(c => c.k), ['KRW-RPL']);
  assert.deepEqual(search([coins[3], coins[2]], '비트코인').map(c => c.k), ['KRW-BTC', 'KRW-BCH']);
  assert.deepEqual(search(coins, 'btc').map(c => c.k), ['KRW-BTC']); assert.deepEqual(search(coins, ' '), []); assert.deepEqual(search(coins, 'krw-'), coins);
});
test('오늘, 7일, 30일 변화는 그만큼 전 일봉 종가와 비교하고 없으면 비운다', () => {
  const day = Array.from({ length: 40 }, (_, i) => bar(i, 100 + i)), now = 40 * DAY + 5e6, near = (a, b) => a.forEach((x, i) => assert.ok(Math.abs(x - b[i]) < 1e-9));
  near(moves(day, 139, now), [0, 139 / 133 - 1, 139 / 110 - 1]);
  assert.deepEqual(moves(day.slice(-5), 139, now).slice(1), [null, null]); assert.deepEqual(moves(day, null, now), [null, null, null]);
});
test('산 코인의 할 일은 틀린 가격, 20일선, 전고점 순서로 본다', () => {
  const v = { verdict: 'mid', bad: 80, line: 100, half: 120 };
  assert.match(todo(v, 79)[1], /틀린 가격 80/); assert.match(todo({ ...v, verdict: 'sell' }, 99)[1], /파는 자리/); assert.match(todo(v, 121)[1], /절반 이상/);
  assert.match(todo(v, 110)[1], /들고 가기/); assert.match(todo(v, 95)[1], /아직 20일선/); assert.equal(todo(null, 1), null); assert.equal(todo({ verdict: 'none' }, 1), null);
});
test('다른 기기로 옮기는 주소는 그대로 돌아오고, 이상한 값은 버린다', () => {
  const rows = [['KRW-XRP', { at: 5, px: 1.5, buy: 1.2 }], ['KRW-1INCH', {}]], back = unpack(pack(rows), 'up');
  assert.deepEqual(back[0], rows[0]); assert.equal(back[1][1].buy, undefined); assert.deepEqual(unpack(pack(rows), 'bn'), []);
  assert.deepEqual(unpack(btoa(JSON.stringify([['<img>', 1], 3, ['KRW-A', 'x', -1, null]])), 'up'), [['KRW-A', { at: undefined, px: undefined, buy: undefined }]]); assert.deepEqual(unpack('!!', 'up'), []);
});
test('저장해 둔 일봉에 새 일봉을 잇고, 비었거나 가격이 다르면 다시 받게 한다', () => {
  const old = [0, 1, 2, 3].map(i => bar(i, 100 + i)), next = [2, 3, 4].map(i => bar(i, 100 + i));
  assert.deepEqual(join(old, next, 4).map(x => x.t / DAY), [1, 2, 3, 4]); assert.equal(join(old, [bar(9, 1)]), null); assert.equal(join(old, [bar(3, 10.3)]), null); assert.equal(join([], next), null);
  assert.deepEqual(undays(days(old)), old); assert.deepEqual(slim({ t: 1798248954722, p: 1.23456789012 }), { t: 1798248954722, p: 1.2345679 });
});

test('달러를 따라가는 코인에는 사라 팔라 하지 않는다', () => {
  const v = { verdict: 'wait', why: 'x', low: { n: 1 }, half: 1, line: 1, bad: 1, price: 1 }, c = calm({ k: 'KRW-RLUSD', n: '리플유에스디', v });
  assert.equal(c.v.verdict, 'peg'); assert.equal(todo(c.v, 1), null);
  assert.equal(calm({ k: 'SOLUSDT', v }).v.verdict, 'wait'); assert.equal(calm({ k: 'USDCUSDT', v }).v.verdict, 'peg');
});
