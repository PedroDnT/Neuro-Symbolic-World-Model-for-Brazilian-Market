# Study summary: what we did and how it ended

Written on 2026-12-28, to close the repository. It points to the detail and does not replace it. When this page and a study document differ, the study document is right.

## The question

Can public filings show which Brazilian companies and funds a shock will hurt first, and whether the damage moves from one to another?

## The answer

- **We did not prove that we can predict the damage.** The registered FX and FIDC tests of that claim failed.
- **We did prove that facts can be read from filings with a quote and a page,** at a low model cost.
- **Covenant levels add information** that the balance sheet does not give. This rests on 8 companies, so it is a signal and not a proof.

## Results

| Question | Result | Detail |
| --- | --- | --- |
| Does a balance sheet forecast beat a naive one? | Yes, by 1.2 %. Small | [Details](DETAILS.md) |
| Does a signed FX layer rank companies in dollar shocks? | Failed: 2 wins of 9, the rule needed 7 | [FX evaluation](IMPROVEMENTS.md) |
| How much of a dollar move on FX loans shows in the result? | 0.67. Fragile | [FX evaluation](IMPROVEMENTS.md) |
| How much can links between companies add to the loss? | At most 25 % to 53 %. 1 link decides most of it | [FX evaluation](IMPROVEMENTS.md) |
| Do the notes reveal a hidden hedge gap? | Failed: 7 of 9 findings came from the method or the data | [FX evaluation](IMPROVEMENTS.md) |
| Does the stated FX sensitivity predict the 2025 results? | Failed | [FX evaluation](IMPROVEMENTS.md) |
| Does it predict credit events after the 2015 and 2020 shocks? | Failed: risk ratio 1.75, p 0.27 | [Deep study](DEEP_STUDY.md) |
| Does a shared originator predict FIDC delinquency? | Failed: Gini 0.609 with links, 0.610 without | [FIDC contagion](FIDC_CONTAGION.md) |
| Does the subordination margin improve the review queue of FIDCs? | No gain. Exploratory, on a test period already seen | [FIDC research](FIDC_RESEARCH.md) |
| Can a cheap model read debt lines, maturities and covenants? | Yes: score 0.938 on 25 companies | [Round 1](BENCHMARK_ROUND1.md), [round 1b](BENCHMARK_ROUND1B.md) |
| Can it read obligations outside the loan note? | Yes, with 2 models: a fact that both give is right in about 97 % of cases | [Benchmark](BENCHMARK_OBLIGATIONS.md) |
| Can code read the reports of the debenture trustee? | Yes for 1 trustee: 178 of 178 facts right, 178 of 211 found | [Trustee plan](SILO_TRUSTEE_REPORTS.md) |
| Do covenant levels change the stress test? | Yes by the rule fixed before. 3 of 8 companies break a limit when EBITDA falls 25 % | [Covenant stress](COVENANT_STRESS.md) |

## What we built

The work went in this order.

1. **FX engine** (to 2026-12-02): quarterly statements of about 950 companies, quote-backed debt facts of 100 companies, a forecast with accounting rules, a graph network for comparison and an audit trail. The predictive line is frozen. See the [case study](CASE_STUDY.md).
2. **FIDC study** (from 2026-12-10): the registered test, then studies with dated filings, typed links and the subordination margin, plus a lab with generated funds. See [research/fidc](../research/fidc/README.md).
3. **Extraction benchmarks:** a gold set of 25 companies (1,121 items), then 4 models in 2 rounds. See [gold data](GOLD_DATA.md).
4. **Obligations outside the loan note:** a benchmark on 3 sets of filings, then the 30 largest companies not yet read. The result is 233 `agreed` facts, 158 `to_review` and 89 `refused`. A control of 10 companies gave 61 of 63 right. See [the results](../store/obligations_all/README.md).
5. **Source map:** 137 sources, of which SILO-BZ reads 29. 62 are worth reading. See [the map](../store/sources/README.md).
6. **Linked store and trustee reports:** relations between companies, funds and instruments, and covenant and rating facts from 74 trustee reports. The repository holds the linked facts of the 50 development reports. See [the code](../src/linked/).
7. **Covenant stress test:** the last study. See [the result](COVENANT_STRESS.md).

## What we learned

1. **Fix the pass rule before you read the result.** Several readings looked like findings and failed this way.
2. **A new feature must beat the own history of the entity,** not a naive baseline.
3. **Ask a model for a quote and check it with code.** This catches wrong units, columns and scales.
4. **2 cheap models are better than 1.** What both give is usually right. What only 1 gives is right about half the time.
5. **1 source is not enough for covenants.** The trustee report gives the level. The notes show covenants that the report omits. The deed holds the definition.
6. **A blocked server stays blocked.** The CVM document server and Fundos.NET refused requests. We did not work around them, and this limits what can be collected.

## Limits of all of it

- The answer keys for obligations and trustee reports were made by AI readers. No person checked them.
- The registered samples are small. A failed test with low power does not prove that there is no effect.
- The files under `data/` were never committed. The full debt extraction of 100 companies was lost with a work container. The code can build it again, at a cost.
- The full replay of the dated FIDC studies needs a private file that is not in this repository.
- The FX amounts of the covenant test were read by hand.

## Not done

Nothing below is needed to close the study. Each item needs a decision of the owner before it starts.

| Item | State | Where |
| --- | --- | --- |
| A 3rd model to settle the `to_review` facts | Rule and code written, not run. Proposed cap US$ 1 | [Third reading](BENCHMARK_THIRD_READING.md) |
| Obligations of the other companies | Stage 1 done. Stage 2 not run. The plan estimated US$ 2.80 | [Scale plan](PLAN_OBLIGATIONS_SCALE.md) |
| Trustee reports in SILO-BZ | Stopped at step 1: the CVM server sent no PDF | [Trustee plan](SILO_TRUSTEE_REPORTS.md) |
| Auto-ontology run and its measured gain | Parked | [Specification](waves/specs/F6.md) |
| LangExtract test on trustee reports | Parked | SILO-BZ, `docs/planning/OPEN_ITEMS.md`, item 30 |
| Covenants in the notes of the other 5 companies of the stress test | Not searched | [Covenant stress](COVENANT_STRESS.md) |
| 1 high Dependabot alert on the default branch | Seen on 2026-12-27, not looked at | GitHub, Security tab |

## What can move to SILO-BZ

- The source map, to choose what to read next.
- The trustee readers. They work on the text that SILO-BZ extracts, after a small cleaning of the spaces.
- The method: a quote and a page for each fact, a code check, and 2 models with a status for each fact.

The gold data stays in this repository, by the decision of 2026-12-18.

## Run it

The [README](../README.md) has the commands. The [documentation index](README.md) lists each study.
