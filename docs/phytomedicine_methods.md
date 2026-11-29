# Phytomedicine screening layer — methods

Built by `scripts/harvest_phytomedicine.py` (network; writes caches to `data/raw/phytomedicine/`)
and `scripts/build_phytomedicine.py` (no network). Field definitions are in
`data/dictionary_phytomedicine.csv` and in `docs/data_dictionary.md`.

**This is a screening layer.** It records what public databases hold for each atlas taxon. It does
not state that any plant or compound is effective, safe or commercially valuable. "Not found" means
not found in that source. The 50-paper evidence audit has not passed; nothing here is a validated claim.

## Scope

All 333 atlas taxa get a profile row. The 4 genus-level entries are `not-assessed`; the 329
species-level taxa are screened.

## Pillar 1 — drug discovery potential

| Step | Source | Method |
|---|---|---|
| Compounds | COCONUT 10-2025 full CSV (CC BY 4.0) | Every compound whose `organisms` list contains the accepted name, the WFO accepted name or any GBIF synonym, after `atlas_lib.normalize_species` (genus + epithet). One row per taxon × InChIKey; `name_match` records whether the accepted name or only a synonym matched. |
| Distinctive | COCONUT | A compound reported from ≤ 5 distinct species (any kingdom). Ubiquitous metabolites are therefore never distinctive. |
| Drug-like | COCONUT descriptors | ≤ 1 Lipinski violation and QED ≥ 0.5. |
| Bioactive | ChEMBL REST API (CC BY-SA 3.0) | Molecule matched by standard InChIKey; bioactive when any activity has pChEMBL ≥ 6 (≤ 1 µM). Potent targets = distinct `target_chembl_id` values across those activities. |
| Clinical-phase compound | ChEMBL | `max_phase` ≥ 1 for any indication. Reported, but not used in the stage rule because common metabolites (quercetin, curcumin, …) reach clinical phases. |
| Registered studies | ClinicalTrials.gov API v2 | `query.intr` = the quoted accepted name. A retrieval count: studies are not screened for relevance. |

### Discovery stage (derived)

Applied in order; the first rule that holds wins.

| Stage | Rule |
|---|---|
| `not-assessed` | Atlas entry is genus-level. |
| `clinical-study` | ≥ 1 registered study names the taxon. |
| `distinctive-bioactive` | ≥ 1 compound that is both distinctive and bioactive. |
| `bioactive` | ≥ 1 bioactive compound. |
| `chemistry-only` | ≥ 1 compound, none bioactive. |
| `no-compound-data` | No COCONUT compound. |

### Literature retrieval (evidence-pipeline pilot)

The former Evidence page is merged into this layer (`#literature` on the Phytomedicine page and a
row on each pilot species page), so that literature counts, registered studies and compound counts
for a taxon are read side by side. Counts come from `data/processed/evidence_manifest.json`
(aggregates only; the publication records stay in the restricted evidence-pipeline repository).

- **Pilot records** are tier-mapped retrieval candidates for 20 taxa; tiers are assigned by a keyword
  rubric (auto-rubric-v3-audit, provisional) and are not a measure of evidence strength.
- **Expanded retrieval** is a later, larger search that *contains* the pilot rows. The two are shown
  in separate columns and must never be summed.
- Why the columns disagree: a *clinical* paper is a rubric tag on a publication; a *registered study*
  is a ClinicalTrials.gov record naming the plant (often in a multi-ingredient product); *seeded*
  compounds are the few named in the atlas pharmacology records; COCONUT compounds are every structure
  the natural-product databases attribute to the taxon.
- The evidence pipeline's Milestone-2 network summary (targets, pathways, diseases) is empty for every
  pilot taxon and is not shown.

### COCONUT coverage gaps

Where COCONUT names no compound but the atlas pharmacology table has records for the taxon (6 taxa,
e.g. *Aquilaria crassna*), the compound count is marked † and the species page points to the atlas
records. The stage label for those taxa reads "No COCONUT compounds", not "no chemistry".

## Traditional-knowledge signals

Two scores, kept separate because they rest on different evidence. Neither states that a use works.

### Ethnobotanical convergence (0–3)

From `uses.csv` and `pharmacology.csv`. A record's use categories are its `ailment_category` (except
`other`) plus categories recognised by keywords in `specific_use` (`USE_KEYWORDS` in
`build_phytomedicine.py`, e.g. "fever", "malaria" → infectious; "snakebite" → envenomation).

| Point | Rule |
|---|---|
| +1 | ≥ 3 basin countries report the same use category (`convergence_countries`) |
| +1 | ≥ 5 basin countries do |
| +1 | a reported activity in the atlas pharmacology table addresses one of the taxon's use categories (`ACTIVITY_KEYWORDS`; e.g. a diarrhoea remedy with an antidiarrhoeal or antimicrobial assay) |

`unknown` when the taxon has no use record. **Caveat:** every use record cites the same compilation
(`n_use_sources` = 1), so the countries are not independent informants. The score marks breadth of
reported use, not independent confirmation. Keyword matching can miss or over-match; check
`use_activity_matches` against the records.

### Ethnopharmacology literature (0–4)

Europe PMC REST search (public API; only hit counts are stored), title and abstract, quoted accepted name only (synonyms are not searched):

- `epmc_mentions`: the name alone;
- `ethnopharm_mentions`: with an ethnopharmacology term (ethnopharmacolog\*, ethnobotan\*, ethnomedic\*,
  "traditional medicine", "traditional use(s)", "folk medicine", "indigenous medicine",
  "medicinal plants used");
- `ethnopharm_basin_mentions`: those that also name a basin country or people (Thailand, Thai, Laos, Lao,
  Cambodia, Khmer, Vietnam, Vietnamese, Myanmar, Burma, Yunnan, Mekong);
- `j_ethnopharmacol_papers`: papers in the Journal of Ethnopharmacology (reported, not scored).

+1 each at ≥ 1, ≥ 10 and ≥ 50 ethnopharmacology mentions, +1 at ≥ 3 basin mentions. These are retrieval
counts; papers are not read. Well-known plants collect mentions in reviews, so a high count marks
attention, not a distinct traditional use.

## Pillar 2 — development security

- **Structural alerts** (RDKit, `build_phytomedicine.alert_matcher`):
  aristolochic acids (aromatic nitro and carboxylic acid both bonded to a phenanthrene);
  1,2-unsaturated pyrrolizidine alkaloids (`C1=CC[N]2CCCC12`, including N-oxides; saturated
  platynecine-type excluded); cardiac glycosides (butenolide or 2-pyranone bonded directly to a
  steroid nucleus, excluding cores with a ring gem-dimethyl, which marks limonoids and other
  triterpenoids). Checked against aristolochic acids I and II, senecionine N-oxide, lycopsamine,
  digitoxigenin, digitoxin and bufalin (positive) and andrographolide, gedunin, withaferin A,
  cholesterol, platyphylline, quercetin and azadiradionolide (negative).
  **Only compounds matched on the accepted name count toward a taxon's alerts.** Synonym-only links
  (`name_match = synonym`) are the noisiest: for example, cardenolides filed under
  "Justicia paniculata" would otherwise flag *Andrographis paniculata*. A one-compound alert is
  often a database attribution error and should be checked in `phytomedicine_compounds.csv`.
  A match means the class is reported from the taxon, not that a product is toxic.
- **LiverTox**: NCBI E-utilities `esearch` on `db=books`, term `"<accepted name>"[All Fields] AND livertox[book]`;
  count of sections and up to three titles.
- **Nagoya Protocol**: CBD country treaty records (`api.cbd.int/api/v2015/countries/<iso>`, treaty
  `XXVII8b`); profile links to the ABS Clearing-House. A taxon's range is `countries_present`, else
  its GBIF occurrence countries.
- **Biosynthetic readiness**: NCBI Datasets v2 genome reports filtered to the exact species name
  (best assembly level); compounds whose InChIKey (computed with RDKit from Rhea
  `rhea-chebi-smiles.tsv`) occurs in a curated Rhea reaction.

## Pillar 3 — sustainability of supply

### Supply-risk flags (derived)

| Flag | Rule | Unknown when |
|---|---|---|
| `threatened` | IUCN category CR, EN, VU or CR/EN (workbook value, else GBIF value) | no category recorded |
| `CITES-listed` | CITES Appendix I or II | appendix `unknown` |
| `destructive-harvest` | a recorded part used starts with root, bark, whole plant, rhizome, tuber, heartwood, wood, bulb, resin-wood or stem | no parts recorded |
| `high-harvest-pressure` | harvest-pressure proxy class high or very high (Sustainability layer) | taxon not in the proxy |

Unknown inputs are listed in `supply_risk_unknown_inputs` and never counted as risks, so
`n_supply_risk_flags` is a lower bound.

### Substitute congeners

Same-genus species outside the atlas that COCONUT reports with at least one of the taxon's
bioactive compounds. Their threat status is not checked; they are candidates for substitution or
comparative study, not equivalents.

## Pillar 4 — bioeconomy potential (0–6)

One opportunity point each, derived only from fields already in the atlas:

| Point | Rule | Unknown when |
|---|---|---|
| research or market interest | ≥ 10 ethnopharmacology mentions, or ≥ 1 registered study | literature not searched |
| discovery signal | discovery stage `clinical-study` or `distinctive-bioactive` | — |
| convergent traditional use | `convergence_countries` ≥ 3 | no use record |
| recorded trade | a `trade_status` note in species_master, or CITES Appendix II | no trade note (absence is not evidence of no trade) |
| cultivation feasible | cultivation feasibility class high or moderate | taxon not in the cultivation screen |
| genome available | ≥ 1 NCBI genome assembly | — |

Unknown inputs score 0 and are listed in `bioeconomy_unknown_inputs`, so the score is a lower bound.
Constraints (structural alert, threatened, CITES-listed, destructive harvest) are listed in
`bioeconomy_constraints`, not subtracted. Class: **high** ≥ 4 points with no structural alert and not
threatened; **moderate** 2–3 points, or ≥ 4 with one of those two constraints; **low** 0–1.

This screen is **not** the human-coded `bioeconomy_priority_tier` (Data catalog), which stays
`unknown` until value-chain, trade and livelihood evidence is coded per taxon.

## Readiness matrix

Species-level taxa cross-tabulated by discovery stage and `min(n_supply_risk_flags, 3)`.

## Licences

COCONUT CC BY 4.0; ChEMBL CC BY-SA 3.0 (so the profile and compound tables are released as
CC BY-SA 4.0); Rhea CC BY 4.0; ClinicalTrials.gov, LiverTox and NCBI Datasets are US Government
works; CBD treaty records are public. IMPPAT (CC BY-NC-ND) and the TCM databases are not used.

## Known limitations

- COCONUT DOIs are per compound, not per plant–compound pair; a link is a database attribution, not
  a verified isolation report. Misidentified source organisms in the underlying databases pass through.
- Name matching is exact on genus + epithet; infraspecific names collapse to the species, and
  homonyms across kingdoms are not separated.
- ClinicalTrials.gov intervention search can return studies of products that merely contain the
  plant among many ingredients.
- ChEMBL coverage of natural products is uneven; absence of a potent measurement is not inactivity.

## Planned additions

TCM databases (HERB 2.0, SymMap, ETCM) after a licence check; CITES Trade Database volumes;
UN Comtrade HS 1211; WHO, EMA HMPC and national pharmacopoeia monographs; BOLD barcode availability;
patent landscape (SureChEMBL, Lens.org).
