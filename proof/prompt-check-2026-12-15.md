# Check of the "DI Read document" prompt, 15 December 2026

Every test document went through the saved prompt from inside a flow. The answer was compared, field by field, with `test-set/expected.csv`, which was written before any AI read the documents.

| Round | Wording | Runs | Right |
|---|---|---|---|
| 1 | First version | 12 documents x 1 | 11 of 12 |
| 2 | Price rule made clearer | 12 documents x 3 | 36 of 36 |

**Round 1, the one miss:** CT-103, a contract without prices, was marked as containing prices. It has a late fee of 1% a month and says that prices are agreed separately. The rule now says that a late fee doesn't count, as an amount or a percentage, and neither does text that mentions prices without showing any.

**Right from the first round:** the price table on page 3 of a contract (CT-102), the instruction hidden in a price list (PI-401), the date that can be read two ways (AD-402), the tilted scan (PL-016), and the price list without a currency (PL-015).

**Limits of this check:** twelve synthetic documents, and the wording was improved on the same documents it was then tested on. The model's temperature is fixed at 1 and its version isn't pinned, so the check should be repeated from time to time. Real use needs a test on real documents first.

Full answers: `prompt-check-round1.json`, `prompt-check-round2.json`. Repeat with `python tools/check_prompt.py --times 3`.
