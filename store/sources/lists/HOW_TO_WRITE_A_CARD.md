# How to write a card

A card is 1 JSON file for 1 source or 1 family of documents: `store/sources/cards/<group>/<id>.json`. The group is `company`,
`fund` or `other`. The code that reads it is `src/sources/cards.py`.

## Steps

1. Run the check for your group. It prints every entry of the lists that has no card yet:

   ```bash
   python -m src.sources.check store/sources --group company
   ```

2. Read the entry in `store/sources/lists/`. It has the number of documents, the columns of a table, and `silo_tables`: the
   tables of SILO-BZ that already hold it. In `fnet_types.json` a null count is a category with no document in the fund
   register in 6 months, mostly of CRI and CRA: the types inside it are not known, so say in the card what you saw.
3. Open 2 or 3 real documents of different layouts when the source is a candidate. For a table, open the table.
4. Write the card. Put every entry that it answers for in `covers`. An entry can have more than 1 card.
5. An entry that is not worth a card goes to `cards/<group>/exclusions.json`, with the reason:

   ```json
   {"cvm:fi-doc-entrega": "the reason, for example: same data as the open CSV of cvm:fi-doc-cda"}
   ```

6. Run the check again. It must end with `OK`.

Keep apart, in different cards, the entries that SILO-BZ reads and those that it does not: a card has 1 status.

## Fields

| Field | What to write |
|---|---|
| `id`, `group` | The name of the file and of its directory. Lower case, digits and `_` |
| `covers` | Ids of list entries of your group. Never a pattern: write each id |
| `facts` | `fact` from `facts.json`; `quote` as printed; `page` of the PDF file, from 1, or `column` of a table, never both; `url` and the date `opened` |
| `keys` | `key`: cnpj, cvm_code, asset_code, isin, ticker, lei, cik or process_number. `of`: whose key it is. `fill_rate` from 0 to 1, or `null` when it was not counted. `basis`: how it was counted. When the source prints no key, write `cnpj` with `printed: false` |
| `format` | pdf, csv, json, xml, html, xlsx, docx, txt |
| `documents` | `count`, or `null` when it was not counted, and `basis`: where and which period |
| `access` | `open`, `blocked`, `login` or `paid`, and a note |
| `terms` | `read: true` with a quote and the address, or `read: false` with `null` in both. A quote from a search index is not "read": say it in the note of `access` |
| `silo` | See the next table |
| `opened` | Each document that you opened: `url`, `layout` (who made it, what it looks like), date. Every quote comes from a document in this list |
| `candidate`, `reason` | Should SILO-BZ ingest it, and why |
| `question` | The question of an analyst that it answers, in Portuguese |
| `feeds` | The entities and the relations of the ontology, in lower case with `_` |
| `value`, `effort` | 1 (low) to 3 (high), with a reason |

| `silo.status` | Meaning | `tables` |
|---|---|---|
| `read` | A table holds the content | needed |
| `registered_only` | A table holds the link or the name, and nobody reads the content | needed |
| `stopped` | A table exists and its load was stopped | needed |
| `planned` | A plan of SILO-BZ has it | can be empty |
| `absent` | Nothing | must be empty |

`silo.pointer` is the file and the line in SILO-BZ. For `absent` it says where you looked.

## Rules

- Real data only. A number that was not counted is `null`. Never guess a quote, a page or a key.
- No personal data: no CPF, no e-mail address, no name of a private person, also not inside a quote.
- A refusal (HTTP 403, a captcha, a login) is `blocked` or `login`. Write it down and do not work around it.
- A rating is the grade, the agency and the date. Do not copy the text of an agency.
- A fact that is not in `facts.json` goes to `cards/<group>/facts_extra.json`: `{"new_fact": {"pt": "...", "en": "..."}}`.

## A full example

`store/sources/cards/company/trustee_annual_report.json`. The facts were read in the files on 2026-12-27; the counts come from
`ipe_types.json` and from `docs/ideation/2026-12-27-unread-sources-evidence.md`.

```json
{
 "id": "trustee_annual_report",
 "name": "Relatório anual do agente fiduciário",
 "group": "company",
 "covers": ["ipe:dados_economico_financeiros/relatorio_de_agente_fiduciario"],
 "facts": [
  {
   "fact": "covenant_limit", "quote": "Limite<=4,5", "page": 5, "opened": "2026-12-27",
   "url": "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?Tela=ext&descTipo=IPE&CodigoInstituicao=1&numProtocolo=1512553&numSequencia=1037259&numVersao=1"
  },
  {
   "fact": "covenant_level", "quote": "Apurado=3,1", "page": 5, "opened": "2026-12-27",
   "url": "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?Tela=ext&descTipo=IPE&CodigoInstituicao=1&numProtocolo=1512553&numSequencia=1037259&numVersao=1"
  },
  {
   "fact": "covenant_status", "quote": "Atendido", "page": 5, "opened": "2026-12-27",
   "url": "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?Tela=ext&descTipo=IPE&CodigoInstituicao=1&numProtocolo=1512553&numSequencia=1037259&numVersao=1"
  },
  {
   "fact": "rating", "quote": "brAAA Standard & Poor's", "page": 3, "opened": "2026-12-27",
   "url": "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?Tela=ext&descTipo=IPE&CodigoInstituicao=1&numProtocolo=1512553&numSequencia=1037259&numVersao=1"
  }
 ],
 "keys": [
  {
   "key": "asset_code", "of": "the debenture", "printed": true, "fill_rate": 1.0,
   "basis": "11 of the 11 reports that were opened (7 trustees)"
  },
  {
   "key": "cnpj", "of": "the issuer, in the report", "printed": true, "fill_rate": 0.55,
   "basis": "6 of the 11 reports that were opened print a well-formed CNPJ of the issuer"
  },
  {
   "key": "cnpj", "of": "the issuer, in the row of the CVM register", "printed": true, "fill_rate": 0.999,
   "basis": "1,244 of 1,245 rows of 2026 have a CNPJ that is not only zeros"
  }
 ],
 "format": ["pdf"],
 "documents": {
  "count": 1245,
  "basis": "ipe_types.json: documents of 369 companies in the CVM register, delivered from 2026-01-01 to 2026-12-18"
 },
 "access": {
  "status": "open",
  "note": "No login. The document server of CVM refused 2 of 6 downloads (HTTP 403), so the queue must be slow and stop at a refusal."
 },
 "terms": {"read": false, "quote": null, "url": null},
 "silo": {
  "status": "registered_only",
  "tables": ["cia_event"],
  "pointer": "src/parsers/field_maps/cia_event.py:25: the row of the register with its link, never the content"
 },
 "opened": [
  {
   "layout": "Pentágono: a table of the ratios by quarter with Limite, Apurado and Atendido; 18 pages, text layer",
   "opened": "2026-12-27",
   "url": "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?Tela=ext&descTipo=IPE&CodigoInstituicao=1&numProtocolo=1512553&numSequencia=1037259&numVersao=1"
  },
  {
   "layout": "Oliveira Trust: limit, level and result in 1 line, with a map to the items of art. 15; 7 pages",
   "opened": "2026-12-27",
   "url": "https://api.mziq.com/mzfilemanager/v2/d/29633c00-23f7-4765-9594-926012179477/1fb040cc-a39f-113f-1dd2-91341e581a9e?origin=2"
  },
  {
   "layout": "Vórtx: prints the rating and the asset code, and no covenant; 9 pages",
   "opened": "2026-12-27",
   "url": "https://api.mziq.com/mzfilemanager/v2/d/5fd7b7d8-54a1-472d-8426-eb896ad8a3c4/10eff398-335e-df61-d9c5-32bb720f3614?origin=1"
  }
 ],
 "candidate": true,
 "reason": "The limit, the measured level, the rating and the asset code are in 1 document that CVM Resolution 17, art. 15, makes mandatory. The notes of some companies print no limit.",
 "question": "Quais emissores estão perto de romper um covenant, e quais fundos têm o papel?",
 "feeds": {
  "entities": ["issuer", "debenture", "trustee", "covenant", "rating"],
  "relations": [
   {"subject": "issuer", "relation": "issued", "object": "debenture"},
   {"subject": "debenture", "relation": "has_covenant", "object": "covenant"},
   {"subject": "debenture", "relation": "has_rating", "object": "rating"},
   {"subject": "trustee", "relation": "represents_holders_of", "object": "debenture"}
  ]
 },
 "value": {"score": 3, "reason": "Covenants and ratings are 2 of the 3 facts that were asked for by name."},
 "effort": {"score": 2, "reason": "The files have a text layer, but each trustee has its own layout and some print no covenant."}
}
```

## After the cards

`python -m src.sources.build store/sources` writes `facts.csv` and the tables of `README.md`. `--check` fails when 1 of them is
not equal to a fresh build. To refresh the lists, see the text at the top of `src/sources/lists.py`.
