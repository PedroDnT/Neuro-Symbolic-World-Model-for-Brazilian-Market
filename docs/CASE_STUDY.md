# Case study: testing an FX contagion engine for Brazilian companies

**Status: frozen, 2026-12-02.** The predictive line stopped after 4 registered tests failed. This page is the summary; the detail is in `docs/IMPROVEMENTS.md` and `docs/DEEP_STUDY.md`.

## The question

Can public filings tell a credit analyst which Brazilian listed companies a dollar shock will hurt, and can the damage spread from company to company?

## What was built

- **Data:** quarterly statements of about 950 non-financial filers (2011 to 2024), macro series (SELIC, IPCA, PTAX), and ownership and supplier links.
- **LLM extraction with proof:** a model read the debt notes of 100 companies. Each debt line must carry a verbatim quote from the source. Each amount must match a number of that quote exactly. The lines are checked against the filed totals and the filed foreign-currency split. Corrections need a quoted source. The cost of all extraction was below US$ 32.
- **Engines:** a seasonal ridge forecast with stated accounting rules for the shock, a graph neural network (GATv2 + GRU) for comparison, rule checks (leverage, interest coverage), and an audit trail for each number.

## How it was tested

Each test followed the same 4 rules:

1. The pass rule was committed to the repository before any outcome was read. The commit times prove the order.
2. Where a person had to read a document, 2 independent readers read it without the predictions. The author settled each disagreement from the source and recorded it.
3. A fresh reviewer, which received only the code and the data, re-ran each pair of steps and gave a written verdict. The verdicts are copied word for word.
4. A failure stays a failure. Readings chosen after a result are labelled "exploratory" and cannot change a verdict.

## Results

| Test | Question | Result |
|---|---|---|
| Forecast score | Does the ridge beat a naive forecast on 12 held-out quarters? | Yes, by 1.2 % (95 % interval of the gain above 0). Small. |
| Step 3 | Does a signed FX layer rank firms better than simple baselines in 9 dollar-shock quarters? | **Failed**: 2 wins of 9, rule needed 7. |
| Step 4 | How much of a dollar move on FX loans shows in the financial result? | 0.67 of it. **Fragile**: the result depends on a reading chosen after the result. |
| Step 6 | How much can company-to-company links add to the direct loss? | At most 25 % to 53 % in the worst case. 1 link (Petrobras against Braskem) decides most of it. |
| Step 7 | Can the notes reveal a hidden hedge gap? | **Failed**: 7 of the 9 findings came from the method or the data, not from hedges. |
| Step 8 | Does the stated FX sensitivity (IFRS 7 tables) predict 2025 FX results? | **Failed**: skill -1.8 %, rule needed 10 %. 1 Oi quarter holds 96 % of the error. |
| Deep study step 2 | Does the stated FX sensitivity predict credit events after the 2015 and 2020 dollar shocks (63 company-shocks, 16 events)? | **Failed**: risk ratio 1.75, p 0.27. A free check (FX loans above 40 % of equity) passed at p 0.068, but only because of 2 doubtful events. |
| Side test: FIDC contagion | Does the delinquency of funds that share an originator predict a fund's delinquency rise (51,827 test fund-months, 2024 to 2026)? | **Failed**: Gini lift -0.001 (interval -0.004 to +0.002), rule needed 0.02. The raw signal exists, but the fund's own history already holds it. See `docs/FIDC_CONTAGION.md`. |

## What survives

- An audited, quote-backed data set of the debt exposure of 100 companies, checked against the filed figures. Where the note and the filed split disagree, the flag tells an analyst which note to read.
- A ranking that works as a leverage screen, not as a measure of FX risk.

## What I learned

1. **Pre-registration changes the result.** Several of the author's readings looked like findings: a +33.5 % hedge-gap skill, firms that "understated" their FX risk, a contagion bound of "at most 15 %". Each one fell or became fragile when it met a rule fixed in advance and a fresh reviewer.
2. **A few rows can decide a test.** 1 Oi quarter decided step 8. 2 doubtful events decided the free check in the deep study. Name the outliers before the test, not after it.
3. **LLM extraction needs mechanical proof.** A verbatim quote and an exact number match caught wrong units, wrong columns and wrong-scale amounts. A model's own labels were wrong in 3 debt tables.
4. **The target must measure the thing.** In step 3 the target was mostly the normal interest cost of each firm, so no FX signal could win.
5. **Stop when the evidence says stop.** After 4 failures with independent checks, more tests would cost money and most likely fail again.
6. **A network feature must beat the entity's own history, not a naive baseline.** In the FIDC side test, the signal from funds that share an originator was real: 34.5 % of funds had a delinquency rise when their linked funds were most stressed, against 25.2 % when least. But a fund's own aging data already held it. The network added no lift (Gini 0.610 against 0.609, interval -0.004 to +0.002). A raw correlation is not new information.

## What I would do differently

- Define the outcome and its outliers first, and test the power of the design before any extraction.
- Start from a smaller question with a clear user, and build the engine only after a signal exists.
