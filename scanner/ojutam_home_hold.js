/* 오주탐 "내 보유" — 샀어요 기록, 계획 잠금, 계획 위반 표시, 에이전트 복사 문구.
   위쪽 OH는 화면이 없는 순수 계산(node로 테스트), 아래쪽은 브라우저에서만 도는 화면 코드다.
   기록은 이 기기·이 브라우저의 localStorage에만 저장된다. */
const OH = (() => {
  // cur: false/"krw" 원화 주식, true/"usd" 달러 주식, "ukrw" 원화 코인, "usdt" USDT 코인
  const smart = v => { const a = Math.abs(v), d = a >= 1000 ? 0 : a >= 100 ? 1 : a >= 1 ? 2 : a >= 0.1 ? 4 : a >= 0.01 ? 5 : 6; return Number(v).toLocaleString("en-US", {minimumFractionDigits: 0, maximumFractionDigits: d}); };
  const won = (v, cur) => v == null || isNaN(v) ? "-" : cur === "ukrw" ? smart(v) + "원" : cur === "usdt" ? smart(v) + " USDT" : cur === true || cur === "usd" ? "$" + Number(v).toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2}) : Math.round(v).toLocaleString("en-US") + "원";
  // rule "ma20": 목표가 없이, 산 지 3거래일이 지난 뒤 20일선 아래로 마감하면 판다. days는 최근 거래일(YYYYMMDD) 목록.
  const verdict = (h, px, ma, days = []) => {
    if (h.sold || px == null || isNaN(px)) return "none";
    if (h.rule === "ma20") {
      if (px <= h.stop) return "stop";
      const from = new Date(Date.parse(h.boughtAt) + 324e5).toISOString().slice(0, 10).replace(/-/g, "");
      return ma && px < ma && days.filter(d => d >= from).length > 3 ? "ma" : "ok";
    }
    if (px >= h.target) return "target";
    if (px <= h.stop) return "stop";
    return "ok";
  };
  // 계획(손절·목표)은 이유를 적어야만 바꿀 수 있고, 바꾼 기록은 남는다.
  const changePlan = (h, patch, reason, at) => {
    if (!String(reason || "").trim()) return false;
    (h.changes = h.changes || []).push({at, reason: String(reason).trim(), from: {stop: h.stop, target: h.target}, to: {stop: patch.stop ?? h.stop, target: patch.target ?? h.target}});
    if (patch.stop != null) h.stop = patch.stop;
    if (patch.target != null) h.target = patch.target;
    return true;
  };
  const drift = h => {
    const out = [];
    if (h.planStop != null && h.stop < h.planStop) out.push("손절을 내렸어요");
    if (h.planTarget != null && h.target > h.planTarget) out.push("목표를 올렸어요");
    else if (h.planTarget != null && h.target < h.planTarget) out.push("목표를 낮췄어요");
    return out;
  };
  const sellKind = (h, px, v) => v === "ma" ? "20일선 규칙대로 팔았어요" : h.target && px >= h.target ? "목표에서 팔았어요" : px <= h.stop ? "손절에서 팔았어요" : "계획 밖에서 팔았어요";
  const agentText = (list, day, us, app = "오주탐") => {
    const live = list.filter(h => !h.sold);
    if (!live.length) return "";
    const lines = live.map((h, i) => `${i + 1}) ${h.name} ${h.code} · 매수 ${won(h.buy, h.cur ?? us)} · 손절 ${won(h.stop, h.cur ?? us)} · ${h.rule === "ma20" ? "20일선 아래로 마감하면 매도" : "목표 " + won(h.target, h.cur ?? us)}`);
    return `[${app} 보유 ${day}]\n${lines.join("\n")}\n위 가격에 닿으면 바로 폰 알림으로 알려줘. 손절·목표는 바꾸지 마. 내가 "팔았음"이라고 하면 그 종목은 알림을 끝내.`;
  };
  return {won, verdict, changePlan, drift, sellKind, agentText};
})();

if (typeof module !== "undefined") module.exports = OH;

if (typeof document !== "undefined") (() => {
  const root = document.querySelector(".oh"), box = document.getElementById("oh-hold");
  if (!root || !box) return;
  const us = location.pathname.includes("/ojutam/us/"), cfgCur = root.dataset.cur || "";
  const KEY = root.dataset.holdKey || (us ? "ojutamHoldingsUS" : "ojutamHoldingsKR"), TRACK = root.dataset.holdKey ? "" : us ? "ojutamTradeTrackerUS" : "ojutamTradeTrackerKRX";
  const curOf = h => h.cur || cfgCur || us;
  const day = root.dataset.day || "", prices = (() => { try { return JSON.parse(root.dataset.prices || "{}"); } catch (e) { return {}; } })();
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const load = () => { try { return JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { return {}; } };
  const save = d => { try { localStorage.setItem(KEY, JSON.stringify(d)); } catch (e) {} };
  const num = v => { const n = parseFloat(String(v).replace(/,/g, "")); return isFinite(n) && n > 0 ? n : null; };
  const tv = c => prices[c] && prices[c].tv ? `https://www.tradingview.com/chart/?symbol=${encodeURIComponent(prices[c].tv)}` : `https://www.tradingview.com/chart/?symbol=${us ? "NASDAQ" : "KRX"}%3A${encodeURIComponent(c)}`;
  const px = c => prices[c] ? prices[c].p : null;
  const days = (root.dataset.days || "").split(",").filter(Boolean), state = h => OH.verdict(h, px(h.code), (prices[h.code] || {}).m, days);

  const dlg = document.createElement("dialog");
  dlg.className = "oh-dlg";
  dlg.innerHTML = '<form method="dialog"><h3 id="oh-dt"></h3><p id="oh-dd"></p><div id="oh-df"></div><p id="oh-de" role="alert"></p><div class="oh-dbtn"><button value="cancel" type="button" id="oh-dx">취소</button><button value="ok" id="oh-do">저장</button></div></form>';
  document.body.appendChild(dlg);
  const field = (id, label, val, extra = "") => `<label>${label}<input id="${id}" inputmode="decimal" value="${val ?? ""}" ${extra}></label>`;
  let pending = null;
  const ask = (title, desc, fields, done) => {
    dlg.querySelector("#oh-dt").textContent = title; dlg.querySelector("#oh-dd").textContent = desc;
    dlg.querySelector("#oh-df").innerHTML = fields; dlg.querySelector("#oh-de").textContent = "";
    pending = done; dlg.showModal();
  };
  dlg.querySelector("#oh-dx").onclick = () => dlg.close();
  dlg.querySelector("form").addEventListener("submit", e => {
    if (!pending) return;
    const v = id => (dlg.querySelector("#" + id) || {}).value;
    const err = pending(v);
    if (err) { e.preventDefault(); dlg.querySelector("#oh-de").textContent = err; }
  });

  const toast = msg => {
    let t = document.getElementById("oh-toast");
    if (!t) { t = document.createElement("div"); t.id = "oh-toast"; t.setAttribute("role", "status"); document.body.appendChild(t); }
    t.textContent = msg; t.className = "on"; clearTimeout(t._t); t._t = setTimeout(() => t.className = "", 2200);
  };
  const copy = text => {
    const ok = () => toast("복사했어요. 에이전트 채팅에 붙여넣으세요");
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(ok, () => fallback(text, ok));
    else fallback(text, ok);
  };
  const fallback = (text, ok) => {
    const a = document.createElement("textarea"); a.value = text; a.style.cssText = "position:fixed;opacity:0"; document.body.appendChild(a); a.select();
    try { document.execCommand("copy"); ok(); } catch (e) { toast("복사하지 못했어요. 글자를 길게 눌러 복사하세요"); } a.remove();
  };

  const track = (c, snap) => {
    if (!TRACK) return;
    let t = {}; try { t = JSON.parse(localStorage.getItem(TRACK) || "{}") || {}; } catch (e) {}
    if (!t[c] && snap) t[c] = {snapshot: {...snap, savedAt: new Date().toISOString()}, active: true, bought: true, events: []};
    else if (t[c]) t[c].bought = true;
    try { localStorage.setItem(TRACK, JSON.stringify(t)); } catch (e) {}
  };

  const render = () => {
    const all = load(), live = Object.values(all).filter(h => !h.sold), sold = Object.values(all).filter(h => h.sold).sort((a, b) => b.sold.at.localeCompare(a.sold.at)).slice(0, 5);
    box.hidden = !live.length && !sold.length;
    if (box.hidden) return;
    const rows = live.map(h => {
      const p = px(h.code), v = state(h), dr = OH.drift(h), pnl = p == null ? null : (p / h.buy - 1) * 100;
      const banner = v === "target" ? '<p class="oh-bn t"><b>목표가에 닿았어요.</b> 계획대로 팔 시간이에요. 더 오를 것 같다는 마음이 욕심이에요.</p>'
        : v === "ma" ? '<p class="oh-bn s"><b>20일선 아래로 마감했어요.</b> 다음 거래일 아침에 팔 차례예요.</p>'
        : v === "stop" ? '<p class="oh-bn s"><b>손절가에 닿았어요.</b> 계획대로 정리하세요. 기다리거나 물타기는 계획에 없었어요.</p>' : "";
      const log = (h.changes || []).length ? `<details class="oh-log"><summary>계획을 ${h.changes.length}번 바꿨어요${dr.length ? " · " + dr.join(", ") : ""}</summary>${h.changes.map(c => `<p>${esc(c.at.slice(0, 10))} · 손절 ${OH.won(c.from.stop, curOf(h))}→${OH.won(c.to.stop, curOf(h))} ${c.to.target ? ` · 목표 ${OH.won(c.from.target, curOf(h))}→${OH.won(c.to.target, curOf(h))}` : ""}<br>이유: ${esc(c.reason)}</p>`).join("")}</details>` : "";
      return `<article class="oh-h ${v === "ma" ? "stop" : v}" data-code="${esc(h.code)}"><div class="oh-h1"><div><h3>${esc(h.name)}</h3><span>${esc(h.code)} · 매수 ${OH.won(h.buy, curOf(h))}</span></div><div class="oh-px"><b>${p == null ? "현재가 모름" : OH.won(p, curOf(h))}</b>${pnl == null ? "" : `<span class="${pnl >= 0 ? "up" : "dn"}">${pnl >= 0 ? "+" : ""}${pnl.toFixed(1)}%</span>`}</div></div>${banner}<div class="oh-plan"><span class="dn">🔒 손절 ${OH.won(h.stop, curOf(h))}</span><span class="up">${h.rule === "ma20" ? `🔒 20일선 아래로 마감하면 팔기${(prices[h.code] || {}).m ? ` (지금 ${OH.won(prices[h.code].m, curOf(h))})` : ""}` : `🔒 목표 ${OH.won(h.target, curOf(h))}`}</span></div>${p == null ? `<p class="oh-note">오늘 후보에 없어 현재가를 몰라요. <a href="${tv(h.code)}" target="_blank" rel="noopener">트레이딩뷰에서 확인</a></p>` : ""}${log}<div class="oh-hb"><button type="button" data-h-copy="${esc(h.code)}">에이전트에 복사</button><button type="button" data-h-edit="${esc(h.code)}">계획 바꾸기</button><button type="button" data-h-sell="${esc(h.code)}">팔았어요</button></div></article>`;
    }).join("");
    const hist = sold.length ? `<details class="oh-hist"><summary>최근 판 기록 ${sold.length}건</summary>${sold.map(h => `<p><b>${esc(h.name)}</b> ${OH.won(h.buy, curOf(h))} → ${OH.won(h.sold.px, curOf(h))} (${((h.sold.px / h.buy - 1) * 100).toFixed(1)}%) · ${esc(h.sold.kind)}</p>`).join("")}</details>` : "";
    box.innerHTML = `<div class="oh-head"><div><h2>내 보유 ${live.length}종목</h2><p>가격은 ${esc(day)} 스캔 기준이에요. 지금 가격은 트레이딩뷰에서 확인하세요.</p></div>${live.length > 1 ? '<button type="button" class="oh-all" data-h-copyall>전체 복사</button>' : ""}</div>${rows}${hist}`;
  };

  root.addEventListener("click", e => {
    const b = e.target.closest("[data-buy]");
    if (b) {
      const c = b.dataset.buy, all = load(), ma20 = b.dataset.rule === "ma20";
      if (all[c] && !all[c].sold) { toast("이미 보유 중으로 기록돼 있어요"); return; }
      ask(`${b.dataset.name} 샀어요`, ma20 ? "산 가격과 손절가를 적으세요. 목표가 대신, 20일선 아래로 마감하면 팔라고 알려줘요. 이 규칙은 산 지 3거래일이 지난 뒤부터예요." : "산 가격과 계획(손절·목표)을 적으세요. 저장하면 계획은 잠기고, 바꾸려면 이유를 써야 해요.",
        field("oh-f-buy", "산 가격", b.dataset.px) + field("oh-f-stop", "손절가", b.dataset.stop) + (ma20 ? "" : field("oh-f-tgt", "목표가", b.dataset.target)), v => {
          const buy = num(v("oh-f-buy")), stop = num(v("oh-f-stop")), target = ma20 ? null : num(v("oh-f-tgt"));
          if (!buy || !stop || (!ma20 && !target)) return "칸을 모두 숫자로 적어주세요.";
          if (!(stop < buy && (ma20 || buy < target))) return ma20 ? "손절가는 산 가격보다 낮아야 해요." : "손절가 < 산 가격 < 목표가 순서여야 해요.";
          const d = load(); d[c] = {code: c, name: b.dataset.name, buy, stop, target, planStop: stop, planTarget: target, boughtAt: new Date().toISOString(), changes: [], cur: b.dataset.cur || "", ...(ma20 ? {rule: "ma20"} : {})}; save(d);
          let snap = null; try { snap = JSON.parse((root.querySelector(`[data-home-star="${CSS.escape(c)}"]`) || {dataset: {}}).dataset.snap || "null"); } catch (x) {}
          track(c, snap); render();
        });
      return;
    }
    const cp = e.target.closest("[data-h-copy]"), ca = e.target.closest("[data-h-copyall]"), ed = e.target.closest("[data-h-edit]"), sl = e.target.closest("[data-h-sell]");
    const all = load();
    if (cp) copy(OH.agentText([all[cp.dataset.hCopy]].filter(Boolean), day, cfgCur || us, root.dataset.app || undefined));
    else if (ca) copy(OH.agentText(Object.values(all), day, cfgCur || us, root.dataset.app || undefined));
    else if (ed) {
      const h = all[ed.dataset.hEdit]; if (!h) return;
      ask(`${h.name} 계획 바꾸기`, "손절·목표를 바꾸려면 이유를 꼭 적어야 해요. 바꾼 기록은 남아요.", field("oh-f-stop", "손절가", h.stop) + (h.rule === "ma20" ? "" : field("oh-f-tgt", "목표가", h.target)) + '<label>바꾸는 이유<input id="oh-f-why" placeholder="예: 실적 발표로 구조가 바뀜"></label>', v => {
        const stop = num(v("oh-f-stop")), target = h.rule === "ma20" ? null : num(v("oh-f-tgt"));
        if (!stop || !(stop < h.buy) || (h.rule !== "ma20" && !(target && h.buy < target))) return "손절가 < 산 가격 < 목표가 순서의 숫자여야 해요.";
        if (!OH.changePlan(h, {stop, target}, v("oh-f-why"), new Date().toISOString())) return "이유를 적어야 바꿀 수 있어요.";
        const d = load(); d[h.code] = h; save(d); render();
      });
    } else if (sl) {
      const h = all[sl.dataset.hSell]; if (!h) return;
      ask(`${h.name} 팔았어요`, "판 가격을 적으면 계획대로 팔았는지 기록돼요.", field("oh-f-sell", "판 가격", px(h.code) ?? ""), v => {
        const p = num(v("oh-f-sell")); if (!p) return "판 가격을 숫자로 적어주세요.";
        h.sold = {px: p, at: new Date().toISOString(), kind: OH.sellKind(h, p, state(h))}; const d = load(); d[h.code] = h; save(d); render();
      });
    }
  });
  render();
})();
