# Does a fund's subordination margin improve screening?

**Adding the current margin did not improve capture for any of the three main models.** Over 27 monthly reviews the tabular model caught six fewer event observations, the graph-feature model one fewer and the learned relational model five fewer. The uncertainty intervals include zero. This is an exploratory test on a previously examined time window.

[Download the dashboard](../research/fidc/index.html) · [Reproduction guide](../research/fidc/README.md) · [Original study](FIDC_CONTAGION.md) · [Data guide in SILO](https://github.com/PedroDnT/SILO-BZ/blob/research/fidc-data-guide/docs/reference/research/FIDC_RESEARCH.md)

## What the numbers mean

A Brazilian credit receivables fund (FIDC) reports how much of its portfolio is past due. The target is a rise of at least **five percentage points** in past-due receivables as a share of past-due plus unmatured receivables, compared with reporting month *m*. We look at months *m+2* through *m+7* and require at least three observed months. An event describes deterioration in a portfolio. The fund can remain solvent and compliant. Overlapping windows can count the same episode more than once.

- **AUC** is the probability that a randomly chosen positive observation outranks a randomly chosen negative one, with half credit for ties. **Gini = 2 × AUC − 1**. The original 0.610 Gini corresponds to 0.805 AUC. This measures ordering across all known outcomes, pooled across months.
- **Capture** counts events among the highest scores each month. Each model gets 10% of eligible funds, rounded up, breaking ties by ascending fund identifier. A capture of 233 out of 998 events gives 23.3% recall. Even a better ordering overall can miss more events at that cutoff.
- **Slack** measures protection above a fund's own contractual minimum. If a fund has 24% subordinated capital and its rule requires 20% of net assets, slack is +4 percentage points. This arithmetic example is illustrative. A negative month-end estimate alone cannot establish a legal breach.

## The incremental test

The versioned cohort contains 239 funds selected in March 2021. In the test period, 175 funds supplied 4,349 eligible fund-months. **All 4,349 compete for 446 slots**. The 82 unknown outcomes consume slots when selected and contribute no confirmed hits. Gini uses the 4,267 labeled observations, including 998 events.

The two runs for each model keep the same rows, training dates, settings and links. The baseline excludes the contract feature block while retaining observed capital structure for the main models. The treatment adds current slack, including the matching peer attribute where applicable.

| Model | Gini without → with | Paired Δ Gini, 95% interval | Hits without → with | Paired Δ hits, 95% interval |
| --- | ---: | ---: | ---: | ---: |
| A · own-fund data | 0.4660 → 0.4688 | +0.0028 [−0.0033, +0.0089] | 233 → 227 | −6 [−15, +8] |
| B · A plus graph summaries | 0.4512 → 0.4517 | +0.0005 [−0.0090, +0.0106] | 220 → 219 | −1 [−11, +17] |
| C · learned relational correction | 0.4097 → 0.4063 | −0.0034 [−0.0167, +0.0100] | 205 → 200 | −5 [−19, +13] |
| A10 · compact control | 0.5170 → 0.5172 | +0.0002 [−0.0145, +0.0149] | 243 → 247 | +4 [−9, +18] |

C changed 74 slots, adding 23 events and dropping 28. Intervals use 1,000 paired resamples of whole funds, recomputing queues with fixed scores. Endpoints for hits are rounded. Shared calendar shocks and dependence across linked funds can still affect uncertainty. See [monthly rows](../research/fidc/results/slack/monthly.csv), [all configurations](../research/fidc/results/slack/summary.csv) and [paired comparisons](../research/fidc/results/slack/paired.csv).

### What the regulations add

The [SILO tracker](https://github.com/PedroDnT/SILO-BZ/blob/dd05c90e0b67c676ce03dd21bacc48312a6cbf92/src/store/analytical/46_api_fidc_subordination_tracker.sql) measures observed subordination. The frozen register query found 1,624 regulation filings for 217 cohort funds, with no matching body records. Neuro's [regulation source card](../store/sources/cards/fund/fund_regulation.json) describes possible links. The study used the underlying fund regulations for the terms and the original monthly XMLs for balances.

We reconciled the keys and limits of 497 previous readings. A deterministic sample selected 63 additional documents from previously unseen funds by filing month, without using outcomes. Of these, 37 were accepted. The wider set covers 534 versions for 112 funds. The strict set requires textual fund identification and numeric confirmation on the cited page, leaving 488 versions for 109 funds before timing and balance checks.

- **Timing.** Select the latest regulation filed by the end of *m*. Filing, reference and any identified later effective date must precede *m*. Reject stale references and unresolved amendments. Suspend the measure if a filing by the decision date could apply retroactively. An unreadable replacement leaves slack missing.
- **Units.** With net assets as denominator, subtract a minimum subordinated share from the observed subordinated share. For a maximum senior share, subtract the observed senior share from the maximum. A minimum net-assets-to-senior multiple *k* implies a maximum senior share of *1/k*. Require positive balances and reconcile both classes. Exclude ambiguous, series-only or mezzanine-only protections.
- **Coverage.** Of 821 scoreable training observations with strict slack, 809 had usable outcomes and entered the 5,199-row training set. In testing, 182 applicable versions supplied 908 observations across 70 funds. Of these, 903 had usable outcomes and 209 were events. [Coverage table](../research/fidc/results/slack/coverage.csv) · [Selection and validity code](../research/fidc/engine/covenants.py)

Rebuilding the queue **only within covered funds** gives 104 slots. A10 improved from 30 to 47 hits and from 0.3251 to 0.3947 Gini. Giving A10 observed protection on the same coverage already yielded 39 hits. Against that control the gain of eight has a 95% interval of −3 to +13. Selective coverage, multiple comparisons and reuse of the test period limit this finding. [Compact controls](../research/fidc/results/slack/compact_posthoc.csv)

## How the experiments differ

### 1. Historical archive and original test

The [registered study](FIDC_CONTAGION.md) used the CVM monthly archives for tables I, V and VI. Its comparison was A versus B with a required Gini gain of at least 0.020 and a positive lower bound. It failed. B minus A was −0.001, with a 95% interval from −0.004 to +0.002. The later experiments with additional fields and C are exploratory.

| Archive experiment | Labeled rows | Events / slots | A Gini · hits | B Gini · hits | C Gini · hits |
| --- | ---: | ---: | ---: | ---: | ---: |
| V + VI | 51,827 | 12,920 / 5,195 | 0.6101 · 3,273 | 0.6090 · 3,259 | 0.6092 · 3,269 |
| V + VI with 19 fields | 51,827 | 12,920 / 5,195 | 0.6264 · 3,441 | 0.6258 · 3,415 | 0.6257 · 3,449 |
| VI only | 16,043 | 5,247 / 1,616 | 0.3192 · 836 | 0.3211 · 833 | 0.3213 · 836 |
| VI only with 19 fields | 16,043 | 5,247 / 1,616 | 0.3713 · 904 | 0.3716 · 902 | 0.3711 · 903 |

VI alone changes the population and the target. The historical archive uses later available file versions and ranks only cases with observable labels. A reporting lag cannot guarantee the availability of those exact versions at the time. Its higher Gini cannot be read as an improvement over a different cohort. [Archive metrics](../research/fidc/results/cvm/overview.csv) · [Paired changes](../research/fidc/results/cvm/paired.csv) · [Source hashes](../research/fidc/results/cvm/sources.csv)

### 2. Dated filings and typed relationships

The [101-fund pilot](../research/fidc/results/pilot/audit_metrics.csv) suggested a 0.0175 Gini gain from passing contract information between peers, with no additional hits. [Removing the dominant originator](../research/fidc/results/pilot/knockout.csv) erased the gain.

The expanded study took all 239 qualifying March 2021 funds with at least R$10 million in net assets, positive senior and subordinated balances and reconciliation within 1%. It imposed no future survival requirement. Of 13,979 selected monthly filings, 63 failed identity checks and 27 had ambiguous tranches. The remaining 13,889 support the historical panel.

The [ontology mapping](../research/fidc/results/network/ontology_coverage.csv) covers 44 Neuro relationship types. Five supply local inputs and three support peer links. Corporate originator and custodian extend that set. The model can also connect through administrators, managers and rating agencies. Auditor records supplied no training peers. An undated or unsupported relationship cannot convey information between funds.

| Expanded study | Gini | Hits in 446 slots |
| --- | ---: | ---: |
| A · own-fund data | 0.4652 | 227 |
| B · graph summaries | 0.4548 | 219 |
| C · learned messages | 0.3821 | 193 |
| A10 · ten own-fund features | 0.5170 | 243 |

The correction increased Gini from 0.5332 to 0.6625 on the rows used to fit it, then reduced Gini on the later test. In an exploratory refit without the administrator channel C reached 0.4442 and 221 hits, still below A. A dense shared-service relationship need not convey common credit exposure. [Fit diagnostic](../research/fidc/results/network/fit_gap.csv) · [Channel refit](../research/fidc/results/network/posthoc_no_admin.csv)

The later incremental experiment above adds regulation readings, tightens the treatment of retroactive changes and isolates the current margin. It uses its own matched baselines. Comparing variants across these two runs would mix several changes.

## How time is enforced in the dated studies

1. For month *m*, use the latest monthly filing available by the end of *m+1*. Keep that vintage for historical features. Require R$10 million of receivables and valid delinquency ratios for *m* and *m−3*. Build same-month peers without self-links.
2. Train on April 2021 through May 2023. Leave seven reporting months between fitting and testing. Test on January 2024 through March 2026, with outcomes through October 2026.
3. A fits regularized LightGBM models. B adds summaries of connected funds. C learns a residual correction to A from messages specific to each relationship type. Its second stage uses 2,725 out-of-fold predictions from five expanding time blocks. For a block beginning in *b*, fit A through *b−8* so completed labels arrive before the first decision. [Fold schedule](../research/fidc/results/network/folds.csv)
4. Check feature stability by truncating the timeline at six dates. Reconstruct labels and queues separately. Delivery time is a proxy for public availability. The checks cannot rule out missing historical versions, transcription errors or research choices influenced by previous tests.

The [synthetic lab](../research/fidc/synthetic/README.md) isolates hypothetical transmission mechanisms. Its generated records never enter the real studies.
