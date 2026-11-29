/* Lead-sourcing dossier: rank atlas taxa as sources of compounds active on a query.
   Data: data/dossier.json (scripts/build_dossier.py). Scores are a screening aid only. */
(function () {
  'use strict';
  const { esc, fold, fmt, gradeBadge, iucnBadge, COUNTRY_NAMES } = window.Atlas;
  const $ = id => document.getElementById(id);

  const COMPONENTS = [
    ['activity', 'Activity', 35, 'Best pChEMBL on the query, 6 → 0, 9 → 1'],
    ['distinct', 'Distinctiveness', 15, 'Fewer source organisms for the active compound → higher'],
    ['evidence', 'Evidence', 20, 'Active compounds, clinical studies, pharmacology records, traditional use, grade'],
    ['safety', 'Safety', 15, 'Structural alerts and LiverTox chapters lower it'],
    ['supply', 'Supply & access', 15, 'IUCN, CITES, harvest, genome, number of range countries'],
  ];
  const ALERT_LABEL = { aristolochic_acid: 'aristolochic acid', unsaturated_pyrrolizidine: 'unsaturated pyrrolizidine alkaloid',
                        cardiac_glycoside: 'cardiac glycoside' };
  const PHASE_LABEL = { 4: 'approved drug', 3: 'phase 3', 2: 'phase 2', 1: 'phase 1', 0.5: 'early phase 1', '-1': 'phase unknown' };

  let D = null;
  const st = { chips: [], selected: null, showAll: false, weights: {} };
  COMPONENTS.forEach(([k, , w]) => { st.weights[k] = w; });
  let actByTarget, actBySpecies, cpdTaxa, sugg = [], suggIdx = -1;

  // ---------------------------------------------------------------- data
  fetch('data/dossier.json').then(r => {
    if (!r.ok) throw new Error(r.status);
    return r.json();
  }).then(data => {
    D = data;
    actByTarget = new Map(); actBySpecies = new Map();
    D.activity.forEach(a => {
      (actByTarget.get(a[2]) || actByTarget.set(a[2], []).get(a[2])).push(a);
      (actBySpecies.get(a[0]) || actBySpecies.set(a[0], []).get(a[0])).push(a);
    });
    cpdTaxa = new Map(Object.entries(D.compound_taxa).map(([k, v]) => [Number(k), v]));
    D.targets.forEach(t => { t.search = fold([t[0], t[1], t[4].replace(/;/g, ' '), t[3]].join(' ')); });
    D.compounds.forEach(c => { c.search = fold([c[1], c[2], c[0]].join(' ')); });
    D.useCats = [...new Set(D.species.flatMap(s => Object.keys(s.uses)))].sort();
    const sel = $('fcountry');
    D.abs.forEach(a => sel.insertAdjacentHTML('beforeend', `<option value="${esc(a.code)}">${esc(a.country)}</option>`));
    $('dq').disabled = false;
    $('dstatus').textContent = `${fmt(D.targets.length)} targets, ${fmt(D.compounds.length)} compounds and ${fmt(D.species.length)} taxa loaded. Search above or pick an example target set.`;
    readHash();
  }).catch(err => {
    $('dstatus').textContent = 'The dossier data could not be loaded (' + err + ').';
  });

  // ---------------------------------------------------------------- helpers
  const clamp = v => Math.max(0, Math.min(1, v));
  const cpdName = c => c[1] || (c[2] ? c[2] : c[0].slice(0, 14) + '…');
  const tgtLabel = t => t[1] + (t[4] ? ` (${t[4].split(';')[0]})` : '');
  const isHumanProtein = t => t[3] === 'Homo sapiens' && /PROTEIN/.test(t[2]);
  const chemblCpd = id => `https://www.ebi.ac.uk/chembl/explore/compound/${encodeURIComponent(id)}`;
  const chemblTgt = id => `https://www.ebi.ac.uk/chembl/explore/target/${encodeURIComponent(id)}`;
  const chemblDoc = id => `https://www.ebi.ac.uk/chembl/explore/document/${encodeURIComponent(id)}`;
  const list = s => String(s || '').split(/[;,]\s*/).filter(Boolean);
  function bar(v, cls) {
    const c = cls || (v >= 0.6 ? '' : v >= 0.3 ? 'warn' : 'bad');
    return `<span class="bar ${c}" title="${(v * 100).toFixed(0)} / 100"><i style="width:${(v * 100).toFixed(0)}%"></i></span>`;
  }
  function chipLabel(c) {
    if (c.kind === 'target') return '🎯 ' + tgtLabel(D.targets[c.idx]);
    if (c.kind === 'compound') return '⚗️ ' + cpdName(D.compounds[c.idx]);
    return '🌿 use: ' + c.cat;
  }

  // ---------------------------------------------------------------- query parsing
  function addChip(c) {
    const key = c.kind + ':' + (c.idx ?? c.cat);
    if (!st.chips.some(x => x.kind + ':' + (x.idx ?? x.cat) === key)) st.chips.push(c);
    st.selected = null; st.showAll = false;
    update();
  }
  function findTargetToken(tok) {
    const f = fold(tok);
    const byGene = D.targets.map((t, i) => [t, i]).filter(([t]) => t[4].split(';').some(g => fold(g) === f));
    if (byGene.length) {
      byGene.sort((a, b) => (b[0][3] === 'Homo sapiens') - (a[0][3] === 'Homo sapiens') ||
                            (b[0][2] === 'SINGLE PROTEIN') - (a[0][2] === 'SINGLE PROTEIN') || b[0][5] - a[0][5]);
      return byGene[0][1];
    }
    const byId = D.targets.findIndex(t => fold(t[0]) === f);
    if (byId >= 0) return byId;
    const byName = D.targets.map((t, i) => [t, i]).filter(([t]) => fold(t[1]) === f).sort((a, b) => b[0][5] - a[0][5]);
    return byName.length ? byName[0][1] : -1;
  }
  function applyPreset(q) {
    st.chips = [];
    const whole = findTargetToken(q);
    const missing = [];
    if (whole >= 0) st.chips.push({ kind: 'target', idx: whole });
    else q.split(/\s+/).forEach(tok => {
      const i = findTargetToken(tok);
      if (i >= 0) st.chips.push({ kind: 'target', idx: i }); else missing.push(tok);
    });
    st.selected = null; st.showAll = false;
    st.missing = missing;
    update();
  }

  // ---------------------------------------------------------------- suggestions
  function suggest(q) {
    const f = fold(q).trim();
    const box = $('dsuggest');
    if (f.length < 2) { box.classList.add('d-none'); sugg = []; return; }
    const humanOnly = $('fhuman').checked;
    const t = [];
    D.targets.forEach((tg, i) => {
      if (humanOnly && tg[3] !== 'Homo sapiens') return;
      if (!tg.search.includes(f)) return;
      const exactGene = tg[4].split(';').some(g => fold(g) === f) ? 3 : 0;
      const starts = fold(tg[1]).startsWith(f) ? 1 : 0;
      t.push({ kind: 'target', idx: i, rank: exactGene + starts + (tg[3] === 'Homo sapiens' ? 0.5 : 0), n: tg[5] });
    });
    t.sort((a, b) => b.rank - a.rank || b.n - a.n);
    const c = [];
    D.compounds.forEach((cp, i) => {
      if (!cp.search.includes(f)) return;
      c.push({ kind: 'compound', idx: i, rank: fold(cp[1]) === f ? 3 : fold(cp[1]).startsWith(f) ? 1 : 0, n: (cpdTaxa.get(i) || []).length });
    });
    c.sort((a, b) => b.rank - a.rank || b.n - a.n);
    const u = D.useCats.filter(cat => fold(cat).includes(f)).map(cat => ({ kind: 'use', cat }));
    sugg = [...u, ...t.slice(0, 8), ...c.slice(0, 6)];
    suggIdx = sugg.length ? 0 : -1;
    renderSuggest();
  }
  function renderSuggest() {
    const box = $('dsuggest');
    if (!sugg.length) {
      box.innerHTML = '<div class="list-group-item small text-muted">No target, compound or use category matches.</div>';
      box.classList.remove('d-none'); return;
    }
    box.innerHTML = sugg.map((s, i) => {
      let main, sub;
      if (s.kind === 'target') {
        const tg = D.targets[s.idx];
        main = `🎯 ${esc(tg[1])}${tg[4] ? ` <code>${esc(tg[4].split(';')[0])}</code>` : ''}`;
        sub = `${esc(tg[2].toLowerCase())} · ${esc(tg[3] || 'no organism')} · ${tg[5]} taxa, ${tg[6]} compounds`;
      } else if (s.kind === 'compound') {
        const cp = D.compounds[s.idx];
        main = `⚗️ ${esc(cpdName(cp))}`;
        sub = `${esc(cp[6] || 'compound')} · in ${(cpdTaxa.get(s.idx) || []).length} atlas taxa${cp[2] ? ' · ' + esc(cp[2]) : ''}`;
      } else {
        const n = D.species.filter(sp => sp.uses[s.cat]).length;
        main = `🌿 Traditional use: ${esc(s.cat)}`;
        sub = `${n} taxa with recorded uses in this category`;
      }
      return `<div class="list-group-item list-group-item-action${i === suggIdx ? ' active' : ''}" role="option" data-i="${i}">
        <div>${main}</div><div class="small ${i === suggIdx ? '' : 'text-muted'}">${sub}</div></div>`;
    }).join('');
    box.classList.remove('d-none');
  }
  function pick(i) {
    if (i < 0 || !sugg[i]) return;
    addChip(sugg[i]);
    $('dq').value = '';
    $('dsuggest').classList.add('d-none');
    sugg = [];
  }

  // ---------------------------------------------------------------- ranking
  function rank() {
    const minP = Number($('fmin').value), wide = Number($('fwide').value);
    const tgtChips = st.chips.filter(c => c.kind === 'target').map(c => c.idx);
    const cpdChips = st.chips.filter(c => c.kind === 'compound').map(c => c.idx);
    const useCats = st.chips.filter(c => c.kind === 'use').map(c => c.cat);
    const hasMol = tgtChips.length || cpdChips.length;
    const rows = new Map();   // species idx -> activity rows
    const push = (s, a) => (rows.get(s) || rows.set(s, []).get(s)).push(a);
    const okCpd = c => ($('fsuspect').checked || !D.compounds[c][9]) && ($('fendo').checked || !D.compounds[c][10]);
    const minMw = Number($('fmw').value), rep = $('frep').checked;
    const keep = a => a[3] >= minP && D.compounds[a[1]][8] <= wide && okCpd(a[1]) &&
      (D.compounds[a[1]][5] == null || D.compounds[a[1]][5] >= minMw) && (!rep || a[4] >= 2);

    tgtChips.forEach(t => (actByTarget.get(t) || []).forEach(a => { if (keep(a)) push(a[0], a); }));
    cpdChips.forEach(c => (cpdTaxa.get(c) || []).forEach(s => {
      if (!rows.has(s)) rows.set(s, []);
      (actBySpecies.get(s) || []).forEach(a => { if (a[1] === c && a[3] >= minP && (!rep || a[4] >= 2)) push(s, a); });
      if (D.compounds[c][9] || D.compounds[c][10]) st.compoundWarning = D.compounds[c][9] || D.compounds[c][10];
    }));
    if (!hasMol) {
      D.species.forEach((sp, s) => {
        if (!useCats.some(cat => sp.uses[cat])) return;
        rows.set(s, (actBySpecies.get(s) || []).filter(a => keep(a) && isHumanProtein(D.targets[a[2]])));
      });
    }

    const country = $('fcountry').value, noAlert = $('falert').checked, noThreat = $('fthreat').checked;
    const W = st.weights, wsum = Object.values(W).reduce((a, b) => a + b, 0) || 1;
    const out = [];
    rows.forEach((acts, s) => {
      const sp = D.species[s];
      if (hasMol && useCats.length && !useCats.some(cat => sp.uses[cat])) return;
      if (noAlert && sp.alerts) return;
      if (noThreat && (/^(CR|EN|VU)/.test(sp.iucn) || sp.cites === 'I')) return;
      if (country && !list(sp.range).includes(country)) return;
      out.push(score(sp, acts, cpdChips, useCats, W, wsum));
    });
    out.sort((a, b) => b.total - a.total || b.best - a.best);
    return out;
  }

  function score(sp, acts, cpdChips, useCats, W, wsum) {
    const best = acts.reduce((m, a) => (a[3] > m[3] ? a : m), acts[0] || null);
    const cpds = new Set(acts.map(a => a[1]));
    cpdChips.forEach(c => { if ((cpdTaxa.get(c) || []).includes(D.species.indexOf(sp))) cpds.add(c); });
    const bestP = best ? best[3] : 0;
    const minOrg = Math.min(...[...cpds].map(c => Math.max(1, D.compounds[c][8] || 1)), Infinity);
    const comp = {};
    comp.activity = best ? clamp((bestP - 6) / 3) : 0;
    comp.distinct = isFinite(minOrg) ? clamp(1 - Math.log10(minOrg) / Math.log10(200)) : 0;
    const useHit = useCats.length ? useCats.some(c => sp.uses[c]) : Object.keys(sp.uses).length > 0;
    comp.evidence = clamp(0.35 * Math.min(1, cpds.size / 5) + 0.2 * (sp.n_trials > 0) + 0.15 * (sp.pharm_records > 0) +
                          0.15 * useHit + 0.15 * (sp.grade === 'A'));
    const bestAlert = best && D.compounds[best[1]][7];
    comp.safety = bestAlert ? 0 : clamp(1 - 0.5 * !!sp.alerts - 0.3 * (sp.livertox > 0));
    let sup = 1;
    const iucn = String(sp.iucn || '').split('/')[0];
    if (iucn === 'CR' || iucn === 'EN') sup -= 0.6; else if (iucn === 'VU' || iucn === 'NT') sup -= 0.3;
    if (sp.cites === 'I') sup -= 0.5; else if (sp.cites === 'II') sup -= 0.25;
    if (sp.destructive === 'yes') sup -= 0.2;
    if (/high/.test(sp.harvest)) sup -= 0.2;
    if (sp.genome) sup += 0.1;
    const nRange = list(sp.range).length;
    comp.supply = clamp(clamp(sup) * (0.5 + 0.5 * nRange / 6));
    const unknown = [];
    if (!sp.iucn) unknown.push('IUCN category');
    if (!sp.cites || sp.cites === 'unknown') unknown.push('CITES appendix');
    if (!sp.destructive || sp.destructive === 'unknown') unknown.push('part destructively harvested');
    if (!sp.harvest) unknown.push('harvest pressure');
    if (!nRange) unknown.push('range countries');
    const total = COMPONENTS.reduce((t, [k]) => t + W[k] * comp[k], 0) / wsum * 100;
    return { sp, acts, best, bestP, cpds, comp, total, unknown, minOrg };
  }

  // ---------------------------------------------------------------- rendering
  function update() {
    writeHash();
    $('dchips').innerHTML = st.chips.map((c, i) =>
      `<span class="chip">${esc(chipLabel(c))}<button type="button" data-rm="${i}" aria-label="Remove">×</button></span>`).join('') +
      (st.chips.length > 1 ? '<button type="button" class="btn btn-sm btn-link" data-clear="1">clear all</button>' : '');
    if (!st.chips.length) {
      $('dresults').innerHTML = ''; $('ddossier').innerHTML = '';
      if (D) $('dstatus').textContent = 'Search above or pick an example target set.';
      return;
    }
    const res = rank();
    st.lastResults = res;
    let miss = st.missing && st.missing.length ? ` Not found in the atlas data: ${st.missing.join(', ')}.` : '';
    if (st.compoundWarning) miss += ` Warning: ${st.compoundWarning}.`;
    st.missing = null; st.compoundWarning = null;
    if (!res.length) {
      $('dstatus').textContent = 'No atlas taxon matches this query with the current filters.' + miss;
      $('dresults').innerHTML = ''; $('ddossier').innerHTML = ''; return;
    }
    const nCpd = new Set(res.flatMap(r => [...r.cpds])).size;
    $('dstatus').textContent = `${fmt(res.length)} taxa, ${fmt(nCpd)} compounds. Click a row for the full dossier.` + miss;
    const shown = st.showAll ? res : res.slice(0, 40);
    const head = COMPONENTS.map(([, l, , t]) => `<th class="text-center small" title="${esc(t)}">${esc(l)}</th>`).join('');
    $('dresults').innerHTML = `<div class="card"><div class="table-responsive"><table class="table table-sm table-hover mb-0 rank-table">
      <thead><tr><th>#</th><th>Taxon</th><th class="text-end">Score</th>${head}
      <th>Best compound → target</th><th class="text-end">pChEMBL</th><th class="text-end" title="Distinct active compounds">Cpds</th><th>IUCN</th><th>ABS</th></tr></thead>
      <tbody>${shown.map((r, i) => rowHtml(r, i)).join('')}</tbody></table></div>
      ${res.length > shown.length ? `<div class="card-footer"><button class="btn btn-sm btn-outline-secondary" data-all="1">Show all ${fmt(res.length)}</button></div>` : ''}</div>`;
    const sel = st.selected != null ? res.find(r => r.sp.id === st.selected) : res[0];
    renderDossier(sel || res[0]);
  }

  function absSummary(sp) {
    const r = list(sp.range);
    if (!r.length) return '<span class="text-muted small">range unknown</span>';
    const party = r.filter(c => D.abs.find(a => a.code === c && a.party)).length;
    return `<span class="small"><span class="abs-party">${party} Party</span>${r.length - party ? ` · <span class="abs-non">${r.length - party} non-Party</span>` : ''}</span>`;
  }

  function rowHtml(r, i) {
    const b = r.best;
    const bc = b ? `${esc(cpdName(D.compounds[b[1]]))} → ${esc(tgtLabel(D.targets[b[2]]))}` : '<span class="text-muted">no potent activity recorded</span>';
    return `<tr data-sid="${esc(r.sp.id)}" class="${st.selected === r.sp.id ? 'sel' : ''}">
      <td class="text-muted">${i + 1}</td>
      <td><span class="taxon">${esc(r.sp.name)}</span><div class="small text-muted">${esc(r.sp.family)}</div></td>
      <td class="text-end score">${r.total.toFixed(0)}</td>
      ${COMPONENTS.map(([k]) => `<td class="text-center">${bar(r.comp[k])}</td>`).join('')}
      <td class="small">${bc}</td><td class="text-end">${b ? b[3].toFixed(2) : '–'}</td>
      <td class="text-end">${r.cpds.size}</td><td>${iucnBadge(r.sp.iucn)}</td><td>${absSummary(r.sp)}</td></tr>`;
  }

  function renderDossier(r) {
    st.selected = r.sp.id;
    document.querySelectorAll('.rank-table tbody tr').forEach(tr => tr.classList.toggle('sel', tr.dataset.sid === r.sp.id));
    const sp = r.sp;
    const sIdx = D.species.indexOf(sp);
    const query = st.chips.map(chipLabel).join(' · ');

    // compounds, grouped
    const byCpd = new Map();
    r.acts.forEach(a => (byCpd.get(a[1]) || byCpd.set(a[1], []).get(a[1])).push(a));
    r.cpds.forEach(c => { if (!byCpd.has(c)) byCpd.set(c, []); });
    const cpdRows = [...byCpd.entries()].map(([c, acts]) => ({ c, acts: acts.sort((x, y) => y[3] - x[3]),
      best: acts.reduce((m, a) => Math.max(m, a[3]), 0) })).sort((x, y) => y.best - x.best).slice(0, 30);
    const cpdTable = cpdRows.map(({ c, acts }) => {
      const cp = D.compounds[c];
      const norg = cp[8];
      const tag = norg <= 5 ? '<span class="badge text-bg-success">distinctive</span>'
                : norg > 50 ? '<span class="badge text-bg-light border">widespread</span>' : '';
      const phase = cp[3] != null ? `<span class="badge text-bg-info">${esc(PHASE_LABEL[cp[3]] || 'phase ' + cp[3])}</span>` : '';
      const endo = cp[10] ? `<span class="badge text-bg-secondary" title="${esc(cp[10])}">endogenous metabolite</span>` : '';
      const doubt = cp[9] ? `<span class="badge text-bg-warning" title="${esc(cp[9])}">doubtful plant attribution</span>` : '';
      const alert = cp[7] ? `<span class="badge text-bg-danger">${esc(list(cp[7]).map(a => ALERT_LABEL[a] || a).join(', '))}</span>` : '';
      const others = (cpdTaxa.get(c) || []).filter(s => s !== sIdx).length;
      const tg = acts.slice(0, 6).map(a => {
        const t = D.targets[a[2]];
        return `<div><a href="${chemblTgt(t[0])}" target="_blank" rel="noopener">${esc(tgtLabel(t))}</a>
          <span class="text-muted">${esc(t[3] && t[3] !== 'Homo sapiens' ? '· ' + t[3] : '')}</span>
          <strong>${a[3].toFixed(2)}</strong> <span class="text-muted">${esc(a[5])}${a[4] > 1 ? ', ' + a[4] + ' measurements' : ''}</span>
          ${a[6] ? `<a class="small" href="${chemblDoc(a[6])}" target="_blank" rel="noopener">source</a>` : ''}</div>`;
      }).join('') + (acts.length > 6 ? `<div class="text-muted">+ ${acts.length - 6} more targets</div>` : '') ||
        '<span class="text-muted">no pChEMBL ≥ threshold</span>';
      return `<tr><td>${cp[2] ? `<a href="${chemblCpd(cp[2])}" target="_blank" rel="noopener">${esc(cpdName(cp))}</a>` : esc(cpdName(cp))}
          <div class="small text-muted">${esc(cp[6] || '')}${cp[5] ? ' · MW ' + cp[5].toFixed(0) : ''}${cp[4] != null ? ' · QED ' + cp[4].toFixed(2) : ''}</div>
          <div class="d-flex flex-wrap gap-1 mt-1">${tag}${phase}${doubt}${endo}${alert}</div></td>
        <td class="text-end">${norg}<div class="small text-muted">${others ? `${others} other atlas taxa` : 'only this atlas taxon'}</div></td>
        <td class="small">${tg}</td></tr>`;
    }).join('');

    const range = list(sp.range);
    const absRows = D.abs.map(a => {
      const inR = range.includes(a.code);
      return `<tr class="${inR ? '' : 'text-muted'}"><td>${esc(a.country)}</td><td>${inR ? 'yes' : '–'}</td>
        <td>${a.party ? `<span class="abs-party">Party</span> since ${esc(a.since)}` : '<span class="abs-non">not a Party</span>'}</td>
        <td><a href="${esc(a.url)}" target="_blank" rel="noopener">ABSCH profile</a></td></tr>`;
    }).join('');

    const comps = COMPONENTS.map(([k, l, , t]) =>
      `<div class="comp-row"><span class="small fw-semibold" title="${esc(t)}">${esc(l)}</span>${bar(r.comp[k])}<span class="small text-end">${(r.comp[k] * 100).toFixed(0)}</span></div>`).join('');
    const trials = list(sp.trials).map(id => `<a href="https://clinicaltrials.gov/study/${encodeURIComponent(id)}" target="_blank" rel="noopener">${esc(id)}</a>`).join(', ');
    const uses = Object.entries(sp.uses).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${esc(k)} (${v})`).join(', ');
    const alerts = list(sp.alerts).map(a => ALERT_LABEL[a] || a).join(', ');
    const dl = (k, v) => `<dt class="col-sm-5 fw-normal text-muted">${k}</dt><dd class="col-sm-7">${v || '<span class="text-muted">unknown</span>'}</dd>`;

    $('ddossier').innerHTML = `<article class="card"><div class="card-body">
      <div class="d-flex flex-wrap justify-content-between align-items-start gap-2">
        <div><div class="small text-muted">Dossier for query: ${esc(query)}</div>
          <h2 class="h3 mb-1"><span class="taxon">${esc(sp.name)}</span> <span class="h6 text-muted">${esc(sp.family)}</span></h2>
          <div class="d-flex flex-wrap gap-2 align-items-center">${sp.grade ? gradeBadge(sp.grade) : ''}
            <span class="badge text-bg-secondary">${esc(sp.stage.replace(/-/g, ' '))}</span>
            <span class="small">${fmt(sp.n_compounds)} COCONUT compounds · ${fmt(sp.n_bioactive)} bioactive</span>
            <a class="small" href="species/${esc(sp.slug)}.html">species page →</a></div></div>
        <div class="text-end"><div class="display-6 fw-bold">${r.total.toFixed(0)}</div><div class="small text-muted">screening score / 100</div>
          <button class="btn btn-sm btn-outline-secondary mt-1 no-print" onclick="window.print()">Print / save PDF</button></div>
      </div>
      <div class="row g-4 mt-1">
        <div class="col-lg-4">${comps}
          ${r.unknown.length ? `<p class="small text-muted mt-2 mb-0">Not scored (unknown): ${esc(r.unknown.join(', '))}.</p>` : ''}</div>
        <div class="col-lg-8"><h3 class="h6">Active compounds on the query</h3>
          <div class="table-responsive"><table class="table table-sm small mb-0"><thead><tr><th>Compound</th>
            <th class="text-end" title="Organisms COCONUT reports the compound from">Source organisms</th><th>Targets (best pChEMBL)</th></tr></thead>
            <tbody>${cpdTable || '<tr><td colspan="3" class="text-muted">No compound passes the current filters.</td></tr>'}</tbody></table></div>
          ${byCpd.size > cpdRows.length ? `<p class="small text-muted">Showing the 30 most potent of ${byCpd.size} compounds.</p>` : ''}</div>
      </div>
      <div class="row g-4 mt-1">
        <div class="col-lg-6"><h3 class="h6">Access and benefit-sharing (Nagoya Protocol)</h3>
          <table class="table table-sm small"><thead><tr><th>Country</th><th>In range</th><th>Nagoya status</th><th></th></tr></thead><tbody>${absRows}</tbody></table>
          <p class="small text-muted">Party status is from the ABS Clearing-House. Collection or export from a Party normally needs prior informed consent and mutually agreed terms; confirm national rules before sourcing.</p></div>
        <div class="col-lg-6"><h3 class="h6">Conservation and supply</h3><dl class="row small mb-2">
          ${dl('IUCN category', sp.iucn ? iucnBadge(sp.iucn) : '')}
          ${dl('CITES appendix', sp.cites && sp.cites !== 'unknown' ? esc(sp.cites) : '')}
          ${dl('Parts used', esc(sp.parts))}
          ${dl('Destructive harvest of part used', sp.destructive !== 'unknown' ? esc(sp.destructive) : '')}
          ${dl('Harvest pressure', esc(sp.harvest))}
          ${dl('Genome assembly', esc(sp.genome) || 'none found')}
          ${dl('Substitute congeners', esc(sp.substitutes) || 'none listed')}
          ${dl('Range countries', range.map(c => esc(COUNTRY_NAMES[c] || c)).join(', '))}</dl>
          <h3 class="h6">Safety and evidence</h3><dl class="row small mb-0">
          ${dl('Structural alerts', alerts ? `<span class="text-danger">${esc(alerts)}</span> (${sp.n_alert_cpds} compounds)` : 'none found')}
          ${dl('LiverTox', sp.livertox ? esc(sp.livertox_titles) : 'no chapter found')}
          ${dl('Registered clinical studies', trials || 'none found')}
          ${dl('Atlas pharmacology records', fmt(sp.pharm_records))}
          ${dl('Traditional uses', uses || 'none recorded')}</dl></div>
      </div>
      <p class="small text-muted mb-0 mt-2">Compound–taxon links: COCONUT (CC BY 4.0). Activities: ChEMBL (CC BY-SA 3.0), pChEMBL ≥ 6. Screening aid; verify every link in the primary source.</p>
    </div></article>`;
  }

  // ---------------------------------------------------------------- URL state
  function writeHash() {
    const q = st.chips.map(c => c.kind === 'target' ? 't:' + D.targets[c.idx][0]
      : c.kind === 'compound' ? 'c:' + D.compounds[c.idx][0] : 'u:' + c.cat).join(',');
    history.replaceState(null, '', q ? '#q=' + encodeURIComponent(q) : location.pathname);
  }
  function readHash() {
    const m = location.hash.match(/q=([^&]+)/);
    if (!m) return;
    decodeURIComponent(m[1]).split(',').forEach(tok => {
      const [k, v] = [tok.slice(0, 1), tok.slice(2)];
      if (k === 't') { const i = D.targets.findIndex(t => t[0] === v); if (i >= 0) st.chips.push({ kind: 'target', idx: i }); }
      if (k === 'c') { const i = D.compounds.findIndex(c => c[0] === v); if (i >= 0) st.chips.push({ kind: 'compound', idx: i }); }
      if (k === 'u' && D.useCats.includes(v)) st.chips.push({ kind: 'use', cat: v });
    });
    update();
  }

  // ---------------------------------------------------------------- events
  function weightsUi() {
    $('weights').innerHTML = '<div class="fw-semibold mb-1">Score weights</div>' + COMPONENTS.map(([k, l, , t]) =>
      `<div class="row g-2 align-items-center"><label class="col-4" for="w_${k}" title="${esc(t)}">${esc(l)}</label>
       <div class="col-6"><input type="range" class="form-range" id="w_${k}" data-w="${k}" min="0" max="50" step="5" value="${st.weights[k]}"></div>
       <output class="col-2 text-end" id="wv_${k}">${st.weights[k]}</output></div>`).join('');
  }
  document.addEventListener('DOMContentLoaded', () => {
    weightsUi();
    const q = $('dq');
    q.addEventListener('input', () => suggest(q.value));
    q.addEventListener('keydown', ev => {
      if ($('dsuggest').classList.contains('d-none')) return;
      if (ev.key === 'ArrowDown') { suggIdx = Math.min(sugg.length - 1, suggIdx + 1); renderSuggest(); ev.preventDefault(); }
      else if (ev.key === 'ArrowUp') { suggIdx = Math.max(0, suggIdx - 1); renderSuggest(); ev.preventDefault(); }
      else if (ev.key === 'Enter') { pick(suggIdx); ev.preventDefault(); }
      else if (ev.key === 'Escape') { $('dsuggest').classList.add('d-none'); }
    });
    $('dsuggest').addEventListener('mousedown', ev => {
      const it = ev.target.closest('[data-i]');
      if (it) { ev.preventDefault(); pick(Number(it.dataset.i)); }
    });
    q.addEventListener('blur', () => setTimeout(() => $('dsuggest').classList.add('d-none'), 120));
    document.querySelectorAll('[data-preset]').forEach(b => b.addEventListener('click', () => { if (D) applyPreset(b.dataset.preset); }));
    $('dchips').addEventListener('click', ev => {
      const rm = ev.target.closest('[data-rm]');
      if (rm) { st.chips.splice(Number(rm.dataset.rm), 1); st.selected = null; update(); }
      if (ev.target.closest('[data-clear]')) { st.chips = []; update(); }
    });
    $('dresults').addEventListener('click', ev => {
      if (ev.target.closest('[data-all]')) { st.showAll = true; update(); return; }
      const tr = ev.target.closest('tr[data-sid]');
      if (!tr) return;
      const r = st.lastResults.find(x => x.sp.id === tr.dataset.sid);
      if (r) { renderDossier(r); $('ddossier').scrollIntoView({ behavior: 'smooth', block: 'start' }); }
    });
    const live = () => { if (D && st.chips.length) update(); };
    $('fmin').addEventListener('input', e => { $('fminv').textContent = Number(e.target.value).toFixed(1); live(); });
    $('fwide').addEventListener('input', e => { $('fwidev').textContent = e.target.value; live(); });
    $('fmw').addEventListener('input', e => { $('fmwv').textContent = e.target.value; live(); });
    ['frep', 'fendo', 'fsuspect', 'falert', 'fthreat', 'fcountry'].forEach(id => $(id).addEventListener('change', live));
    $('weights').addEventListener('input', e => {
      const k = e.target.dataset.w;
      if (!k) return;
      st.weights[k] = Number(e.target.value);
      $('wv_' + k).textContent = e.target.value;
      live();
    });
  });
})();
