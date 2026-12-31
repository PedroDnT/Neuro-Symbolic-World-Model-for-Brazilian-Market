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

## The reading of the 28 and its control (2026-12-28)

The same 2 models read the 28 filings for US$ 0.47: all readings finished. [`facts.csv`](facts.csv) has 212 more facts `agreed`, 120 `to_review` and
33 `refused`. The facts of the first 30 companies did not change. Then 2 independent readers, both AI agents, read the 10 companies of the control without
the replies of the models. Their files are in [`readings/`](readings/).

| `agreed` facts of the 10 companies | Facts |
|---|---|
| Both readers give the same fact | 70 |
| 1 reader gives it, and the page proves it | 0 |
| Wrong (Alupar, page 4: an amount already paid into an escrow account, stored as a payable) | 1 |
| Printed so, but the year is wrong (Unidas, page 59, 2 facts; Localiza Fleet, page 3, 1 fact) | 3 |

**70 of 74 are right: 94.6 %** (95 % interval: 87 % to 98 %, Wilson). **The rule of the plan is 95 %, so it is not met, and no further companies are read**
until the owner decides.

The 3 facts with a wrong year come from 1 kind of fault in the filings. A note prints a schedule of lease payments with the year labels of 1 year before
(it shows a column "2025" at 31/12/2025). Another table of the same filing shows the right periods. The facts repeat what the page prints. If a fact that is printed
so counts as right, the result is 73 of 74 (98.6 %). This count was not agreed before the reading, so the stricter one is used.

A check by code can catch part of it: when 1 line of a schedule is refused because its year is not after the reference date, hold the whole schedule for a review.
The owner asked for this check, and [`facts.csv`](facts.csv) has it: in all 58 companies it moves 2 `agreed` facts to `to_review` (Unidas), so the 28 now
have 210 `agreed` and 122 `to_review`. It does not catch Localiza Fleet. The result above is that of the reading, before the check. The check was found after
the result, so it is proven only when a control of new facts passes.

Of the facts that both readers give (98), the models have 72 as `agreed` and 23 as `to_review`, and 3 are in neither.

## Ranks 61 to 90 (files of 2026-12-29)

28 of the 30 have a public file with a text layer in the notes; [`filings.csv`](filings.csv) holds them after the first 58. The statements are those of 31/12/2025,
except Jalles Machado (31/03/2025). Missing: **Serena Geração** (only a condensed publication was found) and **Unidas Locadora** (no annual file was found).
Doubts: Cogna, Ânima and CTG Brasil filed a 2nd version, and it is not known that the file holds it. 6 files come from a public republisher: GPS, Ânima, 3tentos, Jalles
Machado, CBA and GPA. The files of Cyrela, Dexco and Paranapanema are cut at 8 MiB, though all their pages open. The CVM server was not used.

**The rule of the control, written before the reading.** A fact is right when its kind, measure, period and amount are right for the filing as a whole. A fact that
repeats a year label that the filing prints wrong counts as wrong. The facts are those after all the alarms. The rule is still 95 % of the `agreed` facts.

The control of these 28, drawn before the reading with the seed 20261229:

- DEXCO S.A. (id 155065)
- SMARTFIT ESCOLA DE GINÁSTICA E DANÇA S.A. (id 155246)
- COGNA EDUCAÇÃO S.A. (id 155805)
- NATURA COSMÉTICOS S.A. (id 155385)
- IOCHPE MAXION S.A. (id 154907)
- ARGO ENERGIA EMPREENDIMENTOS E PARTICIPAÇÕES S/A (id 156394)
- WEG S.A. (id 154872)
- INTERCEMENT BRASIL S.A. - EM RECUPERAÇÃO JUDICIAL (id 155396)
- CIA BRASILEIRA DE DISTRIBUICAO (id 154864)
- TUPY S.A. (id 155493)

### The result of ranks 61 to 90

The 2 models read the 28 filings for US$ 0.44: all readings finished (1 stopped with an error of the provider and ran again). [`facts.csv`](facts.csv) has 202 more
facts `agreed`, 142 `to_review` and 49 `refused`. The facts of the first 58 companies did not change. Argo Energia has no `agreed` fact.

| `agreed` facts of the 10 companies | Facts |
|---|---|
| Both readers give the same fact | 57 |
| Wrong (InterCement, page 15: the filing prints "Acima de 3 anos", but its page with the years shows that the amount starts in 2028, after 2 years) | 1 |

**57 of 58 are right: 98 %** (95 % interval: 91 % to 100 %, Wilson; the facts of 1 company are not independent, so the true interval is wider). **The rule of 95 % is met.**

What this does not show:

- The new alarm for a schedule with a past year moved no fact here, because no filing had that fault. So this control does not prove the alarm.
- Of the 46 `to_review` facts of these companies, both readers give 22, 1 reader gives 10 and none gives 14.
- Both readers give 81 facts that can be compared: the models have 58 as `agreed` and 21 as `to_review`, and 2 are in neither.
- The readers are AI agents. 1 of them read Natura only in part, so another agent read it again in full, and that reading is the one kept.

## Ranks 91 to 120 (files of 2026-12-29)

27 of the 30 have a public file with a text layer in the notes; [`filings.csv`](filings.csv) holds them after the first 86. All the statements are those of 31/12/2025.
Missing: **Highline Brasil II**, **CPFL Transmissão** and **Brasil Tecnologia e Participações**: their sites refuse the download, and no other full copy was found.

Doubts:

- **Grupo Mateus**: 11 pages of the notes (pages 34 to 44 of the PDF) are images with almost no text. The models and the readers cannot see them.
- **Cemig Geração e Transmissão** filed a 2nd version in June 2026. The file is probably the 1st version.
- **Iguatemi S.A.** and **Raia Drogasil** are newspaper publications with very large pages. A website lists newer versions of the Iguatemi statements.
- 7 files come from public republishers: PetroRecôncavo, Grupo SBF, SBF Comércio, Inspirali, Grupo Mateus, Iguatemi Empresa and Santos Brasil. The CVM server was not used.

The rule of the control is the one written for ranks 61 to 90: a wrong period counts as wrong, the facts are those after all the alarms, and 95 % must be right.
The control of these 27, drawn before the reading with the seed 20261230:

- ORIGEM ENERGIA S.A. (id 155735)
- UNIPAR CARBOCLORO S.A. (id 155510)
- HOLDING DO ARAGUAIA S.A. (id 155438)
- UNIÃO QUÍMICA FARMACÊUTICA NACIONAL S.A. (id 155813)
- AUTOMOB PARTICIPAÇÕES S.A. (id 155654)
- GRUPO SBF S.A. (id 155192)
- IGUATEMI EMPRESA DE SHOPPING CENTERS S.A (id 154862)
- GIGA MAIS FIBRA TELECOMUNICAÇÕES S.A. (id 155100)
- SANTOS BRASIL PARTICIPACOES S.A. (id 155304)
- HMOBI PARTICIPAÇÕES S.A. (id 155737)

### The result of ranks 91 to 120

The 2 models read the 27 filings for US$ 0.38: 54 of 54 readings finished. [`facts.csv`](facts.csv) has 205 more facts `agreed`, 85 `to_review` and 35 `refused`.
The facts of the first 86 companies did not change.

| `agreed` facts of the 10 companies | Facts |
|---|---|
| Both readers give the same fact, and it is right | 74 |
| 1 reader gives it, and the page proves it (Origem, page 70: 4 periods of a 2nd lease schedule; Giga Mais Fibra, page 22: a sale of overdue credits) | 5 |
| No reader gives it, and the page proves it (Iguatemi Empresa, page 25: a lease in the current liabilities) | 1 |
| Wrong (União Química, page 49: "Acima de 2029" stands after 2028, so it includes 2029, but the fact starts in 2030) | 1 |

**80 of 81 are right: 99 %** (95 % interval: 93 % to 100 %, Wilson; the facts of 1 company are not independent, so the true interval is wider). **The rule of 95 % is met.**

- Both readers give the wrong fact of União Química too, with a doubt in their notes. The check of the code allows only a start in 2030 for this label.
- The 2 lease schedules of Origem (pages 47 and 70) have different totals, and the filing does not explain why. Both are stored as printed.
- The alarm for a schedule with a past year moved no fact here. Grupo SBF prints such a table on page 48, but no model used it. So the alarm is still not proven.
- Of the 28 `to_review` facts of these companies, both readers give 10, 1 reader gives 1 and none gives 17.
- The readers are AI agents, and the person who settled the differences is one too.

**A kind of error that repeats.** The errors of InterCement and of União Química are the same: a schedule with a hole between 2 periods, because the filing prints the label of
the last period badly. In the 113 companies, 10 schedules of 6 companies have such a hole among their `agreed` facts: Raízen (2), Simpar (2), JSL (3), VLI, InterCement and União Química.
In the controls of ranks 61 to 120 these are exactly the 2 errors.

The owner asked for an alarm, and [`facts.csv`](facts.csv) has it: a period that starts after a hole goes to `to_review`, and the other periods stay. It moves 9 `agreed`
facts (Raízen 2, Simpar 2, JSL 3, InterCement 1, União Química 1), so the 113 companies now have 841 `agreed` and 516 `to_review`. The hole of VLI is no fault of a label: the
periods between are only `to_review`. The results of the controls above are those before this alarm. It was found after them, so it needs a control of new facts.

## Ranks 121 to 150 (files of 2026-12-29)

27 of the 30 have a public file with a text layer in the notes; [`filings.csv`](filings.csv) holds them after the first 113. All the statements are those of 31/12/2025.
Missing: **Patrimar** and **CPFL Energias Renováveis** (their sites refuse the download) and **Aeris** (its only public file has no text layer).

Doubts:

- **Vitru** filed 3 versions and **Solar Bebidas** 2. The files are earlier versions, and nobody could see what the last ones changed.
- **Light Energia**: a copy marked as version 2 exists. The version of this file is not known.
- **Guararapes**: 8 pages of the notes (80, 88, 90, 92, 95, 97, 98 and 101 of the PDF) hold a table as an image. The models and the readers cannot see them. Page 80 is the loans note.
- **General Shopping**: some tables of the risk note (pages 71, 73 and 74 of the PDF) are images.
- **Gafisa**: the heading of 1 page says 30 September, but its columns say 31/12/2025.
- 3 files come from public republishers: General Shopping, Helbor and Log-In. The CVM server was not used.

The rule of the control is the one written for ranks 61 to 90: a wrong period counts as wrong, the facts are those after all the alarms, and 95 % must be right. The alarm for a schedule with a hole is now one of them.
The control of these 27, drawn before the reading with the seed 20261231:

- GUARARAPES CONFECCOES S.A. (id 154721)
- VITRU EDUCAÇÃO S.A. (id 156065)
- IRANI PAPEL E EMBALAGEM S.A. (id 154822)
- MILLS LOCAÇÃO, SERVIÇOS E LOGÍSTICA S.A. (id 155467)
- FGR INCORPORAÇÕES S.A. (id 155244)
- LIGHT ENERGIA S.A. (id 155563)
- TECIDOS E ARMARINHOS MIGUEL BARTOLOMEU S.A. (id 155608)
- ORIZON MEIO AMBIENTE S.A. (id 155711)
- EVEN CONSTRUTORA E INCORPORADORA S.A. (id 155582)
- HÉLIO VALGAS SOLAR PARTICIPAÇÕES S.A. (id 155278)

### The result of ranks 121 to 150

The 2 models read the 27 filings for US$ 0.34: 54 of 54 readings finished. [`facts.csv`](facts.csv) has 119 more facts `agreed`, 89 `to_review` and 66 `refused`.
The facts of the first 113 companies did not change. The 140 companies now have 960 `agreed`, 605 `to_review` and 272 `refused`.

**37 of 37 `agreed` facts of the 10 companies are right.** Both readers give each of them, and the doubtful ones were compared with the page once more. **The rule of 95 % is met.**
But the sample is small: the 95 % interval is 91 % to 100 % (Wilson), and the facts of 1 company are not independent, so the true interval is wider.

**This group gives fewer facts.** Both readers give 84 facts of the 10 companies: 37 are `agreed`, 35 are `to_review` and 12 are absent. So more than half of the proven facts wait or are missing.

- 21 lease periods wait because "the periods do not add up to a lease balance". For Light Energia and Orizon (11 periods) they do add up: 3,527 + 17,610 = 21,137 and 47,534 + 51,419 = 98,953
  (R$ thousand). The filing prints the current part apart from the years, and the alarm adds each of the 2 alone. Irani (5) misses the current part, which only 1 model gave. Guararapes (5) misses
  the last period: its label "Demais anos" prints no year, so the check refuses it.
- Whirlpool and Solar Bebidas lose facts because the check does not find the unit or does not know the label ("≤ 01"). Desktop loses 14 periods, which the check reads as a table of 2024.
  These refusals were not compared with the pages.
- General Shopping, FGR and HBR Realty have no `agreed` fact.
- No alarm for a past year or for a hole moved a fact here. So these 2 alarms are still not proven on new facts.
- The readers are AI agents, and the person who compared the pages is one too.

**The alarm of the sum, corrected after this control.** When a filing prints the current part apart and only the later years by year, the alarm now adds the 2 parts.
It gives 32 lease periods of 4 companies back to `agreed`: BRK Ambiental 12, Engie Brasil 9, Telefônica 6 and Light Energia 5. In each one the parts add up exactly to the lease balance, and
the pages were compared. Orizon stays in `to_review`: its schedule of the non-current part starts in 2026, a year that is current, so its years are doubtful.
The 140 companies now have 992 `agreed`, 573 `to_review` and 272 `refused`. The results of the controls above are those before this change.

**2 wrong refusals of the check, corrected after this control.**

- Desktop, page 40: the table of 2025 and the table of 2024 stand side by side, and the check saw only the date of 2024. It now reads such a line when each half proves its own sum and the 2 halves of
  the heading print the same words. An amount of the right half or of the parent company is still refused.
- Solar Bebidas, page 57: the check now reads the labels "≤ 01", "01 - 02", "02 - 05" and "> 05" below the line "Em anos:".

8 more lease periods are `agreed`. They add up to the printed totals: 91,285 and 484,729 (R$ thousand). 1 period of Solar Bebidas (page 76, "De 3 a 10 anos") goes to `to_review`, because of the
alarm for a hole. No fact of another company changed. The 140 companies now have 998 `agreed`, 578 `to_review` and 256 `refused`.
The 11 refusals of Whirlpool stay: its notes print amounts without a unit, and only the pages before the notes print "(Reais Mil)". The store holds only the notes.

## Ranks 151 to 180 (files of 2026-12-29)

All 30 have a public file with a text layer in the notes; [`filings.csv`](filings.csv) holds them after the first 140. The statements are those of 31/12/2025, and of 30/06/2025 for BrasilAgro.

Doubts:

- **CEEE-G**: large images cover 23 of the 48 pages of the notes, and most tables are in them. The models and the readers cannot see them.
- **Construtora Tenda**: 1 page of the notes (page 42 of the PDF, investments) is an image.
- **Brasil Terrenos** and **Boa Safra**: a later version can exist. **Plano & Plano**: the file prints no version number.
- **Aura Almas** has only individual statements.
- **Grupo Fartura**: the text layer changes the order of the columns of 2025 and 2024 in some lines of the balance sheet, which is not in the notes.
- Many files come from public republishers. The CVM server was not used.

The rule of the control is the one written for ranks 61 to 90: a wrong period counts as wrong, the facts are those after all the alarms, and 95 % must be right.
This control is also the first one after the 2 changes of the check and the change of the alarm of the sum of 2026-12-29.
The control of these 30, drawn before the reading with the seed 20270101:

- TIGRE S.A. PARTICIPAÇÕES (id 155594)
- CANTU STORE S.A. (id 156539)
- VOKE S.A. (id 155852)
- BRASIL TERRENOS HOLDING S.A. (id 159550)
- GRUPO FARTURA DE HORTIFRUT S.A. (id 155847)
- ZAMP SA (id 155163)
- AURA ALMAS MINERAÇÃO S.A. (id 155863)
- EUCATEX S.A. INDUSTRIA E COMERCIO (id 155362)
- PLANO & PLANO DESENVOLVIMENTO IMOBILIÁRIO S.A. (id 155293)
- TRISUL S.A. (id 155106)

### The result of ranks 151 to 180

The 2 models read the 30 filings for US$ 0.35: 60 of 60 readings finished. [`facts.csv`](facts.csv) has 156 more facts `agreed`, 63 `to_review` and 27 `refused`.
The facts of the first 140 companies did not change. The 170 companies now have 1,154 `agreed`, 641 `to_review` and 283 `refused`.

**51 of 52 `agreed` facts of the 10 companies are right (98.1 %).** Both readers give 48 of them. The other 4 were judged on the pages, and the lines of all 52 were compared once more. **The rule of 95 % is met.**
But the sample is small: the 95 % interval is 90 % to 99.7 % (Wilson), and the facts of 1 company are not independent, so the true interval is wider.

- **The wrong fact**: Zamp, page 42, 942,857 (R$ thousand) for "de 1 a 5 anos". The schedule of page 21 shows that 189,042 of this amount falls due after 5 years: 567,343 + 186,472 + 189,042 = 942,857.
  The filing prints the label wrong, both models copy it, and no alarm compares 2 schedules of the same filing. The fact stays `agreed` in `facts.csv`.
- **More of the proven facts arrive.** Both readers give 60 facts of the 10 companies: 48 are `agreed`, 11 are `to_review` and 1 is absent. For ranks 121 to 150 it was 37 of 84.
  The 2 groups have different companies, so this does not show how much the corrections of the check and of the alarm of the sum gave.
- **The alarm for a hole worked on new facts.** It moved 3: Brasil Terrenos ("Após 2027") and Grupo Fartura ("Acima de 2030"), where the label probably includes the year it names, and
  Zamp ("Mais de 5 anos"), where the amount is right but the 2 periods before it are missing.
- The check refuses the Zamp labels "Após 1 ano, mas menos de 3 anos" and "Após 3 anos, mas menos que 5 anos" (4 facts), although page 21 proves them.
- Josapar and Aura Almas have no fact at all, and CEEE-G has none `agreed`: most of its tables are images.
- No alarm for a past year moved a fact here, so that alarm is still not proven on new facts.
- The readers are AI agents, and so is the one that compared the pages.

## Ranks 181 to 210 (files of 2026-12-29)

29 of 30 have a public file with a text layer in the notes; [`filings.csv`](filings.csv) holds them after the first 170. The statements are those of 31/12/2025.
**Austravias** is missing: the certificate of its site has expired, the site answered with an error, and no other public copy was found.

Doubts:

- **Ser Educacional**: about 43 pages of the notes hold tables as images. The models and the readers cannot see them.
- **MPM Corpóreos** and **Corpóreos**: the header of many pages prints 30/09/2025, but the statements are those of 31/12/2025.
- **Tupi**, **Valid**, **Romi** and **Vital** filed more than 1 version, and their files print no version number.
- **Moura Dubeux**: the annex with the tables of the investees counts as part of the notes.
- Some files come from public republishers. The CVM server was not used.

The rule of the control is the one written for ranks 61 to 90: a wrong period counts as wrong, the facts are those after all the alarms, and 95 % must be right.
The control of these 29, drawn before the reading with the seed 20270102:

- SAO CARLOS EMPREEND E PARTICIPACOES S.A. (id 155335)
- SCHULZ S.A. (id 155500)
- TERP GLBL BRASIL I PARTICIPAÇÕES S.A. (id 155777)
- VITAL ENGENHARIA AMBIENTAL S.A. (id 155626)
- INTELBRAS S.A. IND. DE TELECOMUNICAÇÃO ELETRÔNICA BRASILEIRA (id 154903)
- PROFARMA DISTRIB PROD FARMACEUTICOS S.A. (id 155768)
- MULTINER S/A (id 155959)
- INEPAR S.A. INDUSTRIA E CONSTRUCOES EM RECUPERACAO JUDICIAL (id 156100)
- TURBI COMPARTILHAMENTO DE VEÍCULOS S.A. (id 156232)
- METALFRIO SOLUTIONS S.A. (id 155550)

### The result of ranks 181 to 210

The 2 models read the 29 filings for US$ 0.33: 58 of 58 readings finished. [`facts.csv`](facts.csv) has 154 more facts `agreed`, 86 `to_review` and 22 `refused`.
The facts of the first 170 companies did not change. The 199 companies now have 1,308 `agreed`, 727 `to_review` and 305 `refused`.

**50 of 56 `agreed` facts of the 10 companies are right (89.3 %). The rule of 95 % is not met.** Both readers give these 50, and the lines of all 56 were compared with the pages.
The 95 % interval is 79 % to 95 % (Wilson). The errors are not independent: 5 of the 6 come from 1 table.

- **Turbi, 5 lease periods of page 22.** The filing prints 2 undiscounted schedules for the same lease. The one of page 14 adds up to 15,451 and, less the present value adjustment of 2,028, gives the
  liability of 13,423 (R$ thousand). The one of page 22 adds up to 17,479, and nothing explains the difference. The models copied both tables correctly, but the 2 amounts of a period cannot both be
  right for the filing as a whole. So the 5 facts that do not agree with the liability count as wrong.
- **Vital, 23,689 of page 57.** The page prints only "Seguro executor". It does not say that this insurance is a guarantee, and neither reader gave it. So the fact counts as not proven.
- A softer rule, "the fact copies its line correctly", gives 55 of 56. The rule was written before the reading, so the stricter count stands.

**This is the same cause as the wrong fact of ranks 151 to 180** (Zamp): 2 schedules of 1 filing do not agree, and no alarm compares them.
In the whole `facts.csv`, 4 companies have 2 `agreed` amounts for the same measure and period: Turbi 5 periods, JSL 4, Fleury 1 and Solar Bebidas 1. JSL, Fleury and Solar Bebidas were not compared with the pages for this.
The wrong facts stay `agreed` in `facts.csv`.

- Both readers give 70 facts of the 10 companies: 50 are `agreed`, 19 are `to_review` and 1 is absent. Inepar has 22 facts in `to_review`, most of them balances with related parties.
- São Carlos, Romi, Moura Dubeux and Ser Educacional have no `agreed` fact. For Ser Educacional most tables are images. For Romi neither model found a fact.
- The readers are AI agents, and the person who compared the pages is one too.

**The alarm for 2 schedules that do not agree, added after this control.** Some filings print the lease schedule twice, for example in the lease note and in the liquidity table, with other amounts for the
same time. The alarm compares them, in years or in months, and moves the periods of both to `to_review` from the first difference on. It does not choose between them.

- It moves 86 facts of 14 companies: Turbi 10, Origem 9, Copel 8, CM Hospitalar 8, Copel Geração 7, PBG 7, PRIO 6, PRIO Forte 6, Brava 6, Vamos 5, Elfa 5, JSL 4, Fleury 4 and Zamp 1.
  The pages of these companies do print amounts that do not agree. No other status changed, and no value changed.
- Some of the 86 facts are right, because 1 of the 2 schedules often is. They wait too, because nothing in the 2 tables says which.
- Solar Bebidas stays: its 2 amounts differ by 1 (R$ thousand), a rounding.
- The 199 companies now have 1,222 `agreed`, 813 `to_review` and 305 `refused`. 6 of the 7 facts that the controls of ranks 151 to 210 counted as wrong now wait for a review. The insurance of Vital stays `agreed`.
- The results of the controls above are those before this change. The alarm was written after seeing these errors, so only a control on new companies can prove it.

## Ranks 211 to 240 (files of 2026-12-30)

27 of 30 have a public file with a text layer in the notes; [`filings.csv`](filings.csv) holds them after the first 199. The statements are those of 31/12/2025, and of 30/06/2025 for Pettenati.
**Melnick**, **Tecnogera** and **Conservas Oderich** are missing: their sites refuse the download, and no other public copy was found.

Doubts:

- **Pettenati**: the notes print "(Em milhares de Reais)", but the amounts are in whole reais, as the balance sheet says. An amount read with the printed unit is 1,000 times too large, and counts as wrong.
- **Lojas Renner**: the notes never print the unit of the amounts.
- **Grupo Toky**: the file is version 2. **Construtora Metrocasa**, **Grupo Multilaser** and **SYN** filed more than once, and their files print no version number.
- Some files come from public republishers. The CVM server was not used.

The rule of the control is the one written for ranks 61 to 90: a wrong period counts as wrong, the facts are those after all the alarms, and 95 % must be right. When 2 schedules of a filing do not agree,
a fact that does not fit the lease balance counts as wrong, as for ranks 181 to 210. This control is the first one after the alarm for 2 schedules.
The control of these 27, drawn before the reading with the seed 20270103:

- LOJAS QUERO QUERO S.A. (id 155058)
- PACAEMBU CONSTRUTORA S.A. (id 155165)
- UNIFIQUE TELECOMUNICAÇÕES S.A. (id 155459)
- GRUPO MULTILASER S.A. (id 155705)
- OUROFINO S.A. (id 155090)
- EZ INC INCORPORAÇÕES S.A. (id 155315)
- WLM PART. E COMÉRCIO DE MÁQUINAS E VEÍCULOS S.A. (id 155797)
- PET CENTER COMÉRCIO E PARTICIPAÇÕES S.A. (id 155745)
- LOJAS RENNER S.A. (id 155117)
- URBA DESENVOLVIMENTO URBANO S.A. (id 155186)

### The result of ranks 211 to 240

The 2 models read the 27 filings for US$ 0.30: 54 of 54 readings finished. [`facts.csv`](facts.csv) has 126 more facts `agreed`, 124 `to_review` and 14 `refused`.
The facts of the first 199 companies did not change. The 226 companies now have 1,348 `agreed`, 937 `to_review` and 319 `refused`.

**59 of 61 `agreed` facts of the 10 companies are right (96.7 %). The rule of 95 % is met, by a small margin.** The 95 % interval is 89 % to 99 % (Wilson), so this control alone does not prove 95 %.
Both readers give 56 of the 61. The lines of all 61 were compared with the pages.

- **Lojas Quero-Quero, 2 lease periods of page 57: wrong.** The filing prints 2 undiscounted schedules for the same lease. The one of page 61 adds up to 743,927 and, less the interest of 233,087, gives the
  liability of 510,840 (R$ thousand). The one of page 57 adds up to 728,851, and nothing explains the difference. By the rule written before the reading, the 2 facts of page 57 count as wrong.
- **Lojas Renner, 3 lease periods of page 13: right.** Only reader A gives them. They add up to 757,618, the amount of 2026 in the schedule of page 41.
- **WLM, 8,500 of page 28: counted as right, with a doubt.** It is what remains to be paid for a part of CHP Brasil. Both readers give it, but the page does not say that it is recorded as a debt.
  If it counts as wrong, the result is 58 of 61 (95.1 %).
- EZ Inc has no fact: the readers and the models agree that it has none of these obligations.
- Both readers give 71 facts that the models also found: 56 are `agreed` and 15 are `to_review`.
- The readers are AI agents, and the person who compared the pages is one too.

**The alarm for 2 schedules worked once and missed once on new companies. It is not proven yet.**

- It worked for Inbrands, which is not in the control: 9 facts wait. The schedule of page 24 gives the recorded liability of 105,719, and the one of page 7 adds up to 135,441 and does not.
  Correction of 2026-12-31: page 7 is not wrong. Its total is that of the second line of page 24, the payments with inflation (113,546 + 21,895). The first line is without inflation.
- It missed Lojas Quero-Quero. The first year differs by 1.8 %, under the limit of 2 %, and the other periods of the 2 tables do not end at the same date, so the alarm cannot compare them.
- Grupo Multilaser prints a second schedule that puts the whole liability under 1 year (page 68). No model gave it, so the alarm had nothing to compare. The facts from page 45 agree with the liability.

Pettenati, which prints the wrong unit, has no fact: neither model found an obligation, so the wrong unit had no effect. Celeo Redes has no fact either.

**The alarm now also looks at the totals, changed after this control.** The 2 % limit missed Lojas Quero-Quero. When a page prints a lease balance, and the interest that leads from it to the total of an
undiscounted schedule, this schedule is the right one. A schedule of the same filing with another total then waits for a review, however small the difference is, and the right one does not wait.

- 6 facts move from `agreed` to `to_review`: Desktop 4 (page 69 adds up to 93,338, page 40 to 110,643) and Lojas Quero-Quero 2 (page 57).
- 18 facts go back from `to_review` to `agreed`: Origem 5, Turbi 5, PRIO 4 and PRIO Forte 4. The pages of all 24 facts were read.
- It cannot choose when the page does not print the interest, when both schedules add up to the balance, or when both have the same total: then one has a wrong label, and both wait as before.
- The 226 companies now have 1,360 `agreed`, 925 `to_review` and 319 `refused`. No value changed. The results of the controls above are those before this change.
- The change was written after seeing these errors, so only a control on new companies can prove it.
