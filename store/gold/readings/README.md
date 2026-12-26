# The 2 readings of the round-1 pages

These files are the first step of the answer key of the extraction benchmark. 2 readers read the
stored pages of each company, each one alone. Where they agree, the answer is taken. Where they do
not agree, the owner decides from the source.

- **Reader A** reads the text layer of the pages (`"channel": "text"`).
- **Reader B** reads the images of the same pages (`"channel": "image"`).
- No reader sees the answer of a model, or the other reading, or the comparison.
- Both answer the question that the models get: the rules are `INSTRUCTIONS` in
  `src/extraction_v2/schemas.py`, and the fields are the fields of `Extraction` in the same file.

## Files

| File | What it is | Written by |
|---|---|---|
| `<cd_cvm>/A.json`, `<cd_cvm>/B.json` | 1 reading of 1 company | the reader |
| `<cd_cvm>/comparison.json` | what agrees and what does not, for 1 company | `compare` |
| `disagreements.json` | the questions for the owner, for all companies | `compare` |

Do not edit the files of `compare`. They are made again from the readings, always the same.

## Commands

```bash
python -m src.benchmark.readings pages <cd_cvm> --channel text     # reader A: the text of the pages
python -m src.benchmark.readings pages <cd_cvm> --channel image    # reader B: the paths of the images
python -m src.benchmark.readings check store/gold/readings/<cd_cvm>/A.json
python -m src.benchmark.readings find <cd_cvm> <page> 1.234.567    # reader B: the text line with this number
python -m src.benchmark.readings compare
python -m src.benchmark.readings report
```

The images are in the cache. `ROUND1_CACHE` names the cache directory when it is not `.cache/pages`.

## A reading

```json
{
 "reader": "B", "channel": "image", "cd_cvm": 7, "id_doc": 70, "pages": [10, 12, 14],
 "debt_lines": [
  {"page": 10, "quote": "Banco Alfa CDI + 1,50% 1.000 900",
   "instrument": null, "lender": "Banco Alfa", "stated_rate": "CDI + 1,50%", "indexer": "CDI", "currency": "BRL",
   "swapped_to_cdi": false, "amounts": ["1.000"], "unit": "thousand", "unit_as_written": "em milhares de reais",
   "note": "The page prints 2 rates for this bank.", "picture_only": false}
 ],
 "maturity_buckets": [
  {"page": 12, "quote": "2028 em diante 3.500",
   "period_label": "2028 em diante", "period_basis": "calendar", "first_year": "2028",
   "starts_after_first_year": false, "last_year": null, "from_months": null, "to_months": null,
   "amount_basis": "carrying", "includes_leases": false, "amounts": ["3.500"], "printed_as_outflow": false,
   "unit": "thousand", "unit_as_written": "em milhares de reais"}
 ],
 "covenants": [
  {"page": 14, "quote": "Dívida líquida / EBITDA menor ou igual a 3,50 nas debêntures da 1ª emissão",
   "metric": "net_debt_to_ebitda", "metric_as_written": "Dívida líquida / EBITDA", "comparator": "<=",
   "threshold": "3,50", "current_level": null, "level_unit": "times", "unit": null, "unit_as_written": null,
   "test_frequency": "not_stated", "instrument": "debêntures da 1ª emissão", "compliance_status": "not_stated"}
 ]
}
```

- `pages` lists every page that was read. It must be all the stored pages of the company.
- Every field of `Extraction` must be there. Only the 2 fields that a reading adds can be left out:
  - `note`: a doubt of the reader, in 1 sentence. The owner sees it.
  - `picture_only`: true when the text layer does not print the numbers, because the table is a
    picture. Only reader B can use it.
- Copy numbers as strings, as printed. Never compute one: the code does it.
- A list with no item is `[]`.

## The check

`check` uses the check of the extractor (`src/extraction_v2/check.py`), so an accepted item gets the
values that the same answer of a model gets. It lists every problem with its item, for example
`debt_lines[3]` (the first one is 0), and the reason. Correct the file and run it again. `compare` refuses
a reading with a problem. A line that starts with `warning` is only a sign to look again.

- **Reader B:** the text layer can order the cells of a row in another way than the image. Run `find` with
  the numbers of the row, and copy the line that it prints into `quote`. When it prints no such row, and the
  image shows the number clearly, set `picture_only` to true. Then `quote` is the row as the image shows
  it. For a covenant it must also hold the words that give the direction. When the page prints a limit and no
  direction, `comparator` is `not_stated`.
- **Never change an answer only to pass the check.** When the page proves an item and the check still
  refuses it, leave the item out and report it. A model cannot give this item either, because its answer
  goes through the same check.

## The comparison

Only the fields that the benchmark scores are compared. They are in `values`, calculated by code:

| Table | Scored fields |
|---|---|
| `debt_line` | `amount` in reais, `indexer` |
| `maturity_bucket` | `amount_basis`, `period`, `amount` in reais |
| `covenant` | `metric`, `comparator`, `threshold` with its unit |

`period` is `2027`, `2032-2036`, `2040-` (no end) or `months 12-24`.

`comparison.json` holds:

- `A_sha256`, `B_sha256`: the readings that were compared. When a reading changes, `compare` must run again.
- `agreed`: pairs that are equal in all the scored fields, also when they come from 2 pages.
- `disagreements`: 1 entry for each difference, with `id`, `group`, `page`, `kind`, `fields` (the scored
  fields that are not equal), and both sides `A` and `B` (null when that reader gives nothing). Each side
  has the `index` in the reading, the `values`, and the whole `item` with its quote and its note.
- `groups`: 1 entry for each **question for the owner**. Every disagreement is in exactly 1 group.
- `small_differences`: differences in the fields that are not scored. They do not go to the owner.

| `kind` | Meaning |
|---|---|
| `only_in_A`, `only_in_B` | only 1 reader gives the item, or the whole schedule |
| `different_value` | the same line, period or covenant, with another value |
| `different_table` | the same debt from 2 tables, or as a total and its parts |
| `other_basis` | the same schedule with another `amount_basis` |
| `picture_only` | of a group only: reader B read it in a picture, and A could not see it |

2 tables are taken for the same debt when 1 item of them fits, or when their sums differ by 25 % or less.
This is a guess to save questions, so the owner can also decide item by item.

An `id` stays the same when the order of the items, a note or a field that is not scored changes. It changes
when the page, the quote or a scored value changes, so an old decision never goes to a new question. The id
of a group changes when 1 of its disagreements changes.

`disagreements.json` holds `companies` (those that were compared), and the `groups` and `disagreements` of all of them.

`report` prints the counts, and the sum of the debt lines of each reader against the debt that the
company filed. A sum far from it can show a missed table or a table that is counted twice.
