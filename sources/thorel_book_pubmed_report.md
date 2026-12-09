# Thorel, *Agriculture and Ethnobotany of the Mekong Basin* (Vol. 4): every book species vs PubMed

Species list: all binomials in the OCR of the library scan, validated against WCVP
(`data/raw/wcvp/wcvp_names.csv`), restricted to `taxon_rank == Species`.
Result: **361 species**. Per-species detail is in the private evidence pipeline (`atlas_detail/sources/thorel_book_pubmed.csv`).

## Literature presence

| | species |
|---|---:|
| in the atlas inventory | 66 |
| not in the atlas | 295 |
| PubMed paper with species in the TITLE + a medicinal term | 279 |
| recovered only after mapping the book name to its WCVP accepted name | 51 |
| no species-specific medicinal paper | 82 |
| not in atlas AND has literature | 223 |

## What the number means, and does not

A hit means: a PubMed record whose *title* contains the binomial and a medicinal term
(`ethnomedic*`, `ethnopharmacolog*`, `ethnobotan*`, `medicinal plant(s)`,
`traditional medicine`, `folk medicine`, `phytotherap*`), searched without a date floor.

It does **not** mean the paper reports a medicinal use of that species, and it does
**not** corroborate Thorel. A review titled "Management of Diabetes Mellitus Using
Medicinal Plants" counts if it names the species in its title. Treat 279 as an upper
bound on "PubMed has something to say about this plant as medicine", not as evidence.

Two filters were tried and discarded first:

1. `medicinal OR phytochem*` anywhere: 247/361, but the top hits were agronomy and
   chemistry papers on crops (maize GSK3-like kinase, microplastics in plant-soil
   ecosystems, anthocyanin production in tobacco cell culture). Useless.
2. Same terms restricted to Title/Abstract: 233/361. Still inflated, because review
   papers list dozens of species in their abstracts.

## Why 51 species needed the accepted name

Thorel used 19th-century names. WCVP marks most of them synonyms, and PubMed indexes
the current name. Searching only the book name undercounts badly:

| book name (Thorel) | WCVP accepted name |
|---|---|
| *Colocasia antiquorum* | *Colocasia esculenta* |
| *Croton sebiferum* | *Triadica sebifera* |
| *Castanea vulgaris* | *Castanea sativa* |
| *Eugenia jambos* | *Syzygium jambos* |
| *Agati grandiflora* | *Sesbania grandiflora* |
| *Cicca racemosa* | *Phyllanthus acidus* |

Of 361 book names, 174 have a different accepted name; 239 had an accepted-id link and
145 of those resolved to a taxon name. The 82 zero-hit species are mostly genuine gaps
(Andropogon fodder grasses, timber trees) and unresolved synonyms.

## Highest title-paper counts

| papers | species | family | in atlas | example |
|---:|---|---|---|---|
| 895 | *Moringa oleifera* | Moringaceae | yes | Moringa oleifera: An Updated Comprehensive Revie (2023) |
| 895 | *Moringa oleifera* | Moringaceae | yes | Moringa oleifera: An Updated Comprehensive Revie (2023) |
| 895 | *Moringa oleifera* | Moringaceae | yes | Moringa oleifera: An Updated Comprehensive Revie (2023) |
| 547 | *Curcuma longa* | Zingiberaceae | yes | Effects of Turmeric (Curcuma longa) on Skin Heal (2016) |
| 547 | *Curcuma longa* | Zingiberaceae | yes | Effects of Turmeric (Curcuma longa) on Skin Heal (2016) |
| 219 | *Nelumbo nucifera* | Nelumbonaceae | no | Benzylisoquinoline alkaloids from the embryo of  (2025) |
| 180 | *Gardenia jasminoides* | Rubiaceae | yes | Iridoid glycosides and lignans from the fruits o (2021) |
| 180 | *Gardenia jasminoides* | Rubiaceae | yes | Iridoid glycosides and lignans from the fruits o (2021) |
| 5 | *Cinnamomum burmanni* | Lauraceae | no | Bornyl Diphosphate Synthase From Cinnamomum burm (2021) |
| 171 | *Citrus × aurantium* | Rutaceae | no | Hepatoprotective Effect of Citrus aurantium L. A (2020) |
| 1 | *Biancaea sappan* | Fabaceae | yes | Inhibition of oxidative stress of Biancaea sappa (2025) |
| 99 | *Triticum aestivum* | Poaceae | no | General Health Benefits and Pharmacological Acti (2022) |

## Reproduce

```
python3 - <<PY  # extract binomials from /tmp/agriculture_ocr.txt
PY
```

Scripts: `/tmp/ocr_pdf.py` (Vision OCR), `/tmp/pubmed_title.py` (book names),
`/tmp/pubmed_accepted.py` (accepted names). Intermediate JSONL files are in `/tmp/`.
