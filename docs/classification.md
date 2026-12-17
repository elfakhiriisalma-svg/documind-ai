# Milestone 4 — local supervised classification

This is a working **synthetic-data ML prototype**, not demonstrated real-world
accuracy. It predicts invoice / Facture, contract / Contrat, certificate /
Attestation ou Certificat, form / Formulaire, other, or abstains as unknown with
status needs_review. It uses previously persisted text; classification never
repeats OCR. It performs no structured field extraction or generative inference.

## Dataset and split

See [dataset card](../datasets/README.md) and the complete UTF-8 JSONL source.
The corpus has 120 authored fictional texts, 24 in each class, 60 English and 60
French. Each bilingual pair shares one template family. With seed 42, each class
contributes eight families to training, two to validation and two to final test:
80/20/20 texts in total (16/4/4 per class). All partitions have all five classes.
No template family or translation pair crosses partitions. Distinct families
still share category terminology, which is intentional and makes this task easy.

Labels come from the author's intended document purpose. Original uploads and OCR
verification samples are untouched. Dataset checks reject invalid labels,
languages, missing fields, duplicate IDs/normalized text and inconsistent groups.
This is a group-aware stratification within classes, chosen over splitting rows
randomly because translations of one template are near duplicates.

## Pipeline and preprocessing

`normalize_text` performs NFKC Unicode normalization, whitespace folding,
removal of unnecessary controls/zero-width characters, and joining of alphabetic
words split by a hyphen at a newline. It preserves French accents, numbers,
dates, ordinary hyphens and punctuation. That line-wrap heuristic can sometimes
join a meaningful line-final hyphen; originals are always retained. Model-only
normalization additionally case-folds. No guessed O/0 substitutions, stemming,
stop-word deletion or number removal is applied.

The sklearn Pipeline contains a TfidfVectorizer with this shared preprocessing,
word unigrams/bigrams, sublinear term frequency, and at most 20,000 features,
followed by LogisticRegression(C=4, max_iter=1000, random_state=42).
The default vectorizer token pattern uses words/numbers of at least two
characters; punctuation is retained in text but is not itself a feature.

TF-IDF assigns each word/phrase a numeric weight: occurrence in a document
increases its weight; occurrence across many training documents reduces its
distinctiveness. The vectorizer learns vocabulary and document frequencies only
from the training partition. Logistic Regression learns category weights from
these vectors and returns five estimated probabilities. It is fast on CPU,
understandable, works well with sparse text, and supports probability-aware
abstention without another model. Hyperparameters were fixed before examining
the final test. A most_frequent DummyClassifier provides a trivial baseline.
No LinearSVC comparison was needed for this initial scope.

References: [scikit-learn text features](https://scikit-learn.org/stable/modules/feature_extraction.html#text-feature-extraction),
[LogisticRegression](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html),
[model persistence](https://scikit-learn.org/stable/model_persistence.html).

## Train on Windows

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m pip install -r requirements/dev.txt
.\.venv\Scripts\python.exe -m scripts.train_classifier
```

The script validates/splits, fits once on training only, selects an abstention
threshold on validation only, evaluates the untouched final test, and writes:

- `models/<version>/pipeline.skops`, `metadata.json`, `evaluation.json`;
- an atomically replaced `models/current.json` manifest;
- `docs/classification-evaluation.json` with all split IDs/groups, metrics,
  thresholds, confusion matrix, expected/actual predictions and unknown probes.

`--dataset`, `--output`, and `--report` accept alternative local paths for
experiments. Re-running with the same seed/data produces the same split and
predictions; serialized artifact/version identifiers may differ between runs.
Training never accesses PostgreSQL or modifies uploads. API requests never train.
The runtime is pinned to scikit-learn 1.9.1 and skops 0.16.0; artifact metadata
records/checks numpy/scipy versions too. Retrain after a dependency change.

Only load this project's locally trained artifacts. The loader uses skops with
an explicit normalization-function allowlist, verifies hashes and versions, and
rejects foreign types/path traversal. A local hash manifest is not an authenticity
signature; it cannot protect against someone who can rewrite that directory.
Never copy downloaded/untrusted serialized models there. Generated model files
are ignored by Git. The private `.env` and credentials were not changed.

## Measured evaluation (2026-10-30)

Current model: `tfidf-lr-6bf19357851cc972`. Training: 80 examples; validation: 20;
final test: **20**, with four texts (two families) per class. Raw closed-set
accuracy, macro precision, macro recall and macro F1 are all **1.000**.
Every class has precision/recall/F1 **1.000**, support **4**. The dummy accuracy is
**0.200**, macro F1 **0.0667**. These perfect synthetic scores reflect a small,
easy authored dataset. They do **not** establish real-world accuracy.

Confusion matrix: rows are true labels, columns are predicted labels. These are
the raw five-class predictions before abstention.

| True / Predicted | invoice | contract | certificate | form | other |
| --- | ---: | ---: | ---: | ---: | ---: |
| invoice | 4 | 0 | 0 | 0 | 0 |
| contract | 0 | 4 | 0 | 0 | 0 |
| certificate | 0 | 0 | 4 | 0 | 0 |
| form | 0 | 0 | 0 | 4 | 0 |
| other | 0 | 0 | 0 | 0 | 4 |

- Accuracy: fraction of all test documents with the correct raw label.
- Per-class precision: among predictions of that class, the fraction correct.
- Per-class recall: among true documents of that class, the fraction found.
- F1: harmonic mean of precision and recall; macro averages give each class
  equal weight. Support is the number of actual test documents for that class.
- Confusion matrix: counts of correct labels (diagonal) and confusions (off diagonal).
- Coverage: fraction receiving an accepted category after abstention. Accepted
  accuracy measures correctness only within that subset and must include coverage.

Actual held-out decisions, selected from the full JSON report:

| ID | Raw candidate | Final decision | Probability estimate |
| --- | --- | --- | ---: |
| invoice-08-en | invoice | invoice | 52.89% |
| contract-06-en | contract | contract | 37.12% |
| certificate-09-en | certificate | certificate | 58.48% |
| form-12-en | form | form | 49.32% |
| other-12-en | other | unknown (unfamiliar vocabulary) | 36.16% |

## Confidence and unknown documents

The validation-selected threshold is **0.35**. Ten candidate thresholds from 0.35
to 0.80 were evaluated on the 20 validation documents and eight separate synthetic
unknown/ambiguous probes. The objective is the mean of known correct acceptance
rate and probe rejection rate; a tie prefers a higher threshold. At 0.35, 14/20
validation texts were correctly accepted and 7/8 probes rejected (utility 0.7875).
The model was not refitted on validation or final test data.

Additional fixed safeguards require at least 25 normalized characters, six
alphabetic words of length two or more, vocabulary coverage >=0.15, and a
top-two probability gap >=0.10. These are transparent heuristics for abstention,
not keyword classification rules; categories come from the learned classifier.
Insufficient text has confidence null. Other rejected inputs retain the leading
candidate estimate for diagnosis but return category unknown, status needs_review.

On the final known test, **19/20 accepted (95% coverage), 19/19 correct**.
One “other” text was sent for review due to low vocabulary coverage. On the eight final
unknown/ambiguous probes, **7/8 were rejected**. A French tectonics passage was
accepted as other with **47.52%** confidence. “Other” is broad and author-designated
unknown boundaries are not objective; this is a concrete limitation of the policy.

Probabilities are **uncalibrated**, not correctness guarantees. A model may be
confidently wrong on unfamiliar text, keyword overlap or poor OCR. The small
validation set makes the threshold unstable. Vocabulary coverage is only a weak
OOD heuristic. The system cannot reliably detect all unsupported languages or
document types. French text classification is supported by the synthetic corpus;
native OCR currently has English data only, so French scans need fra data for
reliable OCR. Real data and independent calibration/unknown evaluation are needed.

Optional `.env` settings (restart FastAPI after changing):

```dotenv
CLASSIFICATION_MODEL_DIR=models
# CLASSIFICATION_CONFIDENCE_THRESHOLD=0.60
```

Leave the threshold unset to use model metadata. An override changes new
predictions only; explicit reclassification updates cached documents. Other
guardrails remain active.

## UI and API

Start PostgreSQL and both application processes using the README commands.
Upload/select a document, click **Extract Text**, then **Classify Document**.
The UI shows the actual category, estimated confidence when available, model
version and UTC date. Review cases show a warning and never claim a supported
category as certain. Enable **Reclassify using the current model** to rerun.
History includes the stored category. OCR display, copy and text download remain.

```powershell
$documentId = 'REPLACE-WITH-A-REAL-DOCUMENT-UUID'
$api = "http://127.0.0.1:8000/api/documents/$documentId"
Invoke-RestMethod -Method Post -Uri "$api/classify"
Invoke-RestMethod -Method Get -Uri "$api/classification"
Invoke-RestMethod -Method Post -Uri "$api/classify?reprocess=true"
```

POST requires completed extraction (409 otherwise). Unknown IDs return 404,
malformed UUIDs 422, row-lock conflicts 409, missing/unloadable models 503, and
database failures a sanitized 503. Insufficient text returns 200 with unknown /
needs_review, not an invented label. GET never loads a model or predicts. Initial
operational failures are persisted; failed reclassification preserves the entire
previous valid result and returns previous_result_available=true. Cached valid
results remain readable even if the model is temporarily missing. A new model
does not silently reclassify prior documents. If successful extraction changes
the saved text, its previous classification is cleared transactionally.

## Verify and improve

```powershell
# Native PostgreSQL must be running and Alembic applied. Ports must be free.
# This deliberately adds two synthetic uploads to the application history.
.\.venv\Scripts\python.exe -m scripts.verify_classification
```

This uses Streamlit AppTest controls against real HTTP Uvicorn, real Tesseract,
trained sklearn inference and actual PostgreSQL, then restarts Uvicorn. It checks
SQL rows, UI metadata, cache, file/text preservation, and persisted results after
restart. A real Streamlit server health check is also performed. It is automated
UI verification, not a manual browser test. Results are in
`docs/classification-verification.json`. It stops only its own child servers and
leaves PostgreSQL and verification records intact.

Before field extraction: collect consented real invoices/contracts/certificates/
forms/miscellaneous documents, create annotation rules including mixed documents,
deduplicate by source/template, reserve a larger final test, include genuine OCR
errors and unknowns, and measure class-specific errors and abstention coverage.
Then assess calibration on separate validation data and choose thresholds from
the actual cost of mistakes/review. Consider character n-grams and French OCR
data only after measuring needs. Do not tune against the frozen final test.
