# Trustee annual reports: what a fact is, and how it is scored

These rules were committed before any gold report was read and before any reader was written.
They are the same for the 2 independent readers of the gold set and for the code.

## What to read

Read only facts about the issue or issues that the report is about. Its cover names them. One file can hold
many reports, one after the other: read each one. Leave out the list of other issues of the same issuer
or group ("outras emissões"), also when it prints ratings or covenants.

A document that is not an annual report of a trustee has no facts: give the state and the reason.

## Kinds of fact

1. `instrument`: 1 for each series of the issue. `asset_code` and `isin` as printed, `issue` and `series` as
   digits ("ÚNICA" is "1"). A series with no printed asset code is listed with a null code.
2. `covenant_test`: 1 for each asset code, metric and tested period of the report.
   - A covenant of the whole issue holds for each of its series: 1 row for each asset code.
   - `metric_as_written`: the name as printed, line breaks as 1 space. `metric`: net_debt_to_ebitda,
     ebitda_to_interest, current_ratio, debt_to_equity, equity, cash or other.
   - `comparator`: <=, <, >=, >, or not_stated. "=>" is >=. Never take a direction from general knowledge.
   - `limit_value`, `level`: numbers as printed; `level_unit`: times, percent or reais.
   - `period_end`: the last day of the tested period (a column "MARÇO" of the report of 2025 is 2025-03-31).
   - `result_as_printed`: for example Atendido. Never computed.
   - `index_owner`: issuer or guarantor when the document says it for the table, else not_stated.
   - A cell that says that the figures had not arrived is `not_received`, with its limit when printed.
   - A cell that says that the test does not apply gives no row.
   - The parts of a ratio (net debt or EBITDA in reais) are not covenants.
3. `rating_claim`: the rating in force, 1 for each asset code and agency. `grade` as printed, `agency` as
   printed, `rating_date` when printed for that grade. A rating of the issuer as a company, printed as such, has
   no asset code. Old ratings in a history are left out when the report marks the one in force.
4. States for an asset code with no fact: covenant `no_covenant` (the report says that there is none) or
   `not_in_document` (it does not say, or it sends the reader to a site); rating `no_rating` or `not_stated`.

Each fact has the page (1 is the first page of the file) and a quote copied from the text of that page, at most
300 characters. A fact that is only in a picture is marked `"picture": true` and has no quote.

## How it is scored

- A fact is matched by its key: the report and asset code, plus metric and `period_end` for a covenant, plus the
  agency for a rating. Two metrics of the kind `other` are matched by their printed name.
- A matched fact is right only when all of these are equal: instrument: ISIN, issue, series; covenant: state,
  comparator, limit, level, unit; rating: grade and rating date. Spaces and letter case do not count.
- Precision = right facts / facts that the code gives. A fact that the gold does not have is wrong.
- Recall = right facts / facts of the gold. Facts marked `picture` are counted apart.
- `no_covenant` and `not_received` rows count as facts. `not_in_document`, `not_stated` and `unknown_layout` do
  not; their agreement is printed apart.
- `result_as_printed`, `index_owner` and `breach_condition` are printed apart, and are not in the precision.
- The precision is printed for all facts, for each kind and for each trustee. The pass rule is on all facts:
  at least 0.95. A repeated table makes many equal cells, so the share of reports with no wrong fact is
  printed too.
- The code is not changed after the first score on the gold set. A second score after a change is not a test
  of this set, and must say so.
