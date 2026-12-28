# Synthetic FIDC lab

Explore how shared originators can change a credit fund's score. The opening tab summarizes the [original CVM study](../../../docs/FIDC_CONTAGION.md), which found no improvement from graph features. All fund histories, links, rankings and model fits in the interactive experiments are synthetic. The lab runs offline after dependency installation.

## Build and explore

Start at the repository root with Python 3.12 in an isolated environment.

```sh
cd research/fidc/synthetic
python -m pip install -r requirements.txt
python -m src.evaluate
python -m src.build
```

Open `dist/index.html` directly in a browser. The interface is in Portuguese. Choose a scenario under **Experimentos**, hide connections under **Grafo** to see the immediate score change, then adjust the monthly review budget under **Triagem**. Hiding every connection restores both network scores to the baseline. The generated HTML and the files in `results/` stay local.

## What the experiment measures

Each simulation follows 240 funds over 70 months. The models use reports through month *m* and assume a decision in *m* + 1. An event means the delinquency ratio rises at least five percentage points above its value in *m* during months *m* + 2 through *m* + 7. Training covers April 2021 through May 2023. The last training outcome falls in December 2023. Testing covers January 2024 through March 2026.

**A** uses the fund's own history. **B** adds a correction based on four statistics across distinct neighbors. **C** learns a message for each path through a shared originator using both funds' exposures. These small neural networks use A's frozen in-sample training predictions to fit the two corrections. The held-out period stays separate.

Gini is twice the pooled ROC-AUC minus one. Each model reviews the highest-scoring 24 funds per month, or 648 reviews across 27 months. Hits count positive fund-months. Overlapping windows can flag the same fund repeatedly.

| Synthetic scenario | Events | Gini A | Gini B | Gini C | Hits A | Hits B | Hits C |
|---|---:|---:|---:|---:|---:|---:|---:|
| Independent shocks | 1,454 | 0.2196 | 0.2189 | 0.2109 | 215 | 216 | 210 |
| Delayed transmission | 2,217 | 0.3106 | 0.3113 | 0.3116 | 305 | 319 | 335 |
| Deliberately planted early warning | 2,531 | 0.3390 | 0.3431 | 0.3556 | 391 | 398 | 423 |

Under delayed transmission, C catches 30 more events than A with only 0.0010 additional Gini. The 95% interval for the Gini difference spans −0.0079 to +0.0109 across 1,000 paired bootstrap draws by fund. The third scenario embeds a stronger signal by design. These simulations provide no estimate of real-world lift.

## Verify a local build

Run these checks from this directory after building. Node.js is only required for the JavaScript checks.

```sh
python -W error -m unittest discover -s checks -p 'check_*.py' -v
node checks/verify.cjs
```

The checks cover the time split, future-data perturbations, feature construction, gradients, score reproduction, network masking and monthly ranking.
