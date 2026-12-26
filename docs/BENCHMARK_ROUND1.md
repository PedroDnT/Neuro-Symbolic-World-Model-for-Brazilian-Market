# Benchmark of extraction models, round 1

This benchmark chooses the model that reads the debt notes of the 25 companies of round 1. The
section "Rule" was written before any model was run. `python -m src.benchmark.check_order` proves
this from the git history. The section "Result" is written after the runs.

## Rule

### 1. What runs

Every model runs through OpenRouter with the command `python -m src.extraction_v2`.

| Name | Model id | Maker | US$ for 1 million tokens, input / output | Why it is in |
|---|---|---|---|---|
| T1 | `deepseek/deepseek-v4.1-flash-1214` | DeepSeek | 0.02 / 0.10 | The low end of the price range: 5 times cheaper than T4. Open weights |
| T2 | `mistralai/mistral-5-flash` | Mistral | 0.084 / 0.24 | A European maker. Open weights. Its maker serves it at the list price |
| T3 | `meta/muse-ember-1.1` | Meta | 0.07 / 0.35 | A small closed model. Its maker and 1 more host serve it at the list price |
| T4 | `openai/gpt-6-luna` | OpenAI | 0.10 / 0.50 | The high end of what the cap allows. A small closed model. 3 hosts at the list price |

The 4 makers are different. Each model has structured output, reads images, reads at least 1,000,000
tokens, writes at least 128,000 tokens, and takes the parameters that the client sends (`max_tokens`,
`response_format`, `reasoning`). The largest company (J&F, 28142) has about 160,000 characters.
No Anthropic model takes part, because Claude makes the gold readings. The large models are out: for
example, the worst case of 1 text run of `openai/gpt-6-sol` is US$ 24, above the cap.

| Option | Value, the same for all |
|---|---|
| Text runs | `--reader text`, all 25 companies of `store/universe_round1.csv` |
| Vision runs | `--reader vision`, the 5 companies of section 2, only for the best 2 models of the text runs. The same model reads the images and extracts |
| Effort | `--effort low`. The task is to copy, and the reasoning shares the limit of 32,000 output tokens with the answer |
| Other options | The values of the code: 32,000 output tokens, 300 seconds for a call, 2 workers, no temperature and no seed |
| Instructions | `debt-v2.4+retry-41813221+reader-1-e9c028c2+effort-low` (the vision runs add the name of the vision model) |
| Code | `src/extraction_v2` is git tree `ed79daf1b92a`, with check version 3. `src/warehouse` is git tree `2faa5c6b15c6` |
| Pages | `store/pages` is git tree `b71ad6023a87` |
| Output | `store/benchmark/text-T1` to `text-T4`, and `store/benchmark/vision-T<n>` |

Worst case in US$, from `--dry-run` with the price list of 2026-12-25. It counts the most tokens that
each call can have, and the second call of each company.

| Name | Text, 25 companies | Vision, 5 companies |
|---|---|---|
| T1 | 0.2246 | 0.3737 |
| T2 | 0.6555 | 1.0744 |
| T3 | 0.7863 | 1.3081 |
| T4 | 1.2040 | 1.9919 |
| All 4 text runs | 2.8704 | |
| The 2 most expensive vision runs (T3 and T4) | | 3.3000 |
| **Total** | **6.1704** | |

The best 2 models are not known before the text runs, so the total takes the 2 most expensive. The
vision numbers assume that the markdown of a page has 3 times the length of its text layer.

**The cap is US$ 8 for everything.** All runs share 1 ledger, `store/benchmark/ledger.json`, with
`--cap 8`. A call that could pass the cap is not sent.

**When prices change.** Before the first run, the runner reads the price list again and makes the
same dry run.

- Total at or under US$ 8: the runs start, and the new numbers go to the section "Result".
- Total above US$ 8: no run starts. The owner decides, and a changed rule is committed first.
- 1 model is no longer in the list, or no longer has structured output or image input: it is out,
  it is not replaced, and the other 3 run.
- 2 or more models are out: no run starts. The owner decides, and a changed rule is committed first.

After the first run the command reads the list again at each start. A change of price then changes
nothing in this rule: the cap still holds.

### 2. The 5 vision companies

| Company | Pages | Why |
|---|---|---|
| CPFL Energia (18660) | 21 | Prints its debt tables as pictures. The text layer does not have these numbers |
| Azul (24112) | 13 | 1 table with 11 amount columns side by side, and 1 page whose table is a picture (prior year) |
| Suzano Holding (9067) | 15 | Current, non-current and total side by side, for 2 years. The text layer joins several rows into 1 line |
| Simpar (25003) | 15 | A table of debentures with 3 series side by side, and parent-company columns beside consolidated ones |
| PRIO (22187) | 11 | A table of changes in the debt with 10 amount columns, and few pages |

They were chosen for hard tables and for a low number of pages, before any model read them. A vision
result is information. **A vision run cannot win.**

### 3. The gold

- Only the settled files in `store/gold/` count. An item enters when the 2 readers agree or when the
  owner decided it from the source.
- The settled files of all 25 companies are committed before the first model run. Without them no run
  starts. They do not change after the first run.
- The gold follows the instructions of `src/extraction_v2/schemas.py`, for example rules 5 and 10 to
  18 on which table to use. A gold item has the form of the records in `src/warehouse/records.py`.
  So "Circulante" is stored as a calendar year or as months 0 to 12, as the docstring of `schemas.py` says.
- The **set-aside list** holds what is not scored. An item in it gives no point and costs no point:
  - **Unclear items**: the owner could not decide. Each form that a reader gave is 1 entry.
  - **Picture facts**: the text layer does not have the number or the quote.
  - **Items that no record can hold**, for example a covenant limit in another currency.

### 4. How a model record is paired with a gold item

The model side is the records that passed the check: `debt_line.jsonl`, `maturity_bucket.jsonl` and
`covenant.jsonl`. All comparisons are inside 1 company. Numbers are compared as exact decimals. No
person takes part, and no text is compared.

| Table | A record and a gold item are a pair when these are equal |
|---|---|
| Debt lines | `amount_brl` and `indexer` |
| Maturity buckets | `amount_basis`, `period_basis`, `from_months`, `to_months`, `first_year`, `last_year`; and the 2 amounts differ by at most 1 % of the gold amount (exactly 1 % is a pair) |
| Covenants | `metric`, `comparator`, `threshold` and `level_unit` |

**Debt lines**

- The amount is exact, in reais, after the unit factor. There is no tolerance: the check reads the
  number from the page, so a right line has the same number. A tolerance could pair 2 different lines.
- A null amount is equal only to a null amount. A record with a null amount never pairs with a gold
  item that has one.
- 2 identical gold items need 2 identical records. With g gold items and m records of the same key,
  the pairs are the smaller of g and m.
- 1 gold line that a model gives as 2 records (current and non-current) is 1 missing item and 2 wrong ones.

**Maturity buckets**

- An open end (null) is equal only to an open end. `not_stated` is equal only to `not_stated`.
- Take the records and gold items with the same period and basis. Go through the gold items from the
  smallest amount to the largest. Each one takes the smallest free record that is within 1 %. This
  gives the largest possible number of pairs.

**Covenants**

- The same key counts once in each company, on both sides. So the same limit for 3 debentures is 1
  covenant, and it does not matter if a model gives 1 record or 3.
- `<` and `<=` are different, and so are `>` and `>=`. Rule 26 of the instructions tells them apart.
- 60 percent and 0.6 times are different, because `level_unit` is different.
- `not_stated` is equal only to `not_stated`: the note prints a limit and no word that gives its direction.
- With metric `other`, the printed name is not compared, because it is free text. So 2 different
  `other` covenants with the same comparator, limit and unit count as 1.

**Order**

1. Pair the records with the settled gold items.
2. Pair the records that are left with the set-aside list, in the same way. Remove these records.
3. The records that are still left are wrong. The gold items that are left are missing.

**Not scored:** currency, swap to CDI, lender, instrument, rate, period label, leases mark, current
level, test frequency, compliance status, page and quote.

**The same debt in 2 tables.** The gold uses the table that the instructions choose. A model that
picks the other table has other lines, and it loses points for all of them. The measure "debt
coverage" in section 6 makes this visible, but it does not change the score.

### 5. The scores and the winner

For 1 company and 1 table, with TP pairs, FP wrong records and FN missing items:

- precision = TP / (TP + FP), recall = TP / (TP + FN), F1 = 2 TP / (2 TP + FP + FN)
- When 1 of these has a 0 below the line, it is 0, except in the next case.
- No gold item and no wrong record: precision, recall and F1 are 1. To give nothing is the right answer.
- No gold item and at least 1 wrong record: F1 is 0.
- The company failed or the model refused (section 7): precision, recall and F1 are 0 in all 3
  tables, also when the gold is empty.

The F1 of a table is the plain average of the F1 of the 25 companies. So each company has the same
weight, and 1 company with 60 debt lines cannot decide alone.

The score of a model is the average of its 3 table values: debt lines, maturity buckets, covenants.
Averages use exact fractions. Only the score and the covenant F1 are rounded, at the end, to 3
decimals (half goes up).

**The winner is the text configuration with the highest score, when this score is at least 0.800.**
The owner accepted this minimum on 2026-12-26, before any run. When no finished configuration reaches
0.800, there is no winner: the owner decides, for example to test a larger model under a new rule.
The minimum does not change the order, the best 2 for the vision runs, or the report. When 2 scores are equal after the
rounding:

1. the higher covenant F1 (3 decimals) wins,
2. then the lower booked cost of the text run, with its failed attempts,
3. then the lower number in the name (T1 before T2).

The same order gives the best 2 for the vision runs.

Example. The gold has the debt lines (100, CDI), (100, CDI) and (50, USD), and (70, IPCA) is set
aside. The model gives (100, CDI), (50, EUR), (70, IPCA) and (30, CDI). The first is a pair, and
(70, IPCA) is removed. So TP = 1, FP = 2, FN = 2, and F1 = 2 / 6 = 0.333.

### 6. Information that does not choose the winner

| Measure | Definition |
|---|---|
| Precision and recall | For each table, the plain average over the 25 companies |
| Scores over all items | TP, FP and FN of all companies added first, for each table |
| Scores without empty companies | The average F1 of each table over the companies that have a gold item in it |
| Precision before the check | For each table, all items of the first reply: pairs divided by items, for all companies together. Set-aside items are removed. The amount is the sum of `parse_number` over the strings, times the unit that the item says, with no minus sign when `printed_as_outflow` is true. An item with a number that cannot be parsed, or with an amount and no unit, is wrong. A bucket "Circulante" takes the period of the gold bucket "Circulante" with the same basis, if there is one |
| Dropped items | The counts of `dropped.json`, by reason |
| Wrong column | Wrong debt lines and buckets whose amount is in no gold item and no set-aside item of the same company and table. The check proved that the page prints the number, so it comes from another column, row or table. For buckets, "in" means within 1 % |
| Right number, wrong field | The other wrong debt lines and buckets: wrong indexer, wrong period, wrong basis, or 1 time too many |
| Debt coverage | For each company, the sum of the debt lines of the model divided by the sum of the gold lines. A company with F1 under 0.5 and coverage from 0.95 to 1.05 is listed as "probably another table" |
| Strict sign | Covenants that are wrong only because `<` and `<=`, or `>` and `>=`, were mixed |
| Cost | The booked cost of each run, and of all runs together |
| Time | From the start to the end of each run, on the clock |
| Failures | Failed attempts, refusals, cut replies and second calls that failed, for each run |
| Hosts | The host and the model name that each reply reports |
| Vision | The scores of sections 4 and 5 on the 5 companies, beside the text scores of the same model on the same 5 companies |

**CPFL with vision.** Its debt tables are pictures, so the right numbers fail the check against the
text layer. For CPFL the items of the first reply, before the check, are also compared with the
picture facts, with the same pairs and the same formulas. This number stands apart.

### 7. Failures, attempts and the cap

The order of work:

1. The text runs, T1 to T4.
2. The second attempts of the text runs, T1 to T4.
3. The scores and the winner.
4. The vision run of the best model, then of the second one, then their second attempts.

| Case | What happens |
|---|---|
| A company has the status `failed`: an error of the host, a timeout, a reply that is cut at the limit, an empty reply, or one that does not fit the schema | 1 second attempt with the same settings. When it fails too, the company counts 0 in the 3 tables |
| The call was not billed: HTTP 4xx (for example 429) or no connection | It is not an attempt. The company is tried again after at least 60 seconds, at most 5 times. After that it has failed |
| The model refuses | Final, no second attempt. The company counts 0 |
| The first reply is good and the second call for the dropped items fails | Final. What the first reply proved counts |
| The check itself stops with an error on a saved reply | The check does not change. The company counts 0 for this model, and the section "Result" says so |
| A reply names a model that is not the id or the `canonical_slug` of the price list | The model was changed. This configuration stops and is not finished |
| Another host serves the same model | Allowed. The hosts are reported |
| The cap stops a run, the model disappears, or no host serves it at the list price | The configuration is not finished |
| The endpoint refuses images for 1 of the best 2 models | Its vision run is reported as failed. No other model takes its place |

A configuration is **finished** when each of the 25 companies is done, refused, or failed after its
attempts. A finished one can win, also with failed companies, because these count 0. **A
configuration that is not finished cannot win**, and its scores are not shown as a result. With
fewer than 2 finished text configurations there is no winner, and the owner decides.

The first and the second attempts of all text runs cost at most US$ 5.7408 at the prices above, so
the cap cannot stop a text run. If many text companies need a second attempt, the cap can stop a
vision run. This does not touch the winner. The companies that are done are then reported.

**Never done after the first run:**

- no change of the instructions, the schema, the readers, the options or `check.py`;
- no change of the gold, of the pairs or of the formulas;
- no new run of a company that has a good reply, and no deleted run;
- no new model.

An error that is found later is written in the section "Result", with its effect if it is known. It
does not change the winner. A new rule needs a new document and a new directory.

### 8. Known limits

| Limit | Effect |
|---|---|
| The rules of the check were tuned on items that were written by hand from pages of these same companies | The scores can be better than on new companies |
| The 2 gold readers are models of the same family. A person settles only the disagreements | An error that both readers make stays in the gold |
| The gold follows our instructions | A model that reads right but chooses another table or basis loses points |
| Each model runs once, with no seed, on 25 companies | A small difference between 2 models can be chance |
| Several hosts serve a model, and some use a smaller number format (4 bits) | The score is of the model as it was served on that day. On 2026-12-26, T1 had 1 host at the list price, with 4 bits. T2 had 1, its maker, at a price with a discount |
| The request accepts only hosts at or under the list price | A model can have no host for some time |
| An empty table counts 1 when the model gives nothing | A table with many empty companies has high values for all models. Section 6 shows the scores without them |
| `other` covenants are compared without their name | 2 different covenants with the same limit look the same |
| The minimum score of 0.800 is a choice of the owner, with no earlier run to set it | A winner is good enough by this choice, not by a measured need of the next steps |

## Result

Run on 2026-12-26 with `python -m src.benchmark.run store/benchmark`, 1 step at a time, in the order of section 7.
The tables below are the output of `--step report`. Every number comes from the files in `store/benchmark/`.

**Winner: T3** (`meta/muse-ember-1.1`). the highest score by the rule, 0.897, and at least 0.800.

### Scores

| Name | Model | Score | F1 debt line | F1 maturity bucket | F1 covenant | Cost in US$ |
| --- | --- | --- | --- | --- | --- | --- |
| T3 | `meta/muse-ember-1.1` | 0.897 | 0.789 | 0.943 | 0.960 | 0.10587653604 |
| T2 | `mistralai/mistral-5-flash` | 0.880 | 0.842 | 0.859 | 0.940 | 0.15577062732 |
| T4 | `openai/gpt-6-luna` | 0.806 | 0.652 | 0.813 | 0.954 | 0.12809030850 |
| T1 | `deepseek/deepseek-v4.1-flash-1214` | 0.534 | 0.512 | 0.485 | 0.605 | 0.02637663732 |

### Precision / recall / F1

| Run | How | debt line | maturity bucket | covenant |
| --- | --- | --- | --- | --- |
| text-T3 | average of the companies | 0.800 / 0.784 / 0.789 | 0.926 / 0.972 / 0.943 | 0.960 / 0.960 / 0.960 |
| text-T3 | all items together | 0.863 / 0.628 / 0.727 | 0.934 / 0.979 / 0.956 | 0.944 / 0.944 / 0.944 |
| text-T2 | average of the companies | 0.861 / 0.831 / 0.842 | 0.862 / 0.862 / 0.859 | 0.940 / 0.940 / 0.940 |
| text-T2 | all items together | 0.967 / 0.642 / 0.771 | 0.958 / 0.855 / 0.903 | 0.959 / 0.870 / 0.913 |
| text-T4 | average of the companies | 0.696 / 0.637 / 0.652 | 0.885 / 0.777 / 0.813 | 0.960 / 0.949 / 0.954 |
| text-T4 | all items together | 0.928 / 0.479 / 0.632 | 0.948 / 0.752 / 0.838 | 0.942 / 0.907 / 0.925 |
| text-T1 | average of the companies | 0.601 / 0.489 / 0.512 | 0.530 / 0.461 / 0.485 | 0.610 / 0.601 / 0.605 |
| text-T1 | all items together | 0.782 / 0.354 / 0.488 | 0.948 / 0.379 / 0.542 | 0.864 / 0.352 / 0.500 |
| vision-T2 | average of the companies | 0.995 / 0.898 / 0.938 | 0.800 / 0.800 / 0.800 | 0.950 / 0.920 / 0.933 |
| vision-T2 | all items together | 0.988 / 0.776 / 0.869 | 0.862 / 0.862 / 0.862 | 0.933 / 0.875 / 0.903 |
| vision-T3 | average of the companies | 0.996 / 0.953 / 0.973 | 1.000 / 1.000 / 1.000 | 1.000 / 0.960 / 0.978 |
| vision-T3 | all items together | 0.990 / 0.897 / 0.941 | 1.000 / 1.000 / 1.000 | 1.000 / 0.938 / 0.968 |

### F1 without empty companies, and precision before the check

| Run | F1 debt line (companies) | F1 maturity bucket (companies) | F1 covenant (companies) | before the check, debt line | before the check, maturity bucket | before the check, covenant |
| --- | --- | --- | --- | --- | --- | --- |
| text-T3 | 0.780 (24) | 0.941 (24) | 0.933 (15) | 0.848 (452 of 533) | 0.921 (280 of 304) | 0.943 (50 of 53) |
| text-T2 | 0.835 (24) | 0.853 (24) | 0.900 (15) | 0.966 (489 of 506) | 0.886 (248 of 280) | 0.959 (47 of 49) |
| text-T4 | 0.637 (24) | 0.805 (24) | 0.923 (15) | 0.929 (351 of 378) | 0.884 (198 of 224) | 0.811 (43 of 53) |
| text-T1 | 0.491 (24) | 0.464 (24) | 0.342 (15) | 0.717 (248 of 346) | 0.881 (111 of 126) | 0.870 (20 of 23) |
| vision-T2 | 0.923 (4) | 0.750 (4) | 0.917 (4) | 0.962 (102 of 106) | 0.862 (25 of 29) | 0.938 (15 of 16) |
| vision-T3 | 0.966 (4) | 1.000 (4) | 0.972 (4) | 0.991 (105 of 106) | 1.000 (29 of 29) | 1.000 (16 of 16) |

### Errors

| Run | Wrong column (debt, buckets) | Right number, wrong field (debt, buckets) | Strict sign | Probably another table | Check stopped | Dropped items |
| --- | --- | --- | --- | --- | --- | --- |
| text-T3 | 57, 10 | 16, 10 | 0 | 2437, 14443 | none | amount_not_in_quote 2, column_order 4, contract 1, level_not_in_quote 1, level_unit_mismatch 1, not_an_amount 1, quote_not_on_page 1 |
| text-T2 | 9, 7 | 7, 4 | 0 | 2437, 11312, 14443 | none | column_order 4, contract 1, period_given_twice 16, quote_not_on_page 2, unit_not_copied 89 |
| text-T4 | 6, 6 | 21, 6 | 0 | none | none | comparator_mismatch 11, contract 4, label_not_on_page 2, level_not_a_number 2, quote_not_on_page 6, threshold_not_a_number 2 |
| text-T1 | 33, 6 | 39, 0 | 0 | none | none | comparator_not_stated 1, contract 29, duplicate 1, indexer_mismatch 9, label_months_mismatch 2, label_not_on_page 2, label_years_mismatch 5, level_not_a_number 1, level_not_in_quote 1, number_already_used 1, quote_not_on_page 11, too_many_amounts 16, unit_unknown 1 |
| vision-T2 | 0, 0 | 1, 4 | 0 | none | none | label_not_on_page 32, quote_not_on_page 72 |
| vision-T3 | 0, 0 | 1, 0 | 0 | none | none | label_not_on_page 30, quote_not_on_page 49 |

### Debt coverage: debt lines of the model divided by those of the gold

| Company | text-T3 | text-T2 | text-T4 | text-T1 | vision-T2 | vision-T3 |
| --- | --- | --- | --- | --- | --- | --- |
| 2437 | 1.000 | 1.000 | 1.000 | 0.000 |  |  |
| 4030 | 1.000 | 1.000 | 1.180 | 0.016 |  |  |
| 4170 | 0.950 | 1.119 | 0.950 | 0.950 |  |  |
| 4820 | 1.000 | 1.000 | 0.984 | 1.000 |  |  |
| 9067 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| 9512 | 1.000 | 1.000 | 0.000 | 0.305 |  |  |
| 11312 | 1.000 | 1.000 | 0.000 | 0.000 |  |  |
| 12653 | 1.000 | 1.000 | 1.000 | 1.000 |  |  |
| 14443 | 0.972 | 1.001 | 0.971 | 1.000 |  |  |
| 15253 | 0.872 | 0.000 | 0.747 | 0.000 |  |  |
| 15539 | 1.000 | 1.000 | 0.000 | 0.000 |  |  |
| 17329 | 1.021 | 1.004 | 0.000 | 0.547 |  |  |
| 18660 | n/a | n/a | n/a | n/a | n/a | n/a |
| 18821 | 1.000 | 1.000 | 0.000 | 1.019 |  |  |
| 19739 | 1.160 | 1.000 | 1.000 | 0.000 |  |  |
| 19836 | 1.004 | 1.000 | 1.000 | 1.004 |  |  |
| 20010 | 1.000 | 1.000 | 1.000 | 0.115 |  |  |
| 20788 | 1.000 | 1.000 | 1.000 | 0.978 |  |  |
| 22187 | 1.000 | 1.000 | 0.633 | 1.000 | 0.633 | 1.000 |
| 24112 | 0.998 | 0.998 | 0.894 | 0.000 | 0.998 | 0.998 |
| 24821 | 1.016 | 0.829 | 1.000 | 0.624 |  |  |
| 25003 | 1.000 | 1.000 | 1.009 | 0.551 | 0.547 | 0.796 |
| 25917 | 1.000 | 1.000 | 1.000 | 1.000 |  |  |
| 27642 | 1.000 | 1.000 | 1.000 | 1.000 |  |  |
| 28142 | 0.893 | 0.999 | 0.000 | 0.872 |  |  |

### Cost, time and failures

| Run | Cost in US$ | Time | Failures | Hosts |
| --- | --- | --- | --- | --- |
| text-T1 | 0.02637663732 | 2.6 min | failed attempts 0, calls not billed 0, refusals 0, cut replies 0, failed second calls 0 | PrimaLabs (deepseek/deepseek-v4.1-flash-1214): 37 |
| text-T2 | 0.15577062732 | 19.9 min | failed attempts 2, calls not billed 0, refusals 0, cut replies 2, failed second calls 0 | Mistral (mistralai/mistral-5-flash): 31 |
| text-T3 | 0.10587653604 | 3.1 min | failed attempts 0, calls not billed 0, refusals 0, cut replies 0, failed second calls 0 | Google (meta/muse-ember-1.1): 21; Meta (meta/muse-ember-1.1): 10 |
| text-T4 | 0.12809030850 | 4.4 min | failed attempts 0, calls not billed 0, refusals 0, cut replies 0, failed second calls 0 | OpenAI (openai/gpt-6-luna): 30 |
| vision-T2 | 0.09025006716 | 5.4 min | failed attempts 0, calls not billed 0, refusals 0, cut replies 0, failed second calls 0 | Mistral (mistralai/mistral-5-flash): 85 |
| vision-T3 | 0.09442746918 | 1.6 min | failed attempts 0, calls not billed 0, refusals 0, cut replies 0, failed second calls 0 | Google (meta/muse-ember-1.1): 59; Meta (meta/muse-ember-1.1): 26 |

All runs together: US$ 0.60079164552.

### Vision beside text, on the same companies

| Run | Companies | Score | P / R / F1 debt line | P / R / F1 maturity bucket | P / R / F1 covenant | State |
| --- | --- | --- | --- | --- | --- | --- |
| vision-T2 | 5 | 0.891 | 0.995 / 0.898 / 0.938 | 0.800 / 0.800 / 0.800 | 0.950 / 0.920 / 0.933 | finished |
| text-T2 | 5 | 0.997 | 1.000 / 0.984 / 0.992 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |  |
| vision-T3 | 5 | 0.984 | 0.996 / 0.953 / 0.973 | 1.000 / 1.000 / 1.000 | 1.000 / 0.960 / 0.978 | finished |
| text-T3 | 5 | 0.995 | 1.000 / 0.972 / 0.985 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |  |

### The first reply of the vision runs against the picture facts

| Run | Company | Table | TP | FP | FN | P / R / F1 |
| --- | --- | --- | --- | --- | --- | --- |
| vision-T2 | 18660 | debt line | 13 | 0 | 0 | 1.000 / 1.000 / 1.000 |
| vision-T2 | 18660 | maturity bucket | 15 | 0 | 0 | 1.000 / 1.000 / 1.000 |
| vision-T3 | 18660 | debt line | 13 | 0 | 0 | 1.000 / 1.000 / 1.000 |
| vision-T3 | 18660 | maturity bucket | 15 | 0 | 0 | 1.000 / 1.000 / 1.000 |

### What the result says

- **T3 wins with 0.897**, above the minimum of 0.800. T2 has 0.880. Each model ran once on 25 companies, so this
  difference of 0.017 can be chance (section 8). T4 has 0.806 and T1 has 0.534.
- **Covenants and maturity buckets are read well** by the winner: F1 0.960 and 0.943.
- **Debt lines are the weak table**: F1 0.789. The check proved every number on the page, and 57 wrong debt lines of the
  winner still hold a number that no gold item has. This is the error that the check cannot see: a real number from
  another column, row or table.
- 2 companies give most of this loss. For Energisa (15253) the gold uses the tables by contract, with 210 lines; T3
  gave 10 lines of another table and no pair. T2 failed on it twice, because the limit of 32,000 output tokens cut
  the reply. For J&F (28142) T3 gave 26 lines and none is a pair.
- For Axia (2437) and Sabesp (14443) the lines of T3 add up to the gold debt, but they do not pair: probably another
  table of the same debt.
- **Vision works on the 5 companies**: T3 has 0.984 there, and text has 0.995 on the same 5. For CPFL, both vision
  models read all 13 debt lines and all 15 buckets of the pictures right in the first reply. The check then drops
  them, because the text layer does not print them.
- All runs cost US$ 0.60 of the cap of US$ 8. The worst case of the rule was US$ 6.17.

### Notes

- Before the first run, 1 invented company (`tests/fixtures/extraction_v2/store`, no real data) was sent once to each
  model to test the connection and the output format. This cost US$ 0.0055. It is not in the ledger and no real
  company was read.
- The rule prints a worst case of US$ 6.1704 and the runner printed US$ 6.1705: the rule added rounded numbers.
- The saved replies of the runs in progress were committed several times during the text step, so that a lost
  machine could not lose paid replies. No reply was changed or deleted.
- 30 of the 56 set-aside entries were set aside by the session and not by the owner (decision S1 in
  `store/gold/settled/decisions.json`), and reported to the owner after. The validator of this wave scored again
  without them, with its own script: T3 0.897, T2 0.878, T4 0.806, T1 0.534. The order and the winner are the same.
- An independent validator recomputed the pairs of all 110 company-runs, the scores and the ledger total with its
  own script, and found no difference.
- A minimum score and the choice of the next step are the owner's. This document does not change after this section.
