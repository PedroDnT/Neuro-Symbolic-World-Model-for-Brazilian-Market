# Evidence for the ideation on unread sources (2026-12-27)

Part 1 is the research of the session, with the corrections of the verifiers already in it. Part 2 is the probe of other trustees, as the
verifier wrote it. The terms of use in part 2 were read in a search index: read the live page before you rely on them.

## Part 1: research


Goal of the owner: a proof of concept (POC) that answers, for ALL sources, which PDFs or other information exist that SILO-BZ does not ingest and could ingest, so that it can later become an
ontology (entities and relations with SILO's keys: CNPJ, CVM code, CETIP/ISIN code). The POC lives in the repo Neuro-Symbolic-World-Model-for-Brazilian-Market (NSWM) and must be transferable to SILO-BZ later. SILO-BZ is read-only.
The owner asked by name: where do we get covenants, ratings, annual reports.

### Register of listed companies (SILO table cia_event = CVM IPE), delivered 2026-01-01 to 2026-11-30, every row has a link_download
About 41,500 documents in the top 45 categories. Metadata only; the only bodies that a SILO reader takes are escrituras (manual reader, rate and indexer only).
- "Relatório de Agente Fiduciário" (tipo): 1,245 docs, 369 companies. "Relatório de Agência de Rating": 409 docs, 177 companies. "Relatório Anual": 28 docs, 24 companies. Relato Integrado 57. Relatório de Sustentabilidade 154.
- Demonstrações Financeiras Anuais Completas 880 / 691 companies; Press-release 1,589 / 329; Intermediárias 753; in international standards 515 / 139; Laudo de Avaliação 104.
- Valores Mobiliários negociados e detidos 8,079; Assembleia 7,614; Reunião da Administração 6,562; Comunicado ao Mercado 5,380; Fato Relevante 2,343 / 466; Aviso aos Acionistas 1,485; Escrituras e aditamentos 423 / 165;
  Aviso aos Debenturistas 352 / 93; Recuperação Judicial 260 / 35; Transação entre Partes Relacionadas 214 / 83; Contratos de Indenidade 143; Acordo de Acionistas 91; Termo de Emissão de Nota Comercial 31; demandas societárias 34.
- For the 25 companies of NSWM: trustee reports for 19, rating reports for 13 in that window (latest per company listed, for example Raízen 12 ratings, Sabesp 14 trustee reports).

### Covenants: the trustee's annual report (relatório anual do agente fiduciário)
- CVM Resolution 17, art. 15 (https://conteudo.cvm.gov.br/export/sites/cvm/legislacao/resolucoes/anexos/001/resol017consolid.pdf): the trustee must publish on its site, within 4 months of the issuer's year end, a yearly report for each issue with, at least:
  III comments on economic, financial and capital structure indicators tied to contract clauses; IV quantity issued and outstanding; V redemptions, amortisation and interest paid; VII use of proceeds; IX compliance with other obligations;
  X sufficiency of the guarantees; XI other issues of the same group with the same trustee, with volume, guarantees, maturity, rate and default. Par. 1: the report also goes to the issuer to be disclosed (so it is in the IPE register). Par. 2: public for 3 years.
- Opened 2 (text layer, 18 and 12 pages): Motiva 16th issue prints "Dívida Financeira Líquida/ EBITDA ... Limite<=4,5 Apurado=3,1 Atendido" and "CLASSIFICAÇÃO DE RISCO (RATING) VIGENTE brAAA Standard & Poor's", and the asset code CCROB6.
  Sabesp 28th issue prints a table by quarter: net debt/EBITDA limit <=3,50, measured 0,98 / 1,11 / 1,82 / 1,87, met; EBITDA/financial expenses limit >=1,50, measured 8,59 / 8,78 / 4,95 / 5,39, met.
- Motiva's financial statement notes (DFP) print NO covenant limit (gold set of NSWM: 0 covenants), and neither do Axia's and CSN's notes. So this report holds a fact that the notes do not.
- Layout seen: Pentágono (both). Other trustees (Oliveira Trust, Vórtx, Simplific Pavarini) not opened.

### Ratings
- CVM Resolution 9, art. 12, VI (https://conteudo.cvm.gov.br/legislacao/resolucoes/anexos/001/resol009consolid_Atualizada251.docx): a rating agency must keep on its web page the rating reports that it made and their updates.
- In the IPE register: 409 reports in 11 months, 177 companies. Opened 1 (Fitch on Axia, text layer, 12 pages): "AAA(bra)", outlook, volume, series, maturities. On Fundos.NET, November 2026: 221 "Relatório de Agência de Rating" for funds; SILO reads 0.
- The trustee report also prints the rating of each issue.
- Agency sites (moodyslocal.com, fitchratings.com, moodys.com) show rating actions without login; their terms of use were NOT read. Storing a rating agency's text may be restricted: not verified.
- CRI/CRA rating category (36) returned 0 rows on the public certificate listing: the right filter is not known.

### Annual reports
- DFP PDF (what NSWM read), "Demonstrações Financeiras Anuais Completas" 880, Relatório Anual 28, Relato Integrado 57, Sustentabilidade 154: all in the IPE register.
- FRE (formulário de referência): the open ZIP fre_cia_aberta_2026.zip (8.3 MB, years 2010 to 2026) has 36 CSV tables. SILO ingests 3 of them (capital_social, distribuicao_capital, outro_valor_mobiliario), and its plan F4 (pending) has 4 more (shareholders, body pay, related parties, administrators). Not ingested and already STRUCTURED, no model needed:
  posicao_acionaria (31,761 rows, 660 companies, shareholder CPF/CNPJ and percent), participacao_sociedade (6,465 rows, 405 companies, subsidiary CNPJ and stake; 836 rows have a CNPJ of zeros), transacao_parte_relacionada (10,318 rows, 539 companies; the counterparty document is EMPTY in every row),
  auditor (965 rows, 657 companies), administrador, membro_comite, relacao_familiar, relacao_subordinacao, titulo_exterior (bonds abroad, 138 rows, 36 companies), remuneracao tables. Other CVM sets with no SILO table checked by name only: cia_aberta-doc-cgvn (governance), cia_aberta-doc-vlmo (insider holdings), eventos-recompra_acoes, processo-sancionador, agente_fiduc-cad.
- 20-F of issuers listed in the USA: SEC EDGAR, official, up to 10 requests a second; data.sec.gov answered 200 to a generic client.

### Funds and certificates (Fundos.NET)
- November 2026: about 24,900 fund documents; 121 bodies stored in fnet_document_body (monthly forms, for restatement diffs). Unread types: Regulamento 778, Assembleia 1,496, Relatório Gerencial 528, Fato Relevante 356, rating 221, Demonstrações Financeiras 235, Prospecto 26. Many of the others repeat data that CVM also publishes as CSV.
- Public certificate listing answers here with no login: 3,074 CRI and 1,118 CRA "Termo de Securitização" (all dates). Not in SILO's register.

### Links with SILO already proved
- Debentures of the 25 companies: 17 issuers held by 245 funds, R$ 6.53 bn, June 2026 (cvm_fi_cda_debentures, block 6 only: about 4 % of the debentures that funds hold); 165 debentures of 19 issuers in anbima_debenture (with codigo, isin, trustee name and CNPJ, coordinator CNPJ).
- FRE debt terms read by a model: 345 rows, 16 of the 25 companies; escritura terms: 0 rows for the 25.

### Access risks
- CVM's document server (www.rad.cvm.gov.br) refused 2 of 6 downloads with a Cloudflare block page (HTTP 403) and gave 1 HTML page in place of a PDF, with 2 seconds between requests. Do not work around a block: use a slow, polite queue, or the trustee's own page.
- ANBIMA Data forbids automated collection; the owner has a written permission for SILO-BZ only (SILO docs/reference/research/credit-issue-documents.md, answer 5).
- Lesson of NSWM benchmark (docs/BENCHMARK_ROUND1B.md): a quote check proves that a number is on the page and not that it has the meaning that the model says; each new fact type needs its own gold set. Cost of reading 25 long notes with a small model: about US$ 0.15.

## Part 2: probe of 9 reports of 6 other trustees

ANSWER
Partly yes. Asset code: 9 of 9 reports. Limit AND level: 5 of 9. Rating grade: 5 of 9. Usable issuer CNPJ: 4 of 9. Full printed map to art. 15: 3 of 9 (Oliveira Trust only). List of other issues: 5 of 9, and the other 4 declare that there are none. Biggest negative: Vórtx, which now also carries the Pavarini brand, does not print covenants in the report.

LIMITS OF THIS PROBE
Small sample, chosen from search results, not random. Do not read the shares as market shares. All 9 files have a text layer. I did not check any number against the issuer's accounts.

REPORTS OPENED (9 PDFs, 6 trustees)
Order of the 6 items: covenant limit+level | rating | asset code | issuer CNPJ | map to art. 15 | other issues.

1. Oliveira Trust, CSN 15th issue, year 2025, 7 pages.
https://api.mziq.com/mzfilemanager/v2/d/29633c00-23f7-4765-9594-926012179477/1fb040cc-a39f-113f-1dd2-91341e581a9e?origin=2
Yes 'Dívida líquida/EBITDA 3,490; Limite <=4,500; Resultado Ok' | yes 'BB- emitida pela Fitch Ratings em 04/08/2025' (2nd series 'Não há') | yes CSNAA5, CSNAB5 | NO | yes 'Inciso III do art. 15º da Resolução CVM 17/2021 - Informação disposta no item...' | yes, 11 entries.
M3 pattern: limit only, no level or status. Oliveira Trust pattern: reads it.

2. Oliveira Trust, AES Tietê 9th issue, 2025, 10 pages.
https://api.mziq.com/mzfilemanager/v2/d/691c9da5-45e0-458f-a3da-41982b1730fc/ce0bafd2-8097-3804-5d22-b1c9825271a2?origin=2
Yes '2,270; <=4,500; Ok' and '2,550; >=1,250; Ok' (the 3 earlier quarter columns are blank) | yes 'AAA.br emitida pela Moody's Ratings em 18/03/2025' | yes | NO (only guarantors' CNPJs) | yes | yes, 13 entries.
M3 pattern: 2 limits only. Oliveira Trust pattern: reads both.

3. Oliveira Trust, Águas do Sertão 2nd issue, 2025, 5 pages.
https://api.mziq.com/mzfilemanager/v2/d/6c8ca656-cf45-4bc8-afb7-a3ae2219f224/ad6f0042-9881-ec4b-18b3-16046b1dc083?origin=2
Yes '5,160; <=3,750; Default', index of the FIADOR (guarantor), with a waiver note | yes 'A+ .br ... Moody's em 28/02/2025' | yes ASER12 | NO | yes, but item III is wrong ('Não há previsão desta obrigação') | none declared.
M3 pattern: limit only. Oliveira Trust pattern: reads it.

4. Vórtx / VX Pavarini, B3 S.A. 5th issue, 2024, 9 pages.
https://api.mziq.com/mzfilemanager/v2/d/5fd7b7d8-54a1-472d-8426-eb896ad8a3c4/10eff398-335e-df61-d9c5-32bb720f3614?origin=1
NO covenant text found | yes 'Moody's Local - AAA.br' | yes BSA315, BSA325 | yes 09.346.601/0001-25 | no | yes, at least 4 entries with code and 'Adimplente'.
M3 pattern: nothing.

5. Vórtx, Hidro Forte 1st issue, 2025, 12 pages.
https://hfsaneamento.com.br/wp-content/uploads/2026/04/RA_2025_DEB_HIDRO_FORTE_1E_1S_E_2S.pdf
NO: 'As análises de Covenants Financeiros, quando aplicáveis, se encontram na aba "Relatórios de Garantias"'. A 4,50 limit appears only in the summary of a waiver meeting | 'Não existe rating' | yes HFTE11, HFTE21 | yes 04.911.091/0001-78 | no | yes, 2 entries.
M3 pattern: nothing. The search index shows the same covenant sentence in Vórtx reports for Halex Istar, Apsen, Copa Energia, GY Energy, DIX, Brasanitas, GDS, Eindom, Brisanet and others. I did not open those.

6. Simplific Pavarini (own old layout), MPM Corpóreos 2nd issue, year 2022, 31 pages.
https://api.mziq.com/mzfilemanager/v2/d/4fc2f508-2451-4c00-9fa5-29abc4c77c4f/b5da52b6-f748-631f-b135-723590735165?origin=1
Yes, 2 dates: '3,41 <= 3,50 OK' and '3,09 <= 3,50 OK', plus the full clause | 'Esta emissão não possui classificação de risco' | yes ESPA12 | yes 26.659.061/0001-59 | no | none declared.
M3 pattern: nothing. Pavarini pattern: reads both.

7. GDC Partners, Vale 6th issue (participating debentures), 2025, 12 pages.
https://api.mziq.com/mzfilemanager/v2/d/53207d1c-63b4-48f1-96b7-19869fae19fe/afd8bb1e-5b61-36bc-8443-b1e1c8833d31?origin=2
No limit (section 15 has premium payments; an atypical security) | not stated | yes CVRDA6 | yes 33.592.510/0001-54 | no | none declared.
M3 pattern: nothing.

8. Oslo DTVM, Emive 1st issue, 2025, 5 pages.
https://oslodtvm.com/wp-content/uploads/2026/02/2025_RELATORIO-ANUAL_DEBENTURES_EMIVE-PARTICIPACOES-S.A.-_1E_1S.pdf
NO numbers: 'não foram identificados indícios de descumprimento' | not stated | yes EMIV11 | NO | no printed map, but the visible headings II to XII follow the items of art. 15 | none declared.
M3 pattern: nothing.

9. Trustee DTVM (former Planner Trustee), Algar Telecom 16th issue, 2025, 8 pages.
https://cdn.financialreports.eu/financialreports/media/filings/73606/2026/RNS/73606_rns_2026-04-30_4ced0bd5-9633-4c97-a10b-5aa6c4a5a48b.pdf (copy on a republisher's site)
Yes '(1)/(2) ≤ 3,50: 2,51 / 2,27' and '(2)/(3) ≥ 2,00: 3,10 / 3,44' | yes 'BrAA ... 29/04/2026' | yes ALGTA6 | malformed '71.208.516/000174' | only item XI is cited | yes, 1 entry.
M3 pattern: nothing.

SEEN ONLY IN SEARCH INDEX TEXT, NOT OPENED
- Pavarini, Rio+ Saneamento 2022: 2,05 <= 3,50 OK.
- Trustee DTVM, Rio Paranapanema 2023: 3 ratios by quarter.
- Oliveira Trust, Quatá 2025: 4 ratios.
- Oliveira Trust, ViaMobilidade 8-9, 2025: the trustee had not received the ratios and says that it will rectify the report. So a first version can lack the level and a later version can add it.

REQUESTS MADE
12 successful downloads: the 9 PDFs and 3 web pages (Unidas, MGI, Pentágono home). 8 more requests were refused or failed and gave no content that I used. The User-Agent was research-client/1.0, with 5 seconds or more between files of one host. www.rad.cvm.gov.br was not used.

BLOCKED OR FAILED (I made no retry)
- www.oliveiratrust.com.br/investidor/: 403.
- nambbu.net/trusteedtvm (list of Trustee DTVM reports): 403 on the PDF.
- moodyslocal.com: 403. fitchratings.com: 403. spglobal.com: 403.
- www.simplificpavarini.com.br: 504 (server fault, not a block).
- www.vortx.com.br/termos-de-uso: 404 (I guessed the address). api.mziq.com/robots.txt: 404.
Consequence: B's note calls the Oliveira Trust pages 'public', but a plain honest client got 403 there. The issuers' investor pages worked for all 6 mziq files.

TERMS OF USE
These quotes come from the text returned by the search index, not from my own page visit. Read them again on the live page before relying on them.
- Moody's Local Brasil, https://moodyslocal.com.br/termos-de-uso/ (in Spanish): 'Usted no puede usar herramientas de respaldo u otra automatización informática para copiar o extraer cualquier Material contenido en este Sitio para cualquier propósito.' It also forbids 'extractar datos o contenidos (scrape y data mine)' without written consent. This is the .com.br site; the terms on moodyslocal.com itself were not read.
- Moody's, https://www.moodys.com/web/en/us/legal/terms-of-use.html: you may not 'access or use the Site for any purpose by means of any automated program, expert system, electronic agent "bot," "spider" or similar tool'.
- Fitch, https://www.fitch.group/terms-of-use/ (covers fitchratings.com): 'NONE OF THE FITCH INFORMATION MAY BE COPIED OR OTHERWISE REPRODUCED, ... OR STORED FOR SUBSEQUENT USE FOR ANY SUCH PURPOSE ... WITHOUT FITCH'S PRIOR WRITTEN CONSENT.' It also forbids input into a system that uses 'automated algorithms, machine learning or other artificial intelligence-based methodologies'.
- S&P, https://www.spglobal.com/en/terms-of-use: automated access 'is permitted only for publicly accessible content as specified in our robots.txt file'; but 'Non-Historical Ratings may not (i) be compiled into a database'.
- S&P Brazil, https://brazil.ratings.spglobal.com/ratings/pt/regulatory/content/legal-disclaimer: no content, including ratings, may be 'armazenada em um banco de dados ou sistema de recuperação sem a prévia autorização por escrito'.
- Trustee DTVM, https://fiduciario.com.br/termos-de-uso/: no sentence on robots in the text returned; but all site content belongs to it or its licensors, 'ficando vedado ao Usuário a utilização de tais conteúdos'.
- Oliveira Trust, Vórtx, Pavarini, Pentágono, GDC, Oslo: I found no sentence on automated collection. This is 'not found', not 'allowed'.

EFFECT ON THE PLAN
The largest shared risk is real but limited. The document type is a good source, but its layout and its content depend on the trustee. The first work of the POC should be a count of trustee by company, then 1 reader for each trustee, with explicit states: read, no covenant, not in this document, not yet received.
