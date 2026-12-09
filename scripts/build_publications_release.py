#!/usr/bin/env python3
"""Build the licence-audited public release of the full literature harvest.

Input is the evidence pipeline's full retrieval table (publications_full.csv),
restricted local build material, passed explicitly:

    python3 scripts/build_publications_release.py --engine-corpus PATH

Output:

    data/processed/publications_release.csv            record-level, gitignored, Zenodo deposit file
    data/processed/publications_release_manifest.json  aggregates + SHA-256, committed and public

Licence rule. Bibliographic metadata (identifiers, DOI, year, type, evidence
tier, source database, retrieval date, our own classification fields) is
published for every row. Title, authors and journal are published where
present. Abstract text is published ONLY for records flagged open access
(open_access_flag == 1); for closed records the column is left empty and the
row records that the abstract was withheld. Every row carries the licence
basis that was applied, so the release is auditable row by row.
"""
from __future__ import annotations

import csv
import hashlib
import html
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas_lib as L  # noqa: E402

OUT_CSV = L.PROCESSED / "publications_release.csv"
OUT_MANIFEST = L.PROCESSED / "publications_release_manifest.json"

FIELDS = [
    "publication_id",
    "species_id",
    "doi",
    "pmid",
    "title",
    "authors",
    "journal",
    "year",
    "publication_type",
    "evidence_tier",
    "open_access_flag",
    "source_database",
    "retrieval_date",
    "classification_method",
    "classification_confidence",
    "classification_reason",
    "needs_review",
    "abstract",
    "licence_basis",
]

TAG = re.compile(r"<[^>]*>")


def clean(value: str | None) -> str:
    """Strip HTML markup and entities from a retrieved field."""
    if not value:
        return ""
    text = TAG.sub(" ", value)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def licence_basis(open_access: str) -> str:
    if (open_access or "").strip() == "1":
        return "article-metadata + abstract, open access"
    return "article-metadata only, closed access (abstract withheld)"


def main() -> int:
    engine = Path(os.environ.get("ENGINE_DIR", L.ROOT.parent / "mekong-evidence-engine")).resolve()
    if "--engine-corpus" in sys.argv:
        corpus = Path(sys.argv[sys.argv.index("--engine-corpus") + 1])
        if not corpus.exists():
            sys.exit(f"build_publications_release: corpus not found: {corpus}")
    else:
        corpus = engine / "data" / "processed" / "pilot" / "publications_full.csv"
        if not corpus.exists():
            print(
                "publications release: full harvest absent; skipping "
                f"({corpus}). Set ENGINE_DIR to rebuild it."
            )
            return 0

    raw = list(csv.DictReader(corpus.open(encoding="utf-8")))

    rows: list[dict] = []
    withheld = 0
    for r in raw:
        open_access = (r.get("open_access_flag") or "").strip()
        abstract = clean(r.get("abstract"))
        if open_access != "1" or not abstract:
            if abstract:
                withheld += 1
            abstract = ""
        out = {k: (r.get(k) or "").strip() for k in FIELDS if k != "abstract"}
        out["title"] = clean(r.get("title"))
        out["authors"] = clean(r.get("authors"))
        out["journal"] = clean(r.get("journal"))
        out["abstract"] = abstract
        out["licence_basis"] = licence_basis(open_access)
        rows.append(out)

    L.write_csv(OUT_CSV, rows, FIELDS)

    unique = {
        (r["doi"].lower() or r["pmid"] or r["title"].lower()) for r in rows
    }
    manifest = {
        "schema_version": 1.0,
        "generated": "2026-11-26",
        "dataset": "publications_release",
        "description": (
            "Full literature retrieval corpus for the 20 pilot taxa: one row per "
            "species-publication pair. Bibliographic metadata for every row; abstract "
            "text only where the record is open access."
        ),
        "corpus": corpus.name,
        "rows": len(rows),
        "unique_publications": len(unique),
        "needs_review": sum(1 for r in rows if r["needs_review"] == "1"),
        "taxa": len({r["species_id"] for r in rows}),
        "sha256": hashlib.sha256(OUT_CSV.read_bytes()).hexdigest(),
        "bytes": OUT_CSV.stat().st_size,
        "by_tier": dict(Counter(r["evidence_tier"] or "unclassified" for r in rows)),
        "by_source_database": dict(Counter(r["source_database"] or "unknown" for r in rows)),
        "by_open_access": dict(Counter(r["open_access_flag"] or "unknown" for r in rows)),
        "by_year": dict(sorted(Counter(r["year"] or "unknown" for r in rows).items())),
        "abstract_policy": {
            "rule": "abstract text published only when open_access_flag == 1",
            "abstracts_published": sum(1 for r in rows if r["abstract"]),
            "abstracts_withheld": withheld,
        },
        "licence": {
            "release": "CC-BY-4.0 for metadata; abstract text carries the article's own licence",
            "per_row_basis": "licence_basis column on every row",
        },
        "status": "retrieval_candidates_not_verified_evidence",
    }
    L.write_json(OUT_MANIFEST, manifest)

    print(
        f"publications_release: rows={len(rows)} unique={len(unique)} "
        f"abstracts_published={manifest['abstract_policy']['abstracts_published']} "
        f"withheld={withheld} needs_review={manifest['needs_review']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
