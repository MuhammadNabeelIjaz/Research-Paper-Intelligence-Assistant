# Citations and source text
## Automated check of quoted text against the cited PDF page (138 quotes: answers, summaries, comparisons)
- At least 90% of words on the cited page: 135/138
- At least 80% of 6-word sequences match the page in order: 105/138
- Under 50% in order (the quote does not read as the paper does): 21/138
This checks presence and order of words, not whether the passage supports or answers anything.
It is not a manual citation-correctness score.
## HIGH: two-column text is mixed
Confirmed by comparing stored text with the PDF: BERT page 1 and RAG Survey page 1 interleave the left and right
columns, producing sentences that are not in the paper. A heuristic flags 17 pages in 6 of 10 papers
(column_interleave_check.csv). The heuristic can miss pages or flag figure/table pages; not every page was read.
The application code was not changed.

## Manual sample (citation_manual_check.csv)
22 quotes read against PDF page text: 13 correct, 9 garbled but on the right page, 0 wrong page. One reviewer (Claude).

> **Publication note.** `citation_manual_check.csv` and `citation_text_check.csv` quote paper text and are not published here.
