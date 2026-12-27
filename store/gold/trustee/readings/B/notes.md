# Notes of gold reader B

Values come from the page images. No difference between an image and the page text was found: each quote was built from the image values and is on its page.

## Choices for all reports
- `state` of a row with a fact is "read" (order of the coordinator).
- `limit_value` and `level` are JSON numbers: 3,490 is 3.49; 75% is 75 with `level_unit` percent. For the ratios no unit is printed; I wrote "times".
- A footnote asterisk after the name of a metric is not part of `metric_as_written` (018821IPE300420260116793130-68_1 p4, "EBITDA Ajustado*"; 018821IPE300420260122467911-78_1 p6, "EBITDA*"). The quote keeps it.
- Pentágono, item 6 "Não aplicável." = `no_covenant`. Rating "N/A" (Pentágono) and "Não há." (Oliveira Trust) = `no_rating`.
- Pentágono, `index_owner`: "issuer" when the name of the issuer is printed above the table (Energisa, SIMPAR). With no name above it: "not_stated" (Motiva, Sabesp).
- A covenant of the issue is given for each series, also for a series that matured, was redeemed or has 0 in circulation.
- Pentágono prints a note that the figures of December are still in validation by the trustee. The rows are kept as read.

## Doubts by report
- 004030IPE300420260197700639-98_1 p2 and 004030IPE300420260151885213-96_1 p3 (CSN): the column is only "2025"; I chose 2025-12-31. The result is "Ok". The heading says "DO EMISSOR", so `index_owner` is issuer.
- 004030IPE300420260151885213-96_1 p2: the agency of series 1 is printed "Fitch Rating" with no s; copied as printed. ISIN "Não há" = null (the same in the other CSN report).
- 004030IPE300420260182651862-04_1 (Vórtx): no asset code is printed = null. p6 sends the reader to the site = `not_in_document`. No rating = `not_stated`.
- 015253IPE311220250148190996-60_1: the months and "Energisa S.A." are at the end of p4 and the values are on p5; page 5 is used.
- 015253IPE311220250191876408-53_1 (ENGIA3): this is a closure report ("Relatório de encerramento"), issue matured on 25/08/2025, with the page header "Relatório Anual". I chose `is_annual_report` true, kept the instrument, and gave `not_in_document` and `not_stated`. If a closure report is not an annual report, the instrument must go.
- 014443IPE300420260129776204-61_1 (Sabesp 28): series 1 matured in 2024 and series 2 was redeemed on 21/11/2025. All 4 periods are given for the 3 series. The tests after these dates can be disputed.
- 018821IPE300420260122467911-78_1 (Motiva 14): series 1 has 0 in circulation; its December row is kept.
- 014443IPE300420260118098262-76_1 p3, p5: the grade is printed "AAA. (bra)" with a dot; copied as printed.
- 015253IPE311220250168322083-62_1 p3: the grade is printed "AAA (bra)" with a space.
- 004170IPE300420260140013730-16_1 (Vale, GDC): p9-10 have general indicators with no limit, and item 15 on contract clauses prints only the premium payments. I chose `not_in_document`, not `no_covenant`. The ISIN and the code are printed with a full stop after them; it is left out.
- 012653IPE290420260110383679-22_1 (Klabin CPR-F): no covenant section = `not_in_document`.
- 014443IPE300420260131658933-05_1 (Sabesp 26, Trustee DTVM): the names of the ratios are fractions on p8-9; I wrote them with " / ". The table on p9 calls them (1)/(2), (2)/(3), (4)/(5). Columns "1ITR" to "4ITR" = the 4 quarter ends of 2025. No result is printed for a test = null. The page says "obrigações da Emissora", so `index_owner` is issuer. The rating is for the issue, so it is given for each series; the date is the column "Última Alteração" (31/07/2025), and the present and the former grade are both brAAA.
- `breach_condition` is given only for the 2 Motiva reports, from the note under the table.
