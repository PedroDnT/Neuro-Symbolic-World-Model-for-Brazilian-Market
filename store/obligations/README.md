# What a company owes outside the loan note: pages, readings and answer key

11 companies, 12 filings: the DFP 2025 of each one, and the ITR of 30/09/2025 of Klabin. The words are defined in
`GLOSSARY.md`, "Company debt". The store holds facts only: no total and no estimate.

| File | What it holds |
|---|---|
| `filings.csv` | The file of each filing: its hash, its address when it is known, and the pages of the file that count. Page 1 of a filing is `first_page` of the file |
| `pages/<id_doc>.jsonl` | The text layer of every page of the notes that has text |
| `readings/<id_doc>/A.json`, `B.json` | 2 independent readings of the whole notes. `notes` holds the doubts of the reader |
| `decisions.json` | How each difference was settled: `by` page (the page answers it) or owner, with the reason |
| `settled/<id_doc>.json` | The answer key. `agreed`: the facts of both readings. `decided`: the facts of a decision. `leave_out` is not in the key; `accept_instead` is another right answer for the facts in `instead_of` |
| `disagreements.json` | The questions that are still open. Now none |

## Counts

| | Facts |
|---|---|
| In both readings | 142 |
| Kept by a decision | 12 |
| Accepted in place of another fact | 2 |
| Left out by a decision | 2 |

Of the 154 facts in the key, 74 are maturities of leases. The other 80 are balances, volumes of the period and terms.
2 facts of both readings also needed a decision about where the amount is recorded.

## Limits

- Both readers are the same kind of model and read the same text layer. They can make the same mistake, and an
  agreement is no proof. A person decided 5 cases and did not read the 142 others.
- The check found every quote and number on its page. It does not prove that the kind is right. The notes of the
  readings name the weak cases, such as the letters of credit of Braskem and the insured amounts of Hapvida.
- The page filter of the loan note (`src/pages/locate.py`) misses 14 pages of the key, in 8 of the 12 filings.
  So a run on the obligations reads the whole notes.
- Page 25 of Assaí prints the lease liability by period (461, 1.787 and 8.230). It is not in the key, because the text layer
  puts the labels too far from the amounts for 1 quote. `set_aside.json` holds the 3 periods, so that a score does not count
  them as wrong.

- `docs/BENCHMARK_OBLIGATIONS.md` lists the errors of the key that the first run of 2 models showed. They are corrected in the key of round 2.

## Commands

```bash
python -m src.obligations.gold check store/obligations/readings/*/*.json
python -m src.obligations.gold compare       # writes settled/ and disagreements.json again
python -m src.obligations.gold pages <dir>   # writes pages/ again from <dir>/<id_doc>.pdf
```

No command calls a model or the network.
