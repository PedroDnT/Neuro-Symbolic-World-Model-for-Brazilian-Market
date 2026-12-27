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
