# Benchmark of the obligations outside the loan note

Which model reads best what a company owes outside its loan note? The key is `store/obligations/` (its README
gives the counts and the limits). **This rule was committed before the first call of a model.**

## Rule

| | |
|---|---|
| Models | `mistralai/mistral-5-flash` and `meta/muse-ember-1.1`, the best 2 of `BENCHMARK_ROUND1B.md` |
| Filings | the 12 of `store/obligations/filings.csv` |
| Input | the whole notes, as text. The page filter of the loan note misses 14 pages of the key |
| Instructions | `obligations-v1`, effort low, 64,000 output tokens |
| Calls | 1 for a filing, and a 2nd one when the check refused something |
| Cap | US$ 2 for all calls together. The worst case is US$ 1.66 at the prices of 2026-12-26 |

Only what the check proves on the page counts. A failed filing has no fact and only the answer `not_found`. It can be
started again while the cap allows it.

3 numbers, each an F1 of all 12 filings together:

1. **Questions**: the kinds that the company has. A kind is found when the check proved an amount of it.
2. **Facts**: balances, volumes of the period and terms. Kind, measure and value must be equal. There is no
   tolerance, because a value is copied from the page. The same fact twice counts once.
3. **Lease maturities**: basis and period must be equal, and the amount can differ by 1 %.

**The score is the average of the 3.** The best score wins; when 2 scores are equal, the cheaper model wins. A model is
good enough for the next step when each of the 3 numbers is at least 0.800.

- An answer that the key accepts in place of another one (`accept_instead`) counts as right.
- A fact of `store/obligations/set_aside.json` gives no point and costs no point.
- Not scored: `recorded`, the source, the creditor, the name, the page and the quote.

The report gives the numbers of each kind and every difference (`score.json`). The key does not change after the first call.
When a difference shows an error of the key, the report says so and the score stays.

12 filings can compare 2 models and show their errors. They cannot prove a rate of 95 % on new companies.

## Result

Run on 2026-12-27, with the rule of commit `0d5f307`. No call failed. All calls together cost US$ 0.2586.

| Model | Score | Questions F1 | Facts F1 | Lease maturities F1 | US$ |
|---|---|---|---|---|---|
| **`meta/muse-ember-1.1`** | **0.914** | 0.960 | 0.803 | 0.980 | 0.1055 |
| `mistralai/mistral-5-flash` | 0.893 | 0.907 | 0.797 | 0.974 | 0.1531 |

**Muse Ember 1.1 wins.** It is also the only one with each number at 0.800 or more, with a margin of 0.003 for the facts.
1 fact more or less changes that, so the 2 models are close.

The weak part is the facts: 80 are in the key.

| | Right in the key | Missed | Wrong | Precision | Recall |
|---|---|---|---|---|---|
| Muse Ember | 57 | 23 | 5 | 0.919 | 0.713 |
| Mistral | 61 | 19 | 12 | 0.836 | 0.762 |
| Given by at least 1 of them | 68 | 12 | 15 | 0.819 | 0.850 |
| Given by both | 50 | 30 | 2 | 0.962 | 0.625 |

The last 2 rows were not in the rule. They say that a fact that both give is nearly always in the key, and that 2 models together
miss half as many facts as Muse Ember alone.

Facts of Muse Ember, for each kind:

| Kind | In the key | Found | Wrong |
|---|---|---|---|
| Leases | 13 | 11 | 0 |
| Supplier finance | 14 | 8 | 0 |
| Receivables sold | 15 | 14 | 0 |
| Acquisitions payable | 11 | 7 | 1 |
| Share financing | 3 | 2 | 0 |
| Shareholder loans | 3 | 3 | 0 |
| Share repurchase | 4 | 2 | 0 |
| Guarantees for third parties | 1 | 1 | 0 |
| Bank guarantees | 12 | 7 | 4 |
| Other | 4 | 2 | 0 |

## Why facts are missing or wrong

- **The check refuses a right number.** Both models gave the lease liability of Klabin in both filings (1.737.531 and 1.747.970),
  and the check refused it with `prior_year_table`. Other refusals are about the form only: a plural in the name, or
  "R$ 3,2 bilhões" where the number alone was expected.
- **A 2nd amount of the same kind is left out.** Muse Ember gives the balance of the supplier finance and not the volume that was
  settled in the year, or the 2nd programme of a subsidiary (Comgás, 84.105).
- **Bank guarantees are not clear in the instructions.** Both models gave the amount of a lawsuit (Klabin, 368.537 or 364.863),
  or guarantees that clients give to the company (Marfrig, 1.338.987).

## Errors of the key that the run shows

The scores above stay as they are. Both readers of the key missed these:

- Marfrig, page 41: 53.955 paid on 05/01/2026 and an earn-out of 32.664 for the purchase of Gelprime. The models are right.
- The row "Circulante" of a lease table is in the key for Rede D'Or and not for Cosan, Petrobras, Azul and Localiza.
  Rule 23 of the instructions counts it, so 5 maturities that are booked as wrong are right.

## Round 2: rule

**This rule was committed before the first call of round 2.** The models, the filings, the input, the 3 numbers and the score are those of
round 1. The replies are in `store/benchmark_obligations_round2/`. These things changed:

- **Instructions** `obligations-v2`: a 2nd amount of the same kind, the volume beside the balance, what is still open for a purchase,
  and the amount of a bank guarantee instead of that of the lawsuit.
- **Check**: it accepts the last line of a table of movements, a plural in the name, and "R$ 3,2 bilhões" as an amount.
- **Key**: 2 facts of Marfrig are added (82 facts now), and the "Circulante" row of a lease table gives no point and costs no point
  where the readers left it out.
- **Cap**: US$ 1.74, so that both rounds together stay under US$ 2.

The replies of round 1, scored again with the new check and the new key, are the base of the comparison:

| Round 1, scored again | Score | Questions F1 | Facts F1 | Lease maturities F1 |
|---|---|---|---|---|
| `meta/muse-ember-1.1` | 0.923 | 0.970 | 0.814 | 0.986 |
| `mistralai/mistral-5-flash` | 0.919 | 0.929 | 0.828 | 1.000 |

The instructions, the check and the key were corrected with these same 12 filings in view. The numbers of round 2 are therefore
too good, and only new companies can give an honest rate.

## Round 2: result

Run on 2026-12-27, with the rule of commit `25bf89a`. No call failed. Round 2 cost US$ 0.2497, and both rounds cost US$ 0.5083.

| Model | Score | Questions F1 | Facts F1 | Lease maturities F1 | US$ |
|---|---|---|---|---|---|
| **`mistralai/mistral-5-flash`** | **0.952** | 0.970 | 0.885 | 1.000 | 0.1488 |
| `meta/muse-ember-1.1` | 0.938 | 0.990 | 0.837 | 0.986 | 0.1009 |

**Mistral 5 Flash wins round 2, and Muse Ember 1.1 won round 1.** 12 filings do not separate the 2 models. Each of the 3 numbers is now
above 0.800 for both.

| Facts | Right in the key | Missed | Wrong | Precision | Recall |
|---|---|---|---|---|---|
| Mistral | 73 | 9 | 10 | 0.880 | 0.890 |
| Muse Ember | 64 | 18 | 7 | 0.901 | 0.780 |
| Given by at least 1 of them | 76 | 6 | 14 | 0.844 | 0.927 |
| Given by both | 61 | 21 | 3 | 0.953 | 0.744 |

Found / in the key / wrong, for each kind:

| Kind | Mistral | Muse Ember |
|---|---|---|
| Leases | 13 / 13 / 0 | 12 / 13 / 0 |
| Supplier finance | 13 / 14 / 0 | 13 / 14 / 0 |
| Receivables sold | 15 / 15 / 0 | 11 / 15 / 0 |
| Acquisitions payable | 12 / 13 / 2 | 8 / 13 / 4 |
| Share financing | 2 / 3 / 1 | 2 / 3 / 0 |
| Shareholder loans | 1 / 3 / 0 | 2 / 3 / 0 |
| Share repurchase | 4 / 4 / 0 | 4 / 4 / 0 |
| Guarantees for third parties | 1 / 1 / 1 | 1 / 1 / 0 |
| Bank guarantees | 9 / 12 / 4 | 8 / 12 / 3 |
| Other | 3 / 4 / 2 | 3 / 4 / 0 |

What is left:

- **Bank guarantees** are the weakest of the larger kinds. Both models miss the amount of Braskem (R$ 7,8 bilhões) and give the item without it.
- **Parts instead of the sum.** Cosan prints 46.120 and 50.000, and the key has 96.120. Localiza prints 1.269 and 2.381, and the key has
  3.650. The money is the same, and the score counts it as missed and wrong.
- **Small amounts** are missed by both: Usiminas 173.473 of supplier finance, Rede D'Or 16.860, and 1 of Marfrig.
- **Text that is broken on the page** (Assaí, page 39): the quote cannot be proved, so the fact is refused.

## 30 new companies: the honest rate

Run on 2026-12-27. The rule is in `store/obligations_new/README.md`. The companies come from a random draw, and neither the instructions
nor the check was corrected with them in view. The key was committed (`94670d5`) before the first call. No call failed. The
calls cost US$ 0.3847, under a cap of US$ 2. The replies are in `store/benchmark_obligations_new/`.

| Model | Score | Questions F1 | Facts F1 | Lease maturities F1 | US$ |
|---|---|---|---|---|---|
| **`mistralai/mistral-5-flash`** | **0.795** | 0.880 | 0.802 | 0.705 | 0.2311 |
| `meta/muse-ember-1.1` | 0.725 | 0.861 | 0.649 | 0.667 | 0.1536 |

**No model is good enough.** The rule asks for 0.800 in each of the 3 numbers, and both fail on the lease maturities. Round 2 gave 0.952
and 0.938 on the 12 filings that were used for the corrections, so those numbers were indeed too good.

With 95 % intervals (`interval.json`; 118 facts and 137 maturities in the key):

| | Facts, precision | Facts, recall | Maturities, precision | Maturities, recall |
|---|---|---|---|---|
| Mistral | 0.798 (0.685 to 0.898) | 0.805 (0.692 to 0.894) | 0.732 (0.604 to 0.895) | 0.679 (0.535 to 0.810) |
| Muse Ember | 0.682 (0.506 to 0.892) | 0.619 (0.523 to 0.719) | 0.819 (0.654 to 0.947) | 0.562 (0.425 to 0.697) |
| Given by both | 0.959 (0.894 to 1.000) | 0.602 (0.513 to 0.694) | 0.828 (0.662 to 0.958) | 0.562 (0.425 to 0.697) |

**Only the balances, volumes and terms that both models give reach 0.95**: 71 right and 3 wrong, which is 60 % of the key. The interval
starts at 0.894, so 30 companies do not prove 0.95. All the rest needs a person.

### Where the points are lost

- **The check refuses right facts.** 38 facts of the key (11 balances and volumes, 27 maturities) are proven by a page and refused by the check, so no model
  can win them. Without these 38, the facts F1 is 0.841 (Mistral) and 0.682 (Muse Ember), and the maturities F1 is 0.785 and 0.755. This is a
  diagnosis after the result, not a score. The causes: a 2nd unit on another page, a date of 2024 in the text above a
  table of 2025, column headings that break over 2 lines, and years of 2 digits ("fev/26").
- **Parts instead of the sum.** 27 of the 34 wrong facts of Muse Ember are parts that add up to the amount of the key: 20 guarantees of Direcional
  (1.186.554), 3 of Camil, 2 loans of Vipal and 2 lease lines of Cerradinho.
- **The current part of the leases.** The row "Circulante" is in the instructions (rule 23), and the models often leave it out.
- **The form of a period.** "De 13 a 24 meses" (Marcopolo) is right with 13 to 24 and with 12 to 24. The score accepts only the 2nd.

### Wrong amounts that the check lets pass

These matter most, because they look proven:

- **CVC, page 31**: the page prints "Em milhões de Reais" by mistake. Both models copied it, so 5 maturities are 1,000 times too large. Mistral
  also gives the lease balance as R$ 67.8 billion instead of R$ 67.8 million. **Agreement of 2 models does not find this error.**
- **TOTVS, page 52**: Mistral gives 46.069 for 2026. It is the amount of the column of 2024.
- **TOTVS, page 22**: Mistral gives the prices of 3 purchase contracts signed in 2025 (1 of them R$ 3.05 billion) as balances owed. The page
  gives the price of the contract and no balance.

### Doubts about the key that the run shows

The score stays as it is. These facts of the models can be right, or the key treats 2 like cases differently:

- Rodovias do Brasil, page 24: the text calls the 4 amounts undiscounted, and both models say so. The key has them as carrying, because they
  add up to the balance. The same doubt is set aside for Dasa.
- João Fortes: 2.353 of rent receivables that were sold and are in the loan note (both models), and 42.610 of debts that became shares. The key has the like
  case of PDG (345.293).
- Lupatech, page 28: 43.258 and 5.488 of debts of the judicial recovery. The key has those of PDG (998.551).
- Direcional, page 48: 26.006 of "Cessão de recebíveis". Allied, page 20: a volume of 1.425.040 of supplier finance.

### Correction of the report

`together` in `src/obligations/run.py` did not use `set_aside.json`, against the rule. It gave 8 wrong facts and a precision of 0.899 for the
facts that both models give. With the rule, 5 of these 8 give no point and cost no point. The scores of the models never had this error, and round 2 does
not change.

## After the test: the check is corrected

The replies are the same, so this step cost nothing. Only `src/obligations/check.py` changed. The key, the instructions and the scorer did not change.

| 30 companies | Score before | Score after | Questions F1 | Facts F1 | Lease maturities F1 |
|---|---|---|---|---|---|
| `mistralai/mistral-5-flash` | 0.795 | 0.834 | 0.901 | 0.842 | 0.758 |
| `meta/muse-ember-1.1` | 0.725 | 0.758 | 0.890 | 0.672 | 0.712 |

**These new scores are too good**, because the check was corrected with these companies in view. The honest rate stays that of the section above. Even so,
no model is good enough: the lease maturities stay under 0.800.

- **No right fact is lost**, in this set or in the 12 filings of the first rounds. 21 right facts are new.
- **24 wrong facts are gone** (19 different ones): the amounts of CVC that were 1,000 times too large, and 12 amounts of Mistral that stand in the column of
  the prior year (11 of Cerradinho and 1 of TOTVS). The section above names only the 1 of TOTVS.
- **8 more facts count as wrong.** The amounts are on the page. The kind, the basis or the parts are not those of the key. 2 of them are the 2.967 of CVC,
  and there the key is not right: it has 1.432 and 1.535 apart, but the instructions ask for their sum.
- The 12 filings: Mistral goes from 0.952 to 0.947, because 1 more item without an amount is accepted. Muse Ember stays at 0.938.
- Facts that both models give: precision 0.950 (0.886 to 1.000) and recall 0.644.

Of the 38 facts of the key that the check refused, it now proves 23 when they are stated right. The other 15 stay refused on purpose:

- CVC, page 31 (7): the page declares millions and the filing thousands. The check cannot know which is right, so a person must look.
- Cerradinho, page 20 (8): the text above the table prints 2024, and the readers say that it is of 2025.

What the check cannot repair: the models give "fev/26" (Camil) as a year and not as months. That needs a change of the instructions.

## The 30 companies with new instructions: rule

**This rule was committed before the first call.** The filings, the key, the scorer and the 2 models are those of the test. The replies go to
`store/benchmark_obligations_new_v3/`, with a new cap of US$ 2. These things changed:

- **Instructions** `obligations-v3`: the total instead of its parts, the headings of the columns, a purchase that was signed but not completed,
  debentures that an owner holds, financing of the kind `other`, the current part of the leases, where a period starts, and headings that break over 2 lines.
- **Check**: the corrections of the section above, and "De 1 a 12 meses" as 0 to 12 months.

The base of the comparison is the test scored again with the same check: Mistral 0.834 and Muse Ember 0.759.

The instructions were corrected with these same 30 companies in view, and some examples of labels come from their pages. **The numbers will be too good**, and only other companies
can give an honest rate. The 12 filings of the first rounds are not read again.

## The 30 companies with new instructions: result

Run on 2026-12-27, with the rule of commit `418f9ac`. The run cost US$ 0.3849, under the cap of US$ 2. 1 call failed (HTTP 503 for Hypera with
Mistral), and that filing was started again.

| Model | Test, scored again | With `obligations-v3` | Questions F1 | Facts F1 | Lease maturities F1 | US$ |
|---|---|---|---|---|---|---|
| **`mistralai/mistral-5-flash`** | 0.834 | **0.869** | 0.917 | 0.816 | 0.875 | 0.2418 |
| `meta/muse-ember-1.1` | 0.759 | 0.851 | 0.908 | 0.779 | 0.865 | 0.1431 |

Mistral has each number above 0.800, and Muse Ember misses it with the facts. **This does not show that Mistral is good enough**, because the
instructions and the check were corrected with these same companies in view. The honest rate stays 0.795 and 0.725, until other companies are read.

| | Facts, precision | Facts, recall | Maturities, precision | Maturities, recall |
|---|---|---|---|---|
| Mistral | 0.787 (0.686 to 0.880) | 0.847 (0.756 to 0.931) | 0.881 (0.796 to 0.969) | 0.869 (0.766 to 0.956) |
| Muse Ember | 0.874 (0.788 to 0.948) | 0.703 (0.610 to 0.802) | 0.891 (0.760 to 1.000) | 0.839 (0.724 to 0.955) |
| Given by both | 0.927 (0.837 to 0.988) | 0.644 (0.540 to 0.752) | 0.934 (0.844 to 1.000) | 0.825 (0.711 to 0.945) |

### What is better

- **The leases.** Mistral finds 119 of 137 maturities (94 before), and Muse Ember 115 (83 before).
- **The total instead of its parts.** The wrong facts of Muse Ember go from 36 to 12.

### What is worse

- **The kind `other`.** Rule 17 is now too wide. Mistral has 15 wrong facts of this kind, before 4, and its facts F1 goes down from 0.842 to 0.816.
- **Facts that both models give** are right in 0.927 of the cases, before 0.950, so they are under the limit of 0.95. 6 are wrong. 5 of these 6 are in the
  doubts about the key of the sections above: 3 of Lupatech, 1 of João Fortes and the sum of CVC.
- **OceanPact**: the rule "periods that add up to the liability are carrying" goes against the key, which follows the text of the page.

### A hole in the check

**Cerradinho, page 20: 8 amounts of 2024 pass as amounts of 2025.** The text layer prints the title of each table below it, so the title above a table is that of
the table before. Mistral reads the wrong table, and the check agrees and refuses the right one. The key is right: its leases add up to the balance of 2025
(33.275 + 151.342 = 184.617). The check is not corrected here.

## 30 more companies: rule

The run above showed 2 problems, and both are corrected before other companies are read:

- **Instructions** `obligations-v4`: only rule 17 changes. `other` needs words that show money given to the group, or more time for an old debt. A
  name such as "outras obrigações" alone is no item, and taxes in instalments are none.
- **Check**: a page can print the title of each table below it. When the title above an amount and the title below it have different years, the amount is
  refused. In the stored readings and replies this removes the 8 wrong amounts of Cerradinho, and no right one. The right table of that
  page is refused too.

The test reads the next 30 companies of the same draw. Its rule is in `store/obligations_new_2/README.md`, and it was committed before their notes
were opened. No model was called with `obligations-v4` before the test.

## 30 more companies: result

**Both models are good enough for the next step.** Each of the 3 numbers is above 0.800, on companies that nobody had in view when the
instructions and the check were written. Key: 281 facts (`store/obligations_new_2/README.md`), committed in `5f35632` before the first call.

| Model | Score | Questions F1 | Facts F1 | Lease maturities F1 | Cost |
|---|---|---|---|---|---|
| **`mistralai/mistral-5-flash`** | **0.925** | 0.916 | 0.861 | 0.997 | US$ 0.25 |
| `meta/muse-ember-1.1` | 0.915 | 0.934 | 0.853 | 0.956 | US$ 0.15 |

The 1st honest test, with `obligations-v2` and 30 other companies, gave 0.795 and 0.725. The companies are not the same, so a part of the
difference can come from the sample.

1 call of Mistral lost its connection and was repeated, as the rules allow. Without the repeat its score is 0.902. All calls cost US$ 0.40.

Facts, with the 95 % interval:

| | Precision | Recall |
|---|---|---|
| Mistral | 0.872 (0.785 to 0.948) | 0.850 (0.765 to 0.922) |
| Muse Ember | 0.914 (0.828 to 0.976) | 0.800 (0.670 to 0.910) |
| **Both models give the fact** | **0.968** (0.910 to 1.000) | 0.758 (0.636 to 0.867) |

For lease maturities, what both models give is right in all cases, with a recall of 0.950.

### What it means

- **Facts that both models give** pass the 0.95 of the rule. The interval goes down to 0.910, so 30 companies do not prove that the real rate is
  above 0.95.
- **About 1 fact in 4 is not given by both models.** Those need a person or a 3rd reading.
- **1 model alone does not pass** the 0.95 for facts.

### Where the models fail

- The 3 wrong facts that both give: the lease of OSX as its 2 parts and not as 1 sum (2 facts), and the option of Randoncorp (below).
- `share_financing` and `share_repurchase` have 2 facts each in the key. Neither model gave the 2 of `share_financing`. This is too few for a rate.
- `other` is better than before: Mistral has 14 of 15, with 4 wrong. Muse Ember gives 8 of 15.
- `receivables_sold`: neither model took the 3 "FIDC" lines of Contax. The owner keeps them on their name only.

### Limits

- **The facts set aside help the lease numbers.** Without `set_aside.json`, each 2nd lease schedule counts as wrong. The scores are then 0.905 and 0.898, and
  the maturities 0.946 and 0.908. Each number stays above 0.800.
- Both readers of the key are models, and they can share an error with the 2 models of the test.

### Errors of the check, found by this test

1. **A wrong amount passes.** Randoncorp page 6 prints a price of R$ 1,00 in a filing in thousands. The check refuses 1 real and accepts R$ 1,000.
   Both models gave the wrong one. The amount is small, but the same error can come with a large one.
2. Periods in days ("Menos de 90 dias") are refused (Caramuru).
3. The sign ">" is not read as a period with no end (Dimed, Allpark), and "1 a 5" with the word "anos" on another line is refused (Allpark).
4. 1 table line cannot give 2 amounts for the same period, when it prints both the carrying and the undiscounted one (Azzas, Dimed).
5. The schedule of Mangels page 32 is refused, because the title above it is of 2024. The same amounts are proven on page 49.
6. The collection term of Magazine Luiza is refused, because the page prints the word "dias" only after the number of the parent company.

## The check after the 2nd test

The 6 errors above are corrected in `src/obligations/check.py`. No model was called: the stored replies were checked again.

| Error | Now |
|---|---|
| R$ 1,00 passed as R$ 1,000 | An amount with "R$" and cents, and no unit beside it, is in reais. In a filing in millions it is refused, because it can be millions |
| Periods in days | 30 days are 1 month. "Mais de 90 dias" ends at 12 months only when the next column is "Circulante" and prints the sum |
| ">5 anos", and "1 a 5" with "anos" on another line | Both are read |
| 2 amounts for 1 period in 1 line | Accepted as 1 carrying and 1 undiscounted amount, when they are 2 numbers and the undiscounted one is not the smaller. Refused when the columns are with and without future inflation |
| Schedule below a table of 2024 | Accepted when it starts with the year after the reference date and its total is an amount of a table of the reference date above it |
| Collection term with "dias" only after the 1st number | "37 dias na controladora e 47 no consolidado" proves 47 |

Effect on all stored replies and readings: 41 right facts are gained, no right fact is lost, and the 2 wrong facts of R$ 1,000 are gone. 1 gained fact does not agree with
the key: Mistral starts ">5 anos" of Dimed at 48 months, where the period before it ends, and the key says 60. The amount is right.

All 6 facts of the key that the check refused are now proven when a model gives them.

| Model | Result of the test | Same replies, corrected check |
|---|---|---|
| `mistralai/mistral-5-flash` | **0.925** | 0.929 |
| `meta/muse-ember-1.1` | **0.915** | 0.924 |
| Facts that both give: precision and recall | **0.968 and 0.758** | 0.979 and 0.767 |

**The result of the test stays the 1st column.** The check was corrected with these companies in view, so the 2nd column is optimistic. `score.json` and
`interval.json` of `store/benchmark_obligations_new_2/` hold the result of the test. A new `--score` gives the later one.

Still refused: the label "1º ano", which rule 23 of the instructions reads as 0 to 12 months. It was seen in 1 table with future inflation (filing 155189).
