"""Phytomedicine page and per-species section for build_site.py.

Reads data/processed/phytomedicine_profiles.csv, phytomedicine_abs_countries.csv and
phytomedicine_summary.json (written by scripts/build_phytomedicine.py).
"""
from __future__ import annotations

import html
from pathlib import Path

import atlas_lib as L

REPO = "https://github.com/subhadipban-lgtm/mekong-medicinal-plant-atlas"
STAGE_LABEL = {
    "clinical-study": "Registered clinical study",
    "distinctive-bioactive": "Distinctive bioactive compound",
    "bioactive": "Bioactive compound (common)",
    "chemistry-only": "Chemistry only",
    "no-compound-data": "No compound data",
    "not-assessed": "Not assessed (genus-level)",
}
STAGE_NOTE = {
    "clinical-study": "ClinicalTrials.gov lists at least one study whose intervention names the taxon.",
    "distinctive-bioactive": "A compound reported from five or fewer species reaches pChEMBL ≥ 6 on a target.",
    "bioactive": "A compound reaches pChEMBL ≥ 6, but every such compound is widespread in plants.",
    "chemistry-only": "Compounds are reported, none with a potent ChEMBL measurement.",
    "no-compound-data": "COCONUT names no compound for the taxon.",
}
ALERT_LABEL = {"aristolochic_acid": "aristolochic acid",
               "unsaturated_pyrrolizidine": "1,2-unsaturated pyrrolizidine alkaloid",
               "cardiac_glycoside": "cardiac glycoside"}


def e(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def n(v) -> str:
    try:
        return f"{int(float(v or 0)):,}"
    except (TypeError, ValueError):
        return "–"


def load() -> dict:
    p = L.PROCESSED / "phytomedicine_profiles.csv"
    if not p.exists():
        return {"by": {}, "profiles": [], "abs": [], "summary": None}
    profiles = L.read_csv(p)
    return {"by": {r["species_id"]: r for r in profiles}, "profiles": profiles,
            "abs": L.read_csv(L.PROCESSED / "phytomedicine_abs_countries.csv"),
            "summary": L.read_json(L.PROCESSED / "phytomedicine_summary.json")}


def taxon_link(r: dict) -> str:
    return f'<a class="taxon" href="species/{e(r["species_id"][3:])}.html">{e(r["accepted_name"])}</a>'


def stage_badge(stage: str) -> str:
    cls = {"clinical-study": "text-bg-success", "distinctive-bioactive": "text-bg-primary",
           "bioactive": "text-bg-info", "chemistry-only": "text-bg-light border",
           "no-compound-data": "text-bg-light border text-muted", "not-assessed": "text-bg-light border text-muted"}[stage]
    return f'<span class="badge {cls}" title="{e(STAGE_NOTE.get(stage, ""))}">{e(STAGE_LABEL[stage])}</span>'


def matrix_svg(summary: dict) -> str:
    stages = ["clinical-study", "distinctive-bioactive", "bioactive", "chemistry-only", "no-compound-data"]
    cols = ["0", "1", "2", "3+"]
    vals = {(s, k): summary["matrix"].get(f"{s}|{k}", 0) for s in stages for k in range(4)}
    vmax = max(vals.values()) or 1
    cw, ch, left, top = 92, 46, 236, 40
    w, h = left + cw * 4 + 10, top + ch * len(stages) + 52
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px" role="img" '
           'aria-label="Readiness matrix: taxa by discovery stage and number of supply-risk flags" '
           'font-family="system-ui, sans-serif" font-size="13">']
    out.append(f'<text x="{left + cw * 2}" y="16" text-anchor="middle" font-weight="600" fill="#1c2420">Supply-risk flags (lower bound)</text>')
    for j, c in enumerate(cols):
        out.append(f'<text x="{left + cw * j + cw / 2}" y="{top - 8}" text-anchor="middle" fill="#4a5550">{c}</text>')
    for i, s in enumerate(stages):
        y = top + ch * i
        out.append(f'<text x="{left - 10}" y="{y + ch / 2 + 4}" text-anchor="end" fill="#1c2420">{e(STAGE_LABEL[s])}</text>')
        for k in range(4):
            v = vals[(s, k)]
            a = 0.08 + 0.85 * (v / vmax) if v else 0
            fill = f"rgba(22,106,79,{a:.2f})" if v else "#f4f6f5"
            txt = "#ffffff" if a > 0.5 else "#1c2420"
            x = left + cw * k
            out.append(f'<rect x="{x + 2}" y="{y + 2}" width="{cw - 4}" height="{ch - 4}" rx="4" fill="{fill}">'
                       f'<title>{e(STAGE_LABEL[s])}, {cols[k]} flags: {v} taxa</title></rect>')
            out.append(f'<text x="{x + cw / 2}" y="{y + ch / 2 + 5}" text-anchor="middle" fill="{txt}" font-weight="600">{v if v else "·"}</text>')
    out.append(f'<text x="10" y="{h - 24}" fill="#4a5550" font-size="11.5">Top-left: strongest discovery signal with the fewest known supply risks.</text>')
    out.append(f'<text x="10" y="{h - 8}" fill="#4a5550" font-size="11.5">Unknown inputs are not counted as risks.</text>')
    out.append("</svg>")
    return "".join(out)


def _sort_key(r: dict):
    order = list(STAGE_LABEL)
    return (order.index(r["discovery_stage"]), -int(r["n_distinctive_bioactive"] or 0),
            -int(r["n_potent_targets"] or 0), r["accepted_name"])


def render(d: dict, page) -> str:
    pm = d["phyto"]
    s = pm["summary"]
    if not s:
        raise SystemExit("phytomedicine layer missing: run scripts/build_phytomedicine.py")
    prof = [r for r in pm["profiles"] if r["taxon_rank"] == "species"]
    ranked = sorted(prof, key=_sort_key)

    cards = "".join(
        f'<div class="col"><div class="card h-100"><div class="card-body"><strong class="h4">{n(v)}</strong>'
        f'<div>{label}</div><p class="small mb-0 text-muted">{note}</p></div></div></div>' for v, label, note in [
            (s["taxa_with_compounds"], f"of {s['taxa_screened']} taxa have compounds", f"{n(s['distinct_compounds'])} distinct structures in COCONUT."),
            (s["taxa_distinctive_bioactive"], "taxa with a distinctive bioactive", "Rare compound, pChEMBL ≥ 6 on a target."),
            (s["taxa_with_registered_studies"], "taxa named in registered studies", "ClinicalTrials.gov retrieval, not validated."),
            (s["taxa_with_alerts"], "taxa with a structural alert", "Aristolochic acid, unsaturated PA or cardiac glycoside."),
            (s["taxa_with_genome"], "taxa with a genome assembly", "Prerequisite for biosynthetic production.")])

    def disc_row(r):
        trials = n(r["n_registered_studies"]) if int(r["n_registered_studies"] or 0) else "–"
        return (f'<tr><td>{taxon_link(r)}</td><td>{stage_badge(r["discovery_stage"])}</td>'
                f'<td class="text-end">{n(r["n_compounds"])}</td><td class="text-end">{n(r["n_distinctive_bioactive"])}</td>'
                f'<td class="text-end">{n(r["n_bioactive"])}</td><td class="text-end">{n(r["n_potent_targets"])}</td>'
                f'<td class="text-end">{trials}</td><td class="small">{e(r["top_pathways"])}</td></tr>')

    disc_head = ('<thead><tr><th>Taxon</th><th>Discovery stage</th><th class="text-end">Compounds</th>'
                 '<th class="text-end" title="Reported from ≤5 species and pChEMBL ≥ 6">Distinctive bioactive</th>'
                 '<th class="text-end" title="pChEMBL ≥ 6 on any target">Bioactive</th>'
                 '<th class="text-end">Potent targets</th><th class="text-end">Registered studies</th>'
                 '<th>Main compound pathways</th></tr></thead>')
    top_disc = "".join(disc_row(r) for r in ranked[:25])
    all_disc = "".join(disc_row(r) for r in ranked)

    alert_rows = "".join(
        f'<tr><td>{taxon_link(r)}</td><td>{e("; ".join(ALERT_LABEL[a] for a in r["structural_alerts"].split(";") if a))}</td>'
        f'<td class="text-end">{n(r["n_alert_compounds"])}</td>'
        f'<td class="text-end">{n(r["livertox_sections"]) if int(r["livertox_sections"] or 0) else "–"}</td></tr>'
        for r in sorted(prof, key=lambda r: (-int(r["n_alert_compounds"] or 0), r["accepted_name"])) if r["structural_alerts"])
    livertox_only = sorted((r for r in prof if int(r["livertox_sections"] or 0) and not r["structural_alerts"]),
                           key=lambda r: (-int(r["livertox_sections"]), r["accepted_name"]))
    lt_rows = "".join(f'<tr><td>{taxon_link(r)}</td><td class="text-end">{n(r["livertox_sections"])}</td>'
                      f'<td class="small">{e(r["livertox_titles"])}</td></tr>' for r in livertox_only)

    abs_rows = "".join(
        f'<tr><td>{e(c["country"])}</td><td>{"Party" if c["nagoya_party"] == "True" else "<strong>Not a Party</strong>"}</td>'
        f'<td>{e(c["party_since"]) or "–"}</td><td class="text-end">{n(c["n_atlas_taxa"])}</td>'
        f'<td><a href="{e(c["absch_profile"])}" target="_blank" rel="noopener">ABS Clearing-House profile</a></td></tr>'
        for c in pm["abs"])
    non_party = [c["country"] for c in pm["abs"] if c["nagoya_party"] != "True"]
    non_party_note = (f'{", ".join(non_party)} {"is" if len(non_party) == 1 else "are"} not a Party to the Nagoya Protocol; '
                      'access there follows national biodiversity law rather than a Nagoya-compliant permit, '
                      'which still has to be checked case by case.') if non_party else "All six basin countries are Parties."

    biotech = sorted((r for r in prof if int(r["genome_assemblies"] or 0)),
                     key=lambda r: (-int(r["n_distinctive_bioactive"] or 0), r["accepted_name"]))
    bio_rows = "".join(f'<tr><td>{taxon_link(r)}</td><td>{e(r["best_assembly_level"])}</td>'
                       f'<td class="text-end">{n(r["genome_assemblies"])}</td><td class="text-end">{n(r["n_rhea_compounds"])}</td>'
                       f'<td>{stage_badge(r["discovery_stage"])}</td></tr>' for r in biotech)

    risky = sorted((r for r in prof if int(r["n_supply_risk_flags"] or 0) and r["discovery_stage"] in
                    ("clinical-study", "distinctive-bioactive", "bioactive")),
                   key=lambda r: (-int(r["n_supply_risk_flags"]), _sort_key(r)))
    risk_rows = "".join(
        f'<tr><td>{taxon_link(r)}</td><td>{stage_badge(r["discovery_stage"])}</td>'
        f'<td>{e(r["supply_risk_flags"].replace(";", "; "))}</td><td>{e(r["iucn_category"]) or "–"}</td>'
        f'<td class="text-end">{n(r["n_substitute_congeners"]) if int(r["n_substitute_congeners"] or 0) else "–"}</td>'
        f'<td class="small"><i>{e(r["substitute_congeners"])}</i></td></tr>' for r in risky)

    src = s["sources"]
    coco = src["coconut"]
    body = f'''
<main class="container-fluid px-3 px-lg-4 py-3">
  <h1 class="h4 mb-1">Phytomedicine <span class="text-muted fw-normal">— discovery potential, development security and sustainability</span></h1>
  <div class="alert alert-warning small" role="note"><strong>Screening layer, not therapeutic claims.</strong>
  Every number here is a database retrieval for the {n(s["taxa_screened"])} species-level atlas taxa. Nothing on this page states that a plant
  or compound is effective or safe. “Not found” means not found in that source, not absent in nature. The 50-paper evidence audit has not passed.</div>

  <div class="row row-cols-2 row-cols-lg-5 g-3 mb-4">{cards}</div>

  <section id="readiness" class="mb-4">
    <h2 class="h5 section-title">Readiness matrix</h2>
    <p class="small">Each species-level taxon is placed by its <strong>discovery stage</strong> (rows, strongest first) and its number of
    <strong>supply-risk flags</strong> (columns): threatened on the IUCN Red List, CITES-listed, a destructive part used, or a high harvest-pressure proxy.
    Many inputs are still unknown (most taxa have no IUCN assessment and no CITES coding in the workbook), so the flag count is a lower bound.</p>
    {matrix_svg(s)}
  </section>

  <section id="discovery" class="mb-4">
    <h2 class="h5 section-title">1 · Drug discovery potential</h2>
    <p class="small">Compounds come from COCONUT, whose organism lists combine LOTUS, KNApSAcK, NPASS, CMAUP, TCM databases and others.
    Each compound is looked up in ChEMBL by InChIKey for measured potency and clinical phase. A compound reported from
    {s["parameters"]["distinctive_max_organisms"]} or fewer species is called <em>distinctive</em>. Widespread metabolites such as quercetin or
    ursolic acid are potent on many targets but say little about a particular plant, so they count as “bioactive” but never “distinctive”.</p>
    <div class="table-responsive"><table class="table table-sm table-atlas">{disc_head}<tbody>{top_disc}</tbody></table></div>
    <details class="my-2"><summary>All {n(len(ranked))} species-level taxa</summary>
    <div class="table-responsive"><table class="table table-sm table-atlas">{disc_head}<tbody>{all_disc}</tbody></table></div></details>
  </section>

  <section id="security" class="mb-4">
    <h2 class="h5 section-title">2 · Development security</h2>
    <h3 class="h6 mt-3">Safety signals</h3>
    <p class="small">Structural alerts are substructure matches (RDKit SMARTS) on COCONUT structures for three classes with documented serious toxicity:
    aristolochic acids (nephrotoxic, carcinogenic), 1,2-unsaturated pyrrolizidine alkaloids (hepatotoxic) and cardiac glycosides (cardiotoxic).
    A match means the structure class is reported from the taxon; dose, plant part and preparation decide actual risk.
    Only compounds filed under the accepted name count (synonym-only links are noisier). A single-compound hit is often a database
    attribution error and should be checked before use. LiverTox counts are NCBI Bookshelf sections that name the taxon.</p>
    <div class="table-responsive"><table class="table table-sm table-atlas"><thead><tr><th>Taxon</th><th>Alert classes</th>
    <th class="text-end">Alert compounds</th><th class="text-end">LiverTox sections</th></tr></thead><tbody>{alert_rows or '<tr><td colspan="4" class="text-muted">No alerts.</td></tr>'}</tbody></table></div>
    <details class="my-2"><summary>Named in LiverTox without a structural alert ({n(len(livertox_only))} taxa)</summary>
    <div class="table-responsive"><table class="table table-sm table-atlas"><thead><tr><th>Taxon</th><th class="text-end">Sections</th><th>Section titles (up to three)</th></tr></thead>
    <tbody>{lt_rows}</tbody></table></div></details>

    <h3 class="h6 mt-4">Legal access: Nagoya Protocol status</h3>
    <p class="small">Drug discovery from a genetic resource needs prior informed consent and mutually agreed terms in the provider country.
    {e(non_party_note)}</p>
    <div class="table-responsive"><table class="table table-sm table-atlas"><thead><tr><th>Country</th><th>Nagoya Protocol</th><th>In force</th>
    <th class="text-end">Atlas taxa recorded</th><th>Permits and focal point</th></tr></thead><tbody>{abs_rows}</tbody></table></div>

    <h3 class="h6 mt-4">Biosynthetic route readiness</h3>
    <p class="small">A sequenced genome and compounds in curated enzymatic reactions (Rhea) are the starting points for producing a compound
    in cell culture or a microbial host instead of harvesting the plant. {n(s["taxa_with_genome"])} taxa have an NCBI genome assembly;
    {n(s["taxa_with_rhea_compound"])} have at least one compound in a Rhea reaction.</p>
    <details class="my-2"><summary>Taxa with a genome assembly ({n(len(biotech))})</summary>
    <div class="table-responsive"><table class="table table-sm table-atlas"><thead><tr><th>Taxon</th><th>Best assembly</th><th class="text-end">Assemblies</th>
    <th class="text-end">Rhea compounds</th><th>Discovery stage</th></tr></thead><tbody>{bio_rows}</tbody></table></div></details>
  </section>

  <section id="sustainability" class="mb-4">
    <h2 class="h5 section-title">3 · Sustainability of supply</h2>
    <p class="small">Taxa with a bioactive signal that also carry a supply-risk flag. <em>Substitute congeners</em> are same-genus species outside the atlas
    that COCONUT reports with at least one of the taxon’s bioactive compounds: candidates for substitution or comparative study, not verified equivalents,
    and their own threat status is not checked. Harvest pressure and hydrological risk are detailed on the <a href="sustainability.html">Sustainability</a> page.</p>
    <div class="table-responsive"><table class="table table-sm table-atlas"><thead><tr><th>Taxon</th><th>Discovery stage</th><th>Supply-risk flags</th><th>IUCN</th>
    <th class="text-end">Substitute congeners</th><th>Examples</th></tr></thead><tbody>{risk_rows or '<tr><td colspan="6" class="text-muted">None.</td></tr>'}</tbody></table></div>
  </section>

  <section id="sources" class="mb-4">
    <details><summary class="h6" style="display:list-item">Sources, versions and licences</summary>
    <ul class="small mt-2">
      <li><a href="https://coconut.naturalproducts.net" target="_blank" rel="noopener">COCONUT</a> {e(coco.get("file"))} (CC BY 4.0), {n(coco.get("rows_scanned"))} compounds scanned; names matched on accepted name, WFO name and GBIF synonyms.
        COCONUT DOIs are per compound, not per plant–compound pair, so a link is a database attribution, not a verified isolation report.</li>
      <li><a href="https://www.ebi.ac.uk/chembl/" target="_blank" rel="noopener">ChEMBL</a> REST API (CC BY-SA 3.0): molecule by InChIKey, max_phase, activities with pChEMBL ≥ {s["parameters"]["potent_pchembl"]}.</li>
      <li><a href="https://clinicaltrials.gov" target="_blank" rel="noopener">ClinicalTrials.gov</a> API v2: intervention text search on the accepted name.</li>
      <li><a href="https://www.ncbi.nlm.nih.gov/books/NBK547852/" target="_blank" rel="noopener">LiverTox</a> via NCBI E-utilities.</li>
      <li><a href="https://www.rhea-db.org" target="_blank" rel="noopener">Rhea</a> (CC BY 4.0), {e(src["rhea_release"].replace(chr(10), " "))}.</li>
      <li><a href="https://www.ncbi.nlm.nih.gov/datasets/" target="_blank" rel="noopener">NCBI Datasets</a> genome reports, exact species name.</li>
      <li>CBD country treaty records and the <a href="https://absch.cbd.int" target="_blank" rel="noopener">ABS Clearing-House</a>, retrieved {e(src["abs_harvested"])}.</li>
      <li>IUCN, CITES, parts used and harvest pressure come from the atlas tables (species_master.csv and the Sustainability layer).</li>
    </ul>
    <p class="small">Rules and field definitions: <a href="{REPO}/blob/main/docs/phytomedicine_methods.md" target="_blank" rel="noopener">docs/phytomedicine_methods.md</a>.
    The tables (phytomedicine_profiles.csv, phytomedicine_compounds.csv, phytomedicine_abs_countries.csv) are listed in the <a href="data.html">Data catalog</a>.</p>
    <p class="small text-muted">Planned additions: TCM databases (HERB 2.0, SymMap, ETCM) once their licences are checked; CITES Trade Database volumes;
    UN Comtrade HS 1211 trade; WHO and national pharmacopoeia monographs; DNA barcode availability (BOLD); patent landscape (SureChEMBL, Lens.org).</p>
    </details>
  </section>
</main>
'''
    return page("Phytomedicine — Mekong Medicinal Plant Atlas", body, "phytomedicine",
                "Drug discovery potential, development security and supply sustainability of Mekong medicinal plant taxa (screening layer).",
                "none.js", need=())


def species_section(d: dict, sid: str) -> str:
    r = d["phyto"]["by"].get(sid)
    if not r:
        return ""
    if r["taxon_rank"] != "species":
        return ('<details class="mt-3"><summary class="h5 section-title" style="display:list-item">Phytomedicine screening</summary>'
                '<p class="small text-muted mb-0">Not screened: the atlas entry names only a genus.</p></details>')
    alerts = "; ".join(ALERT_LABEL[a] for a in r["structural_alerts"].split(";") if a) or "none found"
    rows = [
        ("Discovery stage", stage_badge(r["discovery_stage"])),
        ("Compounds (COCONUT)", f'{n(r["n_compounds"])} <span class="text-muted small">{e(r["top_pathways"])}</span>'),
        ("Bioactive / distinctive bioactive", f'{n(r["n_bioactive"])} / {n(r["n_distinctive_bioactive"])} '
                                              f'<span class="text-muted small">({n(r["n_potent_targets"])} potent ChEMBL targets)</span>'),
        ("Clinical-phase compounds", f'{n(r["n_clinical_compounds"])} <span class="small">{e(r["clinical_compound_names"])}</span>'),
        ("Registered studies", n(r["n_registered_studies"]) + (" · " + " ".join(
            f'<a href="https://clinicaltrials.gov/study/{e(x.strip())}" target="_blank" rel="noopener">{e(x.strip())}</a>'
            for x in r["registered_study_ids"].split(";") if x.strip()) if r["registered_study_ids"] else "")),
        ("Structural alerts", e(alerts)),
        ("LiverTox sections", n(r["livertox_sections"])),
        ("Genome / Rhea compounds", f'{n(r["genome_assemblies"])} assemblies {e(r["best_assembly_level"])} · {n(r["n_rhea_compounds"])} Rhea compounds'),
        ("Nagoya status of range", f'Party: {e(r["nagoya_party_countries"]) or "–"} · not a Party: {e(r["non_party_countries"]) or "–"}'),
        ("Supply-risk flags", (e(r["supply_risk_flags"].replace(";", "; ")) or "none found")
         + (f' <span class="text-muted small">(unknown: {e(r["supply_risk_unknown_inputs"])})</span>' if r["supply_risk_unknown_inputs"] else "")),
        ("Substitute congeners", f'{n(r["n_substitute_congeners"])} <i class="small">{e(r["substitute_congeners"])}</i>'),
    ]
    trs = "".join(f'<tr><th scope="row" class="text-nowrap">{k}</th><td>{v}</td></tr>' for k, v in rows)
    return ('<details class="mt-3"><summary class="h5 section-title" style="display:list-item">Phytomedicine screening</summary>'
            '<p class="small text-muted">Database retrieval for screening, not a claim of efficacy or safety. '
            'See the <a href="phytomedicine.html">Phytomedicine</a> page for the rules.</p>'
            f'<div class="table-responsive"><table class="table table-sm table-atlas"><tbody>{trs}</tbody></table></div></details>')
