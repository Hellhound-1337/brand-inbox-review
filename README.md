# Brand Inbox Review Assistant

Approve a sample reply, change one sentence and try to export the revision. The earlier approval no longer applies. This local inbox lets an editor review exactly what leaves the workspace as a file. It cannot send messages.

## Run locally

From the repository root with Python 3.12, run the focused test, then start the browser demo.

```sh
python3.12 -B -m unittest discover -s . -p 'test_scoped_download.py' -v
python3.12 -B inbox_workbench.py --port 0
```

Open the printed address, load the fictional inbox, preview and approve one eligible draft, then inspect a held item. Stop with Ctrl+C. Read `METHODS_AND_SOURCES.md` for review scope; hosted outputs and supporting private evaluation material are not bundled. No inbox connection, credentials or sending endpoint are required.

## What approval covers

**Data path.** A typed fictional inbox record goes through route selection and local privacy and copy checks, then either goes to manual review or becomes eligible for the attended drafting interface. A preview cannot authorize its own export. The operator approves a specific version; the approved artifact contains the reviewed text, and changing the revision requires another review. The output is a local file, not a queued message. The shipped demo can apply these controls without a model API; previously evaluated hosted suggestions are separate evidence.

**Review results.** The held fictional 12-case set matched the expected route, urgency and requested style, but that only checks the case labels. In the operator workflow five suggestions passed draft checks; four made it through exact local export, and one was still held by local policy. That gap is useful: it separates a sentence that reads well from a completed review. The scoped-download tests additionally distinguish the eligible preview from other items in the same batch. A larger review could use independently labeled policy edge cases and compare the cost of false approvals with extra holds.

[Case study and screenshots · private access](https://app.notion.com/p/43298b9d180981a6b0b4ef8b79538f40)

## Sources and redistribution

Private review snapshot; no public distribution license is granted here.

Included references: [METHODS_AND_SOURCES.md](METHODS_AND_SOURCES.md).
