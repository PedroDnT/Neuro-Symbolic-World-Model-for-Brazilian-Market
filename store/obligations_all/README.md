# The 30 largest companies that were not read

Stage 0 of [`docs/PLAN_OBLIGATIONS_SCALE.md`](../../docs/PLAN_OBLIGATIONS_SCALE.md): the files of the 30 companies with the largest filed debt that had no reading.
No model was called. Nothing here says what a company owes outside the loan note.

- [`filings.csv`](filings.csv): the 30 filings, with the pages of the notes, the address of each file and its hash. The order is by filed debt.
- [`pages/`](pages/): the text of the pages of the notes.
- The PDF files are not committed.

All 30 companies have a public file with a text layer. The statements are those of 31/12/2025, except Raízen (31/03/2025). The CVM server was not used.

## How the files were checked

3 search agents downloaded them, 10 each. Each agent compared the loans and debentures of the consolidated balance sheet with the filed debt: all 30 agree,
some only after leases, swaps or redeemable preferred shares. The code here checked the hash, the number of pages and that the name and the date are in the text.
Nobody compared a file byte by byte with the filed form.

## Doubts

- **Motiva** and **Ecorodovias Concessões** are newspaper publications of the statements, with 7 very large pages each. Columns can be mixed in the text,
  and a quote points to a whole newspaper page. No full file of the company with a text layer was found.
- **Vale, Sabesp and Engie** filed a 2nd version. It is not known that the file holds it.
- **Copel** and **Prio Forte** name their file as a quarterly report. It holds the annual statements.
- **Vibra** has 1 small table as an image, on page 68. It is not in the text.

## The control, drawn before the reading

The plan says that 2 independent readers control 10 companies. These are the 10, drawn with the seed 20261227:

- SUZANO HOLDING S.A. (`155470`)
- AXIA ENERGIA S.A. (`154939`)
- EQUATORIAL S.A. (`156081`)
- CIA SIDERURGICA NACIONAL (`155288`)
- CIA SANEAMENTO BASICO EST SAO PAULO (`155830`)
- ECORODOVIAS INFRAESTRUTURA E LOGÍSTICA S.A. (`155429`)
- RUMO S.A. (`155068`)
- ELDORADO BRASIL CELULOSE S.A. (`155858`)
- TELEFÔNICA BRASIL S.A (`154821`)
- PRIO FORTE S.A. (`155753`)

## The reading and its control, stage 1 (2026-12-27)

2 models read the 30 filings for US$ 0.63: 60 of 60 readings finished. [`facts.csv`](facts.csv) has 233 facts `agreed`, 158 `to_review` and 89 `refused`.
Then 2 independent readers, both AI agents, read the 10 companies of the control without the replies of the models. Their files are in [`readings/`](readings/).

| `agreed` facts of the 10 companies | Facts |
|---|---|
| Both readers give the same fact | 59 |
| 1 reader or none gives it, and the page proves it (PRIO Forte, page 37) | 2 |
| Wrong (CSN, page 5: payments by instalment of a purchase, stored as open balances) | 2 |

**61 of 63 are right: 97 %** (95 % interval: 89 % to 99 %, Wilson; the facts of 1 company are not independent, so the true interval is wider).
The rule of the plan is 95 %, so the next stage can start.

What this does not show:

- A fact that both readers give counts as right without a 3rd look. The readers and the person who settled the 4 differences are AI agents.
- The 2 readers agree on 84 facts. The models have 61 of them as `agreed` and 19 as `to_review`, and 4 are in neither.
- Of the 38 `to_review` facts of these companies, 19 are given by both readers, 7 by 1 and 12 by none. None of them can be used before a review.

Problems of the files and of the check:

- **Ecorodovias Infraestrutura** (`155429`): no page prints the unit of the tables, so nothing is proven. Another file of the company is needed.
- 17 of 30 first replies of one model and 19 of the other needed a 2nd call. The most frequent refusals: an amount of the prior year, and a unit that is not proven.

## The next 30 companies (ranks 31 to 60, files of 2026-12-28)

28 of the 30 have a public file with a text layer in the notes; [`filings.csv`](filings.csv) holds them after the first 30. All the statements are those of 31/12/2025,
except São Martinho (31/03/2025). Missing:

- **Auren Participações**: published in a newspaper that refuses the download. No other public copy was found.
- **Eurofarma**: the site of the company refuses the download, and no other public copy was found.

Doubts: Gol, BTG Pactual Commodities Sertrading, Embraer, Localiza Fleet and São Martinho are newspaper publications, with 3 to 16 very large pages. Arteris
and Gol filed a 2nd version, and it is not known that the file holds it. The CSN Mineração file has no end marker, though all its pages open. The CVM server was
not used. 1 search agent asked a public republisher for some thousand documents by number to find 2 files. None of them was used, and this is not done again.

The control of these 28, drawn before the reading with the seed 20261228:

- COMPASS GÁS E ENERGIA S.A. (id 155070)
- BRK AMBIENTAL PARTICIPAÇÕES S.A. (id 154542)
- IGUA SANEAMENTO S.A. (id 155708)
- ALUPAR INVESTIMENTO S/A (id 155099)
- UNIDAS LOCAÇÕES E SERVIÇOS S.A. (id 155482)
- LOCALIZA FLEET S.A. (id 154954)
- TRANSMISSORA ALIANÇA DE ENERGIA ELÉTRICA S.A. (id 155448)
- COPEL GERAÇÃO E TRANSMISSÃO S.A. (id 154947)
- CSN MINERAÇÃO S.A. (id 155318)
- AXIA ENERGIA NORDESTE S.A. (id 155164)
