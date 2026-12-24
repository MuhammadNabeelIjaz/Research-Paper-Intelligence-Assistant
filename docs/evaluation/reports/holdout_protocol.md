# Holdout question set (frozen before tuning)

`../datasets/holdout_questions_frozen.csv` holds 16 questions: 8 answerable and 8 unanswerable, written against the ten
research papers in this corpus. The file was committed before any change to the answer gate, so it was not used
to tune it.

How the labels were made: each answerable fact was located in the extracted paper text, and each unanswerable
fact was confirmed absent from the paper it concerns by a case-sensitive text search. These are author-checked
labels from text search. They are not human-verified ground truth. Keyword presence is a weak proxy; it does not
show that the answer is correct or that the citation supports it.

Use: run once after a gate change is frozen. Report results as an independent holdout only if nothing in the
gate was adjusted after seeing them. Any later tuning on these questions makes them development data.
