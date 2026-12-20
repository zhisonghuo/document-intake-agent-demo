# Check of the "Intake - File" flow, 16 December 2026

Run with `python tools/check_file_flow.py`. `intake-file-check.json` holds the latest run, 20 December 2026: 107 of 107, with the checks added since this report. The files were real files in the Intake library, created by the test users and locked to them.

**Last run: 91 of 91 checks right**, in 21 calls. Repeated on 17 December 2026 with the same result, after two changes: a supplier's ID may be a number or a text, and an uploader is told when only the owner can file a document.

| Case | Result |
|---|---|
| Price list, all details there | Filed in Pricing. The uploader can't open it any more, a pricing group member can. One *Filed* row in the log, with the person and the comment. |
| Price list without a currency | Refused: "Still needed: Price list: currency." File untouched. |
| Somebody else's file, or an uploader who claims to be the owner | Refused, file untouched. |
| Two approvals at the same moment | One files it, the other is told. One *Filed* row. |
| The uploader says "no prices" about a file marked Confidential | Filed in Pricing anyway. Only the owner can take the flag off, and that worked too. |
| A price list for which nobody flagged prices | Filed in Pricing and marked Confidential. |
| End date before the start, or 30 February | Refused, file untouched. |
| The reviewer accepts a missing detail | Filed. An uploader who tries the same is refused. |
| `Ol'é & Söns #1.pdf` | Filed, name intact, link right. |
| A name that is taken already | Both kept; the new one gets the date: `TS-201 (2026-12-16 06.46).pdf`. |
| SharePoint refuses the details halfway | *Failed*, logged, still locked. The owner corrected it and it was filed. |
| A failure after the move | The owner can finish it. |

## Found and fixed by this check

- **Endless retries.** By default Power Automate keeps repeating a failing step for many minutes. One test file hung in *Filing* for over ten minutes, while the caller had given up after two. Every step now gets one repeat, in "Intake - Read" as well, and a test enforces it.
- **A misleading file name.** SharePoint's own way of keeping both files turned `TS-201` into `TS-2011`, which looks like another product. The flow now puts the date in the name.
- **A test that fooled itself.** SharePoint ignores a change of "Created by" without a change of "Modified by", and reports success. The first run therefore tested the wrong person. The test now reads the creator back.
- **A wrong label in Pricing.** A price list for which nobody flagged prices was filed in Pricing but marked Internal. Found while testing the uploader's card. Everything in Pricing is now Confidential.

## What the run history stores

Checked in all 800 steps of the last 20 runs: file names, IDs, statuses and the site's own lists. No document details and no comments.

## Limits

One run of each case, plus the runs while fixing. The test files belong to the test users, but they were placed by the site owner's account.
