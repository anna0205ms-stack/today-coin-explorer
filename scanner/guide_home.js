(()=>{const g=document.querySelector('.gd[data-at]');if(!g)return;const $=i=>document.getElementById(i),C=$('gd-calc'),K='ocotamCalc';
// 오래 열어 둔 화면이나 멈춘 갱신에서 옛 신호를 믿지 않게 한다
let old=false;const age=()=>{if(old||Date.now()-g.dataset.at<=g.dataset.max*36e5)return;old=true;$('gdTitle').textContent='판단 보류';$('gdText').textContent='신호가 오래됐어요. 새로 갱신될 때까지 사고파는 데 쓰지 마세요.';const L=g.querySelector('.gd-light');L.className='gd-light yellow';L.querySelectorAll('.gd-lamp i').forEach(i=>i.classList.toggle('on',i.classList.contains('yellow')));run()};
let save={};try{save=JSON.parse(localStorage.getItem(K))||{}}catch{}
const num=s=>{const t=String(s).replace(/[,\s]/g,'');return /^\d*\.?\d+$|^\d+\.$/.test(t)?+t:NaN},show=x=>x>=1000?Math.round(x).toLocaleString('en-US'):String(+x.toPrecision(5));
const money=(x,c)=>c==='원'?(x>=1e4?Math.round(x/1e4).toLocaleString('en-US')+'만원':Math.round(x).toLocaleString('en-US')+'원'):show(x)+' USDT';
const P=$('gdPick'),M=$('gdMoney'),R=$('gdRisk'),E=$('gdEntry'),S=$('gdStop'),plans=[...g.querySelectorAll('.gd-go')];
P.add(new Option('직접 입력 (원)','원'));P.add(new Option('직접 입력 (USDT)','USDT'));plans.forEach((b,i)=>P.add(new Option(b.dataset.name+' ('+b.dataset.key+')',i)));
const cur=()=>plans[P.value]?plans[P.value].dataset.cur:P.value;let last='원';
const run=()=>{const c=cur(),b=plans[P.value],T=num(M.value),r=num(R.value),e=num(E.value),s=num(S.value),A=$('gdAmount'),W=$('gdWhy');
if(!(T>0)||!(r>0)||!(e>0)||!(s>0)){A.textContent='빈칸을 채워 주세요';W.textContent='숫자만 넣으면 돼요.';return}
if(r>100){A.textContent='비율을 확인해 주세요';W.textContent='100%보다 클 수 없어요.';return}
if(s>=e){A.textContent='가격을 확인해 주세요';W.textContent='틀린 가격은 살 가격보다 낮아야 해요.';return}
const lose=T*r/100,full=lose/((e-s)/e),amt=Math.min(full,T),real=amt*(e-s)/e,cap=full>T?' 계산상 더 살 수 있지만 가진 돈까지만이에요.':'',say='틀린 가격에 팔면 약 '+money(real,c)+'을 잃어요.'+cap;
const why=old?'신호가 오래돼서 지금은 사지 않아요.':C.dataset.block==='1'?'비트코인 신호등이 빨간불이에요.':b&&b.dataset.plan!=='now'?'아직 살 자리가 아니에요.':'';
if(why){A.textContent='지금은 0원';W.textContent=why+' 신호등이 풀리고 '+show(e)+' 근처에서 반전이 확인되면 약 '+money(amt,c)+'. '+say}else{A.textContent='약 '+money(amt,c);W.textContent=say}};
const keep=()=>{save[last]=M.value;save.risk=R.value;try{localStorage.setItem(K,JSON.stringify(save))}catch{}};
const load=()=>{last=cur();$('gdUnit').textContent=last;M.value=save[last]||(last==='원'?'10,000,000':'10,000');R.value=save.risk||'1';const b=plans[P.value];if(b){E.value=show(+b.dataset.entry);S.value=show(+b.dataset.stop)}run()};
P.addEventListener('change',()=>{if(!plans[P.value])E.value=S.value='';load()});[M,R].forEach(x=>x.addEventListener('input',()=>{keep();run()}));[E,S].forEach(x=>x.addEventListener('input',run));
M.addEventListener('blur',()=>{const v=num(M.value);if(v>0){M.value=v.toLocaleString('en-US');keep()}});
g.addEventListener('click',e=>{const x=e.target.closest('[data-gdx]'),b=e.target.closest('.gd-go');
if(x){g.querySelectorAll('[data-gdx]').forEach(q=>q.setAttribute('aria-pressed',String(q===x)));g.querySelectorAll('[data-gdl]').forEach(q=>q.hidden=q.dataset.gdl!==x.dataset.gdx)}
if(b){P.value=plans.indexOf(b);load();C.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth',block:'center'})}});
if(plans.length)P.value=0;load();age();setInterval(age,6e4);document.addEventListener('visibilitychange',age)})();
