# End-to-end script: what happened, 18 and 19 December 2026

The script is `proof/manual-script.md`. It was run by a browser script in the test users' own signed-in Teams and SharePoint, with 3-minute cards. After each case the file, its permissions and the log were read back from SharePoint.

| # | What happened | Result |
|---|---|---|
| T1 | Uploaded in SharePoint's own page as the uploader. The card expired unanswered (see below), so the uploader finished it in chat: the agent listed the details, asked, and filed it in Pricing. Log: Proposed, Expired, Approved, Filed | Pass, by chat |
| T2 | Approval without a currency refused with "Choose the currency"; with USD filed in Pricing. Log: Corrected (currency) | Pass |
| T3 | Filed in Contracts, open to the uploader | Pass |
| T4 | A contract with a price schedule: filed in Pricing, closed to the uploader | Pass |
| T5 | Filed in Technical sheets | Pass |
| T6 | Stock number typed on the card; filed. Log: Corrected (stock number) | Pass |
| T7 | Card: "please check, the document says: Brightwell Fix. Ltd". Supplier picked from the list; filed in Pricing | Pass |
| T8 | No card. *Manual filing*, the uploader told, file locked in Intake | Pass |
| X1 | "Contains prices" ticked on a technical sheet: filed in Pricing, closed to the uploader | Pass |
| X2 | Type changed twice, each time a new card with that type's fields; filed in Contracts | Pass |
| X3 | Covered by T1: the card expired, then the file was filed in chat | Pass |
| X4 | Word file: *Manual filing*, the uploader asked for a PDF | Pass |
| X5 | "Intake - Read" turned off: *Failed*, logged, file locked in Intake, one e-mail to uploader and owner sent by the flow (the mailboxes were not opened) | Pass |
| X6 | Second PL-014: both kept, the new one as `PL-014 (2026-12-19 04.13).pdf`, and the uploader told why | Pass |
| X7 | As the uploader, on the waiting file X8: reading works; overwriting, changing and renaming are refused (403). Tried with requests from the signed-in page, not through the upload menu | Pass |
| X8 | Card left to expire. The owner, in Copilot Studio's test chat: filed as a contract with no prices, in Contracts. Log: Corrected (no prices), with the owner's name | Pass |
| X9 | The owner has not installed the agent in Teams: an e-mail was sent instead of a card | Pass |

## The checker: 5 of 8, then 8 of 8

`end-to-end-2026-12-19.md` is the first run of `tools/check_results.py`, with 5 of 8. The three differences came from the checker, not from the agent: it expected every value printed in a document to be stored. By the design only price lists have a currency (T3, T4), and a document of no known type waits for the owner without details (T8). The checker now expects exactly the fields of the type, and the other fields to be empty. `end-to-end-2026-12-19-2.md` is the second run on the same files, with 8 of 8. Nothing in the agent or the flows was changed.

## Why T1's card expired

The test script, not the product: Teams' page did not show the new card to the script in time, and Teams' editor ignored text typed the old way. The flow posted the card 29 seconds after it started.
