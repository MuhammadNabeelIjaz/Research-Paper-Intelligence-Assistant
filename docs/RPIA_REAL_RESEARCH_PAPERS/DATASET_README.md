# RPIA Real Research Paper Dataset

10 original PDFs, renamed and sorted by domain. File contents are unchanged. See PAPER_CATALOG.csv for details.

**The PDF files are not included in this repository.** Download them from the URLs in the catalogue and check
each licence.

## Notes
- The PDFs were downloaded and uploaded by the project owner. URLs are the official locations; they were not re-downloaded to compare.
- Year = first publication or first arXiv posting. Some files are later arXiv versions.
- Licence is recorded only for the two PLOS papers (CC BY). "Not Available" means not established, not "no licence".
- All PDFs have selectable text. Page 22 of paper 08 has very little text (not visually inspected).

## Test questions (expected behaviour in brackets)
Single-paper semantic search
1. What default values does Adam suggest for its hyper-parameters? [01: alpha 0.001, beta1 0.9, beta2 0.999, epsilon 1e-8]
2. What share of tokens does BERT mask, and how are they replaced? [03: 15%; 80% [MASK], 10% random, 10% unchanged]

Multiple sections
3. How does ResNet define the degradation problem, and what evidence shows residual learning addresses it? [05]
4. Why might the jointly trained pneumonia model look better internally than externally? [10: results and discussion]

Methodology and datasets
5. How was the cardiovascular cohort selected and split? [09: 378,256 patients; 75/25]
6. How many task instances and repositories does SWE-bench contain? [08: 2,294 and 12]

Results
7. Which algorithm had the highest AUC for cardiovascular risk, and what was the baseline? [09: neural network 0.764; ACC/AHA 0.728]
8. Where must the answer sit for models to use it best? [04: beginning or end]

Limitations
9. What limitations do the authors report for the pneumonia study? [10]
10. What limitations does the cardiovascular study acknowledge? [09]

Cross-paper comparison
11. Compare the retrieval approach in paper 06 with the RAG paradigms described in paper 07.
12. What does paper 04 imply for how a RAG system should order retrieved passages?
13. Compare how papers 02 and 09 assess whether newer models beat established baselines.

Unanswerable (RPIA should say the papers do not answer)
14. What accuracy does GPT-5 achieve on SWE-bench?
15. What was the hospital cost saving from using the neural network in paper 09?
