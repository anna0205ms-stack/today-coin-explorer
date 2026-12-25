// 내 돈 맞추기: 지금 가진 금액을 적으면 이번 달 비중에 맞게 사고팔 금액을 알려준다. 숫자는 이 기기에만 저장한다.
const moneyPlan = (have, parts, add = 0) => {
  const total = Object.keys(parts).reduce((s, k) => s + (have[k] || 0), 0) + add;
  return Object.fromEntries(Object.keys(parts).map(k => {
    const diff = total * parts[k] / 100 - (have[k] || 0);
    return [k, Math.abs(diff) < total * .02 ? 0 : Math.round(diff)]; // 전체의 2%도 안 되는 차이는 비용만 드니 그대로 둔다
  }));
};
if (typeof document !== 'undefined') (() => {
  const box = document.getElementById('om-calc');
  if (!box) return;
  const KEY = 'ojutamMoney', parts = JSON.parse(box.dataset.parts), inputs = [...box.querySelectorAll('input')];
  const show = () => {
    const have = Object.fromEntries(inputs.map(i => [i.name, Math.max(0, Number(i.value) || 0)]));
    const any = inputs.some(i => Number(i.value) > 0), todo = moneyPlan(have, parts, have.add);
    box.querySelectorAll('output').forEach(o => {
      const v = todo[o.dataset.k];
      o.textContent = !any ? '-' : v > 0 ? `${v.toLocaleString()}만 원 ${o.dataset.k === 'cash' ? '늘리기' : '사기'}` : v < 0 ? `${(-v).toLocaleString()}만 원 ${o.dataset.k === 'cash' ? '쓰기' : '팔기'}` : '그대로';
      o.className = !any || !v ? '' : v > 0 ? 'up' : 'dn';
    });
  };
  try { const old = JSON.parse(localStorage.getItem(KEY) || '{}'); inputs.forEach(i => { if (i.name !== 'add' && old[i.name]) i.value = old[i.name]; }); } catch { /* 저장된 값이 없거나 깨졌으면 빈칸 */ }
  box.addEventListener('input', () => {
    show();
    try { localStorage.setItem(KEY, JSON.stringify(Object.fromEntries(inputs.map(i => [i.name, i.value])))); } catch { /* 저장이 막힌 브라우저 */ }
  });
  show();
})();
if (typeof module !== 'undefined') module.exports = { moneyPlan };
