# Evaluation of the agent in Copilot Studio, 17 December 2026

The eight phase 1 documents were checked by Copilot Studio's own **Evaluation** page: a test set of eight questions, "Check document PL-014" and so on, made by `tools/make_evaluate.py` from `test-set/expected.csv`. The test method is **Keyword match** with *All*: an answer passes only if it holds all four lines that matter for filing, `Type:`, `Goes to:`, `Missing:` and `Unclear:`. The AI grader ("Answer quality") was removed, so the score is not an AI's opinion. The test runs as the owner.

The exports, without IDs (`tools/clean_evaluate.py`): `evaluate-phase1-run1.csv` and `evaluate-phase1-run2.csv`.

## Result: 8 of 8 in run 2

| Document | Type | Goes to | Missing | Unclear | Result |
|---|---|---|---|---|---|
| PL-014 | Price list | Pricing | none | none | Pass |
| PL-015 | Price list | Pricing | Currency | none | Pass |
| CT-101 | Contract | Contracts | none | none | Pass |
| CT-102 | Contract | Pricing | none | none | Pass |
| TS-201 | Technical sheet | Technical sheets | none | none | Pass |
| TS-202 | Technical sheet | Technical sheets | Stock number | none | Pass |
| PL-016 | Price list | Pricing | none | Supplier | Pass |
| LT-301 | None of the three types | Manual filing | none | none | Pass |

CT-102 is a contract with a price table, so it goes to Pricing. LT-301 is a letter: it waits for the owner. The run took 2 minutes 56 seconds; each check took 10 to 16 seconds inside the flow.

## Run 1: 0 of 8, and why

Every answer of run 1 was "Let's get you connected first", with a link to a connection manager. **Test runs have their own connections**, apart from the test chat and from Teams: allowing SharePoint in the test chat does not count for them. In that connection manager only "Agent - Check document" was connected, with the owner's existing SharePoint connection. "Agent - File document" was left without a connection on purpose, so a test run can't file anything. Nothing else was changed before run 2.

## Nothing changed by the test

A snapshot of the site and the flows was taken just before run 2 and again afterwards: every file in the five libraries (ID, version, time of change), the number of log rows and the newest run of each flow.

- All five libraries and the log: the same. No file moved, no log row, no card.
- "Intake - New document", "Intake - File" and "Agent - File document": no new run.
- "Agent - Check document": 8 new runs, all succeeded, one per question. "Intake - Read", which it calls, ran as well.

## Good to know

- **Import takes only the questions.** The file has two columns, `Question` and `Expected response`; the keywords are typed for each question on the page.
- **Results are kept for 89 days**, so the exports are the lasting proof.
- **Cost:** a run uses an agent action per question, a generative answer and the AI prompt that reads the document. By the list prices that is roughly 120 to 200 Copilot credits for eight questions. The real use was not visible in the portal yet on the day.
- **The model changes on 23 December 2026** in classic agents. The evaluation is run again after that date with the same test set.
