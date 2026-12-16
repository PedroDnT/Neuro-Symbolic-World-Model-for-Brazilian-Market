# Brazilian Macro-Corporate Contagion Engine

The vocabulary of this project: Brazilian listed-company FX credit risk and
Brazilian receivables-fund (FIDC) delinquency. This file pins terms that were
used loosely or under two meanings across the code and docs. It is vocabulary
only, with no formula, threshold or column name.

## Funds and classes

**Fund (FIDC)**:
A Brazilian credit-receivables fund: a vehicle that buys receivables and reports
its holdings and their aging each month.

**Class**:
A share class of a fund, with its own CNPJ and its own receivables book, under
the post-2021 CVM structure. One fund may have several classes.

**Reporting entity**:
The fund-or-class that files one monthly report and is the unit of the FIDC
analysis. It is a class under the new structure, or the fund itself under the
old single-class one.
_Avoid_: calling the reporting entity a "fund" flatly. The FIDC code keys on the
reporting entity but names it `fund`; a class is not its parent fund.

## Receivables and aging

**Receivables**:
The credit rights a fund holds: the amounts its debtors owe it.

**Overdue**:
Receivables past their due date.
_Avoid_: default, non-performing (those carry a stricter meaning).

**Not-yet-due**:
Receivables still within their term.

**Delinquency (d)**:
The overdue share of a book: overdue over overdue plus not-yet-due. A rate
between 0 and 1, not an amount.
_Avoid_: using "delinquency" for the overdue amount alone.

**Risk retention**:
Whether the originator keeps part of the credit risk of the receivables it sold.
It splits a book into a with-retention part and a without-retention part.

## Originators

**Originator (cedente)**:
The party that sold the receivables to the fund.
_Avoid_: seller, assignor. "Cedente" is the Portuguese source term; use
"originator" in English prose.

**Corporate originator**:
An originator that is a company (a 14-digit CNPJ). The FIDC network uses these
only.

**Individual originator**:
An originator that is a person (an 11-digit CPF). Dropped from the network.
_Avoid_: letting a bare "originator" imply individuals are included; the shared-
originator network is corporate-only.

## Contagion and events

**Originator contagion**:
The idea that a fund's delinquency rises after the delinquency of other funds
that share one of its originators rises. The FIDC study's hypothesis.
_Avoid_: bare "contagion" for this; it collides with the FX sense below.

**Counterparty contagion**:
The idea that a dollar shock's loss at one listed company spreads to a company
linked to it as a supplier, related party or owner. The FX study's bound.
_Avoid_: bare "contagion" for this.

**Delinquency-rise event**:
The FIDC prediction target: a fund's delinquency rises by a set amount within a
forward window.
_Avoid_: bare "event" for this.

**Credit event**:
A company's distress outcome: a judicial recovery (recuperação judicial) or a
default.
_Avoid_: bare "event" for this; it is not the FIDC target.

## FX transmission

**FX debt**:
A company's debt in a foreign currency that is not swapped back to a local rate,
so a dollar move revalues it.

**Pass-through**:
The share of a dollar move on a company's FX debt that reaches its financial
result in the same quarter.

**Shock**:
A stated one-period move in a macro rate (SELIC, IPCA or the dollar/PTAX) that
the stress engine applies to each company's debt.

## Relationships

- A **Fund** has one or more **Classes**; each **Class** is a **Reporting entity**.
- A **Class** buys **Receivables** from one or more **Originators**.
- Two **Classes** are neighbours in a month when they share a **Corporate originator**.
- **Receivables** are either **Overdue** or **Not-yet-due**; **Delinquency** is the overdue share.
- A **Shock** drives **Pass-through** on a company's **FX debt**, and a **Credit event** is the distress outcome it may lead to.
