// 실행: node --test tests/confluence.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { breakdownGate, evaluate, isReboundShape, isSliding, gradeOf, positionSize, CORE, ENTRY, rsiRetestRule, trendlineOf, candleAtLevel, oversoldChecklist, overboughtChecklist } from '../scanner/guide/confluence.mjs';

const bar = (t, o, h, l, c, v = 100) => ({ t, o, h, l, c, v });
const days = rows => rows.map((r, i) => bar(i * 86400000, ...r));

function baseBox() {
  const rows = [];
  for (let i = 0; i < 70; i++) rows.push([120, 128, 112, 118 + (i % 3)]);
  return days(rows);
}

test('핵심 네 가지와 진입 규칙 두 가지가 조건 목록에 있다', () => {
  assert.deepEqual(CORE, ['level', 'trendline', 'candle', 'rsi']);
  assert.deepEqual(ENTRY, ['box_rebound', 'rsi_retest']);
});

test('이탈 다음 첫 봉이 반등 모양이고 다음 봉이 확인하면 통과', () => {
  const b = baseBox();
  b.push(bar(b.length * 86400000, 110, 112, 96, 97));
  b.push(bar(b.length * 86400000, 97, 104, 94, 103));
  b.push(bar(b.length * 86400000, 103, 108, 102, 107));
  assert.equal(isReboundShape(b, b.length - 2, 100), true);
  const g = breakdownGate(b, { box: { bottom: 100, top: 140 }, price: 107 });
  assert.equal(g.ok, true);
  assert.equal(g.state, 'rebound_confirmed');
  assert.equal(g.forbid, false);
});

test('이탈 뒤 연속 하락·긴 음봉이면 매수 금지이고 점수가 높아도 알림이 없다', () => {
  const b = baseBox();
  b.push(bar(b.length * 86400000, 110, 111, 96, 97));
  b.push(bar(b.length * 86400000, 97, 98, 90, 91));
  b.push(bar(b.length * 86400000, 91, 92, 84, 85));
  assert.equal(isSliding(b), true);
  const g = breakdownGate(b, { box: { bottom: 100, top: 140 }, price: 85 });
  assert.equal(g.forbid, true);
  assert.equal(g.label, '매수 금지');
  const v = { verdict: 'buy', price: 85, bad: 80, half: 120, buy: 100, sell: 128, box: { bottom: 100, top: 140 }, pos: 0.1, signal: { t: 1 }, low: { n: 2, stop: false } };
  const ev = evaluate(b, v, 'NORMAL');
  assert.equal(ev.fire, false);
  assert.equal(ev.grade, null);
  assert.equal(ev.forbid, true);
  assert.equal(ev.forbidLabel, '매수 금지');
  assert.match(ev.response, /매수 금지/);
});

test('이탈이 없으면 반등 관문은 통과로 본다', () => {
  const b = baseBox();
  const g = breakdownGate(b, { box: { bottom: 100, top: 140 }, price: 118 });
  assert.equal(g.ok, true);
  assert.equal(g.state, 'none');
});

test('반등 봉만 있고 다음 봉 확인이 없으면 아직 알림이 아니다', () => {
  const b = baseBox();
  b.push(bar(b.length * 86400000, 110, 112, 96, 97));
  b.push(bar(b.length * 86400000, 97, 104, 94, 103));
  const g = breakdownGate(b, { box: { bottom: 100, top: 140 }, price: 103 });
  assert.equal(g.ok, false);
  assert.equal(g.state, 'need_confirm');
});

test('등급은 핵심 조건과 보조 수정으로 매기고, 관문이 점수를 덮어쓴다', () => {
  assert.equal(gradeOf({ level: true, trendline: true, candle: true, rsi: true, ma: true, volume: false }), 'A');
  assert.equal(gradeOf({ level: true, trendline: true, candle: true, rsi: false, ma: false, volume: false }), 'B');
  assert.equal(gradeOf({ level: true, trendline: false, candle: true, rsi: false, ma: false, volume: false }), 'C');
  assert.ok(positionSize(10_000_000, 1, 100, 90) === 1_000_000);
});

test('관문을 끄면 미끄러져도 이탈 규칙만 빠진다', () => {
  const b = baseBox();
  b.push(bar(b.length * 86400000, 110, 111, 96, 97));
  b.push(bar(b.length * 86400000, 97, 98, 90, 91));
  b.push(bar(b.length * 86400000, 91, 92, 84, 85));
  const v = { verdict: 'buy', price: 95, bad: 80, half: 130, buy: 106, sell: 128, box: { bottom: 100, top: 140 }, pos: 0.1, signal: { t: 1 }, low: { n: 1, stop: false } };
  const off = evaluate(b, v, 'NORMAL', { breakdownGateOn: false });
  assert.equal(off.flags.box_rebound, true);
});

function oversoldPath() {
  const rows = [];
  let p = 140;
  for (let i = 0; i < 40; i++) { const o = p; p -= 1.1; rows.push([o, o + 0.4, p - 0.3, p]); }
  const low = p;
  rows.push([low + 0.2, low + 0.6, low - 1.4, low - 0.8]); // 과매도 저점
  for (let i = 0; i < 6; i++) { const o = p; p += 1.4; rows.push([o, p + 0.4, o - 0.2, p]); }
  const retestLow = low + 0.2;
  rows.push([p, p + 0.2, retestLow, retestLow + 0.3]); // 저점 재시험, 같거나 높은 저점
  rows.push([retestLow + 1.2, retestLow + 3.4, retestLow - 2.4, retestLow + 3.1]); // 회복 반전: 긴 아래꼬리 양봉
  rows.push([retestLow + 3.1, retestLow + 5.2, retestLow + 2.9, retestLow + 4.8]); // 다음 봉 확인
  return days(rows);
}

test('일봉 과매도 저점 재확인 뒤 회복 반전 봉과 다음 봉 확인이면 진입 규칙이 맞다', () => {
  const b = oversoldPath();
  const r = rsiRetestRule(b);
  assert.equal(r.ok, true);
  assert.equal(r.state, 'confirmed');
});

test('과매도 뒤에도 미끄러지면 재확인 규칙은 매수 금지다', () => {
  const b = oversoldPath();
  b.push(bar(b.length * 86400000, b.at(-1).c, b.at(-1).c + 0.2, b.at(-1).c - 4, b.at(-1).c - 3.6));
  b.push(bar(b.length * 86400000, b.at(-1).c, b.at(-1).c + 0.2, b.at(-1).c - 4, b.at(-1).c - 3.7));
  const r = rsiRetestRule(b);
  assert.equal(r.forbid, true);
  const v = { verdict: 'buy', price: b.at(-1).c, bad: b.at(-1).c - 2, half: b.at(-1).c + 10, buy: b.at(-1).c, sell: b.at(-1).c + 8, box: { bottom: b.at(-1).c - 1, top: b.at(-1).c + 20 }, pos: 0.1, signal: { t: 1 }, low: { n: 1, stop: false } };
  const ev = evaluate(b, v, 'NORMAL');
  assert.equal(ev.fire, false);
  assert.equal(ev.forbid, true);
});

test('추세선과 지지 자리 캔들은 따로 판정한다', () => {
  const b = baseBox();
  assert.equal(typeof trendlineOf(b).ok, 'boolean');
  const v = { price: 118, box: { bottom: 100, top: 140 }, pos: 0.45, sup: { bottom: 112, top: 118 } };
  assert.equal(typeof candleAtLevel(b, v).ok, 'boolean');
});

test('과매도·과매수 체크리스트는 여섯 칸이다', () => {
  const b = oversoldPath();
  const v = { price: b.at(-1).c, box: { bottom: b.at(-1).c - 2, top: b.at(-1).c + 20 }, pos: 0.1 };
  const os = oversoldChecklist(b, v);
  assert.equal(os.of, 6);
  assert.equal(os.items.length, 6);
  const up = [];
  let p = 100;
  for (let i = 0; i < 40; i++) { const o = p; p += 1.2; up.push(bar(i * 86400000, o, p + 0.3, o - 0.2, p)); }
  const ob = overboughtChecklist(up, { price: p, box: { bottom: 100, top: p }, pos: 0.95 });
  assert.equal(ob.of, 6);
  assert.equal(ob.items.length, 6);
});
