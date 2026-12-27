# Unread sources: which ideas are worth building

Date: 2026-12-27. Made with 4 idea generators (39 raw ideas), a merge into 24 candidates, and 4 independent verifiers. 7 ideas survive.

## Subject

The owner asked for a proof of concept that answers, for all sources, which PDFs or other information SILO-BZ does not ingest and
could ingest, so that it can later become an ontology with the keys of SILO-BZ. The owner named 3 sources: covenants, ratings and annual reports.

**Where they are**

| Fact | Source | State |
|---|---|---|
| Covenant limit and level | Trustee annual report, mandatory by CVM Resolution 17 | Link in SILO-BZ, not read. Depends on the trustee |
| Rating | Trustee report; rating reports in the CVM register (409 in 11 months) and in the fund register (221 in November) | Link in SILO-BZ, not read. The agencies' own sites restrict copying and storage |
| Annual report | Full statements, annual, integrated and sustainability reports in the CVM register; 20-F at the SEC | Links in SILO-BZ, except the 20-F |
| Relations | Reference form (FRE): 36 structured tables | SILO-BZ reads 3 and plans 4 more |

SILO-BZ is read-only for this work. The method and all the counts are in `docs/ideation/2026-12-27-unread-sources-evidence.md`.

## Ranked ideas

### 1. Source map with an entry ticket

- **Size:** S
- **Summary:** One grid: rows are facts (covenant limit, measured level, rating, guarantee, subsidiary), columns are sources. Each cell has a proof page or says "absent". Each source has 1 card with its count, the key that it prints and the fill rate, format, access, terms read or not, status in SILO-BZ (read, planned, only registered, stopped, absent), and how many files and layouts were opened. Each source names the analyst question that it unlocks. A script checks the cards against the SILO-BZ schema.
- **Basis:** `direct:` "a table that appears in none of the three sections is the thing this document exists to prevent" (SILO-BZ docs/reference/DATA_INVENTORY.md:648-649), and that file does not mention 3 table families that exist (migrations 80, 81, 98). `direct:` 8 tables with no reader were stopped (same file:500). `external:` the PRISMA flow diagram and the JORC resource classes.
- **Why it matters:** It is the literal answer to the question of the POC: what exists, in all sources, that nobody reads. It needs no download and no model. The entities and keys of the grid are the first draft of the ontology.
- **Weakest point:** A document alone gets stale. It needs the check script, and it must load what SILO-BZ already researched and planned, or it repeats it.

**Take it further**

```text
/supermatt:grill-with-docs I want a source map for all Brazilian market sources that SILO-BZ does not read: a grid of facts by source, 1 card for each source, and 1 analyst question that each source unlocks. A script must check it against the SILO-BZ schema. It is the first step of an ontology with the keys CNPJ, CVM code and asset code. Start from SILO-BZ docs/reference/DATA_INVENTORY.md section 2, docs/reference/research/issue-document-sites.md, credit-issue-documents.md and plan.md (F2 to F4), and from the questions of docs/waves/specs/F5.md here.
Evidence: docs/ideation/2026-12-27-unread-sources-evidence.md
```

### 2. Trustee annual reports: covenant, rating and asset code from 1 document

- **Size:** M
- **Summary:** Read the trustee's annual report with 1 small reader for each trustee, in plain code, with explicit states: read, no covenant, not in this document, not received. The asset code comes from the report and the issuer CNPJ from the CVM register row. The rating is a short claim (grade, agency, date when printed) and never the agency's text. Keep the condition that makes a breach a default event.
- **Basis:** `direct:` 11 reports of 7 trustees were opened. The asset code is in all of them, and the limit with the measured level is in 7: Pentágono 2, Oliveira Trust 3, Pavarini 1, Trustee DTVM 1. CVM Resolution 17, art. 15, makes the report mandatory. The CVM register has 1,245 of them for 369 companies in 11 months of 2026. Motiva's report prints "Limite<=4,5 Apurado=3,1 Atendido", and its notes print no limit.
- **Why it matters:** It answers 2 of the 3 sources that the owner asked for by name, with 1 document type, and it carries the key that joins a covenant to the paper that funds hold.
- **Weakest point:** Vórtx, which also carries the Pavarini brand now, does not print covenants in the report. Only 3 or 4 of the 25 companies have a limit that the notes hide; the gain is more in the measured level (null in 55 of 100 covenants). The CVM document server refused 2 of 6 downloads. The first step is a count of trustees by company.

**Take it further**

```text
/supermatt:grill-with-docs I want to read the trustee annual reports (relatório anual do agente fiduciário) of the round-1 companies: covenant limit and measured level, rating as a short claim, and asset code. One small reader for each trustee, no model for a known layout, explicit states when the fact is not there. First count the trustee of each report. Keys: asset code from the report, issuer CNPJ from the register. Never work around a block of a server.
Evidence: docs/ideation/2026-12-27-unread-sources-evidence.md
```

### 3. Free relations: the structured tables that nobody loads

- **Size:** S
- **Summary:** Load the tables of the CVM reference form that no plan of SILO-BZ has: subsidiaries (participacao_sociedade) and auditor. Add the auditor opinion, which SILO-BZ downloads and discards. All are CSV files, so there is no model and no PDF.
- **Basis:** `direct:` counted in the 2026 file: 6,465 subsidiary rows of 405 companies, 5,629 with a valid CNPJ and 836 with a CNPJ of zeros; auditor 965 rows of 657 companies, 963 with a valid CNPJ. `direct:` SILO-BZ docs/waves/specs/F4.md:29 leaves these tables out, and docs/reference/CIA_DATA_MAP.md:66-70 says that `parecer` is discarded. In the DFP 2025 files, 51 opinions have a reservation and 19 are a denial of opinion.
- **Why it matters:** These are real edges of the ontology (company controls company, auditor audits company) at almost no cost and with no error of a model.
- **Weakest point:** The zeros must become null, or 836 foreign companies become 1 node. It gives none of the 3 sources that the owner named. The related-party table looks useful but prints no counterparty document in any of its 10,318 rows.

**Take it further**

```text
/supermatt:grill-with-docs I want to load the structured CVM tables that SILO-BZ does not plan to load: participacao_sociedade and auditor from the reference form (FRE), and the auditor opinion of the DFP. They become the first edges of the ontology by CNPJ. A CNPJ of zeros must be null and never a key. Existing code to reuse here: src/data_ingestion/fetch_fre.py.
Evidence: docs/ideation/2026-12-27-unread-sources-evidence.md
```

### 4. A front door for every document type

- **Size:** S
- **Summary:** Change the warehouse once, driven by the first 2 or 3 new sources: a document key (source, id, version), an instrument table (asset code, ISIN, issuer, issue, series), and evidence columns in the pattern that SILO-BZ already uses for text facts. Store the link, the hash, the page and the quote, not the PDF.
- **Basis:** `direct:` `doc_type` accepts only DFP, ITR and FRE, and `id_doc` is an integer (src/warehouse/schema.sql:18,22). SILO-BZ keys the same filings on `(protocolo, versao)` (src/store/migrations/04_cia.sql:176), and migration 88 has the pattern for text facts (span, prompt version, model, named UNIQUE key).
- **Why it matters:** Without it no trustee or rating report can be stored, and the move to SILO-BZ means new keys.
- **Weakest point:** It names no source, so it must not come first alone. A single generic table would lose the checks of the covenant table and would not match SILO-BZ; keep typed tables.

**Take it further**

```text
/supermatt:grill-with-docs I want the warehouse to accept documents that are not DFP: a text document key (source, id, version), an instrument table with the asset code, and evidence columns as in SILO-BZ migration 88. It must be the smallest change that serves trustee reports and rating reports, and it must move to SILO-BZ without new keys. See src/warehouse/schema.sql:18,22,161-190.
Evidence: docs/ideation/2026-12-27-unread-sources-evidence.md
```

### 5. Read first what the money points at

- **Size:** S
- **Summary:** Order the issuers by the reais of debentures that funds hold, and read only their latest trustee and rating report. Use block 4 of the fund portfolios (asset code and ISIN) and the debenture register for the issuer.
- **Basis:** `direct:` SILO-BZ docs/agents/dataset-notes.md:31-34: block 4 files R$ 788.9 bn of debentures in May 2026, against R$ 34.4 bn in block 6. `direct:` fund to issuer to statements is confirmed white space (docs/planning/COMPETITIVE_GAPS.md:439).
- **Why it matters:** A slow, short queue suits a server that blocks, and the first output is a sentence that the market understands.
- **Weakest point:** The number first given to the owner (245 funds, R$ 6.53 bn) came from block 6 only, so it covers a small part of the holdings. Issuers outside the CVM register have no report there.

**Take it further**

```text
/supermatt:grill-with-docs I want to choose which trustee and rating reports to read first by the reais of debentures that funds hold for each issuer. Use block 4 of the fund portfolios in SILO-BZ (cvm_fi_cda_acoes, debentures, asset code) joined to the issuer by anbima_debenture, read-only. See SILO-BZ docs/agents/dataset-notes.md:31-34.
Evidence: docs/ideation/2026-12-27-unread-sources-evidence.md
```

### 6. Quarterly headroom from a yearly document

- **Size:** M
- **Summary:** Take the limit and the definition from the trustee report, and compute the level each quarter from the accounts that SILO-BZ already has. Replay the printed quarters first, with a tolerance that is fixed before the run.
- **Basis:** `direct:` a replay with the open CVM files: Sabesp 1.02 / 1.16 / 1.84 / 1.88 against the printed 0,98 / 1,11 / 1,82 / 1,87; Motiva 3.33 against 3,1. `reasoned:` the limit changes only by amendment and the report comes up to 4 months late, so a slow document with fast open data gives a current headroom.
- **Why it matters:** Headroom that is current is worth more than a copy of a yearly table, and SILO-BZ lists covenant headroom as a gap.
- **Weakest point:** It is an approximation: Motiva misses by 7 %. Only 2 companies were tried. The definition of EBITDA in the contract must come from the deed.

**Take it further**

```text
/supermatt:grill-with-docs I want to compute covenant headroom each quarter: the limit from the trustee annual report and the level from ITR and DFP accounts. Fix the tolerance before the replay. First evidence: Sabesp within 0.01 to 0.05 in 4 quarters, Motiva off by 0.23.
Evidence: docs/ideation/2026-12-27-unread-sources-evidence.md
```

### 7. Expected list and slow archive

- **Size:** S to M
- **Summary:** Make the list of reports that must exist, fetch them slowly, and keep the text and the hash. Keep 3 states apart: not filed, not fetched, not a PDF. A gap becomes a signal only after the trustee's own page was checked.
- **Basis:** `direct:` CVM Resolution 17, art. 15: 4 months for the report, 3 years on the trustee's page (par. 2), and an updated list of its issues that each trustee must publish (par. 3). `direct:` 3 of the 6 files downloaded in the first probe were not PDFs, and src/pages/cache.py:43-68 does not check the type.
- **Why it matters:** Readers can be written again later; a document that is gone cannot. It also measures the coverage of idea 2.
- **Weakest point:** The 3 years apply to the trustee's page, and no expiry was found for the copy at CVM, so the hurry is not proved. No list of par. 3 was opened. Rating reports: keep the link and the hash only.

**Take it further**

```text
/supermatt:grill-with-docs I want a list of the trustee annual reports that must exist for each debenture, and a slow, polite queue that archives their text and hash. It keeps apart: not filed, not fetched, not a PDF. It stops at a block. The law is CVM Resolution 17, art. 15, par. 1 to 3.
Evidence: docs/ideation/2026-12-27-unread-sources-evidence.md
```

## Order

Start with idea 1. It decides the rest, needs no download, and is the answer that the owner asked for. Then idea 3 (free edges), and idea 2 with
idea 4 as the first proof on documents. Ideas 5 to 7 build on idea 2.

## Cut

| Idea | Reason |
|---|---|
| M9 Two documents check each other | Folded into idea 2 as its test. The limit is a good cross-check; the level is not independent, because the issuer supplies both numbers |
| M10 Annex of other issues | Folded into ideas 2 and 7. The entries print no CNPJ, the fields change by trustee, and they cover only 1 trustee |
| M13 Start from the columns that are always empty | Basis refuted: the rating column is 18 % filled. The true half (FIDC minimum subordination) goes into the map |
| M15 Small print as a signal | The breach condition stays in idea 2. The "being validated" note is the same sentence in both Pentágono reports, so it is not a signal |
| M16 Covenant history (amendments, waivers) | Cost over value now: no waiver minutes were opened, and no reader takes covenant clauses from deeds |
| M17 Guarantor list | Basis too thin: the annex names no guarantor; the deed does, and only 1 was seen |
| M18 Ranking of trustees | Refuted: the register date belongs to the issuer, and an issue with no covenant would count against the trustee |
| M19 One company, every source | Weaker than the map: no company was shown to have every document type. Useful as a hand-made proof inside idea 1 |
| M1, M2 | Combined into idea 1 |
| M3, M5, M6 | Combined into idea 2. The asset code table alone is mostly in SILO-BZ already |
| M7, M11 | Combined into idea 7 |
| C3 Covenant radar | Size L: it is ideas 2, 5 and 6 together. Do it after them |
| C5 Group graph | Its good half is idea 3. The join to the annex works by name only, which SILO-BZ forbids |
