"""Ten invented research papers with known facts, used as exact ground truth.

Every name and number here is fictional. Papers 1/2, 3/4, 5/6, 7/8 and 9/10 share a
topic so that each one is a distractor for its neighbour.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pymupdf

# Each QA item: (question, expected answer string, field holding the evidence)
PAPERS: list[dict] = [
    {"key": "p01", "name": "GraniteNet", "title": "GraniteNet: Sparse Convolutions for Detecting Rock Fractures", "authors": "Amara Okafor, Lucas Brandt", "year": 2021, "columns": 1,
     "problem": "Manual inspection of drill core photographs for fractures is slow and inconsistent between geologists.",
     "objective": "The objective of this paper is to detect hairline fractures in drill core images automatically.",
     "method": "We propose GraniteNet, a network that applies sparse dilated convolutions followed by a ridge attention gate.",
     "training": "GraniteNet was trained with the Lion optimizer using a learning rate of 0.0004 and a batch size of 24.",
     "dataset": "We use the CoreScan corpus, which contains 18,450 annotated drill core photographs from seven boreholes.",
     "metric": "Performance is measured with boundary F1 score.",
     "results": "GraniteNet reaches a boundary F1 score of 0.873, compared with 0.791 for a standard U-Net baseline.",
     "hardware": "Training took 11 hours on two RTX 6000 graphics cards.",
     "limitations": "A limitation of our study is that wet core surfaces produce specular glare that causes false detections.",
     "qa": [("How many photographs are in the CoreScan corpus?", "18,450", "dataset"), ("What learning rate was GraniteNet trained with?", "0.0004", "training"),
            ("What boundary F1 score does GraniteNet reach?", "0.873", "results"), ("Which kind of attention gate follows the sparse convolutions in GraniteNet?", "ridge", "method"),
            ("How long did training GraniteNet take?", "11 hours", "hardware"), ("What causes false detections in the fracture study?", "glare", "limitations")]},
    {"key": "p02", "name": "StrataFormer", "title": "StrataFormer: Transformer Segmentation of Sedimentary Layers", "authors": "Ines Moreau, Tariq Haddad", "year": 2022, "columns": 2,
     "problem": "Boundaries between sedimentary layers in borehole imagery are gradual and hard to delineate.",
     "objective": "Our goal is to segment sedimentary layers along the full depth of a borehole.",
     "method": "We propose StrataFormer, a transformer that uses depth-aware positional encoding and a boundary refinement head.",
     "training": "Optimization used AdamW with a learning rate of 0.0001, a batch size of 8 and 60 epochs.",
     "dataset": "Experiments are run on the SedLayer benchmark, a collection of 6,320 borehole image strips.",
     "metric": "We report mean intersection over union.",
     "results": "StrataFormer obtains a mean intersection over union of 68.4 percent, ahead of the 61.9 percent of DeepLab.",
     "hardware": "One training run needs 19 hours on a single A100 accelerator.",
     "limitations": "The main limitation is that the model was only evaluated on siliciclastic basins and may not transfer to carbonate rock.",
     "qa": [("How many image strips does the SedLayer benchmark contain?", "6,320", "dataset"), ("For how many epochs was StrataFormer optimized?", "60 epochs", "training"),
            ("What mean intersection over union does StrataFormer obtain?", "68.4", "results"), ("What type of positional encoding does StrataFormer use?", "depth-aware", "method"),
            ("On which accelerator was StrataFormer trained?", "A100", "hardware"), ("To which rock type might StrataFormer fail to transfer?", "carbonate", "limitations")]},
    {"key": "p03", "name": "LinguaPrune", "title": "LinguaPrune: Vocabulary Pruning for Low-Resource Translation", "authors": "Mei Tanaka, Rahul Iyer", "year": 2020, "columns": 1,
     "problem": "Multilingual translation models carry vocabularies far larger than a single low-resource language needs.",
     "objective": "This study aims to shrink translation models for low-resource languages without losing quality.",
     "method": "LinguaPrune removes unused subword embeddings and then fine-tunes the remaining weights with back-translation.",
     "training": "Fine-tuning runs for 40,000 steps with a warmup of 2,000 steps.",
     "dataset": "The evaluation data is the HillTongues parallel corpus of 212,000 sentence pairs covering Balti and Shina.",
     "metric": "Translation quality is scored with chrF.",
     "results": "The pruned model is 57 percent smaller and scores 46.2 chrF, only 0.6 points below the full model.",
     "hardware": "All runs used one V100 card and finished within 7 hours.",
     "limitations": "A key limitation is that code-switched sentences are frequently mistranslated after pruning.",
     "qa": [("How many sentence pairs are in the HillTongues corpus?", "212,000", "dataset"), ("How many warmup steps does LinguaPrune fine-tuning use?", "2,000", "training"),
            ("By what percentage is the pruned translation model smaller?", "57 percent", "results"), ("What technique is used to fine-tune the remaining weights in LinguaPrune?", "back-translation", "method"),
            ("Which two languages does the HillTongues corpus cover?", "Balti and Shina", "dataset"), ("What kind of sentences are mistranslated after pruning?", "code-switched", "limitations")]},
    {"key": "p04", "name": "BridgeBERT", "title": "BridgeBERT: Pivot-Based Pretraining for Mountain Languages", "authors": "Sana Qureshi, Peter Novak", "year": 2023, "columns": 2,
     "problem": "Very small languages have too little monolingual text to pretrain an encoder directly.",
     "objective": "We aim to pretrain a useful encoder for mountain languages by pivoting through a related larger language.",
     "method": "BridgeBERT interleaves pivot-language and target-language sentences and masks 20 percent of tokens.",
     "training": "Pretraining lasts 12 epochs with a batch size of 64.",
     "dataset": "Pretraining draws on the RidgeText collection of 3.8 million sentences.",
     "metric": "We evaluate named entity recognition with entity-level F1.",
     "results": "On named entity recognition BridgeBERT attains an F1 of 71.5, against 63.0 for a multilingual baseline.",
     "hardware": "Pretraining consumed 52 hours on a cluster of four T4 cards.",
     "limitations": "One limitation is that the approach depends on the pivot language sharing the same script.",
     "qa": [("How many sentences does the RidgeText collection hold?", "3.8 million", "dataset"), ("What percentage of tokens does BridgeBERT mask?", "20 percent", "method"),
            ("What F1 does BridgeBERT attain on named entity recognition?", "71.5", "results"), ("How many epochs does BridgeBERT pretraining last?", "12 epochs", "training"),
            ("How many hours did BridgeBERT pretraining consume?", "52 hours", "hardware"), ("What must the pivot language share for BridgeBERT to work?", "script", "limitations")]},
    {"key": "p05", "name": "PulseGuard", "title": "PulseGuard: Early Warning of Arrhythmia from Wrist Sensors", "authors": "Daniel Ferreira, Aisha Rahman", "year": 2019, "columns": 1,
     "problem": "Intermittent arrhythmia is often missed during short clinic recordings.",
     "objective": "The aim of this work is to flag arrhythmia episodes from continuous wrist photoplethysmography.",
     "method": "PulseGuard combines a temporal convolutional network with a motion artefact filter driven by accelerometer readings.",
     "training": "The network was trained for 90 epochs using focal loss.",
     "dataset": "The cohort comprises 1,274 adult participants who wore the sensor for two weeks each.",
     "metric": "We report sensitivity and specificity.",
     "results": "PulseGuard achieves a sensitivity of 92.1 percent and a specificity of 88.7 percent.",
     "hardware": "The deployed model occupies 410 kilobytes and runs on the watch itself.",
     "limitations": "A limitation is that participants with darker skin tones were under-represented in the cohort.",
     "qa": [("How many participants are in the PulseGuard cohort?", "1,274", "dataset"), ("What loss function was used to train PulseGuard?", "focal", "training"),
            ("What sensitivity does PulseGuard achieve?", "92.1", "results"), ("Which sensor readings drive the motion artefact filter?", "accelerometer", "method"),
            ("How much memory does the deployed PulseGuard model occupy?", "410", "hardware"), ("Which participants were under-represented in the arrhythmia cohort?", "darker skin", "limitations")]},
    {"key": "p06", "name": "GlucoCast", "title": "GlucoCast: Forecasting Overnight Glucose with Recurrent Models", "authors": "Helena Virtanen, Omar Siddiqui", "year": 2021, "columns": 2,
     "problem": "Nocturnal hypoglycaemia is dangerous because sleeping patients cannot react to symptoms.",
     "objective": "This paper aims to forecast overnight glucose levels thirty minutes ahead.",
     "method": "GlucoCast is a two-layer gated recurrent unit that receives insulin dose, carbohydrate intake and prior glucose.",
     "training": "Models were fitted with a learning rate of 0.002 and early stopping after 15 stagnant epochs.",
     "dataset": "We analyse 9,860 nights of continuous glucose monitoring recorded from 143 patients.",
     "metric": "Forecast error is the root mean squared error.",
     "results": "GlucoCast reduces root mean squared error to 14.3 mg/dL from 18.9 mg/dL for linear autoregression.",
     "hardware": "Each patient model trains in under 4 minutes on a laptop processor.",
     "limitations": "The principal limitation is that exercise was not recorded and therefore could not be modelled.",
     "qa": [("How many nights of glucose monitoring were analysed?", "9,860", "dataset"), ("After how many stagnant epochs does early stopping occur?", "15", "training"),
            ("What root mean squared error does GlucoCast reach?", "14.3", "results"), ("What kind of recurrent unit does GlucoCast use?", "gated recurrent", "method"),
            ("How long does each patient model take to train?", "4 minutes", "hardware"), ("Which patient activity was not recorded in the glucose study?", "exercise", "limitations")]},
    {"key": "p07", "name": "FlakeFinder", "title": "FlakeFinder: Predicting Flaky Tests from Commit History", "authors": "Jonas Weber, Priya Nair", "year": 2022, "columns": 1,
     "problem": "Flaky tests fail without any code change and waste developer time.",
     "objective": "Our objective is to predict which tests will become flaky before they disrupt a build.",
     "method": "FlakeFinder trains a gradient boosted tree on 31 features mined from commit history and test logs.",
     "training": "The booster uses 500 trees with a maximum depth of 6.",
     "dataset": "The study mines 4,112 test cases from 27 open source Java projects.",
     "metric": "Precision and recall are reported.",
     "results": "FlakeFinder reaches a precision of 0.81 and a recall of 0.67 on unseen projects.",
     "hardware": "Feature extraction takes 3 seconds per commit on an ordinary build server.",
     "limitations": "A limitation is that the findings are restricted to Java and may not hold for dynamically typed languages.",
     "qa": [("How many test cases does the flaky test study mine?", "4,112", "dataset"), ("What maximum tree depth does the booster use?", "depth of 6", "training"),
            ("What precision does FlakeFinder reach on unseen projects?", "0.81", "results"), ("How many features does FlakeFinder use?", "31 features", "method"),
            ("How long does feature extraction take per commit?", "3 seconds", "hardware"), ("To which programming language are the flaky test findings restricted?", "Java", "limitations")]},
    {"key": "p08", "name": "PatchRank", "title": "PatchRank: Ordering Code Review Comments by Urgency", "authors": "Sofia Lindgren, Kwame Mensah", "year": 2024, "columns": 2,
     "problem": "Reviewers receive many comments on a pull request and cannot tell which ones block merging.",
     "objective": "We set out to rank review comments so that blocking issues appear first.",
     "method": "PatchRank fine-tunes a small code encoder with a pairwise ranking loss.",
     "training": "Fine-tuning used 5 epochs and a margin of 0.3 in the ranking loss.",
     "dataset": "The data consist of 58,900 review comments collected from an industrial monorepo.",
     "metric": "Ranking quality is measured with mean reciprocal rank.",
     "results": "PatchRank achieves a mean reciprocal rank of 0.742, improving on the 0.558 of chronological order.",
     "hardware": "Scoring a pull request takes 180 milliseconds on CPU.",
     "limitations": "An important limitation is that the labels come from a single company and reflect its review culture.",
     "qa": [("How many review comments are in the PatchRank data?", "58,900", "dataset"), ("What margin is used in the ranking loss?", "0.3", "training"),
            ("What mean reciprocal rank does PatchRank achieve?", "0.742", "results"), ("What type of loss does PatchRank use for fine-tuning?", "pairwise", "method"),
            ("How long does PatchRank take to score a pull request?", "180 milliseconds", "hardware"), ("Where do the labels in the review comment study come from?", "single company", "limitations")]},
    {"key": "p09", "name": "CanopyCount", "title": "CanopyCount: Estimating Orchard Yield from Drone Imagery", "authors": "Elena Petrova, Bilal Ahmed", "year": 2020, "columns": 1,
     "problem": "Growers estimate fruit yield by sampling a few trees, which gives large errors.",
     "objective": "The goal of this research is to estimate apricot yield for whole orchards from the air.",
     "method": "CanopyCount counts visible fruit with a detector and corrects for occlusion with a per-tree regression.",
     "training": "The detector was trained on image tiles of 640 pixels for 120 epochs.",
     "dataset": "Imagery covers 2,406 apricot trees across five orchards in two harvest seasons.",
     "metric": "We report mean absolute percentage error.",
     "results": "CanopyCount estimates yield with a mean absolute percentage error of 9.4 percent.",
     "hardware": "A 20 minute flight covers roughly three hectares.",
     "limitations": "",
     "qa": [("How many apricot trees does the orchard imagery cover?", "2,406", "dataset"), ("What tile size was the fruit detector trained on?", "640", "training"),
            ("What mean absolute percentage error does CanopyCount obtain?", "9.4", "results"), ("How does CanopyCount correct for occlusion?", "per-tree regression", "method"),
            ("How many hectares does one flight cover?", "three hectares", "hardware"), ("How many harvest seasons does the imagery span?", "two harvest", "dataset")]},
    {"key": "p10", "name": "SoilSense", "title": "SoilSense: A Theoretical Analysis of Irrigation Scheduling", "authors": "Victor Almeida", "year": 2018, "columns": 2,
     "problem": "Fixed irrigation calendars waste water when soil moisture varies across a field.",
     "objective": "This work seeks to characterise when threshold-based irrigation is provably water optimal.",
     "method": "SoilSense models soil moisture as a controlled stochastic process and derives a threshold policy.",
     "training": "The analysis assumes a drainage coefficient of 0.12 per day.",
     "dataset": "",
     "metric": "The quantity of interest is expected seasonal water use.",
     "results": "We prove that the threshold policy lowers expected water use by up to 23 percent relative to a fixed calendar.",
     "hardware": "",
     "limitations": "A limitation of the analysis is that rainfall is assumed to be independent from day to day.",
     "qa": [("What drainage coefficient does the irrigation analysis assume?", "0.12", "training"), ("By how much can the threshold policy lower expected water use?", "23 percent", "results"),
            ("How does SoilSense model soil moisture?", "stochastic process", "method"), ("What assumption about rainfall limits the analysis?", "independent", "limitations"),
            ("What problem do fixed irrigation calendars cause?", "waste water", "problem"), ("What quantity is of interest in the irrigation analysis?", "water use", "metric")]},
]

CROSS = [
    ("How do GraniteNet and StrataFormer differ in the way they process borehole and drill core images?", ["p01", "p02"]),
    ("Compare the datasets used for fracture detection and sedimentary layer segmentation.", ["p01", "p02"]),
    ("How do LinguaPrune and BridgeBERT help low-resource languages?", ["p03", "p04"]),
    ("Which limitations are reported for vocabulary pruning and for pivot-based pretraining?", ["p03", "p04"]),
    ("Compare what PulseGuard and GlucoCast monitor in patients.", ["p05", "p06"]),
    ("What results do the arrhythmia warning and glucose forecasting studies report?", ["p05", "p06"]),
    ("How do FlakeFinder and PatchRank support software developers?", ["p07", "p08"]),
    ("Compare the data mined for flaky tests and for code review comments.", ["p07", "p08"]),
    ("How do the orchard yield and irrigation scheduling papers help growers?", ["p09", "p10"]),
    ("Compare the evaluation measures of CanopyCount and SoilSense.", ["p09", "p10"]),
]

# Nothing in any paper answers these.
UNANSWERABLE = [
    # a detail the named paper never reports
    "What was the annotation cost in dollars for the CoreScan corpus?", "What is the inference latency of StrataFormer in milliseconds?",
    "How much funding did the LinguaPrune project receive?", "What dropout rate does BridgeBERT use?",
    "What is the battery life of the PulseGuard watch?", "What is the average age of the GlucoCast patients?",
    "Which continuous integration vendor hosts the FlakeFinder projects?", "How many reviewers annotated the PatchRank comments?",
    "What is the purchase price of the drone used by CanopyCount?", "Which sensor brand does SoilSense recommend?",
    # a plausible entity that is absent
    "What ImageNet top-1 accuracy does GraniteNet obtain?", "What is the BLEU score of StrataFormer?",
    "How does LinguaPrune perform on Swahili?", "What is BridgeBERT's score on the SQuAD benchmark?",
    "What AUROC does PulseGuard report on the MIMIC database?", "How accurate is GlucoCast for type 2 diabetes patients taking metformin?",
    "What precision does FlakeFinder reach on Python projects?", "How does PatchRank perform on the Linux kernel mailing list?",
    "What is the yield error of CanopyCount for mango trees?", "What water saving did SoilSense measure in field trials in Spain?",
    # out of scope
    "What is the boiling point of liquid nitrogen?", "Who won the 2018 football World Cup?", "How is the Higgs boson detected?",
    "What is the recommended dose of ibuprofen for adults?", "Which protocol secures web traffic with certificates?",
    "What are the causes of the French Revolution?", "How do black holes emit Hawking radiation?",
    "What interest rate did the central bank set?", "How is sourdough starter maintained?", "What is the capital of Mongolia?",
]

FILLER = {
    "Introduction": "Interest in this area has grown quickly, yet practical tools remain scarce and reports are hard to reproduce. This paper describes the design, the evidence and the remaining gaps.",
    "Related Work": "Earlier approaches relied on hand-written rules or generic models. They rarely reported how well they behaved outside the setting in which they were built.",
    "Discussion": "The findings suggest that modest, well targeted changes can matter more than model size. Further replication by independent groups would be welcome.",
}


def layout(paper: dict) -> list[list[tuple[str, str]]]:
    """Three pages, each a list of (heading, paragraph)."""
    pages = [
        [("Abstract", f"{paper['problem']} {paper['objective']}"), ("1 Introduction", FILLER["Introduction"]), ("2 Related Work", FILLER["Related Work"])],
        [("3 Method", f"{paper['method']} {paper['training']}"), ("4 Data", paper["dataset"]), ("5 Evaluation", f"{paper['metric']} {paper['hardware']}".strip())],
        [("6 Results", paper["results"]), ("7 Discussion", FILLER["Discussion"]), ("8 Limitations", paper["limitations"])],
    ]
    return [[(h, t) for h, t in page if t] for page in pages]


def gold_page(paper: dict, field: str) -> int:
    return {"problem": 1, "objective": 1, "method": 2, "training": 2, "dataset": 2, "metric": 2, "hardware": 2, "results": 3, "limitations": 3}[field]


def write_pdfs(folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for paper in PAPERS:
        doc = pymupdf.open()
        for number, sections in enumerate(layout(paper), start=1):
            page = doc.new_page(width=595, height=842)
            top = 60
            if number == 1:
                page.insert_text((50, top), textwrap.wrap(paper["title"], 60)[0], fontsize=15, fontname="hebo")
                rest = textwrap.wrap(paper["title"], 60)[1:]
                for line in rest:
                    top += 20
                    page.insert_text((50, top), line, fontsize=15, fontname="hebo")
                page.insert_text((50, top + 24), paper["authors"], fontsize=11)
                page.insert_text((50, top + 40), f"Published {paper['year']}", fontsize=10)
                top += 80
            two = paper["columns"] == 2
            x, y, chars = 50, top, 46 if two else 92
            for index, (heading, text) in enumerate(sections):
                if two and index == 2:
                    x, y = 310, top
                page.insert_text((x, y), heading, fontsize=12, fontname="hebo")
                y += 18
                for line in textwrap.wrap(text, chars, break_on_hyphens=False):
                    page.insert_text((x, y), line, fontsize=10)
                    y += 14
                y += 16
            page.insert_text((290, 815), str(number), fontsize=9)
        doc.set_metadata({})
        path = folder / f"{paper['key']}_{paper['name']}.pdf"
        doc.save(path)
        doc.close()
        paths.append(path)
    return paths
