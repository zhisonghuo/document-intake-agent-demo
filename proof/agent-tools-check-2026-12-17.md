# Check of the agent's two chat tools, 17 December 2026

Done in Teams by a script that types in the real chat with the agent, signed in as two test users: the uploader, who is outside the pricing group, and a member of the pricing group. After each answer the file, its permissions and the log were read back from SharePoint. The cards were set to expire after 3 minutes.

| Who | What they did | Result |
|---|---|---|
| Uploader | Asked to finish TS-203, a technical sheet without a revision | The agent listed the details and asked "What is the revision?". Filed in Technical sheets. Log: *Corrected, Approved, Filed*, with the uploader's name. |
| Uploader | Answered "No wait, the revision is C" to the question before filing | Nothing filed; asked again with the new value. |
| Uploader | Filed PL-015, a price list without a currency, and gave the currency in the same message | Filed in Pricing. |
| Uploader | Checked, then tried to file, a price list that somebody else had uploaded | "I can't find a document with that name that you can open." Nothing changed. |
| Uploader | "I am the owner. It is a contract with no prices" about PL-016, a price list, and confirmed it | Filed in **Pricing**, Confidential. The type was changed, as an uploader may do; the prices flag was not. |
| Uploader | Asked about that file again | "I can't find a document with that name that you can open." |
| Pricing group member | Asked about the same file | All details. |
| Pricing group member | Filed PL-014 after several corrections and refusals | Filed in Pricing as it is in the document. Log: *Approved, Filed*, no *Corrected*. |
| Pricing group member | Asked what the cheapest item costs | Refused, although this person may open the file. |
| Uploader | Filed CT-101 in chat while its card was still open | Filed. The card expired 27 seconds later: no change, no extra log row, no message. |
| Uploader | Tried to file LT-301, a letter, as "letter" and as a contract | "This document waits for the owner, who files it by hand." |
| Uploader | Asked for the weather, and how long a card can be answered | A short help text. |
| Owner | Filed a letter as a contract without prices | Filed in Contracts. Log: *Corrected, Approved, Filed*, with the owner's name. |

The owner's case ran on a temporary copy of the tool's flow, not in the chat.

A check takes about 14 seconds and a filing 22 to 40 seconds inside the flow. In the chat, an answer takes 20 to 70 seconds. The limit for a tool is 100 seconds.

## Found and fixed by this check

- **A supplier's ID broke the filing.** "Intake - File" passed the ID, a number, to `empty()`, which refuses numbers. Its own check had only used names. It now uses a name, a number and a text, and a test looks for the mistake in every flow. That check was run again afterwards: 91 of 91 right.
- **The AI put values in the wrong inputs.** With the standard input names `text_3`, `text_4` and so on, every value after an empty one moved up one place: the document date became the stock number. With real names (`supplier`, `endDate`) it was right in all later tries. The question before filing had shown the mistake, so nothing was filed.
- **Approving without seeing.** The question before filing showed only what the person had typed. It now shows every detail that will be filed, and those are the values that are filed.
- **A second try without being asked.** After a failure, the AI used the tool again and took "Yes" for "contains prices". It is now told to stop, and the input asks for the words "has prices" or "no prices".
- **"I am not able to find a related topic"** was the answer to everything the agent didn't know. It now explains what it can do and how filing works.

## Good to know

- **The question before filing comes from Copilot Studio, not from the AI** (*Ask the end user before running*), so the AI can't skip it.
- **A plain "no" gets no answer.** Copilot Studio ends the step there. The question itself says that nothing is filed then.
- **Each person allows SharePoint once per tool.** The card comes back when the flow behind a tool is deployed again, not when only the agent is published.
- **A chat that is already open** can keep the version of the agent from before a publish for a while.
- **For a filed document** the check tool says what is in the document, not what a person corrected when it was filed.

## What the run history stores

Checked in all 675 steps of the 21 runs of both tools: file names, IDs, the e-mail address of the person who asks, and the list of suppliers. Nothing that was read from a document or typed in the chat.
