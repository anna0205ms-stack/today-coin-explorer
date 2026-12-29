// 화면에 내보내는 가격 자리의 앞뒤를 맞춘다. 지지선은 지금 가격보다 아래, 틀린 가격은 지키는 저점보다 아래여야 한다.
const BUY = 0.15, SELL = 0.7; // engine.mjs RULES.buy / RULES.sell 과 같아야 한다

const copy = v => ({ ...v, box: v.box ? { ...v.box } : v.box, sup: v.sup ? { ...v.sup } : v.sup });

export function supportRole(v) {
  const price = v?.price, sup = v?.sup, box = v?.box;
  if (!sup || price == null || sup.top == null || sup.bottom == null) return null;
  if (price < sup.bottom) return 'broken';
  if (sup.top >= price) return 'testing';
  if (box && !box.ended && box.top != null && sup.top > box.top) return 'resistance';
  return 'support';
}

export function protectedLow(v) {
  const price = v?.price, role = supportRole(v);
  if ((role === 'support' || role === 'testing') && v.sup.bottom < price) return v.sup.bottom;
  if (v?.box && !v.box.ended && v.box.bottom != null) return v.box.bottom;
  return null;
}

export function alignLevels(v) {
  if (!v || v.price == null) return v;
  const out = copy(v), price = out.price, box = out.box;
  if (out.sup) out.sup.role = supportRole(out);

  if (box && !box.ended && box.top != null && box.bottom != null) {
    const span = box.top - box.bottom, boxBuy = box.bottom + span * BUY;
    if (out.sell != null && out.buy != null && out.buy >= out.sell) out.buy = boxBuy;
    if (out.buy != null && out.buy > box.top) out.buy = boxBuy;
    if (out.sell != null && out.buy != null && out.buy >= out.sell) out.sell = box.bottom + span * SELL;
  }

  const floor = protectedLow(out);
  if (out.bad != null && floor != null && out.bad >= floor) out.bad = floor * 0.995;
  if (out.bad != null && out.bad >= price) out.bad = null;

  const issues = levelIssues(out);
  if (issues.includes('support>=price') || issues.includes('support>high')) out.sup = out.sup ? { ...out.sup, hide: true } : out.sup;
  if (issues.includes('stop>=low') || issues.includes('stop>=price')) out.bad = null;
  if (issues.includes('buy>=sell') || issues.includes('buy>high')) { out.buy = null; }
  return out;
}

export function shown(v) {
  const price = v?.price ?? null, box = v?.box ?? null, role = v?.sup?.hide ? null : supportRole(v);
  const ended = !!box?.ended;
  let support = null, supportLabel = null, supportRange = null;
  if (role === 'support') { support = v.sup.top; supportLabel = '지지선'; }
  else if (role === 'testing') { support = v.sup.bottom < price ? v.sup.bottom : null; supportLabel = support != null ? '지지선' : null; supportRange = [v.sup.bottom, v.sup.top]; }
  else if (role === 'broken') { supportLabel = '깨진 지지'; support = v.sup.top; }
  else if (role === 'resistance') { supportLabel = '저항'; support = v.sup.top; }
  const low = box?.bottom ?? null, high = box?.top ?? null;
  return {
    price, role, ended,
    support, supportLabel, supportRange,
    low, high,
    lowLabel: ended ? '예전 저점' : '저점',
    highLabel: ended ? '예전 고점' : '고점',
    stop: v?.bad ?? null,
    buy: box && !ended ? v?.buy ?? null : null,
    sell: box && !ended ? v?.sell ?? null : null,
    floor: protectedLow({ ...v, sup: v?.sup?.hide ? null : v?.sup }),
  };
}

export function levelIssues(v) {
  const d = shown(v), issues = [];
  if (d.supportLabel === '지지선' && d.support != null && d.price != null && d.support >= d.price) issues.push('support>=price');
  if (d.supportLabel === '지지선' && d.support != null && d.high != null && !d.ended && d.support > d.high) issues.push('support>high');
  if (d.stop != null && d.price != null && d.stop >= d.price) issues.push('stop>=price');
  if (d.stop != null && d.floor != null && d.stop >= d.floor) issues.push('stop>=low');
  if (d.stop != null && d.low != null && !d.ended && d.stop >= d.low) issues.push('stop>=low');
  if (d.buy != null && d.sell != null && d.buy >= d.sell) issues.push('buy>=sell');
  if (d.buy != null && d.high != null && !d.ended && d.buy > d.high) issues.push('buy>high');
  if (d.sell != null && d.low != null && !d.ended && d.sell < d.low) issues.push('sell<low');
  return [...new Set(issues)];
}
