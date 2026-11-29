"""Lead-sourcing dossier page for build_site.py.

The page is a shell: web/assets/js/dossier.js loads web/data/dossier.json (written by
scripts/build_dossier.py), takes a target, compound or traditional-use query, ranks atlas taxa
and renders a per-taxon dossier (activity, distinctiveness, evidence, safety, ABS and supply).
"""
from __future__ import annotations

import atlas_lib as L

PRESETS = [
    ("Type 2 diabetes", "PTPN1 DPP4 AKR1B1 PPARG SLC5A2 GCK MGAM"),
    ("Alzheimer's disease", "ACHE BCHE BACE1 GSK3B MAPT MAOB"),
    ("Inflammation", "PTGS2 PTGS1 ALOX5 NOS2 TNF NFKB1 PDE4B"),
    ("Oncology kinases", "EGFR ERBB2 VEGFR2 KDR CDK2 AURKA PIK3CA MTOR"),
    ("Malaria (whole organism)", "Plasmodium falciparum"),
    ("Hormone-dependent cancer", "CYP19A1 ESR1 AR HSD17B1 SRD5A1"),
]


def render(page) -> str:
    if not (L.WEB / "data" / "dossier.json").exists():
        raise SystemExit("dossier bundle missing: run scripts/build_dossier.py")
    presets = "".join(
        f'<button type="button" class="btn btn-sm btn-outline-secondary" data-preset="{q}">{label}</button>'
        for label, q in PRESETS)
    body = f'''
<main class="container-fluid px-3 px-lg-4 pb-5 dossier">
  <header class="py-3">
    <h1 class="h2 mb-1">Lead-sourcing dossier</h1>
    <p class="lead mb-2" style="max-width:62rem">Name a target, a compound or a traditional-use area. The dossier ranks the
      basin's medicinal plants that make compounds active on it (ChEMBL pChEMBL ≥ 6, i.e. ≤ 1 µM), then sets out for each one
      how distinctive the chemistry is, the supporting evidence, safety signals, Nagoya Protocol (ABS) status in each range country,
      and conservation and supply risk.</p>
    <p class="small muted mb-0">Screening aid only. A high score is not evidence of efficacy or safety, and ABS status is a starting
      point for legal review, not clearance. Compound–taxon links come from COCONUT, activities from ChEMBL.</p>
  </header>

  <section class="card mb-3 no-print"><div class="card-body">
    <label for="dq" class="form-label fw-semibold mb-1">Search a target (name, gene symbol or ChEMBL ID), a compound, or a use category</label>
    <div class="position-relative">
      <input id="dq" class="form-control form-control-lg" autocomplete="off" placeholder="e.g. PTPN1, acetylcholinesterase, berberine, gastrointestinal" disabled>
      <div id="dsuggest" class="list-group dossier-suggest d-none" role="listbox"></div>
    </div>
    <div id="dchips" class="d-flex flex-wrap gap-2 mt-2"></div>
    <div class="d-flex flex-wrap gap-2 align-items-center mt-2"><span class="small muted">Example target sets:</span>{presets}</div>
    <details class="mt-3">
      <summary class="fw-semibold">Filters and score weights</summary>
      <div class="row g-3 mt-1">
        <div class="col-md-6 col-xl-3">
          <label class="form-label small mb-0" for="fmin">Minimum pChEMBL <output id="fminv">6.0</output></label>
          <input type="range" class="form-range" id="fmin" min="6" max="9" step="0.5" value="6">
          <label class="form-label small mb-0" for="fwide">Ignore compounds reported from more than <output id="fwidev">50</output> organisms</label>
          <input type="range" class="form-range" id="fwide" min="5" max="500" step="5" value="50">
          <label class="form-label small mb-0" for="fmw">Minimum molecular weight <output id="fmwv">150</output> Da</label>
          <input type="range" class="form-range" id="fmw" min="0" max="400" step="25" value="150">
        </div>
        <div class="col-md-6 col-xl-3 small">
          <div class="form-check"><input class="form-check-input" type="checkbox" id="fhuman"><label class="form-check-label" for="fhuman">Human targets only in suggestions</label></div>
          <div class="form-check"><input class="form-check-input" type="checkbox" id="frep"><label class="form-check-label" for="frep">Require at least 2 measurements per compound–target pair</label></div>
          <div class="form-check"><input class="form-check-input" type="checkbox" id="fendo"><label class="form-check-label" for="fendo" title="Hormones, neurotransmitters, vitamins, nucleosides and amino acids that the human body makes itself">Include endogenous human metabolites (hormones, vitamins…)</label></div>
          <div class="form-check"><input class="form-check-input" type="checkbox" id="fsuspect"><label class="form-check-label" for="fsuspect" title="Clinical-phase drugs with low NP-likeness reported from few organisms, and documented synthetic or microbial drugs">Include compounds with doubtful plant attribution</label></div>
          <div class="form-check"><input class="form-check-input" type="checkbox" id="falert"><label class="form-check-label" for="falert">Exclude taxa with a structural alert</label></div>
          <div class="form-check"><input class="form-check-input" type="checkbox" id="fthreat"><label class="form-check-label" for="fthreat">Exclude threatened taxa (IUCN CR, EN, VU) and CITES I</label></div>
          <label class="form-label mt-2 mb-0" for="fcountry">Must occur in</label>
          <select id="fcountry" class="form-select form-select-sm"><option value="">any basin country</option></select>
        </div>
        <div class="col-xl-6 small" id="weights"></div>
      </div>
    </details>
  </div></section>

  <div id="dstatus" class="muted small mb-2" role="status">Loading the dossier data…</div>
  <section id="dresults" class="mb-4"></section>
  <section id="ddossier"></section>

  <details class="card mt-4"><summary class="card-header">How the score is built</summary><div class="card-body small">
    <p>Each taxon gets five components between 0 and 1, combined with the weights above (defaults 35/15/20/15/15) into a score out of 100.
      Components are always shown separately; read them, not only the total.</p>
    <ul>
      <li><strong>Activity</strong>: best pChEMBL of any of the taxon's compounds on the queried targets, scaled from 6 (0) to 9 (1). For a use-category query, the best pChEMBL on any human protein target.</li>
      <li><strong>Doubtful attributions</strong> are left out by default: COCONUT names some synthetic or microbial drugs from plants
        (for example rosiglitazone from <i>Murraya koenigii</i>). A ChEMBL clinical-phase compound is flagged when its NP-likeness is below 0 and it is
        reported from 10 or fewer organisms, or below 1 from 3 or fewer; so is a short documented list (acarbose, aspirin, irinotecan, artemether,
        ajulemic acid, dihydrotachysterol, leupeptin, lavendustin C, MG-132).</li>
      <li><strong>Endogenous human metabolites</strong> (steroid hormones, catecholamines, serotonin, vitamins, nucleosides, amino
        acids) are left out by default. Plants contain many of them and ChEMBL records them as potent on their own human receptors,
        but that does not make a plant a lead source.</li>
      <li><strong>Low NP-likeness</strong>: compounds with NP-likeness below 0 reported from 3 or fewer organisms, and approved drugs
        with NP-likeness below 0.5, are also treated as doubtful attributions (for example alprenolol, indomethacin, aspirin).</li>
      <li><strong>Small molecules</strong> under 150 Da are left out by default: ChEMBL carries implausible sub-micromolar values for
        solvents and fragments (m-xylene, pyridine, hydrogen cyanide), and such compounds are rarely leads. Adjust the threshold under Filters.</li>
      <li><strong>Distinctiveness</strong>: how few organisms COCONUT reports the most distinctive active compound from (1 organism → 1; 200 or more → 0). A compound found in hundreds of plants can be sourced anywhere, so the taxon adds little.</li>
      <li><strong>Evidence</strong>: number of distinct active compounds (up to 5), registered clinical studies, atlas pharmacology records, recorded traditional uses (matching the queried use category where there is one), and the source-provenance grade A.</li>
      <li><strong>Safety</strong>: starts at 1; structural alerts (aristolochic acid, unsaturated pyrrolizidine alkaloid, cardiac glycoside) on the taxon subtract 0.5, a LiverTox chapter 0.3, and an alert on the active compound itself sets it to 0.</li>
      <li><strong>Supply and access</strong>: starts at 1; IUCN CR/EN −0.6, VU/NT −0.3, CITES I −0.5, CITES II −0.25, destructive harvest of the part used −0.2, high harvest pressure −0.2; a genome assembly +0.1 (biosynthetic production route); scaled by the number of basin countries with records (more sourcing options). Unknown inputs are listed, not scored.</li>
    </ul>
    <p class="mb-0">ABS: five of the six basin countries are Parties to the Nagoya Protocol, so prior informed consent and mutually agreed terms are normally needed there; Thailand is not a Party but has its own access rules. Check each country's ABS Clearing-House profile before collecting or exporting material.</p>
  </div></details>
</main>'''
    return page("Lead-sourcing dossier — Mekong Medicinal Plant Atlas", body, "dossier",
                "Rank Mekong medicinal plants as sources of compounds active on a drug target, with evidence, safety, ABS and supply risk.",
                "dossier.js", need=())
