# Playbook: filing supplier documents

For the people who upload, approve and review. One page.

## What you do

1. **Upload** the PDF, PNG or JPG to the **Intake** library. One document per file.
2. **Wait for the card** in Teams from *Document Intake Agent*. It shows what the document is, where it will go, and what is missing.
3. **Check, complete, approve.** The card says until when you can answer. After that, write to the agent in the same chat: "File PL-015".
4. **Done** when the agent says "Filed in ...". Until then the file is still in Intake.

## Where a document goes

| The document | Goes to | Who can open it |
|---|---|---|
| Has prices, whatever its type | **Pricing**, marked Confidential | Pricing group and owners |
| Contract without prices | **Contracts** | Everybody on the site |
| Technical sheet without prices | **Technical sheets** | Everybody on the site |
| A price list | **Pricing**, also when no price was found in it | Pricing group and owners |
| None of these | Stays in **Intake** as *Manual filing* | Uploader and owners |

**"Has prices" means** unit prices, rates, discounts or a price table. It does **not** mean payment terms, late fees, deposits, liability caps or the total value of a contract.

You can tick "contains prices", but when the AI ticked it, you can't untick it. Is it wrong? Choose *Leave in intake* and ask the owner to file it with the agent. And the other way round: if you see a price that the AI missed, tick the box. Otherwise the file goes to a library that everybody on the site can open.

## What must be there

| Type | You may fill in what is missing | Only the document itself can show it |
|---|---|---|
| Contract | Supplier | Effective date, end date (after the effective date), signatures of both parties |
| Price list | Supplier, effective date, currency | How long the prices are held |
| Technical sheet | Supplier, stock number | Revision, the test standard |

If the second kind is missing, the card offers **Send to reviewer** in place of *Approve and file*. The reviewer sees the rule, the result and the words from the document, and accepts with a comment or rejects with a reason. Nobody reviews their own document.

## When something goes wrong

| What you see | What to do |
|---|---|
| The card has expired | Write "File" and the file name to the agent. Needs a reviewer? Then upload it again under a new name |
| *Manual filing* | Not a PDF or picture, or not one of the three types. Upload a PDF, or the owner files it with the agent |
| *Failed* | You and the owner get a message. The file is still locked, mostly in Intake, in rare cases already in its new library. The owner looks at the run and finishes it with the agent |
| *Rejected* | Read the reason, get a corrected document, upload it **under a new name** |
| You found a mistake in a waiting file | The file is locked after it was read. Upload the corrected one under a new name |
| The same name exists already | Both are kept. The new one gets the date in its name |

**Owners:** never move a file by hand out of Intake. It would keep the rights of a waiting file. Use the agent.

## Who sees what

| | Uploader | Pricing group | Reviewer | Owner |
|---|---|---|---|---|
| Their own waiting file in Intake | Read | - | - | Yes |
| Somebody else's waiting file | No | No | Only a file sent to them | Yes |
| Contracts, Technical sheets | Yes | Yes | Yes | Yes |
| Pricing | No, also not their own file once it is filed | Yes | In this demo the reviewer is in the pricing group | Yes |
| Approval log | No | No | No | Yes |

The agent opens a document with **your** sign-in. If you can't open a file, the agent can't tell you about it.
