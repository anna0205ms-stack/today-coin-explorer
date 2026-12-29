(() => {
  const root = document.querySelector('.ja[data-store]');
  if (!root) return;
  const KEY = root.dataset.store, CALC = root.dataset.calc;
  const load = () => { try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch { return {}; } };
  const save = d => { try { localStorage.setItem(KEY, JSON.stringify(d)); } catch {} };
  const calc = () => { try { return JSON.parse(localStorage.getItem(CALC) || '{}') || {}; } catch { return {}; } };
  const riskEl = document.getElementById('jaRisk');
  const saved = calc();
  if (riskEl) riskEl.value = saved.risk || '1';
  const moneyOf = () => {
    const c = calc();
    const raw = c.money || c['원'] || c['USDT'] || '';
    const n = +String(raw).replace(/[,\s]/g, '');
    return n > 0 ? n : (CALC.includes('US') ? 10000 : 10000000);
  };
  const sizeText = card => {
    const entry = +card.dataset.entry, stop = +card.dataset.stop, risk = +String(riskEl?.value || '1').replace(/[,\s]/g, '');
    const cap = moneyOf();
    if (!(entry > 0) || !(stop > 0) || stop >= entry || !(risk > 0)) return '살 금액은 아래 비율로 계산해요.';
    const amt = Math.min(cap * risk / 100 / ((entry - stop) / entry), cap);
    return `전체 돈 ${Math.round(cap).toLocaleString('en-US')} 기준, 약 ${Math.round(amt).toLocaleString('en-US')} (${risk}% 규칙)`;
  };
  const paint = () => {
    const log = load();
    root.querySelectorAll('.ja-card').forEach(card => {
      const rec = log[card.dataset.alert] || {};
      card.querySelectorAll('[data-ja]').forEach(b => b.setAttribute('aria-pressed', String(rec.action === b.dataset.ja || rec.result === b.dataset.ja)));
      const size = card.querySelector('[data-size]');
      if (size) size.textContent = sizeText(card);
    });
    const tally = { A: { n: 0, win: 0, lose: 0 }, B: { n: 0, win: 0, lose: 0 }, C: { n: 0, win: 0, lose: 0 } };
    Object.values(log).forEach(r => {
      const g = r.grade; if (!tally[g]) return;
      if (r.action === 'enter' || r.result) tally[g].n++;
      if (r.result === 'take') tally[g].win++;
      if (r.result === 'stop') tally[g].lose++;
    });
    const box = document.getElementById('jaTally');
    if (box) box.innerHTML = ['A', 'B', 'C'].map(g => `<div><b>${g}등급</b><div>진입 ${tally[g].n} · 익절 ${tally[g].win} · 손절 ${tally[g].lose}</div></div>`).join('');
  };
  root.addEventListener('click', e => {
    const b = e.target.closest('[data-ja]'); if (!b) return;
    const card = b.closest('.ja-card'); const log = load();
    const id = card.dataset.alert, prev = log[id] || { id, grade: card.dataset.grade, at: new Date().toISOString() };
    if (b.dataset.ja === 'enter' || b.dataset.ja === 'pass') prev.action = b.dataset.ja;
    else prev.result = b.dataset.ja;
    prev.updated = new Date().toISOString();
    log[id] = prev; save(log); paint();
  });
  riskEl?.addEventListener('input', () => {
    const c = calc(); c.risk = riskEl.value; try { localStorage.setItem(CALC, JSON.stringify(c)); } catch {}
    paint();
  });
  document.getElementById('jaCsv')?.addEventListener('click', () => {
    const log = load(), rows = [['id', 'grade', 'action', 'result', 'at', 'updated']];
    Object.values(log).forEach(r => rows.push([r.id, r.grade, r.action || '', r.result || '', r.at || '', r.updated || '']));
    const blob = new Blob([rows.map(r => r.map(x => `"${String(x).replaceAll('"', '""')}"`).join(',')).join('\n')], { type: 'text/csv' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'alert-log.csv'; a.click();
  });
  paint();
  if (location.hash.startsWith('#alert-')) document.getElementById(location.hash.slice(1))?.scrollIntoView();
})();
