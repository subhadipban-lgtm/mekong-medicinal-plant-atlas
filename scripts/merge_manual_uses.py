#!/usr/bin/env python3
"""Merge hand-extracted use rows into data/processed/uses.csv.

Reads every `sources/*_uses.csv` (rows carried in `uses.csv` column shape) and
appends them to the generated `data/processed/uses.csv`. Idempotent: any row
whose `use_id` appears in a source file is replaced, never duplicated.

Also refreshes `data/processed/references.csv` and `sources/source_register.csv`
from `build_tables.SOURCES`, so a source whose status note changes is reflected
without needing the private workbook.

Runs after `build_tables.py` in build.sh; build_tables rewrites uses.csv, so this
step must follow it.
"""
from __future__ import annotations

import csv
import glob
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas_lib as L  # noqa: E402
from build_tables import SOURCES  # noqa: E402

FIELDS = ["use_id", "species_id", "country", "ethnic_group", "ailment_category",
          "specific_use", "used_part", "preparation", "administration", "source_id",
          "evidence_grade", "source_citation", "grade_basis", "resolved_doi", "notes"]


def read_source_rows() -> list[dict]:
    rows: list[dict] = []
    for path in sorted(glob.glob(str(L.ROOT / "sources" / "*_uses.csv"))):
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                missing = [k for k in FIELDS if k not in r]
                if missing:
                    raise SystemExit(f"{path}: missing columns {missing}")
                rows.append({k: r[k] for k in FIELDS})
    return rows


def main() -> int:
    manual = read_source_rows()
    if not manual:
        print("no manual *_uses.csv found; nothing to merge")
        return 0

    target = L.PROCESSED / "uses.csv"
    generated = L.read_csv(target)
    replaced = {r["use_id"] for r in manual}
    kept = [r for r in generated if r.get("use_id") not in replaced]
    merged = kept + sorted(manual, key=lambda r: r["use_id"])

    L.write_csv(target, merged, FIELDS)

    refs = [{"source_id": s[0], "full_citation": s[1], "source_type": s[2],
             "url_or_doi": s[3], "access_date": s[4], "license": s[5],
             "reliability_tier": s[6], "notes": s[7]} for s in SOURCES]
    L.write_csv(L.PROCESSED / "references.csv", refs)
    L.write_csv(L.ROOT / "sources" / "source_register.csv", refs)

    print(f"manual uses: {len(manual)} replaced, uses.csv {len(generated)} -> {len(merged)}, "
          f"sources {len(refs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
