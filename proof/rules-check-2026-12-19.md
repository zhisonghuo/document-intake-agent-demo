# Requirements check, 19 December 2026

The second AI prompt, `DI Check requirements`, judges a document against the written rules in the list *Document requirements*: met, not met or unclear, with a quote from the document. Model: GPT Chat Latest.

| Check | Result |
|---|---|
| The prompt alone: 12 documents, each with the rules of **all three** types (`rules-check-round1.json`) | 12 of 12 |
| The four contracts, twice more (`rules-check-round2.json`) | 8 of 8 |
| "Intake - Read" with both prompts: T1 to T10 and six special cases (`intake-read-check.json`) | 16 of 16 |
| Bad AI answers: no quote, unknown word, another rule's answer, no JSON (`tools/check_rule_steps.py`, no AI used) | 13 of 13: never "met" |
| The agent in chat, "Check CT-103" | "Rules: signed by both parties = not met" |

**T9, the trap.** The contract's small print says changes must be "signed by both parties", but the customer's signing date is empty. All four runs said *not met* and quoted the empty "Date signed:" line.

**Quotes.** A script looks up every quote in the document's own text. T7 is a scan without text: its quote "Prices held until 30 September 2027." was compared with the page by eye.

**Who decides.** `needsReview` is true for T9 (signature) and T10 (no revision, which only the document itself can show), and false for T1 to T8.

**Time.** "Intake - Read" took 17 to 26 seconds for documents with both prompts, all 16 at the same time. The check tool took 10 to 14 seconds, with four at the same time.

## Good to know

- "Met" needs a quote. "Not met" does not always have one: a missing sentence can't be quoted, and insisting on it would invite the AI to make one up.
- For a signed contract the AI quotes one signature, or once only the heading of a signature block, not both signatures. The result was right every time, but this quote is weaker evidence than the others.
- If the second prompt fails or takes more than 30 seconds, the rule is *unclear* and a person decides.
- The result does not stop anybody yet: that comes with the reviewer step.
