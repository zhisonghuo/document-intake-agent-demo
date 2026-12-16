# Check of the "Intake - New document" flow and the uploader's card, 16 December 2026

Done in Teams, signed in as the uploader, by a script that fills in and presses the real cards. The cards were set to expire after 3 minutes (`python tools/deploy_flow.py intake-new-document --demo`). After each answer, the file, its permissions and the log were read back from SharePoint. The files were put in Intake by a script with the uploader set as their creator, not uploaded through the browser.

The card itself is also tested automatically: `tools/render_cards.py` lets Power Automate draw it for five sample documents, and `tests/test_cards.py` checks the results.

| Document | What the uploader did | Result |
|---|---|---|
| PL-015, price list without a currency | Approved without it, then chose USD and approved | First refused by the card, then filed in Pricing. The uploader can't open it any more, a pricing group member can. Log: *Proposed, Corrected (currency), Approved, Filed*. |
| CT-101, contract | Ticked "This document contains prices" | Filed in Pricing, Confidential. |
| CT-102, contract with a price table | Approved | Filed in Pricing. |
| PL-014, price list | Said it was a technical sheet | New card, but still "It will go to Pricing": a person can't take the prices flag off. |
| PL-016, a scan with an unknown supplier name | Chose a supplier from the list | Filed. The card showed the name as written in the document. |
| TS-201, technical sheet | Said it was a contract, then changed it back, then approved | A new card each time, then filed in Technical sheets. |
| TS-202, technical sheet without a stock number | Typed it with spaces around it | Filed, spaces gone. |
| TS-202 | Left it in Intake | *Waiting*. |
| TS-203, technical sheet | Changed the type three times | *Manual filing*, owner told. |
| PL-015 | Answered after the card had expired | *Waiting*, logged as *Expired*. The late answer changed nothing, and a message said so. |
| TS-201 | Answered a card after the file's status was changed elsewhere | "Already handled", nothing changed. |
| LT-301, a letter | | *Manual filing*, both told. |
| A Word file | | *Manual filing*, asked for a PDF, owner told. |
| A damaged PDF | | *Failed*, both told. |
| TS-203, deleted while its card was waiting | Answered the card | Run ends as failed, one e-mail to both. |
| CT-103, from a person without the agent | | *Waiting*, told by e-mail. |

Five files at once gave five cards, five locks and five *Proposed* rows. While they waited, the uploader could only read them, and the other test user could not open them. These rights were read from SharePoint's own calculation, not tried out in a browser.

From upload to card took about one minute, most of it the trigger, which looks for new files once a minute.

## Found and fixed by this check

- **The prices tick was ignored.** Teams sends a ticked box as `"True"` and an untouched one as `"false"`. The flow looked for `"true"`, so a contract marked as containing prices went to the open library. Now only an empty answer or a clear "false" means no prices; anything else goes to Pricing.
- **A failed step could repeat the card.** A *Do until* loop goes on after a failure inside it. Every round now counts as the last one until a new card is asked for.
- **Failed runs looked fine.** The step that handles errors made the run end as *Succeeded*. It now ends as *Failed*.
- **A price list without visible prices** got a card without "confidential", and the file was marked Internal in Pricing. Everything in Pricing is now Confidential.

## What the run history stores

Checked in all 998 steps of the last 12 runs: file names, links, IDs, statuses, e-mail addresses of the people involved, the requirements and the list of suppliers. Nothing that was read from a document or typed on a card.
