# 12 agreed items to check by eye

Both readers gave these items, so nobody looked at them again. Open the PDF at the page, find the quote,
and compare it with the line "Gold". The page is counted from 1 in the PDF file of the notes, as in
the store. They were chosen by the lowest SHA-256 of the item ids, from different companies when
possible, not by their content. Do not write in this file: the check compares it with a fresh build.

## 1. NEOENERGIA S.A. (15539), page 70: debt line

- Quote: `Indexados a taxas fixas 780 2.366 - -`
- Gold: R$ 780,000,000, indexer OTHER_FX
- Id: `15539-debt_line-9d3be64b1755`

## 2. ENGIE BRASIL ENERGIA S.A. (17329), page 67: debt line

- Quote: `BNDES - TJLP + 1,86% Mensal Mensal 05.2031 299.069`
- Gold: R$ 299,069,000, indexer TJLP_TLP
- Id: `17329-debt_line-28e94bd32dee`

## 3. ENERGISA S.A. (15253), page 70: debt line

- Quote: `BNDES - 23.2.0333-1 174.645 88.013 IPCA + 5.48% + 1.50%`
- Gold: R$ 174,645,000, indexer IPCA
- Id: `15253-debt_line-a36b230e0624`

## 4. PETROLEO BRASILEIRO S.A. PETROBRAS (9512), page 94: debt line

- Quote: `Indexados a taxas fixas 1.551 3.735 5.725 3.107 7.359 47.616 69.093`
- Gold: R$ 69,093,000,000, indexer USD
- Id: `9512-debt_line-c03e3a488bbd`

## 5. LOCALIZA RENT A CAR S.A. (19739), page 46: debt line

- Quote: `Localiza Debêntures - 41ª Emissão 12/2031 IPCA + 8,8670% (a) 700.000 2031 Localiza Fleet 768.324 664.233 768.324 664.233`
- Gold: R$ 768,324,000, indexer IPCA
- Id: `19739-debt_line-ef7af07c9bd1`

## 6. SIMPAR S.A. (25003), page 42: debt line

- Quote: `Notas comerciais 17,96% CDI + spread dez-30 Real - - 2.082.869 2.275.358`
- Gold: R$ 2,082,869,000, indexer CDI
- Id: `25003-debt_line-66d3959771a7`

## 7. AXIA ENERGIA S.A. (2437), page 79: maturity bucket

- Quote: `Empréstimos, financiamentos e debêntures 13.204.167 17.295.202 33.703.903 40.598.177 104.801.449`
- Gold: R$ 13,204,167,000 due from 0 to 12 (months after the balance date), cash flows with future interest
- Id: `2437-maturity_bucket-413e76421a06`

## 8. REDE D'OR SÃO LUIZ S.A. (24821), page 130: maturity bucket

- Quote: `Empréstimos, financiamentos e debêntures 1.779.835 3.724.762 19.036.328 29.525.767 54.066.692`
- Gold: R$ 19,036,328,000 due from 24 to 60 (months after the balance date), cash flows with future interest
- Id: `24821-maturity_bucket-e577cc5627a3`

## 9. MOTIVA INFRAESTRUTURA DE MOBILIDADE S.A. (18821), page 84: maturity bucket

- Quote: `2031 em diante 3.994.333 17.773.868`
- Gold: R$ 17,773,868,000 due from 2031 on, a part of the debt balance
- Id: `18821-maturity_bucket-17766643994e`

## 10. CIA SANEAMENTO BASICO EST SAO PAULO (14443), page 48: covenant

- Quote: `- Dívida líquida em relação ao EBITDA ajustado deve ser menor ou igual a 3,50;`
- Gold: net_debt_to_ebitda (printed as "Dívida líquida em relação ao EBITDA ajustado"): at most 3.5 times
- Id: `14443-covenant-6121b074edf0`

## 11. PRIO S.A. (22187), page 38: covenant

- Quote: `O limite máximo do índice é 2,5x, entretanto, eventual descumprimento deste índice resulta em restrição na tomada de novas dívidas.`
- Gold: net_debt_to_ebitda (printed as "índice de alavancagem"): at most 2.5 times
- Id: `22187-covenant-c2de0236a082`

## 12. CPFL ENERGIA S.A. (18660), page 50: covenant

- Quote: `Dívida líquida dividida pelo EBITDA ajustado menor ou igual a 4,00`
- Gold: net_debt_to_ebitda (printed as "Dívida líquida dividida pelo EBITDA ajustado"): at most 4 times
- Id: `18660-covenant-4daa3a893f2f`
