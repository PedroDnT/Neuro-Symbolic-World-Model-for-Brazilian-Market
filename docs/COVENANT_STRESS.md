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

## Result

By the rules above, **the covenants help**. Run: `python -m src.evaluation.covenant_stress`.

| Company | Headroom | Leverage from the balance sheet | Level in the report / limit (net debt to EBITDA) | EBITDA -25 % | Dollar +30 % | Rate +5 points |
| --- | --- | --- | --- | --- | --- | --- |
| Energisa | 13 % | 3.84 | 3.48 / 4.0 | **breaks** | 13 % | |
| Neoenergia | 17 % | 3.39 | 3.33 / 4.0 | **breaks** | 17 % | |
| CSN | 22 % | 4.22 | 3.49 / 4.5 | **breaks** | 6 % | |
| Motiva | 31 % | 3.33 | 3.10 / 4.5 | 8 % | 31 % | |
| Simpar | 35 % | 3.50 | 2.00 / 3.5 | 14 % | 43 % | 1 % |
| Equatorial | 42 % | 4.04 | 2.60 / 4.5 | 23 % | 42 % | |
| Localiza | 44 % | 2.40 | 2.25 / 4.0 | 25 % | 44 % | 33 % |
| Sabesp | 47 % | 1.88 | 1.87 / 3.5 | 29 % | 44 % | 58 % |

The shock columns show the headroom that is left. The rank correlation between headroom and leverage is 0.55.

- **The order changes.** CSN has the highest leverage, but Energisa and Neoenergia are nearer to their limits. Equatorial has the second highest leverage and much headroom.
- **The deed does not measure the balance sheet leverage.** Sabesp agrees (1.88 and 1.87). Simpar does not (3.50 and 2.00), nor does Equatorial (4.04 and 2.60).
- **The dollar moves few of them.** Most dollar debt has a swap. Only CSN (breaks at about +42 %) and Sabesp (far from a breach) have a part without one.
- **Simpar is at its limit if the rate rises 5 points** (1 % left), as an upper bound.

## What this does not show

- 8 companies. The correlation has a wide error, and 1 company can move it.
- The rule was easy to pass: any company with less than 25 % headroom breaks in the EBITDA shock.
- Each December level is from the report. The trustee was still to check some of them.
- The shocks move the reported level in the same proportion as the balance sheet. The definitions of the deeds differ.
- The foreign-currency amounts were read by hand. See `src/evaluation/covenant_inputs.json`. No person checked them.
- A breach of a covenant is not a default. The deed can allow a waiver.
