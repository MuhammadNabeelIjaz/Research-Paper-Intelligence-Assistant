# Retrieval (new run, library-wide, 13 answerable questions)
MiniLM embeddings, top 5 passages. Measured at PAPER level only, because the dataset gives no gold pages.
- Right paper ranked first: 11/13
- All expected papers in the top 5: 10/13
Paper-level hits do not show the passage contains the answer. Example: for Q8 the right paper ranks first, yet
no top-5 passage states "beginning or end" in the UI screenshot run. No precision, recall or F1 is claimed.
Scoped rows are listed for completeness; they are trivially the right paper.

## Manual relevance (retrieval_relevance_manual.csv)
65 passages: 16 relevant, 15 partly, 34 not. Precision@5 = 0.25. 7/13 questions have at least one relevant passage. One reviewer (Claude).

> **Publication note.** `retrieval_relevance_manual.csv` quotes paper text and is not published here.
