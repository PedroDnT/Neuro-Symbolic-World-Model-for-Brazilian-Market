# FIDC contagion: does a shared originator predict delinquency?

Started 2026-12-10 by owner decision. A short project, separate from the frozen FX line.

## Question

Brazilian credit-receivables funds (FIDCs) report every month the receivables they hold, how much is overdue, and their largest originators (cedentes). Many funds buy from the same originator. When the funds that share an originator with fund i start to show more overdue receivables, does fund i follow in the next months, above what its own history predicts?

## Rule, fixed 2026-12-10 before any outcome was computed

Only the column names of the CVM files were read before this section was committed.

**Data.** CVM monthly FIDC report (informe mensal), public zips, 2021-01 to 2026-10 (the 2026-11 file is partial and is not used). Tabs I (assets, originators), V and VI (aging, with and without risk retention by the originator). One row per fund (`CNPJ_FUNDO_CLASSE`) and month (`DT_COMPTC`). The start is 2021-01 because CVM changed the delinquency field in 2020-11.

**Delinquency.** d(i, m) = overdue / (overdue + not yet due), where overdue = `TAB_V_B_VL_DIRCRED_INAD` + `TAB_VI_B_VL_DIRCRED_INAD` and not yet due = `TAB_V_A_VL_DIRCRED_PRAZO` + `TAB_VI_A_VL_DIRCRED_PRAZO`. Blank fields are missing, not 0. If all 4 fields are blank or the denominator is 0, d is missing. Implementation note: tabs V and VI split one book (with and against without risk retention), so a fund that reports one tab leaves the other blank. The code treats a blank V side or VI side as 0 when it sums the two, which is a true zero for that side, not a guess. The "all 4 blank" rule still drops a fund-month with no aging at all.

**Rows.** A fund-month enters if d is known at m and at m − 3, and receivables (the denominator) are at least R$ 10 million at m.

**Availability lag.** A report for month m is filed in month m + 1. A prediction made with data through month m therefore looks at months m + 2 to m + 7.

**Event (target).** max over k = 2..7 of d(i, m + k) − d(i, m) ≥ 0.05 (a rise of 5 percentage points). A row needs d known in at least 3 of those 6 months; otherwise it is dropped.

**Edges.** Fund i is linked to originator c in month m if tab I names c in any slot of block A or B with a share above 0 and at most 100 %. Only 14-digit CNPJ originators are used. 11-digit CPF originators (individuals) are dropped. Funds j and i are neighbours in month m if they share at least 1 originator in month m.

**Model A, own history.** d(m); d(m) − d(m − 3); d(m) − d(m − 6) (missing allowed); log of receivables; share of overdue that is over 90 days; share of not-yet-due that is due within 30 days; share of receivables with risk retention (tab V over tab V + VI); largest originator share; number of named originators; months the fund has reported.

**Model B, network.** Model A plus, over the neighbours j of i in month m: number of neighbours; mean of d(j, m) − d(j, m − 3); max of the same; mean of d(j, m). Missing when the fund has no neighbour.

**Training and test.** Train on rows with m from 2021-04 to 2023-05 (targets end by 2023-12). Test on rows with m from 2024-01 to 2026-03 (targets end by 2026-10). LightGBM with fixed settings, no tuning: 400 trees, learning rate 0.03, 31 leaves, at least 100 rows per leaf, row and column sampling 0.8, seeds 0, 1 and 2 (scores averaged).

**Score.** Gini = 2 × ROC-AUC − 1 on the pooled test rows. Lift = Gini(B) − Gini(A). The 95 % interval comes from 1,000 bootstrap draws of funds (all rows of a drawn fund).

**Pass.** Lift ≥ 0.02 and the lower end of the interval above 0. Otherwise: fail.

**Reported without a verdict.** KS and PR-AUC; lift by test year; lift without the 5 originators with the most funds; lift at thresholds of 3 and 10 points; the event rate.

**Known limits, stated before the result.**
- CVM's files hold the last version of each report. A report that was corrected later can leak information that was not known at the time.
- Tab I names only the largest originators, so the network is partial.
- Funds that share an originator often share an administrator or a strategy too. A lift does not prove contagion through the originator.

## Result (run 2026-12-10, after the rule above was committed)

**Verdict: FAIL.** The neighbours' delinquency adds no lift over the fund's own history.

| | Model A (own history) | Model B (+ network) |
|---|---|---|
| Gini | 0.610 | 0.609 |
| KS | 0.475 | 0.475 |
| PR-AUC | 0.551 | 0.548 |

- Lift = −0.001. Fund-bootstrap 95 % interval: −0.004 to +0.002. The rule needs ≥ 0.02 and a lower end above 0.
- Rows: 26,278 train, 51,827 test (2,949 funds). Event rate: 25.7 % train, 24.9 % test.
- Lift by test year: 2024 −0.000, 2025 −0.002, 2026 −0.000.

**Reported without a verdict.**
- Threshold 3 points: lift +0.001. Threshold 10 points: lift +0.001.
- Without the 5 originators with the most funds (155, 51, 44, 20 and 12 funds in train): lift +0.002. This run rebuilds the whole panel without those originators, so it also moves the Model A features `top_cedente_share` and `n_cedentes`, not only the network. It is a whole-panel robustness check, not a network-only one.

**Exploratory, computed after the result, not pre-registered and not produced by the committed script.** These cuts were run once by hand on the test panel. They support the reading below but no verdict rests on them.
- Coverage: 45 % of test rows name at least 1 CNPJ originator; 21 % have at least 1 neighbour.
- The raw univariate signal exists. The test event rate is 34.5 % in the top third of the neighbours' mean Δ3 d, against 25.2 % in the bottom third, and 28.4 % for rows with a neighbour against 24.0 % without. The fund's own history already holds this information, so Model B gains nothing.

**Reading.** In this data, shared-originator stress is not a leading indicator of a fund's delinquency rise beyond what the fund's own aging already shows. The known limits above (partial network, last-version files) apply. They can hide a small effect. They do not explain a lift that is 0 to 3 decimal places with a tight interval.

Code: `src/fidc/contagion.py` (`python -m src.fidc.contagion`). Output: `data/fidc_result.json` (not committed; it rebuilds from the public CVM zips in about 1 minute).
