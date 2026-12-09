# Publications release — full retrieval corpus

Decision date: 2026-12-04. Supersedes the "17,787 retired from everywhere public" note in
`corpus-definition.md` (mekong-evidence-engine) and the "not published" row for the full
harvest in that document's corpus table.

## What is released

The evidence pipeline's full pagination harvest, 20 pilot taxa, one row per
species–publication pair:

| | |
|---|---|
| Rows | 17,787 |
| Distinct publications (DOI → PMID → normalised title) | 15,172 |
| Rows flagged `needs_review=1` | 9,605 |
| Taxa | 20 |
| Format | CSV, `data/processed/publications_release.csv` (22 MB, gitignored — Zenodo payload) |
| Manifest | `data/processed/publications_release_manifest.json` (committed, public) |
| Rebuild | `python3 scripts/build_publications_release.py` |
| Deposit | `ZENODO_TOKEN=... python3 scripts/deposit_publications_release.py --publish` |

`scripts/build_publications_release.py` reads the restricted harvest through
`ENGINE_DIR` (default `../mekong-evidence-engine`), exactly as `scripts/link_detail.py`
does, and derives the release plus its SHA-256 manifest. Nothing record-level is
committed; the manifest is.

## Licence rule applied row by row

Bibliographic metadata — identifiers, DOI, PMID, year, publication type, evidence tier,
source database, retrieval date, and our own classification fields — is published for
every row. Title, authors and journal are published where the source recorded them.
Abstract text is published only when the record is flagged open access; every row carries
a `licence_basis` column naming the basis that was applied.

| | Rows |
|---|---|
| Abstract published (open access) | 10,479 |
| Abstract withheld (closed access) | 3,092 |
| Rows with an abstract at all | 13,571 |
| Source mix | europe_pmc 13,062 · crossref 4,026 · doaj 550 · openalex 149 |

Every withheld abstract belongs to a record with `open_access_flag=0`. The builder
asserts this: a closed record carrying abstract text fails the build.

## What this release does not claim

The rows are machine-classified retrieval candidates, not verified evidence.
9,605 of 17,787 rows (54%) are flagged for classification review, the tier labels come
from `auto-rubric-v3-audit` and are provisional, and the site states that the stratified
audit of claim support is incomplete. Field quality is uneven in the source harvest and
is carried through unchanged:

- 13,725 rows have no journal recorded
- 1,516 rows have no author list
- 604 rows have no year
- 5,941 rows carried HTML markup in title or abstract; the release strips tags and
  entities, so released text differs from the raw harvest by whitespace and markup only

## Why this reverses an earlier decision

`scripts/build_contract_manifest.py` records that the project owner declined
republication of the contract JSON on 2026-11-26, and `corpus-definition.md` recorded
that the 17,787 figure was retired from public use. The instruction on 2026-12-04 was to
publish the full harvest. This document records that reversal rather than leaving the
older statements to contradict the data page.

Note also that the aggregates have been visible on the Discovery page ("later expanded
retrieval found 17,787 candidate species–publication rows (15,172 distinct publications;
9,605 need classification review)") since the page was built, so the earlier
"appears nowhere on the site" statement was already stale before this change.

## Conditions worth re-checking before deposit

- The DOI is not minted. The registry row reads "DOI pending" until
  `deposit_publications_release.py --publish` succeeds.
- Europe PMC, Crossref, DOAJ and OpenAlex terms differ per record. The release keeps
  only open-access abstract text, but a licence review of the metadata layer for
  database rights has not been recorded anywhere in this repository.
- No voucher or specimen claim is made about these rows.
