# Plan: read the obligations of all companies

A plan and a price. **Nothing here runs before the owner says yes.** The numbers are of 2026-12-27.

Goal: for each company, the facts of what it owes outside the loan note (leases, supplier finance, receivables sold, guarantees and others), each with its
quote and page. Facts only: no totals and no estimates.

## How many companies

Frame: the companies of the filed statements of 2025 that are not financial and have a filed debt of R$ 100 million or more.

| | Companies |
|---|---|
| In the frame | 342 |
| Already read (3 answer keys, 1 of the 71 is outside the frame) | 70 |
| **To read** | **272** |

The debt is very concentrated. In order of filed debt:

| Read the largest | Part of the filed debt of the 272 |
|---|---|
| 60 | 80 % |
| 100 | 90 % |
| 150 | 96 % |
| 272 | 100 % |

These parts count the debt of a parent and of its subsidiary twice, when both file. A subsidiary is read too, and its parent is noted.

Outside the frame, and not in this plan:

- 14 financial companies, 44 with a smaller debt and 21 with none.
- 5 that a company of the frame controls (JBS, Suzano, Raízen Energia, Aegea and BRF): their parent repeats their debt.
- 3 with no sector in the register: JBS N.V. repeats its parent J&F, Inter & Co is financial, and **Aura Minerals** has R$ 2.3 billion of its own debt. Only Aura
  is a real gap. Proposal: add it to stage 1.

## What it costs

Both models together cost US$ 0.013 for each company in 90 filings, and US$ 0.021 for the largest companies. The most expensive one was US$ 0.038.

| | Expected | Proposed cap |
|---|---|---|
| Stage 1: the 60 largest | US$ 1.30 | US$ 3 |
| Stage 2: the other 212 | US$ 2.80 | US$ 5 |
| **All** | **US$ 4.10** | **US$ 8** |

The models are not the cost. The files and the review are.

## The slow part: the files

The document server of CVM refuses our requests, and we do not go round a block. Each file must come from a public address: the site of the company, or another
publisher. In the 2 tests, 60 of 63 companies had a usable file: 1 had no public file and 2 had scanned pages.
At this rate about 13 of the 272 companies will stay out. They are listed with their reason, and no value is put in their place.

The sample had 20 companies of each size, so the rate for the largest ones can be better.

## What to do when the models disagree

From the 2nd test, 30 companies, with the corrected check:

| | Right | Wrong | Right of those scored |
|---|---|---|---|
| Facts that both models give | 92 | 2 | 98 % |
| Facts that only 1 model gives | 17 | 18 | 49 % |
| Lease maturities that both give | 158 | 0 | 100 % |
| Lease maturities that only 1 gives | 2 | 7 | 22 % |

11 facts of the key are given by neither model. These rates are a little too good, because the check was corrected with these companies in view.
The rate of the test itself was 97 % for the facts that both give.

A fact that only 1 model gives is a coin toss. So each fact gets a status, and nothing is thrown away:

1. **`agreed`**: both models give it and the check proves it. It can be used. Expected: about 9 for each company.
2. **`to_review`**: only 1 model gives it. It is stored, and nothing uses it before a review. Expected: about 2 for each company, 500 in all.
3. **`refused`**: the check refuses it. The reason is stored.

`share_financing`, `share_repurchase` and `other` stay `to_review` also when both models agree, until they have more cases: the tests hold too few.

The 500 facts can be settled by a 3rd reading that sees only the page and the claim. This is not tested. The 2 answer keys can test it before it is
used, with its own price and its own yes.

## Stages

**0. Files, no model call.** Find the files of the 60 largest companies. Check the name, the date, the text layer and the filed debt. Commit the page text.
Report how many are missing.

**1. The 60 largest.** Run both models under the cap. Then a control: 10 companies drawn at random before the run are read by 2 independent readers, as in the
tests. **Stop rule:** when less than 95 % of the `agreed` facts of these 10 are right, stage 2 does not start. 10 companies are few, so the interval is reported too.

**2. The other 212**, in 2 parts of 106, with the same control of 10 companies for each part.

**Alarms that need no model**, for each company:

- the periods of a carrying schedule add up to the lease balance;
- an amount is larger than the filed debt, or 1,000 times that of the other model;
- 1 amount stands in 2 kinds;
- a large company has no lease at all.

An alarm moves the fact to `to_review`. It never changes a value.

Added on 2026-12-28, after the control of ranks 31 to 60: when the check refuses 1 line of a lease schedule because its year is not after the reference date,
the whole schedule of that page waits for a review.

Added on 2026-12-29, after the control of ranks 91 to 120: when a lease schedule has a hole before a period (2028, then "Acima de 2029"), that period waits for a
review. The other periods stay as they are.

Changed on 2026-12-29, after the control of ranks 121 to 150: the alarm of the sum adds the current part ("Circulante", 0 to 12 months) to a schedule by year that starts after it. When the
schedule by year starts inside those 12 months, its years are doubtful, and all its periods wait for a review.

Added on 2026-12-30, after the control of ranks 181 to 210: when 2 lease schedules of 1 filing differ by more than 2 % for the same stretch of time, the periods of both wait for a review, from the
first difference on. The same holds when 1 whole schedule ends and the other has an amount after its end, and when 1 schedule gives 2 amounts for 1 period. Nothing here says which schedule is right.

Changed on 2026-12-31, after the control of ranks 211 to 240: when a page prints a lease balance and the interest that leads from it to the total of an undiscounted schedule, this schedule is the
right one and does not wait. A schedule with another total waits, however small the difference is. The total cannot choose between 2 schedules with the same total.

## Where the data goes

`store/obligations_all/`: the files read, the page text (about 50 MB for all, at the 0.19 MB of each filing until now), the replies, and 1 table of facts with
status, quote and page. The warehouse schema does not change. How this enters SILO-BZ is a later decision.

## What the owner decides

1. Stage 0 for the 60 largest: yes or no. It costs no model call.
2. The cap of US$ 3 for stage 1, after stage 0 says how many files exist.
