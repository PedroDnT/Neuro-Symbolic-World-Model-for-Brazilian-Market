# The 2nd test on 30 new companies

How well do the models read the obligations outside the loan note, with the instructions `obligations-v4` and the corrected check? The
30 companies of `store/obligations_new/` cannot answer this any more, because the instructions and the check were corrected with them in view.

## The sample

The order of `store/obligations_new/sample.csv` was drawn before the 1st test, and it does not change. The sample is the next 10 free companies
of each of the 3 groups: group 1 from order 13, group 2 from order 16 and group 3 from order 11.

A company is replaced by the next one of its group only by the 3 rules of `store/obligations_new/README.md`: controlled, no file, no text.
A company of the 1st test counts here as 1 that is already in the sample. What the notes say is never a reason.
`replaced.csv` names each replaced company and its reason.

**Limit:** rule 2 can favour companies with a good investor site, above all in the group with the smallest debt.

## The rule of the score

Written before the notes of these companies were opened, before the key and before the first call.

- **Models:** `mistralai/mistral-5-flash` and `meta/muse-ember-1.1`, with the calls of `docs/BENCHMARK_OBLIGATIONS.md` and a cap of US$ 2.
- **Frozen:** the instructions, the check and the scorer do not change between this commit and the result. An error that the
  readers find in the check is reported, and it is corrected only after the score.
- **Key:** 2 independent readings of the whole notes. The page settles a difference, or the owner does. The key is committed before the
  first call. A fact that a page proves and the check refuses is in the key.
- **Numbers:** the 3 F1 and their average. The result also gives precision and recall of the facts, for each model and for the facts that
  both models give, with a 95 % interval from 10,000 random draws of the companies (seed 20261227).
- **What the result means:** a model is good enough for the next step when each of the 3 numbers is at least 0.800. Facts can be
  used without a person only where the precision is at least 0.95.
