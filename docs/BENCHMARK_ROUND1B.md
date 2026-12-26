# Benchmark of extraction models, round 1b

Round 1 (`docs/BENCHMARK_ROUND1.md`) chose a model and showed that debt lines are its weak table: F1 0.789, against
0.943 for maturity buckets and 0.960 for covenants. The owner asked to improve the instructions for debt lines and to
measure again. The rule of round 1 says that a changed instruction needs a new rule document and a new directory.
This is that document. `python -m src.benchmark.check_order store/benchmark_1b` proves from the git history that the
section "Rule" was written before any run of this round.

## What changed from round 1

Only these things. The models, the gold, the pairs, the formulas and the minimum score are the same.

| Change | Why (what the round-1 winner did) |
|---|---|
| Instructions `debt-v2.5`, rule 10: the tables of the debt note come before a table of the risk note, a table of changes in the year is never used, and the most detailed table comes first | For 2 companies it took a summary by indexer and not the table by contract or lender |
| Rule 10: a row that adds up other rows is a subtotal | For 1 company it gave the subtotal of each currency and not the lines |
| Rule 6: a line with a current and a non-current amount and no total holds both, with an invented example | For 1 company it gave only the non-current amount of each line |
| Rule 12: a line with only an average rate of several contracts is OTHER, not FIXED | For 1 company it called such lines fixed-rate |
| Rule 17: principal and interest printed apart, with no total of only these 2, are 2 amounts | For 1 company it took a total that also holds derivatives |
| An answer can have 64,000 tokens (before: 32,000), and a call can take 600 seconds (before: 300) | A company with 210 debt lines does not fit in 32,000 tokens: 1 model gave a short table, and 1 had its reply cut twice |
| No vision runs | Round 1 answered that question |

No instruction names a company, and the example in rule 6 has invented numbers.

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
No Anthropic model takes part, because Claude makes the gold readings. The models, their order and their
names are those of round 1, so that the 2 rounds can be compared.

| Option | Value, the same for all |
|---|---|
| Text runs | `--reader text`, all 25 companies of `store/universe_round1.csv` |
| Vision runs | none |
| Development companies | 2437, 9512, 14443, 15253, 15539, 28142 |
| Effort | `--effort low`. The task is to copy, and the reasoning shares the limit of 64,000 output tokens with the answer |
| Other options | The values of the code: 64,000 output tokens, 600 seconds for a call, 2 workers, no temperature and no seed |
| Instructions | `debt-v2.5+retry-41813221+reader-1-e9c028c2+effort-low` |
| Code | `src/extraction_v2` is git tree `8c6a1004edcc`, with check version 3. `src/warehouse` is git tree `9d1463afec8f` |
| Pages | `store/pages` is git tree `b71ad6023a87` |
| Output | `store/benchmark_1b/text-T1` to `text-T4` |

Worst case in US$, from `--dry-run` with the price list of round 1 (`store/benchmark/prices.json`, read on
2026-12-26). It counts the most tokens that each call can have, and the second call of each company.

| Name | Text, 25 companies |
|---|---|
| T1 | 0.3853 |
| T2 | 1.0422 |
| T3 | 1.3485 |
| T4 | 2.0081 |
| **All 4 text runs** | **4.7841** |

The worst case is higher than in round 1, because an answer can now have 64,000 tokens. Round 1 cost US$ 0.41
for the same 4 text runs, against a worst case of US$ 2.87.

**The cap is US$ 5 for everything in this round.** All runs share 1 ledger, `store/benchmark_1b/ledger.json`,
with `--cap 5`. The US$ 0.60 of round 1 are not in it. A call that could pass the cap is not sent.

**When prices change.** Before the first run, the runner reads the price list again and makes the
same dry run.

- Total at or under US$ 5: the runs start, and the new numbers go to the section "Result".
- Total above US$ 5: no run starts. The owner decides, and a changed rule is committed first.
- 1 model is no longer in the list, or no longer has structured output: it is out,
  it is not replaced, and the other 3 run.
- 2 or more models are out: no run starts. The owner decides, and a changed rule is committed first.

After the first run the command reads the list again at each start. A change of price then changes
nothing in this rule: the cap still holds.

### 2. No vision runs

Round 1 showed how the best 2 models read page images. This round asks 1 question: do the new instructions give
better debt lines from the text? So it has text runs only. The picture facts of CPFL stay out of the scores.

**The development companies.** The session read the errors of the round-1 winner on 6 companies to write the new
instructions: Axia (2437), Petrobras (9512), Sabesp (14443), Energisa (15253), Neoenergia (15539) and J&F (28142).
A score on these 6 says little, because the instructions were written for their errors. The session did not read
the errors of the other 19. The report gives the scores of the 2 groups apart. **The score on the other 19
companies is the honest measure of the change.** The winner still follows section 5, on all 25.

### 3. The gold

- Only the settled files in `store/gold/` count. An item enters when the 2 readers agree or when the
  owner decided it from the source.
- The settled files are those of round 1, as committed. They did not change after the first run of round 1, and
  they do not change in this round.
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
The owner accepted this minimum on 2026-12-26, before any run of round 1. When no finished configuration reaches
0.800, there is no winner: the owner decides, for example to test a larger model under a new rule.
The minimum does not change the order or the report. When 2 scores are equal after the rounding:

1. the higher covenant F1 (3 decimals) wins,
2. then the lower booked cost of the text run, with its failed attempts,
3. then the lower number in the name (T1 before T2).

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
| Development companies | The scores of section 5 over the 6 development companies of section 2, and over the other 19, apart |
| Round 1 | The scores of round 1 beside the scores of this round, for each model, on all 25 companies and on the other 19 |

### 7. Failures, attempts and the cap

The order of work:

1. The text runs, T1 to T4.
2. The second attempts of the text runs, T1 to T4.
3. The scores and the winner.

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

A configuration is **finished** when each of the 25 companies is done, refused, or failed after its
attempts. A finished one can win, also with failed companies, because these count 0. **A
configuration that is not finished cannot win**, and its scores are not shown as a result. With
fewer than 2 finished text configurations there is no winner, and the owner decides.

The first attempts of all text runs cost at most US$ 4.7841 at the prices above, under the cap. With the second
attempts the worst case is US$ 9.5682, above the cap. So the cap can stop a run when many answers are long, and
that configuration is then not finished. Round 1 cost 14 % of its worst case.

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
| The new instructions were written after the session read the errors of the round-1 winner on 6 of the 25 companies | The scores on these 6 are too good. The scores on the other 19 are the honest measure, and they still come from companies whose round-1 scores were known |
| The 4 models already ran on these 25 companies in round 1 | Nothing: a model keeps no memory of a run. But the choice of what to change came from round 1 |
| A model has no seed | A part of the difference between the 2 rounds is chance. Round 1 did not measure how large it is |
| The minimum score of 0.800 is a choice of the owner, with no earlier run to set it | A winner is good enough by this choice, not by a measured need of the next steps |

## Result

Run on 2026-12-26 with `python -m src.benchmark.run store/benchmark_1b`, 1 step at a time. No company needed a
second attempt. The tables below are the output of `--step report`.

**Winner: T2** (`mistralai/mistral-5-flash`). the highest score by the rule, 0.938, and at least 0.800.

### Scores

| Name | Model | Score | F1 debt line | F1 maturity bucket | F1 covenant | Cost in US$ |
| --- | --- | --- | --- | --- | --- | --- |
| T2 | `mistralai/mistral-5-flash` | 0.938 | 0.900 | 0.933 | 0.980 | 0.14505144984 |
| T3 | `meta/muse-ember-1.1` | 0.925 | 0.863 | 0.944 | 0.968 | 0.10837986786 |
| T4 | `openai/gpt-6-luna` | 0.815 | 0.648 | 0.878 | 0.920 | 0.13955754285 |
| T1 | `deepseek/deepseek-v4.1-flash-1214` | 0.638 | 0.619 | 0.617 | 0.677 | 0.03155052780 |

### Precision / recall / F1

| Run | How | debt line | maturity bucket | covenant |
| --- | --- | --- | --- | --- |
| text-T2 | average of the companies | 0.908 / 0.894 / 0.900 | 0.942 / 0.937 / 0.933 | 0.980 / 0.980 / 0.980 |
| text-T2 | all items together | 0.991 / 0.945 / 0.968 | 0.986 / 0.938 / 0.961 | 0.963 / 0.963 / 0.963 |
| text-T3 | average of the companies | 0.899 / 0.851 / 0.863 | 0.945 / 0.943 / 0.944 | 0.980 / 0.959 / 0.968 |
| text-T3 | all items together | 0.901 / 0.698 / 0.786 | 0.975 / 0.959 / 0.967 | 0.960 / 0.889 / 0.923 |
| text-T4 | average of the companies | 0.725 / 0.629 / 0.648 | 0.950 / 0.847 / 0.878 | 0.940 / 0.908 / 0.920 |
| text-T4 | all items together | 0.845 / 0.469 / 0.603 | 0.991 / 0.776 / 0.870 | 0.917 / 0.815 / 0.863 |
| text-T1 | average of the companies | 0.666 / 0.630 / 0.619 | 0.684 / 0.581 / 0.617 | 0.682 / 0.673 / 0.677 |
| text-T1 | all items together | 0.813 / 0.465 / 0.592 | 0.931 / 0.555 / 0.695 | 0.833 / 0.370 / 0.513 |

### F1 without empty companies, and precision before the check

| Run | F1 debt line (companies) | F1 maturity bucket (companies) | F1 covenant (companies) | before the check, debt line | before the check, maturity bucket | before the check, covenant |
| --- | --- | --- | --- | --- | --- | --- |
| text-T2 | 0.896 (24) | 0.930 (24) | 0.967 (15) | 0.980 (683 of 697) | 0.971 (268 of 276) | 0.963 (52 of 54) |
| text-T3 | 0.857 (24) | 0.941 (24) | 0.946 (15) | 0.888 (505 of 569) | 0.961 (274 of 285) | 0.961 (49 of 51) |
| text-T4 | 0.633 (24) | 0.873 (24) | 0.867 (15) | 0.759 (309 of 407) | 0.863 (196 of 227) | 0.918 (45 of 49) |
| text-T1 | 0.603 (24) | 0.601 (24) | 0.462 (15) | 0.796 (336 of 422) | 0.890 (162 of 182) | 0.633 (19 of 30) |

### Errors

| Run | Wrong column (debt, buckets) | Right number, wrong field (debt, buckets) | Strict sign | Probably another table | Check stopped | Dropped items |
| --- | --- | --- | --- | --- | --- | --- |
| text-T2 | 2, 0 | 4, 4 | 0 | none | none | amount_not_in_quote 5, column_order 6, quote_not_on_page 7, unit_not_copied 49 |
| text-T3 | 46, 3 | 10, 4 | 0 | none | none | amount_not_in_quote 46, column_order 6, level_not_in_quote 1, quote_not_on_page 8, threshold_not_in_quote 1 |
| text-T4 | 39, 2 | 24, 0 | 1 | 9512 | none | amount_not_in_quote 6, contract 7, indexer_mismatch 11, label_months_mismatch 1, level_not_a_number 1, quote_not_on_page 8, threshold_not_in_quote 1 |
| text-T1 | 29, 9 | 49, 3 | 0 | 9512 | none | amount_is_a_dash 1, comparator_not_stated 1, contract 21, label_years_mismatch 1, level_not_a_number 1, level_not_in_quote 1, level_unit_mismatch 1, negative_amount 1, no_amount 1, not_an_amount 1, page_not_read 1, quote_not_on_page 18, sign_mismatch 4, threshold_not_a_number 4, too_many_amounts 1 |

### Debt coverage: debt lines of the model divided by those of the gold

| Company | text-T2 | text-T3 | text-T4 | text-T1 |
| --- | --- | --- | --- | --- |
| 2437 | 1.000 | 1.000 | 1.000 | 0.921 |
| 4030 | 1.000 | 1.000 | 1.187 | 1.187 |
| 4170 | 0.950 | 0.950 | 0.950 | 0.000 |
| 4820 | 1.000 | 1.000 | 1.000 | 1.047 |
| 9067 | 1.000 | 1.000 | 1.000 | 0.945 |
| 9512 | 1.000 | 1.000 | 1.000 | 1.000 |
| 11312 | 1.000 | 1.000 | 1.000 | 1.005 |
| 12653 | 1.000 | 1.000 | 0.323 | 0.076 |
| 14443 | 0.971 | 0.971 | 0.886 | 1.007 |
| 15253 | 1.000 | 0.253 | 0.000 | 0.000 |
| 15539 | 1.000 | 1.000 | 1.000 | 1.709 |
| 17329 | 1.021 | 0.984 | 1.021 | 1.021 |
| 18660 | n/a | n/a | n/a | n/a |
| 18821 | 1.000 | 1.000 | 0.191 | 0.191 |
| 19739 | 1.000 | 1.160 | 0.230 | 1.000 |
| 19836 | 1.000 | 1.000 | 1.000 | 0.000 |
| 20010 | 1.000 | 1.000 | 0.885 | 1.028 |
| 20788 | 1.000 | 1.000 | 1.000 | 1.000 |
| 22187 | 0.000 | 1.000 | 0.000 | 0.980 |
| 24112 | 0.000 | 0.998 | 0.000 | 0.983 |
| 24821 | 1.000 | 1.016 | 1.043 | 1.119 |
| 25003 | 1.000 | 1.000 | 0.975 | 0.578 |
| 25917 | 1.000 | 1.000 | 1.000 | 1.000 |
| 27642 | 1.000 | 1.000 | 1.000 | 1.000 |
| 28142 | 0.999 | 0.895 | 0.871 | 0.039 |

### Cost, time and failures

| Run | Cost in US$ | Time | Failures | Hosts |
| --- | --- | --- | --- | --- |
| text-T1 | 0.03155052780 | 2.7 min | failed attempts 0, calls not billed 0, refusals 0, cut replies 0, failed second calls 0 | PrimaLabs (deepseek/deepseek-v4.1-flash-1214): 43 |
| text-T2 | 0.14505144984 | 18.6 min | failed attempts 0, calls not billed 0, refusals 0, cut replies 0, failed second calls 0 | Mistral (mistralai/mistral-5-flash): 33 |
| text-T3 | 0.10837986786 | 3.2 min | failed attempts 0, calls not billed 0, refusals 0, cut replies 0, failed second calls 0 | Google (meta/muse-ember-1.1): 14; Meta (meta/muse-ember-1.1): 16 |
| text-T4 | 0.13955754285 | 4.5 min | failed attempts 0, calls not billed 0, refusals 0, cut replies 0, failed second calls 0 | OpenAI (openai/gpt-6-luna): 34 |

All runs together: US$ 0.42453938835.

### The development companies apart from the others

| Run | Companies | Score | P / R / F1 debt line | P / R / F1 maturity bucket | P / R / F1 covenant |
| --- | --- | --- | --- | --- | --- |
| text-T2 | development (6) | 0.939 | 0.963 / 0.937 / 0.949 | 0.926 / 1.000 / 0.952 | 0.917 / 0.917 / 0.917 |
| text-T2 | others (19) | 0.937 | 0.891 / 0.880 / 0.884 | 0.947 / 0.917 / 0.926 | 1.000 / 1.000 / 1.000 |
| text-T3 | development (6) | 0.832 | 0.739 / 0.552 / 0.597 | 1.000 / 1.000 / 1.000 | 0.917 / 0.883 / 0.898 |
| text-T3 | others (19) | 0.954 | 0.950 / 0.946 / 0.947 | 0.928 / 0.925 / 0.926 | 1.000 / 0.982 / 0.989 |
| text-T4 | development (6) | 0.769 | 0.443 / 0.412 / 0.425 | 1.000 / 1.000 / 1.000 | 0.917 / 0.856 / 0.883 |
| text-T4 | others (19) | 0.830 | 0.814 / 0.698 / 0.718 | 0.934 / 0.799 / 0.839 | 0.947 / 0.924 / 0.932 |
| text-T1 | development (6) | 0.446 | 0.317 / 0.347 / 0.331 | 0.467 / 0.467 / 0.467 | 0.542 / 0.542 / 0.542 |
| text-T1 | others (19) | 0.698 | 0.776 / 0.719 / 0.710 | 0.752 / 0.618 / 0.664 | 0.726 / 0.715 / 0.720 |

### Round 1 beside round 1b

The score of section 5, from the `by_company` counts of each `scores.json`.

| Name | All 25, round 1 | All 25, round 1b | The other 19, round 1 | The other 19, round 1b | The 6 development companies, round 1 | The 6, round 1b |
|---|---|---|---|---|---|---|
| T2 | 0.880 | 0.938 | 0.956 | 0.937 | 0.641 | 0.939 |
| T3 | 0.897 | 0.925 | 0.967 | 0.954 | 0.677 | 0.832 |
| T4 | 0.806 | 0.815 | 0.862 | 0.830 | 0.629 | 0.769 |
| T1 | 0.534 | 0.638 | 0.597 | 0.698 | 0.334 | 0.446 |

### What the result says

- **T2 wins this round with 0.938.** T3 has 0.925. In round 1 the order was the other way, 0.897 and 0.880. With
  1 run each and no seed, these 2 models cannot be told apart by the score.
- **The gain is in the 6 development companies, as section 2 warned.** T2 goes from 0.641 to 0.939 there, and T3
  from 0.677 to 0.832. On the other 19 companies no model of the best 3 got better: T2 0.956 to 0.937, T3 0.967 to
  0.954, T4 0.862 to 0.830. Only T1 got better there. So the new instructions repair the errors that they were
  written for, and this round does not show that they help on a company that was not read.
- **A side effect on 2 of the other 19.** T2 gave no debt line for PRIO (22187) and Azul (24112), 31 gold lines,
  and it gave them in round 1. The debt tables of both print no indexer for each line. The new rule 10 can be
  the cause, or chance: this round cannot tell.
- **The longer answer helped.** No reply was cut. T2 now gives the 210 debt lines of Energisa almost in full,
  where its reply was cut twice in round 1. T3 gives 39 of them.
- **T2 makes far fewer silent errors.** Over all items its debt lines have a precision of 0.991 and a recall of
  0.945: 2 wrong lines hold a number that no gold item has, against 46 for T3. T3 still gives only the non-current
  amount of the J&F lines.
- All runs of this round cost US$ 0.42 of the cap of US$ 5.

### Notes

- The comparison table was computed by a separate short script from the `by_company` counts. Its values for the 2
  groups of round 1b are equal to the table of the report.
- The session read the errors of both rounds after this run. A third round on these 25 companies would be tuned
  on all of them, so it could not measure anything new. A real test of the instructions needs companies that no
  one has read.
