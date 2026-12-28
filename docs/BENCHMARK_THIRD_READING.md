# A 3rd reading of the facts that wait for a review: the rule of the test

Written on 2026-12-27, **before any call**. The test is not run yet.

A fact that only 1 of the 2 models gives is `to_review`, and nothing uses it. In the 30 largest companies these are 127 of 158 `to_review` facts.
The question: can a 3rd model, which sees only 1 page and 1 claim, settle them?

## The test

- **Claims**: the 223 `to_review` facts of the 2 tests with new companies that their answer keys score. 143 are right and 80 are wrong.
  65 of the claims come from the replies with the present instructions, and 158 from the older instructions.
- **What the model sees**: the rules of the extraction, the claim (kind, measure, period, amount, quote) and the text of its page.
- **Answer**: `proven` or `not_proven`, with 1 sentence.
- **Models**: 2 that are not one of the 2 readers. Code: `src/obligations/third.py`.

## The rule

A model is used as the 3rd reader only when **at least 95 % of the claims that it accepts are right**, on all 223 claims. Then an accepted fact becomes
`agreed`, and its row says that the 3rd reading settled it. A refused claim stays `to_review`: the model does not delete a fact.
Also reported: the part of the right claims that it accepts, the same rates for the 65 newer claims alone, and the rates by reason.
When no model passes, nothing changes.

## Limits

- The answer keys were settled by AI agents, not by a person.
- A test of a claim can be easier or harder than a free reading. The rates hold only for this use.

## Price

| Model | Worst case | Expected |
|---|---|---|
| `anthropic/claude-haiku-5.5` | US$ 0.84 | about US$ 0.17 |
| `deepseek/deepseek-v4.1-flash-1214` | US$ 0.13 | about US$ 0.03 |

Proposed cap for both: US$ 1. The expected price is an estimate from about 3,600 input tokens and 800 output tokens for each claim.
