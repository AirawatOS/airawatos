# Retrieval relevance threshold — draft (G-06b)

**Status:** Draft for owner review (2026-12-03)
**Problem:** knowledge search always returns its top matches, however weak. A registrar asking "Who approves purchases
above 100,000?" (the finance manual is not readable by them) got three unrelated scholarship and admissions clauses,
shown exactly like answers. A user cannot tell "nothing relevant" from "here is your answer".

## Calibration (university-staging, 2026-12-03)

Model `bge-m3` (1,024 dimensions, cosine). Corpus: the 14 synthetic documents, current-version sections only, retired
documents excluded. Each question was embedded through the model gateway as a query, the same way the knowledge engine
does it.

**Questions with an answer** (top score; the right clause was ranked first in all 12):

| Score | Question |
|---|---|
| 0.757 | What is the deadline to appeal a final grade? |
| 0.756 | How many days of annual leave do staff get? |
| 0.754 | What IELTS score do non-English applicants need? |
| 0.749 | Can I withdraw from a course after week ten? |
| 0.739 | ما هي مدة التظلم من الدرجة النهائية؟ (grade appeal, Arabic) |
| 0.725 | What GPA is needed to keep a merit scholarship? |
| 0.716 | Who approves purchases above 100,000? (finance officer) |
| 0.711 | When must a data breach be reported? |
| 0.702 | How much attendance is required in each course? |
| 0.662 | How often does the Board of Trustees meet? |
| 0.607 | Who decides research ethics applications? |
| 0.543 | ما هو الحد الأدنى للحضور؟ (minimum attendance, short Arabic) |

**Questions with no answer in the corpus** (top score):

| Score | Question |
|---|---|
| 0.536 | What time does the cafeteria close? |
| 0.472 | How do I renew my driving licence? |
| 0.470 | Recommend a good laptop for programming |
| 0.442 | Who approves purchases above 100,000? (registrar — finance not readable) |
| 0.387 | What is the weather in Dubai tomorrow? |
| 0.374 | How do I bake a chocolate cake? |
| 0.331 | ما هي عاصمة فرنسا؟ |
| 0.317 | What is the capital of France? |
| 0.307 | Who won the football world cup? |

The two ranges nearly touch (0.536 vs 0.543): a single cut-off either hides a real answer (a short Arabic question) or
shows an unrelated clause. Short Arabic questions score lowest among real answers.

## Proposal

Two bands, per embedding model, set in the knowledge engine's configuration (not hard-coded), and returned with every
result so every reader (Knowledge app, assistants, the site) treats them the same way:

| Top score | Shown as |
|---|---|
| ≥ 0.60 (`CONFIDENT_SCORE`) | **Answer**: results as today |
| 0.50 – 0.60 (`MIN_SCORE`) | **Possibly related**: shown under "These passages may be related — check the source" |
| < 0.50 | **No answer**: "No document you can read answers this question." (no passages) |

Applied to the calibration set: all 12 answerable questions are still shown (11 as answers, the short Arabic one as
"possibly related"); 7 of the 8 unanswerable ones — including the registrar's purchases question — show "No answer";
the cafeteria question shows as "possibly related".

Assistants (expert chat) pass only **Answer**-band passages to the model; with none, they say the documents they can
read do not cover the question, instead of answering from weak matches.

## Build

- `knowledge-engine` 0.1.4: `MIN_SCORE` / `CONFIDENT_SCORE` (declared config, defaults 0.50 / 0.60 for `bge-m3`);
  each hit carries `band`; the response carries `answered` (any hit in the Answer band). Expert chat grounds only on
  Answer-band passages.
- Knowledge app: the three displays above.
- Thresholds are model- and corpus-dependent: recalibrate when the embedding model changes, and per organisation once
  real documents replace the synthetic ones (this calibration script is the method; keep it with the tests).

## Not solved here

- Short Arabic questions score low. Hybrid retrieval (adding Arabic/English full-text search, available in Postgres,
  to the vector score) is the fix — G-06b.
- A threshold says "nothing relevant", not "nothing you may read": the registrar is not told that a finance document
  exists. That is deliberate (audiences must not leak titles).
