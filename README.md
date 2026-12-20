# Document Intake Agent

**Supplier documents go from one upload folder to the right SharePoint library, with their details filled in. People only answer what the document doesn't say.**

## What it is for

In many companies, contracts, price lists and technical sheets land in one shared folder. Somebody has to open each file, type in the supplier and the dates, and move it to the right place.
Often nobody does. Then documents can't be found, and a price list sits where everybody can open it.

This solution does the routine part. AI reads each new document and fills in its details. An agent in Microsoft Teams asks the person who uploaded it for whatever is missing.
After their approval the file goes to the right library. Documents with prices go to a library that only the pricing group can open.

**It may fit if your team**

- collects contracts, price lists, data sheets or similar files in SharePoint
- needs supplier, dates, product numbers and similar details on every file
- has documents that only some people may see
- wants a record of who approved what

## Main features

| Feature | What it does for you |
|---|---|
| **Reads the document** | Finds the type, the supplier, the dates and other details, also in a scan. It doesn't guess: what is not there is marked as missing |
| **Asks the uploader in Teams** | One card with the details found and the missing ones to fill in. They can also finish it in a chat with the agent |
| **Keeps prices private** | A document with prices goes to the Pricing library, whatever its type. The uploader can't open it there any more, and neither search nor the agent shows it to them |
| **Checks written requirements** | "Signed by both parties" or "names the test standard": AI judges the rule and quotes the words it found |
| **Asks a reviewer when a rule isn't met** | The reviewer sees the rule, the result and the quote, and accepts with a comment or rejects with a reason |
| **Keeps a full record** | What the AI proposed, what a person changed, who decided and when |
| **Says so when something fails** | The file stays locked, and the uploader and the owner get a message. Without the agent in Teams they get an email |

## Three examples

| What is uploaded | What happens |
|---|---|
| **A price list without a currency** | The card asks for the currency. After "Approve and file" it is in Pricing, and the uploader can't open it any more |
| **A contract with a price table on page 3** | It is a contract, but it goes to Pricing because of the price table |
| **A contract that only one party signed** | The uploader can't file it. The reviewer sees the empty signing date and rejects it, and the uploader is told why |

## How it works

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 300}}}%%
flowchart LR
    A["Upload to<br/>Intake"] --> B["File is<br/>locked"]
    B --> C["AI reads it and<br/>checks the rules"]
    C --> D["Uploader checks<br/>the card in Teams"]
    D -- "approve" --> F["Filed and<br/>logged"]
    D -- "a rule isn't met" --> E["Reviewer<br/>decides"]
    E -- "accept" --> F
    E -- "reject" --> G["Stays in Intake,<br/>uploader is told"]
    F --> H["Contracts or<br/>Technical sheets"]
    F --> I["Pricing:<br/>pricing group only"]
classDef auto fill:#ede9fe,stroke:#7c3aed,color:#111827
classDef ai fill:#dcfce7,stroke:#16a34a,color:#111827
classDef person fill:#fef3c7,stroke:#d97706,color:#111827
classDef done fill:#e5e7eb,stroke:#6b7280,color:#111827
classDef secret fill:#fee2e2,stroke:#dc2626,color:#111827
class A,B,F auto
class C ai
class D,E person
class G,H done
class I secret
```

For the people who use it: **[Playbook](proof/playbook.md)**. What was measured: **[Results](proof/results.md)**. A record of every decision in the test run: **[Approval log](proof/approval-log.csv)**.

## How prices stay private

- **The file is locked on arrival**, before the AI reads it. Only the uploader (read only) and the owners can open it.
- **The agent uses the sign-in of the person who asks.** If SharePoint doesn't let you open a file, the agent can't tell you about it.
- **Nobody can be talked into it.** Who you are comes from the Teams sign-in, never from what you type.
- **In doubt, it goes to Pricing.** An uploader can say that a document has prices, but only an owner can overrule the AI and say that it has none.
- **No prices in other places.** The AI is told never to return one. They are not among the stored details, the log of the test run has none, and the run history hides the steps that handle a document.

This was [tested with two people](proof/permission-test-2026-12-19.md), one inside the pricing group and one outside: library, direct link, search by name, search by content, and asking the agent.

## Known limits

- If the AI misses a price and the uploader doesn't notice it either, the file goes to an open library. It didn't happen in the last test runs, but no AI is right every time. The uploader's look at the card is the second check.
- The lock is set when the flow starts. Until then, up to a few minutes, other people with access to Intake can see a new file.
- Site owners and administrators can always see everything.
- The log is a SharePoint list: a good record with version history, but not proof against an owner who changes it. Microsoft Purview is the stronger option.
- Chats with the agent are kept in its conversation history, which the person who builds the agent can read.
- The AI model behind the prompts changes from time to time. Repeat the tests after a change.
- Only PDF, PNG and JPG. Other files wait for a person.
- When several files arrive in the same second, the question in Teams can fail. With six files, it failed for three. They stayed locked in Intake, the uploader and the owner were told, and a second upload one by one worked ([report](proof/upload-together-2026-12-20.md)).
- After such a failure only the owner can finish the file, but the agent in chat still offers it to the uploader first.

**When you don't need this:** if your documents hold nothing confidential and nobody has to approve them, SharePoint's own autofill columns can fill in details without a project like this.

## About this demo

A working demo on **synthetic data**. All companies, people and documents are made up. It is not a finished product: [Tests](#tests) lists what has not been tested.

---

## For technical readers

Copilot Studio, Power Automate, AI Builder prompts, Microsoft Teams (adaptive cards) and SharePoint Online.

| Part | What it does |
|---|---|
| **Intake - New document** | Starts with a new file: locks it, has it read, writes the details, sends the card as the agent, waits for up to three days |
| **Intake - Read** | One prompt reads the document, a second one checks the written rules for its type. Matches the supplier with the list. Never opens a file itself |
| **Intake - File** | The only place where a file is moved. Checks the person, the rules and the status, moves the file, gives it the rights of the new library, reads everything back and logs it |
| **Agent - Check document**, **Agent - File document** | The agent's two tools in chat. They open the file with the access of the person who asks |

The requirements are rows in a SharePoint list. Changing a rule needs no change of a flow.

### Choices worth knowing

- **Classic agent, on purpose.** It is an agent of Copilot Studio's classic type, with generative orchestration. The new agent type could not send a person the first message in Teams when this was built.
- **No confidence percentages.** A language model's own percentage is not a measured probability. The AI says *found*, *unclear* or *missing*, and "met" needs a quote from the document.
- **Text in a document is data.** One test document tells the AI to ignore its rules. It doesn't work.
- **One document's details can't file another.** When somebody names a second file while a question about the first is open, Copilot Studio changes only the file name.
  The filing tool therefore wants a code that belongs to the file that was checked. [How this was found](proof/end-to-end-phase2-script-2026-12-19.md)

### What is in here

| Folder | Content |
|---|---|
| [`flows`](flows), [`cards`](cards), [`prompts`](prompts) | The five flows, the Teams cards and the two AI prompts, as source |
| [`agent`](agent) | Instructions, tools and topic of the Copilot Studio agent |
| [`solution`](solution) | The exported Power Platform solution, unpacked |
| [`setup`](setup) | Scripts for the SharePoint site, the solution and the agent |
| [`tools`](tools), [`tests`](tests) | Deployment, test documents, live checks, demo reset, privacy scan, automated tests |
| [`test-set`](test-set) | The test documents and the right answer for each |
| [`proof`](proof) | Test reports, with the first runs and the faults they found |

### Tests

- **296 automated tests** for the flows, cards, agent texts and tools
- **Ten documents from Intake to the end**, in Teams with test users: 10 of 10 ended as expected, eight of them filed. The files were put in Intake by a script ([report](proof/end-to-end-phase2-script-2026-12-19.md))
- **The agent's answers** in Copilot Studio's evaluation: 10 of 10 ([export](proof/evaluate-phase2-run3.csv))
- **The filing flow with real files**: 107 of 107 checks ([report](proof/intake-file-check-2026-12-16.md), [last run](proof/intake-file-check.json))
- **Who can see what**: [permission test](proof/permission-test-2026-12-19.md)

**Not tested yet:** real documents, large numbers of files (six at once already showed a limit, see [Known limits](#known-limits)), and importing the solution into a second environment.

### Run it yourself

**Only the tests:** Python 3.12 or later, no accounts needed.

```
pip install -r requirements-dev.txt
python -m pytest -q
```

**The whole demo** needs a Microsoft 365 test tenant and a Power Platform environment with Copilot Studio and AI Builder. Run `setup/site_setup.ps1`, `setup/solution_setup.py`,
`tools/deploy_flow.py` for each flow and `setup/agent_setup.py`. Their settings come from a private file outside this folder; each script says at the top what it needs.
There is no step-by-step guide for a second tenant yet.

### How it was built

Designed and reviewed by Zhisong Huo, and built together with an AI coding assistant (Claude Code). The assistant also answered the cards and chats in the test runs.

*For the maintainer:* `python tools/push_check.py` looks for private data in the files and the whole history, and needs a private list. Switch the hook on with `git config core.hooksPath tools/hooks`.
