# Research and engineering guide

[Repository overview](../README.md) · [Project plan](../plan.md) · [Glossary](../GLOSSARY.md) · [Domain definitions](../CONTEXT.md)

**To see the whole study in one page, read the [study summary](STUDY_SUMMARY.md).**

## Credit receivables funds

| Question | Read or run |
| --- | --- |
| Did the original graph test pass? | [Registered shared-originator study](FIDC_CONTAGION.md) |
| What changed with more fields, typed links and covenant margins? | [Evidence by cohort](FIDC_RESEARCH.md) and the [monthly dashboard](../research/fidc/index.html) |
| Which inputs and checks reproduce the results? | [Replay guide](../research/fidc/README.md), [network protocol](../research/fidc/NETWORK_PROTOCOL.pt-BR.md) and [margin protocol](../research/fidc/SLACK_PROTOCOL.pt-BR.md) |
| When might a relationship help? | [Synthetic experiment](../research/fidc/synthetic/README.md) with adjustable edges and review capacity |

## Filing extraction and linked evidence

1. Start with the [source catalog](../store/sources/README.md), the [linked data code](../src/linked/) and the [extraction handoff](EXTRACTION_HANDOFF.md).
2. Inspect the [human-reviewed benchmark](GOLD_DATA.md), [first comparison](BENCHMARK_ROUND1.md) and [follow-up comparison](BENCHMARK_ROUND1B.md).
3. For obligations outside the loan note, compare the [benchmark](BENCHMARK_OBLIGATIONS.md), [scale plan](PLAN_OBLIGATIONS_SCALE.md), [30-company results](../store/obligations_all/README.md) and [third-reading protocol](BENCHMARK_THIRD_READING.md).
4. For further data collection, see the [trustee report proposal](SILO_TRUSTEE_REPORTS.md), [source priorities](ideation/2026-12-27-unread-sources.md), [supporting evidence](ideation/2026-12-27-unread-sources-evidence.md) and [work specifications](waves/specs/).

## Corporate FX research

The [case study](CASE_STUDY.md) explains why predictive work stopped. [Implementation details](DETAILS.md) give the run order for the [stress-test demo](../notebooks/stress_test_demo.ipynb). The [network design panel](network_panel.md), [FX evaluation](IMPROVEMENTS.md), [credit-event study](DEEP_STUDY.md) and [trustee covenant stress test](COVENANT_STRESS.md) document the individual questions. Corporate covenants belong to their own instruments. The FIDC study uses the fund's own regulations.
