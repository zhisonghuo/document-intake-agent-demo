# Platform proofs, 15 and 16 December 2026

The design depends on six things the platform had to be able to do. Each was tried in the real tenant, with real sign-ins, before the build started.

| # | Question | Result |
|---|---|---|
| 1 | Can a flow send a card in Teams as the agent, first, and get the answer back? | **Pass.** The sender is the agent. The flow gets the values, the button and the person. |
| 2 | Can an AI prompt read a PDF inside a flow? | **Pass.** 36 of 36, see `prompt-check-2026-12-15.md`. |
| 3 | Can the agent read a file with the asker's own access? | **Pass.** The pricing group member got an answer about a Pricing file. The uploader, who isn't in the group, got "I can't find a document with that name that you can open". |
| 4 | Does a file keep everything when a flow locks it, fills it in and moves it? | **Pass.** 21 checks: same file ID, same content, all values kept, library permissions again. |
| 5 | Does the agent's check answer in time? | **Pass.** Limit 100 seconds. Three runs on a 3-page contract: 11, 10 and 10 seconds in the flow. For the two that were timed in Teams, about 21 seconds from question to answer. |
| 6 | What happens to a late answer? | **Known limit, design changed.** See below. |

## Details that shaped the build

- **Late answers look accepted, but are lost.** The flow stops waiting at the limit and reports *TimedOut*. The card stays active, and answering it still shows the thank-you text. So the card shows its deadline, its thank-you text never promises filing, and filing is confirmed in a separate message.
- **The agent must be installed first.** For somebody without it, the setting "Succeed with status code" returns `succeeded: false, code 100` at once. "Fail" gives no reason. The flow uses the first and falls back to email.
- **A button can skip a required field** with `"associatedInputs": "none"`. With the required field empty, *Approve* was stopped and *It's a contract* went through.
- **Typed values come back exactly as typed**, spaces included, so the flow trims them.
- **SharePoint doesn't reveal that a hidden file exists.** The uploader's request got 404 "File not found", minutes after the other person had opened the same file. Asking the agent to "check it as" the other person didn't help: the sign-in decides, not the conversation.
- **Each person gives consent once**, on a "Connect to continue" card, before the agent can use their SharePoint access.
- **A tool made by script needs a link to its flow** (`botcomponent_workflow`), or the agent answers "FlowNotFound".

## Limits of these proofs

One tenant, two test users, synthetic documents, a few runs each. The persuasion attempt was a single one.

Repeat with `tools/proof_card.py`, `tools/proof_move.py` and `tools/proof_check_tool.py`. The working flow definitions are in `patterns/`.
