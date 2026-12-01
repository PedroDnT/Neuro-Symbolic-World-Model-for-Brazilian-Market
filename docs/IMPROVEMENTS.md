# Improvement tracker

The owner's goal: track every improvement in order, and re-evaluate after every 2 steps. The owner named `/advisor` for the re-evaluations. `/advisor` is a command in the user interface: an agent cannot call it (tried on 2026-11-25; the tool answered "a UI command, not a skill"). So RE1 to RE3 used fresh reviewer agents, and the owner can run `/advisor` on this file to check them. Each re-evaluation is done by a fresh reviewer agent that gets the code and the results, not the author's conclusions. Its verdict is copied here, with what changed because of it.

Background: `docs/network_panel.md`.

| Step | Improvement | Status | Evidence |
|---|---|---|---|
| 1 | State the panel verdict in the README and the pages | done | README section "What the network panel and the tests found" (renamed after RE2); `docs/network_panel.md` |
| 2 | Build the filed-outcome panel (financial result, translation and hedge lines, FX loans, equity) for all non-financial filers | done, fixed after RE1 and its check | `src/data_ingestion/filed_panel.py` writes `data/filed_panel.csv`: 27,820 company-quarters, 945 non-financial companies (628 consolidated, 317 that file only individual statements), 2011 Q1 to 2024 Q4. Fiscal Q2 and Q3 use the filed 3-month values; fiscal Q1 is the year to date; fiscal Q4 is the annual value minus 9 months. April-to-March companies are included. The financial result matches the raw filings in 107 rows checked by hand, and an independent rebuild matches all 27,822 rows. Translation and hedge are unknown (empty) for 2,769 rows whose filing shows only a nonzero total. `restated_q` marks 1,412 rows where the year-to-date difference disagrees with the filed 3-month value; `suspect_q` marks 58 rows. The step 3 rule leaves 325 to 470 companies in each event quarter. 34 tests in `tests/test_filed_panel.py`. |
| RE1 | Re-evaluation of steps 1-2 | done | Step 1: pass with fixes. Step 2: fail (1 blocker), then fixed. Verdict and changes below. |
| 3 | Signed first-hop event test (kill rule below, fixed before the run) | **failed** | `python -m src.evaluation.event_test` (`data/event_test.csv`). The signed predictor beats both baselines in 2 of 9 quarters; mean gain -0.27, t = -3.0. The pass rule needs 7, 0.15 and 2. Result and a design problem of the target: see "Step 3 result" below. |
| 4 | Pass-through regression with firm fixed effects (kill rule below) | **survived (winsorized reading, chosen after the result), fragile** | `python -m src.evaluation.pass_through` (`data/pass_through.csv`). θ = 0.665, clustered 95 % interval 0.59 to 0.74, firm bootstrap 0.51 to 0.80 (327 firms, 7,002 rows). Out-of-sample skill 22.4 % against the firm mean; 12 wins of 12 test quarters. See "Step 4 result" below. |
| RE2 | Re-evaluation of steps 3-4 | done | Step 3: final, failed (3 of 3 reviewers). Step 4: survived under the code's reading of the rule (2 of 2 reviewers that checked it), but fragile: see below. |
| 5 | If step 3 passes: the stress engine uses the fitted signed layer; score the 2025 filings frozen | **cancelled** (step 3 failed) | The README states the result with the wording that RE2 corrected. |
| 6 | Contagion capacity bound for 4 historical shock sizes | done, corrected after RE3 | `python -m src.evaluation.contagion_bound` (`data/contagion_bound.csv`). The first run ("at most about 15 %") was wrong: a bug gave companies with negative equity no distress. Corrected worst case: the second round is **25 % to 53 %** of the direct loss (registered FX rule), about 14 % if companies insolvent before the shock pass on nothing. 2 or 3 links drive it. See "Step 6 result". |
| RE3 | Re-evaluation of steps 5-6 | done | Step 5 cancellation: pass (2 of 2). Step 6: fail on the claim (2 of 2), then corrected. Verdicts and changes below. |
| 7 | Hedge gap for credit analysts (method and pass rule below, fixed before the run) | **failed; method does not measure a hedge gap** | Validation failed (skill -1.0 %). RE4: 7 of the 9 named classes come from the method or the data, not from hedges (see "RE4"). Only Suzano and BRF are real, and neither is hidden. The blind 2025 test is not run on this method. |
| 8 | Stated FX sensitivity (IFRS 7 tables) and a blind 2025 test of the hedge gap | **blind test failed; uninformative** | 24 companies tested. Skill -1.8 % (rule: 10 %), rank correlation 0.15 (rule: 0.2). RE5: 1 Oi quarter holds 96 % of the error, and the 2024 baseline holds the 2024 FX losses, so the test could| RE5 | Re-evaluation of steps 7-8 | done | Both failures final. 2 author claims wrong (cause of the step 8 failure; the "understated" reading). 2 frozen figures wrong (Braskem, Light); the verdict does not change. All 3 reviewers: stop the predictive line. |
 not judge the statements. The "1 to 2 times" reading is withdrawn. |

## Kill rules, fixed before the runs

Sharpened after RE1 and after its check, before any step-3 or step-4 result exists.

**Common definitions**
- **Event quarters:** quarters from 2015 Q1 to 2024 Q4 with |PTAX(q) / PTAX(q-1) - 1| > 10 %, where PTAX is the last SGS-1 value of the quarter (`data/macro_quarterly.csv`). These are 9 quarters: 2015 Q1, 2015 Q3, 2018 Q2, 2020 Q1, 2021 Q2, 2022 Q1, 2022 Q2, 2024 Q2, 2024 Q4. The shock s(q) is that signed change.
- **Firms:** all rows of `data/filed_panel.csv` with fin_result_q, oci_translation_q and oci_hedge_q known, `suspect_q` false, `equity_lag` at least 5 % of `total_assets_lag` and at least R$ 10 million. A quarter needs at least 50 firms. (`restated_q` rows stay: they use the filed 3-month value.)
- **Target (step 3):** (fin_result_q + oci_translation_q + oci_hedge_q) / equity_lag, before tax (`oci_tax_q` is not included).

**Step 3 passes** only if all of these are true:
1. The signed predictor (pooled pass-through plus each firm's translation and hedge slopes, fitted only on quarters before q) beats both the shipped rule and the sector mean in at least 7 of the 9 event quarters.
2. Its mean gain over the better of the 2 baselines, per quarter, is at least 0.15.
3. A one-sample t statistic over the 9 gains is at least 2.
- Score: the Spearman rank correlation with the target in each event quarter.
- **Shipped rule:** (debt_short_lag + debt_long_lag) × s(q) × 0.66 / equity_lag. The 2024 debt notes are not used, because they would look ahead.
- **Sector mean:** for each CVM sector, the median of target / s over the event quarters before q, times s(q). (A median, so that a few companies with almost no equity do not decide it.)
- The firm's own 4-quarter mean is reported as a 3rd comparison, but it is not part of the rule.

**Step 4 fails** if any of these is true:
1. The out-of-sample skill is below 10 %. Skill = 1 - MSE(model) / MSE(firm mean), on fin_result_q / total_assets_lag.
2. The model wins fewer than 9 of the 12 test quarters (2022 to 2024).
3. The 95 % interval of the dollar pass-through contains 0 or 1.
- Exposure: (fx_loans_short_lag + fx_loans_long_lag) × s(q) / total_assets_lag, for firms with a nonzero filed split only. A 0 in the split does not prove that a firm has no foreign-currency debt. Rows with `suspect_q` true are left out.
- The model has firm fixed effects, with an expanding window up to q-1. Winsor limits come from the training quarters only.
- Standard errors are clustered by quarter, with a firm bootstrap as a check.

**Step 3 method, fixed before the first run** (`src/evaluation/event_test.py`)
- For each event quarter q, the training rows are all panel rows before q that meet the firm rule. Training variables are winsorized at their 1st and 99th percentiles in the training rows.
- (a) Shipped rule, as above, with the sign of a loss: -0.66 × (debt_short_lag + debt_long_lag) × s(q) / equity_lag.
- (b) Pooled pass-through: the slope θ of fin_result_q / equity_lag on x = -(fx_loans_short_lag + fx_loans_long_lag) × s / equity_lag, with quarter fixed effects (both demeaned by quarter), by least squares on the training rows. Prediction: θ × x(q). A firm with a 0 split gets 0.
- (c) Signed predictor: (b) plus β_i × s(q). β_i is the slope through the origin of (oci_translation_q + oci_hedge_q) / equity_lag on s over the firm's training quarters. A firm with fewer than 8 training quarters gets β_i = 0.
- Sector median: for each sector, the median of target / s over the training quarters with |s| > 10 % (from 2011 on, so 2015 Q1 has 4 earlier events), times s(q). A sector without such rows gets the median of all firms.
- Firm 4-quarter mean (reported only): the mean target of the firm's last 4 training quarters.
- Score: Spearman correlation with the target, on the firms that have a target in q. Ties get average ranks.

**Step 4 method, fixed before the first run** (`src/evaluation/pass_through.py`)
- Rows: all panel rows with fin_result_q, `total_assets_lag` > 0, `suspect_q` false, and a nonzero filed split at q-1 (fx_loans_short_lag + fx_loans_long_lag > 0).
- y = fin_result_q / total_assets_lag; x = -(fx_loans_short_lag + fx_loans_long_lag) × s / total_assets_lag, in every quarter (not only event quarters).
- θ: least squares of y on x after removing firm and quarter means (two-way fixed effects, by alternating demeaning until the change is below 1e-12).
- For each test quarter q from 2022 Q1 to 2024 Q4: fit on the rows before q, with y and x winsorized at the 1st and 99th percentiles of those rows; the same limits are applied to the rows of q. Prediction: the firm's training mean of y + θ × (x - the firm's training mean of x). Baseline: the firm's training mean of y. Only firms with at least 4 training quarters are scored.
- Skill = 1 - (sum of squared errors of the model) / (sum of squared errors of the baseline), over all rows of the 12 test quarters. A quarter is a win when the model's squared error in that quarter is lower.
- Interval of θ: θ fitted on all rows through 2024 Q4, with a standard error clustered by quarter; 95 % interval = θ ± 1.96 standard errors. A firm bootstrap (200 draws, percentile interval) is reported as a check.

**Step 6 method, fixed before the first run** (`src/evaluation/contagion_bound.py`). A bound, not a test: it has no pass rule.
- Firms: the 100-company universe (all 47 link endpoints are in it). Balance: 2024 Q4 (`data/cvm_quarterly.csv`), plus trade receivables (account 1.01.03) from the same filing.
- Shocks: the 4 largest dollar rises since 2015, by quarter-end PTAX: +29.0 % (2020 Q1), +28.1 % (2015 Q3), +20.8 % (2015 Q1), +16.0 % (2018 Q2).
- Direct loss D_i = θ × FX debt_i × s, with θ = 0.665 (step 4) and, as an upper case, θ = 1. FX debt: `fx_debt_brl` of `data/debt_profile.csv` when the status is ok, ok_no_stated_total or ok_filed_total; otherwise the filed split (fx_loans_short + fx_loans_long). A company without either has D = 0.
- Second round, worst case, iterated to a fixed point. Each company's total loss L_i is capped at its equity.
  - Ownership: the owner loses (stake / 100) × L of the owned company. This assumes the owner does not consolidate it, so it is an upper bound.
  - Supplier: the supplier loses its trade receivables × min(1, L_customer / equity_customer) (DebtRank-style distress). The worst case is that all its receivables are from that customer. A supplier with several customers in the graph uses the largest distress, so its loss never exceeds its receivables.
  - Related party: the same as supplier, in both directions.
- Result: the second-round loss (sum of L minus sum of D) as a % of the direct loss, for each shock and each θ, with the share of each link type.

If step 3 fails, the README says that the firm-level data add nothing beyond the sector average, and the product is the audited exposure data set. (Corrected after RE2, because the data contradict this sentence: the README says that the signed layer adds nothing beyond the baselines on the level target.)

## Re-evaluations

### RE1 (steps 1-2), 2026-11-25

**Verdict, word for word** (fresh reviewer agent; it got the code, the data and the tracker, not the author's conclusions):

> ## Verdicts
> - **Step 1: PASS WITH FIXES.** Two wording fixes are needed.
> - **Step 2: FAIL.** One blocker: the hedge and translation split of OCI is wrong for large FX firms. The financial result (3.06) and the OCI total (4.02) are correct.
>
> The tests pass (16/16, full suite 96). I edited no repository file; my scratch scripts are in the session scratchpad.
>
> ## Step 1 findings
> - **should-fix, README.md:128-130.** The README states 0.54 (standard error 0.05), 0.29–0.39, −0.11 to +0.11 and 6–7 % as findings. No code or output in the repo reproduces them (I grepped). The only warning is the lead-in on line 126.
>   - "Clearly identified" overstates it: `docs/network_panel.md:20` gives an out-of-sample skill interval of −12 % to +40 %, and the pass-through is 0.46 in large shocks but 0.76 in calm quarters.
>   - Fix: add "(panel rerun, not yet reproduced here)" to each bullet and drop "clearly".
> - **note, README.md:3.** The opening still sells the ranking that line 129 says has no rank information. Add a pointer to that finding.
>
> ## Step 2 findings
> - **BLOCKER, filed_panel.py:72-77 with 87-98.** Quarters are computed as differences by account code (CD_CONTA), but companies renumber their 4.02.x lines between filings.
>   - Among same-code year-to-date pairs, 33 % change label and 9.4 % change class.
>   - CSN 2020 Q2: the Q2 line "Ajustes de conversão" (513,453) minus the Q1 line "hedge" (−5,390,043) becomes a spurious **translation of +R$5.90 bn**. The real hedge line (−6.66 bn) has no Q1 twin, so it is dropped.
>   - Braskem 2020 Q4: the DFP hedge line at 4.02.10 (471,728) minus the Q3 translation line at 4.02.10 (4,668,466) becomes a "hedge" of −R$4.20 bn. The real translation (2,658,042 − 4,668,466 = −2.01 bn) is lost.
>   - Same problem at Vale, Gerdau and Embraer. In 2015-16 and 2020-22, 190 (translation) and 198 (hedge) of 2,559 firm-quarters differ from a class-sum method by more than 5 % and R$1 M.
>   - Fix: classify and apply the top-most rule inside each year-to-date filing, then difference the class sums. A class missing from an existing previous filing counts as 0. Add a test with renumbered codes.
> - **should-fix, tax lines (classify).** A tax line counts as hedge or translation only when its label names it. Braskem's Q3 ITR labels it "IR … hedge", but its DFP says only "Imposto de renda". So the parts swing between net and gross of tax. Fix: give tax lines their own class.
> - **should-fix, hyperinflation lines are counted as translation.** 16 IAS 29 labels (about 130 rows) follow the Argentine peso, not PTAX. Move them to other.
> - **should-fix, restatements.** In Q2/Q3, 3.3 % of 3.06 flows and 6.6 % of 4.02 flows differ by more than 1 % from the filed 3-month row. Example: Embraer 2020 Q2 is −499.9 M against −261.5 M filed (the Q1 re-presentation). Fix: add a `restated_q` flag so the tests can drop or check these quarters.
> - **should-fix, tracker evidence.** "The 4 quarters add up to the annual value" is true by construction, since Q4 = DFP minus the 9-month year to date. Report agreement with the filed 3-month rows instead (96.7 % for 3.06, 93.4 % for 4.02, within 1 %).
> - **should-fix, non-December fiscal years.** 16 firms are absent or have March quarters only: Raízen, São Martinho, Jalles, Biosev, Tereos, Cerradinho, BrasilAgro. Sugar exporters are the most FX-exposed group. Fix: derive the fiscal quarter from DT_INI_EXERC.
> - **should-fix, universe.**
>   - 17 foreign issuers (cd_cvm ≥ 80000, no sector) are kept, among them Inter & Co (a bank), GP Investments, Telefónica S.A. and JBS N.V. REAG Capital is kept as a holding.
>   - `filed_panel.py:110` checks no labels, so CELGPAR's 3.06 is income tax.
>   - Fix: drop cd_cvm ≥ 80000 and add label checks for 3.06, 3.11 and 4.02.
>   - Sanepar has 0 rows.
> - **should-fix, FX loans.** `fx_loans_*` is 0 in 70 % of rows and never empty. The split is optional, so 0 does not mean no FX debt. Only about 100 firms per event quarter have a nonzero split.
> - **should-fix, lags.** The panel has no lagged stocks, and 71 rows follow a gap. Tests must merge on quarter−1, not use shift(). Stocks are the latest filed version, not point-in-time.
> - **note, filed_panel.py:120.** Duplicate year-to-date rows (cd_cvm 21601, 2016) are resolved silently by `first`.
>
> ## Kill rules: fix before step 3
> - **Event quarters.** "|PTAX(q)/PTAX(q−1) − 1| > 10 %, using the last SGS-1 value of each quarter, 2015Q1–2024Q4." That gives 9 quarters: 2015Q1, 2015Q3, 2018Q2, 2020Q1, 2021Q2, 2022Q1, 2022Q2, 2024Q2, 2024Q4. With a log change it is 10 quarters, and with depreciation only it is 7. The predictor is signed by the shock.
> - **Target.** "(fin_result_q + oci_translation_q + oci_hedge_q) / equity at q−1". Also state whether the hedge and translation parts are gross of tax. A rank of raw reais only ranks firm size.
> - **Baselines.**
>   - Shipped rule: debt × shock × 0.66, where debt is debt_short + debt_long at q−1 from the panel. The 2024 debt notes would be look-ahead.
>   - Sector mean: the mean of the target per CVM sector over earlier event quarters, times the signed shock.
> - **Test.** Spearman correlation per quarter. Gain = predictor minus the better of the 2 baselines. Mean gain ≥ 0.15 and a one-sample t over 9 gains ≥ 2. Firms are all panel firms with a lagged stock and an outcome, at least 50 per quarter, with foreign issuers dropped.
> - **Step 4.**
>   - Skill = 1 − MSE(model) / MSE(firm mean) on fin_result_q / total_assets at q−1.
>   - Fit with an expanding window up to q−1.
>   - The exposure is fx_loans at q−1, firms with a nonzero split only.
>   - Standard errors clustered by quarter.

**What changed because of it**

| Finding | Change |
|---|---|
| Blocker: renumbered 4.02.x codes | Lines are classified inside each filing (`oci_items`), then class sums are differenced (`quarter_flows`). A class absent from a filing counts as 0. Test with renumbered codes. CSN 2020 Q2 translation is now +R$0.13 bn (was +R$5.90 bn); Braskem 2020 Q4 translation is now -R$2.01 bn. |
| Tax lines | New class `tax` and column `oci_tax_q`. "Líquido de impostos" (net of tax) does not make a line a tax line. A tax line under a counted hedge or translation line stays inside that line. |
| Hyperinflation | IAS 29 lines are class `other`. |
| Restatements | New column `restated_q`; the step 3 and step 4 rules drop flagged rows. |
| Tracker evidence | Replaced by the agreement with the filed 3-month rows. |
| Non-December fiscal years | The fiscal quarter comes from the year-to-date length; the previous filing is matched on the fiscal year start. Test with an April-to-March year. 8 sugar and agriculture companies now have all 4 fiscal quarters. |
| Universe | Foreign issuers (cd_cvm 80000 and above) are dropped. 3.06, 3.11 and 4.02 need their expected label. Companies that never file consolidated statements use their individual statements (Sanepar and 317 others). REAG Capital stays: it is a holding by its CVM sector, and no rule in the code can tell it apart; noted here. |
| FX loans | Documented in the module; the step 4 rule uses firms with a nonzero split only. |
| Lags | New `<stock>_lag` columns, merged on the previous calendar quarter (empty after a gap). Stocks stay the latest filed version; noted in the module. |
| Duplicate rows | Resolved with `fetch_cvm._single`: the value is empty when duplicates disagree. |
| Step 1 wording | "Panel rerun, not yet reproduced here" on each number; "clearly" removed; a warning in the README opening. |
| Kill rules | Rewritten with the proposed definitions, before any run. |

### Check of the RE1 fixes, 2026-11-25

4 independent checkers (raw recompute, edge cases, labels, fitness for the step 3 test) tried to break the fixed panel. They found the financial result correct: 107 rows recomputed by hand from the raw filings, and an independent rebuild of all 27,822 rows. Their findings, and what changed:

| Severity | Finding | Change |
|---|---|---|
| blocker (3 checkers) | A filing with only the 4.02 total got translation = hedge = 0; differencing it against a detailed filing invented class flows (Natura &Co 2020 Q1: OCI 134 % of equity, counted as 0) | Classes are empty (unknown) when a filing shows only a nonzero total; 0 when the total is 0. Rule drops unknown rows (36 to 76 per event quarter). Test added. |
| blocker | Filings declared in units but in thousands, when the filing before has the same error: equity_lag 1000 times too small (NTS 2020 Q1 target -18.6 instead of -0.019) | `fetch_cvm.unit_fixes` also accepts proof from a later filing's comparative. `data/cvm_quarterly.csv` rebuilt: 276 rows of 52 companies fixed, none in the 100-company universe. Test added. |
| should-fix (2 checkers) | A line that changes class between filings (gross to net of tax, renamed lines) corrupts the class flows (Braskem 2022 Q2 hedge error 18 % of equity) | Fiscal Q2 and Q3 use the filed 3-month values, classified inside 1 filing. Translation moved into profit on a disposal is class other (Vale 2021 Q2 and 2024 Q4 now match). |
| should-fix | The net-of-tax rule left fragments that matched the tax rule | The whole net-of-tax clause is removed before the tax test. Tests added. |
| should-fix | Missed labels: FX on debt under hedge accounting (São Martinho), misspellings of "cambial", "diferenças de câmbio" | Added to the rules. Tests added. |
| should-fix | Equity close to 0 gives targets up to -1,816 | Equity floor in the rule; sector baseline is a median. Largest absolute target is now 3.9. |
| should-fix | `restated_q` dropped correct rows, and fiscal Q1 and Q4 were never checked | `restated_q` is now only information (the filed value is used). New `suspect_q` for Q4 placeholders and jumps of total assets by 100 times or more. Fiscal Q4 class flows still cannot be checked (stated in the module). |
| note | Financial holdings in a non-financial sector (BNDESPAR, REAG, YBYRA) | Removed by a short list in the module. |
| note | Gross and net of tax hedge lines are mixed; hedge includes interest-rate and commodity hedges | Stated in the module. No change: the effect is a scale of at most 1/0.66 on the hedge part. |
| note | Listed holding and listed subsidiary both in the panel (Suzano Holding and Suzano); small look-ahead from latest-version stocks; ITRs with a 3-month column only get fiscal Q1; companies that file consolidated statements lose their individual-only quarters | Stated in the module or here. No change. |
| note | Iochpe 2015 Q3 files its translation under a financial-instrument label | The panel follows the filed label. No change. |

## Step 3 result, 2026-11-25

Pre-registered rule: **failed** (2 wins of 9, mean gain -0.27, t = -3.0).

| Quarter | s | Firms | Shipped | Pass-through | Signed | Sector median | Firm 4-quarter mean |
|---|---|---|---|---|---|---|---|
| 2015 Q1 | +0.208 | 331 | 0.671 | 0.151 | 0.257 | 0.426 | 0.794 |
| 2015 Q3 | +0.281 | 326 | 0.621 | 0.204 | 0.356 | 0.384 | 0.817 |
| 2018 Q2 | +0.160 | 325 | 0.656 | 0.148 | 0.281 | 0.367 | 0.758 |
| 2020 Q1 | +0.290 | 357 | 0.543 | 0.064 | 0.243 | 0.337 | 0.565 |
| 2021 Q2 | -0.122 | 427 | -0.427 | 0.063 | 0.139 | -0.061 | 0.336 |
| 2022 Q1 | -0.151 | 440 | -0.581 | -0.014 | 0.135 | -0.035 | 0.506 |
| 2022 Q2 | +0.106 | 436 | 0.700 | 0.079 | 0.202 | 0.290 | 0.607 |
| 2024 Q2 | +0.113 | 470 | 0.694 | 0.077 | 0.209 | 0.262 | 0.733 |
| 2024 Q4 | +0.137 | 434 | 0.654 | -0.006 | 0.162 | 0.275 | 0.767 |

(Spearman correlation with the target. Pooled pass-through θ: 0.60 to 0.85.)

**What the result says, and what it does not say.** The target is the level of the effect. That level is mostly each firm's normal interest cost, not its response to the dollar:
- The firm's own 4-quarter mean, which has no FX information, scores 0.34 to 0.82.
- The shipped rule scores +0.54 to +0.70 when the dollar rises and -0.43 to -0.58 when it falls. Its sign follows the shock, so it ranks debt level, not the FX response.

So this test mostly measures leverage and the normal interest level. (Corrected after RE2: it does show that the firm slopes carry information on the FX part of comprehensive income, which they predict with a rank correlation of 0.56 to 0.79 in all 9 quarters; that part is too small to move the rank of the total.) The result stands as pre-registered: the signed layer adds nothing beyond the baselines on the level target. It does not show that firm-level data add nothing beyond the sector: the firm's own mean beats the sector median in 9 of 9 quarters, and the shipped rule (firm leverage) beats it in 7 of 9. The author chose the level target (a recorded decision before RE1), and RE1 proposed the same target. Whether to pre-register a new test on the response (the target minus the firm's own normal level) is the owner's decision; nothing about it was run.

## Step 4 result, 2026-11-25

Pre-registered kill rule: **not killed** (skill 22.4 % ≥ 10 %; 12 of 12 wins ≥ 9; the interval contains neither 0 nor 1).

| Quarter | Firms | s | θ (fit before q) | Skill |
|---|---|---|---|---|
| 2022 Q1 | 115 | -0.151 | 0.625 | 0.238 |
| 2022 Q2 | 119 | +0.106 | 0.627 | 0.467 |
| 2022 Q3 | 121 | +0.032 | 0.629 | 0.038 |
| 2022 Q4 | 122 | -0.035 | 0.628 | 0.020 |
| 2023 Q1 | 125 | -0.026 | 0.630 | 0.086 |
| 2023 Q2 | 127 | -0.051 | 0.637 | 0.261 |
| 2023 Q3 | 131 | +0.039 | 0.637 | 0.229 |
| 2023 Q4 | 129 | -0.033 | 0.645 | 0.014 |
| 2024 Q1 | 132 | +0.032 | 0.647 | 0.065 |
| 2024 Q2 | 128 | +0.113 | 0.640 | 0.260 |
| 2024 Q3 | 127 | -0.020 | 0.645 | 0.164 |
| 2024 Q4 | 123 | +0.137 | 0.648 | 0.438 |

Reading (corrected after RE2): for a firm with a filed foreign-currency split, the financial result moves with the mark-to-market of its FX loans in the same quarter. The size depends on the method and the shock: θ = 0.67 winsorized; 0.89 without winsorizing (interval 0.75 to 1.03, which contains 1); 0.58 in quarters with a move above 10 %, 0.86 for 5 to 10 %, 0.77 below 5 % (exploratory). Why θ is below 1 was not tested. The gain is concentrated: 5 firms (airlines, a shopping-mall operator and Suzano) give all of the reduction in squared error, and Suzano is counted twice (holding and operating company). Scored against the outcome without clipping, the skill is 8.5 % with 8 wins (exploratory; 2 extreme rows drive it). It covers only firms that file the split (about 120 to 130 per quarter).

### RE2 (steps 3-4), 2026-11-25

3 fresh reviewers, each with a different focus. Each got the code, the data and the tracker, with the instruction to treat the author's interpretation as a claim to test. **Verdicts, word for word:**

**Reviewer 1 (focus: step 3)** (step 3 final: True; step 4 final: False)

> **Step 3: FINAL, failed.** I re-ran it without writing to the repository and got the same numbers as data/event_test.csv to machine precision (largest difference 0.0): 2 wins of 9, mean gain -0.273, t -3.00, at least 325 firms in every quarter. All three pass conditions fail by a wide margin.
>
> **Step 4: NOT FINAL here.** I did not review it because this run focused on step 3. The step-4 reviewer has to decide it.
>
> **Order of commits (checked):** kill rule cb839ef/f786193 → step-3 method ce40cf6 (03:32:55) → code e681d8d (03:34:08) → result ab54bb4 (03:34:56). ab54bb4 does not change any step-3 rule text. data/ is gitignored, so the run time cannot be proven from git. The output file's mtime (03:34) matches the order.
>
> **1. Code against the method**
> - **note: target not winsorized.** The method says training variables are winsorized, but `sector_medians` and `firm_means` use the raw target. With the target winsorized I get the same verdict, and every sector score is unchanged to 3 decimals.
> - **note: added rules that never apply.** `spearman` returns 0 for a constant predictor or fewer than 3 rows, which the method does not state. It never happens here.
> - **note: no end date for event quarters.** `event_quarters` has no upper bound at 2024 Q4. The macro file ends at 2024 Q4, so it finds the same 9 quarters.
> - **note: filled zeros have no effect.** Debt and the FX split are filled with 0, but no event row has missing debt.
> - Everything else matches: the shipped sign, θ with quarter fixed effects, β_i through the origin with at least 8 quarters, the sector fallback, average ranks for ties, and the 50-firm floor.
>
> **2. Bug or real failure?** I found no bug. The signs are coherent (θ is 0.60 to 0.85 and positive). The panel has no duplicate keys, no missing `suspect_q`, and no missing sector.
>
> **3. The author's claim about the level target: mostly supported.**
> - The financial result drives the rank of the target. The Spearman of fin with the target is 0.81 to 0.93; the OCI FX part's is 0.23 to 0.42.
> - Leverage (debt/equity) against the target is -0.43 to -0.70, negative in all 9 quarters. Since shipped = -sign(s) × that correlation, the sign flip follows from the algebra. Its size is smaller when the dollar falls (0.43, 0.58) than when it rises (mean about 0.64), which is a small FX trace on top of leverage.
> - The firm's earlier level explains much of the target: the rank R² of its own 4-quarter mean is 0.11 to 0.67. Its average fin/equity in calm quarters (|s| < 5 %) scores 0.41 to 0.68 and beats the signed predictor in 9 of 9 quarters.
> - **should-fix: "cannot tell" goes too far.** The β·s part predicts the OCI FX part at 0.56 to 0.79 (94 to 176 firms) in all 9 quarters, whichever way the dollar moved.
> - The pass-through part predicts fin among firms that file the split at 0.29 to 0.56 when the dollar rises, but at -0.05 and -0.19 when it falls.
> - Exploratory, cannot change the verdict: on response targets (the target minus the firm's 4-quarter mean, or minus its calm-quarter mean), the signed predictor wins 6 of 9 (mean gain -0.001, t -0.03) and 5 of 9 (-0.024, t -0.65). A new response test is therefore no likely pass.
> - **note: built-in ceiling on the score.** The signed prediction is exactly 0 for 51 to 58 % of firms (pass-through is 0 for 71 to 78 %). This large block of ties limits its Spearman. It is part of the pre-registered design, not a bug.
>
> **4. Consequences**
> - **should-fix: the pre-registered consequence is contradicted by the data.** The fail clause says "firm-level data add nothing beyond the sector average", but the sector median lost to the shipped rule (firm leverage) in 7 of 9 quarters and to the firm mean in 9 of 9. The README should say instead that the signed predictor did not beat the baselines on the level target.
> - **should-fix: README is stale.** README.md:131 still says "Next: test…".
> - **note: step 1 conflicts with these numbers.** Step 1 reported a shipped rank correlation of -0.11 to +0.11 on annual data, but here its absolute value is 0.43 to 0.70 every quarter. The owner should reconcile the two.
>
> Scratch scripts: /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re2/a1.py, a2.py, a3.py

**Reviewer 2 (focus: step 4)** (step 3 final: True; step 4 final: True)

> **Step 3: FINAL, failed.** I re-ran it with no file writes and it matches `data/event_test.csv` exactly (max diff 0). The verdict is 2 wins of 9, mean gain -0.273, t = -3.00. The rule needs 7 wins, a gain of 0.15 and t = 2, so it misses by a wide margin.
>
> **Step 4: FINAL, survived, read the way the code reads the rule.** The re-run matches `data/pass_through.csv` exactly: skill 0.224, 12 of 12 quarters won, θ 0.665 with a clustered interval of 0.588 to 0.742 and a bootstrap interval of 0.505 to 0.804. The 9 tests pass. The order in git holds: the kill rule went in at cb839ef, the method at ab54bb4, the code at b3b2376, the result at b098b9d. The commits are 38 to 50 s apart, so git cannot show that nothing was run before the method was written down. When ab54bb4 was written, step 3 had already reported a pooled θ of 0.60 to 0.85.
>
> ## Deviations from the step-4 method
> - **should-fix, `interval()`.** The code winsorizes the full-sample fit and its bootstrap. The method's interval bullet does not say to. The general rule ("winsor limits from the training quarters") supports the code. Read the other way, **the unwinsorized θ is 0.891 with an interval of 0.748 to 1.033, which contains 1, so criterion 3 would kill the step.** The owner should confirm the reading and write it into the tracker.
> - **note.** Each bootstrap draw reuses the full-sample winsor limits; they are not re-estimated. The cluster correction is G/(G-1) only. The demeaning matches an exact dummy-variable regression to 1e-15. The firm means, the 4-quarter minimum, the pooled skill, the per-quarter wins and the clipping of test y all follow the method.
>
> ## Leakage and artefacts (all exploratory)
> - No leakage found. Training uses rows strictly before q, there are no duplicate firm-quarters, and the existing test covers this.
> - **Placebos are clean.** Over 20 random permutations of the shock, skill averages -0.008 (max 0.011), wins reach at most 8, and θ falls between -0.10 and 0.19. Using next quarter's shock gives θ = -0.18, last quarter's gives -0.12, and the FX-loan level without the shock gives 0.02.
> - The skill comes from the current exposure term, not from a drift correction: x(q) alone gives 0.220, drift alone -0.009.
> - **Standard errors.** Clustering by quarter (56 clusters) gives 0.039. Clustering by firm gives 0.082 and two-way clustering 0.085, which still exclude 0 and 1. A wild cluster bootstrap gives p = 0.001 against both 0 and 1.
> - **Influence.**
>   - Dropping one quarter at a time keeps θ between 0.653 and 0.693.
>   - Dropping the 5, then 10, most exposed firms gives skill 0.157 and 0.133, with 10 and 9 wins, and θ of 0.571 and 0.514. Both still pass, but with little margin.
>   - Dropping the 5 firms with the most leverage gives 0.165 and 9 wins.
> - **should-fix, concentration.** The 5 firms with the largest gains (airlines, 21008, Suzano) account for 102 % of the reduction in squared error. Firms 9067 and 13986 are the same economic firm (correlation 1.000) and are counted twice. Most of their test rows sit at the clip limits.
> - **note, clipped test y.** Scored against raw y, the skill is 0.085 with 8 wins. Two outlier rows drive that number (11312 2024 Q2 with y = 0.598, and 20990), which suggests a data problem rather than a model failure. The method does specify clipping test rows.
>
> ## Author's interpretation
> - **should-fix.** "About 2/3 pass-through" depends on winsorization: unwinsorized θ is 0.89, and without the quarters where the dollar moved more than 10 % it is 0.80. The tracker should report the range and the concentration in a few firms.
>
> Scratch scripts: /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re2/

**Reviewer 3 (focus: statistics and claims)** (step 3 final: True; step 4 final: True)

> **Step 3: FINAL, failed.** My own rebuild from the pre-registered text, using scipy's Spearman with average ranks for ties, matches `data/event_test.csv` to within 5e-16. It gives 2 wins of 9, a mean gain of -0.273 and t = -3.00 (df 8, p = 0.017). The fail does not depend on the win rule: against the sector median alone, the signed predictor has a mean gain of -0.029 and wins 2 of 9.
> **Step 4: FINAL, not killed.** My rebuild uses dummy-variable OLS, not the code's alternating demeaning. It gives θ = 0.6651 on 7,002 rows and 327 firms, with a quarter-clustered SE of 0.0393 (interval 0.588 to 0.742). Every out-of-sample number matches: skill 0.2240, 12 of 12 wins. Firm bootstrap: 0.505 to 0.804 with seed 0, 0.503 to 0.815 with seed 7.
> Order of work: each output file's modification time is later than the commit of its code and method: event_test.csv at 03:34:11 against e681d8d at 03:34:08, pass_through.csv at 03:36:10 against b3b2376 at 03:35:46. Git cannot show whether an earlier run happened.
>
> **Findings**
> - **should-fix (step 4 claim).** "The estimate is stable from fit to fit (0.625 to 0.648)" overstates it. Expanding windows share most of their rows, so stability across them is expected. Exploratory, by shock size: θ = 0.58 for |s| > 10 %, 0.86 for 5 to 10 %, 0.77 for 5 % or less. The stress use case is the large-shock group.
> - **should-fix (step 4 claim).** "(the rest is hedged, capitalized or in other lines)" is a causal reading that was never tested. A noisy split recorded as the latest filed version could also pull θ down.
> - **note (step 4, exploratory, cannot change the verdict).** The pre-registered method clips the outcome being scored. Without that clipping, skill is 8.5 % with 8 of 12 wins, below both thresholds; 2 rows with y above 0.5 of assets drive this. Dropping the 39 clipped rows gives 16.6 %. The model is closer than the baseline in only 44.5 % of rows. Firm-clustered SE is 0.082 (0.50 to 0.83), twice the quarter-clustered SE, but it still excludes 0 and 1.
> - **note (step 3 claim, broadly supported).** Exploratory checks agree that the target mostly reflects the firm's usual level. Spearman(target, financial result) is 0.81 to 0.93. The spread of the target in event quarters is only 0.94 to 1.42 times its spread in nearby calm quarters. The firm's own mean scores 0.34 to 0.82. Half the firms (51 to 58 %) tie at 0 on the signed predictor, which weakens it under Spearman.
> - **should-fix (pre-registered consequence).** "The firm-level data add nothing beyond the sector average" would be false: the firm mean beats the sector median in 9 of 9 quarters and the shipped rule in 7 of 9. The accurate wording is "the signed layer adds nothing beyond the sector median on the level target." README:129-130 (the shipped rule at -0.11 to +0.11, the signed layer at 0.29 to 0.39) is now contradicted.
>
> **Next step.** Fix the wording above, and use θ from step 4 only for firms that file the split, quoting it by shock size. Then pre-register a new test, **3b**. I did not compute it.
> - **Response:** R = target(q) − N. N is the mean target of the firm's 4 most recent quarters before q that have |s| ≤ 10 %, all within q-8 to q-1. A firm with fewer than 4 such quarters is not scored.
> - **Fixed parts:** the same 9 quarters, the same firm rule, and the predictors (a) to (c) taken from the code at e681d8d. The shipped rule stays as it is. The sector baseline is the median of R/s over earlier event quarters, times s(q).
> - **Pass rule (the same as step 3):** each quarter has at least 50 firms, the signed predictor beats both baselines in at least 7 of 9 quarters, its mean gain is at least 0.15, and t is at least 2.
> - **Its status:** the result is recorded separately and does not overturn step 3. The author has already seen these data, so it is not blind.
>
> Scratch scripts are in /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re2/.

**What changed because of it**

| Finding | Change |
|---|---|
| Step 3 verdict | Final, failed. Step 5 cancelled. |
| "Firm-level data add nothing beyond the sector" is false | The step 3 consequence and the README say that the signed layer adds nothing beyond the baselines on the level target. |
| "Cannot tell" goes too far | Corrected: the firm slopes predict the FX part of comprehensive income (0.56 to 0.79), but it is too small to move the total. |
| Step 4 interval reading: the rule does not say whether the final θ is winsorized | Not changed after the result. Survived under the code's reading (winsorized, as in every fit of the method); killed under the other reading (θ 0.89, interval contains 1). Both are stated; the owner decides. |
| "About 2/3", "stable", "the rest is hedged" overstate | Replaced by the range by method and shock size, the concentration in 5 firms and the raw-outcome skill. |
| README is stale and step 1 numbers are contradicted | README section rewritten with the repository's own results. |
| Code notes (target not winsorized in the sector and firm means; no end date for event quarters; constant predictor scores 0) | No change: the verdict is the same either way (reviewer 1 checked it), and the code stays as it was run. |
| Step 3b (response target) proposed by reviewer 3 | Not run. Exploratory checks by reviewer 1 give 6 of 9 wins and a mean gain of about 0, so it would very likely fail, and it would not be blind. The owner decides. |

## Step 6 result, 2026-11-25 (corrected after RE3)

A bound, not a test. 100 companies, 67 exposures (39 supplier, 18 related party in both directions, 10 ownership).

**The first run was wrong.** It reported "at most about 15 %". RE3 found 2 bugs in the code, against the registered method: a company with negative equity got distress 0 instead of 1 (so Braskem and Gol passed on nothing), and supplier and related-party losses were added, so a company could lose more than its receivables. Both are fixed, with tests. A 2nd FX-debt rule is added after RE3: the registered rule gives a company with no FX-debt data (CSN, Neoenergia, Localiza) a direct loss of 0, which is not a worst case, so the table also shows the rule "unknown FX debt = total debt".

| Shock (quarter) | s | θ | Second / direct (registered rule) | Second / direct (unknown = total debt) | Related party (R$ bn, registered) |
|---|---|---|---|---|---|
| 2020 Q1 | +29.0 % | 0.665 | 33.7 % | 38.2 % | 23.6 |
| 2020 Q1 | +29.0 % | 1.0 | 25.3 % | 30.1 % | 24.2 |
| 2015 Q3 | +28.1 % | 0.665 | 34.4 % | 38.7 % | 23.6 |
| 2015 Q3 | +28.1 % | 1.0 | 26.0 % | 30.8 % | 24.1 |
| 2015 Q1 | +20.8 % | 0.665 | 42.8 % | 45.1 % | 23.3 |
| 2015 Q1 | +20.8 % | 1.0 | 32.0 % | 36.9 % | 23.7 |
| 2018 Q2 | +16.0 % | 0.665 | 52.6 % | 52.4 % | 23.1 |
| 2018 Q2 | +16.0 % | 1.0 | 38.4 % | 41.8 % | 23.4 |

(Direct loss after the cap at equity; `data/contagion_bound.csv` also has the ratio over the direct loss before the cap.)

Reading:
- About R$ 23 bn of the second round comes from 1 related-party link: Petrobras's receivables (R$ 22.1 bn) against Braskem, whose equity was already negative before any shock. The worst case gives Braskem full distress at every shock size, so this part does not grow with the shock, and the ratio falls as the shock grows.
- If companies that were insolvent before the shock pass on nothing (the first run, with the receivables pool fixed), the bound is about 14 %. Without the Copel-Klabin supplier link, whose evidence is a general sentence about concessions, it is about 9 % (RE3, exploratory).
- So the worst-case second round is somewhere between about 14 % and 53 % of the direct loss, and 2 or 3 links decide where. Each worst case assumes that all of a company's receivables are owed by its most distressed linked counterparty; real receivables are spread, so the real figure is smaller.
- Limits: the links are from 2021 and the balances from 2024; Metalúrgica Gerdau and Randon consolidate subsidiaries (Gerdau, Frasle) whose loss is also counted directly; only the 67 known exposures are used.

### RE3 (steps 5-6), 2026-11-25

2 fresh reviewers, each with a different focus, with the instruction to treat the author's interpretation as a claim to test. **Verdicts, word for word:**

**Reviewer 1 (focus: step 6 code)** (step 5 ok: True; step 6 ok: False)

> **Step 5: PASS.** It was correctly cancelled. It was conditional on step 3, and step 3 failed (`data/event_test.csv`: 2 of 9 wins).
>
> **Step 6: FAIL, on the claim.** The re-run matches `data/contagion_bound.csv` exactly (max diff 0) and the 4 tests pass. The commit order holds: method b9815d7 at 03:46:35, code e8795f9 at 03:47:40, CSV written 03:47:43, result 3b1f9e4 at 03:48:24. The README's "at most about 15 %" is not an upper bound.
>
> **Findings** (scripts in /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re3/)
>
> - **BLOCKER: negative-equity firms never transmit distress.** Line 57 caps their loss at 0. Line 61's `.where(loss>0, 0.0)` then overrides `fillna(1.0)`, so Braskem (equity −4.278 bn, matches raw DFP 2.03; FX debt 65.1 bn) has distress 0. Petrobras' 22.08 bn of receivables (raw 1.01.03) therefore lose nothing through Braskem. Gol's direct loss (4.2 bn) is also dropped.
>   - Counting a negative-equity firm as fully distressed, which is the code's own `fillna(1.0)` intent, gives 57.5 % at 2020 Q1 θ 0.665 (code's summing) or 33.7 % (one max over all links). At 2018 Q2 it is 95.7 % or 52.6 %.
>   - The method text does not define distress for equity ≤ 0.
> - **BLOCKER: missing FX debt understates the bound.** The method's rule "no data → D = 0" applies to CSN (status no_amounts, split 0, debt 56.9 bn), Neoenergia and Localiza.
>   - Exploratory: CSN alone at FX = total debt gives 27.1 %.
>   - The rule can be followed and still give no upper bound.
> - **should-fix: supplier and related-party losses are summed separately** (lines 65-69). The method says a firm uses the largest distress, so its loss never exceeds its receivables. 5 firms have both kinds of link. As run, one shared max gives 14.2 % instead of 14.7 %. With Braskem treated as distressed, Petrobras would lose 44.2 bn against 22.1 bn of receivables.
> - **should-fix: undeclared change of the ratio base.** The method says sum L − sum D. The code subtracts D capped at equity. Uncapped D is 116.6 bn, not 97.1 bn, so the literal formula is −4.4 %. Second round over uncapped D is 12.3 %.
> - **should-fix: the link-type shares do not add up.** They sum to 0.316 bn more than the second round, because Braskem's added 0.30 bn is capped away.
> - **Matches the method:**
>   - link directions (src owns dst; src supplies dst);
>   - stake = weight/100;
>   - the 4 shocks;
>   - the FX-debt rule (audited 0 overrides the split: Axia 16.8 bn, Energisa 7.5 bn).
>   - Convergence takes 23 iterations; a tolerance of 1e-6 changes the result by about 1e-9 bn. A loop that hits its limit gives no warning.
> - **should-fix: the author's reading is partly wrong.**
>   - Petrobras' 3.6 bn comes through **Copel** (distress 0.163). Braskem, Cemig and Gerdau give 0, 0.032 and 0.033.
>   - Copel's 4.19 bn comes from Klabin alone; Sanepar's distress is 0.
>   - Klabin's distress (0.76: FX debt 34.07 bn against equity 8.637 bn, both checked against raw) drives about 9.2 of the 14.3 bn.
>   - Exploratory: dropping the Copel→Klabin edge gives 8.7 %. That edge's evidence is a general sentence about concessions.
>   - The stable ~14.7 % across shock sizes partly results from zeroing Braskem and Gol.
> - **note:**
>   - Raw checks pass for Copel (1.01.03 5.507 bn, of which 1.544 bn are not trade), JSL (1.815 and 1.770 bn) and Minerva (2.03 87.2 M).
>   - The links are from 2021, the balances from 2024.
>   - Metalúrgica Gerdau's and Randon's direct losses double-count subsidiaries they consolidate (Gerdau, Frasle).
>   - No test covers equity ≤ 0, a firm with both link types, or the ratio.

**Reviewer 2 (focus: the line and the public claims)** (step 5 ok: True; step 6 ok: False)

> **Step 5 (cancellation): PASS.** **Step 6: PASS WITH FIXES.** The computation reproduces, but the public claim "at most about 15 %" has to change before it is accurate.
>
> ## Step 5
> - The pre-registered row (cb839ef) says "If step 3 passes: …". `data/event_test.csv` reproduces step 3 failing: 2 of 9 wins, mean gain -0.273. So the cancellation follows the rule.
> - **note:** the pre-registered consequence ("firm-level data add nothing beyond the sector") was reworded after the result. The change is disclosed in the tracker. The new wording matches the CSV: the signed predictor beats the sector median in only 2 of 9 quarters.
> - **should-fix:** the rest of that consequence, "the product is the audited exposure data set", is only partly carried out. The README still opens by selling the ranked engine.
>
> ## Public numbers (reproduced in scratch `re3/b4.py`)
> - Every step 3, 4 and 6 number in the README reproduces: θ 0.665 (interval 0.588 to 0.742), unwinsorized 0.891 (0.748 to 1.033), skill 22.4 % with 12 wins, unclipped skill 8.5 % with 8 wins, θ 0.58 in large moves, the 6 % OCI range 0.56 to 0.79, and the step 6 ratios.
> - **note:** README "own recent mean predicts it best" is untrue in 2022 Q2, where the shipped rule scores 0.700 against 0.607.
> - **note:** the range 0.56 to 0.79 holds only for firms with a fitted slope (94 to 176 firms). Over all firms it is 0.38 to 0.62.
> - **should-fix:** "θ is 0.58…" and the unwinsorized figures are exploratory, but the README does not label them so.
> - **should-fix, hides fragility:** "parts with evidence" includes step 4, but the README never says that the other reading of the pre-registered rule kills step 4 (interval contains 1). I also computed (exploratory) that dropping the 5 top firms (Gol, Suzano counted twice, and others) gives out-of-sample skill of **-0.7 %**.
> - **note:** the opening line "tests … found that this ranking follows leverage" describes a total-debt proxy. The engine's own ranking was never scored against filed outcomes. Exploratory: the engine's loss correlates 0.71 with gross debt/equity, so the statement is plausible, but it was not tested.
> - **should-fix:** `docs/network_panel.md` still calls its numbers "provisional" with no pointer to the results that now contradict them:
>   - the -0.11 to +0.11 correlation, where step 3 measured 0.43 to 0.70 in absolute value;
>   - the pass-through of 0.54, against 0.665;
>   - the 6 to 7 % second round, against 14.7 %;
>   - the claim that "the network does not matter".
>
> ## Step 6
> - The method (b9815d7) was committed before the code (e8795f9) and before the output (mtime 03:47:43). The CSV reproduces exactly.
> - **should-fix, contagion_bound.py:57.** `.fillna(1.0).where(loss > 0, 0.0)` sets the distress of every non-positive-equity firm to 0, so the `fillna(1.0)` has no effect.
>   - Braskem (R$ 65.1 bn of FX debt) and Gol (R$ 21.8 bn) pass on no distress, and their R$ 19.5 bn of direct loss leaves the denominator (θ 0.665, 2020 Q1).
>   - Exploratory: with those firms at distress 1 and one receivables pool per firm, the bound is **25 % to 53 %**, and it now changes with the shock size.
>   - So "at most about 15 %" is not a worst case. The tracker line "Petrobras via Braskem, Cemig and Gerdau" is also wrong: Braskem's distress is 0, and Copel (0.163) drives the R$ 3.6 bn.
> - **note:** supplier and related-party losses are added together, which breaks the method's "never exceeds its receivables": R$ 12.97 bn against 12.58 bn. The type shares sum to R$ 14.62 bn against a second round of R$ 14.30 bn. The bound also covers only the 67 known exposures.
>
> ## Decisions open for the owner
> 1. **How to read the step 4 rule.** The winsorized reading survives and the raw reading is killed. Given the raw interval, the 8.5 % raw skill and the -0.7 % skill without 5 firms, the evidence supports at most "fragile, a few firms".
> 2. **Step 3b (response target).** RE2's exploratory run gave 6 of 9 wins with a mean gain of about 0, and the test would not be blind. Little to gain.
> 3. **Step 6 treatment of insolvent firms.** Decide distress 0 or 1, then restate the bound. Fixed only to the method's own worst case, it moves to about 25 to 53 %.
> 4. **Product framing.** The pre-registered consequence points to the exposure data set.
> 5. **Annotate or retire the panel numbers** in `docs/network_panel.md`.
>
> Tests: 128 passed. Scratch scripts: /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re3/b1.py through b5.py.

**What changed because of it**

| Finding | Change |
|---|---|
| Blocker: negative-equity companies pass on no distress | Fixed: a company with no equity left and a loss is fully distressed. Test added. The bound moves from "about 15 %" to 25 % to 53 %. |
| Blocker: no FX-debt data gives a direct loss of 0 | A 2nd rule ("unknown = total debt") is reported beside the registered rule. |
| Supplier and related-party losses added | Fixed: 1 receivables pool per company. Test added. |
| Ratio base not as written | Both are now in the CSV: over the direct loss after the cap (used in the text) and before it. |
| Type shares do not add up | Fixed: scaled to the second round after the cap. Test added. |
| No warning when the loop does not converge | Fixed: it raises an error. |
| Author's reading wrong (Petrobras via Braskem; Copel via Klabin and Sanepar) | Rewritten: the corrected run has Petrobras via Braskem (related party, R$ 23 bn); the first run had it via Copel. |
| README hides the step 4 fragility; exploratory numbers not labelled; "own recent mean predicts best" untrue in 2022 Q2; OCI range only for firms with a slope; the opening claims more than was tested | README section rewritten. |
| `docs/network_panel.md` numbers contradicted | A note at the top points to the tested results. |
| Product framing; insolvent-company rule; step 4 reading; step 3b | Open decisions for the owner. Not changed. |

## Owner decisions, 2026-11-25

After the merge of PR #8, the owner asked for suggestions and approved them as written here:

1. **Step 4: the final interval is winsorized.** Step 4 is "survived, fragile, reading chosen after the result". Reason: the method winsorizes every other fit. The numbers that would kill it stay in the README: raw θ 0.89 with an interval that contains 1, raw skill 8.5 %, and skill without the top 5 firms -0.7 %.
2. **Step 6: companies that were insolvent before the shock pass on full distress** in the headline bound (25 % to 53 %). The 14 % figure is shown beside it, and it is not a bound. The Petrobras-Braskem link is named.
3. **Step 3b is not run.** Exploratory checks gave 6 of 9 wins with a mean gain of about 0, and the test would not be blind.
4. **Product framing:** the README leads with the audited debt-exposure data set, then the dollar pass-through, then the contagion bound. The ranked engine comes last, as a leverage screen.

The improvement line is closed. `/advisor` can be run by the owner on this file at any time.

## Step 7: hedge gap for credit analysts (owner decision, 2026-11-30)

The owner found the conclusion of steps 1-6 irrelevant ("the ranking follows leverage" is the obvious answer) and chose a question for a credit analyst: **does each company's filed financial result move with the dollar the way its debt note says it should?** A company that loses more than its stated unhedged FX debt implies has **hidden FX exposure** (incomplete swaps, or FX debt that the note does not show). A company that loses less has an **offset** (for example dollar cash or receivables).

**Method, fixed before the first run** (`src/evaluation/hedge_gap.py`)
- Companies: the universe companies with a usable debt profile (status ok, ok_no_stated_total or ok_filed_total in `data/debt_profile.csv`).
- Stated exposure e_i = `fx_debt_brl` (unswapped foreign-currency debt in the 2024 debt note) / total assets at 2024 Q4. A company with 0 has e_i = 0.
- Observed: y_iq = (fin_result_q + oci_hedge_q) / total_assets_lag, so that FX on debt designated as a hedge (which goes to other comprehensive income) also counts. Rows with `suspect_q` true or an unknown hedge class are left out.
- Common moves (the interest rate cycle) are removed: z_iq = y_iq - the median of y over all panel rows of quarter q that meet the same rule.
- Accounting benchmark: unhedged FX debt revalues fully, so the expected part is -e_i × s_q. The gap residual is r_iq = z_iq + e_i × s_q.
- Hedge gap g_i: the least-squares slope of r_iq on s_q, with an intercept, and a heteroskedasticity-robust (HC1) standard error.
- Classes, fitted on 2019 Q1 to 2024 Q4, for a company with at least 12 quarters in that window: **hidden exposure** when g_i ≤ -0.05 and t ≤ -2 (an extra loss of at least 0.5 % of assets for a 10 % dollar rise); **offset** when g_i ≥ +0.05 and t ≥ +2; else **consistent with the note**.
- Report for each company: e_i, g_i, its standard error and t, the class, the number of quarters, and the extra loss in R$ for a 10 % dollar rise (g_i × total assets at 2024 Q4 × 0.10).

**Validation, fixed before the first run.** The class list is useful only if the gap persists out of sample.
- Fit g_i on 2019 Q1 to 2022 Q4; test on 2023 Q1 to 2024 Q4.
- Shrink each g_i toward 0 by its reliability before the test: g_i × τ² / (τ² + se_i²), with τ² = max(0, variance of the g_i - mean of se_i²) over the companies (empirical Bayes).
- Prediction for a test row: the quarter median + (-e_i × s_q) for "note only", and the same + shrunk g_i × s_q for "note + gap". Both use the same quarter median, so the comparison isolates the company-specific FX part.
- **Pass** only if all are true: (1) the pooled out-of-sample skill of "note + gap" over "note only" (1 - SSE ratio) is at least 10 %; (2) it is positive in both test quarters with a dollar move above 10 % (2024 Q2 and 2024 Q4); (3) at least 50 companies are scored.
- If the validation fails, the class list is reported as description of 2019-2024 only, with no claim that it predicts.
- Limit: the stated exposure is a 2024 snapshot; earlier quarters are judged against it.

## Step 7 result, 2026-11-30

**Validation, as registered: failed.** Pooled skill -1.0 % (rule: at least 10 %); 2024 Q2 -7.2 %, 2024 Q4 +50.8 % (rule: both positive); 74 companies scored. So the classes below describe 2019-2024 only, with no claim that they predict.

A first run included Hidrovias do Brasil, which is in the debt profile but outside the 100-company universe, against the method. It was fixed before this record (test added); the verdict did not change.

| Test quarter | Companies | s | Skill of note + gap over note only |
|---|---|---|---|
| 2023 Q1 | 73 | -2.6 % | +0.5 % |
| 2023 Q2 | 73 | -5.1 % | +13.1 % |
| 2023 Q3 | 74 | +3.9 % | +17.3 % |
| 2023 Q4 | 72 | -3.3 % | +2.2 % |
| 2024 Q1 | 74 | +3.2 % | +16.9 % |
| 2024 Q2 | 73 | +11.3 % | -7.2 % |
| 2024 Q3 | 72 | -2.0 % | -0.1 % |
| 2024 Q4 | 70 | +13.7 % | +50.8 % |

**Why it failed.** 2 rows hold most of the pooled squared error: Oi 2024 Q2 (financial result +R$ 15.6 bn, 60 % of its assets) and Americanas 2024 Q3 (about 60 % of its assets). Both are debt-restructuring gains in judicial recovery, booked in the financial result. They are real filed values, not data errors, and not FX effects. The method had no rule for them.

**Exploratory (chosen after the result; it cannot change the verdict).**
- Without the 6 companies with negative equity at some point in 2019-2024 (Braskem, Eternit, Taurus, Oi, Minerva, Americanas): skill +33.5 %, 8 of 8 test quarters won, 2024 Q2 +55 %, 2024 Q4 +54 %, 69 companies.
- Without only Oi and Americanas: skill +30.4 %, 8 of 8.

**Classes (2019 Q1 to 2024 Q4, description only).** Extra loss for a 10 % dollar rise, beyond the debt note, in R$ million (a negative value is a smaller loss than the note implies):

| Class | Companies |
|---|---|
| Hidden exposure | Petrobras (40,576), Suzano (3,978), Usiminas (463), SLC Agrícola (440), Cemig (369) |
| Offset | JBS (-7,975), Vale (-5,574), Embraer (-1,576), BRF (-813), Klabin (-717), Iochpe-Maxion (-373), WEG (-348), MRV (-209), Hypera (-148), Marcopolo (-106), Copasa (-104), Mahle Metal Leve (-64) |

Possible reasons, not tested: leases in dollars are not in the debt note (Petrobras); derivatives on export revenue go through the financial result (SLC Agrícola); intercompany loans to foreign subsidiaries put FX in the parent's result and the offset in translation (Petrobras, JBS); dollar cash and receivables (Embraer, WEG).

### RE4 (step 7), 2026-11-30

3 fresh reviewers, each with a different focus, with the instruction to treat the author's interpretation as a claim to test. **Verdicts, word for word:**

**Reviewer 1 (focus: code against the method)** (blockers: 0)

> **Verdict: the code follows the registered method, and the registered FAIL holds and reproduces** (pooled skill -1.03 %, 2024 Q2 -7.2 %, 2024 Q4 +50.8 %, 74 firms). There are no blockers. The author's diagnosis is right in substance but imprecise, and 2 data defects weaken the class list. Outputs are byte-identical on re-run, and all 11 tests pass.
>
> **Checked and matching the method:** commit order (method 98dd3c5 and ef386c5, then code a240dc2, then result e088b05); rows rule (suspect_q and NaN hedge dropped); quarter median over all panel rows (375-559 per quarter, non-universe firms included); benchmark sign -e·s; HC1 slope with intercept (matches the matrix formula); classes; shrinkage (τ²=0.00935, ddof choice immaterial); train/test split; event quarters (|s|>10 % picks exactly 2024 Q2 and Q4); 50-firm floor; 83 universe firms.
>
> **should-fix: the diagnosis wording.** The two rows hold 88.5 % of the note-only SSE, but only Oi decides the result:
> - Oi 2024 Q2 adds +0.0338 to SSE(both), against a net total of +0.0086.
> - Americanas 2024 Q3 adds only +0.0009; it mostly inflates the denominator.
> - Dropping Oi's row alone gives 5.4 % (still a fail) and moves 2024 Q2 to +41 %. Dropping both rows gives 27.2 %.
> - Fix: say that Oi alone flips the sign and the event quarter, and that both rows are needed to clear 10 %.
>
> **Raw filings confirm the two values.** ITR 2024 consolidated, 3-month figures:
> - Oi: 3.06 = +15.645 bn, of which 3.06.01 financial income is 17.707 bn.
> - Americanas: 3.06 = +14.159 bn, of which 3.06.01 is 15.249 bn.
> - Restructuring as the cause fits net income (15.06 bn and 10.28 bn), but the CSVs cannot show the notes.
> - Americanas also has R$ 1.349 bn of "hedge" OCI in that quarter, on a line labelled "Hedge de fluxo de caixa de controladas", while s was -2 %. That is not an FX hedge effect.
>
> **should-fix: Oi's stated exposure is an extraction defect.** In debt_profile Oi has fx_debt_brl=0 with fx_check=fx_lines_missing, while its filed FX loans are R$ 10.85 bn (55 % of 2024 assets). Its train gap of -0.256 therefore mostly measures debt the note missed, not a hedge gap. The status=ok rule lets in all 6 universe firms flagged fx_lines_missing: ELET3, RAPT4, OIBR3, FRAS3, SBSP3, SHUL4. Fix: record this, and in any new registered step exclude these firms or use the filed split.
>
> **should-fix: class labels can mislead a credit analyst.** 3 of the 5 "hidden exposure" firms have e=0:
> - Cemig filed FX loans of R$ 5.8-7.8 bn in 2018-2022 and R$ 0 at 2024 Q4. The debt was repaid, so this is the 2024-snapshot limit, not hidden exposure.
> - Usiminas' 2024 note was extracted only as a rate table (FIXED R$ 2.73 bn, CDI R$ 4.04 bn), so its currency is unknown.
> - SLC files no FX split.
> - Fix: flag e=0 and snapshot-change firms in the class table.
>
> **note: two unregistered implementation choices, both immaterial.**
> - Training gaps need at least 12 quarters (this drops PTBL3, MILS3, PGMN3).
> - Firms with no training gap (14443) are not scored.
> - Scoring all 78 firms with shrunk=0 gives -1.06 %, the same verdict.
> - The extra row filters (4 rows with no financial result, 69 with no lagged assets) are needed to compute y.
>
> **note: the exploratory numbers reproduce, and they are correctly labelled.**
> - The 6 negative-equity firms are confirmed from the panel. Removing them gives +33.5 % with 69 firms, 8 of 8 quarters won, 2024 Q2 +55 % and Q4 +54 %. The +33.5 % needs them removed from the median too; keeping them in the median gives 33.6 %.
> - Removing Oi and Americanas as whole firms gives +30.4 %, 8 of 8.
> - The filter was chosen after the result, and 4 of the 6 firms play no part in the failure. It cannot change the verdict.
>
> **note: the registration was self-certified within 4 minutes.** The order is correct. The Hidrovias fix (c9a81eb) came after the result, but it applies the registered universe rule and leaves the verdict unchanged.
>
> **note: test gaps.** No test covers the suspect or NaN-hedge exclusion, the all-panel median, or the training filter.
>
> Scratch scripts: /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re4/check1.py and /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re4/check2.py

**Reviewer 2 (focus: the named companies, against the raw filings)** (blockers: 2)

> **Verdict: the registered result stands. The validation failed, and that reproduces (11 tests pass, classes match `data/hedge_gap.csv`). But 7 of the 9 named classes come from the method or the data, not from credit findings. Only Suzano and BRF describe something real, and neither is hidden.** All re-runs below are exploratory and change no registered verdict.
>
> **Blocker 1: Usiminas is a data error.** The extractor read the rate table (DFP 2024 p.76, "Pré-fixada 2.727.120") as FIXED. The currency table on p.75 says "Dólar norte-americano 2.727.120". With e = 0.068, the gap is -0.048: consistent with the note. Fix: cross-check the indexer against the currency table.
>
> **Blocker 2: the benchmark assumes a BRL functional currency, and the observed side counts hedge OCI but not translation.**
> - **Petrobras.** The debt note covers finance debt only (R$ 143 bn; `sum_over_filed` 0.38, yet status ok). R$ 230 bn of leases are left out, and the parent owes about R$ 441 bn to subsidiaries whose currency is the dollar (individual R$ 585 bn vs consolidated). Its own table (p.202) shows R$ 706 bn of dollar liabilities, US$ 65.9 bn of them designated as hedges of future exports. So the R$ 40.6 bn is the right size for the gross pre-tax accounting hit, but it is not an economic loss. In 2024 (dollar +27.9 %), P&L FX -60.9 bn, hedge OCI -69.3 bn, translation +81.8 bn and tax +44 bn net to about -R$ 4 bn of equity. Adding translation and OCI tax gives a gap of -0.008: consistent.
> - **JBS, Vale, Embraer.** The dollar debt sits in units whose currency is the dollar, and Embraer reports in dollars. JBS's own net exposure is +R$ 6.3 bn, long the dollar. Measured with the filed foreign-currency debt quarter by quarter, JBS is consistent (g = -0.045).
> - Fix: measure exposure in each unit's own currency (the companies' sensitivity tables give it), or add translation.
>
> **Should-fix**
> - **SLC Agrícola:** the -0.255 comes entirely from cash-flow hedges on sales (selling dollars forward) in OCI. The financial-result slope is 0.000. This is a hedge of a long-dollar business, not hidden debt. The author's reason ("through the financial result") is wrong.
> - **Cemig:** e = 0 only because the Eurobond was repaid in December 2024. With the filed foreign-currency debt per quarter (e 0.03 to 0.17), g = +0.049: consistent. Fix: use exposure that varies over time.
> - **Suzano:** real accounting exposure. There is no hedge accounting, so revenue collars and forwards (US$ 7.4 bn notional, fair value -R$ 4.7 bn) and the swaps that turn debt into dollars (82 % to 90 % of debt in dollars) all go through the financial result. It is disclosed, and it offsets dollar revenue. The R$ 4.0 bn is plausible, and it is cash at settlement.
> - **BRF:** the offset is real and disclosed: dollar cash of 4.3 bn and receivables of 6.2 bn against 9.7 bn of loans leave a net R$ 0.2 bn. Net-investment hedge losses are counted without the translation they offset (small).
> - **Usable rule:** 12 profiles marked usable have `sum_over_filed` below 0.8 or above 1.25. Flag them.
>
> **Credit conclusions**
> - Petrobras: no hidden risk. Watch the leases (R$ 230 bn) as debt.
> - Suzano: the financial result swings with the dollar because of its revenue hedges; check liquidity at settlement.
> - Usiminas and Cemig: consistent with their notes.
> - SLC: hedged.
> - JBS, Vale, Embraer: the dollar debt is serviced by dollar cash flows; this is not an offset.
> - BRF: genuinely offset.
>
> Scripts are in /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re4/.

**Reviewer 3 (focus: a blind 2025 test)** (blockers: 2)

> **Verdict: a blind 2025 test is feasible and worth running, but not with the code as it stands. Two blockers. The author's exploratory +33.5 % is fragile, so a 2025 pass would support a narrow claim.** The registered verdict (fail, skill -1.0 %) reproduces exactly. The method text (00:29) was committed before the code (00:31) and before the result (00:32).
>
> **B1 (blocker): with no large dollar move, the test fails automatically.** In `validate`, `event_skill_positive` requires `len(events) > 0`. I checked this: with no quarter above 10 %, the verdict is a fail whatever the skill. Fix: if no test quarter moves more than 10 %, criterion (2) becomes "skill > 0 in the quarter with the largest |s|".
>
> **B2 (blocker): rebuilding the data would change the 2019-2024 training rows.** `unit_fixes` uses the 2024 comparatives inside the 2025 ITR. In `filed_panel._scopes`, a company that first files consolidated statements in 2025 would lose its earlier individual-statement rows. Fix:
> - Set `ITR_YEARS = range(2011, 2026)` and `fetch_macro END = "2025-09-30"`.
> - Write the new build to separate files (`*_2025.csv`).
> - Assert that rows up to 2024 match the committed files (md5 of filed_panel ecd4393a…, of macro b3bcda0b…). Take only the 2025 rows from the new build.
> - Keep `universe.csv`, `debt_profile.csv` and the 2024 Q4 balance date unchanged.
>
> **S1 (should-fix): the negative-equity exclusion depends on its exact wording.** The author's rule, "equity ≤ 0 in any quarter of 2019-2024", drops AMER3, BEEF3, BRKM5, ETER3, OIBR3 and TASA4, and gives +33.6 %. A close variant, "equity ≤ 0 at 2024 Q4" (drops only BRKM5 and OIBR3), gives +4.4 %, a fail. Fix: register the author's rule word for word, with the 6 names listed, and propose no new variant. It uses only data from before 2025, so it is ex-ante for the 2025 test. Report the full population as a secondary result with no verdict. State in the claim that distressed companies, the ones credit analysts care most about, are out of scope.
>
> **S2 (should-fix): the exploratory skill comes from a few companies.** Petrobras, JBS and SLC give 64 % of the gain. Without the top 5 contributors the skill is +8.9 %. Fix: also report the skill without the top 3 contributors (a secondary result).
>
> **S3 (should-fix): power, exploratory, from a bootstrap of the 2019-2024 fit.**
>
> | \|s\| per quarter | P(pass), gaps persist fully | P(pass), half persist |
> |---|---|---|
> | 2 % | 0 | 0 |
> | 5 % | 0.97 | 0.04 |
>
> A gap at half strength gives about 0 skill. The local data stop at 2024 Q4 (PTAX 6.1923), so the 2025 PTAX moves are unknown to me.
>
> **Proposed rule for the 2025 test:**
> - Freeze the predictions first: fit the shrunk g_i on 2019 Q1-2024 Q4 and commit them, with e_i and the exclusion list, before any download.
> - Then fetch PTAX only. If the root mean square of s over 2025 Q1-Q3 is below 5 %, add later quarters in order (2025 Q4 from DFP 2025, then 2026 Q1-Q3 from ITR 2026) until it reaches 5 %. If it is still below at 2026 Q3, report "inconclusive". This uses no company outcome, so it is not tuning.
> - Then download the ITR files, record their sha256, and run once.
> - Pass: pooled skill ≥ 10 %, criterion (2) as fixed in B1, at least 50 companies scored.
>
> **N1 (note): is a 2025 pass meaningful?** Partly. The 2025 results are unseen, and the 2025 debt note is ex-ante (in the 2023-24 test it was not). But the exclusion rule was chosen after seeing 2023-24, from at least 2 variants. A pass would confirm one fixed rule for companies with positive equity, driven by a few companies. It would not confirm the class list.
>
> Scratch scripts: /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re4/a.py, /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re4/power.py, /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re4/conc.py

**What changed because of it**

| Finding | Change |
|---|---|
| The failed validation reproduces; Oi's row alone flips the sign and 2024 Q2, both rows are needed to clear 10 % | Recorded. The "Why it failed" paragraph above is read with this precision. |
| 7 of 9 named classes are artefacts: Usiminas (extraction read the rate table, its R$ 2.7 bn is dollar debt), Petrobras, JBS, Vale, Embraer (dollar debt in units with a dollar functional currency; translation was not counted), SLC (hedges of export sales), Cemig (Eurobond repaid in December 2024, so the 2024 snapshot shows 0) | **The class list is withdrawn as a credit finding.** The step 7 method measures accounting structure, not hedge failure. With translation and its tax, Petrobras is consistent with its note (2024 equity effect about -R$ 4 bn). |
| Only Suzano and BRF are real: Suzano's revenue collars and forwards (US$ 7.4 bn notional, no hedge accounting) go through its financial result, which matters for liquidity at settlement; BRF has a real offset from dollar cash and receivables | Kept as the 2 company notes of step 7. |
| Petrobras: R$ 230 bn of leases sit outside the debt note | Recorded as a credit note: the leases should be treated as debt. |
| Data defects: Usiminas currency; 6 companies with `fx_check = fx_lines_missing` (Axia/Eletrobras, Randon, Oi, Frasle, Sabesp, Schulz) and 12 profiles with `sum_over_filed` outside 0.8 to 1.25 pass the "usable" status | Recorded. Not fixed here; proposed as separate work. |
| The exploratory +33 % depends on the exact exclusion wording (+4.4 % with "negative equity at 2024 Q4") and on 3 companies (64 % of the gain) | Recorded. It comes from persistent accounting structure, so it is not evidence of a hedge gap. |
| Blind 2025 test design (freeze predictions, fetch PTAX first, power rule, keep 2019-2024 rows unchanged) | Not run: a test of this method would confirm accounting structure, not hedges. Kept here for a redesigned method. |

## Step 8: stated FX sensitivity, 2026-11-30

The owner chose to measure the hedge gap against each company's own stated FX sensitivity, reported as 2 numbers (financial result and equity; see `CONTEXT.md`), and approved a pilot, then a full run with the cap raised to US$ 30.

- **Extraction** (`python -m src.extraction.pipeline --tasks fx_sensitivity`): 100 companies, US$ 3.94 with the pilot. 74 had sensitivity pages, 46 gave at least 1 row (259 rows), 25 had no sensitivity pages, 1 failed.
- **Review** (6 independent checkers read the full tables of the 46): the first pass was right for only 22 of 46 (sub-lines instead of totals, wrong columns, missing scenario size or unit). Each company now has 1 reviewed figure: the net effect of a stated dollar rise, its size against the 31/12/2024 rate, unit, sign, quote and confidence. Code found 44 of 46 quotes in the source pages (Gerdau and Metalúrgica Gerdau: lines joined with "|").
- **Usable for a test:** 25 companies with a net figure (dollar or all currencies), high or medium confidence, and a verified quote. 10 more have partial tables (for example only derivatives), 8 give no dollar-rise scenario, 3 are low confidence.
- Only a few companies state an effect on equity, so the equity half of the hedge gap is thin.

**Step 8 test rule, fixed before any 2025 data was fetched** (`src/evaluation/stated_sensitivity_test.py`)
- Companies: the 24 in `src/evaluation/stated_sensitivity_frozen.json`: the 25 usable companies minus CSN, excluded before any outcome because its reviewer found its scale doubtful (the amounts look like dollar notionals without the exchange rate). Suzano's figure is computed from 2 tables, and its derivative part is uncertain; it stays.
- Frozen per company: the stated effect on the financial result per 1 % dollar rise, k_i = stated effect / stated rise (linear and symmetric: a fall gives the opposite sign); total assets at 2024 Q4; the normal financial result = the mean quarterly financial result of 2024.
- Realized: the 2025 financial result (DRE 3.06, consolidated, or individual for a company that never files consolidated) of each quarter, from the 2025 ITR filings: Q1 = its year to date, Q2 and Q3 = the filed 3-month value. Abnormal result a_iq = realized - normal.
- Prediction: p_iq = k_i × (100 × s_q), where s_q is the quarter-end PTAX move (SGS series 1, last value of the quarter). Both a and p are divided by total assets at 2024 Q4.
- **Power rule, applied to PTAX before any company data:** the test runs only if the root mean square of s over the test quarters is at least 5 %. Test quarters start as 2025 Q1 to Q3; if the rule fails, add 2025 Q4 (from the DFP 2025) and then 2026 Q1 to Q3, in order, until it holds. If it still fails, the result is "inconclusive" and no company data is fetched.
- **Pass** only if both: (1) skill = 1 - Σ(a - p)² / Σa² ≥ 10 % over all company-quarters; (2) the Spearman correlation of p and a over all company-quarters ≥ 0.2. At least 20 companies must be scored.
- Reported without a verdict: the hedge gap per company (realized slope of a on 100 × s, over k_i), and the equity effect for the companies that state one.
- The 2025 filings are downloaded once; their sha256 is recorded; the test runs once.

## Step 8 result, 2026-11-30

**Power rule:** the PTAX moves of 2025 Q1 to Q3 were -7.3 %, -5.0 % and -2.5 % (root mean square 5.29 % ≥ 5 %), so the test ran on these 3 quarters. `itr_cia_aberta_2025.zip` sha256 `478914e836f8d22f36612ce998d6450113b002caad91b1c3a0fe8280f7dccb2c`, downloaded and run once.

**Verdict, as registered: failed.** Skill -1.8 % (rule: at least 10 %); Spearman 0.15 (rule: at least 0.2); 24 companies, 72 company-quarters.

**Corrected after RE5.** The first version of this section said that the SELIC rise caused the failure, and that the 6 largest exposures were realized at 1 to 2 times their stated size, "so these companies understated their FX sensitivity". Both are wrong:
- **1 Oi quarter decides the result:** Oi holds 96 % of the squared error, through a 2025 Q3 financial result of -R$ 30.8 bn (171 % of its 2024 assets) while the dollar fell. Its 2024 baseline also holds a judicial-recovery gain. Removing the common move of each quarter changes the skill only from -1.8 % to -1.7 %. RE4 had warned about distressed companies before the rule was fixed.
- **The 2024 baseline holds the 2024 FX losses** (the dollar rose 6.5 % per quarter on average in 2024). With 3 dollar falls in 2025, a company whose statement is exactly right shows a ratio of 2.15. So the "1 to 2 times" reading is an artefact, and it is withdrawn.
- Exploratory, no verdict: without Oi the skill is +14.2 %; with the baseline also corrected it is -4.7 %. The 2 flaws cancel, so the test could not judge the statements. It is recorded as failed and uninformative.
- Frozen figures found wrong by RE5 (exploratory corrections do not change the verdict): Braskem about 2.8 times too large (gross rows including export-hedge debt and Braskem Idesa); Light's scenario is +34.5 %, not +25 %; Klabin's is +20.5 %, and its stated gain contradicts its 2024 FX line. Usiminas's own table is inconsistent.
- The extraction must not be used without a review: the first pass was right for 22 of 46, and even the reviewed figures held 2 material errors in a sample of 8. An automatic check (stated effect × the 2024 dollar move against the 2024 FX line) would flag Braskem and Klabin.
- Added after the run: `src/evaluation/freeze_stated_sensitivity.py` rebuilds the frozen file (it matches). The power rule was applied by hand before the download (root mean square 5.29 %); it is not in the test code.

### RE5 (steps 7-8), 2026-12-01

3 fresh reviewers, each with a different focus, with the instruction to treat the author's interpretation as a claim to test. **Verdicts, word for word:**

**Reviewer 1 (focus: the blind test)** (blockers: 2)

> **Verdict: the registered fail is real, final, and reproduces exactly. The author's explanation for it is wrong: one Oi quarter decides the result, not SELIC. The "1 to 2 times understated" reading is an artefact.** Exploratory checks below cannot change the verdict.
>
> **Order and implementation (no problems)**
> - Commit order: rule and frozen 24 at 21:46:10, code at 21:47:12, `itr_cia_aberta_2025.zip` file time 21:47:16, result at 21:47:40. The sha256 matches the tracker (478914e8...).
> - The code matches the rule: 3-month rows of the latest version, consolidated scope (all 72 rows), p = k × 100 × s, Spearman on ranks, at least 20 companies. Recomputed from the CSV: skill -0.0176, Spearman 0.151, 24 companies. The 3 tests pass.
> - Hand check against the ITR: Petrobras 10,595 / 5,572 / 1,316; Suzano 7,696 / 4,425 / 1,052; Braskem 717 / -28 / -904; Oi -237 / -353 / -30,757 (R$ mn). All match, and the 3-month values add up to the year-to-date values.
> - The 2024 normal levels and total assets match the 2024 DFP and ITR for Oi, Petrobras, Suzano and Braskem.
>
> **B1 (blocker): the tracker gives the wrong reason for the failure.**
> - Oi makes up 96.1 % of Σa², and its 2025 Q3 alone 94.3 %. That quarter's result is -R$ 30.8 bn while the dollar fell, so it is not an FX effect. Oi's 2024 normal (+R$ 3.0 bn per quarter) includes a 2024 judicial-recovery gain of R$ 15.6 bn.
> - Without Oi (exploratory): skill 14.2 %, Spearman 0.269. Without Oi and Americanas: 74.5 %, 0.291.
> - Removing the common move of each quarter, as in step 7, does not help: -1.3 % (mean) or -1.7 % (median) with all companies, and 74.4 % vs 74.5 % without Oi and Americanas.
> - The average abnormal result is positive in every quarter (+0.76 %, +0.58 %, +0.35 % of assets), so there is no negative SELIC shift in common. The rate rise does show in the small-exposure utilities, but it is second order.
> - Fix: rewrite "Why the test failed" to say that one Oi quarter decides it.
>
> **B2 (blocker): the "realized 1 to 2 times the stated" description is an artefact.**
> - The 2024 normal level contains the losses from the 2024 dollar rise (average quarterly PTAX move +6.5 %). With 3 dollar falls in a row, the slope through the origin picks up that reversal.
> - Two exploratory alternatives:
>   - Normal cleaned of the 2024 FX effect (assumes the statements were right in 2024): Braskem -0.06, Usiminas -0.05, Petrobras 0.79.
>   - Slope within each company (needs no normal level, but has only 3 points): Braskem 0.49, Usiminas 0.96, Petrobras 0.77, Suzano 1.15, Taurus 1.04.
> - Fix: withdraw the claim that companies understated their FX sensitivity.
>
> **Should-fix**
> - S1: the problem was visible before the test. The 2024 normal level of Oi and Americanas carried judicial-recovery gains, and RE4 had already flagged distressed companies. Any future test needs either an exclusion fixed in advance (companies in judicial recovery, or a normal level built from a large 2024 one-off) or a robust statistic, and the normal level must be cleaned of FX.
> - S2: no committed script builds `stated_sensitivity_frozen.json`, so the frozen normal levels and total assets cannot be reproduced. Add the script.
> - S3: the power rule is not in the code (it reads the ITR without checking the RMS). It makes no difference here (RMS 5.29 %). Also, the rule ignores sign: 3 moves in the same direction are confounded with level effects.
>
> **Notes**
> - The rule had no provision for a second run, so "failed" stands. A new blind test is possible: the DFP 2025 and the 2026 ITR are not in data/raw yet, so a new rule can be fixed before they are downloaded.
> - How blind the test was depends on not having read the filings. The 2025 PTAX moves were public.
>
> Scripts: /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re5/scripts/hand.py, /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re5/scripts/expl.py, /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re5/scripts/fxnorm.py, /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re5/scripts/within.py

**Reviewer 2 (focus: the frozen figures against the filings)** (blockers: 1)

> **Verdict: the registered result (failed) stands. No error in the frozen figures could turn it into a pass. But the tracker's main finding, that "the 6 largest understated their FX sensitivity, realized 1-2x stated", is an artifact of how the test sets its normal level, and it must be withdrawn.** The commit order is clean: the rule and frozen file were committed at 21:46:10, the test code at 21:47:12, the ITR 2025 zip has an mtime of 21:47:16 and the CSV of 21:47:17. No 2025 rows appear in any earlier panel. The 7 tests pass.
>
> **Blocker: the normal level includes the 2024 FX loss.** The 2024 PTAX quarterly moves were +3.2%, +11.3%, -2.0% and +13.7% (mean +6.53%), so the 2024 mean financial result carries each company's FX loss. Petrobras's DRE 2024 shows Real x Dólar -48.1 bn plus hedge recycling -16.2 bn, about -16 bn a quarter in its normal level. Its abnormal Q3 is +21.9 bn on a 2.5% fall. With the normal level net of k × 6.53 (exploratory): Petrobras 0.79 (registered 1.94), Suzano 0.67 (1.82), Ultrapar 0.34 (1.49). **Fix:** withdraw the 1-2x claim. The SELIC explanation is secondary.
>
> **Should-fix: Oi alone decides the verdict.** Oi makes up 96% of Σa², through Q3 a = -1.71 × assets (-30.8 bn). Without Oi, skill is 14.2% and Spearman 0.27, a pass. With the normal level also corrected, skill is -4.7% and Spearman -0.07. Both flaws cancel. The test could not judge stated sensitivity. Record it as failed and uninformative. Both runs are exploratory.
>
> **Frozen-figure check (8 companies against the DFP 2024 notes)**
> - **Petrobras: correct.** -50,672 is the net Dólar/real row after the export cash-flow hedge row (+408,073), and it is 20% of the -253,360 exposure at spot. The reviewer's "mixes OCI" caveat is wrong: the hedge row removes the OCI part.
> - **Braskem: wrong, about 2.8x too large.** The figure sums the gross instrument rows. Those rows include export-hedge debt (OCI -3.85 bn in 2024) and debt held by Braskem Idesa, whose functional currency is the US dollar. The company's own management report gives a net exposure of US$ 4.1 bn, about R$ 254 mn per 1%, against the frozen 705. The realized 2024 line, about -11.5 bn, does not fit 705 × 27.9 = -19.7 bn.
> - **Light: wrong scenario size.** The effects run from 6.1923 to 8.33, a rise of 34.5%, not 25%. k = -28.1 mn per 1%, not -38.8 (38% too large).
> - **Klabin: wrong scenario size, and the company's figure is doubtful.** B = 5.97 × 1.25 = 7.46, which is +20.5% against spot, so k = 53.3, not 43.65. Its 2024 DRE also shows a net FX loss of -293 mn, while the stated figure predicts a gain of 1.2 bn. Treat it as unreliable.
> - **Taurus:** the move is +24.4%, not 25%. Small.
> - **Usiminas:** the right row (consolidated, profit). But the company's own table is inconsistent: 12.7 mn per 1% at the 5% scenario against 20.3 at 25%. Mark it as ambiguous.
> - **Ultrapar:** a 3.72% scenario, but the effect implies 4.64%. Small.
> - **Suzano:** acceptable. The derivative column is incremental, read the same way as the commodity row. The options are non-linear.
>
> Applying all four corrections (Klabin, Light, Taurus, Braskem; exploratory): skill -1.8%, Spearman 0.145. The verdict does not change.
>
> **Should-fix: a review step is required.** The first pass was right for 22 of 46. In my sample of 8, the reviewed figures still hold 2 material errors (Braskem, Light), 1 understatement of 22% (Klabin) and 1 company table that contradicts itself (Usiminas). Do not use the extraction without review. Add an automatic check: k × the 2024 PTAX move against the 2024 DRE FX line. It flags Braskem and Klabin. Also enforce the rule "size against 31/12/2024" in validate.py.
>
> Scripts: /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re5/explore.py, /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re5/oi.py

**Reviewer 3 (focus: value for a credit analyst and the claims)** (blockers: 1)

> **Verdict: the registered FAIL holds. It reproduces at skill -1.8 %, Spearman 0.15, 24 firms, and 148 tests pass. The order is clean: rule and frozen predictions 21:46:10, test code 21:47:12, zip downloaded 21:47:16 (sha matches), result 21:47:40. But the tracker's explanation of the failure is wrong, and its one positive claim is a mechanical artefact.**
>
> **Blocker 1: "realized 1 to 2 times the stated one … these companies understated their FX sensitivity".** This comes from the baseline. "Normal" is the 2024 mean, and in 2024 the PTAX rose on average +6.53 % per quarter (+3.2, +11.3, -2.0, +13.7). So the 2024 mean already holds the FX loss. Take a company whose stated k is exactly right. With the 2025 moves (-7.27, -4.97, -2.54) and a slope through the origin, its ratio is 1 + 6.53·Σ|x|/Σx² = **2.15**. So Petrobras at 1.94 and Suzano at 1.82 fit an accurate or overstated statement. *Exploratory:* once the 2024 FX part is removed from the baseline, the ratios fall to 0.79, 0.67, -0.06, -0.05, 0.34 and 0.62. With an intercept they are 0.77, 1.15, 0.49, 0.96, 6.19 and 1.04 (3 points each). There is a second problem. The reviewer's own note says Petrobras' figure includes the export cash-flow hedge, which goes to OCI. So it should overstate the effect on the financial result, not understate it. "The 6 largest stated exposures" is also not true. By |k| the largest 7 include Oi, Klabin and Light, and all 3 have the opposite sign. By k/assets the top 6 include Oi and Light, while Ultrapar ranks low. **Fix:** delete the sentence and the "same sign" grouping, or state the 2.15 artefact beside them.
>
> **Should-fix: the "Why the test failed" paragraph is wrong.** Oi holds 96 % of Σa² and 97 % of SSE. Its 2025 Q3 financial result is -R$ 30.8 bn, which is 171 % of its 2024 assets. Removing each quarter's median, as the SELIC story suggests, moves the skill only from -1.8 % to -1.7 %. *Exploratory:* without Oi and Americanas the skill is +74.6 % with Spearman 0.29. With the baseline also corrected it is -86 %. Neither number can change the verdict. RE4's S1 had warned about these 2 firms before the rule was frozen. **Fix:** say that Oi decides the result, and that the 2024 baseline is the design flaw.
>
> **Should-fix: the README is stale.** It stops at step 6 and does not mention steps 7 or 8.
>
> **Note:** the power rule (RMS ≥ 5 %) is not in the code. `main()` reads the ITR whether the rule holds or not. It held, at 5.29 %.
>
> **(2) Value to a credit analyst: not decision-useful as it stands.** Of the 46 reviewed companies, 4 are high confidence and 14 low. 17 have an inferred unit, 4 state an effect on equity, and the reviewers are agents. It becomes useful as a 1-page sheet per company, built from 3 independent sources. *Exploratory*, comparing stated k per 10 % with the note's unswapped FX debt × 10 % for 34 firms: 8 agree within 0.5 to 2×, 5 have opposite signs (Klabin +436 mn vs -3,407 mn, Embraer, Leve…), and 11 show 0 in the note against a nonzero stated effect (Oi, Usiminas, Ultrapar…). **Fix:** for each company, show the stated effect on profit and on equity, its scope and confidence, the unswapped FX debt, the filed split, the 2024 realized financial-result, hedge-OCI and translation lines, and a disagreement flag. The flag tells the analyst where to read the note.
>
> **(3) Proposed README text:** "This project offers audited, quote-backed data on the debt exposure and stated FX sensitivity of about 100 B3 non-financial companies, cross-checked against their filed totals and FX split. The disagreements between those sources point the analyst to the notes worth reading. Three registered tests failed: signed FX layer (step 3), note-implied hedge gap (step 7), and stated sensitivity (step 8). The engine's ranking is a leverage screen, not a measured FX response. The dollar pass-through (0.67) and the contagion bound are fragile, with their limits stated."
>
> **(4) Stop the predictive line.** A new blind window does exist: 2025 Q4 and 2026 Q1 to Q3. But a fixed test (exclude named distressed firms, baseline net of k·s̄) would mostly test 3 firms: Petrobras, Suzano and Braskem. Spend the effort on the per-company sheet and the disagreement flags.
>
> Scripts: /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re5/x1.py, /tmp/claude-0/-home-user/5b8bca33-e002-5f72-9136-8e92e0ffce78/scratchpad/re5/x2.py

**What changed because of it**

| Finding | Change |
|---|---|
| The cause of the step 8 failure is 1 Oi quarter, not SELIC | "Step 8 result" corrected. |
| The "1 to 2 times, understated" reading is an artefact of the 2024 baseline | Withdrawn. |
| Braskem, Light, Klabin and Usiminas frozen figures | Recorded; the verdict does not change; the frozen file stays as run. |
| No script rebuilt the frozen file | `src/evaluation/freeze_stated_sensitivity.py` added; it matches. |
| The power rule is not in the code | Recorded. |
| README stops at step 6, and its framing should say what the project offers | README updated with steps 7-8, using the reviewer's proposed wording. |
| Stop the predictive line; build a per-company sheet with disagreement flags instead | Open decision for the owner. |

