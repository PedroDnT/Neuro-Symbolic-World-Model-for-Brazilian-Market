# The test on 30 new companies

How well do the models read the obligations outside the loan note of companies that were never in view? The
instructions (`obligations-v2`), the check and the 2 models of `docs/BENCHMARK_OBLIGATIONS.md` stay as they are.

## The sample

`sample.csv` was drawn by `src/obligations/sample.py`, with a fixed seed, before any of these filings was opened. It holds
all 315 companies of the frame in the order of the draw: 3 groups by filed debt, and the first 10 of each group are the sample.

A company is replaced by the next one of its group only when:

1. **Controlled.** A company that was left out of the frame, or 1 that is already in the sample, controls it. Its notes repeat the
   words of the other one.
2. **No file.** The financial statements of that filing are not at a public address: the site of the company, the server of its
   investor relations or another public publisher. A block, a login or a payment counts as no file.
3. **No text.** The file has no text layer for the notes.

What the notes say is never a reason. `replaced.csv` names each replaced company and its reason.

**Limit:** rule 2 can favour companies with a good investor site, above all in the group with the smallest debt.

## The rule of the score

Written before the key and before the first call.

- **Models:** `mistralai/mistral-5-flash` and `meta/muse-ember-1.1`, with the calls of `docs/BENCHMARK_OBLIGATIONS.md` and a cap of US$ 2.
- **Frozen:** the instructions, the check and the scorer do not change between this commit and the result. An error that the
  readers find in the check is reported, and it is corrected only after the score.
- **Key:** 2 independent readings of the whole notes, as in `store/obligations`. The page settles a difference, or the owner does.
  The key is committed before the first call.
- **Numbers:** the 3 F1 and their average, as before. The result also gives precision and recall of the facts, for each model and for the
  facts that both models give, with a 95 % interval from 10,000 random draws of the companies (seed 20261227).
- **What the result means:** a model is good enough for the next step when each of the 3 numbers is at least 0.800. Facts can be
  used without a person only where the precision is at least 0.95. The interval says how sure each of these is.

## The key

255 facts: 118 balances, volumes and terms, and 137 maturities of leases. Both readings gave 207 facts, and 35 differences were left.
The owner settled 7 facts of 6 companies, and the pages settled the others (`decisions.json`).

**Facts that the check refuses are in the key.** The readers saw 38 facts that a page proves and `src/obligations/check.py` refuses, in 9
of the 30 filings. They have `take: add`. A model that reads them right still loses them, so the score is that of the
whole pipeline and not only of the model.

This was the check of the test. It was corrected afterwards and now proves 23 of the 38 (`docs/BENCHMARK_OBLIGATIONS.md`, last section).
`score.json` and `interval.json` of the benchmark hold the result of the test, from commit `318a612`. A new `--score` gives the later one.

What is too unclear to be right or wrong is in `set_aside.json`: it gives no point and costs no point.

Pictures: 3 tables of Lupatech, several of Armac and some of Camil and João Fortes have no text. Their facts are not in the key.
