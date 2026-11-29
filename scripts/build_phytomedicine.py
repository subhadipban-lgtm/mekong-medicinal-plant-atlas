#!/usr/bin/env python3
"""Build the phytomedicine screening layer from the caches in data/raw/phytomedicine/.

Run scripts/harvest_phytomedicine.py first. This script needs no network.

Outputs
  data/processed/phytomedicine_compounds.csv     one row per atlas taxon x COCONUT compound
  data/processed/phytomedicine_profiles.csv      one row per atlas taxon (all 333)
  data/processed/phytomedicine_abs_countries.csv Nagoya Protocol status of the six basin countries
  data/processed/phytomedicine_summary.json      counts, the readiness matrix and source versions
  data/dictionary_phytomedicine.csv              field definitions for the three tables

The layer is a screening layer. It reports what public databases hold for each taxon and derives
two rule-based summaries (discovery_stage and supply_risk_flags, docs/phytomedicine_methods.md).
It makes no claim of efficacy, safety or commercial value. A taxon with no record in a source is
reported as such, which means "not found in that source", never "absent in nature".
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas_lib as L  # noqa: E402

RAW = L.RAW / "phytomedicine"
DISTINCTIVE_MAX_ORGANISMS = 5          # compound reported from at most this many species
POTENT_PCHEMBL = 6                     # pChEMBL >= 6 (i.e. <= 1 µM) on at least one target
THREATENED = {"CR", "EN", "VU", "CR/EN"}
DESTRUCTIVE_PARTS = ("root", "bark", "whole plant", "rhizome", "tuber", "heartwood", "wood", "bulb",
                     "resin-wood", "stem")
STAGES = ["clinical-study", "distinctive-bioactive", "bioactive", "chemistry-only", "no-compound-data",
          "not-assessed"]

# Structural alerts (RDKit substructure checks with connectivity rules; see alert_matcher). A match
# means the structure class is reported from the taxon, not that a product made from it is toxic.
STEROID = "[#6]1~[#6]~[#6]~[#6]2~[#6](~[#6]~1)~[#6]~[#6]~[#6]1~[#6]~2~[#6]~[#6]~[#6]2~[#6]~[#6]~[#6]~[#6]~1~2"
CARDIAC_LACTONES = ["[#6;R1]1=[#6;R1][#6;R1](=O)[#8;R1][#6;R1]1",   # butenolide (cardenolide)
                    "c1ccc(=O)oc1",                                # 2-pyranone, aromatic form (bufadienolide)
                    "[#6]1=[#6][#6](=O)[#8][#6]=[#6]1"]            # 2-pyranone, Kekulé form
PHENANTHRENE = "c1ccc2c(c1)ccc1ccccc12"
ARYL_NITRO = "[c][N+](=O)[O-]"
ARYL_COOH = "[c]C(=O)[OX2H1,OX1-]"
UNSAT_PA = "C1=CC[NX3,NX4+]2CCCC12"                          # 1,2-unsaturated necine base, incl. N-oxide
GEM_DIMETHYL = "[CH3][C;R]([CH3])"                            # triterpenoid/limonoid marker, excluded from cardiac
ALERTS = {"aristolochic_acid": "nitro and carboxylic acid both on a phenanthrene",
          "unsaturated_pyrrolizidine": "1,2-unsaturated pyrrolizidine (retronecine/heliotridine type, incl. N-oxides)",
          "cardiac_glycoside": "butenolide or 2-pyranone bonded directly to a steroid nucleus without a ring gem-dimethyl"}
ALERT_LABEL = {"aristolochic_acid": "aristolochic acid", "unsaturated_pyrrolizidine": "1,2-unsaturated pyrrolizidine alkaloid",
               "cardiac_glycoside": "cardiac glycoside (cardenolide/bufadienolide)"}

# ---- ethnobotanical convergence -------------------------------------------------------------
# Traditional-use categories are the workbook's ailment_category plus categories recognised in the
# free-text specific_use ("other" alone is too vague to compare). A category is "matched" when the
# atlas pharmacology table reports an activity that addresses it (keyword rule below).
USE_KEYWORDS = {
    "gastrointestinal": ("diarrh", "dysent", "stomach", "digest", "ulcer", "worm", "anthelmint", "constipat",
                         "colic", "liver", "jaundice", "hepat", "carminative", "flatulen", "haemorrhoid", "hemorrhoid"),
    "infectious": ("fever", "malaria", "infect", "tuberculo", "leprosy", "parasit", "antisept"),
    "dermatological": ("skin", "wound", "itch", "eczema", "ringworm", "scabies", "boil", "burn", "abscess"),
    "respiratory": ("cough", "asthma", "bronch", "cold", "sore throat", "phlegm"),
    "musculoskeletal": ("rheumat", "arthrit", "bone", "fracture", "back pain", "muscle", "sprain"),
    "neurological": ("epilep", "sedat", "headache", "insomnia", "cognitive", "convuls", "nerv"),
    "metabolic": ("diabet", "obesity", "cholesterol"),
    "reproductive": ("menstru", "postpartum", "aphrodis", "fertility", "childbirth"),
    "genitourinary": ("urin", "kidney", "diuretic", "gonorr"),
    "inflammatory": ("inflamm", "swelling", "pain", "analges"),
    "cancer": ("cancer", "tumour", "tumor"),
    "envenomation": ("snakebite", "snake bite", "venom", "insect bite", "scorpion"),
}
ACTIVITY_KEYWORDS = {
    "gastrointestinal": ("antidiarr", "antiulcer", "gastroprotect", "anthelmint", "antispasmod", "hepatoprotect", "laxative"),
    "infectious": ("antimicrob", "antibacter", "antifung", "antiviral", "antimalar", "antiplasmod", "antiparasit",
                   "anti-mrsa", "antitubercul", "leishman", "trypano", "anti-hiv"),
    "dermatological": ("wound", "antimicrob", "antibacter", "antifung", "anti-inflamm"),
    "respiratory": ("antitussive", "bronchodilat", "antiasthm", "antimicrob", "antibacter"),
    "musculoskeletal": ("anti-inflamm", "analges", "antinocicept", "antiarthrit"),
    "neurological": ("neuroprotect", "sedative", "anticonvuls", "anxiolyt", "acetylcholinesterase", "antidepress"),
    "metabolic": ("antidiabet", "glucosidase", "hypoglyc", "hypolipid", "antiobes", "amylase"),
    "reproductive": ("estrogen", "oestrogen", "aphrodis", "uterotonic", "spermat"),
    "genitourinary": ("diuretic", "antimicrob", "antibacter"),
    "inflammatory": ("anti-inflamm", "analges", "antinocicept", "immunomodul"),
    "cancer": ("cytotox", "antitumo", "anticancer", "antiprolif", "apoptos"),
    "envenomation": ("antivenom", "antivenin", "anti-venom", "snake venom"),
}
CONVERGENCE_COUNTRIES = (3, 5)        # +1 each when this many basin countries share a use category
ETHNO_BANDS = (1, 10, 50)             # +1 each at this many ethnopharmacology mentions
ETHNO_BASIN_MIN = 3                   # +1 at this many mentions that also name a basin country

SCORE_FIELDS = [
    ("n_use_records", "int", "records", "0..", "Rows for the taxon in the atlas ethnobotany table.", "uses.csv"),
    ("use_categories", "string", "n/a", "*", "Traditional-use categories (ailment_category plus categories recognised in specific_use), semicolon-separated.", "uses.csv"),
    ("convergence_countries", "string", "countries", ["0", "1", "2", "3", "4", "5", "6", "unknown"], "Largest number of basin countries reporting the same use category (unknown = no use record).", "uses.csv"),
    ("convergent_use_category", "string", "n/a", "*", "The use category reported from that many countries (ties joined with ';').", "uses.csv"),
    ("use_activity_matches", "string", "n/a", "*", "Use categories that a reported activity in the atlas pharmacology table addresses (keyword rule).", "uses.csv + pharmacology.csv"),
    ("n_use_sources", "int", "sources", "0..", "Distinct source citations behind the use records; 1 means a single compilation, so countries are not independent informants.", "uses.csv"),
    ("ethnobotanical_convergence_score", "string", "points", ["0", "1", "2", "3", "unknown"],
     f"+1 if >= {CONVERGENCE_COUNTRIES[0]} basin countries report the same use category, +1 if >= {CONVERGENCE_COUNTRIES[1]}, +1 if a traditional use is matched by a reported pharmacological activity. unknown = no use record.", "derived"),
    ("epmc_mentions", "string", "papers", "*", "Europe PMC records naming the accepted name in title or abstract (blank = not searched).", "Europe PMC REST"),
    ("ethnopharm_mentions", "string", "papers", "*", "Of those, records whose title or abstract also uses an ethnopharmacology term (ethnobotany, ethnomedicine, traditional or folk medicine, traditional use...).", "Europe PMC REST"),
    ("ethnopharm_basin_mentions", "string", "papers", "*", "Of those, records that also name a basin country or people (Thailand, Lao, Khmer, Vietnam, Myanmar, Yunnan, Mekong...).", "Europe PMC REST"),
    ("j_ethnopharmacol_papers", "string", "papers", "*", "Records naming the taxon in the Journal of Ethnopharmacology.", "Europe PMC REST"),
    ("ethnopharmacology_score", "string", "points", ["0", "1", "2", "3", "4", "unknown"],
     f"+1 each at >= {ETHNO_BANDS[0]}, >= {ETHNO_BANDS[1]} and >= {ETHNO_BANDS[2]} ethnopharmacology mentions, +1 at >= {ETHNO_BASIN_MIN} mentions that also name a basin country. unknown = genus-level or not searched.", "derived"),
    ("bioeconomy_potential_score", "string", "points", ["0", "1", "2", "3", "4", "5", "6", "unknown"],
     "Opportunity points (lower bound; unknown inputs score 0): research or market interest, discovery signal, convergent traditional use, recorded trade, cultivation feasibility, genome available. See bioeconomy_potential_basis. Distinct from the human-coded bioeconomy_priority_tier.", "derived"),
    ("bioeconomy_potential_basis", "string", "n/a", "*", "The opportunity points the taxon earned, semicolon-separated.", "derived"),
    ("bioeconomy_constraints", "string", "n/a", "*", "Factors that limit development: structural alert, threatened, CITES-listed, destructive harvest (semicolon-separated).", "derived"),
    ("bioeconomy_potential_class", "string", "n/a", ["high", "moderate", "low", "unknown"],
     "high = >= 4 points and no structural alert or threatened status; moderate = 2-3 points, or >= 4 with such a constraint; low = 0-1 points; unknown = genus-level.", "derived"),
    ("bioeconomy_unknown_inputs", "string", "n/a", "*", "Opportunity inputs that are unknown for the taxon, so the score is a lower bound.", "derived"),
]

PROFILE_FIELDS = [
    # field, type, unit, allowed, definition, source
    ("species_id", "string", "n/a", "re:sp_[a-z0-9_]+", "Join key to species_master.csv.", "n/a"),
    ("accepted_name", "string", "n/a", "*", "Accepted name, copied from species_master.csv.", "species_master.csv"),
    ("taxon_rank", "string", "n/a", ["species", "genus"], "Genus-level taxa are not screened.", "species_master.csv"),
    ("n_compounds", "int", "compounds", "0..", "Distinct InChIKeys whose COCONUT organism list names the taxon (accepted name, WFO name or a GBIF synonym).", "COCONUT 10-2025"),
    ("n_compound_superclasses", "int", "classes", "0..", "Distinct NP-Classifier superclasses among those compounds.", "COCONUT 10-2025"),
    ("top_pathways", "string", "n/a", "*", "Up to three NP-Classifier pathways with compound counts, most frequent first.", "COCONUT 10-2025"),
    ("n_druglike", "int", "compounds", "0..", "Compounds with at most one Lipinski violation and QED >= 0.5.", "COCONUT 10-2025 (computed descriptors)"),
    ("n_distinctive", "int", "compounds", "0..", f"Compounds that COCONUT reports from at most {DISTINCTIVE_MAX_ORGANISMS} species.", "COCONUT 10-2025"),
    ("n_in_chembl", "int", "compounds", "0..", "Compounds with a ChEMBL molecule record (InChIKey match).", "ChEMBL REST API"),
    ("n_bioactive", "int", "compounds", "0..", f"Compounds with pChEMBL >= {POTENT_PCHEMBL} on at least one target.", "ChEMBL REST API"),
    ("n_distinctive_bioactive", "int", "compounds", "0..", "Compounds that are both distinctive and bioactive.", "COCONUT + ChEMBL"),
    ("n_potent_targets", "int", "targets", "0..", f"Distinct ChEMBL targets hit at pChEMBL >= {POTENT_PCHEMBL} by any compound of the taxon.", "ChEMBL REST API"),
    ("n_clinical_compounds", "int", "compounds", "0..", "Compounds with ChEMBL max_phase >= 1 (any indication; often ubiquitous metabolites).", "ChEMBL REST API"),
    ("clinical_compound_names", "string", "n/a", "*", "Up to five ChEMBL preferred names of those compounds, highest phase first.", "ChEMBL REST API"),
    ("n_registered_studies", "int", "studies", "0..", "ClinicalTrials.gov studies whose intervention field names the accepted name (retrieval count, not validated).", "ClinicalTrials.gov API v2"),
    ("registered_study_ids", "string", "n/a", "*", "Up to five NCT identifiers.", "ClinicalTrials.gov API v2"),
    ("n_atlas_pharmacology_records", "int", "records", "0..", "Rows for the taxon in the atlas pharmacology table.", "pharmacology.csv"),
    ("discovery_stage", "string", "n/a", STAGES, "Derived rule, docs/phytomedicine_methods.md.", "derived"),
    ("structural_alerts", "string", "n/a", "*", "Semicolon-separated structural alert classes among compounds matched on the accepted name (synonym-only links are excluded because they are the noisiest).", "COCONUT structures + RDKit"),
    ("n_alert_compounds", "int", "compounds", "0..", "Accepted-name compounds matching any structural alert.", "COCONUT structures + RDKit"),
    ("n_synonym_only_compounds", "int", "compounds", "0..", "Compounds linked to the taxon only through a GBIF synonym.", "COCONUT 10-2025"),
    ("livertox_sections", "int", "sections", "0..", "LiverTox (NCBI Bookshelf) sections that name the taxon.", "NCBI E-utilities"),
    ("livertox_titles", "string", "n/a", "*", "Titles of up to three of those sections.", "NCBI E-utilities"),
    ("n_rhea_compounds", "int", "compounds", "0..", "Compounds that take part in at least one curated Rhea enzymatic reaction.", "Rhea"),
    ("genome_assemblies", "int", "assemblies", "0..", "NCBI genome assemblies for the species (exact name).", "NCBI Datasets API v2"),
    ("best_assembly_level", "string", "n/a", ["Complete Genome", "Chromosome", "Scaffold", "Contig", ""], "Most contiguous assembly level available.", "NCBI Datasets API v2"),
    ("range_countries", "string", "n/a", "*", "Basin countries the taxon is recorded in (workbook list, else GBIF occurrence countries).", "species_master.csv"),
    ("nagoya_party_countries", "string", "n/a", "*", "Range countries that are Parties to the Nagoya Protocol.", "CBD country API / ABS Clearing-House"),
    ("non_party_countries", "string", "n/a", "*", "Range countries that are not Parties to the Nagoya Protocol.", "CBD country API / ABS Clearing-House"),
    ("iucn_category", "string", "n/a", "*", "IUCN category as recorded in species_master.csv (blank = not recorded).", "species_master.csv"),
    ("cites_appendix", "string", "n/a", "*", "CITES appendix as recorded in species_master.csv.", "species_master.csv"),
    ("destructive_part_used", "string", "n/a", ["yes", "no", "unknown"], "Recorded parts used include roots, bark, rhizomes, tubers, wood, stems or the whole plant.", "species_master.csv parts_used"),
    ("harvest_pressure_class", "string", "n/a", "*", "Harvest-pressure proxy class from the Sustainability layer (blank = not assessed).", "harvest_pressure_summary.csv"),
    ("n_substitute_congeners", "int", "species", "0..", "Same-genus species outside the atlas that COCONUT reports with at least one of the taxon's bioactive compounds. Threat status not checked.", "COCONUT + ChEMBL"),
    ("substitute_congeners", "string", "n/a", "*", "Up to five of those congeners.", "COCONUT + ChEMBL"),
    ("supply_risk_flags", "string", "n/a", "*", "Semicolon-separated flags: threatened, CITES-listed, destructive-harvest, high-harvest-pressure.", "derived"),
    ("n_supply_risk_flags", "int", "flags", "0..4", "Number of supply_risk_flags.", "derived"),
    ("supply_risk_unknown_inputs", "string", "n/a", "*", "Risk inputs that are unknown for the taxon, so n_supply_risk_flags is a lower bound.", "derived"),
    *SCORE_FIELDS,
]

COMPOUND_FIELDS = [
    ("species_id", "string", "n/a", "re:sp_[a-z0-9_]+", "Atlas taxon.", "n/a"),
    ("coconut_id", "string", "n/a", "*", "COCONUT identifier.", "COCONUT 10-2025"),
    ("inchikey", "string", "n/a", "*", "Standard InChIKey.", "COCONUT 10-2025"),
    ("name", "string", "n/a", "*", "COCONUT compound name.", "COCONUT 10-2025"),
    ("organism_verbatim", "string", "n/a", "*", "Organism strings in COCONUT that matched the taxon, '|'-separated.", "COCONUT 10-2025"),
    ("name_match", "string", "n/a", ["accepted", "synonym"], "accepted when a matching organism string is the accepted (GBIF or WFO) name; synonym when only a GBIF synonym matched.", "derived"),
    ("n_organisms", "int", "species", "0..", "Species COCONUT reports the compound from.", "COCONUT 10-2025"),
    ("np_pathway", "string", "n/a", "*", "NP-Classifier pathway.", "COCONUT 10-2025"),
    ("np_superclass", "string", "n/a", "*", "NP-Classifier superclass.", "COCONUT 10-2025"),
    ("molecular_weight", "float", "g/mol", "*", "Molecular weight.", "COCONUT 10-2025"),
    ("qed", "float", "n/a", "*", "QED drug-likeness (0-1).", "COCONUT 10-2025"),
    ("np_likeness", "float", "n/a", "*", "NP-likeness score.", "COCONUT 10-2025"),
    ("lipinski_violations", "int", "n/a", "*", "Rule-of-five violations.", "COCONUT 10-2025"),
    ("chembl_id", "string", "n/a", "*", "ChEMBL molecule id (blank = not in ChEMBL).", "ChEMBL"),
    ("chembl_max_phase", "string", "n/a", "*", "ChEMBL max_phase (blank = none recorded).", "ChEMBL"),
    ("n_potent_targets", "int", "targets", "0..", f"Distinct targets with pChEMBL >= {POTENT_PCHEMBL}.", "ChEMBL"),
    ("in_rhea", "bool", "n/a", ["True", "False"], "Takes part in a curated Rhea reaction.", "Rhea"),
    ("structural_alerts", "string", "n/a", "*", "Structural alert classes matched.", "RDKit SMARTS"),
]

ABS_FIELDS = [
    ("country_code", "string", "n/a", L.BASIN_COUNTRIES, "ISO 3166-1 alpha-2.", "n/a"),
    ("country", "string", "n/a", "*", "Country name.", "n/a"),
    ("nagoya_party", "bool", "n/a", ["True", "False"], "Party to the Nagoya Protocol on Access and Benefit-sharing.", "CBD country API"),
    ("party_since", "date", "n/a", "*", "Date the Protocol entered into force for the country.", "CBD country API"),
    ("instrument", "string", "n/a", "*", "Ratification, accession or approval.", "CBD country API"),
    ("absch_profile", "string", "n/a", "*", "ABS Clearing-House country profile (permits, checkpoints, national focal point).", "ABS Clearing-House"),
    ("n_atlas_taxa", "int", "taxa", "0..", "Atlas taxa whose range includes the country.", "species_master.csv"),
]


def require(name: str) -> Path:
    p = RAW / name
    if not p.exists():
        sys.exit(f"missing {p}: run scripts/harvest_phytomedicine.py first")
    return p


def fnum(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def alert_matcher():
    from rdkit import Chem, RDLogger
    RDLogger.DisableLog("rdApp.*")
    S = Chem.MolFromSmarts
    steroid, phen, nitro, cooh, pa = S(STEROID), S(PHENANTHRENE), S(ARYL_NITRO), S(ARYL_COOH), S(UNSAT_PA)
    gem = S(GEM_DIMETHYL)
    lactones = [S(x) for x in CARDIAC_LACTONES]

    def cardiac(m) -> bool:
        st = {a for match in m.GetSubstructMatches(steroid) for a in match}
        if not st or any(x[1] in st for x in m.GetSubstructMatches(gem)):
            return False
        for pat in lactones:
            for ring in m.GetSubstructMatches(pat):
                if set(ring) & st:
                    continue
                if any(nb.GetIdx() in st for a in ring for nb in m.GetAtomWithIdx(a).GetNeighbors()):
                    return True
        return False

    def aristolochic(m) -> bool:
        ph = {a for match in m.GetSubstructMatches(phen) for a in match}
        return bool(ph) and any(x[0] in ph for x in m.GetSubstructMatches(nitro)) \
            and any(x[0] in ph for x in m.GetSubstructMatches(cooh))

    def match(smiles: str) -> list[str]:
        mol = Chem.MolFromSmiles(smiles or "")
        if mol is None:
            return []
        hits = []
        if aristolochic(mol):
            hits.append("aristolochic_acid")
        if mol.HasSubstructMatch(pa):
            hits.append("unsaturated_pyrrolizidine")
        if cardiac(mol):
            hits.append("cardiac_glycoside")
        return hits
    return match


def use_categories(u: dict) -> set[str]:
    cats = {u["ailment_category"]} - {"other", ""}
    text = (u.get("specific_use") or "").lower()
    cats |= {c for c, kws in USE_KEYWORDS.items() if any(k in text for k in kws)}
    return cats


def activity_categories(rows: list[dict]) -> set[str]:
    text = " ".join((r.get("reported_activity") or "") + " " + (r.get("assay_or_study_type") or "") for r in rows).lower()
    return {c for c, kws in ACTIVITY_KEYWORDS.items() if any(k in text for k in kws)}


def basin_codes(text: str) -> set[str]:
    return {c.strip().split("-")[0] for c in (text or "").replace(";", ",").split(",") if c.strip()} & set(L.BASIN_COUNTRIES)


def scores(t: dict, prof: dict, uses: list[dict], pharm_rows: list[dict], ep: dict | None, cult: str) -> dict:
    """Ethnobotanical convergence, ethnopharmacology literature and bioeconomy potential for one taxon."""
    is_species = t["taxon_rank"] == "species"
    out = {"n_use_records": len(uses), "n_use_sources": len({u["source_id"] for u in uses})}
    by_cat: dict[str, set[str]] = defaultdict(set)
    for u in uses:
        for c in use_categories(u):
            by_cat[c] |= basin_codes(u["country"])
    out["use_categories"] = "; ".join(sorted(by_cat))
    matches = sorted(set(by_cat) & activity_categories(pharm_rows))
    out["use_activity_matches"] = "; ".join(matches)
    if not uses:
        conv, conv_score, out["convergent_use_category"] = None, "unknown", ""
    else:
        conv = max((len(v) for v in by_cat.values()), default=0)
        out["convergent_use_category"] = "; ".join(sorted(c for c, v in by_cat.items() if len(v) == conv and conv))
        conv_score = str(sum(conv >= k for k in CONVERGENCE_COUNTRIES) + (1 if matches else 0))
    out["convergence_countries"] = "unknown" if conv is None else str(conv)
    out["ethnobotanical_convergence_score"] = conv_score

    if is_species and ep:
        out.update({"epmc_mentions": ep["all"], "ethnopharm_mentions": ep["ethno"],
                    "ethnopharm_basin_mentions": ep["ethno_basin"], "j_ethnopharmacol_papers": ep["j_ethnopharmacol"]})
        out["ethnopharmacology_score"] = str(sum(ep["ethno"] >= k for k in ETHNO_BANDS) + (ep["ethno_basin"] >= ETHNO_BASIN_MIN))
    else:
        out.update({"epmc_mentions": "", "ethnopharm_mentions": "", "ethnopharm_basin_mentions": "",
                    "j_ethnopharmacol_papers": "", "ethnopharmacology_score": "unknown"})

    if not is_species:
        out.update({"bioeconomy_potential_score": "unknown", "bioeconomy_potential_basis": "",
                    "bioeconomy_constraints": "", "bioeconomy_potential_class": "unknown",
                    "bioeconomy_unknown_inputs": "genus-level entry"})
        return out
    basis, unknown = [], []
    if (ep and ep["ethno"] >= ETHNO_BANDS[1]) or int(prof["n_registered_studies"] or 0) > 0:
        basis.append("research or market interest")
    elif not ep:
        unknown.append("literature")
    if prof["discovery_stage"] in ("clinical-study", "distinctive-bioactive"):
        basis.append("discovery signal")
    if conv is not None and conv >= CONVERGENCE_COUNTRIES[0]:
        basis.append("convergent traditional use")
    elif conv is None:
        unknown.append("traditional use")
    if (t.get("trade_status") or "").strip() or t["cites_appendix"] == "II":
        basis.append("recorded trade")
    else:
        unknown.append("trade")       # absence of a trade note is not evidence of no trade
    if cult in ("high", "moderate"):
        basis.append("cultivation feasible")
    elif not cult:
        unknown.append("cultivation feasibility")
    if int(prof["genome_assemblies"] or 0) > 0:
        basis.append("genome available")
    constraints = []
    if prof["structural_alerts"]:
        constraints.append("structural alert")
    for flag in ("threatened", "CITES-listed", "destructive-harvest"):
        if flag in prof["supply_risk_flags"].split(";"):
            constraints.append(flag.replace("-", " "))
    pts = len(basis)
    hard = "structural alert" in constraints or "threatened" in constraints
    cls = "high" if pts >= 4 and not hard else "moderate" if pts >= 2 else "low"
    out.update({"bioeconomy_potential_score": str(pts), "bioeconomy_potential_basis": "; ".join(basis),
                "bioeconomy_constraints": "; ".join(constraints), "bioeconomy_potential_class": cls,
                "bioeconomy_unknown_inputs": "; ".join(unknown)})
    return out


def write_csv(path: Path, fields: list[tuple], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=[f[0] for f in fields])
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    species = L.read_csv(L.PROCESSED / "species_master.csv")
    coconut = L.read_csv(require("coconut_atlas.csv"))
    congeners = L.read_csv(require("coconut_congeners.csv"))
    chembl = json.loads(require("chembl.json").read_text())
    ctgov = json.loads(require("ctgov.json").read_text())
    livertox = json.loads(require("livertox.json").read_text())
    rhea = json.loads(require("rhea.json").read_text())
    genomes = json.loads(require("genomes.json").read_text())
    abs_ = json.loads(require("abs.json").read_text())
    meta = json.loads(require("coconut_meta.json").read_text())
    rhea_keys = set(rhea["inchikeys"])
    pharm_rows = defaultdict(list)
    for r in L.read_csv(L.PROCESSED / "pharmacology.csv"):
        pharm_rows[r["species_id"]].append(r)
    pharm = Counter({k: len(v) for k, v in pharm_rows.items()})
    uses_by = defaultdict(list)
    for r in L.read_csv(L.PROCESSED / "uses.csv"):
        uses_by[r["species_id"]].append(r)
    ethno_path = RAW / "ethnopharm.json"
    ethno = json.loads(ethno_path.read_text())["taxa"] if ethno_path.exists() else {}
    if not ethno:
        print("phytomedicine: ethnopharm.json missing; ethnopharmacology scores will read unknown")
    cult = {r["species_id"]: r["cultivation_feasibility_class"] for r in L.read_csv(L.PROCESSED / "cultivation_summary.csv")}
    pressure = {r["species_id"]: r["harvest_pressure_class"] for r in L.read_csv(L.PROCESSED / "harvest_pressure_summary.csv")}
    match_alerts = alert_matcher()

    # ---- compound table (one row per taxon x InChIKey)
    by_taxon: dict[str, dict[str, dict]] = defaultdict(dict)
    alert_cache: dict[str, list[str]] = {}
    accepted_keys = {t["species_id"]: {L.normalize_species(t["accepted_name"]), L.normalize_species(t.get("wfo_accepted_name"))}
                     for t in species}
    for r in coconut:
        ik = r["standard_inchi_key"]
        if not ik or ik in by_taxon[r["species_id"]]:
            continue
        if ik not in alert_cache:
            alert_cache[ik] = match_alerts(r["canonical_smiles"])
        ch = chembl.get(ik, {})
        by_taxon[r["species_id"]][ik] = {
            "species_id": r["species_id"], "coconut_id": r["identifier"], "inchikey": ik, "name": r["name"],
            "organism_verbatim": r["organism_verbatim"],
            "name_match": "accepted" if any(L.normalize_species(o) in accepted_keys[r["species_id"]]
                                            for o in r["organism_verbatim"].split("|")) else "synonym",
            "n_organisms": r["n_organisms"],
            "np_pathway": r["np_classifier_pathway"], "np_superclass": r["np_classifier_superclass"],
            "molecular_weight": r["molecular_weight"], "qed": r["qed_drug_likeliness"], "np_likeness": r["np_likeness"],
            "lipinski_violations": r["lipinski_rule_of_five_violations"],
            "chembl_id": ch.get("chembl_id") or "", "chembl_max_phase": "" if ch.get("max_phase") in (None, "") else str(ch.get("max_phase")),
            "n_potent_targets": len(ch.get("potent_targets", [])), "in_rhea": str(ik in rhea_keys),
            "structural_alerts": ";".join(alert_cache[ik]), "_targets": ch.get("potent_targets", []),
            "_pref": ch.get("pref_name") or r["name"]}
    compound_rows = [{k: v for k, v in c.items() if not k.startswith("_")}
                     for sid in sorted(by_taxon) for c in sorted(by_taxon[sid].values(), key=lambda c: c["inchikey"])]

    congener_by_key: dict[str, set[str]] = defaultdict(set)
    for r in congeners:
        congener_by_key[r["standard_inchi_key"]].add(r["congener"])

    parties = {iso for iso, c in abs_["countries"].items() if c["nagoya_party"]}
    profiles, matrix = [], Counter()
    country_taxa = Counter()
    for t in species:
        sid = t["species_id"]
        comps = list(by_taxon.get(sid, {}).values())
        is_species = t["taxon_rank"] == "species"
        bioactive = [c for c in comps if c["n_potent_targets"] > 0]
        distinctive = [c for c in comps if 0 < int(c["n_organisms"] or 0) <= DISTINCTIVE_MAX_ORGANISMS]
        dist_bio = [c for c in distinctive if c["n_potent_targets"] > 0]
        clinical = sorted((c for c in comps if fnum(c["chembl_max_phase"], 0) >= 1),
                          key=lambda c: -fnum(c["chembl_max_phase"], 0))
        trials = ctgov.get(sid, {"total": 0, "studies": []})
        lt = livertox.get(sid, {"count": 0, "titles": []})
        gn = genomes.get(sid, {"assemblies": []})
        levels = [a["level"] for a in gn["assemblies"] if a.get("level")]
        best_level = next((lv for lv in ["Complete Genome", "Chromosome", "Scaffold", "Contig"] if lv in levels), "")
        pathways = Counter(c["np_pathway"] for c in comps if c["np_pathway"])
        acc = [c for c in comps if c["name_match"] == "accepted"]
        alerts = sorted({a for c in acc for a in c["structural_alerts"].split(";") if a})

        if not is_species:
            stage = "not-assessed"
        elif trials["total"] > 0:
            stage = "clinical-study"
        elif dist_bio:
            stage = "distinctive-bioactive"
        elif bioactive:
            stage = "bioactive"
        elif comps:
            stage = "chemistry-only"
        else:
            stage = "no-compound-data"

        rng = [c for c in (t["countries_present"] or t.get("occurrence_countries", "")).replace(";", ",").split(",") if c]
        for c in rng:
            country_taxa[c] += 1
        parts = [p.strip().lower() for p in t["parts_used"].replace(";", ",").split(",") if p.strip()]
        destructive = "unknown" if not parts else ("yes" if any(p.startswith(DESTRUCTIVE_PARTS) for p in parts) else "no")
        iucn = t["iucn_category_code"] or t.get("iucn_category_code_gbif", "")
        flags, unknown = [], []
        if not iucn:
            unknown.append("IUCN category")
        elif iucn in THREATENED:
            flags.append("threatened")
        if t["cites_appendix"] in ("I", "II"):
            flags.append("CITES-listed")
        elif t["cites_appendix"] in ("unknown", ""):
            unknown.append("CITES appendix")
        if destructive == "yes":
            flags.append("destructive-harvest")
        elif destructive == "unknown":
            unknown.append("parts used")
        hp = pressure.get(sid, "")
        if hp in ("high", "very high"):
            flags.append("high-harvest-pressure")
        elif not hp:
            unknown.append("harvest pressure")
        bio_keys = {c["inchikey"] for c in bioactive}
        genus = t["genus"].lower()
        subs = sorted({g for k in bio_keys for g in congener_by_key.get(k, ()) if g.split()[0] == genus})

        profiles.append({
            "species_id": sid, "accepted_name": t["accepted_name"], "taxon_rank": t["taxon_rank"],
            "n_compounds": len(comps), "n_compound_superclasses": len({c["np_superclass"] for c in comps if c["np_superclass"]}),
            "top_pathways": "; ".join(f"{p} ({n})" for p, n in pathways.most_common(3)),
            "n_druglike": sum(1 for c in comps if fnum(c["lipinski_violations"], 9) <= 1 and fnum(c["qed"], 0) >= 0.5),
            "n_distinctive": len(distinctive), "n_in_chembl": sum(1 for c in comps if c["chembl_id"]),
            "n_bioactive": len(bioactive), "n_distinctive_bioactive": len(dist_bio),
            "n_potent_targets": len({x for c in comps for x in c["_targets"]}),
            "n_clinical_compounds": len(clinical),
            "clinical_compound_names": "",  # filled below
            "n_registered_studies": trials["total"],
            "registered_study_ids": "; ".join(s["nct"] for s in trials["studies"][:5] if s.get("nct")),
            "n_atlas_pharmacology_records": pharm.get(sid, 0), "discovery_stage": stage,
            "structural_alerts": ";".join(alerts), "n_alert_compounds": sum(1 for c in acc if c["structural_alerts"]),
            "n_synonym_only_compounds": len(comps) - len(acc),
            "livertox_sections": lt["count"], "livertox_titles": " | ".join(lt.get("titles", [])[:3]),
            "n_rhea_compounds": sum(1 for c in comps if c["in_rhea"] == "True"),
            "genome_assemblies": len(gn["assemblies"]), "best_assembly_level": best_level,
            "range_countries": ",".join(rng),
            "nagoya_party_countries": ",".join(c for c in rng if c in parties),
            "non_party_countries": ",".join(c for c in rng if c not in parties),
            "iucn_category": iucn, "cites_appendix": t["cites_appendix"],
            "destructive_part_used": destructive, "harvest_pressure_class": hp,
            "n_substitute_congeners": len(subs), "substitute_congeners": "; ".join(s.capitalize() for s in subs[:5]),
            "supply_risk_flags": ";".join(flags), "n_supply_risk_flags": len(flags),
            "supply_risk_unknown_inputs": "; ".join(unknown)})
        profiles[-1].update(scores(t, profiles[-1], uses_by.get(sid, []), pharm_rows.get(sid, []),
                                   ethno.get(sid), cult.get(sid, "")))
        if is_species:
            matrix[(stage, min(len(flags), 3))] += 1

    # names of the clinical-phase compounds, highest phase first
    for p, t in zip(profiles, species):
        comps = sorted((c for c in by_taxon.get(t["species_id"], {}).values() if fnum(c["chembl_max_phase"], 0) >= 1),
                       key=lambda c: (-fnum(c["chembl_max_phase"], 0), (c["_pref"] or "").lower()))
        names = list(dict.fromkeys((c["_pref"] or "").lower() for c in comps if c["_pref"]))
        p["clinical_compound_names"] = "; ".join(names[:5])

    abs_rows = [{"country_code": iso, "country": c["country"], "nagoya_party": str(bool(c["nagoya_party"])),
                 "party_since": c["nagoya_party"] or "", "instrument": c.get("instrument") or "",
                 "absch_profile": c["absch_profile"], "n_atlas_taxa": country_taxa.get(iso, 0)}
                for iso, c in abs_["countries"].items()]

    write_csv(L.PROCESSED / "phytomedicine_compounds.csv", COMPOUND_FIELDS, compound_rows)
    write_csv(L.PROCESSED / "phytomedicine_profiles.csv", PROFILE_FIELDS, profiles)
    write_csv(L.PROCESSED / "phytomedicine_abs_countries.csv", ABS_FIELDS, abs_rows)
    with (L.ROOT / "data" / "dictionary_phytomedicine.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["table", "field", "type", "units", "allowed_values", "definition", "source"])
        for table, fields in (("phytomedicine_profiles", PROFILE_FIELDS), ("phytomedicine_compounds", COMPOUND_FIELDS),
                              ("phytomedicine_abs_countries", ABS_FIELDS)):
            for f in fields:
                allowed = " / ".join(f[3]) if isinstance(f[3], list) else f[3]
                w.writerow([table, f[0], f[1], f[2], allowed, f[4], f[5]])

    screened = [p for p in profiles if p["taxon_rank"] == "species"]
    summary = {
        "taxa": len(profiles), "taxa_screened": len(screened),
        "taxa_with_compounds": sum(1 for p in screened if p["n_compounds"]),
        "taxon_compound_links": len(compound_rows),
        "distinct_compounds": len({r["inchikey"] for r in compound_rows}),
        "taxa_bioactive": sum(1 for p in screened if p["n_bioactive"]),
        "taxa_distinctive_bioactive": sum(1 for p in screened if p["n_distinctive_bioactive"]),
        "taxa_with_registered_studies": sum(1 for p in screened if p["n_registered_studies"]),
        "taxa_with_alerts": sum(1 for p in screened if p["structural_alerts"]),
        "taxa_in_livertox": sum(1 for p in screened if p["livertox_sections"]),
        "taxa_with_genome": sum(1 for p in screened if p["genome_assemblies"]),
        "taxa_with_rhea_compound": sum(1 for p in screened if p["n_rhea_compounds"]),
        "taxa_with_substitutes": sum(1 for p in screened if p["n_substitute_congeners"]),
        "stage_counts": {s: sum(1 for p in profiles if p["discovery_stage"] == s) for s in STAGES},
        "alert_counts": {k: sum(1 for p in screened if k in p["structural_alerts"].split(";")) for k in ALERTS},
        "matrix": {f"{s}|{k}": matrix.get((s, k), 0) for s in STAGES[:-1] for k in range(4)},
        "convergence_score_counts": dict(sorted(Counter(p["ethnobotanical_convergence_score"] for p in screened).items())),
        "ethnopharmacology_score_counts": dict(sorted(Counter(p["ethnopharmacology_score"] for p in screened).items())),
        "bioeconomy_class_counts": dict(sorted(Counter(p["bioeconomy_potential_class"] for p in screened).items())),
        "bioeconomy_score_counts": dict(sorted(Counter(p["bioeconomy_potential_score"] for p in screened).items())),
        "taxa_with_use_activity_match": sum(1 for p in screened if p["use_activity_matches"]),
        "taxa_with_ethnopharm_mention": sum(1 for p in screened if str(p["ethnopharm_mentions"]) not in ("", "0")),
        "sources": {
            "coconut": meta,
            "rhea_release": rhea["release"], "rhea_harvested": rhea.get("harvested"),
            "abs_harvested": abs_.get("harvested"),
            "chembl_molecules_cached": len(chembl), "ctgov_taxa_cached": len(ctgov),
            "livertox_taxa_cached": len(livertox), "genome_taxa_cached": len(genomes),
            "ethnopharm_taxa_cached": len(ethno),
            "ethnopharm_harvested": json.loads(ethno_path.read_text()).get("harvested") if ethno_path.exists() else None},
        "parameters": {"distinctive_max_organisms": DISTINCTIVE_MAX_ORGANISMS, "potent_pchembl": POTENT_PCHEMBL,
                       "destructive_parts": list(DESTRUCTIVE_PARTS), "threatened": sorted(THREATENED),
                       "convergence_countries": list(CONVERGENCE_COUNTRIES), "ethno_bands": list(ETHNO_BANDS),
                       "ethno_basin_min": ETHNO_BASIN_MIN},
    }
    L.write_json(L.PROCESSED / "phytomedicine_summary.json", summary)
    # keep the Data-catalog row counts in step with the tables
    reg_path = L.PROCESSED / "zenodo_registry.csv"
    if reg_path.exists():
        reg = L.read_csv(reg_path)
        counts = {"phytomedicine_profiles": len(profiles), "phytomedicine_compounds": len(compound_rows),
                  "phytomedicine_abs_countries": len(abs_rows)}
        for r in reg:
            if r["dataset_id"] in counts:
                r["rows"] = counts[r["dataset_id"]]
        with reg_path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(reg[0]))
            w.writeheader()
            w.writerows(reg)
    print(f"phytomedicine: {summary['taxa_with_compounds']}/{summary['taxa_screened']} taxa with compounds, "
          f"{summary['distinct_compounds']:,} distinct compounds, stages {summary['stage_counts']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
