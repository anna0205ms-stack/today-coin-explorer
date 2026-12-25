// 실행: node --test tests/ojutam_calc.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { readFileSync } from 'node:fs';

const code = readFileSync(new URL('../scanner/ojutam_calc.js', import.meta.url), 'utf8');
function open({ us = '0', warn = '', plans = [], saved = null } = {}) {
  const make = () => ({ value: '', dataset: {}, on: {}, textContent: '', add() {}, addEventListener(k, f) { this.on[k] = f; } });
  const el = Object.fromEntries(['ojCalc', 'ojPick', 'ojMoney', 'ojRisk', 'ojEntry', 'ojStop', 'ojAmount', 'ojWhy'].map(i => [i, make()]));
  el.ojCalc.dataset = { us, warn };
  vm.runInNewContext(code, { document: { getElementById: i => el[i], querySelectorAll: () => plans.map(dataset => ({ dataset })), addEventListener() {} }, localStorage: { getItem: () => saved, setItem() {} }, Option: class {} });
  const set = (i, v) => { el[i].value = v; (el[i].on.input || el[i].on.change)(); };
  return { set, big: () => el.ojAmount.textContent, why: () => el.ojWhy.textContent };
}
const pick = (kind, entry = '10000', stop = '9000') => ({ calc: '1', name: 'a', kind, entry, stop });

test('잃을 돈 10만원, 1주에 1천원 잃으면 100주', () => {
  const c = open({ plans: [pick('연습용')] });
  assert.equal(c.big(), '100주, 약 100만원'); assert.match(c.why(), /약 10만원을 잃어요.*연습용/);
});
test('가진 돈보다 많이 사지 않는다', () => {
  const c = open({ plans: [pick('연습용', '10000', '9990')] });
  assert.equal(c.big(), '1,000주, 약 1,000만원'); assert.match(c.why(), /가진 돈까지만/);
});
test('구경용은 0원, 빨간불 경고도 같이', () => {
  const c = open({ plans: [pick('구경용')], warn: '코스닥 빨간불.' });
  assert.equal(c.big(), '지금은 0원'); assert.match(c.why(), /코스닥 빨간불.*100주/);
});
test('1주도 못 사는 경우와 잘못 넣은 값', () => {
  const c = open({ us: '1', plans: [pick('연습용', '500', '300')] });
  assert.match(c.big(), /1주도/);
  c.set('ojEntry', '100'); c.set('ojStop', '90'); assert.equal(c.big(), '10주, 약 $1,000');
  c.set('ojStop', '100'); assert.match(c.big(), /가격을 확인/);
  c.set('ojStop', '90'); c.set('ojRisk', '101'); assert.match(c.big(), /비율을 확인/);
  c.set('ojRisk', ''); assert.match(c.big(), /빈칸/);
});
