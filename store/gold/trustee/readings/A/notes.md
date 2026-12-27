# Notes of gold reader A

All pages were read as text. For reports of the same issuer (Energisa, Cosan, Motiva), 1 report was read in full. The others were read as a
line difference against it, plus their own section 2 (series and rating) and section 6 (covenants).
Tables checked again with `pdftotext -layout`: 004030...885213-96 p1-3; 004030...700639-98 p2; 012653...383679-22 p1; the covenant page of each
Energisa, Motiva, Sabesp and Simpar report; 014443...658933-05 p8-9. The order in the text was confirmed in each.

## Doubts and choices
1. Rating printed "N/A" (015253...190996-60 p2-3; 019836...372070-86 p2; 019836...102270-20 p2-3): `no_rating`, as for "Não há". The other
   reading is `not_stated`.
2. Section 6 "Não aplicável." (012653...485022-68 p4; 014443...098262-76 p7; 019836...175100-56 p5; ...372070-86 p4; ...698760-81 p4;
   ...102270-20 p5): `no_covenant`.
3. 012653...383679-22 (Klabin CPR): no section on indices at all: `not_in_document`. ISINs and codes are printed (p1).
4. 004030...651862-04 (Vórtx, CSN 13th): the code of the 13th issue is not in the text. The code CSNAA2 on p7 is of the 12th issue, in the list
   of other issues, and is not used. Section 1.2 on p3 (data of the issue) is empty in the text; the page was rendered: it is empty there too, with no picture.
   Covenants: p6 sends to the site: `not_in_document`. Rating: `not_stated`.
5. 004170...013730-16 (GDC, Vale): the section on contractual indicators (p10) prints premiums only. It does not say that there is no
   covenant: `not_in_document`. The ratios on p9-10 have no limit and are not covenants. No rating: `not_stated`.
6. 015253...876408-53 (Energisa 13th): closing report of a matured issue. Kept as is_annual_report = true, because its title is the annual
   report of 2025. No covenant or rating section: `not_in_document`, `not_stated`.
7. 004030...885213-96 (CSN 14th) p2: series 1 AAA(bra) "Fitch Rating" of 07/08/2024 and series 2 BB- "Fitch Ratings" of 04/08/2025 are very
   different for 1 issue, but it is what is printed. The agency of series 1 is kept without "s", so an exact match of agency names
   could fail. Series 3 "Não há": `no_rating`.
8. ISIN "Não há" (CSN) is null. No Pentágono report prints an ISIN.
9. 014443...658933-05 (Trustee DTVM, Sabesp 26th): the rating is for the issue, so 1 row for each series. The date is the column "Última
   Alteração" (31/07/2025), though current and former grades are equal. The formulas on p8-9 use mathematical letters; the names are written
   with normal letters. The quarter columns are 1ITR to 4ITR. No result is printed: null. The third ratio is `other`, in percent (limit 75;
   levels 143.75, 148.83, 97.42, 105.39). Its name is written "Receita Operacional Líquida Período 1 / Receita Operacional Líquida Período 2".
10. Motiva (018821...793130-68 p4; ...467911-78 p6): March, June and September are "N/A": no row. The asterisk at the end of the metric name is a
    footnote mark and is left out. The footnote is the `breach_condition`; it is on the same page.
11. 015253...322083-62 (Energisa 24th) p4: "N/A" for March and June (confirmed in the layout): no row.
12. 015253...013119-21 (Energisa 11th): limit 4.00; the other Energisa issues have 4.25.
13. Footnote "covenant(s) ... em processo de validação" for December: the value is printed, so the row is `stated`. The footnote is not a
    breach condition.
14. `index_owner`: issuer when the name of the issuer is above the table (Energisa, Simpar), the heading says "DO EMISSOR" (CSN) or the text
    says "da Emissora" (Sabesp 26th). Else `not_stated` (Motiva, Sabesp 28th and 33rd).
15. Metric names: "Dívida Financeira Líquida/ EBITDA (Ajustado, Adicionado)" is net_debt_to_ebitda. "EBITDA Adicionado/ Despesa Líquida
    Financeira" (Simpar) is ebitda_to_interest, though its divisor is net financial expense. `Limite>= 2,0` (June) has a space in the page.
16. Grades kept as printed: "AAA. (bra)" (Sabesp 37th), "AAA (bra)" (Energisa 24th), "AAA(bra)" in the others.
17. Series with no units left (Sabesp 28th series 1 and 2; Motiva 14th series 1) keep their covenant and rating rows: the report prints them for
    the issue and for the series. The rules do not say what to do with a redeemed series.
18. 014443...658933-05 p1-2: the page foot says "Abril 2025", but the report is of 2025 and signed in April 2026. Periods are of 2025.
19. The state of a row with a fact is written `stated`; the instructions do not name it.
