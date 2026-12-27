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

## Company debt

**Loan-note debt**:
Loans, financing, bonds and debentures in the debt note of a company. The first
of 3 totals.

**Our debt**:
Loan-note debt, plus lease liabilities, plus financing that the company shows
outside the loan note, such as financing backed by shares. The second total.
_Avoid_: bare "debt" where the total matters.

**Adjusted debt**:
Our debt, plus supplier finance, receivables sold, acquisitions payable and any
other adjustment that is named beside the number. The third total.

**Supplier finance (risco sacado)**:
A bank pays the supplier early and the company pays the bank later. A note can
describe it as an agreement with suppliers and never name it.

**Receivables sold**:
Receivables that the company passed to a bank or a fund before they were due.
The balance still open at the reference date is not the amount sold in the year.
_Avoid_: one for the other; a note often prints only the amount of the year.

**Acquisition payable**:
What a company still owes for a business that it bought, contingent part included.

**Share-repurchase obligation**:
A duty to buy back shares, for example from the minority holders of a
subsidiary. It is stored apart. It is not in our debt, and it can enter only the
adjusted debt, by name.

**Shareholder loan**:
Money that a company owes to an owner outside its consolidated group. It is
financing outside the loan note, so it is in our debt.
_Avoid_: a loan between companies of the same group, which consolidation removes.

**Third-party guarantee**:
A promise to pay the debt of somebody outside the consolidated group. It is
stored and enters no total.
_Avoid_: a guarantee of the group's own debt.

**Bank guarantee**:
A guarantee that a bank or an insurer gives in favour of the company, for example
for a lawsuit or a contract. It is stored and enters no total.
_Avoid_: third-party guarantee, which the company gives.

**Unclassified financing**:
Financing that fits no named type. It is stored and enters no total until the
owner gives it a type.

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

## Method

**Registered rule**:
A pass-or-fail rule written and committed before any outcome is computed. The
commit time proves the order.
_Avoid_: hypothesis, criterion, when you mean one fixed in advance.

**Pre-registration**:
The practice of committing the registered rule first, so a result cannot be read
to fit the data after the fact.

**Exploratory**:
A reading or cut chosen after the result is seen. It is labelled as such and
cannot change a verdict.
_Avoid_: finding, result, for an exploratory reading.

**Re-evaluation**:
A check in which a fresh reviewer receives the code and the data, not the
author's conclusions, re-runs the steps, and writes a verdict that is copied in
word for word.
_Avoid_: review, for this specific blind re-run.

**Naive baseline**:
The simple reference a model must beat, such as "no change", "mean change" or a
unit's own recent mean. Beating a naive baseline is the bar, not beating zero.

**Skill**:
A model's out-of-sample improvement over a named baseline, as a percent cut in
error. Always "skill over <baseline>", never skill in the abstract.
_Avoid_: accuracy, performance, for this specific quantity.

**Gini**:
A ranking score from 0 to 1: how well a model orders cases by risk. 0 is random.
Higher is better.

**Lift**:
The gain in Gini that one model has over another on the same cases, the richer
model minus the simpler one. The FIDC test's headline.
_Avoid_: improvement, uplift.

**Winsorize**:
To clip extreme values to a chosen percentile before a fit, so a few outliers do
not drive the estimate.

**Cluster bootstrap**:
A confidence interval built by resampling whole units (funds, or firms) with
replacement, keeping all of a drawn unit's rows, so correlation within a unit is
respected.
_Avoid_: bootstrap, unqualified, when the unit is a fund or firm, not a row.

**Availability lag**:
The gap between the period a report covers and the month it is filed. Features
use data only through the month that was already filed, never same-period data.

**Flag**:
In a credit-event test, the mark a company-shock gets when it meets the stress
screen. The test compares the event rate of flagged against unflagged.

**Risk ratio**:
The event rate among flagged company-shocks over the rate among unflagged ones.
Above 1 means the flag carries signal.

## Relationships

- A **Fund** has one or more **Classes**; each **Class** is a **Reporting entity**.
- A **Class** buys **Receivables** from one or more **Originators**.
- Two **Classes** are neighbours in a month when they share a **Corporate originator**.
- **Receivables** are either **Overdue** or **Not-yet-due**; **Delinquency** is the overdue share.
- **Loan-note debt** is a part of **Our debt**, which is a part of **Adjusted debt**. Each item is stored once, with its type.
- A **Shock** drives **Pass-through** on a company's **FX debt**, and a **Credit event** is the distress outcome it may lead to.
