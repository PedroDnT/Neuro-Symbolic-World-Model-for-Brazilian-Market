# Mapa das fontes

## A resposta

- Mapeamos **137 fontes**. Uma fonte é um tipo de documento ou uma tabela, e cada uma tem uma ficha.
- O SILO-BZ lê **18** delas.
- Vale a pena ingerir **70**. A ordem está em [queue.csv](queue.csv).
- As 3 mais úteis são: o [relatório do agente fiduciário](cards/company/trustee_annual_report.json) (covenant e rating no mesmo PDF), a [tabela de controladas](cards/company/fre_subsidiaries.json) (liga uma empresa ao seu grupo) e o [parecer do auditor](cards/company/audit_opinion.json) (já vem em código).
- **Comece pelo parecer do auditor**: o SILO-BZ já baixa esse arquivo e joga a tabela fora.

O valor de cada fonte (1 a 3) é um julgamento de quem leu os documentos. Não é uma medida.

## Onde encontro cada dado

Covenant é um limite que o devedor promete respeitar, por exemplo dívida líquida até 3,5 vezes o EBITDA. Waiver é o perdão de uma quebra desse limite.

| Dado | Melhor fonte | Segunda fonte | No SILO-BZ hoje | Limite |
|---|---|---|---|---|
| **Covenants** | [Relatório do agente fiduciário](cards/company/trustee_annual_report.json): limite, nível medido e código do ativo | [Notas explicativas](cards/company/financial_statement_notes.json): covenants de empréstimos bancários | Debêntures: só o link do documento. CRI: já lê o índice mínimo de subordinação no [informe mensal](cards/fund/certificate_monthly_form.json) | 39 de 74 relatórios trazem limite e nível. O da Vórtx não traz. A definição do covenant só está na [escritura](cards/company/debenture_deed_covenants.json) |
| **Ratings** | [Relatório da agência](cards/company/rating_report.json): nota, perspectiva, agência e data | [Relatório do agente fiduciário](cards/company/trustee_annual_report.json): 55 de 74 trazem a nota, com o código do ativo | Só o link. A nota de CRI já é lida no [informe mensal](cards/fund/certificate_monthly_form.json) | Os termos lidos (S&P Brasil e Moody's) restringem a cópia. Os da Fitch não foram lidos. Para cotas de FIDC, veja o [rating de fundos](cards/fund/fund_rating_report.json) |
| **Relatórios anuais** | [Relatório anual e relato integrado](cards/company/annual_integrated_report.json): emissões, energia e pessoas | [Formulário 20-F](cards/other/sec_20f_report.json): covenants por emissão e ratings | Só o link do primeiro, nada do segundo. Os números do balanço [já são lidos](cards/company/company_core_tables.json) | PDFs longos, 1 layout por empresa. Os 3 formulários 20-F abertos são de empresas com ações (ADS) na bolsa de Nova York |
| **Garantias** | [Escritura de debêntures](cards/company/debenture_deed_covenants.json): garantia e fiador | [Informe mensal de CRI](cards/fund/certificate_form_unread_tables.json): garantia em palavras, em tabela aberta | Um leitor lê a garantia sob demanda e não guarda | A escritura tem 70 páginas ou mais e não traz o código do ativo |
| **Subordinação de FIDC** | [Regulamento do fundo](cards/fund/fund_regulation.json): a subordinação mínima | [Relatório de rating](cards/fund/fund_rating_report.json): o mínimo e o nível juntos | Tem o nível e não tem o mínimo | O Fundos.NET recusa programas. O regulamento muda de versão |
| **Controladas** | [Tabela de participações do FRE](cards/company/fre_subsidiaries.json): CNPJ e participação | [Donos das empresas de energia](cards/other/aneel_ownership.json): também as fechadas | Nada | 836 de 6.465 linhas têm CNPJ só com zeros |
| **Auditores** | [Tabela de auditores do FRE](cards/company/fre_auditor.json): quem, desde quando e por que mudou | [Formulário cadastral](cards/company/registration_form.json): início e fim do contrato | A tabela do FRE não é lida. Do cadastral, só o código de negociação | O valor pago ao auditor é texto, não número |
| **Pareceres** | [Parecer na DFP](cards/company/audit_opinion.json): com ressalva, adverso ou negativa de opinião | [Índice de documentos de fundos](cards/fund/fund_document_index.json): o parecer em coluna, para fundos | O arquivo da DFP é baixado e a tabela é descartada | 676 relatórios em 2025: 645 sem ressalva, 20 com ressalva, 9 com negativa e 2 adversos. O arquivo repete o tipo em cada parte do texto, então conte só a parte 1 |
| **Waivers e defaults** | [Assembleia de debenturistas](cards/company/debenture_holders_meeting.json) | [Assembleia de CRI e CRA](cards/fund/certificate_meeting.json) | Só o link das debêntures. Para CRI há um teste com 66 papéis | Texto jurídico, sem código do ativo |

"Só o link" quer dizer: o SILO-BZ sabe que o documento existe, e ninguém lê o conteúdo.

## O que ingerir primeiro

A regra da fila: primeiro o maior valor, depois o menor esforço, depois o acesso aberto. No empate, vale a ordem alfabética da ficha. As 70 candidatas têm acesso aberto, então o acesso não mudou nada hoje.

Mudamos 6 fichas de lugar por julgamento. O motivo está na coluna `moved` do [queue.csv](queue.csv):

- [ANS: contas trimestrais das operadoras de planos de saúde](cards/other/ans_accounts.json) desceu 2 lugares: o SILO-BZ já baixa os arquivos das outras 2 de mesmo valor e esforço.
- [Informe mensal de CRI, CRA e outros títulos: dados gerais, créditos e desembolso](cards/fund/certificate_form_unread_tables.json) subiu: com a tabela classe, que o SILO-BZ já lê, liga emissão e série ao código do CRI.
- [Cadastro geral da CVM e cadastros de participantes](cards/company/participant_registry.json) subiu: dá a chave de agentes, auditores e agências.
- [Documentos eventuais de fundos (índice aberto com links)](cards/fund/fund_document_index.json) subiu: tem o link dos regulamentos e de outros documentos de valor 3.
- [Relatório anual do agente fiduciário](cards/company/trustee_annual_report.json) subiu: traz covenant e rating juntos, 2 dos 3 dados pedidos pelo nome.
- [Regulamento de fundo](cards/fund/fund_regulation.json) subiu: o SILO-BZ já tem o nível da subordinação e só falta o limite.

### Grupo 1: tabelas abertas e baratas (esforço 1)

São passos pequenos. Algumas têm valor 2, e entram porque destravam outras.

| Fila | Fonte | O que dá | Valor | Esforço | Próximo passo |
| --- | --- | --- | --- | --- | --- |
| 1 | [Parecer do auditor](cards/company/audit_opinion.json) | O tipo de parecer do auditor de cada companhia, já em código. | 3 | 1 | Ler o membro "parecer" do arquivo da DFP, que o SILO-BZ já baixa e descarta, e contar só a parte 1 de cada relatório. |
| 2 | [Controladas e coligadas](cards/company/fre_subsidiaries.json) | As controladas e coligadas de cada companhia, com CNPJ e participação. | 3 | 1 | Ler a tabela participacao_sociedade do FRE e descartar os CNPJ só com zeros. |
| 3 | [Contas das operadoras de saúde](cards/other/ans_accounts.json) | Balanço e resultado trimestral de 781 operadoras de saúde, também das fechadas. | 3 | 1 | Baixar o último trimestre e o cadastro da ANS, e ligar operadora a CNPJ. |
| 4 | [Informe de CRI: partes não lidas](cards/fund/certificate_form_unread_tables.json) | Agente fiduciário, garantias e créditos vencidos de cada CRI, por mês. | 2 | 1 | Ler os membros geral e creditos do arquivo que o SILO-BZ já baixa. |
| 5 | [Cadastro geral da CVM](cards/company/participant_registry.json) | O CNPJ, o código CVM e a situação de agentes, auditores e agências. | 2 | 1 | Baixar o CSV e guardar só as empresas. |
| 6 | [Índice de documentos de fundos](cards/fund/fund_document_index.json) | O link de cada documento de fundo e o parecer do auditor em coluna. | 2 | 1 | Baixar o CSV de 2026 e guardar CNPJ, tipo, data, link e parecer. |

### Grupo 2: PDFs com poucos layouts (esforço 1 ou 2)

| Fila | Fonte | O que dá | Valor | Esforço | Próximo passo |
| --- | --- | --- | --- | --- | --- |
| 7 | [Relatório do agente fiduciário](cards/company/trustee_annual_report.json) | Limite e nível medido do covenant, rating e código do ativo, no mesmo PDF. | 3 | 2 | Começar por Pentágono e Oliveira Trust, que imprimem limite e nível. |
| 9 | [Demonstrativo trimestral de FIDC](cards/fund/fidc_quarterly_statement.json) | O resultado da verificação de lastro dos créditos de um FIDC. | 3 | 2 | Abrir mais 2 layouts antes de escrever o leitor: só 1 arquivo foi aberto. |
| 10 | [Rating de cotas e certificados](cards/fund/fund_rating_report.json) | A nota de cada cota de FIDC, com a subordinação mínima e a medida. | 3 | 2 | O dono lê os termos no navegador, ou pede permissão, e decide se guardamos só nota, agência e data tiradas do documento do fundo. |
| 11 | [Rating de emissores](cards/company/rating_report.json) | A nota, a perspectiva, a agência e a data de 184 companhias. | 3 | 2 | O dono lê os termos no navegador, ou pede permissão, e decide se guardamos só nota, agência e data tiradas do documento do emissor. |
| 31 | [Calendário de eventos](cards/company/corporate_calendar.json) | A data prevista de cada resultado e se ela mudou. | 2 | 1 | Ler os formulários de 2027 e comparar as versões; não guardar o contato. |
| 47 | [Termo de nota comercial](cards/company/commercial_note_deed.json) | As garantias e o vencimento antecipado das notas comerciais. | 2 | 2 | Ler os 33 documentos de 2026 com o leitor de escrituras como base. |

### Grupo 3: caras ou bloqueadas (esforço 3)

| Fila | Fonte | O que dá | Valor | Esforço | Próximo passo |
| --- | --- | --- | --- | --- | --- |
| 12 | [Regulamento de fundo](cards/fund/fund_regulation.json) | A subordinação mínima e os limites de concentração de um FIDC. | 3 | 3 | Seguir um link do índice aberto em web.cvm.gov.br e ver se o servidor responde. |
| 14 | [Termo de securitização](cards/fund/certificate_securitization_deed.json) | Covenants, garantias, devedor e taxa de um CRI ou CRA. | 3 | 3 | Testar a leitura só da cláusula de covenant em poucos termos de securitizadoras diferentes. |
| 15 | [Escritura de debêntures](cards/company/debenture_deed_covenants.json) | A definição do covenant, as garantias e os fiadores de cada debênture. | 3 | 3 | Acrescentar o campo covenant ao leitor de escrituras que o SILO-BZ já tem. |
| 16 | [Assembleia de debenturistas](cards/company/debenture_holders_meeting.json) | Waiver de covenant, mudança de limite e vencimento antecipado de debêntures. | 3 | 3 | Filtrar pelo assunto do registro: 96 citam waiver e 69 citam vencimento antecipado. |
| 17 | [Release de resultados](cards/company/earnings_release.json) | O nível do covenant no trimestre e os números operacionais. | 3 | 3 | Escolher poucas companhias que imprimem limite e nível, e ler só essa página. |
| 18 | [Notas explicativas](cards/company/financial_statement_notes.json) | Covenants de empréstimos bancários, garantias e vencimentos. | 3 | 3 | Procurar a nota de covenant nos PDFs, companhia por companhia. |

O resto está em [queue.csv](queue.csv), com o próximo passo de cada ficha.

## Já carregadas neste repositório

3 candidatas já estão carregadas aqui, como prova de que funcionam. **No SILO-BZ nada mudou**: elas continuam na fila.

| Fonte | O que foi carregado | Linhas |
|---|---|---|
| [Controladas e coligadas](cards/company/fre_subsidiaries.json) | Participações de uma empresa em outra | 5.609 |
| [Auditores do FRE](cards/company/fre_auditor.json) | Serviços de auditoria | 961 |
| [Parecer do auditor](cards/company/audit_opinion.json) | Pareceres | 676 |

Os dados estão em `store/linked/cvm`. Para montar e conferir o banco, troque `FILE` pelo nome do arquivo de saída:

```bash
python -m src.linked.build --inputs store/final/facts store/linked/cvm --out FILE --check
```

O **relatório do agente fiduciário** também já foi testado aqui. Leitores em código, sem modelo pago, leram 50 relatórios (`store/linked/trustee`):

- **Nota em 24 relatórios que o autor do código não viu:** 178 de 178 fatos certos, e 178 de 211 achados. As regras foram gravadas antes.
- **Limite:** 163 dos 178 fatos são da Pentágono. Fora dela, o código achou 15 de 46. Nenhuma pessoa conferiu o gabarito.
- **Perguntas prontas:** `python -m src.trustee.questions store/linked` responde 5, por exemplo quem está perto do limite.

## Partes não lidas de arquivos que o SILO já baixa

São as mais baratas: o arquivo já chega, e falta ler mais uma parte.

| Arquivo | Parte que ninguém lê | O que ela dá |
|---|---|---|
| CDA (carteira dos fundos) | [Blocos 3, 5, 7, 8 e confidencial](cards/fund/fund_holdings_unread_blocks.json) | Papéis de banco e CRI de cada fundo |
| CDA (carteira dos fundos) | [Membro cda_fie_](cards/fund/fidc_etf_holdings.json) | A carteira de FIDC e de ETF |
| Informe mensal de FIDC | [Tabelas III, V, VII, IX, X_1 e X_5](cards/fund/fidc_form_unread_tabs.json) | Recompras pelo cedente e taxa de desconto |
| Informe mensal de CRI e CRA | [Dados gerais, créditos e desembolso](cards/fund/certificate_form_unread_tables.json) | Agente fiduciário, garantia e atraso |
| Informe trimestral de FII | [Ativos, inquilinos, compras e vendas](cards/fund/fii_quarterly_unread_tables.json) | A carteira de cada FII. Falta ligar ao código do CRI |
| DFP | [Parecer](cards/company/audit_opinion.json) | O tipo de parecer do auditor |
| FCA (formulário cadastral) | [9 das 10 tabelas](cards/company/registration_form.json) | Auditor, escriturador e situação do emissor |
| Ofertas públicas | [Crowdfunding](cards/company/crowdfunding_offers.json) | Ofertas de empresas menores |
| FRE (formulário de referência) | [Controladas](cards/company/fre_subsidiaries.json), [auditor](cards/company/fre_auditor.json), [títulos no exterior](cards/company/fre_foreign_securities.json), [remuneração](cards/company/fre_pay_detail.json), [vínculos](cards/company/fre_board_links.json), [classes de ações](cards/company/fre_share_classes.json), [titulares de dívida](cards/company/fre_minor_securities.json), [empregados](cards/company/fre_workforce.json) | Uma tabela para cada assunto |

O [informe anual de FII](cards/fund/fii_annual_unread_tables.json) não entra aqui: o SILO-BZ parou essa carga em 2026-10-18.

## Não abrimos

**41 fichas** estão nesta tabela. A regra: o campo `opened` da ficha está vazio, e o SILO-BZ não lê a fonte (`silo.status` não é `read`). O que elas dizem vem do nome, de uma lista ou de uma nota do SILO-BZ. Não trate como fato. Nenhuma pode ser candidata antes de alguém abrir um documento.

| O que falta para abrir | Fichas |
|---|---|
| Baixar à mão no Fundos.NET, que recusa programas | [Falência e recuperação de certificados](cards/fund/certificate_insolvency_filings.json), [avisos de certificados](cards/fund/certificate_investor_notices.json), [escrituras de outros títulos](cards/fund/certificate_issue_deeds.json), [ofertas de CRI e CRA](cards/fund/certificate_offer_documents.json), [informe diário de ETF](cards/fund/etf_daily_form.json), [balanços de devedores](cards/fund/fund_debtor_statements.json), [anúncios de oferta](cards/fund/fund_offer_notices.json), [outros documentos de fundo](cards/fund/fund_other_documents.json), [avisos aos cotistas](cards/fund/fund_quotaholder_notice.json), [atos da securitizadora](cards/fund/securitizer_corporate_acts.json) |
| Baixar à mão no servidor de documentos da CVM | [Relatório de proventos](cards/company/dividend_form.json), [posição da própria companhia](cards/company/own_shares_position.json) |
| Abrir 2 ou 3 documentos no site do emissor | [Demonstrações adicionais](cards/company/additional_statements.json), [atas de comitê](cards/company/committee_minutes.json), [políticas e estatuto](cards/company/company_policies.json), [documentos das bolsas estrangeiras](cards/company/foreign_exchange_filing.json), [prospectos](cards/company/offer_prospectus.json), [assembleias de acionistas](cards/company/shareholders_meeting.json), [regime FÁCIL](cards/company/small_company_regime.json), [cartas de estatais](cards/company/state_company_letter.json), [editais de OPA](cards/company/tender_offer_notice.json) |
| Tentar de outra rede: a conexão caiu ou o servidor recusou | [Empréstimos do BNDES](cards/other/bndes_loans.json) (a ficha diz: melhor fonte para abrir a seguir), [ANTT](cards/other/antt_penalties.json), [IF.data](cards/other/bcb_ifdata.json), [bancos em liquidação](cards/other/bcb_resolution_regimes.json) |
| Tentar de novo, ou no endereço novo | [Ibama](cards/other/ibama_fines.json), [Querido Diário](cards/other/querido_diario.json), [SUSEP](cards/other/susep_ses.json), [ANTAQ](cards/other/antaq_open_data.json) |
| Só baixar: ninguém pediu o arquivo ainda | [Cosif e SCR](cards/other/bcb_cosif_and_scr.json), [cadastro CNPJ](cards/other/receita_cnpj_register.json) (muito grande, a página pede navegador) |
| Pedir permissão ou acesso | [DataJud](cards/other/datajud.json), [Documentos da ANBIMA](cards/other/anbima_documents.json), [Fitch](cards/other/rating_fitch.json), [Moody's](cards/other/rating_moodys.json), [S&P](cards/other/rating_sp.json), [Central de Balanços](cards/other/central_de_balancos.json) (a busca tem captcha) |
| Decidir se vale: o site recusou ou tem regra contra | [Derivativos agrícolas da B3](cards/other/b3_agro_derivatives.json), [prospectos de CRA na B3](cards/other/b3_cra_prospectus_archive.json), [listas dos tribunais](cards/other/state_court_lists.json), [sites de administradores judiciais](cards/other/reorganisation_documents.json) (o dono pausou o assunto) |

Ficaram fora da tabela:

- Mais **12 fichas** com `opened` vazio, de fontes que o SILO-BZ já lê.
- Os [balanços do patrimônio separado](cards/fund/certificate_statements.json): abrimos a tabela que lista os balanços, e nenhum balanço.

## Licenças e bloqueios

Isto não é conselho jurídico. Copiamos o que os termos dizem. **A decisão está em aberto.**

| Fonte | O que está escrito | O que falta decidir |
|---|---|---|
| [S&P](cards/other/rating_sp.json) | “nem armazenada em um banco de dados ou sistema de recuperação sem a prévia autorização por escrito da Standard & Poor’s Financial Services LLC” | Se podemos guardar só nota, agência e data, tiradas do documento do emissor |
| [Moody's](cards/other/rating_moodys.json) | “you may not use scraping tools or other computer automation to copy or extract any Materials contained on this Site for any purpose.” | O mesmo |
| [Fitch](cards/other/rating_fitch.json) | O site recusou. Não lemos os termos | O mesmo |
| [DataJud](cards/other/datajud.json) | “É vedada a modificação, distribuição, venda ou qualquer tipo de exploração comercial dos dados disponibilizados.” | Perguntar ao CNJ antes de usar |
| [ANBIMA](cards/other/anbima_documents.json) | “Neste portal ou aplicativo é terminantemente proibida a utilização de aplicativos spider ou de mineração de dados, de qualquer tipo ou espécie” | Se a permissão do SILO-BZ cobre os documentos. Ela não cobre este repositório |
| [Laudo de imóvel de FII](cards/fund/fund_property_appraisal.json) | “A publicação ou divulgação, total ou parcial do presente estudo a terceiros não é permitida” | Se podemos usar os números. É 1 dos 2 laudos abertos |
| [ANAC](cards/other/anac_airline_accounts.json) e [ANP](cards/other/anp_fines.json) | “Todo o conteúdo deste site está publicado sob a licença Creative Commons Atribuição-SemDerivações 3.0 Não Adaptada” | Se uma tabela nossa conta como obra derivada |

Servidores que recusaram um programa. Não contornamos nenhum:

| Servidor | O que aconteceu | Caminho aberto |
|---|---|---|
| Fundos.NET | Recusa (HTTP 403) | Sites de gestores, administradores e securitizadoras. O [índice de documentos](cards/fund/fund_document_index.json) tem outros links, ainda não testados |
| Documentos da CVM | Recusou downloads em trabalho anterior | Sites dos emissores |
| SEC | Recusa (HTTP 403) em www.sec.gov | Sites dos emissores, para o [20-F](cards/other/sec_20f_report.json) |
| Trustee DTVM e Oliveira Trust | Recusam (HTTP 403) | O [relatório anual](cards/company/trustee_annual_report.json) que o emissor publica |
| Banco Central (olinda) | 1 pedido funcionou, o seguinte foi recusado (HTTP 403) | Tentar da rede do SILO-BZ |

As tabelas abertas da CVM não têm bloqueio. A página da licença delas ainda não foi lida.

## Rascunho da ontologia

Uma ontologia é a lista das coisas (entidades) e de como elas se ligam (relações). Contamos as 70 candidatas. O número diz em quantas fichas a coisa aparece no campo `feeds`.

| Entidade | O que é | Fichas | Chave |
| --- | --- | --- | --- |
| `company` | empresa | 39 | CNPJ e código CVM |
| `document` | documento | 31 | **sem chave** |
| `fund` | fundo ou classe | 21 | CNPJ |
| `issuer` | emissor | 18 | CNPJ (o mesmo da empresa) |
| `covenant` | covenant | 12 | **sem chave** |
| `debenture` | debênture | 11 | código do ativo, às vezes ISIN |
| `certificate` | CRI, CRA e outros certificados | 10 | código do ativo ou ISIN |
| `lawsuit` | processo ou penalidade | 10 | número do processo, em parte das fontes |
| `share` | ação ou cota | 9 | ISIN ou código de negociação, em parte das fontes |
| `trustee` | agente fiduciário | 9 | CNPJ e código CVM |
| `administrator` | administradora | 8 | CNPJ |
| `auditor` | auditor | 8 | CNPJ e código CVM |
| `fund_manager` | gestora | 8 | CNPJ |
| `guarantee` | garantia | 8 | **sem chave** |
| `rating` | rating | 4 | **sem chave** |
| `rating_agency` | agência de rating | 4 | CNPJ e código CVM, no cadastro geral |
| `person_role` | cargo, sem o nome da pessoa | 2 | **sem chave** |

**5 entidades ainda não têm chave**: `document`, `covenant`, `guarantee`, `rating`, `person_role`. Sem chave, a mesma coisa pode entrar 2 vezes. Um começo possível é uma chave composta: por exemplo, ativo, agência e data para um rating.

| Relação | Quer dizer | Fichas | Entre o quê (fichas) |
| --- | --- | --- | --- |
| `issued` | emitiu | 23 | issuer → debenture (6), fund → document (5), issuer → certificate (4), company → debenture (2), fund → share (2), company → document (1), company → share (1), issuer → document (1), rating_agency → rating (1) |
| `has_covenant` | tem covenant | 12 | debenture → covenant (4), certificate → covenant (3), fund → covenant (3), company → covenant (2) |
| `holds` | tem em carteira | 10 | fund → certificate (5), fund → share (3), company → share (2), fund → fund (2), company → fund (1), fund → debenture (1), fund_manager → share (1) |
| `sued_in` | responde em | 10 | company → lawsuit (9), fund → lawsuit (1) |
| `manages` | administra ou gere | 9 | administrator → fund (5), fund_manager → fund (5), person_role → company (1) |
| `guaranteed_by` | é garantido por | 8 | certificate → guarantee (3), debenture → company (2), debenture → issuer (2), company → company (1) |
| `represents_holders_of` | representa os donos de | 8 | trustee → certificate (4), trustee → debenture (4), trustee → document (1) |
| `audits` | audita | 7 | auditor → company (4), auditor → fund (3) |
| `controls` | controla | 7 | company → company (7) |
| `has_rating` | tem rating | 4 | debenture → rating (3), issuer → rating (2), certificate → rating (1), fund → rating (1) |
| `restates` | reapresenta | 3 | document → document (3) |

Dois pontos para resolver antes de usar:

- `issuer` e `company` usam o mesmo CNPJ. Um emissor é um papel da empresa, então pode ser 1 entidade só.
- Escrituras e atas quase nunca trazem o código do ativo. É preciso ligar emissor, emissão e série ao código primeiro.

## Como o mapa é feito e conferido

```bash
python -m src.sources.check store/sources           # toda fonte tem ficha, e toda ficha está certa?
python -m src.sources.build store/sources           # escreve facts.csv e as tabelas do fim desta página
python -m src.sources.build store/sources --check   # os arquivos estão iguais às fichas?
```

O texto desta página e o [queue.csv](queue.csv) são escritos à mão. O teste `tests/test_sources_map.py` compara os dois com as fichas.

Limites do mapa:

- **Amostra pequena.** Nas fontes que abrimos, vimos de 1 a 5 layouts. Outros layouts podem ser diferentes.
- **Amostra de busca.** Muitos documentos vieram de uma busca ou do site do emissor, e não de um sorteio.
- **Datas.** Lemos os documentos em 2026-12-27. A lista de tabelas do SILO-BZ é do commit de 2026-12-14. Não consultamos o banco.
- **Contagens.** Uma linha não é uma empresa. A ficha diz o que foi contado.

## Tabelas geradas

O comando de build escreve estas 4 tabelas. Não edite à mão.

### Fatos e fontes

<!-- table:facts -->
| Fato | Fontes, com a prova e a situação no SILO-BZ |
| --- | --- |
| Limite do covenant | Informe mensal de CRI, CRA e outros títulos: séries, fluxo e devedores ([coluna inf_mensal_cri_classe_2026.csv: Indice_Subordinacao_Minimo](<https://dados.cvm.gov.br/dados/SECURIT/DOC/INF_MENSAL_CRI/DADOS/inf_mensal_cri_2026.zip>); SILO: lida); Termo de securitização de CRI e CRA e aditamentos ([p. 60](<https://ecoagro.agr.br/public/storage/Arquivo/1745453967CRA%20160%20Uby%20-%20Termo%20de%20Securitiza%C3%A7%C3%A3o%20(22.04.2025)%20v.assinatura.pdf>); SILO: planejada); Escritura de debêntures: covenants, garantias e fiadores ([p. 43](<https://api.mziq.com/mzfilemanager/v2/d/8bdb3906-0618-4e78-bbe3-a0be9f02d8cc/19d5d25b-86f0-672e-b57c-94ac3be8dee1?origin=2>); SILO: só registrada); Assembleia de debenturistas (waiver, vencimento antecipado, repactuação) ([p. 3](<https://api.mziq.com/mzfilemanager/v2/d/2b77cf83-e31f-4408-a759-a80d04f7f950/44dc3944-19ae-a0be-c47f-583e4d0e6ffc?origin=2>); SILO: só registrada); Release e apresentação de resultados ([p. 16](<https://filemanager-cdn.mziq.com/published/462fb86b-9204-4615-b834-120f3d454792/050f050b-c7f0-4b44-ae30-9b64cd92b445>); SILO: só registrada); Notas explicativas e demonstrações completas (PDF) ([p. 51](<http://www.rad.cvm.gov.br/ENETCONSULTA/frmDownloadDocumento.aspx?CodigoInstituicao=1&NumeroSequencialDocumento=155313>); SILO: só registrada); Relatório gerencial ([p. 15](<https://filemanager-cdn.mziq.com/published/15312117-8e09-410c-96b1-c1ba3a159171/d35fd708-3f81-4db0-a19a-b2e5003b56b2_97521225000125-REL05082026V01-001277999.pdf>); SILO: planejada); Relatório de rating de cotas e de certificados ([p. 1](<https://grupoiox.com.br/assets/pfds/Relatorio-de-Monitoramento-Rating-Austin-4T25_FIDC-IOX-I_-27.Mai_.26.pdf>); SILO: planejada); Regulamento de fundo ([p. 40](<https://www.cataliseinvestimentos.com/wp-content/uploads/pdfs/gestao/directcon_fundo_de_investimento_em_direitos_creditorios_de_responsabilidade_limitada.pdf>); SILO: planejada); Formulário 20-F de emissores brasileiros ([p. 264](<https://api.mziq.com/mzfilemanager/v2/d/24165f81-24d6-4648-bf9f-66712905d5a2/27b9cb96-727c-f7be-2816-792ec83db123?origin=2>); SILO: ausente); Relatório anual do agente fiduciário ([p. 3](<https://api.mziq.com/mzfilemanager/v2/d/29633c00-23f7-4765-9594-926012179477/1fb040cc-a39f-113f-1dd2-91341e581a9e?origin=2>); SILO: só registrada) |
| Nível medido do covenant | Release e apresentação de resultados ([p. 16](<https://filemanager-cdn.mziq.com/published/462fb86b-9204-4615-b834-120f3d454792/050f050b-c7f0-4b44-ae30-9b64cd92b445>); SILO: só registrada); Notas explicativas e demonstrações completas (PDF) ([p. 77](<http://www.rad.cvm.gov.br/ENETCONSULTA/frmDownloadDocumento.aspx?CodigoInstituicao=1&NumeroSequencialDocumento=156081>); SILO: só registrada); Relatório gerencial ([p. 2](<https://valorainvest.com.br/wp-content/uploads/2026/05/Relatorio_Mensal_Valora_FIDC_C_abril_2026.pdf>); SILO: planejada); Relatório de rating de cotas e de certificados ([p. 2](<https://grupoiox.com.br/assets/pfds/Relatorio-de-Monitoramento-Rating-Austin-4T25_FIDC-IOX-I_-27.Mai_.26.pdf>); SILO: planejada); Relatório anual do agente fiduciário ([p. 3](<https://api.mziq.com/mzfilemanager/v2/d/29633c00-23f7-4765-9594-926012179477/1fb040cc-a39f-113f-1dd2-91341e581a9e?origin=2>); SILO: só registrada) |
| Covenant cumprido ou não | Assembleia de titulares de CRI e CRA ([p. 2](<https://habitasec.com.br/wp-content/uploads/2025/09/1aE_341a342a343a344a345a346aS_-_Riacho_Doce_-_AGT_-vencimento-antecipado-15.04.2026-Assinada-Sem-Lista.pdf>); SILO: planejada); Assembleia de debenturistas (waiver, vencimento antecipado, repactuação) ([p. 2](<https://filemanager-cdn.mziq.com/published/7bc412b4-7c9b-4fab-8074-fa57f164a3da/2d8e8f38-3a34-42c7-90fc-d2f6d0a9ed29_sumi14_ata_agd_23.12.2025.pdf>); SILO: só registrada); Release e apresentação de resultados ([p. 20](<https://ri.sanepar.com.br/docs/Sanepar-2026-11-13-bGw678td.pdf>); SILO: só registrada); Notas explicativas e demonstrações completas (PDF) ([p. 33](<http://www.rad.cvm.gov.br/ENETCONSULTA/frmDownloadDocumento.aspx?CodigoInstituicao=1&NumeroSequencialDocumento=155203>); SILO: só registrada); Formulário 20-F de emissores brasileiros ([p. 264](<https://api.mziq.com/mzfilemanager/v2/d/24165f81-24d6-4648-bf9f-66712905d5a2/27b9cb96-727c-f7be-2816-792ec83db123?origin=2>); SILO: ausente); Relatório anual do agente fiduciário ([p. 4](<https://api.mziq.com/mzfilemanager/v2/d/8516d569-e11b-4864-a777-68eca8245423/0fc4c634-7e3a-879a-ea61-d4c72a21f34f?origin=2>); SILO: só registrada) |
| Rating de crédito | Informe mensal de CRI, CRA e outros títulos: dados gerais, créditos e desembolso ([coluna inf_mensal_cri_geral_2026.csv: Agencia_Classificadora](<https://dados.cvm.gov.br/dados/SECURIT/DOC/INF_MENSAL_CRI/DADOS/inf_mensal_cri_2026.zip>); SILO: só registrada); Informe mensal de CRI, CRA e outros títulos: séries, fluxo e devedores ([coluna inf_mensal_cri_classe_2026.csv: Classificacao_Risco_Atual](<https://dados.cvm.gov.br/dados/SECURIT/DOC/INF_MENSAL_CRI/DADOS/inf_mensal_cri_2026.zip>); SILO: lida); Assembleia de debenturistas (waiver, vencimento antecipado, repactuação) ([p. 2](<https://api.mziq.com/mzfilemanager/v2/d/5ef0babe-3d36-4927-a80f-df24b0439e6e/58123c69-5169-3a82-a911-111eff3e4d42?origin=2>); SILO: só registrada); CDA: blocos 3, 5, 7, 8 e confidencial ([coluna cda_fi_BLC_5_202608.csv: GRAU_RISCO](<https://dados.cvm.gov.br/dados/FI/DOC/CDA/DADOS/cda_fi_202608.zip>); SILO: só registrada); Relatório de rating de cotas e de certificados ([p. 2](<https://grupoiox.com.br/assets/pfds/Relatorio-de-Monitoramento-Rating-Austin-4T25_FIDC-IOX-I_-27.Mai_.26.pdf>); SILO: planejada); Relatório de agência de rating ([p. 1](<https://ri.cemig.com.br/docs/Relatorio-de-Agencia-de-Rating-Cemig-2026-01-19-gFf6CfwJ.pdf>); SILO: só registrada); Formulário 20-F de emissores brasileiros ([p. 198](<https://api.mziq.com/mzfilemanager/v2/d/25fdf098-34f5-4608-b7fa-17d60b2de47d/4abb8cf7-7fbb-ae58-ed1c-1223f10e2d5f?origin=2>); SILO: ausente); Relatório anual do agente fiduciário ([p. 2](<https://api.mziq.com/mzfilemanager/v2/d/29633c00-23f7-4765-9594-926012179477/1fb040cc-a39f-113f-1dd2-91341e581a9e?origin=2>); SILO: só registrada) |
| Relatório anual e demonstrações completas | Relatório anual, relato integrado e relatório de sustentabilidade ([p. 2](<https://www.enel.com.br/content/dam/enel-br/quemsomos/relatorios-anuais/2025/Relat%C3%B3rio%20Sustentabilidade%20Enel%20Brasil_2025.pdf>); SILO: só registrada); Notas explicativas e demonstrações completas (PDF) ([p. 77](<http://www.rad.cvm.gov.br/ENETCONSULTA/frmDownloadDocumento.aspx?CodigoInstituicao=1&NumeroSequencialDocumento=156081>); SILO: só registrada); Demonstrações financeiras auditadas de fundo ([p. 1](<https://site-idsf-files.s3.amazonaws.com/Documents/420231122025%20-%20BOREAL%20I%20-%20DF.pdf?versionId=ZRm0b94PSHBQPYFRXuZAdP7sUxeDhn_X>); SILO: só registrada); Formulário 20-F de emissores brasileiros ([p. 198](<https://api.mziq.com/mzfilemanager/v2/d/25fdf098-34f5-4608-b7fa-17d60b2de47d/4abb8cf7-7fbb-ae58-ed1c-1223f10e2d5f?origin=2>); SILO: ausente); Fatos XBRL da SEC (companyfacts) ([coluna Equity](<https://data.sec.gov/api/xbrl/companyfacts/CIK0000917851.json>); SILO: ausente) |
| Condições da dívida | Informe mensal de CRI, CRA e outros títulos: séries, fluxo e devedores ([coluna inf_mensal_cri_classe_2026.csv: Taxa_Juros](<https://dados.cvm.gov.br/dados/SECURIT/DOC/INF_MENSAL_CRI/DADOS/inf_mensal_cri_2026.zip>); SILO: lida); Termo de securitização de CRI e CRA e aditamentos ([p. 4](<https://www.canalsecuritizadora.com.br/uploads/emissoes_documentos/6457/CRI%20Lotus%20_%202o%20Adit%20TS%20_%20v.signoff%20_%2029012026_001_40578v2-Assinado.pdf>); SILO: planejada); Termo de emissão de nota comercial ([p. 10](<https://tecnomyl.com.br/wp-content/uploads/2026/01/NCTECN_1.pdf>); SILO: só registrada); Escritura de debêntures: covenants, garantias e fiadores ([p. 10](<https://cimedremedios.com.br/wp-content/uploads/2026/09/Cimed-CO-6a-Debs-Escritura-de-Emissao-2026.pdf>); SILO: só registrada); Escritura de debêntures: taxa e indexador ([p. 11](<https://cimedremedios.com.br/wp-content/uploads/2026/09/Cimed-CO-6a-Debs-Escritura-de-Emissao-2026.pdf>); SILO: planejada); Aviso aos debenturistas (resgate, amortização, repactuação) ([p. 1](<https://filemanager-cdn.mziq.com/published/7bc412b4-7c9b-4fab-8074-fa57f164a3da/f5612bab-229a-42ce-8039-49ffffdf21d1>); SILO: só registrada); FRE: títulos no exterior e negociação em mercado estrangeiro ([coluna Data_Vencimento](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente); Ato do administrador: emissão de cotas, constituição e encerramento ([p. 3](<https://hemeradtvm.com.br/wp-content/uploads/2024/10/2026-06-03_FIDC-LEPTA-SPECIAL_IPA-SUPLEMENTO-SR-4-VL.pdf>); SILO: só registrada); Relatório gerencial ([p. 10](<https://filemanager-cdn.mziq.com/published/22813545-0169-4c1e-af90-f31a1ee88661/8c354c23-cd7a-47d4-b3c3-8904fc50af87_09072017000129-REL13102026V01-001348103.pdf>); SILO: planejada); Documentos de recuperação judicial, falência e liquidação de companhias abertas ([p. 24](<https://media.sumaq.report/fictoralimentos-n3r6hu1w/docs/Plano-de-Recuperacao-Fictor-Alimentos-2026-12-01-M6tnrDwm.pdf>); SILO: só registrada); Formulário 20-F de emissores brasileiros ([p. 264](<https://api.mziq.com/mzfilemanager/v2/d/24165f81-24d6-4648-bf9f-66712905d5a2/27b9cb96-727c-f7be-2816-792ec83db123?origin=2>); SILO: ausente); Sites dos agentes fiduciários (relatórios de emissores fechados, CRI, CRA e notas comerciais) ([p. 3](<https://hfsaneamento.com.br/wp-content/uploads/2026/04/RA_2025_DEB_HIDRO_FORTE_1E_1S_E_2S.pdf>); SILO: ausente) |
| Saldo em circulação | FRE: títulos no exterior e negociação em mercado estrangeiro ([coluna Saldo_Devedor](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente); FRE: títulos conversíveis e titulares de dívida ([coluna Quantidade_Pessoa_Fisica](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente); Relatório anual do agente fiduciário ([p. 2](<https://api.mziq.com/mzfilemanager/v2/d/29633c00-23f7-4765-9594-926012179477/1fb040cc-a39f-113f-1dd2-91341e581a9e?origin=2>); SILO: só registrada); Sites dos agentes fiduciários (relatórios de emissores fechados, CRI, CRA e notas comerciais) ([p. 5](<https://hfsaneamento.com.br/wp-content/uploads/2026/04/RA_2025_DEB_HIDRO_FORTE_1E_1S_E_2S.pdf>); SILO: ausente) |
| Pagamento ou resgate | Informe mensal de CRI, CRA e outros títulos: séries, fluxo e devedores ([coluna inf_mensal_cri_classe_2026.csv: Amortizacoes](<https://dados.cvm.gov.br/dados/SECURIT/DOC/INF_MENSAL_CRI/DADOS/inf_mensal_cri_2026.zip>); SILO: lida); Aviso aos debenturistas (resgate, amortização, repactuação) ([p. 1](<https://api.mziq.com/mzfilemanager/v2/d/5ecded6f-d02b-4439-bd60-b78400f01f1e/a26d2b1c-318b-f452-ccc6-293f9a6b54a9?origin=2>); SILO: só registrada); Relatório anual do agente fiduciário ([p. 3](<https://api.mziq.com/mzfilemanager/v2/d/9e47ee51-f833-4a23-af98-2bac9e54e0b3/5e94793c-3b5c-efd0-36ae-852a92b8872d?origin=2>); SILO: só registrada); Sites dos agentes fiduciários (relatórios de emissores fechados, CRI, CRA e notas comerciais) ([p. 4](<https://oslodtvm.com/wp-content/uploads/2025/06/2025_RELATORIO-ANUAL_NOTA-COMERCIAL_VORTX-SERVICOS-FIDUCIARIOS-LTDA.-_1E_1S.pdf>); SILO: ausente) |
| Inadimplemento | Assembleia de titulares de CRI e CRA ([p. 2](<https://habitasec.com.br/wp-content/uploads/2025/09/1aE_341a342a343a344a345a346aS_-_Riacho_Doce_-_AGT_-vencimento-antecipado-15.04.2026-Assinada-Sem-Lista.pdf>); SILO: planejada); Assembleia de debenturistas (waiver, vencimento antecipado, repactuação) ([p. 3](<https://api.mziq.com/mzfilemanager/v2/d/2b77cf83-e31f-4408-a759-a80d04f7f950/44dc3944-19ae-a0be-c47f-583e4d0e6ffc?origin=2>); SILO: só registrada) |
| Destinação dos recursos | Termo de securitização de CRI e CRA e aditamentos ([p. 27](<https://www.azimutbrasil.com.br/wp-content/uploads/2023/09/CRI-Raia-Drogasil-III_Termo-de-Securitizacao_v.-assinada4766960.1.pdf>); SILO: planejada); Termo de emissão de nota comercial ([p. 6](<https://filemanager-cdn.mziq.com/published/7f70f37b-33a7-497d-8a97-914a19f54edd/2982acbb-1c7b-4d78-884f-bebf6e1f5a01_copel_distribuicao_1o_emissao_de_notas_comerciais_jan26.pdf>); SILO: só registrada); Escritura de debêntures: covenants, garantias e fiadores ([p. 10](<https://www.loga.com.br/wp-content/uploads/2026/07/Terceira-Emissao-de-Debentures-Simples-Escritura-de-Emissao.pdf>); SILO: só registrada) |
| Garantia | Informe mensal de CRI, CRA e outros títulos: dados gerais, créditos e desembolso ([coluna inf_mensal_cri_geral_2026.csv: Sobrecolateralizacao](<https://dados.cvm.gov.br/dados/SECURIT/DOC/INF_MENSAL_CRI/DADOS/inf_mensal_cri_2026.zip>); SILO: só registrada); Termo de securitização de CRI e CRA e aditamentos ([p. 5](<https://ecoagro.agr.br/public/storage/Arquivo/1745453967CRA%20160%20Uby%20-%20Termo%20de%20Securitiza%C3%A7%C3%A3o%20(22.04.2025)%20v.assinatura.pdf>); SILO: planejada); Escritura de debêntures: covenants, garantias e fiadores ([p. 17](<https://cimedremedios.com.br/wp-content/uploads/2026/09/Cimed-CO-6a-Debs-Escritura-de-Emissao-2026.pdf>); SILO: só registrada); Relatório de agência de rating ([p. 1](<https://ri.vitasertao.com.br/wp-content/uploads/2026/10/Rating_Vita-Sertao-Concessionaria-de-Rodovias-S.A._-MOODYS_2026.10.27.pdf>); SILO: só registrada); Relatório anual do agente fiduciário ([p. 5](<https://api.mziq.com/mzfilemanager/v2/d/29633c00-23f7-4765-9594-926012179477/d73175c7-2f44-bd1f-a026-eb4ea015479e?origin=2>); SILO: só registrada) |
| Garantidor | Ata do conselho de administração e da diretoria ([p. 1](<https://ri.cemig.com.br/docs/Ata-de-Reuniao-do-Conselho-de-Administracao-Cemig-2026-08-13-GzbtPKzd.pdf>); SILO: só registrada); Escritura de debêntures: covenants, garantias e fiadores ([p. 1](<https://www.loga.com.br/wp-content/uploads/2026/07/Terceira-Emissao-de-Debentures-Simples-Escritura-de-Emissao.pdf>); SILO: só registrada); Informe trimestral de FII: ativos, inquilinos, compras, vendas e resultado ([coluna inf_trimestral_fii_ativo_garantia_rentabilidade_2026.csv: Garantidor](<https://dados.cvm.gov.br/dados/FII/DOC/INF_TRIMESTRAL/DADOS/inf_trimestral_fii_2026.zip>); SILO: só registrada); Notas explicativas e demonstrações completas (PDF) ([p. 77](<http://www.rad.cvm.gov.br/ENETCONSULTA/frmDownloadDocumento.aspx?CodigoInstituicao=1&NumeroSequencialDocumento=156081>); SILO: só registrada) |
| Agente fiduciário | Informe mensal de CRI, CRA e outros títulos: dados gerais, créditos e desembolso ([coluna inf_mensal_cri_geral_2026.csv: Agente_Fiduciario](<https://dados.cvm.gov.br/dados/SECURIT/DOC/INF_MENSAL_CRI/DADOS/inf_mensal_cri_2026.zip>); SILO: só registrada); Termo de securitização de CRI e CRA e aditamentos ([p. 2](<https://www.azimutbrasil.com.br/wp-content/uploads/2023/09/CRI-Raia-Drogasil-III_Termo-de-Securitizacao_v.-assinada4766960.1.pdf>); SILO: planejada); Termo de emissão de nota comercial ([p. 1](<https://filemanager-cdn.mziq.com/published/7f70f37b-33a7-497d-8a97-914a19f54edd/2982acbb-1c7b-4d78-884f-bebf6e1f5a01_copel_distribuicao_1o_emissao_de_notas_comerciais_jan26.pdf>); SILO: só registrada); Escritura de debêntures: covenants, garantias e fiadores ([p. 2](<https://www.loga.com.br/wp-content/uploads/2026/07/Terceira-Emissao-de-Debentures-Simples-Escritura-de-Emissao.pdf>); SILO: só registrada); Cadastro geral da CVM e cadastros de participantes ([coluna Tipo_Registro](<https://dados.cvm.gov.br/dados/CADASTRO/DADOS/registro_cadastro.csv>); SILO: ausente) |
| Coordenador da oferta | Cadastro geral da CVM e cadastros de participantes ([coluna SIT](<https://dados.cvm.gov.br/dados/COORD_OFERTA/CAD/DADOS/cad_coord_oferta.zip>); SILO: ausente); Ofertas públicas de distribuição ([coluna Grupo_Coordenador](<https://dados.cvm.gov.br/dados/OFERTA/DISTRIB/DADOS/oferta_distribuicao.zip>); SILO: lida); Relatório anual do agente fiduciário ([p. 3](<https://api.mziq.com/mzfilemanager/v2/d/9e47ee51-f833-4a23-af98-2bac9e54e0b3/55eb3fdc-645b-5807-879c-7d8d64a8fae2?origin=2>); SILO: só registrada) |
| Oferta pública | Ata do conselho de administração e da diretoria ([p. 1](<https://cimedremedios.com.br/wp-content/uploads/2026/09/Ata-de-Reuniao-do-Conselho-de-Administracao-6a-emissao-de-debentures-Cimed-CO.pdf>); SILO: só registrada); Termo de emissão de nota comercial ([p. 6](<https://filemanager-cdn.mziq.com/published/7f70f37b-33a7-497d-8a97-914a19f54edd/2982acbb-1c7b-4d78-884f-bebf6e1f5a01_copel_distribuicao_1o_emissao_de_notas_comerciais_jan26.pdf>); SILO: só registrada); Ofertas de crowdfunding e cadastro das plataformas ([coluna Valor_Total](<https://dados.cvm.gov.br/dados/OFERTA/DISTRIB/DADOS/oferta_distribuicao.zip>); SILO: ausente); Escritura de debêntures: covenants, garantias e fiadores ([p. 7](<https://www.loga.com.br/wp-content/uploads/2026/07/Terceira-Emissao-de-Debentures-Simples-Escritura-de-Emissao.pdf>); SILO: só registrada); Ato do administrador: emissão de cotas, constituição e encerramento ([p. 3](<https://hemeradtvm.com.br/wp-content/uploads/2024/10/2026-06-03_FIDC-LEPTA-SPECIAL_IPA-SUPLEMENTO-SR-4-VL.pdf>); SILO: só registrada); Prospecto de oferta de cotas ([p. 1](<https://lifecapitalpartners.com.br/wp-content/uploads/2026/07/FII-LCP-IBBA-Feeder-Prospecto-Definitivo.pdf>); SILO: só registrada); Ofertas públicas de distribuição ([coluna Status_Requerimento](<https://dados.cvm.gov.br/dados/OFERTA/DISTRIB/DADOS/oferta_distribuicao.zip>); SILO: lida); Relatório de agência de rating ([p. 1](<https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?Tela=ext&descTipo=IPE&CodigoInstituicao=1&numProtocolo=1590882&numSequencia=1115588&numVersao=1>); SILO: só registrada); Aviso aos acionistas (proventos e aumento de capital) ([p. 2](<https://ri.casan.com.br/wp-content/uploads/2026/08/Aviso-aos-Acionistas-Aumento-de-Capital-08.2026.pdf>); SILO: só registrada); Sites dos agentes fiduciários (relatórios de emissores fechados, CRI, CRA e notas comerciais) ([p. 3](<https://hfsaneamento.com.br/wp-content/uploads/2026/04/RA_2025_DEB_HIDRO_FORTE_1E_1S_E_2S.pdf>); SILO: ausente) |
| Controlada ou coligada | ANEEL: composição societária dos agentes do setor elétrico (Polímero) ([coluna NomRazSocPaiCadeiaSocietaria](<https://dadosabertos.aneel.gov.br/dataset/cb79864b-0cfd-475a-8b7a-f8f23d86cf31/resource/958af64f-863b-4557-a404-5729c4a06a09/download/composicao-societaria-polimero.parquet>); SILO: ausente); FRE: participação em sociedades (controladas e coligadas) ([coluna Participacao_Emissor](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente) |
| Acionista | ANEEL: usinas, potência e prazo da outorga (SIGA) ([coluna DscPropriRegimePariticipacao](<https://dadosabertos.aneel.gov.br/dataset/6d90b77c-c5f5-4d81-bdec-7bc619494bb9/resource/11ec447d-698d-4ab8-977f-b424d5deee6a/download/siga-empreendimentos-geracao.csv>); SILO: ausente); ANEEL: composição societária dos agentes do setor elétrico (Polímero) ([coluna PctParticipacaoNivelAcima](<https://dadosabertos.aneel.gov.br/dataset/cb79864b-0cfd-475a-8b7a-f8f23d86cf31/resource/958af64f-863b-4557-a404-5729c4a06a09/download/composicao-societaria-polimero.parquet>); SILO: ausente); Diário Oficial da União ([coluna content](<https://www.in.gov.br/leiturajornal?data=23-12-2026&secao=do3>); SILO: ausente); FRE: acionistas, remuneração por órgão, partes relacionadas e administradores ([coluna Acionista](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: planejada); FRE: classes de ações e posição por classe ([coluna Percentual_Acoes](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente); Aquisição ou alienação de participação relevante (5%) ([p. 1](<https://filemanager-cdn.mziq.com/published/19ddbe1a-5e78-40e3-b7c8-28ff664cc1ed/6920e860-23f7-4e90-a638-92cfad6d92b6>); SILO: só registrada); Acordo de acionistas ([p. 6](<https://api.mziq.com/mzfilemanager/v2/d/9e61d5ff-4641-4ec3-97a5-3595f938bb75/0c310cbb-3969-acd8-0bec-4e9ed438a867?origin=2>); SILO: só registrada) |
| Transação com parte relacionada | FRE: acionistas, remuneração por órgão, partes relacionadas e administradores ([coluna Montante_Envolvido](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: planejada); Comunicação sobre transação entre partes relacionadas ([p. 1](<https://api.mziq.com/mzfilemanager/v2/d/437bf607-6e35-4ac9-973f-608b2497e42d/6688fd8e-c143-9ee8-87d0-2c6fec5ff296?origin=2>); SILO: só registrada) |
| Administrador ou conselheiro | FRE: comitês, parentesco e relações de subordinação ([coluna Tipo_Comite](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente); FRE: acionistas, remuneração por órgão, partes relacionadas e administradores ([coluna Orgao_Administracao](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: planejada) |
| Remuneração da administração | FRE: acionistas, remuneração por órgão, partes relacionadas e administradores ([coluna Orgao_Administracao](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: planejada); FRE: remuneração máxima, média, variável e em ações ([coluna Valor_Maior_Remuneracao](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente) |
| Auditor | Comunicado de mudança de auditor ([p. 1](<https://www.brq.com/documentos/comunicados-ao-mercado/2026/34._Comunicado_ao_Mercado_-_Mudanca_Auditor.pdf>); SILO: só registrada); Informe anual de FII: processos, transações, valor dos imóveis e prestadores ([coluna inf_anual_fii_complemento_2026.csv: Nome_Auditor_Independente](<https://dados.cvm.gov.br/dados/FII/DOC/INF_ANUAL/DADOS/inf_anual_fii_2026.zip>); SILO: parada); FRE: auditor independente e honorários ([coluna CNPJ_Auditor](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente); Demonstrações financeiras auditadas de fundo ([p. 6](<https://filemanager-cdn.mziq.com/published/76cc1bcf-2c73-43ec-aedb-71ae579cdfcd/08b59f6c-7264-469c-8dc4-9333c1bbe224_32400250000105-IFP26092026V01-001329255.pdf>); SILO: só registrada); Cadastro geral da CVM e cadastros de participantes ([coluna Tipo_Registro](<https://dados.cvm.gov.br/dados/CADASTRO/DADOS/registro_cadastro.csv>); SILO: ausente); Formulário cadastral (FCA): auditor, escriturador, situação do emissor e país de negociação ([coluna Data_Fim_Atuacao_Auditor](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FCA/DADOS/fca_cia_aberta_2026.zip>); SILO: só registrada) |
| Parecer do auditor | Parecer do auditor, do conselho fiscal e do comitê de auditoria (tabela da DFP e do ITR) ([coluna TP_RELAT_AUD](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_2025.zip>); SILO: só registrada); Demonstrações financeiras do patrimônio separado de CRI e CRA ([coluna Parecer_Auditor](<https://dados.cvm.gov.br/dados/SECURIT/DOC/DFIN_CRI/DADOS/dfin_cri_2026.csv>); SILO: só registrada); Cabeçalhos dos informes trimestral e anual e das demonstrações de FII ([coluna Parecer_Auditor](<https://dados.cvm.gov.br/dados/FII/DOC/DFIN/DADOS/dfin_fii_2026.csv>); SILO: parada); Documentos eventuais de fundos (índice aberto com links) ([coluna RESULTADO_AUDITORIA](<https://dados.cvm.gov.br/dados/FI/DOC/EVENTUAL/DADOS/eventual_fi_2026.csv>); SILO: ausente) |
| Negociação de administradores e controladores | Negociação de administradores e controladores (VLMO) ([coluna Tipo_Movimentacao](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/VLMO/DADOS/vlmo_cia_aberta_2026.zip>); SILO: planejada) |
| Recompra de ações | Programas de recompra de ações ([coluna Data_Final_Prazo](<https://dados.cvm.gov.br/dados/CIA_ABERTA/EVENTOS/RECOMPRA_ACOES/DADOS/cia_aberta_recompra_acoes.zip>); SILO: ausente) |
| Proventos | nenhuma fonte aberta |
| Capital social | FRE: títulos conversíveis e titulares de dívida ([coluna Titulo_Conversivel_Acao](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente); FRE: classes de ações e posição por classe ([coluna Tipo_Classe_Acao_Preferencial](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente); Fatos XBRL da SEC (companyfacts) ([coluna EntityCommonStockSharesOutstanding](<https://data.sec.gov/api/xbrl/companyfacts/CIK0001119639.json>); SILO: ausente); Aviso aos acionistas (proventos e aumento de capital) ([p. 1](<https://ri.casan.com.br/wp-content/uploads/2026/08/Aviso-aos-Acionistas-Aumento-de-Capital-08.2026.pdf>); SILO: só registrada) |
| Evento societário | Informe anual de FII: processos, transações, valor dos imóveis e prestadores ([coluna inf_anual_fii_ativo_transacao_2026.csv: Natureza_Transacao](<https://dados.cvm.gov.br/dados/FII/DOC/INF_ANUAL/DADOS/inf_anual_fii_2026.zip>); SILO: parada); Informe trimestral de FII: ativos, inquilinos, compras, vendas e resultado ([coluna inf_trimestral_fii_alienacao_imovel_2026.csv: Nome_Imovel](<https://dados.cvm.gov.br/dados/FII/DOC/INF_TRIMESTRAL/DADOS/inf_trimestral_fii_2026.zip>); SILO: só registrada); Fato relevante e comunicado ao mercado de fundo ([p. 1](<https://www.trxf11.com.br/wp-content/uploads/2026/09/TRXF11-Fato-Relevante-BRF-Curitiba.pdf>); SILO: só registrada); Fato relevante e comunicado ao mercado ([p. 1](<https://api.mziq.com/mzfilemanager/v2/d/f1cecb7e-dccd-4943-9d90-f75514c92504/b4a85b3c-5c7e-26cd-add8-596e4953c59b?origin=2>); SILO: só registrada); Laudo de avaliação ([p. 2](<https://teknokroma.com.br/wp-content/uploads/2026/01/23.01-Laudo-de-Avaliacao-OPA.pdf>); SILO: só registrada) |
| Decisão de assembleia ou conselho | Ata do conselho de administração e da diretoria ([p. 1](<https://ri.cemig.com.br/docs/Ata-de-Reuniao-do-Conselho-de-Administracao-Cemig-2026-08-13-GzbtPKzd.pdf>); SILO: só registrada); Assembleia de titulares de CRI e CRA ([p. 3](<https://ecoagro.agr.br/public/storage/Arquivo/17925016191.%20CRA%20Uby%20-%20Ata%20AGT%2014.10.26%20(2%C2%AA%20convoc.)%20-%20vs%20pub%2014102026.docx.pdf>); SILO: planejada); Assembleia de debenturistas (waiver, vencimento antecipado, repactuação) ([p. 2](<https://filemanager-cdn.mziq.com/published/7bc412b4-7c9b-4fab-8074-fa57f164a3da/2d8e8f38-3a34-42c7-90fc-d2f6d0a9ed29_sumi14_ata_agd_23.12.2025.pdf>); SILO: só registrada); Assembleia de cotistas ([p. 2](<https://hemeradtvm.com.br/wp-content/uploads/2025/03/2025-03-28_FIDC-CASHME-I_AGE-SUPLEMENTOS-SR-1-SR-2-E-MZ-1-VL.pdf>); SILO: planejada) |
| Fato relevante | Fato relevante e comunicado ao mercado de fundo ([p. 1](<https://filemanager-cdn.mziq.com/published/8b8ee4ee-9b35-4ad7-ae05-eb56ef67bc27/e7e46328-010a-4f49-a3f5-1f0934d8a71a_14410722000129-FRV04022026V01-001100885.pdf>); SILO: só registrada); Fato relevante e comunicado ao mercado ([p. 1](<https://api.mziq.com/mzfilemanager/v2/d/f1cecb7e-dccd-4943-9d90-f75514c92504/b4a85b3c-5c7e-26cd-add8-596e4953c59b?origin=2>); SILO: só registrada) |
| Indicador operacional | ANEEL: usinas, potência e prazo da outorga (SIGA) ([coluna MdaPotenciaOutorgadaKw](<https://dadosabertos.aneel.gov.br/dataset/6d90b77c-c5f5-4d81-bdec-7bc619494bb9/resource/11ec447d-698d-4ab8-977f-b424d5deee6a/download/siga-empreendimentos-geracao.csv>); SILO: ausente); Release e apresentação de resultados ([p. 13](<https://filemanager-cdn.mziq.com/published/462fb86b-9204-4615-b834-120f3d454792/050f050b-c7f0-4b44-ae30-9b64cd92b445>); SILO: só registrada); Balancete mensal de ETF ([coluna balancete_fie_202611.csv: VL_SALDO_BALCTE](<https://dados.cvm.gov.br/dados/FIE/DOC/BALANCETE/DADOS/balancete_fie_202611.zip>); SILO: só registrada); Informe trimestral de FII: imóveis ([coluna inf_trimestral_fii_imovel_2026.csv: Percentual_Vacancia](<https://dados.cvm.gov.br/dados/FII/DOC/INF_TRIMESTRAL/DADOS/inf_trimestral_fii_2026.zip>); SILO: lida); FRE: empregados e administradores por região, gênero, raça, idade e PCD ([coluna Quantidade_Sudeste](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente); Relatório gerencial ([p. 7](<https://capitaniafii.com.br/wp-content/uploads/CPOF11/rl_mensal/2026/CPOF11_RMG_06_2026.pdf>); SILO: planejada); Fato relevante e comunicado ao mercado de fundo ([p. 1](<https://www.trxf11.com.br/wp-content/uploads/2026/09/TRXF11-Fato-Relevante-BRF-Curitiba.pdf>); SILO: só registrada); Laudo de avaliação de imóvel de FII ([p. 7](<https://www.hedgeinvest.com.br/arquivos/HGBS/Outros%5FMateriais/HGBS%5FLaudo%5Fde%5FAvaliacao%5FBauru%5F2025%5F11.pdf>); SILO: só registrada) |
| Indicador de sustentabilidade | Relatório anual, relato integrado e relatório de sustentabilidade ([p. 32](<https://www.enel.com.br/content/dam/enel-br/quemsomos/relatorios-anuais/2025/Relat%C3%B3rio%20Sustentabilidade%20Enel%20Brasil_2025.pdf>); SILO: só registrada); FRE: empregados e administradores por região, gênero, raça, idade e PCD ([coluna Orgao_Administracao](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente) |
| Recuperação judicial ou falência | Relatório gerencial ([p. 13](<https://filemanager-cdn.mziq.com/published/15312117-8e09-410c-96b1-c1ba3a159171/d35fd708-3f81-4db0-a19a-b2e5003b56b2_97521225000125-REL05082026V01-001277999.pdf>); SILO: planejada); Documentos de recuperação judicial, falência e liquidação de companhias abertas ([p. 2](<https://media.sumaq.report/fictoralimentos-n3r6hu1w/docs/Contas-demonstrativas-mensais-de-Recuperacao-Judicial-ou-Extrajudicial-Fictor-Alimentos-2026-10-26-bHjgdKBg.pdf>); SILO: só registrada); Formulário cadastral (FCA): auditor, escriturador, situação do emissor e país de negociação ([coluna Situacao_Emissor](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FCA/DADOS/fca_cia_aberta_2026.zip>); SILO: só registrada) |
| Processo judicial ou administrativo | Anatel: multas constituídas ([coluna NO_SITUACAO_PAGAMENTO](<https://www.anatel.gov.br/dadosabertos/paineis_de_dados/arrecadacao/arrecadacao.zip>); SILO: ausente); ANEEL: autos de infração ([coluna VlrPenalidade](<https://dadosabertos.aneel.gov.br/dataset/4d690c9d-8158-4b04-ae44-7d3de8616271/resource/f221158a-93a3-423f-b794-4312b6985a24/download/auto-infracao.csv>); SILO: ausente); ANP: multas aplicadas ([coluna Valor da Multa](<https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/mav/multas-aplicadas-2024.csv/@@download/file>); SILO: ausente); Banco Central: penalidades em processo sancionador ([coluna Valor_da_multa_1_instancia](<https://olinda.bcb.gov.br/olinda/servico/Gepad_QuadroPenalidades/versao/v1/odata/QuadroGeralProcessoAdministrativoSancionador?$top=2000&$format=json>); SILO: ausente); CGU: empresas inidôneas, suspensas e punidas (CEIS e CNEP) ([coluna CATEGORIA DA SANÇÃO](<https://portaldatransparencia.gov.br/download-de-dados/ceis/20261225>); SILO: ausente); Comunicação sobre demandas societárias ([p. 1](<https://api.mziq.com/mzfilemanager/v2/d/52c5b4c2-56d1-439b-98f3-0fe16b8f13ce/866ebf09-64eb-d677-a4f2-8bbc546f3971?origin=1>); SILO: só registrada); Processos sancionadores da CVM ([coluna NUP](<https://dados.cvm.gov.br/dados/PROCESSO/SANCIONADOR/DADOS/processo_sancionador.zip>); SILO: ausente); Diário Oficial da União ([coluna title](<https://www.in.gov.br/leiturajornal?data=23-12-2026&secao=do3>); SILO: ausente); Demonstrativo trimestral de FIDC ([p. 2](<https://filemanager-cdn.mziq.com/published/3ddbc381-225f-4a14-b4c4-d4e7a6919ce6/f63c6a90-2d26-443a-84ac-188fc22f63e3_38082159000175-IFP14082026V01-001292769.pdf>); SILO: só registrada); Informe anual de FII: processos, transações, valor dos imóveis e prestadores ([coluna inf_anual_fii_processo_2026.csv: Numero_Processo](<https://dados.cvm.gov.br/dados/FII/DOC/INF_ANUAL/DADOS/inf_anual_fii_2026.zip>); SILO: parada); SUSEP: processos sancionadores julgados ([coluna 7th column (no header)](<https://www.gov.br/susep/pt-br/arquivos/arquivos-dados-abertos/procsjulgados1ainstancia_nov_2025.csv/@@download/file>); SILO: ausente) |
| Carteira do fundo | Carteira de FIDC e de ETF (CDA) ([coluna cda_fie_202608.csv: CD_ATIVO](<https://dados.cvm.gov.br/dados/FI/DOC/CDA/DADOS/cda_fi_202608.zip>); SILO: só registrada); Informe trimestral de FII: ativos, inquilinos, compras, vendas e resultado ([coluna inf_trimestral_fii_ativo_2026.csv: Tipo](<https://dados.cvm.gov.br/dados/FII/DOC/INF_TRIMESTRAL/DADOS/inf_trimestral_fii_2026.zip>); SILO: só registrada); Demonstrações financeiras auditadas de fundo ([p. 18](<https://filemanager-cdn.mziq.com/published/76cc1bcf-2c73-43ec-aedb-71ae579cdfcd/08b59f6c-7264-469c-8dc4-9333c1bbe224_32400250000105-IFP26092026V01-001329255.pdf>); SILO: só registrada); CDA: blocos 3, 5, 7, 8 e confidencial ([coluna cda_fi_BLC_8_202608.csv: TP_ATIVO](<https://dados.cvm.gov.br/dados/FI/DOC/CDA/DADOS/cda_fi_202608.zip>); SILO: só registrada); Relatório gerencial ([p. 11](<https://filemanager-cdn.mziq.com/published/15312117-8e09-410c-96b1-c1ba3a159171/d35fd708-3f81-4db0-a19a-b2e5003b56b2_97521225000125-REL05082026V01-001277999.pdf>); SILO: planejada); PREVIC: carteira dos planos dos fundos de pensão ([coluna CNPJ_FUNDOS_EXCLUSIVOS](<https://www.gov.br/previc/pt-br/acesso-a-informacao-1/dados-abertos/demonstrativos-investimentos/di-1o-semestre-2026.zip/@@download/file>); SILO: ausente) |
| Regras do fundo | Lâmina e extrato de fundos ([coluna lamina_fi_202611.csv: TAXA_ADM](<https://dados.cvm.gov.br/dados/FI/DOC/LAMINA/DADOS/lamina_fi_202611.zip>); SILO: lida); Ato do administrador: emissão de cotas, constituição e encerramento ([p. 3](<https://hemeradtvm.com.br/wp-content/uploads/2024/10/2026-06-03_FIDC-LEPTA-SPECIAL_IPA-SUPLEMENTO-SR-4-VL.pdf>); SILO: só registrada); Assembleia de cotistas ([p. 2](<https://site-idsf-files.s3.amazonaws.com/Documents/3460126112025%20-%20SINAI%20-%20ASSEMBLEIA.pdf?versionId=4mIrcf6MUwwMRv1INXASsBdLuddClsn4>); SILO: planejada); Prospecto de oferta de cotas ([p. 98](<https://manaticm.com/wp-content/uploads/2026/09/Manati-Value-Opportunities-Prospecto-Definitivo.pdf>); SILO: só registrada); Regulamento de fundo ([p. 34](<https://www.cataliseinvestimentos.com/wp-content/uploads/pdfs/gestao/directcon_fundo_de_investimento_em_direitos_creditorios_de_responsabilidade_limitada.pdf>); SILO: planejada) |
| Prestador de serviço do fundo | Cadastro de administradores de carteira e de FII ([coluna cad_adm_cart_pj.csv: CATEG_REG](<https://dados.cvm.gov.br/dados/ADM_CART/CAD/DADOS/cad_adm_cart.zip>); SILO: ausente) |
| Lastro | Informe mensal de CRI, CRA e outros títulos: dados gerais, créditos e desembolso ([coluna inf_mensal_cri_geral_2026.csv: Detalhamento_Lastro](<https://dados.cvm.gov.br/dados/SECURIT/DOC/INF_MENSAL_CRI/DADOS/inf_mensal_cri_2026.zip>); SILO: só registrada); Informe mensal de FIDC: tabelas III, V, VII, IX, X_1 e X_5 ([coluna inf_mensal_fidc_tab_VII_202611.csv: TAB_VII_D_2_VL_RECOMPRA](<https://dados.cvm.gov.br/dados/FIDC/DOC/INF_MENSAL/DADOS/inf_mensal_fidc_202611.zip>); SILO: só registrada) |
| Cedente ou originador | nenhuma fonte aberta |
| Devedor ou sacado | Termo de securitização de CRI e CRA e aditamentos ([p. 10](<https://www.azimutbrasil.com.br/wp-content/uploads/2023/09/CRI-Raia-Drogasil-III_Termo-de-Securitizacao_v.-assinada4766960.1.pdf>); SILO: planejada) |
| Preço de mercado | Informe mensal de FIDC: tabelas III, V, VII, IX, X_1 e X_5 ([coluna inf_mensal_fidc_tab_IX_202611.csv: TAB_IX_A1_1_2_COMPRA_MEDIA](<https://dados.cvm.gov.br/dados/FIDC/DOC/INF_MENSAL/DADOS/inf_mensal_fidc_202611.zip>); SILO: só registrada) |
| Tarifa ou concessão regulada | ANEEL: tarifas homologadas das distribuidoras ([coluna DatInicioVigencia](<https://dadosabertos.aneel.gov.br/dataset/5a583f3e-1646-4f67-bf0f-69db4203e89e/resource/9af99ef4-376a-4493-a075-5e48ab4da51b/download/tarifas-homologadas-distribuidoras-energia-eletrica.parquet>); SILO: ausente) |
| Data prevista de divulgação | Calendário de eventos corporativos ([p. 1](<https://ri.magazineluiza.com.br/Download/MGLU3_2026_Calendario-Eventos-Corporativos?=Lte6eFVmfz46wZ3E8hb78w%3D%3D>); SILO: só registrada) |
| Vínculo do administrador com outra entidade | FRE: comitês, parentesco e relações de subordinação ([coluna Tipo_Relacao](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_2026.zip>); SILO: ausente) |
| Valor justo ou preço de laudo | Laudo de avaliação ([p. 34](<https://api.mziq.com/mzfilemanager/v2/d/af0b07a8-e6ab-4a8b-9a06-2330d4bf7d1f/d1992d07-ca62-d6cc-44bb-1f3a01909daf?origin=2>); SILO: só registrada) |
| Prática de governança | Informe do código de governança (pratique ou explique) ([coluna Principio](<https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/CGVN/DADOS/cgvn_cia_aberta_2026.zip>); SILO: ausente) |
| O valor de um imóvel ou ativo, ou a taxa usada para calculá-lo | Informe anual de FII: processos, transações, valor dos imóveis e prestadores ([coluna inf_anual_fii_ativo_valor_contabil_2026.csv: Valor](<https://dados.cvm.gov.br/dados/FII/DOC/INF_ANUAL/DADOS/inf_anual_fii_2026.zip>); SILO: parada); Demonstrações financeiras auditadas de fundo ([p. 4](<https://www.hedgeinvest.com.br/arquivos/HOFC/Demonstracoes_Financeiras/2025_12_HOFC_Demonstracao_Financeira.pdf>); SILO: só registrada); Laudo de avaliação de imóvel de FII ([p. 19](<https://apicatalog.mziq.com/filemanager/v2/d/6c9024d6-373a-4a14-843a-ef5dd645d6be/89888eca-667f-8cf8-64d9-8f993d9746d2?origin=1>); SILO: só registrada) |
| O resultado da verificação do lastro dos direitos creditórios | Demonstrativo trimestral de FIDC ([p. 1](<https://filemanager-cdn.mziq.com/published/3ddbc381-225f-4a14-b4c4-d4e7a6919ce6/f63c6a90-2d26-443a-84ac-188fc22f63e3_38082159000175-IFP14082026V01-001292769.pdf>); SILO: só registrada) |
| Créditos vencidos e não pagos de um fundo ou certificado, por prazo | Informe mensal de CRI, CRA e outros títulos: dados gerais, créditos e desembolso ([coluna inf_mensal_cri_creditos_2026.csv: Nao_Pagos_Acima361Dias](<https://dados.cvm.gov.br/dados/SECURIT/DOC/INF_MENSAL_CRI/DADOS/inf_mensal_cri_2026.zip>); SILO: só registrada); Demonstrações financeiras auditadas de fundo ([p. 20](<https://site-idsf-files.s3.amazonaws.com/Documents/420231122025%20-%20BOREAL%20I%20-%20DF.pdf?versionId=ZRm0b94PSHBQPYFRXuZAdP7sUxeDhn_X>); SILO: só registrada); Relatório de rating de cotas e de certificados ([p. 3](<https://grupoiox.com.br/assets/pfds/Relatorio-de-Monitoramento-Rating-Austin-4T25_FIDC-IOX-I_-27.Mai_.26.pdf>); SILO: planejada) |
| O endereço de um documento, com a chave de quem o emitiu | Documentos eventuais de fundos (índice aberto com links) ([coluna LINK_ARQ](<https://dados.cvm.gov.br/dados/FI/DOC/EVENTUAL/DADOS/eventual_fi_2026.csv>); SILO: ausente) |
| Um evento que abre a avaliação ou a liquidação antecipada de um fundo, com o seu limite | Regulamento de fundo ([p. 48](<https://www.cataliseinvestimentos.com/wp-content/uploads/pdfs/gestao/directcon_fundo_de_investimento_em_direitos_creditorios_de_responsabilidade_limitada.pdf>); SILO: planejada) |
| A reapresentação de um documento já entregue | Entrega de documentos de fundos ([coluna fi_entrega_documento_202611.csv: Tipo_Apresentacao](<https://dados.cvm.gov.br/dados/FI/DOC/ENTREGA/DADOS/fi_entrega_documento_202611.zip>); SILO: ausente) |
| Contas enviadas ao regulador | ANAC: demonstrações contábeis das empresas aéreas ([coluna B](<https://www.gov.br/anac/pt-br/assuntos/dados-e-estatisticas/demonstracoes-contabeis/2025/compilado_2025.xlsx/@@download/file>); SILO: ausente); ANS: contas trimestrais das operadoras de planos de saúde ([coluna VL_SALDO_FINAL](<https://dadosabertos.ans.gov.br/FTP/PDA/demonstracoes_contabeis/2026/3T2026.zip>); SILO: ausente) |
| Prazo da concessão ou autorização | ANEEL: usinas, potência e prazo da outorga (SIGA) ([coluna DatFimVigencia](<https://dadosabertos.aneel.gov.br/dataset/6d90b77c-c5f5-4d81-bdec-7bc619494bb9/resource/11ec447d-698d-4ab8-977f-b424d5deee6a/download/siga-empreendimentos-geracao.csv>); SILO: ausente) |
<!-- end:facts -->

### Candidatas pela regra simples

**A ordem que vale é a do [queue.csv](queue.csv), não a desta tabela.** Aqui faltam as 6 mudanças por julgamento.

<!-- table:queue -->
| Ordem | Fonte | Valor | Esforço | Acesso | Pergunta que ela responde |
| --- | --- | --- | --- | --- | --- |
| 1 | ANS: contas trimestrais das operadoras de planos de saúde | 3 | 1 | aberto | Quais operadoras de saúde estão perdendo margem e capital antes do balanço da holding? |
| 2 | Parecer do auditor, do conselho fiscal e do comitê de auditoria (tabela da DFP e do ITR) | 3 | 1 | aberto | Quais companhias tiveram ressalva, opinião adversa ou negativa de opinião? |
| 3 | FRE: participação em sociedades (controladas e coligadas) | 3 | 1 | aberto | A que grupo pertence este CNPJ, e com qual participação? |
| 4 | ANEEL: composição societária dos agentes do setor elétrico (Polímero) | 3 | 2 | aberto | Quem controla cada empresa de energia, incluindo as SPEs fechadas que emitem debêntures? |
| 5 | Demonstrativo trimestral de FIDC | 3 | 2 | aberto | Em que FIDC o custodiante achou créditos sem lastro, e quanto do patrimônio eles representam? |
| 6 | Relatório de rating de cotas e de certificados | 3 | 2 | aberto | Que cotas de FIDC foram rebaixadas, e com que subordinação? |
| 7 | Relatório de agência de rating | 3 | 2 | aberto | Quais emissores tiveram o rating rebaixado neste trimestre, por qual agência? |
| 8 | Relatório anual do agente fiduciário | 3 | 2 | aberto | Quais emissores estão perto de romper um covenant, e quais fundos têm o papel? |
| 9 | Assembleia de titulares de CRI e CRA | 3 | 3 | aberto | Que CRI e CRA pediram waiver ou tiveram vencimento antecipado neste mês? |
| 10 | Termo de securitização de CRI e CRA e aditamentos | 3 | 3 | aberto | Que CRI e CRA têm covenant de dívida líquida/EBITDA, com que limite, e que fundos os têm? |
| 11 | Escritura de debêntures: covenants, garantias e fiadores | 3 | 3 | aberto | Qual é o limite, a definição de EBITDA e o fiador de cada debênture da carteira? |
| 12 | Assembleia de debenturistas (waiver, vencimento antecipado, repactuação) | 3 | 3 | aberto | Quais emissores pediram waiver de covenant ou suspensão de vencimento antecipado neste ano? |
| 13 | Release e apresentação de resultados | 3 | 3 | aberto | Como evoluíram o covenant e os indicadores operacionais do emissor no último trimestre? |
| 14 | Notas explicativas e demonstrações completas (PDF) | 3 | 3 | aberto | Quais empréstimos bancários têm covenant, qual o nível medido e quem garante? |
| 15 | Relatório gerencial | 3 | 3 | aberto | Que CRI em carteira de FII estão em renegociação, e o que o gestor diz da garantia? |
| 16 | Assembleia de cotistas | 3 | 3 | aberto | Que FIDC reduziram a subordinação mínima ou perdoaram um evento de avaliação neste ano? |
| 17 | Regulamento de fundo | 3 | 3 | aberto | Que FIDC estão perto da subordinação mínima do próprio regulamento? |
| 18 | Documentos de recuperação judicial, falência e liquidação de companhias abertas | 3 | 3 | aberto | Qual o deságio e o prazo que o plano propõe a cada classe de credores? |
| 19 | Formulário 20-F de emissores brasileiros | 3 | 3 | aberto | Quais emissores brasileiros listados nos EUA têm limites de covenant que mudam nos próximos anos, e em qual emissão? |
| 20 | Sites dos agentes fiduciários (relatórios de emissores fechados, CRI, CRA e notas comerciais) | 3 | 3 | aberto | Qual é o saldo devedor e a garantia dos papéis de emissores fechados que os fundos têm em carteira? |
| 21 | ANAC: demonstrações contábeis das empresas aéreas | 2 | 1 | aberto | Como se comparam os custos da LATAM Brasil com os da Azul e da Gol? |
| 22 | Anatel: multas constituídas | 2 | 1 | aberto | Quanto cada operadora ainda deve em multas da Anatel? |
| 23 | ANEEL: autos de infração | 2 | 1 | aberto | Quais distribuidoras acumulam multas da ANEEL, e por qual motivo? |
| 24 | ANEEL: tarifas homologadas das distribuidoras | 2 | 1 | aberto | Quando e quanto muda a tarifa de cada distribuidora listada? |
| 25 | Banco Central: penalidades em processo sancionador | 2 | 1 | aberto | Quais instituições foram multadas pelo Banco Central, e a multa foi paga? |
| 26 | Programas de recompra de ações | 2 | 1 | aberto | Que companhias têm recompra aberta, até quando e de quantas ações? |
| 27 | Informe mensal de CRI, CRA e outros títulos: dados gerais, créditos e desembolso | 2 | 1 | aberto | Que CRI têm créditos vencidos há mais de 180 dias, quem é o agente fiduciário e que garantia existe? |
| 28 | CGU: empresas inidôneas, suspensas e punidas (CEIS e CNEP) | 2 | 1 | aberto | Quais emissores, cedentes ou sacados estão impedidos de contratar com o governo? |
| 29 | Calendário de eventos corporativos | 2 | 1 | aberto | Quando cada companhia divulga o resultado, e quem adiou a data? |
| 30 | Ofertas de crowdfunding e cadastro das plataformas | 2 | 1 | aberto | Que empresas menores captaram por plataforma, quanto e com quantos investidores? |
| 31 | Balancete mensal de ETF | 2 | 1 | aberto | Quanto cresceu o patrimônio de cada ETF, e quanto ele paga de taxa? |
| 32 | Carteira de FIDC e de ETF (CDA) | 2 | 1 | aberto | Que fundos de cotas estão expostos a um FIDC com problema, e quanto têm? |
| 33 | Informe mensal de FIDC: tabelas III, V, VII, IX, X_1 e X_5 | 2 | 1 | aberto | Em que FIDC a recompra pelo cedente esconde a inadimplência? |
| 34 | Informe anual de FII: processos, transações, valor dos imóveis e prestadores | 2 | 1 | aberto | Que FII respondem a processos com perda provável, e de que valor? |
| 35 | FRE: auditor independente e honorários | 2 | 1 | aberto | Quem audita a companhia, desde quando, e por que trocou? |
| 36 | FRE: títulos no exterior e negociação em mercado estrangeiro | 2 | 1 | aberto | Quanto a companhia deve em bonds, e quando vencem? |
| 37 | FRE: remuneração máxima, média, variável e em ações | 2 | 1 | aberto | O bônus pago seguiu a meta, e quanto ganhou o executivo mais bem pago? |
| 38 | Entrega de documentos de fundos | 2 | 1 | aberto | Quais fundos entregam atrasado ou reapresentam a carteira e o balancete com mais frequência? |
| 39 | Documentos eventuais de fundos (índice aberto com links) | 2 | 1 | aberto | Quais fundos tiveram parecer com ressalva ou abstenção de opinião, e onde está o regulamento em vigor de cada um? |
| 40 | CDA: blocos 3, 5, 7, 8 e confidencial | 2 | 1 | aberto | Que fundos têm letras financeiras ou CDB de um banco, e quanto do patrimônio? |
| 41 | Cadastro de administradores de carteira e de FII | 2 | 1 | aberto | Que gestores e administradores de fundos perderam o registro na CVM, e que fundos eles ainda têm? |
| 42 | Informe do código de governança (pratique ou explique) | 2 | 1 | aberto | Que companhias não têm comitê de auditoria ou plano de sucessão? |
| 43 | Cadastro geral da CVM e cadastros de participantes | 2 | 1 | aberto | Este CNPJ é registrado na CVM como o quê, desde quando, e está ativo? |
| 44 | Formulário cadastral (FCA): auditor, escriturador, situação do emissor e país de negociação | 2 | 1 | aberto | Quem é o escriturador e o auditor, e desde quando o emissor está em recuperação? |
| 45 | Fatos XBRL da SEC (companyfacts) | 2 | 1 | aberto | O que a companhia informou à SEC em dólares difere do que informou à CVM em reais, e quando mudou? |
| 46 | ANEEL: usinas, potência e prazo da outorga (SIGA) | 2 | 2 | aberto | Quais concessões de geração vencem antes da dívida do emissor? |
| 47 | Termo de emissão de nota comercial | 2 | 2 | aberto | Quanto cada emissor deve em notas comerciais, com qual prazo e garantia? |
| 48 | Comunicação sobre demandas societárias | 2 | 2 | aberto | Quais companhias respondem a arbitragem de acionistas, e de que valor? |
| 49 | Processos sancionadores da CVM | 2 | 2 | aberto | Que emissores, gestoras e auditores respondem a processo da CVM, e em que fase? |
| 50 | Aviso aos debenturistas (resgate, amortização, repactuação) | 2 | 2 | aberto | Quais debêntures serão resgatadas antes do vencimento, em que data e com qual prêmio? |
| 51 | Diário Oficial da União | 2 | 2 | aberto | Que contratos, penalidades e concessões do governo federal citam hoje um emissor? |
| 52 | Informe trimestral de FII: ativos, inquilinos, compras, vendas e resultado | 2 | 2 | aberto | Que FII têm CRI de uma mesma securitizadora ou emissão, e quanto? |
| 53 | FRE: comitês, parentesco e relações de subordinação | 2 | 2 | aberto | Que companhias têm administradores ligados ao controlador ou a um cliente? |
| 54 | Ato do administrador: emissão de cotas, constituição e encerramento | 2 | 2 | aberto | A que spread sobre o CDI cada FIDC emite cotas seniores hoje? |
| 55 | Comunicação sobre transação entre partes relacionadas | 2 | 2 | aberto | Que contratos relevantes o controlador fechou com a companhia, e de que valor? |
| 56 | Aquisição ou alienação de participação relevante (5%) | 2 | 2 | aberto | Que gestora passou de 5% do capital de uma companhia nesta semana? |
| 57 | Relatório anual, relato integrado e relatório de sustentabilidade | 2 | 3 | aberto | Quanto cada companhia emite por escopo, e a emissão caiu? |
| 58 | Ata do conselho de administração e da diretoria | 2 | 3 | aberto | Que dívidas e garantias os conselhos aprovaram neste mês? |
| 59 | Demonstrações financeiras auditadas de fundo | 2 | 3 | aberto | Que fundos têm ressalva do auditor sobre o valor da carteira, e por quê? |
| 60 | Fato relevante e comunicado ao mercado de fundo | 2 | 3 | aberto | Que FII perderam um inquilino neste mês, e quanto da receita ele pagava? |
| 61 | Prospecto de oferta de cotas | 2 | 3 | aberto | Que ofertas de FII compram ativos de uma parte relacionada ao gestor? |
| 62 | Laudo de avaliação de imóvel de FII | 2 | 3 | aberto | Que taxa de desconto sustenta o valor patrimonial dos imóveis de cada FII? |
| 63 | Fato relevante e comunicado ao mercado | 2 | 3 | aberto | Quais companhias anunciaram aquisição, renegociação de dívida ou troca de controle no mês? |
| 64 | PREVIC: carteira dos planos dos fundos de pensão | 2 | 3 | aberto | Qual fundo de pensão é o dono de cada fundo exclusivo que tem debêntures? |
| 65 | Acordo de acionistas | 2 | 3 | aberto | Quem forma o bloco de controle, com quantas ações, e até quando? |
| 66 | Laudo de avaliação | 2 | 3 | aberto | Quanto o avaliador disse que a ação vale, e quanto o controlador ofereceu? |
| 67 | ANP: multas aplicadas | 1 | 1 | aberto | Quais petroleiras têm multas altas em recurso na ANP? |
| 68 | FRE: títulos conversíveis e titulares de dívida | 1 | 1 | aberto | Quantas pessoas físicas têm debêntures da companhia? |
| 69 | FRE: classes de ações e posição por classe | 1 | 1 | aberto | Quem tem as ações preferenciais de cada classe? |
| 70 | FRE: empregados e administradores por região, gênero, raça, idade e PCD | 1 | 1 | aberto | Quantos empregados a companhia tem, onde, e como mudou? |
<!-- end:queue -->

### Todas as fontes

<!-- table:sources -->
| Fonte | Documentos | Formato | Chaves impressas | Acesso | Termos | SILO-BZ | Candidata |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Demonstrações adicionais: pro forma, regulatórias e SUSEP | 550 | pdf | cnpj | aberto | não lidos | só registrada | não |
| Relatório anual, relato integrado e relatório de sustentabilidade | 256 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Parecer do auditor, do conselho fiscal e do comitê de auditoria (tabela da DFP e do ITR) | 3779 | csv | cnpj | aberto | não lidos | só registrada | sim |
| Comunicado de mudança de auditor | 92 | pdf | cnpj | aberto | não lidos | só registrada | não |
| Ata do conselho de administração e da diretoria | 5957 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Programas de recompra de ações | 1953 | csv | cnpj | aberto | não lidos | ausente | sim |
| Termo de emissão de nota comercial | 33 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Ata de comitê de auditoria, conselho fiscal e conselho consultivo | 975 | pdf | cnpj | aberto | não lidos | só registrada | não |
| Cadastro, DFP, ITR, FCA (código de negociação) e registro IPE | não contado | csv | cnpj, cvm_code | aberto | não lidos | lida | não |
| Políticas, regimentos, código de conduta e estatuto | 1326 | pdf | cnpj | aberto | não lidos | só registrada | não |
| Calendário de eventos corporativos | 839 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Comunicação sobre demandas societárias | 35 | pdf | cnpj, process_number | aberto | não lidos | só registrada | sim |
| Ofertas de crowdfunding e cadastro das plataformas | 2660 | csv | cnpj | aberto | não lidos | ausente | sim |
| Processos sancionadores da CVM | 609 | csv | process_number | aberto | não lidos | ausente | sim |
| Escritura de debêntures: covenants, garantias e fiadores | 456 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Escritura de debêntures: taxa e indexador | 456 | pdf | cnpj | aberto | não lidos | planejada | não |
| Assembleia de debenturistas (waiver, vencimento antecipado, repactuação) | 1094 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Aviso aos debenturistas (resgate, amortização, repactuação) | 382 | pdf | asset_code, cnpj | aberto | não lidos | só registrada | sim |
| Relatório Proventos (formulário de provento da companhia) | 687 | pdf | cnpj, isin | bloqueado | não lidos | só registrada | não |
| Release e apresentação de resultados | 3155 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Notas explicativas e demonstrações completas (PDF) | 1635 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Documentos entregues às bolsas estrangeiras (20-F, formulários 3 e 4) | 84 | pdf | cnpj | aberto | não lidos | só registrada | não |
| FRE: auditor independente e honorários | 965 | csv | cnpj, cvm_code | aberto | não lidos | ausente | sim |
| FRE: comitês, parentesco e relações de subordinação | 15350 | csv | cnpj | aberto | não lidos | ausente | sim |
| Formulário de referência: capital, free float e valores mobiliários de dívida | 5468 | csv | cnpj | aberto | não lidos | lida | não |
| FRE: títulos no exterior e negociação em mercado estrangeiro | 170 | csv | cnpj | aberto | não lidos | ausente | sim |
| FRE: acionistas, remuneração por órgão, partes relacionadas e administradores | 56725 | csv | cnpj | aberto | não lidos | planejada | não |
| FRE: títulos conversíveis e titulares de dívida | 333 | csv | cnpj | aberto | não lidos | ausente | sim |
| FRE: remuneração máxima, média, variável e em ações | 9581 | csv | cnpj | aberto | não lidos | ausente | sim |
| FRE: classes de ações e posição por classe | 2311 | csv | cnpj | aberto | não lidos | ausente | sim |
| FRE: participação em sociedades (controladas e coligadas) | 6465 | csv | cnpj | aberto | não lidos | ausente | sim |
| FRE: empregados e administradores por região, gênero, raça, idade e PCD | 23976 | csv | cnpj | aberto | não lidos | ausente | sim |
| Informe do código de governança (pratique ou explique) | 19440 | csv | cnpj, cvm_code | aberto | não lidos | ausente | sim |
| Negociação de administradores e controladores (VLMO) | 53775 | csv, pdf | cnpj | aberto | não lidos | planejada | não |
| Documentos de recuperação judicial, falência e liquidação de companhias abertas | 303 | pdf | cnpj, process_number | aberto | não lidos | só registrada | sim |
| Fato relevante e comunicado ao mercado | 5830 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Prospecto e lâmina de oferta | 32 | pdf | cnpj | aberto | não lidos | só registrada | não |
| Posição individual: companhia, controladas e coligadas | 3096 | pdf | cnpj, cvm_code | bloqueado | não lidos | só registrada | não |
| Cadastro geral da CVM e cadastros de participantes | 219645 | csv | cnpj, cvm_code | aberto | não lidos | ausente | sim |
| Ofertas públicas de distribuição | 15768 | csv, pdf | cnpj | aberto | não lidos | lida | não |
| Relatório de agência de rating | 439 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Formulário cadastral (FCA): auditor, escriturador, situação do emissor e país de negociação | 683 | csv | cnpj | aberto | não lidos | só registrada | sim |
| Comunicação sobre transação entre partes relacionadas | 233 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Aquisição ou alienação de participação relevante (5%) | 722 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Acordo de acionistas | 95 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Assembleia de acionistas, pedidos de voto múltiplo e de inclusão de candidatos | 6877 | pdf | cnpj | aberto | não lidos | só registrada | não |
| Aviso aos acionistas (proventos e aumento de capital) | 1224 | pdf | cnpj | aberto | não lidos | só registrada | não |
| Regime FÁCIL: formulário, informações semestrais e dispensas | 20 | pdf | cnpj | aberto | não lidos | só registrada | não |
| Carta anual de governança e de políticas públicas (estatais) | 17 | pdf | cnpj | aberto | não lidos | só registrada | não |
| Edital de OPA | 19 | pdf | cnpj | aberto | não lidos | só registrada | não |
| Relatório anual do agente fiduciário | 1245 | pdf | asset_code, cnpj, isin | aberto | não lidos | só registrada | sim |
| Laudo de avaliação | 109 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Informe mensal de CRI, CRA e outros títulos: dados gerais, créditos e desembolso | 24027 | csv | cnpj, isin | aberto | não lidos | só registrada | sim |
| Falência e recuperação na página de certificados | não contado | pdf | nenhuma | bloqueado | não lidos | ausente | não |
| Avisos e informes periódicos na página de certificados | não contado | pdf | nenhuma | bloqueado | não lidos | ausente | não |
| Escrituras e instrumentos de emissão de outros títulos de securitização | não contado | pdf | nenhuma | bloqueado | não lidos | ausente | não |
| Assembleia de titulares de CRI e CRA | não contado | pdf | cnpj | aberto | não lidos | planejada | sim |
| Informe mensal de CRI, CRA e outros títulos: séries, fluxo e devedores | 48173 | csv | asset_code, cnpj, isin | aberto | não lidos | lida | não |
| Documentos de oferta e de registro de CRI e CRA | não contado | pdf | nenhuma | bloqueado | não lidos | ausente | não |
| Termo de securitização de CRI e CRA e aditamentos | 4192 | pdf | cnpj, isin | aberto | não lidos | planejada | sim |
| Demonstrações financeiras do patrimônio separado de CRI e CRA | 1512 | csv, pdf | cnpj, isin | aberto | não lidos | só registrada | não |
| Informe diário de ETF | 29450 | xml | nenhuma | bloqueado | não lidos | só registrada | não |
| Balancete mensal de ETF | 1355 | csv | cnpj | aberto | não lidos | só registrada | sim |
| Carteira de FIDC e de ETF (CDA) | 6027 | csv | asset_code, cnpj | aberto | não lidos | só registrada | sim |
| Informe mensal de FIDC: tabelas III, V, VII, IX, X_1 e X_5 | 4613 | csv | cnpj | aberto | não lidos | só registrada | sim |
| Informe mensal estruturado de FIDC, FII e Fiagro | 57569 | csv, xml | cnpj | aberto | não lidos | lida | não |
| Demonstrativo trimestral de FIDC | 9686 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Informe anual de FII: processos, transações, valor dos imóveis e prestadores | 417 | csv | cnpj, process_number | aberto | não lidos | parada | sim |
| Cabeçalhos dos informes trimestral e anual e das demonstrações de FII | 455 | csv | cnpj | aberto | não lidos | parada | não |
| Informe trimestral de FII: imóveis | 16797 | csv | cnpj | aberto | não lidos | lida | não |
| Informe trimestral de FII: ativos, inquilinos, compras, vendas e resultado | 3944 | csv | asset_code, cnpj | aberto | não lidos | só registrada | sim |
| Demonstrações financeiras de devedores ou coobrigados | 21 | pdf | nenhuma | bloqueado | não lidos | só registrada | não |
| Entrega de documentos de fundos | 109751 | csv | cnpj | aberto | não lidos | ausente | sim |
| Aviso de rendimentos e amortizações | 2861 | xml | cnpj | aberto | não lidos | lida | não |
| Documentos eventuais de fundos (índice aberto com links) | 150180 | csv | cnpj | aberto | não lidos | ausente | sim |
| Lâmina e extrato de fundos | 1043 | csv | cnpj | aberto | não lidos | lida | não |
| Demonstrações financeiras auditadas de fundo | 2706 | pdf | asset_code, cnpj | aberto | não lidos | só registrada | sim |
| CDA: títulos públicos, cotas, ações e debêntures | não contado | csv | cnpj | aberto | não lidos | lida | não |
| CDA: blocos 3, 5, 7, 8 e confidencial | 471817 | csv | cnpj | aberto | não lidos | só registrada | sim |
| Ato do administrador: emissão de cotas, constituição e encerramento | 1601 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Cadastro de administradores de carteira e de FII | 3222 | csv | cnpj | aberto | não lidos | ausente | sim |
| Relatório gerencial | 2856 | pdf | asset_code, cnpj | aberto | não lidos | planejada | sim |
| Fato relevante e comunicado ao mercado de fundo | 3784 | pdf | cnpj | aberto | não lidos | só registrada | sim |
| Assembleia de cotistas | 8499 | pdf | cnpj | aberto | não lidos | planejada | sim |
| Informes de FII, Fiagro e FIP | não contado | csv | cnpj | aberto | não lidos | lida | não |
| Anúncios, lâminas e formulários de oferta de cotas | 2706 | pdf | nenhuma | bloqueado | não lidos | só registrada | não |
| Prospecto de oferta de cotas | 225 | pdf | cnpj, isin | aberto | não lidos | só registrada | sim |
| Outros relatórios e documentos de fundo | 613 | pdf | nenhuma | bloqueado | não lidos | só registrada | não |
| Informe diário, perfil mensal e balancete de fundos financeiros | 486924 | csv | cnpj | aberto | não lidos | lida | não |
| Laudo de avaliação de imóvel de FII | 42 | pdf | cnpj, ticker | aberto | [lidos](<https://www.hedgeinvest.com.br/arquivos/HGBS/Outros%5FMateriais/HGBS%5FLaudo%5Fde%5FAvaliacao%5FBauru%5F2025%5F11.pdf>) | só registrada | sim |
| Aviso aos cotistas e proventos em dinheiro | 2015 | pdf, xml | nenhuma | bloqueado | não lidos | só registrada | não |
| Relatório de rating de cotas e de certificados | 941 | pdf | cnpj | aberto | não lidos | planejada | sim |
| Cadastro de fundos | não contado | csv | cnpj | aberto | não lidos | lida | não |
| Regulamento de fundo | 6678 | pdf | cnpj | aberto | não lidos | planejada | sim |
| Atos societários e políticas da securitizadora | não contado | pdf | nenhuma | bloqueado | não lidos | ausente | não |
| ANAC: demonstrações contábeis das empresas aéreas | 13 | xlsx, pdf | nenhuma | aberto | [lidos](<https://www.gov.br/anac/pt-br/assuntos/dados-e-estatisticas/demonstracoes-contabeis/demonstracoes-contabeis-de-empresas-aereas-2025>) | ausente | sim |
| Anatel: multas constituídas | 68612 | csv | cnpj | aberto | [lidos](<https://www.gov.br/anatel/pt-br/dados/dados-abertos>) | ausente | sim |
| ANBIMA Data: documentos das debêntures | não contado | pdf, html | asset_code | aberto | [lidos](<https://www.anbima.com.br/pt_br/termos-de-uso.htm>) | ausente | não |
| ANBIMA: características, agenda e taxas de debêntures, CRI e CRA, classes de fundos e feriados | não contado | html | asset_code | aberto | [lidos](<https://www.anbima.com.br/pt_br/termos-de-uso.htm>) | lida | não |
| ANEEL: autos de infração | 1639 | csv, xml | cnpj | aberto | [lidos](<https://dadosabertos.aneel.gov.br/api/3/action/package_show?id=auto-de-infracao>) | ausente | sim |
| ANEEL: usinas, potência e prazo da outorga (SIGA) | 24767 | csv, xml | nenhuma | aberto | [lidos](<https://dadosabertos.aneel.gov.br/api/3/action/package_show?id=siga-sistema-de-informacoes-de-geracao-da-aneel>) | ausente | sim |
| ANEEL: composição societária dos agentes do setor elétrico (Polímero) | 1173901 | csv, pdf | cnpj | aberto | [lidos](<https://dadosabertos.aneel.gov.br/api/3/action/package_show?id=composicao-societaria-polimero>) | ausente | sim |
| ANEEL: tarifas homologadas das distribuidoras | 336175 | csv, xml | cnpj | aberto | [lidos](<https://dadosabertos.aneel.gov.br/api/3/action/package_show?id=tarifas-distribuidoras-energia-eletrica>) | ausente | sim |
| ANP: multas aplicadas | 3004 | csv, xlsx | cnpj | aberto | [lidos](<https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/multas-aplicadas-com-vencimento-a-partir-de-2016>) | ausente | sim |
| ANS: contas trimestrais das operadoras de planos de saúde | 715567 | csv | cnpj | aberto | não lidos | ausente | sim |
| ANTAQ: multas, processos julgados e outorgas portuárias | não contado | csv | cnpj | aberto | não lidos | ausente | não |
| ANTT: penalidades de concessionárias de ferrovia | não contado | csv, json, pdf | cnpj | bloqueado | não lidos | ausente | não |
| B3: contratos em aberto de derivativos agrícolas | não contado | csv | ticker | bloqueado | não lidos | ausente | não |
| B3: arquivo de prospectos de CRA | não contado | pdf | asset_code | bloqueado | não lidos | ausente | não |
| B3: preços, derivativos, aluguel, índices, eventos e negociação de renda fixa | não contado | txt, csv, json, xml | isin, ticker | aberto | não lidos | lida | não |
| Banco Central: balancetes mensais (Cosif) e SCR.data | não contado | csv, pdf | cnpj | aberto | [lidos](<https://dadosabertos.bcb.gov.br/api/3/action/package_show?id=ifs-balancetes>) | planejada | não |
| Banco Central: IF.data (contas trimestrais dos bancos) | não contado | json | cnpj | bloqueado | [lidos](<https://dadosabertos.bcb.gov.br/api/3/action/package_search?q=ifdata&rows=5>) | planejada | não |
| Banco Central: instituições em intervenção ou liquidação | não contado | json | cnpj | bloqueado | [lidos](<https://dadosabertos.bcb.gov.br/api/3/action/package_show?id=instituicoes-submetidas-a-regimes-de-resolucao>) | ausente | não |
| Banco Central: penalidades em processo sancionador | não contado | json | cnpj | aberto | [lidos](<https://dadosabertos.bcb.gov.br/api/3/action/package_search?q=processo+administrativo+sancionador+penalidades&rows=8>) | ausente | sim |
| Banco Central: séries (SGS), PTAX e expectativas Focus | 35 | json | nenhuma | aberto | não lidos | lida | não |
| BNDES: operações de financiamento contratadas (não automáticas) | não contado | csv, pdf | cnpj | bloqueado | não lidos | ausente | não |
| Central de Balanços (SPED): demonstrações de companhias fechadas | não contado | pdf, xml | cnpj | bloqueado | não lidos | ausente | não |
| CGU: empresas inidôneas, suspensas e punidas (CEIS e CNEP) | 25422 | csv | cnpj | aberto | não lidos | ausente | sim |
| CNJ DataJud: metadados de processos judiciais | não contado | json | cnpj, process_number | exige login | [lidos](<https://atos.cnj.jus.br/atos/detalhar/6972>) | parada | não |
| CNJ DJEN: publicações judiciais | não contado | json | cnpj, process_number | bloqueado | não lidos | lida | não |
| Diário Oficial da União | 2539 | html, xml, pdf | cnpj | aberto | não lidos | ausente | sim |
| Ibama: autos de infração ambiental | não contado | csv, json, xml | cnpj | bloqueado | não lidos | ausente | não |
| PGFN: dívida ativa da União e do FGTS | 26 | csv | cnpj | aberto | não lidos | lida | não |
| PREVIC: carteira dos planos dos fundos de pensão | 13172 | xlsx | cnpj | aberto | não lidos | ausente | sim |
| Querido Diário: diários oficiais dos municípios | não contado | json, txt, pdf | cnpj | aberto | não lidos | ausente | não |
| Fitch Ratings | não contado | html, pdf | nenhuma | bloqueado | não lidos | ausente | não |
| Moody's e Moody's Local Brasil | não contado | html, pdf | nenhuma | bloqueado | [lidos](<https://www.moodys.com/web/en/us/legal/terms-of-use.html>) | ausente | não |
| S&P Global Ratings Brasil | não contado | html, pdf | nenhuma | bloqueado | [lidos](<https://brazil.ratings.spglobal.com/ratings/pt/regulatory/content/legal-disclaimer>) | ausente | não |
| Receita Federal: cadastro CNPJ (empresas, estabelecimentos, CNAE) | 37 | csv | cnpj | aberto | não lidos | planejada | não |
| Receita Federal: sócios pessoa jurídica (QSA) | não contado | csv | cnpj | aberto | não lidos | lida | não |
| Sites dos administradores judiciais: documentos de recuperação judicial | não contado | pdf, html | cnpj, process_number | aberto | não lidos | só registrada | não |
| Formulário 20-F de emissores brasileiros | não contado | pdf, html | cik, cnpj, ticker | aberto | não lidos | ausente | sim |
| Fatos XBRL da SEC (companyfacts) | não contado | json | cik | aberto | não lidos | ausente | sim |
| Tribunais estaduais: listas de recuperação judicial e falência | não contado | html | process_number | bloqueado | não lidos | ausente | não |
| SUSEP: processos sancionadores julgados | não contado | csv | process_number | aberto | não lidos | ausente | não |
| SUSEP: estatísticas das seguradoras (SES) | não contado | csv | cnpj | aberto | não lidos | planejada | não |
| Sites dos agentes fiduciários (relatórios de emissores fechados, CRI, CRA e notas comerciais) | não contado | pdf, html | asset_code, cnpj, isin | aberto | não lidos | ausente | sim |
<!-- end:sources -->

### O que existe e o que tem ficha

<!-- table:lists -->
| Lista do que existe | Itens | Com ficha | Excluídos com motivo |
| --- | --- | --- | --- |
| Conjuntos de dados abertos da CVM | 56 | 45 | 11 |
| Categorias e tipos do registro da CVM (IPE) | 102 | 89 | 13 |
| Tabelas do formulário de referência (FRE) | 36 | 34 | 2 |
| Categorias e tipos do Fundos.NET | 85 | 82 | 3 |
| Fontes fora da CVM e do Fundos.NET | 9 | 9 | 0 |
<!-- end:lists -->
