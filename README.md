# Brand Inbox Review Assistant

Review fictional brand inbox items, route sensitive cases to a hold and metering pass, and explicitly approve only a local draft export.

## A draft is not permission to send

**Data path.** A typed fictional inbox record goes through route selection and local privacy and copy checks, then either goes to manual review or becomes eligible for the attended drafting interface. A preview cannot authorize its own export. The operator approves a specific version; the approved artifact contains the reviewed text, and changing the revision requires another review. The output is a local file, not a queued message. The shipped demo can apply these controls without a model API; previously evaluated hosted suggestions are separate evidence.

**What went wrong in review.** The held fictional 12-case set matched the expected route, urgency and requested style, but that only checks the case labels. In the operator workflow five suggestions passed draft checks; four made it through exact local export, and one was still held by local policy. That gap is useful: it separates a sentence that reads well from a completed review. The scoped-download tests additionally distinguish the eligible preview from other items in the same batch. A larger review could use independently labeled policy edge cases and compare the cost of false approvals with extra holds.

**Reproduce.** With Python 3.12 and a browser, run `python3.12 -B inbox_workbench.py --port 0` from the repository root (not the older archive directory layout). Open the printed address, load the fictional inbox, preview and approve one eligible draft, then inspect a held item. Stop with Ctrl+C. Read `METHODS_AND_SOURCES.md` for review scope; hosted outputs and supporting private evaluation material are not bundled. No inbox connection, credentials or sending endpoint are required.

## Visual evidence

No screenshot is bundled with this review snapshot. The professional case study retains the existing labeled visual evidence.

[Professional case study](https://app.notion.com/p/43298b9d180981a6b0b4ef8b79538f40)

## Sources and redistribution

Private review snapshot; no public distribution license is granted here.

Included references: [METHODS_AND_SOURCES.md](METHODS_AND_SOURCES.md).
