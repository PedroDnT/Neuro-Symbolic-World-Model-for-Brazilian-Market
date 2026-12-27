# Benchmark of the obligations outside the loan note

Which model reads best what a company owes outside its loan note? The key is `store/obligations/` (its README
gives the counts and the limits). **This rule was committed before the first call of a model.**

## Rule

| | |
|---|---|
| Models | `mistralai/mistral-5-flash` and `meta/muse-ember-1.1`, the best 2 of `BENCHMARK_ROUND1B.md` |
| Filings | the 12 of `store/obligations/filings.csv` |
| Input | the whole notes, as text. The page filter of the loan note misses 14 pages of the key |
| Instructions | `obligations-v1`, effort low, 64,000 output tokens |
| Calls | 1 for a filing, and a 2nd one when the check refused something |
| Cap | US$ 2 for all calls together. The worst case is US$ 1.66 at the prices of 2026-12-26 |

Only what the check proves on the page counts. A failed filing has no fact and only the answer `not_found`. It can be
started again while the cap allows it.

3 numbers, each an F1 of all 12 filings together:

1. **Questions**: the kinds that the company has. A kind is found when the check proved an amount of it.
2. **Facts**: balances, volumes of the period and terms. Kind, measure and value must be equal. There is no
   tolerance, because a value is copied from the page. The same fact twice counts once.
3. **Lease maturities**: basis and period must be equal, and the amount can differ by 1 %.

**The score is the average of the 3.** The best score wins; when 2 scores are equal, the cheaper model wins. A model is
good enough for the next step when each of the 3 numbers is at least 0.800.

- An answer that the key accepts in place of another one (`accept_instead`) counts as right.
- A fact of `store/obligations/set_aside.json` gives no point and costs no point.
- Not scored: `recorded`, the source, the creditor, the name, the page and the quote.

The report gives the numbers of each kind and every difference (`score.json`). The key does not change after the first call.
When a difference shows an error of the key, the report says so and the score stays.

12 filings can compare 2 models and show their errors. They cannot prove a rate of 95 % on new companies.
