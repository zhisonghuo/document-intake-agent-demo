# Check of the "Intake - Read" flow, 16 December 2026

Run with `python tools/check_read_flow.py`. `intake-read-check.json` holds the latest run, 19 December 2026: 16 of 16, after the requirements check was added.

**14 of 14 right on the first full run:** T1 to T8 as in `test-set/expected.csv`, a type and a prices flag chosen by a person, a PNG, a Word file (refused as unsupported), a broken PDF (reported as not readable) and a contract that ends before it starts. Each took 3 to 20 seconds.

**Failures, forced on purpose:**
- The first reading fails: the second try gave the right result.
- The supplier list can't be read: the flow answers `read_failed` instead of letting its caller wait.

**What the run history stores:** nothing from any document. All steps of the 14 runs were checked. Only the site's own lists of suppliers and requirements are readable. Compose and Response accept only "secure inputs"; their output is hidden as well.

**Limits:** synthetic documents, one run each.
