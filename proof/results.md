# Results

One page. All documents are synthetic. A script answered the cards and chats in the signed-in Teams of the test users.

## First run and last run

Every document has an answer sheet (`test-set/expected.csv`), written before the AI read anything. First runs are shown as they were.

| Test | First run | Last run | What was wrong at first |
|---|---|---|---|
| The reading prompt, 12 documents | 11 of 12 | 36 of 36 (3 times each) | A late fee of 1% a month was taken for a price |
| The agent's answers in chat, 8 then 10 documents | 0 of 8 | 10 of 10 | The test tool had no connection to SharePoint. It went out of date again after two later deployments, with the same 0 |
| Upload to library in Teams, T1 to T8 | 5 of 8 | 8 of 8 | The checking script was wrong, not the filing. Same files, checked again |
| Upload to library in Teams, T1 to T10 | Stopped | 10 of 10 | With test cards of 3 minutes, some expired before the test script could answer. Then run with the real 3-day cards |
| The filing flow with real files | 91 of 92 | 107 of 107 | Found when a new check was added: the uploader could still see how many files are in Pricing |
| Extra cases in Teams (expired card, wrong type, failure, reviewer) | 1 fault | All pass, 1 not tested | Details of one document were offered for another. The filing tool now refuses that |

## What a person still does

In the ten-document run, 3 documents needed a detail from the uploader, 2 went to the reviewer and 1 was left for manual filing. The other 4 needed one look and one click.

## Time

After the click, the file was in its library and checked within 11 to 14 seconds (15 filings in the [approval log](approval-log.csv)).

**Not measured:** how long people take to file the same documents by hand, and how long they look at a card. So there is no claim here about time saved.
