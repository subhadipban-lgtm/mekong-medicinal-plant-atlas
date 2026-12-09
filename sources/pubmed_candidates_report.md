# Not-in-atlas Thorel species with PubMed medicinal literature

Companion to `atlas_detail/sources/thorel_book_pubmed.csv` in the private evidence pipeline. The candidate records
are in `atlas_detail/sources/pubmed_candidates.csv` there;
none are promoted into `uses.csv`, because every one of them is outside the curated
inventory (see "Why these are not in the atlas yet").

## Numbers

| | species |
|---|---:|
| book species not in the atlas, with literature | 223 |
| ...with an abstract sentence naming the species + treatment language | 81 |
| ...ethnomedicinal claim | 32 |
| ...mixed (ethnomedicinal + assay language) | 4 |
| ...pharmacological study only | 45 |

## Why these are not in the atlas yet

Three separate reasons, in increasing order of seriousness.

**1. They are not in `species_master`.** That table has 333 curated taxa and is the
join key for `uses.csv`, the species pages and the Darwin Core export. A use row whose
`species_id` is absent becomes an orphan: it would not render anywhere and would
silently diverge from the published species count.

**2. The atlas deliberately excludes food crops.** No *Oryza sativa*, *Zea mays*,
*Allium cepa*, *Solanum tuberosum*, *Pisum sativum*, *Vicia faba*, *Gossypium*.
README: "a curated inventory, not a complete census". This book is titled
*Agriculture and Ethnobotany*, and its chapters 2 and 3 are cereals, textiles,
oil, dye, sugar, tubers, fruit and vegetables. Most of the 223 are crop plants.
A PubMed "ethnomedicinal" sentence about garlic does not make garlic a medicinal
plant of the Mekong basin in this atlas's sense.

**3. Abstract sentences are not ethnomedicinal uses.** Only 32 of the 81 are typed
ethnomedicinal; 45 are pharmacology assays ("tested the antimicrobial effects of
needle extract"). `uses.csv` is documented as ethnomedical uses from the workbook
sheet `1_Plants`, column "Ethnomedical use(s)". Merging assay results into it would
change what the column means.

## Claim typing rule

Per sentence, naming the species and matching treatment language:
- `ethnomedicinal`: matches traditional/used-to-treat/remedy language and no assay language.
- `mixed`: both.
- `pharmacological study`: assay language only (antimicrobial, cytotoxic, in vitro, dose, mice).

## What promotion would require

A single decision plus a build:
1. Decide the scope: medicinal-use records only, or all Thorel species?
2. Add the accepted taxa to `species_master` (WCVP gives family and status; the rows
   still need `species_id`, synonyms and backbone fields, so this belongs in
   `build_tables.py` from the workbook, not patched into the CSV).
3. Rebuild. `species_master` 333 -> 333+N, and the site's taxon count changes with it.

## Files

`atlas_detail/sources/pubmed_candidates.csv` (private): book_name, accepted_name, family, claim_type,
pmid, year, in_species_master, sentence (the quoted evidence).
