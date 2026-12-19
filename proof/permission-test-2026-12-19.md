# Permission test, 19 December 2026

Run as two real test users in their own signed-in SharePoint (`tools/permission_test.js`, reads only) and in Teams. The uploader is outside the pricing group and had uploaded PL-014 themselves. The pricing group member's search found the pricing files first, so an empty result for the uploader is not a late index. The controls show that the uploader's links and search do work.

| Check | Uploader | Pricing group member |
|---|---|---|
| Pricing library | No files shown | All 6 files |
| Direct link to PL-014 | 404 | Opens |
| Search by file name | Nothing | Found |
| Search by a phrase inside the file | Nothing | Found |
| Asking the agent "Check PL-014" | "I can't find a document with that name that you can open." | All details, no prices |
| Approval log | 404 | 404 |
| Somebody else's file in Intake | 404 | 404; the agent can't find it either |
| Control: CT-101 in Contracts, link and search | Opens, found | Opens, found |

## Finding: the library's file count

The uploader can open the page of the Pricing library, which says "This folder is empty". A technical query also returns the number of files (6) and the time of the last change. No name, detail or content is reachable. Cause: the uploader's read right on the waiting file moves along with it. "Intake - File" removes it from the file, but SharePoint keeps a *Limited Access* entry for that person on the library.

### Fixed the same day

After filing in Pricing, "Intake - File" now also removes the uploader's entry from the library (step `Forget_the_uploader`). The file is already filed and logged by then, so a failure of this step changes nothing for the user. Error 404 means there was nothing left to remove.

`tools/check_file_flow.py` now also checks that the uploader has no right at all on the library, while a pricing group member still has. The same check ran twice:

| Flow | Result |
|---|---|
| Before the fix | 91 of 92: the uploader still had a right on the library |
| After the fix | 92 of 92 (`intake-file-check.json`) |

The fix was checked through the rights SharePoint reports for the uploader, not by opening the library page again as that person.

Give access to Pricing through the pricing group, never to a person directly: the step removes the uploader's own entry, so a right given directly to somebody who uploads would go too.
