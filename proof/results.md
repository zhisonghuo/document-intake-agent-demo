# Results

One page. All documents are synthetic. A script answered the cards and chats in the signed-in Teams of the test users.

## First run and last run

Every document has an answer sheet (`test-set/expected.csv`). The details were written before the AI read anything, the answers for the requirements check and the reviewer were added with phase 2.

| Test | Earlier run | Last run | What was wrong |
|---|---|---|---|
| The reading prompt, 12 documents | 11 of 12 | 36 of 36 (3 times each) | A late fee of 1% a month was taken for a price |
| The agent's answers in chat, 8 then 10 documents | 0 of 8 | 10 of 10 | The test tool had no connection to SharePoint. It went out of date again after two later deployments, with the same 0 |
| From Intake to the end in Teams, T1 to T8 | 5 of 8 | 8 of 8 | The checking script was wrong, not the filing. Same files, checked again |
| From Intake to the end in Teams, T1 to T10 | Stopped | 10 of 10 | With test cards of 3 minutes, some expired before the test script could answer. Then run with the real 3-day cards |
| The filing flow with real files | Faults in the first runs (count not kept), later 91 of 92 | 107 of 107 | At first: endless retries, a misleading file name, a wrong label in Pricing, and a test that tried the wrong person ([report](intake-file-check-2026-12-16.md)). Later: the uploader could still see how many files are in Pricing |
| The uploader's card | A contract ticked as having prices went to an open library | Filed in Pricing | Found and fixed while testing the card ([report](intake-new-document-check-2026-12-16.md)) |
| Extra cases in Teams (expired card, wrong type, failure, reviewer) | 1 fault | Pass, with gaps | Details of one document were offered for another; the filing tool now refuses that. Gaps: one case not tested, and for four others a message or an upload was not checked this time ([report](end-to-end-phase2-script-2026-12-19.md)) |
| Six files uploaded in the same second | 3 of 6 | 3 of 3 (the failed ones, uploaded one by one) | The step that asks in Teams ended with error 504. Nothing was lost, but it is **not fixed** ([report](upload-together-2026-12-20.md)) |

## What a person still does

In the ten-document run, 3 documents needed a detail from the uploader, 2 went to the reviewer and 1 was left for manual filing. The other 4 needed one look and one click.

## Time

From the approval in the log to the finished filing it took 11 to 14 seconds (15 filings in the [approval log](approval-log.csv), two of them in chat). When the uploader had changed something, writing that down first took 1 to 3 seconds more.

**Not measured:** how long people take to file the same documents by hand, and how long they look at a card. So there is no claim here about time saved.
