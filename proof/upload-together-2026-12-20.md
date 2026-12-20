# Several files uploaded in the same second (2026-12-20)

Six synthetic contracts were put in Intake in the same second, to see what happens.

| Files | Result |
|---|---|
| 3 | Read, asked about and filed |
| 3 | The step that posts the question in Teams and waits for the answer ended with error 504 (bad gateway) after 75 to 88 seconds. The run ended as *Failed* |

**What worked:** no file was lost or opened to others. The three files stayed locked in Intake with the status *Failed*, and the uploader and the owner were told.

**What didn't work**

- The question did appear in Teams, but nobody was waiting for the answer any more.
- In chat, the agent offered the uploader to file a failed document, then refused, because only the owner may finish it. It should not offer what it then refuses. This is not fixed yet.

**After that:** the same three files were uploaded again, 45 seconds apart. All three were filed.

**What it means:** in the test with ten documents, all questions were posted. So this doesn't happen every time, but it can happen when several files arrive together. For a team that uploads many files at once, the questions should go out one after another, and a failed question should be asked again. That is not built in this demo.
