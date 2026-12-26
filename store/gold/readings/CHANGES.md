# Changes to the readings after the readers finished

The commit "the 2 readings of 25 companies as the readers wrote them" holds the first state. The readers saw neither the
other reading nor these changes. The same change was made in both readings.

1. **Refused items came back.** The check refused true items that both readers had found and written down as left out: headings
   broken over 2 lines (24821, 4820), lines with 2 indexers or a basket of currencies (24821, 25003, 4170), a limit printed with a
   dot (28142) and limits with no printed direction (27642, 20788). Check version 3 accepts them. Each reader's own item moved
   from `store/gold/omitted/` to its reading.
2. **12653 (rates printed after swaps).** Rule 12 of debt-v2.4 takes the indexer that the line prints. 6 debt lines of page 57 changed in
   both readings: 4 were left out before, and 2 had the contract indexer of another page. So for this company the
   indexer is the one after the swap.
3. **Page with the unit.** The store got 1 page more for 15253, 17329, 18660, 18821 and 2437. The main session read these 5 pages: they hold
   no debt line, schedule or covenant. Their numbers were added to `pages`.
4. **18660, page 72.** A related-party loan of the pilot reading B left the reading (rule 11 of debt-v2.3).
