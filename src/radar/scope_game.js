{
const G = JSON.parse(document.getElementById('game-data').textContent);
const $ = s => document.querySelector(s);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const fmt = n => Math.round(n).toLocaleString('en-GB');
const t = n => `${fmt(n)} t`;
const tonnes = a => a.amount * a.factor / 1000;
const SCOPE = {1: 'Scope 1', 2: 'Scope 2', 3: 'Scope 3'};
const SUB = {1: 'Direct: sources you own or control', 2: 'Bought electricity, heat, steam and cooling', 3: 'Everything else in the value chain'};
const ACTS = G.activities, OPTS = G.actions;
const POSS = G.company.endsWith('s') ? `${G.company}'` : `${G.company}'s`;
const GRID = (ACTS.find(a => a.electricity) || {factor: 0}).factor;
const MAX = {1: ACTS.length * 3, 2: 32, 3: 32};  // 12 x 3 + (3 x 8 + 8) + 32 = 100
const game = $('#game');
const CALM = matchMedia('(prefers-reduced-motion: reduce)').matches;
// 48x48 line icons, drawn in the current text colour
const ICON = {
  gas: '<path d="M24 5c3 7 12 11 12 22a12 12 0 0 1-24 0c0-6 3-9 6-13 1 4 3 6 5 6-1-6 0-10 1-15z"/><path d="M24 43c-4 0-6-3-6-6 0-3 3-5 4-8 1 2 3 3 4 3 1 2 4 3 4 5 0 3-2 6-6 6z"/>',
  diesel: '<path d="M4 33V15h25v18"/><path d="M29 20h8l7 7v6h-4"/><path d="M17 33h14"/><circle cx="12" cy="34" r="4"/><circle cx="35" cy="34" r="4"/><path d="M33 20v7h11"/>',
  fridge: '<rect x="12" y="4" width="22" height="36" rx="3"/><path d="M12 17h22M17 9v4M17 22v6"/><path d="M38 34c0 2 1.5 3 3 3s3-1 3-3-3-5-3-5-3 3-3 5zM40 18c0 1.5 1 2.4 2 2.4s2-.9 2-2.4-2-3.6-2-3.6-2 2.1-2 3.6z"/>',
  power: '<path d="M27 4L11 27h12l-3 17 17-24H25z"/>',
  ev: '<rect x="8" y="6" width="18" height="36" rx="3"/><path d="M4 42h26"/><path d="M19 13l-5 8h6l-3 7"/><path d="M26 16h6a4 4 0 0 1 4 4v14a3 3 0 0 0 6 0V20l-4-6"/>',
  heat: '<rect x="6" y="24" width="36" height="16" rx="3"/><path d="M14 24v16M22 24v16M30 24v16"/><path d="M14 6c-3 4 3 7 0 12M24 6c-3 4 3 7 0 12M34 6c-3 4 3 7 0 12"/>',
  beans: '<ellipse cx="24" cy="24" rx="12" ry="18" transform="rotate(35 24 24)"/><path d="M15 34c6-5 2-11 9-15s7-6 9-9"/>',
  milk: '<path d="M16 4h16v6l6 8v26H10V18l6-8z"/><path d="M16 10h16M10 22h28"/><path d="M18 32c2-3 5-3 6 0s4 3 6 0"/>',
  cups: '<path d="M10 14h28l-4 30H14z"/><path d="M8 8h32v6H8z"/><path d="M13 26h22M14 34h20"/>',
  ship: '<path d="M4 30h40l-5 9H10z"/><path d="M10 30V20h9v10M19 30V14h9v16M28 30V22h8v8"/><path d="M4 44c3-2 5-2 8 0s5 2 8 0 5-2 8 0 5 2 8 0 5-2 8 0"/>',
  commute: '<rect x="8" y="6" width="32" height="30" rx="5"/><path d="M8 22h32M8 14h32"/><circle cx="15" cy="29" r="2"/><circle cx="33" cy="29" r="2"/><path d="M13 36v6M35 36v6"/>',
  parcels: '<path d="M6 15l18-9 18 9v20l-18 9-18-9z"/><path d="M6 15l18 9 18-9M24 24v20M15 10l18 9v7"/>',
  farms: '<path d="M24 44V22"/><path d="M24 30c-9 0-13-6-13-13 8 0 13 5 13 13zM24 24c0-9 5-15 14-15 0 9-5 15-14 15z"/><path d="M8 44h32"/>',
  oat: '<path d="M24 44V8"/><path d="M24 14c-5-1-7-5-7-8 4 0 7 3 7 8zM24 22c-5-1-7-5-7-8 4 0 7 3 7 8zM24 30c-5-1-7-5-7-8 4 0 7 3 7 8zM24 18c5-1 7-5 7-8-4 0-7 3-7 8zM24 26c5-1 7-5 7-8-4 0-7 3-7 8z"/>',
  ppa: '<circle cx="24" cy="12" r="5"/><path d="M24 2v2M14 12h-2M36 12h-2M17 5l1.5 1.5M31 5l-1.5 1.5"/><path d="M8 40l6-16h20l6 16z"/><path d="M11 32h26M20 24l-2 16M28 24l2 16"/><path d="M24 40v5"/>',
  recs: '<rect x="5" y="8" width="38" height="26" rx="3"/><path d="M12 16h16M12 22h12"/><circle cx="34" cy="24" r="5"/><path d="M31 28l-2 12 5-3 5 3-2-12"/>',
  reuse: '<path d="M13 16h22l-3 26H16z"/><path d="M11 10h26v6H11z"/><path d="M19 30a5 5 0 1 0 5-5h-2"/><path d="M23 22l-2 3 3 2"/>',
  heatrec: '<path d="M10 22a14 14 0 0 1 25-8M38 26a14 14 0 0 1-25 8"/><path d="M36 6v9h-9M12 42v-9h9"/><path d="M24 17c2 3 5 5 5 9a5 5 0 0 1-10 0c0-2 1-3 2-5 1 1 2 2 3 2 0-2 0-4 0-6z"/>',
  evans: '<path d="M4 33V15h25v18"/><path d="M29 20h8l7 7v6h-4"/><path d="M17 33h14"/><circle cx="12" cy="34" r="4"/><circle cx="35" cy="34" r="4"/><path d="M18 18l-4 6h5l-3 5"/>',
  leaks: '<path d="M30 6a10 10 0 0 0-9 14L7 34a4 4 0 0 0 6 6l14-14a10 10 0 0 0 14-9l-6 6-6-2-2-6 6-6c-1-1-2-1-3-1z"/>',
  offsets: '<path d="M24 44V30"/><path d="M24 6l-12 16h7l-9 10h28l-9-10h7z"/><circle cx="37" cy="38" r="6"/><path d="M37 35v6M35 38h4"/>',
};
const ACTION_ICON = {cups: 'reuse'};
function icon(name, cls) {
  const w = document.createElement('span'); w.className = 'ic ' + (cls || '');
  w.innerHTML = `<svg viewBox="0 0 48 48" aria-hidden="true" focusable="false">${ICON[name] || ICON.parcels}</svg>`;
  return w;
}
const lastW = {};
function grow(seg, key, pct) {
  if (CALM) { seg.style.width = pct + '%'; return; }
  seg.style.width = (lastW[key] ?? 0) + '%';
  requestAnimationFrame(() => requestAnimationFrame(() => { seg.style.width = pct + '%'; }));
  lastW[key] = pct;
}
let shown = 0, tick = 0;
function countTo(node, to) {
  if (CALM || to === shown) { tick++; node.textContent = `${to}`; shown = to; return; }
  const from = shown, t0 = performance.now(), me = ++tick; shown = to;
  const step = now => { if (me !== tick) return; const k = Math.min(1, (now - t0) / 600); node.textContent = `${Math.round(from + (to - from) * (1 - (1 - k) ** 3))}`; if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
function popPoints(n) {
  if (!n || CALM) return;
  const f = $('#f-score'), b = el('span', 'pop', `+${n}`);
  f.parentElement.append(b); setTimeout(() => b.remove(), 1100);
}

let S;
function reset() {
  S = {round: 1, i: 0, sorted: {}, r1: 0, calc: {}, r2: 0, guess: null, picks: new Set(), r3: 0, done: false};
}

// ---------- shared pieces ----------
function totals(picks) {
  const by = {1: 0, 2: 0, 3: 0}; let elec = 0, heat2 = 0;
  for (const a of ACTS) { const v = tonnes(a); by[a.scope] += v; if (a.electricity) elec += v; }
  heat2 = by[2] - elec;
  let offsets = 0, zero = false, flags = 0, spent = 0;
  for (const o of OPTS) {
    if (!picks || !picks.has(o.id)) continue;
    spent += o.cost; by[1] += o.s1 || 0; by[3] += o.s3 || 0;
    elec += (o.electricity_kwh || 0) * GRID / 1000;
    offsets += o.offsets || 0; if (o.zero_electricity) zero = true; if (o.flag) flags++;
  }
  const s2loc = heat2 + elec, s2mkt = heat2 + (zero ? 0 : elec);
  return {s1: by[1], s2: s2mkt, s2loc, s3: by[3], total: by[1] + s2mkt + by[3], offsets, flags, spent};
}
const BASE = totals(null);

function bar(tt, label) {
  const wrap = el('div', 'g-bar');
  if (label) wrap.append(el('p', 'g-bar-l', label));
  const row = el('div', 'g-bar-row'), track = el('div', 'g-track');
  track.setAttribute('role', 'img');
  track.setAttribute('aria-label', `${label ? label + ': ' : ''}Scope 1 ${t(tt.s1)}, Scope 2 ${t(tt.s2)}, Scope 3 ${t(tt.s3)}`);
  for (const k of [1, 2, 3]) {
    const v = tt['s' + k], seg = el('span', `seg s${k}`);
    grow(seg, `${label}|${k}`, Math.max(0, v) / BASE.total * 100);
    track.append(seg);
  }
  row.append(track, el('b', null, t(tt.total)));
  wrap.append(row);
  return wrap;
}
function legend(tt) {
  const ul = el('ul', 'g-legend');
  for (const k of [1, 2, 3]) {
    const li = el('li'); li.append(el('i', `sw s${k}`), el('span', null, `${SCOPE[k]} `), el('b', null, t(tt['s' + k])),
      el('span', 'm', ` · ${Math.round(tt['s' + k] / tt.total * 100)}%`));
    ul.append(li);
  }
  return ul;
}
function head(n, title, text) {
  const h = el('div', 'g-head');
  h.append(el('p', 'group', n ? `Round ${n} of 3` : 'Results'));
  const h2 = el('h2', null, title); h2.tabIndex = -1; h2.id = 'g-title';
  h.append(h2);
  if (text) h.append(el('p', 'short', text));
  return h;
}
function btn(text, cls, fn) { const b = el('button', cls || 'g-btn', text); b.type = 'button'; b.addEventListener('click', fn); return b; }
function score() { return S.r1 + S.r2 + S.r3; }
function updateFigs() {
  $('#f-round').textContent = S.done ? 'Done' : `${S.round} of 3`;
  countTo($('#f-score'), score());
  [S.r1, S.r2, S.r3].forEach((v, k) => {
    $(`#sb-f${k + 1}`).style.width = `${v}%`;  // one point = 1% of the track, so the badge marks line up
    $(`#sb-${k + 1}`).textContent = `${v} / ${MAX[k + 1]}`;
  });
  $('#sb-total').textContent = score();
  $('#sb-track').setAttribute('aria-label', `${score()} of 100 points: sorting ${S.r1} of ${MAX[1]}, maths ${S.r2} of ${MAX[2]}, cutting ${S.r3} of ${MAX[3]}`);
  const sorted = Object.keys(S.sorted).length;
  $('#f-inv').textContent = S.round === 1 ? `${sorted} of ${ACTS.length}` : t(S.round === 3 || S.done ? totals(S.picks).total : BASE.total);
  $('#f-inv-l').textContent = S.round === 1 ? 'Activities sorted' : S.round === 3 || S.done ? 'Footprint after plan' : 'Total footprint';
  $('#restart').parentElement.style.display = !score() && !Object.keys(S.sorted).length ? 'none' : '';
  document.querySelectorAll('.g-steps li:not(.restart)').forEach((li, k) => {
    const n = k + 1, cur = S.done ? 4 : S.round;
    li.classList.toggle('on', n === cur); li.classList.toggle('past', n < cur);
    if (n === cur) li.setAttribute('aria-current', 'step'); else li.removeAttribute('aria-current');
  });
}
function show(nodes, focus) {
  game.replaceChildren(...nodes); updateFigs();
  if (focus) { const h = $('#g-title'); h.focus({preventScroll: true}); $('.g-steps').scrollIntoView({block: 'start'}); }
}

// ---------- round 1: sort ----------
function round1(focus) {
  const a = ACTS[S.i], answered = S.sorted[a.id];
  const card = el('div', 'g-card' + (answered ? '' : ' enter') + (answered && answered !== a.scope ? ' shake' : ''));
  const top = el('div', 'g-card-top');
  const txt = el('div'); txt.append(el('p', 'g-count', `Activity ${S.i + 1} of ${ACTS.length}`), el('h3', null, a.name), el('p', 'g-detail', a.detail));
  top.append(icon(a.id, 'big' + (answered ? ` s${a.scope} done` : '')), txt);
  const dots = el('div', 'g-dots'); dots.setAttribute('aria-hidden', 'true');
  ACTS.forEach((x, j) => dots.append(el('i', S.sorted[x.id] ? (S.sorted[x.id] === x.scope ? 'ok' : 'no') : j === S.i ? 'cur' : '')));
  card.append(dots, top);
  const pick = el('div', 'g-pick'); pick.setAttribute('role', 'group'); pick.setAttribute('aria-label', 'Which scope?');
  for (const k of [1, 2, 3]) {
    const b = btn('', `g-scope s${k}`, () => answer(k));
    b.append(el('b', null, SCOPE[k]), el('span', null, SUB[k]));
    if (answered) { b.disabled = true; if (k === a.scope) b.classList.add('right'); if (k === answered && k !== a.scope) b.classList.add('wrong'); }
    pick.append(b);
  }
  card.append(pick);
  const fb = el('div', 'g-fb'); fb.setAttribute('role', 'status');
  if (answered) {
    const ok = answered === a.scope;
    fb.classList.add(ok ? 'ok' : 'no');
    fb.append(el('p', 'g-verdict', ok ? `Right: ${SCOPE[a.scope]}. +3 points` : `Not quite. It's ${SCOPE[a.scope]}.`), el('p', null, a.why));
    if (a.category) fb.append(el('p', 'm', `GHG Protocol ${a.category}.`));
    const last = S.i === ACTS.length - 1;
    const nb = btn(last ? 'Next round: do the maths' : 'Next activity', 'g-btn primary', () => {
      if (last) { S.round = 2; round2(true); } else { S.i++; round1(true); }
    });
    fb.append(nb);
  }
  card.append(fb);
  const buckets = el('div', 'g-buckets');
  for (const k of [1, 2, 3]) {
    const col = el('div', `g-bucket s${k}`), items = ACTS.filter(x => S.sorted[x.id]);
    col.append(el('h4', null, SCOPE[k]));
    const ul = el('ul');
    for (const x of items.filter(x => x.scope === k)) {
      const li = el('li', (S.sorted[x.id] === x.scope ? '' : 'miss') + (x.id === a.id ? ' new' : ''));
      li.append(icon(x.id, 'sm'), el('span', null, x.name));
      if (S.sorted[x.id] !== x.scope) li.append(el('span', 'sr', ' (you said ' + SCOPE[S.sorted[x.id]] + ')'));
      ul.append(li);
    }
    if (!ul.children.length) ul.append(el('li', 'empty-b', 'Nothing yet'));
    col.append(ul); buckets.append(col);
  }
  const keys = el('p', 'g-keys m', 'Tip: press 1, 2 or 3 to answer, and Enter for the next one.');
  show([head(1, 'Sort the inventory', `Put each of ${POSS} activities into the right scope. Ask: does the company own or control the source? If not, is it energy the company bought?`),
    el('div', 'g-sort', null), keys], focus);
  const wrap = $('.g-sort'); wrap.append(card, buckets);
  if (answered && focus !== false) { const n = card.querySelector('.g-fb .g-btn'); n && n.focus({preventScroll: true}); }
}
function answer(k) {
  const a = ACTS[S.i]; if (S.sorted[a.id]) return;
  S.sorted[a.id] = k; if (k === a.scope) { S.r1 += 3; popPoints(3); }
  round1(false);
  const n = game.querySelector('.g-fb .g-btn'); n && n.focus({preventScroll: true});
}

// ---------- round 2: measure ----------
function round2(focus) {
  const rows = el('div', 'g-rows');
  const hdr = el('div', 'g-row g-row-h');
  ['Activity', 'Activity data', 'Emission factor', 'Emissions'].forEach(h => hdr.append(el('span', null, h)));
  rows.append(hdr);
  for (const a of ACTS) {
    const r = el('div', 'g-row' + (a.calc ? ' calc' : ''));
    const name = el('div', 'g-a'); const nt = el('div');
    nt.append(el('i', `tag s${a.scope}`, SCOPE[a.scope]), el('span', null, a.name));
    name.append(icon(a.id, `sm s${a.scope}`), nt);
    const amt = el('div', 'g-n'); amt.append(el('span', 'lab', 'Activity data: '), `${fmt(a.amount)} ${a.unit}`);
    const fac = el('div', 'g-n'); fac.append(el('span', 'lab', 'Emission factor: '), `× ${a.factor.toLocaleString('en-GB')} ${a.factor_unit}`);
    const res = el('div', 'g-res');
    const c = S.calc[a.id];
    if (!a.calc || (c && c.done)) {
      res.append(el('span', 'lab', 'Emissions: '), el('b', null, t(tonnes(a))));
      if (c && c.done) res.append(el('span', c.pts ? 'ok-t' : 'm', c.pts ? ` +${c.pts}` : ' (shown)'));
    } else {
      const id = `in-${a.id}`, lab = el('label', 'lab-in', 'Your answer, in tonnes CO2e'); lab.htmlFor = id;
      const inp = el('input'); inp.id = id; inp.inputMode = 'decimal'; inp.autocomplete = 'off'; inp.placeholder = 'tonnes';
      const go = btn('Check', 'g-btn primary sm', () => check(a, inp));
      inp.addEventListener('keydown', e => { if (e.key === 'Enter') check(a, inp); });
      const giveup = btn('Show me', 'g-link', () => { S.calc[a.id] = {done: true, pts: 0, tries: (c && c.tries) || 0}; round2(false); afterCalc(); });
      const line = el('div', 'g-in'); line.append(inp, go, giveup);
      res.append(lab, line);
      const fb = el('p', 'g-hint'); fb.id = `fb-${a.id}`; fb.setAttribute('role', 'status');
      if (c && c.msg) fb.textContent = c.msg;
      res.append(fb);
    }
    r.append(name, amt, fac, res);
    rows.append(r);
  }
  const formula = el('div', 'g-formula');
  formula.append(el('p', 'f', 'Emissions = activity data × emission factor'),
    el('p', 'm', 'Factors are in kilograms of CO2e, so divide by 1,000 to get tonnes. Work out the three highlighted rows: one from each scope. A calculator is fine.'));
  const nodes = [head(2, 'Do the maths', 'Most corporate footprints are built this way: take a quantity from the company\'s records, and multiply by an emission factor from a published database.'),
    formula, rows, el('div', 'g-reveal')];
  show(nodes, focus);
  afterCalc(true);
}
function check(a, inp) {
  const v = parseFloat(String(inp.value).replace(/[,\s]/g, '').replace(/t$/i, ''));
  const want = tonnes(a), c = S.calc[a.id] || (S.calc[a.id] = {tries: 0});
  if (!isFinite(v)) { c.msg = 'Type a number of tonnes, like 250.'; }
  else {
    c.tries++;
    const ratio = v / want;
    if (Math.abs(ratio - 1) <= 0.02) {
      c.done = true; c.pts = c.tries === 1 ? 8 : 4; S.r2 += c.pts; popPoints(c.pts);
    } else if (Math.abs(ratio / 1000 - 1) <= 0.02) c.msg = 'Close! That is in kilograms. Divide by 1,000 to get tonnes.';
    else if (Math.abs(ratio * 1000 - 1) <= 0.02) c.msg = 'Too small by 1,000: the factor is already in kilograms, so divide by 1,000 once.';
    else c.msg = ratio > 1 ? 'Too high. Multiply the activity data by the factor, then divide by 1,000.' : 'Too low. Multiply the activity data by the factor, then divide by 1,000.';
  }
  round2(false);
  if (!c.done) { const i = $(`#in-${a.id}`); i && i.focus(); } else afterCalc();
}
function afterCalc(initial) {
  const box = $('.g-reveal'); if (!box) return;
  const all = ACTS.filter(a => a.calc).every(a => S.calc[a.id] && S.calc[a.id].done);
  box.replaceChildren();
  if (!all) return;
  const share = Math.round(BASE.s3 / BASE.total * 100);
  if (S.guess == null) {
    const q = el('div', 'g-guess');
    q.append(el('h3', null, 'Before you see the total: what share of the footprint is Scope 3?'));
    const lab = el('label', null, 'Your guess'); lab.htmlFor = 'guess';
    const r = el('input'); r.type = 'range'; r.min = 0; r.max = 100; r.step = 1; r.value = 40; r.id = 'guess';
    const out = el('output', null, '40%'); out.htmlFor = 'guess';
    r.addEventListener('input', () => out.textContent = `${r.value}%`);
    const line = el('div', 'g-range'); line.append(r, out);
    q.append(lab, line, btn('Lock in my guess', 'g-btn primary', () => {
      S.guess = +r.value; const d = Math.abs(S.guess - share);
      const gp = d <= 5 ? 8 : d <= 10 ? 5 : d <= 20 ? 2 : 0; S.r2 += gp; popPoints(gp); afterCalc(); $('.g-reveal h3').focus();
    }));
    box.append(q);
    if (!initial) r.focus();
    updateFigs();
    return;
  }
  const d = Math.abs(S.guess - share), pts = d <= 5 ? 8 : d <= 10 ? 5 : d <= 20 ? 2 : 0;
  const h = el('h3', null, `${POSS} footprint: ${t(BASE.total)} CO2e`); h.tabIndex = -1;
  box.append(h, waffle(), legend(BASE), topSources());
  const fb = el('div', 'g-fb ' + (pts >= 5 ? 'ok' : 'no')); fb.setAttribute('role', 'status');
  fb.append(el('p', 'g-verdict', `Scope 3 is ${share}%. You guessed ${S.guess}%. ${pts ? '+' + pts + ' points' : 'No points this time'}.`),
    el('p', null, 'That is typical: for many companies the value chain is more than 70% of the total. Here, the coffee beans alone outweigh everything Harbour burns or buys as energy, which is why Scope 3 is where the big cuts are, and also the hardest part to measure.'));
  fb.append(btn('Next round: cut the footprint', 'g-btn primary', () => { S.round = 3; round3(true); }));
  box.append(fb);
  updateFigs();
}

function waffle() {
  // one tile = 100 t, grouped by scope, then by activity
  const fig = el('figure', 'g-waffle'), grid = el('div', 'tiles');
  grid.setAttribute('role', 'img');
  grid.setAttribute('aria-label', `Each tile is 100 tonnes: Scope 1 ${t(BASE.s1)}, Scope 2 ${t(BASE.s2)}, Scope 3 ${t(BASE.s3)}`);
  let n = 0;
  for (const k of [1, 2, 3]) {
    const count = Math.round(BASE['s' + k] / 100);
    for (let j = 0; j < count; j++) {
      const tile = el('i', `s${k}`); if (!CALM) tile.style.animationDelay = `${n * 4}ms`;
      grid.append(tile); n++;
    }
  }
  fig.append(grid, el('figcaption', 'm sm', 'Each square is 100 tonnes of CO2e.'));
  return fig;
}
function topSources() {
  const list = el('ol', 'g-top'), rows = [...ACTS].sort((x, y) => tonnes(y) - tonnes(x)).slice(0, 3);
  for (const a of rows) {
    const li = el('li'); const share = tonnes(a) / BASE.total * 100;
    const meter = el('span', 'mt'); const fill = el('span', `fill s${a.scope}`); meter.append(fill);
    grow(fill, 'top|' + a.id, share);
    const tx = el('span', 'tx'); tx.append(el('b', null, a.name), el('span', 'm', ` ${t(tonnes(a))} · ${Math.round(share)}%`));
    li.append(icon(a.id, `sm s${a.scope}`), tx, meter); list.append(li);
  }
  const w = el('div', 'g-topw'); w.append(el('p', 'g-bar-l', 'Biggest sources'), list);
  return w;
}

// ---------- round 3: cut ----------
function round3(focus) {
  const target = BASE.total * G.target_pct / 100;
  const grid = el('div', 'g-opts');
  for (const o of OPTS) {
    const on = S.picks.has(o.id);
    const card = el('div', 'g-opt' + (on ? ' on' : ''));
    const b = btn('', 'g-toggle', () => toggle(o));
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    const top = el('span', 'g-opt-top'); top.append(icon(ACTION_ICON[o.id] || o.id, 'md'), el('b', null, o.name), el('span', 'cost', `$${fmt(o.cost)}k`));
    b.append(top, el('span', 'g-detail', o.detail), el('span', 'g-mark', on ? 'In the plan' : 'Add to plan'));
    if (S.done) b.disabled = true;
    card.append(b);
    if (on) {
      const fb = el('div', 'g-opt-fb'); fb.setAttribute('role', 'status');
      fb.append(el('p', 'eff', effect(o)), el('p', null, o.note));
      if (o.flag) fb.append(el('p', 'flag', o.flag));
      card.append(fb);
    }
    grid.append(card);
  }
  const tt = totals(S.picks), cut = BASE.total - tt.total, left = G.budget - tt.spent;
  const side = el('aside', 'g-plan'); side.setAttribute('aria-label', 'Your plan');
  side.append(el('h3', null, 'Your plan'));
  const dl = el('dl');
  const row = (k, v, cls) => { dl.append(el('dt', null, k)); dl.append(el('dd', cls || null, v)); };
  row('Budget left', `$${fmt(left)}k of $${fmt(G.budget)}k`, left < 0 ? 'bad' : '');
  row('Cut so far', `${t(cut)} · ${(cut / BASE.total * 100).toFixed(1)}%`, cut >= target ? 'good' : '');
  row('Board target', `${G.target_pct}% · ${t(target)}`);
  side.append(dl, bar(BASE, 'This year'), bar(tt, 'With your plan'));
  const meta = el('p', 'm sm', `Scope 2 is shown market-based. Location-based: ${t(tt.s2loc)}.` + (tt.offsets ? ` Credits held: ${fmt(tt.offsets)} t, reported separately.` : ''));
  side.append(meta);
  const go = btn('Present the plan to the board', 'g-btn primary', () => submit());
  if (left < 0) { go.disabled = true; side.append(el('p', 'bad sm', 'Over budget: drop something first.')); }
  if (!S.picks.size) go.disabled = true;
  side.append(go);
  const board = el('div', 'g-board');
  show([head(3, 'Cut the footprint', `The board has approved $${fmt(G.budget)}k and wants a ${G.target_pct}% cut by next year. Pick the projects. Each one shows what it really changes as you add it.`),
    el('div', 'g-cut'), board], focus);
  $('.g-cut').append(grid, side);
}
function effect(o) {
  const parts = [];
  if (o.s1) parts.push(`${o.s1 < 0 ? '−' : '+'}${fmt(Math.abs(o.s1))} t Scope 1`);
  if (o.electricity_kwh) parts.push(`+${fmt(o.electricity_kwh * GRID / 1000)} t Scope 2 (charging)`);
  if (o.zero_electricity) parts.push(`Bought electricity counts as 0 t (market-based)`);
  if (o.s3) parts.push(`${o.s3 < 0 ? '−' : '+'}${fmt(Math.abs(o.s3))} t Scope 3`);
  if (o.offsets) parts.push('0 t change to your inventory');
  return parts.join(' · ');
}
function toggle(o) {
  if (S.picks.has(o.id)) S.picks.delete(o.id);
  else { S.picks.add(o.id); (o.excludes || []).forEach(x => S.picks.delete(x)); }
  const y = window.scrollY; round3(false); window.scrollTo(0, y);
  const b = [...document.querySelectorAll('.g-toggle')][OPTS.indexOf(o)]; b && b.focus({preventScroll: true});
}
function submit() {
  const tt = totals(S.picks), target = BASE.total * G.target_pct / 100, cut = BASE.total - tt.total;
  S.r3 = Math.max(0, Math.min(24, Math.round(24 * cut / target))) + Math.max(0, 8 - 4 * tt.flags);
  S.done = true; results(true);
}

// ---------- results ----------
function results(focus) {
  const tt = totals(S.picks), target = BASE.total * G.target_pct / 100, cut = BASE.total - tt.total, total = score();
  const rank = total >= 85 ? 'Ready for the audit' : total >= 60 ? 'A solid first inventory' : 'Back to the spreadsheet';
  const big = el('div', 'g-score');
  const tier = total >= 85 ? 'gold' : total >= 60 ? 'silver' : 'bronze';
  const badge = el('div', `g-badge ${tier}`);
  badge.innerHTML = '<svg viewBox="0 0 120 150" aria-hidden="true" focusable="false"><path class="rib" d="M38 92l-14 52 22-12 14 18 8-56M82 92l14 52-22-12-14 18-8-56"/>'
    + '<circle class="ring" cx="60" cy="62" r="50"/><circle class="disc" cx="60" cy="62" r="41"/>'
    + '<path class="leaf" d="M60 90V52M60 66c-12 0-18-8-18-18 11 0 18 7 18 18zM60 58c0-12 7-20 19-20 0 12-7 20-19 20z"/></svg>';
  const n = el('p', 'n', '0'); big.append(badge);
  const sc = el('div'); sc.append(n, el('p', 'of', 'out of 100'), el('p', 'rank', rank)); big.append(sc);
  setTimeout(() => { if (CALM) { n.textContent = total; return; } const t0 = performance.now();
    const st = now => { const k = Math.min(1, (now - t0) / 900); n.textContent = Math.round(total * (1 - (1 - k) ** 3)); if (k < 1) requestAnimationFrame(st); };
    requestAnimationFrame(st); }, 150);
  const ul = el('ul', 'g-break');
  [['Sort the inventory', S.r1, MAX[1]], ['Do the maths', S.r2, MAX[2]], ['Cut the footprint', S.r3, MAX[3]]].forEach(([k, v, m]) => {
    const li = el('li'); li.append(el('span', null, k), el('b', null, `${v} / ${m}`)); ul.append(li);
  });
  const lead = el('div', 'g-res-top'); lead.append(big, ul);
  const hit = cut >= target;
  const board = el('div', 'g-fb ' + (hit ? 'ok' : 'no'));
  board.append(el('p', 'g-verdict', hit ? `The board signs off: a ${(cut / BASE.total * 100).toFixed(1)}% cut, ${t(cut)}.` : `Short of the target: a ${(cut / BASE.total * 100).toFixed(1)}% cut, ${t(cut)} of the ${t(target)} needed.`));
  if (tt.flags) board.append(el('p', null, 'Investors ask why most of your Scope 2 cut comes from certificates that did not add any new clean power. Expect questions next year.'));
  if (S.picks.has('offsets')) board.append(el('p', null, 'The carbon credits did not count toward the target. You can report them separately, after cutting your own emissions.'));
  if (!S.picks.has('farms') && !S.picks.has('oat')) board.append(el('p', null, 'You left Scope 3, by far the largest part, untouched. Most real plans have to work with suppliers.'));
  board.append(bar(BASE, 'This year'), bar(tt, 'With your plan'));
  const learn = el('div', 'g-learn');
  learn.append(el('h3', null, 'What you practised'));
  const ll = el('ul');
  ['Scope 1 is what you burn or leak yourself; Scope 2 is the energy you buy; Scope 3 is everything else in your value chain.',
   'Emissions = activity data × emission factor. Most corporate footprints are estimates built this way.',
   'Scope 3 is usually the biggest share, so real reductions need suppliers on board.',
   'Some choices move emissions between scopes, and Scope 2 has two methods that can tell different stories.',
   'Carbon credits are reported separately: they never reduce Scope 1, 2 or 3.'].forEach(s => ll.append(el('li', null, s)));
  const links = el('p');
  const a = el('a', null, 'Read the Scope 1, 2 and 3 guide'); a.href = 'explainers.html#scope-emissions';
  const a2 = el('a', null, 'Carbon credits explained'); a2.href = 'explainers.html#carbon-offsets';
  links.append(a, ' · ', a2);
  learn.append(ll, links);
  const again = btn('Play again', 'g-btn primary', () => { reset(); shown = 0; round1(true); });
  show([head(0, `${total} points: ${rank}`, `Here's how your first year as ${POSS} ${G.role} went.`), lead, board, learn, again], focus);
}

reset();
round1(false);
$('#restart').addEventListener('click', () => {
  if (!S.done && !$('#restart').dataset.sure) { $('#restart').dataset.sure = '1'; $('#restart').textContent = 'Sure? Click again to start over'; return; }
  delete $('#restart').dataset.sure; $('#restart').textContent = 'Start over';
  reset(); shown = 0; Object.keys(lastW).forEach(k => delete lastW[k]); round1(true);
});
document.addEventListener('keydown', e => {
  if (S.round !== 1 || S.done || e.target.closest('input,textarea,select') || e.metaKey || e.ctrlKey || e.altKey) return;
  if (['1', '2', '3'].includes(e.key) && !S.sorted[ACTS[S.i].id]) { e.preventDefault(); answer(+e.key); }
});
}
