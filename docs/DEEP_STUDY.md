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
