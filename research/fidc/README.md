# FIDC screening experiments

[Read the findings](../../docs/FIDC_RESEARCH.md) · [Original test](../../docs/FIDC_CONTAGION.md) · [Results dashboard](index.html) · [Synthetic lab](synthetic/README.md)

## Inspect the results without credentials

Download the raw [index.html](index.html) and open it in a browser. The dashboard embeds aggregate data and makes no network requests. Start with the full queue. Switch to the covered population to see how the review budget changes, then choose a model or reporting month. The other study compares graph features and learned messages on the expanded cohort.

These checks run from the repository root. Regenerating the HTML uses only the Python standard library. The offline tests also need pytest.

```bash
python3.12 research/fidc/build_dashboard.py --check
python3.12 -m pytest -q tests/test_fidc_research.py
# Rebuild after editing the template or input aggregates
python3.12 research/fidc/build_dashboard.py
```

| Directory | Contents | Interpretation |
| --- | --- | --- |
| [results/cvm](results/cvm/) | Archive estimates, paired intervals, monthly budgets and source hashes | V + VI and VI only have different eligible populations. See the [historical training code](archive/cvm/README.md). |
| [results/pilot](results/pilot/) | Initial 101-fund audit and dominant-originator removal | A retrospective sensitivity check |
| [results/network](results/network/) | Dated cohort, typed links, temporal training and channel controls | The expanded study includes its own contract block |
| [results/slack](results/slack/) | Matched intervention, coverage and uncertainty | Compare `slack` against `base` inside one scope and one model |
| [synthetic](synthetic/) | Generator, models, interface and offline checks | Hypothetical transmission scenarios with generated funds |

In the archive, `family=demo` refers to a neural architecture trained on real data. Simulated results live separately in the synthetic lab. For the dated studies, `n` counts eligible fund-months, `known` counts observed labels, `alerts` counts selected slots, `unknown_selected` counts selected rows without labels and `hits` counts confirmed events among selections. Gini is pooled over known labels. The monthly Ginis need not average to it.

## Replay the dated studies locally

The two full fits require an independently held copy of `FIDC_Folga_Incremental_Kit.zip`. Its row-level evidence, identifiers, scores, weights and review workbook are excluded from this repository. The public dashboard and the synthetic experiment work without this ZIP. A live download would not reproduce the frozen review decisions.

Use a separate Python 3.12 environment. The original corporate project pins a different numerical stack. On systems where LightGBM requires an external OpenMP runtime, install that runtime first.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r research/fidc/requirements.txt
.venv/bin/python research/fidc/replay.py --kit /path/to/FIDC_Folga_Incremental_Kit.zip
```

The runner creates a fresh directory under the ignored `data/` tree. Use `--output` with a new private path to choose a different location. It reads exactly 44 allowlisted inputs, checks their sizes and SHA-256 digests against [inputs.json](inputs.json) and uses the checked-in [relationship schema](schema/relacoes.csv). It never imports code or reads predictions from the archive. Stage logs, recalculated scores and a detailed workbook remain local. The final step compares all 20 network and slack aggregate CSVs with the published tables, allowing small floating-point differences.

| Stage | Implementation | Check |
| --- | --- | --- |
| Freeze report versions and reconstruct local data | [schedule](engine/schedule.py), [design](engine/design.py) | Ordered delivery times, dated lags, fixed March 2021 membership |
| Map candidate relationships | [ontology](engine/ontology.py), [fact checks](engine/verify_facts.py) | Source keys and dated paths, no unsupported edges |
| Fit and evaluate the expanded network | [learning](engine/learning.py), [evaluation](engine/evaluation.py), [channels](engine/channels.py), [validation](engine/validate.py) | Five expanding folds, six truncation dates and 405 monthly queues |
| Apply the regulation rules | [selection](engine/sample.py), [covenants](engine/covenants.py) | Timing, fund identity, applicable denominator and intervening filings |
| Fit matched treatments | [models](engine/fit_slack.py), [metrics](engine/metrics_slack.py), [independent checks](engine/check_slack.py), [compact controls](engine/compact.py) | Identical folds, replay of learned weights and 1,242 monthly queues |

The original [network protocol](NETWORK_PROTOCOL.pt-BR.md) and [slack protocol](SLACK_PROTOCOL.pt-BR.md) are in Portuguese. Both are exploratory. The replay starts with previously normalized monthly reports and reviewed clauses. The [XML reader](engine/reader.py), [cohort builder](engine/cohort.py) and [panel builder](engine/build_panel.py) document the prior parsing step. Rereading PDFs and reconstructing the raw archive require additional original files. The replay cannot independently verify the transcription of a clause.
