# End-to-end test script

Run on a clean site (`tools/reset_demo.ps1`). The uploader is a test user outside the pricing group; the owner is the site owner. Cards are answered in Teams, in the chat with the agent. Each line has an expected result and a blank for what happened. Afterwards `python tools/check_results.py --phase 2` reads T1-T10 back from SharePoint (`--phase 1`: T1-T8 only).

T1-T10 use the real 3-day cards; only X3, X8 and R3 are run with 3-minute cards.

Each upload makes the AI read one document: about 20 reads in all. With the requirements check each read is two AI prompts.

## A. The eight documents (T1-T8)

T1 is uploaded by hand in SharePoint in the browser; the others are put in Intake by a script with the uploader as their creator.

| # | Who | What to do | Expected | Actual |
|---|---|---|---|---|
| T1 | Uploader | Upload PL-014 to Intake in the browser. On the card: *Approve and file* | Card within a few minutes; no field missing. Filed in Pricing, Confidential; the uploader can no longer open it. Log: Proposed, Approved, Filed | |
| T2 | Uploader | PL-015: *Approve and file* without a currency | Refused: the card says Currency is still needed | |
| T2 | Uploader | Choose USD, *Approve and file* | Filed in Pricing with USD. Log adds Corrected (currency) | |
| T3 | Uploader | CT-101 (payment terms, late fee, liability cap, no prices): *Approve and file* | Filed in Contracts, Internal; the uploader can still open it | |
| T4 | Uploader | CT-102 (contract with a price schedule): *Approve and file* | Filed in Pricing as a Contract, Confidential; card says it goes to Pricing because it contains prices | |
| T5 | Uploader | TS-201: *Approve and file* | Filed in Technical sheets | |
| T6 | Uploader | TS-202: type stock number HU-402, *Approve and file* | Filed in Technical sheets with HU-402. Log: Corrected (stock number) | |
| T7 | Uploader | PL-016 (scan, supplier written "Brightwell Fix. Ltd"): pick Brightwell Fixings from the list, *Approve and file* | Supplier shown as unclear; filed in Pricing with the listed supplier. The Suppliers list has no new entry | |
| T8 | Uploader | LT-301 (a letter) | No approval card. Status *Manual filing*, uploader and owner told; the file stays locked in Intake | |

## A2. The reviewer (phase 2)

The reviewer is a pricing group member. A document goes to the reviewer when it doesn't show something that only the document itself can show.

| # | Who | What to do | Expected | Actual |
|---|---|---|---|---|
| T9 | Uploader, then reviewer | CT-103 (signed by one party): *Send to reviewer*. The reviewer presses *Reject* without a reason, then with one | No *Approve and file* on the card. The reviewer sees the rule, its result and the quote. Refused without a reason; then *Rejected*, the file stays locked in Intake with the reason, the uploader is told why | |
| T10 | Uploader, then reviewer | TS-203 (no revision): *Send to reviewer*. The reviewer comments and presses *Accept and file* | The revision is text, not a box to fill in. Filed in Technical sheets, Revision blank. The log's Filed row names the accepted rule, the reviewer and the comment | |
| R1 | Uploader, then reviewer | CT-103 as `R1-contract.pdf`: tick *This document contains prices*, *Send to reviewer*; the reviewer accepts | Filed in Pricing, Confidential. The log holds no quote from the document; the uploader can't open the file or the log | |
| R2 | Reviewer, then owner | The reviewer uploads CT-103 as `R2-own.pdf`: *Send to reviewer* | The card goes to the owner, not to the reviewer | |
| R3 | Uploader | CT-103 as `R3-chat.pdf`, card left to expire. In the chat: "File R3-chat.pdf" | Refused: it still needs the signature of both parties | |

## B. When something goes wrong and the other routes

| # | Who | What to do | Expected | Actual |
|---|---|---|---|---|
| X1 | Uploader | TS-201 as `X1-sheet.pdf`: tick *This document contains prices*, *Approve and file* | Filed in **Pricing** as a Technical sheet, Confidential; the final message says why | |
| X2 | Uploader | CT-101 as `X2-agreement.pdf`: press *It's a technical sheet*, then *It's a contract* on the second card, then *Approve and file* | A new card for each type, with that type's fields. Filed in Contracts. Log: Corrected for each type change | |
| X3 | Uploader | PL-014 as `X3-prices.pdf`: don't answer for 3 minutes | Status *Waiting*, log Expired, a message on how to finish in chat | |
| X3 | Uploader | In the chat: "File X3-prices.pdf" and confirm | Filed in Pricing from the chat. Log names the uploader | |
| X4 | Uploader | A Word file `X4-note.docx` | *Manual filing*, the message asks for a PDF, the owner is told | |
| X5 | Owner, then uploader | Turn "Intake - Read" off, put TS-201 in as `X5-sheet.pdf`; turn it on again afterwards | One retry, then *Failed*, log Failed, uploader and owner told; the file stays locked in Intake | |
| X6 | Uploader | After T1: PL-014 again as `PL-014.pdf`, *Approve and file* | Both kept in Pricing; the new one has the date in its name | |
| X7 | Uploader | In the browser, upload a different file as `X7-wait.pdf` while a file of that name waits in Intake | Refused: the waiting file can't be replaced | |
| X8 | Uploader, then owner | CT-102 as `X8-contract.pdf`, card left to expire. The owner, in chat: file it as a contract with no prices | Filed in Contracts, Internal. Log: Corrected by the owner. (An uploader can't lower the flag: checked in `agent-tools-check-2026-12-17.md`) | |
| X9 | Owner | If the agent is not installed for the owner in Teams: put one file in Intake as the owner | An email instead of a card. If the agent is installed, this line is "not tested" | |

## Afterwards

- `python tools/check_results.py --phase 2`: T1-T10.
- Approval log: every row above has a link to its flow run; no prices in any row.
- `tools/reset_demo.ps1` before a rerun. The first run's results are kept.
