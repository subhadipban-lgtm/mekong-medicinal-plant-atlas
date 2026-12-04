# Methodology flow

End-to-end flow of the atlas build, as implemented by `build.sh`. Stages run in
order; the harvest stage is only re-run with `./build.sh --with-harvest`.

```mermaid
flowchart TD
    subgraph S0["0 · Scope and inputs"]
        direction TB
        A1["Curated inventory workbook<br/>(private GDrive)"]
        A2["Taxonomic backbones<br/>GBIF + WFO"]
        A3["Private evidence engine<br/>../mekong-evidence-engine"]
        A4["Accept/reject scope rules<br/>basin species, curated, not a census"]
        A4 --> A1
    end

    subgraph S1["1 · Harvest (network, optional)"]
        direction TB
        H1["harvest_gbif_backbone.py<br/>harvest_gbif_occurrences.py"]
        H2["fetch_wfo.R<br/>WFO name reconciliation"]
        H3["resolve_references_crossref.py<br/>Crossref + NCBI E-utilities"]
        H4["fetch_photos.py<br/>iNaturalist, name-verified, attributed"]
        H5["harvest_phytomedicine.py<br/>COCONUT, ChEMBL, ClinicalTrials.gov,<br/>LiverTox, Rhea, NCBI genomes, Nagoya"]
        H6["fetch_baselayers.py"]
    end

    subgraph S2["2 · Record-level link"]
        L1["link_detail.py<br/>engine tables → data/processed"]
    end

    subgraph S3["3 · Build tables"]
        direction TB
        B1["build_tables.py<br/>species_master, uses, pharmacology,<br/>conservation_trade, references"]
        B2["build_dictionary.py<br/>data dictionary"]
        B3["grade_evidence.py<br/>provenance grades A–D"]
        B4["build_evidence_manifest.py<br/>build_contract_manifest.py<br/>build_provenance.py<br/>row counts + SHA-256"]
        B5["build_dwc.py<br/>Darwin Core dataset"]
        B6["build_bioeconomy.py<br/>build_phytomedicine.py<br/>build_geo.py"]
        B7["macroecology.py, wcvp_match.py,<br/>macroecology_layers.py, internal_coldspots.py"]
    end

    subgraph S4["4 · Site"]
        C1["rebuild_photo_cache.py"]
        C2["build_site.py<br/>static site → web/"]
    end

    subgraph S5["5 · QA gates"]
        Q1["qa_checks.py<br/>gates 1, 2, 7, 8"]
        Q2["browser_checks.js<br/>node"]
        Q3["needs_review = 1<br/>review queue, human approval"]
    end

    A1 --> H3
    A1 --> L1
    A2 --> H1
    A2 --> H2
    A3 --> L1
    H1 --> L1
    H2 --> B1
    H3 --> B1
    H4 --> B1
    H5 --> B1
    H6 --> B7
    L1 --> B1
    B1 --> B2
    B1 --> B3
    B3 --> B4
    B3 --> B5
    B1 --> B6
    B1 --> B7
    B5 --> C1
    B6 --> C1
    B7 --> C1
    C1 --> C2
    C2 --> Q1
    Q1 --> Q2
    Q2 --> Q1
    Q1 --> Q3
    Q3 -->|approved| OUT["Published site +<br/>Darwin Core + Zenodo deposit"]
    Q3 -->|no approval record| HOLD["Held out of public output"]

    subgraph GR["Evidence grading rule (grade_evidence.py)"]
        direction TB
        G1["A · journal article,<br/>bibliographic metadata resolved"]
        G2["B · confirmed book / monograph"]
        G3["C · confirmed report, proceedings, dataset;<br/>or unresolved book / journal citation"]
        G4["D · web source,<br/>or insufficient verification"]
        G5["Species grade = highest category<br/>with ≥2 distinct resolved DOIs of that type;<br/>otherwise D"]
        G1 --> G5
        G2 --> G5
        G3 --> G5
        G4 --> G5
    end

    B3 -.-> GR
```

## Two rules the flow encodes

1. **Registers are never summed.** `PILOT_SEED`, `MPIC` (93 compounds) and
   `Laphookhieo` (152) are separate registers; counts are reported per register.
2. **Grading is bibliographic provenance, not claim support.** A resolved DOI
   verifies that the paper exists. It does not verify that the plant works.
   Study design and claim-level support are a separate, unassessed layer.

## Review gate

Rows flagged `needs_review=1` (unplaceable classification, unresolved compounds,
conflicts) route to the review queue. No claim reaches the public API or the
published site without an approval record; unauthored claims are held out.
