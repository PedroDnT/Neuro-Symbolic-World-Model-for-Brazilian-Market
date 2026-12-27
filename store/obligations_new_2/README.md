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

## The key

281 different facts: 120 balances, volumes and terms, and 161 maturities of leases. Both readings gave the same 270 items, and 10 filings had
a difference. The pages settled them, except 1 that the owner settled (`decisions.json`). The key was committed before the first call.

**What the owner decided (2026-12-27):**

| Company | Amounts | Decision |
| --- | --- | --- |
| Rodobens (bank of the group), Randoncorp | deposits R$ 1,372.6 million, issued notes R$ 1,296.1 million, on-lending R$ 212.1 million; funds of third parties R$ 738.9 million | Keep as `other`. They are **funding of a bank or finance company of the group**, not ordinary debt of the company: do not add them to it without a look |
| Contax | 3 lines "FIDC" of R$ 54.9, 2.3 and 12.8 million | Keep as `receivables_sold`. The kind rests **on the name only**: no page describes a sale. They are also in the loan note, so they must not be added to the debt |
| EPR | Preferred shares that the company can redeem | Keep as `share_financing` with no amount. They are in equity, and the company has no duty to redeem them |

For Randoncorp, the page prints only the name of the line. That it is funding of the bank of the group is an inference of both readers.

**Facts that the check refuses are in the key.** The readers saw 6 facts that a page proves and `src/obligations/check.py` refuses, in 5 of the 30
filings. They have `take: add`. A model that reads them right still loses them, as in the 1st test.
This was the check of the test. It was corrected afterwards and now proves all 6 (`docs/BENCHMARK_OBLIGATIONS.md`, last section).

**A 2nd lease schedule of the same basis** is often printed in the note on liquidity risk. The instructions do not ask for it and do not forbid
it, so it is in `set_aside.json`: it gives no point and costs no point. Where both readers gave the 2 schedules, both are in the key.

**Pictures:** the carrying schedule of ISA Energia is a chart with no text. It is not in the key.

**Limit:** both readers are models, and they can share an error. The 270 items on which they agree were not all read again: only the doubts that the
readers wrote were reviewed, and some of them on the page.
