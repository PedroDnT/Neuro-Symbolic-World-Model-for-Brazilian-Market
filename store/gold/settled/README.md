# The settled gold

The answer key of the benchmark (`docs/BENCHMARK_ROUND1.md`, sections 3 and 4). Only `decisions.json` is written by hand.
The other files come from it, from `store/gold/readings/` and from `store/gold/omitted/`, always the same.

| File | What it is |
|---|---|
| `decisions.json` | the decisions on the open cases, with their reasons |
| `<cd_cvm>.json` | the gold of 1 company, and the hashes of the 2 readings |
| `set_aside.json` | the forms that are not scored: they give no point and cost no point |
| `picture_facts.json` | what only a picture prints. Not in the 3 scores. They also work as set-aside entries |
| `SAMPLE.md` | 12 agreed items for the owner to check against the PDF |

## Counts: 25 companies

| Table | Gold items | agreed | by the owner | by the session | Set aside | Picture facts |
|---|---|---|---|---|---|---|
| debt_line | 731 | 727 | 4 | 0 | 11 | 13 |
| maturity_bucket | 290 | 290 | 0 | 0 | 45 | 15 |
| covenant | 100 | 95 | 5 | 0 | 0 | 0 |
| **all** | 1121 | 1112 | 9 | 0 | 56 | 28 |

Decisions that the session made and reported to the owner after: S1, U1.

## An item

- `item`: the fields of the reader. `values`: the scored fields, computed by the check of the extractor.
- `pairing`: the fields that section 4 compares. Amounts and limits are exact decimals, written as strings, in reais.
- `decision`: `agreed`, or `owner` or `session` with the id of the decision and the reader that it took.
- `unscored`: the fields that are not scored and that the 2 readers wrote in another way. `took` names the
  reader whose value is in `item`.

In `set_aside.json` the same form from both readers is 1 entry. `check` says for each reader if the form alone
passes the check of the extractor, or the reason why not. The check refuses 9 entries for every reader that
gave them. Their values come from the formula of section 6, "Precision before the check": the sum of the printed
amounts, times the unit that the item says, with no minus sign when `printed_as_outflow` is true. The period is
the one that the item says (1 year later when `starts_after_first_year` is true).

## Change a decision

1. Edit `decisions.json`. Every group of `store/gold/readings/disagreements.json` needs exactly 1 decision.
2. Run `python -m src.benchmark.check_gold store/gold --build`, then the same without `--build`.
   It must exit with 0.
3. Commit the decision and the built files together.

A changed reading needs `python -m src.benchmark.readings compare` first. After the first paid model run
nothing here changes.

## Limits

- Both readers are models of 1 family. An error that both make stays in the gold. `SAMPLE.md` is a small test of this.
- Klabin (12653) prints its rates after swaps, so its indexers are the ones after the swap.
- An item that a reader left out and that no decision names is not here: a model that gives it is wrong.
