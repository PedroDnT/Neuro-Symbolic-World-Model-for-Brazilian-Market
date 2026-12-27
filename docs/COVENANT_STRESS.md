# Do the covenant levels of the trustee reports help the stress test?

Test approved by the owner on 2026-12-27.

## Rules fixed before the calculation

What was known when these rules were written: the covenant limits and levels of the 8 companies. Not yet calculated: their leverage from the balance sheet, their foreign-currency debt and the result of any shock.

- **Sample:** the 8 companies of `store/linked/trustee` with a net debt to EBITDA covenant and a level at 2025-12-31. The other companies of the 50 reports have no comparable number.
- **Level used:** for each company and ratio, the row with the least headroom at 2025-12-31.
- **Headroom:** `1 - level / limit` for a ceiling, `1 - limit / level` for a floor.
- **Shocks,** each alone:
  1. EBITDA falls 25 %.
  2. The dollar rises 30 % on the foreign-currency debt that no swap covers.
  3. The rate rises 5 points on all net debt. Only for the companies with an interest coverage covenant. This is an upper bound.
- **The covenants help if** at least 1 company breaks its limit in a shock, **or** the rank correlation between headroom and the leverage from the balance sheet is below 0.8 (the covenants put the companies in another order).
- **They do not help if** no company breaks and the correlation is 0.8 or more.

With 8 companies this is a signal, not a proof.
