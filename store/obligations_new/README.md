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
