# Brazilian Macro-Corporate Contagion Engine

How macro shocks (SELIC, IPCA, USD/BRL) reach the balance sheets of large non-financial companies listed on B3, measured from their public filings, for a credit analyst.

## Shocks

**Shock quarter**:
A calendar quarter in which the quarter-end PTAX moved more than 10 % from the previous quarter end.
_Avoid_: event quarter, stress quarter, crisis

**PTAX move**:
The signed change of the quarter-end PTAX from one quarter end to the next; positive means the dollar rose.
_Avoid_: FX shock, devaluation (when the sign is not stated)

## Exposure

**Debt profile**:
The amounts in reais of a company's floating-rate, IPCA-linked and unswapped foreign-currency debt, read from its debt note with a quoted source for each line.
_Avoid_: debt mix, indexer split

**Unswapped FX debt**:
Debt in a foreign currency that is still in that currency after the swaps the debt note states.
_Avoid_: FX debt, dollar debt, FX exposure (when this amount is meant)

**Filed FX split**:
The optional foreign-currency subaccounts of loans in the regulator's standard chart of accounts; a 0 there does not prove that a company has no foreign-currency debt.
_Avoid_: FX loans (alone)

## Outcomes

**Stated FX sensitivity**:
The effect of a stated change of the exchange rate on a company's profit and on its equity, as the company itself reports it in the sensitivity analysis of its financial statements.
_Avoid_: FX exposure, hedge position (when this reported figure is meant)

**Hedge gap**:
For 1 shock quarter, the difference between the realized FX effect and the stated FX sensitivity scaled to the PTAX move, reported as 2 numbers: 1 on the financial result (the covenant and coverage view) and 1 on equity (the solvency view).
_Avoid_: hedge failure, hidden exposure (until a test supports the claim)

**Filed effect**:
For 1 quarter, a company's financial result plus the translation and hedge results in its other comprehensive income, over its equity at the end of the quarter before.
_Avoid_: equity effect, impact, loss (when this measure is meant)

**Pass-through**:
The share of the revaluation of a company's foreign-currency loans that shows in its financial result in the same quarter.
_Avoid_: FX beta, sensitivity (when this fitted share is meant)

## Products

**Leverage screen**:
The engine's ranked table of companies by the equity loss that a stated shock causes; tests showed that it ranks leverage, not the measured FX response.
_Avoid_: risk ranking, contagion ranking

**Contagion bound**:
The worst-case extra loss that the known links between companies (supplier, related party, ownership) add to the direct losses of a dollar shock.
_Avoid_: contagion estimate, second-round loss (when the bound is meant)
