# RPIA evaluation: round 1 (`v0.1.0` code)
The evaluated application code is that of tag `v0.1.0`. Scores are one AI reviewer's (Claude) judgement; the project
owner has not checked them.
Configuration: LLM_PROVIDER=extractive (no API key, no LLM), EMBEDDING_PROVIDER=local (all-MiniLM-L6-v2),
10 real papers in docs/RPIA_REAL_RESEARCH_PAPERS. Gemini, Groq, OpenRouter and Hugging Face were NOT tested.
The model download host was blocked, so the ONNX model was taken from the npm package
@xcidos/genesis-memory-model@0.1.0-alpha.1. model.onnx SHA-256 6fd5d72f...046452 matches Hugging Face;
tokenizer.json was not hash-checked and three small config files were placeholders.

| Area | Result |
|---|---|
| Automated tests | 372/372 at evaluation time; current: 374 offline and 1 integration test passed ([testing guide](../TESTING.md)) |
| Right paper ranked first | 11/13 |
| Fully correct answers (library / scoped) | 0/13 / 0/13 |
| Summaries (reviewer score) | 55/120 |
| Comparisons (reviewer score) | 22/48 |
| Unanswerable refused | 4/4 |

## Read this first
1. HIGH: two-column PDF text is mixed on some pages (see 04_Citation_Evaluation).
2. Extractive mode often returns passages near the topic without the asked value.
3. Some answerable questions are refused because of question wording.
4. These results do not support calling answer quality acceptable.

## Where things are

- [Final report](FINAL_REPORT.md)
- [Graphs](graphs/) and the [graph guide](graphs/GRAPH_GUIDE.md). Graph 10 shows the recorded 372/372.
- [Application screenshots](../evidence/screenshots/)
- Area notes: [tests](01_Test_Suite/README.md), [retrieval](02_Retrieval_Evaluation/README.md),
  [answers](03_RAG_Answer_Evaluation/README.md), [citations](04_Citation_Evaluation/README.md),
  [summaries](05_Summary_Evaluation/README.md), [comparison](06_Comparison_Evaluation/README.md),
  [refusals](07_Refusal_Evaluation/README.md)

## Not published here

Tables and raw responses that quote paper text, server and upload logs, and pytest reports are kept privately by
the project owner. Some notes above and in the area folders name them.
