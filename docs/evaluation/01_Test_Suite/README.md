# Test suite (run for this delivery)
372 passed, 0 failed. Project code and tests unchanged. Python 3.12.3, default configuration.
- pytest_output.txt: first verbose run. pytest_report.html and pytest_junit.xml: second run of the same suite.
- pytest-html was installed only to produce the report; it is not a project dependency.
- [`07_Test_Results.png`](../../evidence/screenshots/07_Test_Results.png) is a browser screenshot of pytest_report.html.
- upload_log.jsonl (in the folder above) covers 9 papers; the 10th, Adam, was uploaded through the web page.

> **Publication note.** The pytest logs and reports are not published here. A later run of the same code gave **371 passed, 1 failed** (the MiniLM model could not be downloaded). The 372/372 result was not reproduced at that time. A later run on 23 December 2026, after the real-model test was separated, gave 374 passed with 1 deselected, and that test passed on its own.
