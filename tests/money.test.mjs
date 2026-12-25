import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
const mod = { exports: {} };
new Function('module', readFileSync(new URL('../scanner/ojutam_money.js', import.meta.url), 'utf8'))(mod);
const { moneyPlan } = mod.exports, parts = { us: 17, kospi: 6, gold: 20, bond: 20, cash: 37 };
test('현금만 있으면 비중대로 산다', () => assert.deepEqual(moneyPlan({ cash: 1000 }, parts), { us: 170, kospi: 60, gold: 200, bond: 200, cash: -630 }));
test('작은 차이는 그대로 두고 많은 것은 판다', () => assert.deepEqual(moneyPlan({ us: 180, kospi: 260, gold: 200, bond: 200, cash: 160 }, parts), { us: 0, kospi: -200, gold: 0, bond: 0, cash: 210 }));
test('새로 넣는 돈도 비중대로 나눈다', () => assert.deepEqual(moneyPlan({}, parts, 100), { us: 17, kospi: 6, gold: 20, bond: 20, cash: 37 }));
