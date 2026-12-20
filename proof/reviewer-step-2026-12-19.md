# Reviewer step, 19 December 2026

When a document does not show something that only the document itself can show, the uploader can no longer file it. A reviewer decides, and "Intake - File" enforces that for every way in: card, chat and owner.

## In Teams, with three test people

| Case | What happened |
|---|---|
| T9, contract signed by one party | The uploader's card names the rule and offers **Send to reviewer**, not *Approve and file*. The reviewer sees the result and the quote "Date signed:", and rejects. The file stays in Intake with status *Rejected* and the reason, and the uploader is told why |
| Reject without a reason | The card does not send |
| T10, technical sheet without a revision | The reviewer accepts with a comment. Filed in Technical sheets, Revision stays blank, and the log names the accepted rule, the reviewer and the comment |
| The reviewer uploads a one-signature contract | The card goes to the owner, not to the reviewer |
| The reviewer does not answer | One reminder card, then the uploader and the owner are told. The status stays *In review* |
| The reviewer can't be reached in Teams | The uploader and the owner are told at once. The status stays *In review* |
| The uploader files the unsigned contract in chat | Refused: "Still needed: Contract: signed by both parties" |

The reviewer's card arrived 20 to 35 seconds after the uploader pressed the button.

## The filing flow itself

`tools/check_file_flow.py`: 107 of 107, and again on 20 December (`intake-file-check.json`). New cases: an open rule blocks the uploader and the owner, also when they send "accepted" themselves; the reviewer who accepts a different rule is blocked; nobody reviews their own document; the owner can stand in only for the reviewer's own document; nobody but the reviewer can file a document in review.

## Good to know

- The quote is on the reviewer's card only. The log has the rule and its result, never text from the document.
- The reviewer gets read access to that one file, not to the library.
- Details that only the document can show are plain text on the uploader's card. If the AI misread one, a reviewer has to decide.
- Publishing the agent can make it ask for the SharePoint consent again.
