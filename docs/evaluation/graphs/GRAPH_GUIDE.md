# Graph guide (what to tell the supervisor)
All graphs use the 10 real papers, MiniLM embeddings and extractive mode (no LLM).

| File | Name | In one line |
|---|---|---|
| 00 | Accuracy Overview | All main results in one picture. Show this first. |
| 01 | Dataset Overview | Size of the 10 papers: pages and text chunks. |
| 02 | Retrieval Hit@k and MRR | Does search find the right paper, and how high? |
| 03 | Answer Correctness | How many answers were full, partial or wrong. This is the weak point. |
| 04 | Refusal Confusion Matrix | Does the app refuse when it should, and only then? |
| 05 | Citation Text Check | Are quoted words really on the cited page, in the same order? |
| 06 | Summary Scores Heatmap | Which summary fields work for which paper. |
| 07 | Comparison Scores | Quality of the two paper comparisons. |
| 08 | Column Mixing Pages | Known problem with two-column PDFs. |
| 09 | Response Time | Speed of search and answering on the test machine. |
| 10 | Test Results | 372 of 372 automated tests pass. |
| 11 | Retrieval Relevance | Are the retrieved passages relevant? Required by the brief. |
| 12 | Citation Manual Check | Do citations match the original pages? Required by the brief. |

Not included, because the project cannot support them honestly:
- Training accuracy or loss curves: the project trains no model.
- Faithfulness, hallucination rate or RAGAS scores: not measured; no LLM was run.
- Recall, F1 and ROC curves: nobody has labelled every relevant passage in the papers.

> **Note.** Graph 10 shows the result recorded during evaluation (372/372). A later run of the same code gave
> 371 passed, 1 failed (model download blocked). A later run on 23 December 2026, after the real-model test was separated, gave 374 passed with 1 deselected, and that test passed on its own.
