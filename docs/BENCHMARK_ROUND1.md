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

Not run yet.
