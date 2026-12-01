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
| VCP | **Unclear.** Q4 release: mark-to-market expense of R$ 335 m for the year, plus a negative cash effect of R$ 121 m (together about 8 % of mid-2008 equity). The audited consolidated cash flow adds back R$ 920.7 m of derivative fair value (16 % of opening equity). The two could not be reconciled from these documents. The renegotiation passages in its statements concern Aracruz, which VCP took over in January 2009. | unknown | unclear |
| Embraer | **Yes if read literally; no if the event must come from FX.** Its subsidiary OGMA breached an interest-coverage covenant at 2008-12-31 and obtained a waiver after that date. Derivative losses: about R$ 178 m in Q3 (3.5 % of equity). | not flagged | literal reading: missed |
| Braskem | No. Ratings affirmed (Fitch cut its outlook from positive); covenants section shows no breach or waiver. | not flagged | yes |
| Perdigão | No. 2008-09-26: "não contrata operações alavancadas em mercados derivativos". | not flagged | yes |
| Gol | No event found in the window (Q3 release; no waiver or derivative loss notice). | not flagged | yes |

**Verdict: the method fails the backtest.** Aracruz had the event and was not flagged, under every reading. The reason is disclosure, not the thresholds: its filings before September 2008 named the "Target Forward" but pooled it with plain forwards (US$ 360 m in total) and gave neither its own notional nor its terms. A looser reading that counts the whole pool flags Aracruz at 10.2 % of equity, just over the 10 % line, so the result would rest on a margin of 0.2 points. VCP gave no size for its 2008 hedges at all.

**What it means for the study.** Filings from before the 2008 crisis do not carry enough information to test a derivative-risk method: the contracts that failed were not described. A backtest on 2008 therefore cannot validate the method in either direction. Later filings include sensitivity tables (step 8 extracted them for 2024), so validation must use events after 2010.
