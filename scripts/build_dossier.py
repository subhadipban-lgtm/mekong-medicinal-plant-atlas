#!/usr/bin/env python3
"""Build the lead-sourcing dossier inputs: which atlas taxa make compounds active on which targets.

Reads (no network):
  data/processed/phytomedicine_compounds.csv   taxon x COCONUT compound links (build_phytomedicine.py)
  data/processed/phytomedicine_profiles.csv    per-taxon screening profile (safety, ABS, supply)
  data/processed/species_master.csv, uses.csv, phytomedicine_abs_countries.csv
  data/raw/phytomedicine/chembl.json           InChIKey -> ChEMBL molecule (harvest step `chembl`)
  data/raw/phytomedicine/chembl_targets.json   target metadata (harvest step `chembl_targets`)
  data/raw/phytomedicine/chembl_potency.json   best pChEMBL per molecule-target (step `chembl_targets`)

Writes:
  data/processed/dossier_activity.csv   one row per taxon x compound x target with pChEMBL >= 6
  data/processed/dossier_targets.csv    one row per target with the number of taxa and compounds
  web/data/dossier.json                 compact bundle read by web/assets/js/dossier.js

If the two raw ChEMBL caches are missing (a checkout without data/raw), the committed
dossier_activity.csv and dossier_targets.csv are reused, so the site still builds offline.

The dossier ranks taxa for a query; the score is a screening aid, not a claim of efficacy,
safety or legal clearance. Every component is shown separately on the page.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas_lib as L  # noqa: E402

RAW = L.RAW / "phytomedicine"
ACT_CSV = L.PROCESSED / "dossier_activity.csv"
TGT_CSV = L.PROCESSED / "dossier_targets.csv"
OUT_JSON = L.WEB / "data" / "dossier.json"

# Field definitions (name, type, unit, allowed, definition), read by scripts/schema.py for the data
# dictionary and QA gate 7. One source of truth: the CSV columns are taken from these lists.
PCHEMBL_TYPES = ["IC50", "XC50", "EC50", "AC50", "Ki", "Kd", "Potency", "ED50"]
ACTIVITY_FIELDS = [
    ("species_id", "string", "n/a", "fk:species_master.species_id", "Atlas taxon that COCONUT reports the compound from."),
    ("inchikey", "string", "n/a", "re:[A-Z]{14}-[A-Z]{10}-[A-Z]", "Standard InChIKey of the compound (COCONUT 10-2025)."),
    ("compound_name", "string", "n/a", "*", "COCONUT compound name; blank when COCONUT gives none."),
    ("chembl_id", "string", "n/a", "re:CHEMBL\\d+", "ChEMBL molecule matched to the InChIKey."),
    ("target_chembl_id", "string", "n/a", "fk:dossier_targets.target_chembl_id", "ChEMBL target with a measurement of pChEMBL >= 6 for the molecule."),
    ("pchembl", "float", "-log10(M)", "6..", "Best (highest) pChEMBL value for the molecule-target pair; 6 is 1 µM, 9 is 1 nM."),
    ("n_measurements", "int", "measurements", "1..", "ChEMBL activity records with pChEMBL >= 6 for the pair."),
    ("activity_type", "string", "n/a", PCHEMBL_TYPES, "ChEMBL standard_type of the best measurement."),
    ("document_chembl_id", "string", "n/a", "re:(CHEMBL\\d+)?", "ChEMBL document (publication or deposited dataset) of the best measurement."),
]
TARGET_FIELDS = [
    ("target_chembl_id", "string", "n/a", "re:CHEMBL\\d+", "ChEMBL target identifier."),
    ("target_name", "string", "n/a", "*", "ChEMBL preferred name of the target."),
    ("target_type", "string", "n/a", "*", "ChEMBL target type (SINGLE PROTEIN, PROTEIN COMPLEX, CELL-LINE, ORGANISM ...); assay placeholders (UNCHECKED, NON-MOLECULAR, NO TARGET, UNKNOWN, ADMET) are excluded."),
    ("organism", "string", "n/a", "*", "Organism of the target; blank for some cell lines, tissues and nucleic acids."),
    ("gene_symbols", "string", "n/a", "*", "UniProt gene symbols of the target's protein components, semicolon-separated."),
    ("uniprot", "string", "n/a", "*", "UniProt accessions of the target's protein components, semicolon-separated."),
    ("n_taxa", "int", "taxa", "1..", "Atlas taxa with at least one compound active on the target (pChEMBL >= 6)."),
    ("n_compounds", "int", "compounds", "1..", "Distinct atlas compounds active on the target (pChEMBL >= 6)."),
    ("best_pchembl", "float", "-log10(M)", "6..", "Highest pChEMBL of any atlas compound on the target."),
]
ACT_COLS = [f[0] for f in ACTIVITY_FIELDS]
TGT_COLS = [f[0] for f in TARGET_FIELDS]
# ChEMBL target types that are not a usable query (assay artefacts and placeholders).
SKIP_TYPES = {"UNCHECKED", "NON-MOLECULAR", "NO TARGET", "UNKNOWN", "ADMET"}
# Doubtful plant attribution: COCONUT names some synthetic or microbial drugs from plants (e.g.
# rosiglitazone from Murraya koenigii). Rules: a ChEMBL clinical-phase compound (max_phase >= 1) with
# NP-likeness < 0 reported from <= 10 organisms, or NP-likeness < 1 from <= 3 organisms. Plus a short
# documented list of microbial, synthetic and semi-synthetic drugs the rules miss.
SUSPECT_MAX_ORGANISMS = 10
KNOWN_NON_PLANT = {
    "BSYNRYMUTXBXSQ-UHFFFAOYSA-N": "aspirin: synthetic acetylsalicylic acid (salicylic acid is the plant metabolite)",
    "XUFXOAAUWZOOIT-UGEKTDRHSA-N": "acarbose: microbial (Actinoplanes) product, not a plant metabolite",
    "ILYCWAKSDCYMBB-OPCMSESCSA-N": "dihydrotachysterol: synthetic vitamin D analogue",
    "SXYIRMFQILZOAM-HVNFFKDJSA-N": "artemether: semi-synthetic artemisinin derivative",
    "UWKQSNNFCGGAFS-XIFFEERXSA-N": "irinotecan: semi-synthetic camptothecin derivative",
    "YCHYFHOSGQABSW-RTBURBONSA-N": "ajulemic acid: synthetic cannabinoid analogue",
}


# Endogenous human hormones, neurotransmitters, vitamins, cofactors and primary metabolites. Plants
# contain many of them, and ChEMBL records them as potent on their own human receptors (progesterone on
# the progesterone receptor), which says nothing about a plant as a lead source. Matched on the
# lower-cased COCONUT name after dropping a stereo prefix (L-, D-, (+)-, 17beta- ...).
ENDOGENOUS = {
    # steroid hormones
    "progesterone", "testosterone", "estradiol", "beta-estradiol", "estrone", "estriol", "cortisol", "hydrocortisone",
    "corticosterone", "cortisone", "aldosterone", "androstenedione", "androst-4-ene-3,17-dione", "dehydroepiandrosterone",
    "prasterone", "pregnenolone", "dihydrotestosterone", "androsterone", "epitestosterone", "calcitriol", "cholecalciferol", "ergocalciferol",
    # amines and neurotransmitters
    "epinephrine", "adrenaline", "norepinephrine", "noradrenaline", "dopamine", "serotonin", "histamine", "melatonin",
    "tyramine", "tryptamine", "octopamine", "phenethylamine", "acetylcholine", "choline", "gamma-aminobutyric acid",
    "4-aminobutanoic acid", "glutamic acid", "aspartic acid", "glycine", "taurine", "anandamide", "agmatine",
    "homovanillic acid", "3,4-dihydroxyphenylacetic acid", "vanillylmandelic acid", "levodopa", "dopa", "l-dopa",
    "5-hydroxytryptophan", "5-hydroxyindoleacetic acid", "n-acetyl-5-hydroxytryptamine", "n-acetylserotonin",
    "metanephrine", "normetanephrine", "3-methoxytyramine", "n-methyltyramine", "kynuramine",
    # nucleosides, bases and nucleotides
    "adenosine", "guanosine", "inosine", "uridine", "cytidine", "thymidine", "adenine", "guanine", "hypoxanthine",
    "xanthine", "uric acid", "uracil", "thymine", "cytosine", "adenosine triphosphate", "adenosine diphosphate",
    "adenosine monophosphate", "adenosine 5'-monophosphate", "cyclic amp", "nicotinamide adenine dinucleotide",
    # vitamins and cofactors
    "biotin", "folic acid", "riboflavin", "thiamine", "thiamin", "nicotinamide", "nicotinic acid", "niacin", "pyridoxine",
    "pyridoxal", "pyridoxamine", "pyridoxal phosphate", "ascorbic acid", "dehydroascorbic acid", "retinol", "retinal",
    "retinoic acid", "tretinoin", "alpha-tocopherol", "tocopherol", "pantothenic acid", "cyanocobalamin", "menaquinone",
    "phylloquinone", "ubiquinone", "coenzyme q10", "lipoic acid", "thioctic acid", "carnitine", "creatine", "creatinine",
    "glutathione", "s-adenosylmethionine", "heme", "hemin", "bilirubin", "biliverdin",
    # isoprenoid and lipid primary metabolites
    "cholesterol", "squalene", "farnesyl pyrophosphate", "farnesyl diphosphate", "geranylgeranyl pyrophosphate",
    "geranylgeranyl diphosphate", "geranyl pyrophosphate", "isopentenyl pyrophosphate", "arachidonic acid",
    "prostaglandin e1", "prostaglandin e2", "oleic acid", "linoleic acid", "alpha-linolenic acid", "linolenic acid",
    "palmitic acid", "stearic acid", "docosahexaenoic acid", "eicosapentaenoic acid", "sphingosine",
    # polyamines and amino acids
    "spermine", "spermidine", "putrescine", "cadaverine", "tyrosine", "tryptophan", "phenylalanine", "leucine",
    "isoleucine", "valine", "methionine", "cysteine", "arginine", "lysine", "histidine", "proline", "serine", "threonine",
    "alanine", "asparagine", "glutamine", "kynurenine", "kynurenic acid", "ornithine", "citrulline",
}
_STEREO = re.compile(r"^(?:l|d|dl|\(\+\)|\(-\)|\(\+/-\)|\(r\)|\(s\)|\(2s\)|\(2r\)|17beta|17-beta|beta|alpha)-", re.I)


# Named microbial or synthetic research compounds that COCONUT attributes to plants.
NON_PLANT_NAMES = {
    "leupeptin": "leupeptin: Streptomyces peptide protease inhibitor, not a plant metabolite",
    "lavendustin c": "lavendustin C: Streptomyces product, not a plant metabolite",
    "mg-132": "MG-132: synthetic peptide-aldehyde proteasome inhibitor",
}


def endogenous_reason(name: str) -> str:
    n = (name or "").strip().lower()
    for _ in range(2):
        n = _STEREO.sub("", n)
    return "endogenous human metabolite or hormone: potency on its own receptor does not single out a plant source" \
        if n in ENDOGENOUS else ""


def suspect_reason(r: dict) -> str:
    if r["inchikey"] in KNOWN_NON_PLANT:
        return KNOWN_NON_PLANT[r["inchikey"]]
    if (r["name"] or "").strip().lower() in NON_PLANT_NAMES:
        return NON_PLANT_NAMES[r["name"].strip().lower()]
    try:
        phase = float(r["chembl_max_phase"] or "nan")
        npl, norg = float(r["np_likeness"] or "nan"), int(r["n_organisms"] or 0)
    except ValueError:
        return ""
    if phase >= 1 and npl < 0 and norg <= SUSPECT_MAX_ORGANISMS:
        return f"clinical-phase drug with NP-likeness {npl:.2f} reported from {norg} organisms: likely synthetic, check the COCONUT attribution"
    if phase >= 1 and npl < 1 and norg <= 3:
        return f"clinical-phase drug with NP-likeness {npl:.2f} reported from only {norg} organisms: possibly synthetic, check the COCONUT attribution"
    if phase >= 4 and npl < 0.5 and norg <= 50:
        return f"approved drug with NP-likeness {npl:.2f}: likely synthetic, check the COCONUT attribution"
    if npl < 0 and norg <= 3:
        return f"NP-likeness {npl:.2f} and reported from only {norg} organisms: possibly synthetic or a contaminant, check the COCONUT attribution"
    return ""


def write_csv(path: Path, cols: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def build_activity(links: list[dict]) -> tuple[list[dict], list[dict]]:
    chembl = json.loads((RAW / "chembl.json").read_text(encoding="utf-8"))
    targets = json.loads((RAW / "chembl_targets.json").read_text(encoding="utf-8"))
    potency = json.loads((RAW / "chembl_potency.json").read_text(encoding="utf-8"))
    act = []
    for r in links:
        mol = (chembl.get(r["inchikey"]) or {}).get("chembl_id")
        for tid, (p, nm, typ, doc) in sorted((potency.get(mol) or {}).items()):
            t = targets.get(tid) or {}
            if (t.get("type") or "UNKNOWN") in SKIP_TYPES:
                continue
            act.append({"species_id": r["species_id"], "inchikey": r["inchikey"], "compound_name": r["name"],
                        "chembl_id": mol, "target_chembl_id": tid, "pchembl": f"{p:.2f}", "n_measurements": nm,
                        "activity_type": typ or "", "document_chembl_id": doc or ""})
    by_t: dict[str, dict] = defaultdict(lambda: {"taxa": set(), "cpds": set(), "best": 0.0})
    for a in act:
        b = by_t[a["target_chembl_id"]]
        b["taxa"].add(a["species_id"])
        b["cpds"].add(a["inchikey"])
        b["best"] = max(b["best"], float(a["pchembl"]))
    tgt = []
    for tid, b in sorted(by_t.items()):
        t = targets[tid]
        tgt.append({"target_chembl_id": tid, "target_name": t.get("name") or "", "target_type": t.get("type") or "",
                    "organism": t.get("organism") or "", "gene_symbols": ";".join(t.get("genes") or []),
                    "uniprot": ";".join(t.get("uniprot") or []), "n_taxa": len(b["taxa"]),
                    "n_compounds": len(b["cpds"]), "best_pchembl": f"{b['best']:.2f}"})
    return act, tgt


def main() -> int:
    links = L.read_csv(L.PROCESSED / "phytomedicine_compounds.csv")
    if all((RAW / f).exists() for f in ("chembl.json", "chembl_targets.json", "chembl_potency.json")):
        act, tgt = build_activity(links)
        write_csv(ACT_CSV, ACT_COLS, act)
        write_csv(TGT_CSV, TGT_COLS, tgt)
    elif ACT_CSV.exists() and TGT_CSV.exists():
        print("dossier: ChEMBL target caches missing; reusing the committed dossier tables")
        act, tgt = L.read_csv(ACT_CSV), L.read_csv(TGT_CSV)
    else:
        sys.exit("dossier: run `python3 scripts/harvest_phytomedicine.py chembl_targets` first")

    master = {r["species_id"]: r for r in L.read_csv(L.PROCESSED / "species_master.csv")}
    prof = {r["species_id"]: r for r in L.read_csv(L.PROCESSED / "phytomedicine_profiles.csv")}
    uses = L.read_csv(L.PROCESSED / "uses.csv")
    abs_rows = L.read_csv(L.PROCESSED / "phytomedicine_abs_countries.csv")

    # compounds: every compound with activity, a name, a ChEMBL record or a structural alert
    active_iks = {a["inchikey"] for a in act}
    cpd_index: dict[str, int] = {}
    compounds, cpd_taxa = [], defaultdict(set)
    for r in links:
        ik = r["inchikey"]
        if not (ik in active_iks or r["name"] or r["chembl_id"] or r["structural_alerts"]):
            continue
        cpd_taxa[ik].add(r["species_id"])
        if ik in cpd_index:
            continue
        cpd_index[ik] = len(compounds)
        phase = r["chembl_max_phase"]
        compounds.append([ik, r["name"], r["chembl_id"], float(phase) if phase not in ("", None) else None,
                          float(r["qed"]) if r["qed"] else None, float(r["molecular_weight"]) if r["molecular_weight"] else None,
                          r["np_superclass"] or r["np_pathway"], r["structural_alerts"], int(r["n_organisms"] or 0),
                          suspect_reason(r), endogenous_reason(r["name"])])

    t_index = {t["target_chembl_id"]: i for i, t in enumerate(tgt)}
    targets = [[t["target_chembl_id"], t["target_name"], t["target_type"], t["organism"], t["gene_symbols"],
                int(t["n_taxa"]), int(t["n_compounds"])] for t in tgt]
    sp_ids = sorted(prof)
    s_index = {sid: i for i, sid in enumerate(sp_ids)}
    activity = [[s_index[a["species_id"]], cpd_index[a["inchikey"]], t_index[a["target_chembl_id"]],
                 float(a["pchembl"]), int(a["n_measurements"]), a["activity_type"], a["document_chembl_id"]]
                for a in act if a["species_id"] in s_index and a["target_chembl_id"] in t_index]

    use_cats: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for u in uses:
        if u["ailment_category"]:
            use_cats[u["species_id"]][u["ailment_category"]] += 1

    species = []
    for sid in sp_ids:
        p, m = prof[sid], master.get(sid, {})
        species.append({
            "id": sid, "name": p["accepted_name"], "family": m.get("family", ""), "rank": p["taxon_rank"],
            "slug": sid.removeprefix("sp_").replace("_", "-"), "grade": m.get("evidence_grade", ""),
            "stage": p["discovery_stage"], "n_compounds": int(p["n_compounds"] or 0),
            "n_bioactive": int(p["n_bioactive"] or 0), "n_trials": int(p["n_registered_studies"] or 0),
            "trials": p["registered_study_ids"], "pharm_records": int(p["n_atlas_pharmacology_records"] or 0),
            "alerts": p["structural_alerts"], "n_alert_cpds": int(p["n_alert_compounds"] or 0),
            "livertox": int(p["livertox_sections"] or 0), "livertox_titles": p["livertox_titles"],
            "range": p["range_countries"], "nagoya": p["nagoya_party_countries"], "non_party": p["non_party_countries"],
            "iucn": p["iucn_category"], "cites": p["cites_appendix"], "destructive": p["destructive_part_used"],
            "harvest": p["harvest_pressure_class"], "genome": p["best_assembly_level"],
            "substitutes": p["substitute_congeners"], "supply_flags": p["supply_risk_flags"],
            "supply_unknown": p["supply_risk_unknown_inputs"], "parts": m.get("parts_used", ""),
            "uses": dict(use_cats.get(sid, {})), "ethno_score": p["ethnobotanical_convergence_score"],
            "convergent": p["convergent_use_category"],
        })

    bundle = {
        "generated_from": "phytomedicine_compounds.csv + ChEMBL (pChEMBL >= 6) + phytomedicine_profiles.csv",
        "fields": {"compounds": ["inchikey", "name", "chembl_id", "max_phase", "qed", "mw", "class", "alerts", "n_organisms",
                                 "suspect_attribution", "endogenous"],
                   "targets": ["chembl_id", "name", "type", "organism", "genes", "n_taxa", "n_compounds"],
                   "activity": ["species", "compound", "target", "pchembl", "n_measurements", "type", "document"]},
        "species": species, "compounds": compounds, "targets": targets, "activity": activity,
        "compound_taxa": {cpd_index[ik]: sorted(s_index[s] for s in sids if s in s_index) for ik, sids in cpd_taxa.items()},
        "abs": [{"code": r["country_code"], "country": r["country"], "party": r["nagoya_party"] == "True",
                 "since": r["party_since"], "url": r["absch_profile"]} for r in abs_rows],
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(bundle, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"dossier: {sum(1 for c in compounds if c[9])} compounds flagged for doubtful plant attribution, "
          f"{sum(1 for c in compounds if c[10])} as endogenous human metabolites")
    print(f"dossier: {len(activity):,} taxon-compound-target links, {len(targets):,} targets, "
          f"{len(compounds):,} compounds, {len(species)} taxa -> {OUT_JSON.relative_to(L.ROOT)} "
          f"({OUT_JSON.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
