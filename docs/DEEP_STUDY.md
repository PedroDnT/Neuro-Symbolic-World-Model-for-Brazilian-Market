# Deep study: FX covenant and liquidity risk of 12 issuers

Started 2026-12-01 by owner decision. It replaces the per-company sheet proposed after step 8 (`docs/IMPROVEMENTS.md`). The study goes deeper on few companies; it does not add companies.

## The request

Goal: for a credit analyst, find which Brazilian non-financial issuers would breach a covenant or run short of cash after a 25 % rise of the dollar, and prove the method on events that already happened.

- Scope: at most 12 companies, plus Sadia and Aracruz (2008) as backtest cases.
- For each company: (a) a currency map of revenue, costs, capital spending and debt service; (b) the derivative book as contracts, repriced under the shock; (c) covenant headroom before and after the shock; (d) 12-month and 24-month FX liquidity coverage. Each number carries a verbatim quote and its page; 2 independent extractions per number.
- Validation, fixed in writing before any outcome is read: (1) backtest on Sadia and Aracruz from filings dated before the event; (2) flagged companies against sector peers on the largest daily PTAX rises; (3) predicted against realized FX and derivative cash flows in the next annual filing, and the SEC annual report against the Brazilian note; (4) distressed companies named and excluded before the test.
- Deliverable: 1 page per company, 1 page on the validation, and a list of what could not be verified.
- Limits: no paid extraction above US$ 5 without approval; ask before a download above 500 MB.

## Step 0: source check (2026-12-01)

No company outcome was read in this step.

**Provisional companies** (ranked by FX debt over total assets at 2024 Q4, from `data/debt_profile.csv` and the filed FX split; the rule in the request needs FX debt due within 24 months and exports, which step 1 extracts): Gol, Braskem, Klabin, Minerva, Suzano, JBS, Embraer, BRF, PRIO, Tupy, Iochpe-Maxion, Taurus. Left out as distressed, named now: Oi and Americanas.

| Source | Result |
|---|---|
| Full annual and quarterly filings with notes (CVM) | Found for 12 of 12 in every year tested (annual 2014, 2019, 2024; quarterly 2015, 2020, 2024). |
| Reference form (market risk, hedge policy, debt terms in item 12.9) | Found for 12 of 12 (2021, 2024). |
| SEC annual report (Form 20-F, market-risk item) | 6 of 12: Braskem (from 2002), BRF (from 2002), Gol (2005 to 2024), Embraer (from 2006), Suzano (from 2019), JBS (from 2024). None: Klabin, Minerva, PRIO, Tupy, Iochpe-Maxion, Taurus. |
| Backtest filings before the 2008 losses | Sadia: 20-F filed 2008-06-27 and 54 interim reports (6-K) in 2008. Aracruz: 20-F filed 2008-03-31 and 59 interim reports. Aracruz also has 14 material-fact notices in the CVM archive of 2008, with the notices of 2008-09-25 and 2008-10-02 on its financial operations. |
| Material-fact notices (CVM) | Archive found for 2008 and 2024. The 12 companies have 2 to 18 notices each in 2024. |
| Covenant tests | The trustee's annual report (Relatório de Agente Fiduciário) is in the CVM notices. With the reference form item 12.9 and the covenant note, it replaces the indentures. |
| Daily PTAX | Found (BCB series 1). |
| Daily share prices | The SILO price tape starts 2019-01-02. So the market check covers 2019 onward, not 2015. |

**Gaps**

| Gap | Effect |
|---|---|
| Indenture documents | Not found as a document type in the CVM notices. The debenture registry lists issue characteristics; indenture text was not checked there. |
| USD bond offering memoranda | Not checked; usually not public. Covenants of USD bonds come from the notes and, for SEC filers, from exhibits. |
| Rating-agency press releases | No bulk source checked. Material-fact notices sometimes report rating changes. |
| Bond and debenture prices | Not checked. The market check uses share prices only. |
| Sadia in the CVM notices of 2008 | Not found under that name. The SEC filings cover it. |
| CVM structured statements before 2010 | Do not exist. The backtest reads the filed documents. |
| Share prices before 2019 (also for 2008) | The B3 archive refused the probe (HTTP 403); the project's downloader got the 2024 file before, so this is not proven unavailable. |

**Changes to the request that follow from the check**

1. The market check uses the largest daily PTAX rises since 2019, not since 2015.
2. Covenants come from trustee reports, the reference form and the notes, not from indentures.
3. The SEC cross-check applies to 6 of the 12 companies.

## Step 1: backtest on 2008 (rule fixed 2026-12-01, before any 2008 filing was read in detail)

The author knows that Sadia and Aracruz lost heavily on FX derivatives in 2008. A rule that only has to flag them can flag every exporter, so the backtest adds control companies: exporters that filed annual reports with the SEC in 2008.

**Companies (7):** Sadia, Aracruz, Votorantim Celulose e Papel (VCP), Perdigão, Embraer, Braskem, Gol.

**Information set:** only documents filed before 2008-09-01: the 20-F for 2007, and the interim reports and results releases of 2008 Q1 and Q2 (SEC 6-K, CVM notices). Nothing filed on or after 2008-09-01 is read for the flags.

**Flag rule.** A company is flagged when any of these holds, at a dollar rise of 25 % from the last rate in its Q2 2008 report:
- **F1, over-hedge:** the dollar it has sold forward or through options, due within 12 months, is more than its dollar export revenue of the last 12 months.
- **F2, non-linear contract:** it discloses a contract whose notional or payoff grows when the dollar rises (for example a target forward, a knock-in, or an option sold at a multiple of the notional), and the notional is more than 10 % of equity.
- **F3, loss:** the estimated loss on its FX derivatives plus the revaluation of its net FX debt is more than 30 % of equity.

When a filing does not disclose enough to test a criterion, the criterion is "not disclosed", not "passed". The report lists these cases apart.

**Event, the outcome (read only after all flags are fixed in this file):** between 2008-09-01 and 2009-03-31, a material-fact notice, results release or 6-K reporting a loss on FX derivatives of more than 10 % of equity, or a covenant waiver, a renegotiation of derivative positions with banks, or a rating downgrade that cites FX.

**Pass:** every company with an event is flagged, and at most 1 company without an event is flagged. Otherwise the method fails the backtest, and the study reports why: a wrong rule, or a disclosure too poor to test.

**Method of reading:** 2 independent readers per company extract the numbers, each with a quote and its document; where they disagree, the author reads the source.

**Change before reading, 2026-12-01 (owner decision).** The SEC refuses automated downloads that do not declare a contact email, and Sadia's 2008 filings exist only there (the CVM notices of 2008 hold none of its documents). The owner chose to drop Sadia rather than send an email to the SEC. The backtest has 6 companies: Aracruz, VCP, Perdigão, Embraer, Braskem and Gol, read from the CVM notices of 2008 (annual statements for 2007, statements and releases of 2008 Q1 and Q2). The flag rule, the event definition and the pass rule do not change.

### Step 1 flags, fixed 2026-12-01 before any event was read

12 readers (2 per company) read only the documents filed before 2008-09-01. Their files, with every number and quote, are in `docs/deep_study/backtest_2008/`. Where the readers disagreed, the author read the source.

| Company | Latest data | F1 over-hedge | F2 non-linear | F3 loss at +25 % | Flag | Readers |
|---|---|---|---|---|---|---|
| Aracruz | 2008 Q2 | false (US$ 360 m sold vs US$ 2,121 m exports) | **not disclosed** | false (12.8 % to 13.3 % of equity) | **unknown** | A: unknown; B: flagged (F2 true on the pooled notional). Author's reading below. |
| VCP | 2008 Q2 releases; derivatives only at 2007 | not disclosed (the Q2 release reports gains on "treasury operations (hedge)" with no size) | false | not disclosed (net FX debt alone: 8.5 % of equity) | **unknown** | agree |
| Perdigão | 2007 only | false (buys dollars) | false | false (4.2 %) | not flagged | agree |
| Embraer | 2007 derivatives; 2008 Q2 balance | false (5.3 % of exports) | false | false (net dollar assets) | not flagged | agree |
| Braskem | 2008 Q2 | false (sells no dollars) | false | false (17.7 % to 18.6 %) | not flagged | agree |
| Gol | 2008 Q2 | false (buys dollars) | false (bought, listed contracts) | false (12.6 % to 19.6 %; operating leases off balance sheet excluded) | not flagged | agree |

**Aracruz, F2.** The Q2 2008 note says: "gains of US$ 24.2 million on foreign exchange derivative transactions with financial institutions (Non Deliverable Forward and Target Forward) … the notional amount of these derivatives totaled US$ 360 million with maturities ranging from July to November 2008." The target forward's own notional and terms are not given. F2 tests the contract, so it is "not disclosed". A looser reading that counts the whole pool would give 10.2 % of equity (BR GAAP) and flag Aracruz.

**Gol, F3.** The test excludes off-balance-sheet operating leases (about US$ 1.19 bn), as the rule's "net FX debt" does. With them, F3 would be true.

### Step 1 events and verdict, 2026-12-01 (read after the flags were committed)

Documents read: material-fact notices, market notices, Q3 2008 releases, and Q4 2008 releases and annual statements delivered by 2009-03-31 (CVM notices). Gol's 2008 annual results were delivered after the window.

| Company | Event (2008-09-01 to 2009-03-31) | Flag | Agree? |
|---|---|---|---|
| Aracruz | **Yes.** 2008-09-25: the exposure to "Target Forward" derivatives "pode ter excedido os limites previstos na Política Financeira". 2008-11-04: positions closed "com a realização de uma perda total de aproximadamente US$ 2,13 bilhões", and the amounts owed renegotiated with the banks (terms agreed 2009-01-19). | unknown | **missed** |
| VCP | **No on its own derivatives; yes on a literal reading of its consolidated statements** (corrected after RE6). R$ 335 m is the parent company alone (losses 416.8 minus gains 82.2, about 5.8 % of equity). The consolidated statements include 12.4 % of Aracruz, consolidated proportionally, so the consolidated loss is R$ 996.7 m (cash-flow add-back R$ 920.7 m), over 10 %. Its covenant note says the clauses were met "ou foram obtidos respectivos 'waivers'". VCP also held its own target forwards (from March 2008), paying "multiplicado por 2" above the strike, which its filings before September did not show. | unknown | literal reading: missed |
| Embraer | **Yes if read literally; no if the event must come from FX.** Its subsidiary OGMA breached an interest-coverage covenant at 2008-12-31 and obtained a waiver after that date. Derivative losses: about R$ 178 m in Q3 (3.5 % of equity). | not flagged | literal reading: missed |
| Braskem | No event in the documents read (rating actions were not searched in a separate source). Ratings affirmed (Fitch cut its outlook from positive); covenants section shows no breach or waiver. | not flagged | yes |
| Perdigão | No. 2008-09-26: "não contrata operações alavancadas em mercados derivativos". | not flagged | yes |
| Gol | No event in the documents read (Q3 release; its Q4 results fall after the window; rating actions not searched). | not flagged | yes |

**Verdict (corrected after RE6): the method fails the backtest under the strict reading; the result depends on how F2 is read.**
- Strict reading (the committed flags): Aracruz had the event and was not flagged, so the method fails. The reason is disclosure: the filings before September 2008 named the "Target Forward" but pooled it with plain forwards (US$ 360 m in total), with neither its own notional nor its terms.
- Looser reading (reader B: the pool counts as the contract): Aracruz is flagged. The pool is 10.2 % of BR GAAP equity and 15.2 % of US GAAP equity; the rule did not say which basis. With this reading, and with events limited to FX causes (Embraer's waiver is not one; VCP's own derivatives are not one), the method passes.
- The event rule has a defect: "that cites FX" applies only to rating downgrades, so a covenant waiver for any cause counts (Embraer's subsidiary OGMA).
- The 5 control companies were chosen by the author from 2008 SEC filers that export, with no stated rule. Someone who knows 2008 could pick controls that did not fail.

**What it means for the study.** In the documents read (CVM notices only: no 2008 quarterly ITR forms, no 20-F or 6-K, and VCP's derivatives only as of 2007), the contracts that failed were not described well enough to test the rule. With Sadia dropped, 1 or 2 event cases remain, so this backtest cannot validate the method in either direction. Validation must use events after 2010, when sensitivity tables exist (step 8 extracted them for 2024).

**Step 0 correction (RE6).** Gol was in Chapter 11 from January 2024 to June 2025 (reviewer's statement, not checked here), so at 2024 Q4 it is distressed and ranks first on FX debt over assets for that reason. By validation rule (4) it is named now: Gol is excluded from the validation set, or kept only as a described case. A credit analyst would also rank by FX debt net of dollar revenue, FX maturities within 12 months against cash, dollar lease liabilities, margin-call terms, rating triggers and cross-default clauses, and whether covenants convert debt at the closing or the average dollar rate.

### RE6 (deep study steps 0-1), 2026-12-01

A fresh reviewer, told to treat the author's text as a claim to test. **Verdict, word for word:**

> **Verdict: PASS WITH FIXES.** The order was honest and the strict reading was applied consistently. Several sentences in the verdict, the VCP row and step 0 overstate what the documents show.
>
> **1. Order and hindsight**
> - **Note.** The commits come in the right order: rule 12:57, Sadia dropped 16:57, flags 17:28:26. The scratch files agree: the event index was built at 17:28:40, the first event file arrived at 17:29:52, and the event texts were extracted at 17:45. The 2008 notice index (`cvm/ipe_2008.zip`, 12:38) was open before the rule, but step 0 says so.
> - **Note.** F2 names "target forward", the very instrument the author knew sank Aracruz. That is the main hindsight risk. It did not turn into tuning: on F2 the author picked "not disclosed", the reading that makes the method fail.
> - **Should-fix.** The five control companies have no stated way they were picked. Several other 2008 SEC filers were exporters. Someone who knows 2008 can choose controls that did not blow up, and the rule allows one false positive. Fix: state how the controls were chosen, or say that they were not.
>
> **2. Flags**
> - **Should-fix: Aracruz F2 equity basis.** The rule does not say which accounting basis "equity" means. The verdict quotes only 10.2 % of BR GAAP equity ("a margin of 0.2 points"). The note it quotes is from the US GAAP statements, where the same US$ 360m is 15.2 % of equity (`aracruz_A.json` F2: `"pool_pct_us_gaap_equity": 15.2`). Fix: give both figures and drop "0.2 points".
> - **Note.** "Not disclosed" is a fair reading of F2, and so is reader B's "true". Gol's operating-lease exclusion follows the rule's words and does not change the pass/fail result. VCP F1 and F3 "not disclosed" are correct.
>
> **3. Events**
> - **Should-fix: the VCP figures can be reconciled.** R$ 335m is the parent company alone: derivative losses 416.8 minus gains 82.2 = 334.6 (`q4_vcp_7.txt` note 17). The consolidated statements fold in 12.4 % of Aracruz ("A consolidação da Aracruz foi efetuada de forma proporcional"). That is why the consolidated loss is R$ 996.7m and the cash-flow add-back is R$ 920.7m, against R$ 382.6m for the parent.
>   - VCP's own loss is about 5.8 % of equity, so no event on its own derivatives. On a literal reading, its audited consolidated statements do report more than 10 %.
>   - The covenant note says the clauses were met "ou foram obtidos respectivos 'waivers'" (met, or waivers obtained). That is a waiver event on a literal reading.
>   - Fix: replace "could not be reconciled" with this split. The verdict does not change, because VCP's flag is unknown.
> - **Should-fix: VCP held its own target forwards.** VCP held its own target forward (TARN) contracts from March 2008, which pay "multiplicada pelo valor base, multiplicado por 2" (twice the base amount) when the dollar is above the strike (`q4_vcp_7.txt`). Its F2 "false" was therefore a disclosure miss, not a clean pass. Report it.
> - **Should-fix: Gol and Braskem "No".** Rating actions were never searched (a step 0 gap), and Gol's Q4 results fall outside the window. Fix: say "no event in the documents read".
> - **Note.** Embraer's OGMA waiver is quoted correctly. The event rule ties "cites FX" only to rating downgrades, which is a defect in the rule worth naming. Perdigão is correct.
>
> **4. Verdict wording**
> - **Should-fix.** The verdict says Aracruz was missed "under every reading", which is false. Under reader B's F2, with the FX-only reading of Embraer and VCP as no event, the method passes. Fix: say the result depends on the F2 reading. Then "fails because of disclosure" is still the rule's own fallback.
> - **Should-fix.** "Filings from before 2008 do not carry enough information" generalizes from two companies and a partial document set:
>   - no BR GAAP quarterly reports (ITR) for 2008 Q1 and Q2;
>   - no 20-F and no 6-K;
>   - VCP's derivatives only as of 2007.
>   
>   Fix: scope it to "the documents read". "Cannot validate in either direction" is justified once Sadia is dropped, because only one or two event cases remain.
>
> **5. Step 0**
> - **Should-fix.** Gol was in Chapter 11 from January 2024 to June 2025, so it was distressed at 2024 Q4. It ranks first on FX debt over assets for that reason. Under validation rule (4) it should be named and excluded, or kept with the reason stated.
> - **Note.** Ranking by FX debt over total assets ignores natural hedges, since protein and pulp exporters gain from a weaker real. A credit analyst would add:
>   - FX debt net of dollar revenue;
>   - FX maturities within 12 months against cash;
>   - lease liabilities in dollars (on balance sheet under today's rules);
>   - margin-call terms on derivatives;
>   - rating triggers and cross-default clauses;
>   - whether covenants convert debt at the closing dollar rate or the average rate (Braskem's note shows both).

**What changed because of it:** the verdict now states that the result depends on the F2 reading; the VCP row is reconciled (parent 5.8 %, consolidated over 10 % through Aracruz) and notes its own target forwards; Aracruz's pool is given on both equity bases; Braskem and Gol read "no event in the documents read"; the choice of controls and the event-rule defect are stated; the conclusion is limited to the documents read; Gol is named as distressed in step 0.


## Step 2: validation on credit events after 2010 (rule fixed 2026-12-01, before any extraction or event reading)

2008 cannot validate the method (RE6). This step tests the stated FX sensitivity on the 2 dollar shocks with structured filings: 2015 (PTAX 2.66 to 3.90, +47 %) and 2020 (PTAX 4.03 to 5.48 at 2020 Q2, +36 %).

**Companies.** Universe companies (`data/universe.csv`) with filed FX loans above 10 % of filed debt at the information date (31 at 2014-12-31, 33 at 2019-12-31). Excluded: equity of 0 or less at that date, or judicial or extrajudicial recovery (RJ or RE) in force at that date. Gol is excluded from the 2020 shock only if it was in RJ then; it was not (its Chapter 11 started in January 2024). A company can be in both shocks; each shock counts as 1 company-shock.

**Information set.** The DFP for 2014 (2015 shock) and for 2019 (2020 shock): the last version CVM received by 2015-04-30 and by 2020-05-31. If no version was received by then, the company uses its first version, and its event window starts the day after CVM received it.

**Flag F-S (the method under test).** The stated effect on profit of a 25 % dollar rise, taken from the company's own sensitivity table in the notes (the "+25 %" scenario of CVM Instrução 475, net of the hedges that the table includes), is a loss above 10 % of equity at the information date. If the table uses another rise, the effect is scaled linearly to 25 %. If the notes give no usable table, F-S is "not disclosed" and the company is reported apart, not counted as unflagged.

**Comparator F-D (free, filed data only).** 25 % of filed FX loans is above 10 % of equity: FX loans above 40 % of equity. It shows whether the paid extraction adds anything over the filed split.

**Event, the outcome.** Read only after the flags are committed to this file. Between the day after the information date and 18 months after it (2015-05-01 to 2016-10-31; 2020-06-01 to 2021-11-30), a CVM notice (material fact, notice to the market, or the financial statements) reports any of:
1. a covenant breach, or a waiver of a covenant asked from creditors;
2. a renegotiation or restructuring of debt terms with creditors because of the company's financial condition (an ordinary refinancing or a new issue is not an event);
3. a payment default on debt;
4. a request for judicial or extrajudicial recovery.

Events of any cause count. The events where the notice cites the exchange rate are reported apart. Rating downgrades are not events, because the sovereign downgrades of 2015 moved almost every rating; they are listed as context only.

**Pass (F-S).** Pooled over the 2 shocks: the event rate of flagged company-shocks is at least 2 times the rate of unflagged ones, and the one-sided Fisher exact p-value is below 0.10. If the pool has fewer than 5 events, or fewer than 3 flagged company-shocks, the result is "inconclusive", not a pass or a fail. F-D is scored with the same rule. The claim "the extraction adds value" needs F-S to pass and its risk ratio to be above F-D's.

**Method of reading.**
1. Extraction: the `fx_sensitivity` task on DFP 2014 and DFP 2019, at most US$ 5 of model cost; a checker reviews each net figure against its quote, as for 2024.
2. Events: 2 independent readers per company-shock read the CVM notices index (IPE) and the documents it links, without the flags. Where they disagree, the author reads the source.
3. Every number, quote and document link is kept in `docs/deep_study/validation_2015_2020/`.

**Known limits, stated before the result.** About 64 company-shocks give low power: a true risk ratio of 2 can still fail the Fisher test. The 2 shocks share companies, so they are not fully independent. The universe is today's 100 largest companies, so firms that failed and left the market before 2024 are missing (survivor bias against the method).

**Change before extraction, 2026-12-01.** The dry run (no model call) found no sensitivity page for Sabesp in either year. Its FX scenario table is on a page with the words "cenário provável" but not "sensibilidade". The page search now accepts either term. This widens the search for every company; it does not change the rule, the flags or the pass test. The 2024 extraction of step 8 used the narrower search and is not run again.

### Step 2 flags, fixed 2026-12-01 before any event was read

**Extraction.** The `fx_sensitivity_2014` and `fx_sensitivity_2019` tasks read 63 company-shocks (31 for 2015, 32 for 2020; Oi is out of 2020 because it was in judicial recovery). Model cost: US$ 3.39. The owner raised the cap from US$ 30 to US$ 32 when the run stopped at 49 of 63.

**Review.** 2 independent readers per company-shock read the notes pages; they did not see events. The first pass was wrong for most packs, as in 2024. For 17 packs with no figure on the pages found first, both readers read again a wider set (every page with a scenario or sensitivity word and a currency word, plus the page after it); 10 of the 17 then gave a figure. The 2 readings and the flags are in `docs/deep_study/validation_2015_2020/` (`reviews.json`, `flags.csv`).

**F-S result.** The 2 readers give the same F-S flag for every company-shock with a figure.

| | 2015 | 2020 | Pool |
|---|---|---|---|
| Flagged | 3 | 4 | 7 |
| Unflagged | 25 | 24 | 49 |
| Not disclosed | 3 | 4 | 7 |

Flagged (stated loss at a 25 % rise, % of equity, readers A / B): Taurus 2015 (129 / 129), Minerva 2015 (200 / 200), Suzano 2015 (22 / 22), Braskem 2020 (291 / 291), Suzano 2020 (96 / 58), PetroRio 2020 (11.5 / 11.5), JBS 2020 (16.4 / 16.4).

Not disclosed: CPFL 2015 and 2020 (the table numbers are not in the PDF text), Engie 2015 and 2020 and Tegma 2015 and 2020 (interest-rate tables only), Localiza 2020 (hedge stated in words, no number).

**Choices that do not change a flag, stated now:**
- Cemig 2020: −9.99 % of equity, just inside the 10 % line, so unflagged. It is the closest case.
- Suzano 2020: reader A nets the derivatives table, reader B does not (−96 % or −58 %). Both are flagged.
- Braskem 2020: the table shocks each line in its own adverse direction; a pure dollar rise gives about −2.3 times equity instead of −2.9. Both are flagged.
- BRF 2015: a dollar rise is a gain in profit (+R$ 400 million) and a loss in equity, so it is unflagged.
- Energisa 2015 (−3.9 % or −0.6 %), JHSF 2015 (profit or equity), Marcopolo 2020 (rates and currencies moved together), Mills 2020 (only a dollar fall stated, mirrored to a rise): all unflagged in every reading.

**F-D (comparator).** 20 company-shocks flagged (11 in 2015, 9 in 2020). F-S and F-D agree on 6 flagged company-shocks. JBS 2020 is flagged only by F-S. Of the 13 flagged only by F-D, the stated table nets the FX debt with swaps or dollar assets for most.

### Step 2 result, 2026-12-02: F-S fails, F-D passes but is fragile

**Events.** 2 readers per company-shock read the CVM notices and the 2015 or 2020 statements without the flags. They agree on event or no event for 62 of 63 company-shocks. For SBSP3 2015, reader A found no event and reader B found one. The author read the source. The 2015 management report says that the water crisis and the FX effect on debt put pressure on the covenants, and that on 2015-09-30 Sabesp and the IDB signed a "Letter Agreement" to avoid a breach. That is a covenant change asked from a creditor and a renegotiation because of the financial condition (categories 1 and 2), so it counts. The readers give different dates for 5 events. `events.csv` keeps the earlier date. All 5 dates are inside the window, so the score does not change. The settled list is `events.csv`, and the 2 full readings are `event_readings.json`.

16 events: Oi, Light, Energisa, Eletrobras, Taurus, CPFL, Santos Brasil, Iochpe, Duratex, Neoenergia, JHSF, Randon, Sabesp (2015); Iochpe, Braskem, PetroRio (2020). Only Sabesp names the exchange rate as a cause. 3 events are doubtful, and their readers say so:
- Braskem 2020: the Braskem Idesa covenant breach is non-financial, it started before the window, and no creditor asked for early payment.
- PetroRio 2020: Chevron agreed to defer the Frade seller loan during COVID. This is close to a refinancing at the company's choice.
- Sabesp 2015: an amendment to avoid a breach, not a breach.

**Score (pooled, the pre-registered rule).** The pool has 16 events (15 in the F-S table) and 7 F-S flags, so the result is not inconclusive.

| | Flagged: events / n | Unflagged: events / n | Risk ratio | Fisher p (one-sided) | Result |
|---|---|---|---|---|---|
| F-S | 3 / 7 | 12 / 49 | 1.75 | 0.27 | **fail** |
| F-D | 8 / 20 | 8 / 43 | 2.15 | 0.068 | **pass** |

CPFL 2015 has an event and its F-S is not disclosed, so it is out of the F-S table and in the F-D table.

**Sensitivity to the doubtful events.**
- Without Braskem 2020 and PetroRio 2020: F-S 1 / 7 against 12 / 49 (risk ratio 0.58); F-D 6 / 20 against 8 / 43 (1.61, p 0.24). Both fail.
- Without Sabesp 2015 (reader A's reading): F-S risk ratio 1.91, still a fail; F-D still passes.
- The F-D pass depends on Braskem 2020 and PetroRio 2020. The F-S fail holds in every reading.

**By shock.** 2015: F-S 1 / 3 against 11 / 25, F-D 5 / 11 against 8 / 20. Most 2015 events came from the domestic recession, not from FX debt. 2020: F-S 2 / 4 against 1 / 24, F-D 3 / 9 against 0 / 23. The 2020 split looks strong, but it rests on the 2 doubtful events.

**Verdict.**
1. The test did not show that the stated FX sensitivity (F-S) predicts credit events after the 2015 and 2020 dollar shocks. Step 2 fails for the method under test. The test has low power, so this is not proof that F-S has no value; the 2020 shock alone gives 2 / 4 against 1 / 24 (p 0.045), but on 2 doubtful events.
2. The free comparator (F-D, FX loans above 40 % of equity) passes the rule as written, but the pass depends on 2 doubtful events. Read it as a weak signal, not as a result.
3. The claim "the paid extraction adds value over the filed FX split" is not supported: F-S fails, and its risk ratio (1.75) is below F-D's (2.15).
4. The known limits apply: about 63 company-shocks, shared companies across the 2 shocks, and survivor bias against the method.

**RE7, independent re-evaluation, 2026-12-02 (verbatim summary of its verdicts).** Check 1, the 2x2 tables, risk ratios and Fisher p: PASS (F-S 3/7 against 12/49, 1.750, p 0.2730; F-D 8/20 against 8/43, 2.150, p 0.0682; every flag recomputed from the raw ratios). Check 2, events follow the readers: PASS WITH NOTES ("the readers give different dates for 6 events. I count 5"; the Sabesp settlement "is fair" and "works against a pass, not for one"; Sabesp's category in the text was "category 2" against "1 2" in `events.csv`; BRKM5_2020 "counts under the rule as written"; PRIO3_2020 is "a borderline category 2", counting it "is defensible"). Check 3, the verdict follows the rule: PASS WITH NOTES ("The rule was applied as written and not changed after the result"; verdict 1 "is too strong for a test the document itself calls low-power", the supported wording is "the test did not show that F-S predicts"; the F-S table has 15 events, not 16, still at least 5). Check 4, an error that changes a verdict: PASS ("None found. The F-S fail holds in every reading I tested"). Overall: "PASS WITH NOTES. The numbers and verdicts are correct." The 3 wording notes are fixed above.
