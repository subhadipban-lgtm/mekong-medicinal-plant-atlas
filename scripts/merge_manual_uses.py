#!/usr/bin/env python3
"""Merge hand-extracted material into the generated tables.

Four jobs, all idempotent:

1. Use rows: every `atlas_detail/sources/*_uses.csv` in the private evidence pipeline
   (in `uses.csv` column shape) is merged
   into `data/processed/uses.csv`.
2. Added taxa: species recorded in the SRC-011 Thorel survey
   (`atlas_detail/sources/thorel_book_pubmed.csv`, private) that have medicinal literature and are not
   already in the atlas are appended to `data/processed/species_master.csv`.
3. Bioeconomy profile rows: one all-unknown row per added taxon, so the
   species/profile count gate keeps holding. `coded_confidence` is `low`, which
   is the value the source rows use for a taxon with no coded value chain.
4. `bioeconomy_priority_summary.csv` is recomputed from the profiles table, since
   gate 14 requires the tier counts to sum to the profile count.

Every added taxon carries no occurrence, medicinal-use or conservation data: the
only authority is WCVP (SRC-020) for accepted name and family. Fields that would
assert data we do not have stay empty, `mekong_basin_presence` is `unknown`, and
`evidence_grade` is `D` (insufficient verification).

Also refreshes `references.csv` and `sources/source_register.csv` from
`build_tables.SOURCES`, so a changed source note is reflected without the
private workbook.

Runs after `build_tables.py` in build.sh, which rewrites the generated tables.

The hand-extracted inputs are record-level, so they live in the private evidence pipeline
(ENGINE_DIR, default ../mekong-evidence-engine) under atlas_detail/sources/, like the detail
tables scripts/link_detail.py links in. Without them the script stops rather than silently
dropping the added taxa and use rows.
"""
from __future__ import annotations

import csv
import glob
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas_lib as L  # noqa: E402
from build_tables import SOURCES  # noqa: E402

ENGINE = Path(os.environ.get("ENGINE_DIR", L.ROOT.parent / "mekong-evidence-engine")).resolve()
DETAIL_SOURCES = ENGINE / "atlas_detail" / "sources"

USE_FIELDS = ["use_id", "species_id", "country", "ethnic_group", "ailment_category",
              "specific_use", "used_part", "preparation", "administration", "source_id",
              "evidence_grade", "source_citation", "grade_basis", "resolved_doi", "notes"]

CONFIDENCE = ("high", "medium", "low")


# Shape of a profile row for a taxon with no coded value-chain, copied from the
# generated table's own convention. market_price_* are blank because prices are
# required to be numeric/ISO when present; bioeconomy_profile_available is False.
PROFILE_TEMPLATE = {
    "species_id": "",
    "value_chain_type": "unknown",
    "trade_exposure": "unknown",
    "certification_readiness": "unknown",
    "livelihood_dependence": "unknown",
    "equity_flag": "unknown",
    "valuation_method": "unknown",
    "market_price_proxy": "",
    "market_price_currency_unit": "",
    "market_price_date": "",
    "market_price_source_id": "",
    "coded_confidence": "low",
    "coded_by": "zcode_2026-12-04",
    "reviewed_by": "pending",
    "source_ids": "BIOSRC-001; BIOSRC-002; BIOSRC-003; BIOSRC-005",
    "bioeconomy_priority_tier": "unknown",
    "bioeconomy_profile_available": "False",
    "notes": "No value-chain evidence for this taxon in the coded bioeconomy corpus. Fields are unknown by rule, not omission; no pharmacology-corpus inference.",
}


def slug_id(name: str) -> str:
    """'Acorus gramineus' -> 'sp_acorus_gramineus' (schema: re:sp_[a-z0-9_]+)."""
    parts = [p for p in re.split(r"[^a-z0-9]+", name.lower()) if p]
    return "sp_" + "_".join(parts)


def read_source_rows() -> list[dict]:
    rows: list[dict] = []
    for path in sorted(glob.glob(str(DETAIL_SOURCES / "*_uses.csv"))):
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                missing = [k for k in USE_FIELDS if k not in r]
                if missing:
                    raise SystemExit(f"{path}: missing columns {missing}")
                rows.append({k: r[k] for k in USE_FIELDS})
    return rows


def merge_uses() -> tuple[int, int, int]:
    manual = read_source_rows()
    target = L.PROCESSED / "uses.csv"
    generated = L.read_csv(target)
    if not manual:
        return 0, len(generated), len(generated)
    replaced = {r["use_id"] for r in manual}
    kept = [r for r in generated if r.get("use_id") not in replaced]
    merged = kept + sorted(manual, key=lambda r: r["use_id"])
    L.write_csv(target, merged, USE_FIELDS)
    return len(manual), len(generated), len(merged)


def add_thorel_species() -> tuple[int, int]:
    """Append survey species to species_master. Returns (taxa added, profiles fixed)."""
    src = DETAIL_SOURCES / "thorel_book_pubmed.csv"
    book = L.read_csv(src)
    new = [r for r in book
           if (r.get("in_atlas") or "") == "no"
           and (r.get("medicinal_literature") or "") == "yes"
           and (r.get("accepted_name") or "").strip()]

    master_path = L.PROCESSED / "species_master.csv"
    rows = L.read_csv(master_path)
    header = list(rows[0].keys())
    index = {r["species_id"]: r for r in rows}

    prof_path = L.PROCESSED / "bioeconomy_profiles.csv"
    profiles = L.read_csv(prof_path) if prof_path.is_file() else []
    pfields = list(profiles[0].keys()) if profiles else []
    pindex = {r["species_id"]: r for r in profiles} if profiles else {}

    added = 0
    for r in new:
        name = r["accepted_name"].strip()
        sid = slug_id(name)
        if sid in index:
            continue
        row = {k: "" for k in header}
        row.update({
            "species_id": sid,
            "accepted_name": name,
            "family": (r.get("family") or "").strip(),
            "genus": name.split()[0],
            "taxon_rank": "species",
            "synonyms": "[]",
            "common_names_json": "[]",
            "local_names_json": "{}",
            "mekong_basin_presence": "unknown",
            "life_form": "unknown",
            "wild_cultivated_status": "unknown",
            "assessment_basis": "not assessed",
            "cites_appendix": "unknown",
            "source_ids": "SRC-020",
            "evidence_grade": "D",
            "gbif_match_type": "",
            "gbif_vs_wfo": "no_wfo_match",
            "n_occurrence_records": "0",
            "n_occurrence_in_basin": "0",
            "n_occurrence_outside_basin": "0",
            "n_occurrence_specimen": "0",
            "n_occurrence_generalised": "0",
            "sensitive_species": "no",
            "bioeconomy_profile_available": "False",
            "bioeconomy_priority_tier": "unknown",
        })
        index[sid] = row
        added += 1

        if pfields and sid not in pindex:
            prow = dict(PROFILE_TEMPLATE)
            prow["species_id"] = sid
            profiles.append(prow)
            pindex[sid] = prow

    if added:
        L.write_csv(master_path, list(index.values()), header)

    # Rows written by an earlier run may predate the template fix; rebuild any
    # added taxon's profile row that does not satisfy the schema.
    fixed = 0
    if pfields:
        added_ids = {r["species_id"] for r in index.values()
                     if (r.get("source_ids") or "") == "SRC-020"}
        for i, prow in enumerate(profiles):
            sid = prow.get("species_id")
            if sid not in added_ids:
                continue
            probe = dict(prow, bioeconomy_profile_available="False",
                         market_price_proxy="", market_price_date="")
            if any((prow.get(k) or "") != (v or "") for k, v in probe.items()):
                fresh = dict(PROFILE_TEMPLATE)
                fresh["species_id"] = sid
                profiles[i] = fresh
                fixed += 1
        if added or fixed:
            L.write_csv(prof_path, profiles, pfields)
    return added, fixed


def refresh_priority_summary() -> int:
    """Recompute bioeconomy_priority_summary.csv from the profiles table."""
    prof_path = L.PROCESSED / "bioeconomy_profiles.csv"
    if not prof_path.is_file():
        return 0
    buckets: dict[str, list[str]] = {}
    for r in L.read_csv(prof_path):
        tier = (r.get("bioeconomy_priority_tier") or "unknown").strip() or "unknown"
        buckets.setdefault(tier, []).append(r["species_id"])
    fields = ["bioeconomy_priority_tier", "count", "species_ids"]
    out = [{"bioeconomy_priority_tier": tier, "count": str(len(ids)),
            "species_ids": ";".join(sorted(ids))}
           for tier, ids in sorted(buckets.items())]
    L.write_csv(L.PROCESSED / "bioeconomy_priority_summary.csv", out, fields)
    return len(out)


def refresh_sources() -> int:
    refs = [{"source_id": s[0], "full_citation": s[1], "source_type": s[2],
             "url_or_doi": s[3], "access_date": s[4], "license": s[5],
             "reliability_tier": s[6], "notes": s[7]} for s in SOURCES]
    L.write_csv(L.PROCESSED / "references.csv", refs)
    L.write_csv(L.ROOT / "sources" / "source_register.csv", refs)
    return len(refs)


def main() -> int:
    if not (DETAIL_SOURCES / "thorel_book_pubmed.csv").is_file():
        sys.exit(f"merge_manual_uses: {DETAIL_SOURCES} not found. Clone the private evidence pipeline "
                 "next to this repository or set ENGINE_DIR; the hand-extracted sources are not public.")
    n_manual, before, after = merge_uses()
    added, fixed = add_thorel_species()
    n_tiers = refresh_priority_summary()
    n_src = refresh_sources()
    print(f"manual uses: {n_manual} rows, uses.csv {before} -> {after}")
    print(f"added taxa from Thorel survey: {added} (profile confidence normalised: {fixed})")
    print(f"priority tiers recomputed: {n_tiers}")
    print(f"sources refreshed: {n_src}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
