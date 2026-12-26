// 내 종목: 거래소에 상장된 모든 코인과 주식(오주탐 국장·미장)을 찾아 별표로 저장하고, 가격이 어떻게 움직였는지 본다. 스캔 후보에 없어도 된다.
// 별표와 산 가격은 이 브라우저에만 저장된다. 위쪽은 계산만 하는 부분(node로 시험), 아래쪽은 화면.
import { picture, show } from './picture.mjs';
const DAY = 864e5;
// 달러나 유로 가격을 따라가는 코인. 박스 매매 판단이 뜻이 없어서 가격과 차트만 보여준다.
const PEG = new Set('USDT USDC USD1 RLUSD FDUSD TUSD DAI USDS USDE PYUSD USDP BFUSD XUSD USDG USDEB RWUSD EURI AEUR EUR'.split(' '));

export const base = k => k.replace(/^KRW-|USDT$/g, '');
export const calm = c => PEG.has(base(c.k)) && c.v ? { ...c, v: { ...c.v, verdict: 'peg', why: '달러나 유로 가격을 따라가는 코인이라 사고팔 자리를 따지지 않아요', low: null, box: null, sup: null, half: null, bad: null, line: null } } : c;
export function search(coins, q) {
  const s = q.trim().toUpperCase().replace(/\s+/g, ''); if (!s) return [];
  const rank = c => { const w = [base(c.k), c.k, c.n.toUpperCase().replace(/\s+/g, ''), (c.e ?? '').toUpperCase().replace(/\s+/g, '')]; return w.some(x => x === s) ? 0 : w.some(x => x.startsWith(s)) ? 1 : w.some(x => x.includes(s)) ? 2 : 3; };
  return coins.map(c => [rank(c), c]).filter(x => x[0] < 3).sort((a, b) => a[0] - b[0]).map(x => x[1]);
}
// 오늘(한국 시각 09시부터), 7일, 30일 동안의 변화. 그만큼의 일봉이 없으면 null.
export function moves(day, px, now) {
  const today = Math.floor(now / DAY) * DAY;
  return [1, 7, 30].map(n => { const want = today - n * DAY, b = day.findLast(x => x.t <= want); return b && px != null && want - b.t <= 3 * DAY ? px / b.c - 1 : null; });
}
// 주식은 쉬는 날이 있어 마지막 거래일 기준으로 센다: 하루 전 거래일, 7일 전, 30일 전.
export function movesAt(day) {
  const x = day.at(-1); if (!x) return [null, null, null];
  return [day.at(-2), ...[7, 30].map(n => day.findLast(b => b.t <= x.t - n * DAY))].map(b => b ? x.c / b.c - 1 : null);
}
// 주식 목록 한 줄 [코드, 이름, 시장, 마감 가격, 하루 변화 %, 판정, 영어 이름]
export const stock = ([k, n, m, p, r, s, e]) => ({ k, n, e: e ?? '', m, p, r: r == null ? null : r / 100, s });
// 산 코인에게 지금 할 일. 파는 규칙은 길라잡이와 같다: 전고점에서 절반 이상, 나머지는 20일선 아래로 마감할 때.
export function todo(v, px) {
  if (!v || px == null) return null;
  if (v.bad != null && px <= v.bad) return ['r', `틀린 가격 ${show(v.bad)} 아래예요. 계획대로면 정리할 자리예요`];
  if (v.verdict === 'sell') return ['r', '20일선 아래로 마감했어요. 남은 것은 파는 자리예요'];
  if (v.half != null && px >= v.half) return ['y', `전고점 ${show(v.half)}에 닿았어요. 절반 이상 팔 자리예요`];
  if (v.line == null) return null;
  return px >= v.line ? ['g', `들고 가기. 20일선 ${show(v.line)} 아래로 하루가 마감하면 팔아요`] : ['y', `아직 20일선 ${show(v.line)} 아래예요. 새로 더 사지 않고 지켜봐요`];
}
const ok = x => Number.isFinite(x) && x > 0 ? x : undefined;
export const pack = rows => btoa(JSON.stringify(rows.map(([k, m]) => [k, m.at ?? 0, m.px ?? 0, m.buy ?? 0]))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const SHAPE = { up: /^KRW-[A-Z0-9]{1,20}$/, bn: /^[A-Z0-9]{1,20}USDT$/, kr: /^[0-9A-Z]{6}$/, us: /^[A-Z0-9][A-Z0-9. \/-]{0,14}$/ };
export function unpack(s, at) {
  try {
    const shape = SHAPE[at];
    return JSON.parse(atob(s.replace(/-/g, '+').replace(/_/g, '/'))).filter(r => Array.isArray(r) && shape.test(r[0])).slice(0, 300).map(([k, at, px, buy]) => [k, { at: ok(at), px: ok(px), buy: ok(buy) }]);
  } catch { return []; }
}

if (typeof document !== 'undefined') {
  const at = location.pathname.includes('/ojutam/') ? location.pathname.includes('/ojutam/us/') ? 'us' : 'kr' : location.pathname.includes('/binance/') ? 'bn' : 'up', bn = at === 'bn', oju = at === 'kr' || at === 'us';
  const [PIN, MY, OLD, HOLD, cur, EX] = { up: ['upbitPins', 'okoMyUpbit', 'okoTradeTrackerUpbitV1', 'ojutamHoldingsCoin', '원', '업비트'], bn: ['binancePins', 'okoMyBinance', 'okoTradeTrackerBinanceV1', 'ojutamHoldingsCoin', ' USDT', '바이낸스'], kr: ['ojutamPins', 'ojuMyKR', 'ojutamTradeTrackerKRX', 'ojutamHoldingsKR', '원', '국장'], us: ['ojutamPinsUS', 'ojuMyUS', 'ojutamTradeTrackerUS', 'ojutamHoldingsUS', '달러', '미장'] }[at], IT = oju ? '종목' : '코인';
  const root = document.getElementById('myCoins'), find = document.getElementById('myFind'), names = JSON.parse((root ?? find)?.dataset.names ?? '{}'), SRC = (root ?? find)?.dataset.src;
  const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt()};`), get = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } }, put = (k, x) => localStorage.setItem(k, JSON.stringify(x));
  const pins = () => get(PIN, []), pct = v => v == null ? '-' : `${v >= 0 ? '+' : ''}${(v * 100).toFixed(1)}%`, tone = v => v == null ? '' : v >= 0 ? 'g' : 'r', md = t => { const d = new Date(t); return `${d.getMonth() + 1}/${d.getDate()}`; };
  const money = v => v == null ? '-' : at === 'us' ? '$' + v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: v < 1 ? 4 : 2 }) : show(v) + cur;
  // 별표 저장은 화면마다 있던 함수를 그대로 쓴다. 주식 추적 목록도 같이 바뀐다.
  const toggle = (k, b, e) => oju && window.toggleScanPin ? window.toggleScanPin(k, b, e) : window.togglePin(k);
  let list = null, by = new Map(), live = {}, liveAt = 0; const bars = new Map();
  const json = async u => { const r = await fetch(u, { signal: AbortSignal.timeout(15000) }); if (!r.ok) throw new Error(r.status); return r.json(); };
  // 주식 자료는 두 곳에 있다. 앞의 것이 안 되면 뒤의 것에서 받는다.
  const grab = async u => { let bad; for (const s of SRC.split(' ')) try { const r = await fetch(s + u, { signal: AbortSignal.timeout(15000) }); if (r.ok) return r; bad = new Error(r.status); } catch (e) { bad = e; } throw bad; };
  async function kept(u) { // 이 브라우저에 하루치만 남기는 저장
    const name = `my-${at}-${list.at}`, box = await globalThis.caches?.open(name).catch(() => null), id = new URL(u, location.href).href, hit = await box?.match(id); if (hit) return hit.json();
    const r = await grab(u); await box?.put(id, r.clone()).catch(() => {}); return r.json();
  }
  const px = k => live[k]?.p ?? by.get(k)?.v?.price ?? null;
  const chip = v => { const x = names[v?.verdict]; return x ? `<span class="my-chip ${x[1]}">${['third', 'skip'].includes(v.verdict) && v.low ? `${v.low.n}번째 저점, 안 사기` : x[0]}</span>` : ''; };
  const star = k => { const on = pins().includes(k); return `<button type="button" class="star my-star${on ? ' on' : ''}" data-market="${esc(k)}" aria-label="${esc(by.get(k)?.n ?? k)} ${on ? '별표 지우기' : '저장하기'}">${on ? '★' : '☆'}</button>`; };
  const row = c => `<li>${star(c.k)}<div><b>${esc(c.n)}</b><small>${esc(base(c.k))}${c.m ? ` · ${c.m}` : ''}</small></div><div class="my-rp">${money(px(c.k))}${live[c.k]?.r != null ? `<small class="${tone(live[c.k].r)}">${pct(live[c.k].r)}</small>` : ''}</div>${chip(c.v)}</li>`;

  // 다른 화면에서 저장한 것까지 모은다: 별표, 메인의 "샀어요" 기록, 예전 추적 목록의 별표 순간 가격
  const held = () => Object.values(get(HOLD, {})).filter(h => h && !h.sold && (oju || String(h.code).startsWith('KRW-') !== bn));
  function mine() {
    const my = get(MY, {}), old = Object.values(get(OLD, {})), hold = new Map(held().map(h => [h.code, h])); let dirty = false;
    const keys = [...new Set([...pins(), ...hold.keys()])];
    for (const k of keys) {
      if (my[k]?.px) continue;
      const o = old.filter(x => (x.market ?? x.snapshot?.code) === k && (x.tracked ?? x.active) && x.snapshot?.plan?.current > 0).sort((a, b) => a.snapshot.savedAt < b.snapshot.savedAt ? -1 : 1)[0], same = oju && o?.snapshot.marketDate === new Date(list.at).toISOString().slice(0, 10), p = (same ? live[k]?.p : null) ?? o?.snapshot.plan.current ?? live[k]?.p; // 같은 날이면 같은 곳에서 받은 마감 가격으로 견준다
      if (p) { my[k] = { ...my[k], at: o ? Date.parse(o.snapshot.savedAt) : Date.now(), px: p }; dirty = true; }
    }
    if (dirty) put(MY, my);
    return keys.map(k => { const h = hold.get(k); return { k, m: { ...(h ? { buy: h.buy } : {}), ...my[k] }, held: h ?? null }; }).sort((a, b) => !!b.m.buy - !!a.m.buy || (b.m.at ?? 0) - (a.m.at ?? 0));
  }
  async function chart(k) {
    if (oju) { // 일봉과 판정이 한 파일에 있다. 하루에 한 번 바뀌므로 같은 날에는 저장해 둔 것을 쓴다.
      const c = by.get(k); if (!c.s) return []; if (!bars.has(k)) bars.set(k, kept(`d/${encodeURIComponent(k.replace(/[^A-Za-z0-9.-]/g, '_'))}.json`));
      try { const x = await bars.get(k); c.v = x.v; return x.b.map(([d, o, h, l, c]) => ({ t: d * DAY, o, h, l, c })); } catch { bars.delete(k); return null; }
    }
    if (!bars.has(k)) bars.set(k, bn ? json(`https://data-api.binance.vision/api/v3/klines?symbol=${encodeURIComponent(k)}&interval=1d&limit=200`).then(q => q.filter(x => x[6] < Date.now()).map(x => ({ t: x[0], o: +x[1], h: +x[2], l: +x[3], c: +x[4] })))
      : json(new URL(`d/${encodeURIComponent(k)}.json`, import.meta.url)).then(q => q.map(([d, o, h, l, c]) => ({ t: d * DAY, o, h, l, c }))));
    try { return await bars.get(k); } catch { bars.delete(k); return null; }
  }
  const cell = (n, v) => `<div><dt>${n}</dt><dd class="${tone(v)}">${pct(v)}</dd></div>`;
  function card({ k, m, held }, day) {
    const c = by.get(k), p = px(k); if (!c) return `<header>${star(k)}<div><b>${esc(base(k))}</b><small>${EX} 목록에 없어요. 상장폐지됐거나 이름이 바뀌었을 수 있어요</small></div></header>`;
    const v = c.v, mv = day?.length ? oju ? movesAt(day) : moves(day, p, Date.now()) : [null, null, null], gain = m.buy && p != null ? p / m.buy - 1 : null, act = m.buy ? todo(v && held?.stop ? { ...v, bad: held.stop } : v, p) : null; if (live[k]?.r != null) mv[0] = live[k].r; const thin = oju && !c.s;
    const low = v?.low, note = [low && (low.now ? `${low.n}번째 저점 ${show(low.price)}${low.near ? '에 와 있어요' : '에서 올라온 상태예요'}` : `저점 ${show(low.price)}. 다음에 오면 ${low.n}번째`) + (low.n >= 3 ? ' (깨지기 쉬움)' : ''), v?.half != null && p != null && p < v.half && `전고점 ${show(v.half)}까지 ${pct(v.half / p - 1)}. 닿으면 절반 이상 팔기`].filter(Boolean);
    return `<header>${star(k)}<div><b>${esc(c.n)}</b><small>${esc(base(k))}${c.m ? ` · ${c.m}` : ''}${c.w ? ' · 거래소 투자유의' : ''}</small></div>${chip(v)}</header>
<div class="my-px"><b>${money(p)}</b>${gain == null ? '' : `<span class="${tone(gain)}">내 수익률 ${pct(gain)}</span>`}</div>${act ? `<p class="my-act ${act[0]}">${act[1]}</p>` : ''}
<dl class="my-mv">${cell(oju ? '하루' : '오늘', mv[0])}${cell('7일', mv[1])}${cell('30일', mv[2])}${cell(m.at ? `저장 뒤 (${md(m.at)})` : '저장 뒤', m.px && p != null ? p / m.px - 1 : null)}</dl>
${day?.length && v ? picture(c.n, day, { ...v, price: p, mine: m.buy }) : `<p class="my-sub">${thin ? '거래가 아주 적은 종목이라 차트 없이 가격만 보여줘요' : day === null ? '차트를 못 받았어요. 잠시 뒤 새로고침해 주세요' : '차트 받는 중'}</p>`}
${v?.why ? `<p>${esc(v.why)}</p>` : ''}${note.length ? `<ul class="my-note">${note.map(x => `<li>${x}</li>`).join('')}</ul>` : ''}
<label class="my-buy">산 가격 <input inputmode="decimal" data-buy="${esc(k)}" value="${m.buy ?? ''}" placeholder="샀다면 적기"><span>${cur}</span></label>${held && !pins().includes(k) ? `<p class="my-sub">메인에서 "샀어요"로 적은 ${IT}이에요</p>` : ''}`;
  }
  let run = 0;
  async function draw() {
    if (!root || !list) return; const box = root.querySelector('.my-grid'); if (box.contains(document.activeElement) && document.activeElement.tagName === 'INPUT') return; // 적는 중에는 다시 그리지 않는다
    const id = ++run, all = mine();
    root.querySelector('.my-count').textContent = `${all.length}개`; root.querySelector('.my-move').hidden = !all.length;
    if (!all.length) { box.innerHTML = `<p class="my-empty">아직 저장한 ${IT}이 없어요. 위에서 이름을 찾아 ☆를 누르면 여기에 차트가 생겨요.</p>`; return; }
    for (const el of [...box.children]) if (!all.some(x => x.k === el.dataset.k)) el.remove();
    all.forEach((x, i) => { let el = [...box.children].find(q => q.dataset.k === x.k); if (!el) { el = document.createElement('article'); el.className = 'my-card'; el.dataset.k = x.k; el.innerHTML = card(x); } if (box.children[i] !== el) box.insertBefore(el, box.children[i] ?? null); });
    await Promise.all(all.map(async x => { const day = by.has(x.k) ? await chart(x.k) : null; if (id === run) { const el = [...box.children].find(q => q.dataset.k === x.k); if (el) el.innerHTML = card(x, day); } }));
  }
  async function price() {
    if (oju) return stamp();
    try {
      if (bn) { const ks = [...new Set([...mine().map(x => x.k), ...shown])].filter(k => by.has(k)); if (!ks.length) return; for (const x of await json(`https://data-api.binance.vision/api/v3/ticker/price?symbols=${encodeURIComponent(JSON.stringify(ks))}`)) live[x.symbol] = { p: +x.price }; }
      else for (const x of await json('https://api.upbit.com/v1/ticker/all?quote_currencies=KRW')) live[x.market] = { p: x.trade_price, r: x.signed_change_rate };
      liveAt = Date.now();
    } catch { /* 못 받으면 마지막 4시간봉 마감 가격을 쓴다 */ }
    stamp();
  }
  const clock = t => new Date(t).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', hour12: false });
  function stamp() { const el = root?.querySelector('.my-when'); if (el && list) el.textContent = oju ? `${new Date(list.at).getUTCMonth() + 1}/${new Date(list.at).getUTCDate()} ${at === 'us' ? '미국 장 마감' : '정규장(오후 3시 30분) 마감'} 가격 기준. 하루에 한 번 바뀌어요${Date.now() - list.at > 6 * DAY ? ' (오래됨)' : ''}` : `가격 ${liveAt ? `${clock(liveAt)} 지금 가격` : '마지막 4시간봉 마감 가격'} · 판정 ${md(list.at)} ${clock(list.at)} 마감 봉 기준${Date.now() - list.at > 9 * 36e5 ? ' (오래됨)' : ''}`; }
  let shown = [];
  function results(q, box, skip) {
    if (!q.trim()) { box.innerHTML = ''; shown = []; return; }
    const hit = search(list.coins, q), out = skip ? hit.filter(c => !skip.has(c.k)) : hit, top = out.slice(0, 10); shown = top.map(c => c.k);
    if (skip && !out.length && hit.length) { box.innerHTML = ''; return; }
    box.innerHTML = out.length ? `${skip ? `<h3>지금 스캔 후보는 아닌 ${IT}</h3>` : ''}<ul class="my-list">${top.map(row).join('')}</ul>${out.length > 10 ? `<p class="my-sub">${out.length - 10}개 더 있어요. 이름을 더 적어 보세요</p>` : ''}${skip ? '<p class="my-sub">☆를 누르면 저장돼요. <a href="watchlist.html">관심종목에서 차트 보기</a></p>' : ''}` : `<p class="my-sub">${EX}에 상장된 ${IT} ${list.coins.length.toLocaleString()}개 중에 "${esc(q.trim())}"가 없어요. ${oju ? `${at === 'us' ? '국장' : '미장'} 화면에서도` : '다른 거래소 탭에서도'} 찾아보세요.</p>`;
  }
  let wait; const typed = (input, box, skip) => { if (!list) return; results(input.value, box, skip); if (bn && shown.length) { clearTimeout(wait); wait = setTimeout(async () => { await price(); results(input.value, box, skip); }, 400); } };

  function offer() { // 다른 기기에서 가져온 주소
    const s = location.hash.match(/^#my=([\w-]+)$/)?.[1]; if (!s || !root) return; const rows = unpack(s, at), box = root.querySelector('.my-import'); if (!rows.length) return;
    box.hidden = false; box.innerHTML = `<b>다른 기기에서 저장한 ${IT} ${rows.length}개를 가져올까요?</b><p>${rows.slice(0, 8).map(r => esc(by.get(r[0])?.n ?? base(r[0]))).join(', ')}${rows.length > 8 ? ' 등' : ''}. 여기 있는 ${IT}은 지워지지 않아요.</p><button type="button" data-in="1">가져오기</button> <button type="button" data-in="0">안 하기</button>`;
    box.onclick = e => { const b = e.target.closest('[data-in]'); if (!b) return; if (b.dataset.in === '1') { const my = get(MY, {}); for (const [k, m] of rows) my[k] = { ...m, ...my[k] }; put(MY, my); put(PIN, [...new Set([...pins(), ...rows.map(r => r[0])])]); } box.hidden = true; history.replaceState(null, '', location.pathname + location.search); draw(); };
  }

  const input = root?.querySelector('input[type=search]') ?? document.querySelector('#coinSearch, #stockSearch'), box = root?.querySelector('.my-found') ?? find;
  const skip = find ? new Set([...document.querySelectorAll('#scanRows [data-market]')].map(x => x.dataset.market)) : null;
  if (skip && oju) (window.ojuScanData ??= json('scan_data.json')).then(d => { for (const c of d.candidates) skip.add(String(c.market)); if (list) typed(input, box, skip); }).catch(() => {});
  document.addEventListener('click', e => {
    const b = e.target.closest('.my-star');
    if (b) { const k = b.dataset.market; toggle(k, b, e); if (!pins().includes(k)) { const my = get(MY, {}); if (my[k]?.buy == null) { delete my[k]; put(MY, my); } } if (input) results(input.value, box, skip); draw(); }
    else if (e.target.closest('.star, .ojutam-tracker')) setTimeout(draw, 0);
    if (e.target.closest('.my-move')) { const u = `${location.origin}${location.pathname}#my=${pack(mine().map(x => [x.k, x.m]))}`, done = () => { e.target.closest('.my-move').textContent = '주소를 복사했어요. 다른 기기에서 여세요'; }; navigator.clipboard?.writeText(u).then(done, () => prompt('이 주소를 복사해서 다른 기기에서 여세요', u)) ?? prompt('이 주소를 복사해서 다른 기기에서 여세요', u); }
  });
  root?.addEventListener('change', e => { const k = e.target.dataset?.buy; if (!k) return; const my = get(MY, {}), n = ok(parseFloat(e.target.value.replace(/,/g, ''))); my[k] = { ...my[k], buy: n ?? null }; put(MY, my); e.target.blur(); draw(); });
  root?.addEventListener('focusout', () => setTimeout(draw, 200));
  input?.addEventListener('input', () => typed(input, box, skip));
  try {
    if (oju) { if (skip && document.activeElement !== input && !input.value) await new Promise(r => input.addEventListener('focus', r, { once: true })); // 찾을 때만 목록을 받는다
      list = await (await grab('list.json')).json(); globalThis.caches?.keys().then(ks => ks.forEach(k => k.startsWith(`my-${at}-`) && k !== `my-${at}-${list.at}` && caches.delete(k))).catch(() => {});
      list.coins = list.rows.map(stock).map(c => ({ ...c, v: c.s ? { verdict: c.s, price: c.p } : null })); live = Object.fromEntries(list.coins.map(c => [c.k, { p: c.p, r: c.r }])); }
    else { list = await json(new URL(bn ? '../binance/coins/list.json' : 'list.json', import.meta.url)); list.coins = list.coins.map(calm); }
    by = new Map(list.coins.map(c => [c.k, c]));
    if (input) { input.placeholder = root ? `${EX} ${IT} ${list.coins.length.toLocaleString()}개에서 찾기 (예: ${{ kr: '삼성전자, 005930', us: '애플, AAPL' }[at] ?? '리플, XRP'})` : input.placeholder; typed(input, box, skip); }
    offer(); if (root) { stamp(); await price(); await draw(); if (!oju) setInterval(async () => { if (!document.hidden) { await price(); draw(); } }, 6e4); }
  } catch (e) { console.error(e); if (box) box.innerHTML = '<p class="my-sub">목록을 못 받았어요. 잠시 뒤 새로고침해 주세요. 저장한 별표는 그대로 있어요.</p>'; }
}
