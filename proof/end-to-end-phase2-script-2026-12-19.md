# End-to-end script, phase 2: what happened, 19 December 2026

The script is `proof/manual-script.md`, run by a browser script in the signed-in Teams of the uploader, the reviewer and the owner. Files were put in Intake by a script with the right person as their creator, T1 included.

- **T1-T10:** 10 of 10 (`end-to-end-2026-12-19-3.md`). An earlier attempt at T1-T4 with 3-minute cards was stopped and is not counted: the cards expired before the test script could answer them all. T1-T10 then ran with the real 3-day cards.
- **Log:** 57 rows checked after X6 and R2: every row has a link to its run, none holds a price from the test set or the quote shown to the reviewer.

| # | What happened | Result |
|---|---|---|
| X1 | "Contains prices" ticked on a technical sheet: filed in Pricing, closed to the uploader | Pass |
| X2 | Type changed twice, a new card each time; filed in Contracts. Read as a technical sheet, it asked for a reviewer; read as a contract again, it did not | Pass |
| X3 | Card expired, then filed in chat. **The first try found a fault, see below** | Pass after the fix |
| X4 | Word file: *Manual filing* (the text of the message was not read this time) | Pass |
| X5 | "Intake - Read" turned off: *Failed*, logged, file locked in Intake (the messages were not read this time) | Pass |
| X6 | Second PL-014: both kept, the new one with the date in its name, the uploader told why | Pass |
| X7 | The uploader has read access only on every waiting file (rights read from SharePoint, no upload tried) | Pass |
| X8 | Card expired. The owner, in Teams: filed as a contract with no prices, in Contracts | Pass |
| X9 | The owner now has the agent in Teams | Not tested |
| R1 | Prices ticked, then reviewed: filed in Pricing, closed to the uploader. No quote in the log | Pass |
| R2 | The reviewer's own document went to the owner, not to the reviewer | Pass |
| R3 | Card expired; its message says to upload again, not to file in chat. Filing in chat: nothing was filed (the agent's last answer was not captured) | Pass |
| Access | "Check PL-014": the uploader gets "I can't find a document with that name that you can open", a pricing group member gets the details, no prices | Pass |

## The fault: details of one document used for another

"File X3-prices.pdf", sent while the question about R3-chat.pdf was still open, gave "Shall I file X3-prices.pdf as contract?" with the supplier and dates of R3. Copilot Studio treats a message during an open question as a change to that question, so only the file name changed and the new file was never checked. A "yes" would have filed it with the wrong details.

**Fix:** *Check a document* now also returns a code that belongs to one file, and *File a document* refuses when the code doesn't fit the file. The same steps again: the question still showed the wrong details (that is the platform), but after "yes" the answer was "Nothing is filed: the details in my question were not checked for X3-prices.pdf. Please ask me again to file it." Asked again, it was filed with its own details.

## Evaluate

Run 1 (`evaluate-phase2-run1.csv`): 0 of 10. The tool's connection for test runs was out of date after a deployment, so no document was read. Connection renewed, run 2 (`evaluate-phase2-run2.csv`): 10 of 10. Both were before the fix above.

After the fix, on 20 December: deploying the changed tool had put the test connection out of date again, so the first try gave 0 of 10 with the same "connect first" answer (not exported). Connection renewed, run 3 (`evaluate-phase2-run3.csv`): 10 of 10. No answer shows the new code.
