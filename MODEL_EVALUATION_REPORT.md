# DocuMind AI — Model Evaluation Report

Phase 3 · 29 November 2026 · **Production classifier retained**

## Decision

The validation-selected character TF-IDF candidate improved raw accuracy from
**83.02% to 100% on 106 unseen source documents**. That result does not justify
deployment: the real test covers only English contracts and French forms,
categories are mapped from source purpose rather than independently adjudicated
five-way human labels, and important historical regressions appeared.

The selected candidate fell from **20/20 to 17/20** on the historical synthetic
test and from **7/8 to 4/8** rejections on historical synthetic unknown probes.
No model or threshold was changed after these results. The original model,
`tfidf-lr-6bf19357851cc972`, remains active, with a byte-identical rollback copy.

## 1. Current model and dataset audit

Production uses a sklearn Pipeline: word TF-IDF 1–2 grams, sublinear TF and
20,000-feature limit, followed by Logistic Regression C=4, random seed 42.
Preprocessing uses NFKC, conservative control/whitespace normalization, OCR line
dehyphenation and case folding. Numbers, dates and French accents remain useful.

The original corpus has 120 fictional texts: 24 per category, 60 English and
60 French, in 60 translated template families. Its group split is 80/20/20;
translations stay together and vectorizer/IDF fit training only. No exact
normalized duplicates or shared template groups across partitions were found.
All three legacy partitions score perfectly under raw inference, illustrating
the simplicity of the synthetic task, not proof against real-world overfitting.

Supported labels remain invoice, contract, certificate, form and other.
Production abstains for insufficient text, word-vocabulary coverage below 0.15,
leading probability below 0.35 or probability margin below 0.10. Probabilities
are uncalibrated. The previous 4/6 external score is historical context; it was
not reused as a new Phase 3 test or model-selection score.

[Full original-data audit](docs/generalization/dataset-audit.json).

## 2. Sources, licenses and annotation limits

Rights were reviewed before downloading data:

| Source | Provider terms | Use in this experiment |
|---|---|---|
| CUAD, The Atticus Project | Publisher states CC BY 4.0 | Real commercial contract contexts; mapped to contract |
| French XFUND, Xu et al. | Publisher states CC BY-NC-SA 4.0 | Supplied form transcripts; mapped to form |
| Frozen multilingual MiniLM | Producer states Apache-2.0 | Official pinned ONNX/tokenizer; local feature extraction only |

CUAD has expert clause annotations and XFUND human entity annotations. These are
not independent five-way document-category annotations. The mappings follow
provider-described document purpose; no new expert labels, annotation agreement
or manual adjudication is fabricated. Form/certificate and agreement-template
boundaries can remain ambiguous.

Primary evidence: [CUAD publisher](https://www.atticusprojectai.org/cuad/),
[XFUND license](https://github.com/doc-analysis/XFUND#license),
[MiniLM producer card](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2).
Attribution, transformations, pinned hashes, rights restrictions and citations
are recorded in the [dataset README](datasets/generalization_v1/README.md) and
[source registry](datasets/generalization_v1/sources.json).

FUNSD/RVL-CDIP have underlying rights caveats; DocILE requires a separate access
request. No access token or permission was invented or bypassed. Synthetic/LLM
invoice corpora were not presented as real data. Private application documents
and review corrections were not training material. Raw data and candidate weights
stay under ignored `data/phase3/`; no commercial eligibility or unrestricted
redistribution of XFUND-derived artifacts is inferred.

## 3. Frozen data preparation and leakage controls

510 CUAD contracts and 199 French XFUND forms were acquired. Contract contexts
are used once per document, not repeated per QA question. XFUND contributes text
without entity-label words, boxes, filenames or source IDs as model features.
Every approach receives the same first **400 whitespace words**. This is a
bounded-text study using supplied transcripts, not a full-document/OCR benchmark.

Two identical prefixes were removed. Issuer families and 43 character-similarity
pairs were grouped before splitting, leaving 707 unique real-source examples.
Grouping features are used only for duplicate prevention, never reused by a
predictive vectorizer. Groups and texts are disjoint across the four partitions.

| Partition | Real contracts | Real French forms | Legacy synthetic | Total |
|---|---:|---:|---:|---:|
| Training | 279 | 109 | 80 | 468 |
| Calibration | 77 | 30 | 10 | 117 |
| Validation/selection | 76 | 30 | 10 | 116 |
| Frozen final | 76 | 30 | 0 | 106 |

Seed: 20261129. Original translated validation families stay together when
assigned to calibration/selection. The old synthetic final set is excluded from
fitting and selection. Training counts are 295 contracts, 125 forms and 16 each
invoice/certificate/other; class-balanced weights address that imbalance without
inventing real examples or claiming representative deployment priors.

The [protected historical-set audit](docs/generalization/protected-set-audit.json)
checked 76 previous examples, including the six external cases. No exact overlap
or unresolved content match remained. Two initial character-cosine flags matched
an operation/maintenance contract's table of contents to unrelated blank-form
formatting. Inspection and alphanumeric/word comparisons resolved them:
character cosine 0.074/0.087 and word cosine 0.0124/0.00019. Initial evidence is
[retained separately](docs/generalization/protected-set-audit-initial.json).
No model, partition or threshold changed to resolve these false positives.

These checks reduce avoidable leakage; they cannot establish every corporate
alias/template relationship or rule out unknown encoder pretraining exposure.
Issuer grouping and similarity matching are heuristics, not absolute guarantees.

## 4. Controlled models, calibration and selection

The [prespecified protocol](datasets/generalization_v1/protocol.json) compares:

- Word TF-IDF 1–2 grams + balanced Logistic Regression C=4.
- Character TF-IDF 3–5 grams, 30,000 features + balanced Logistic Regression C=4.
- The same word representation + balanced LinearSVC C=1.
- Frozen, official quantized multilingual MiniLM chunk embeddings + balanced LR C=4.

MiniLM uses 126-token chunks plus special tokens, masked-mean pooling, average
chunk vectors and L2 normalization. Its encoder is not fine-tuned. Only the local
logistic head is fitted. No remote Python/pickle code, paid API or LLM is used.
All candidates share training/calibration/validation partitions. The before/after
baseline comparison changes the training/representation/calibration package;
it does not isolate the causal effect of data augmentation alone.

Sigmoid calibration uses a FrozenEstimator on the separate calibration partition.
The base fit and vocabulary are unchanged, verified by tests. Balanced weights
affect calibration only, intentionally. A single evaluation fold covers that
held-out partition. SVM margins are not called probabilities before calibration.
Three rare classes have only two calibration examples each; isotonic fitting
was not added to such limited data. See [sklearn's calibration guidance](https://scikit-learn.org/stable/modules/calibration.html).

| Candidate | Validation macro F1, five classes | Selected threshold | Margin | Policy utility |
|---|---:|---:|---:|---:|
| Word LR | 0.8654 | 0.90 | 0.10 | 0.8399 |
| Character LR | 0.9587 | 0.80 | 0.10 | 0.8680 |
| Word SVM | 0.8654 | 0.90 | 0.10 | 0.8430 |
| Frozen MiniLM + LR | 0.9587 | 0.90 | 0.10 | 0.7196 |

Policy utility averages five-class correct-acceptance recall and rejection of
eight existing synthetic validation probes. Model selection uses validation macro
F1, then policy utility, then a fixed simplicity order. Character LR won the
validation tie with MiniLM. [Selection and every candidate's calibration metrics](datasets/generalization_v1/selection.json)
were frozen before final predictions. No final outcome selected a model or threshold.

## 5. Final quality comparison: two real-source classes only

| Model | Raw accuracy | Macro F1, two observed classes | Weighted F1 | Coverage | Policy accuracy, abstentions count as errors |
|---|---:|---:|---:|---:|---:|
| Published baseline | 0.8302 | 0.7957 | 0.8787 | 0.5755 | 0.5755 |
| Word LR | 1.0000 | 1.0000 | 1.0000 | 0.9717 | 0.9717 |
| Character LR, selected on validation | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| Word SVM | 1.0000 | 1.0000 | 1.0000 | 0.9906 | 0.9906 |
| Frozen MiniLM + LR | 1.0000 | 1.0000 | 1.0000 | 0.7925 | 0.7925 |

There are 106 distinct quality examples in 95 groups, not 90 or 318 repeated
timing examples. Weighted F1 uses 76/30 class support; macro F1 averages only the
two observed real classes. JSON includes all-five zero-support placeholders;
those are not evaluated performance for the three missing real classes.
All accepted predictions were correct on this sample, for every approach.

| Class | Real support | Before precision | Before recall | Before F1 | After precision | After recall | After F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| contract | 76 | 0.9868 | 0.9868 | 0.9868 | 1.0000 | 1.0000 | 1.0000 |
| form | 30 | 1.0000 | 0.4333 | 0.6047 | 1.0000 | 1.0000 | 1.0000 |
| invoice | 0 | — | — | — | — | — | — |
| certificate | 0 | — | — | — | — | — | — |
| other | 0 | — | — | — | — | — | — |

Wrong predictions into missing-support classes remain visible in the confusion
matrix and penalize overall accuracy. The dashes do not hide those errors; they
prevent a claim of representative category performance without real positives.

Paired group bootstrap: 2,000 resamples, fixed seed, raw gain **16.98 percentage
points**, percentile 95% interval **[9.82, 24.76] points**. That interval is
conditional on this two-source corpus, not evidence of a five-class/new-publisher gain.

![Raw confusion matrices](docs/generalization/confusion-raw.png)

![Abstention-aware confusion matrices](docs/generalization/confusion-policy.png)

## 6. Inference latency and memory

The [profiling protocol](datasets/generalization_v1/profiling-protocol.json) fixes
30 IDs, 15 per real class, with three repetitions and a fresh child per model.
No embedding cache is used during timing. BLAS uses one thread; ONNX uses four
intra-op and one inter-op thread. One warmup is excluded. The Windows CPU-only
machine is an Intel Core i5-10210U with approximately 8 GB RAM.

| Model | Warm p50 ms | Warm p95 ms | Sampled peak RSS MiB | Incremental peak MiB | Model load seconds |
|---|---:|---:|---:|---:|---:|
| Published baseline | 10.598 | 14.308 | 228.7 | 17.1 | 1.344 |
| Word LR | 11.469 | 19.517 | 285.8 | 74.1 | 3.596 |
| Character LR | 16.228 | 22.587 | 322.1 | 110.2 | 4.086 |
| Word SVM | 11.717 | 17.744 | 285.3 | 73.4 | 3.940 |
| Frozen MiniLM + LR | 528.960 | 1138.883 | 680.0 | 468.6 | 7.156 |

Latency covers one document prefix, representation, probability and decision
policy; OCR, HTTP, PostgreSQL, UI and queue waiting are excluded. Model load and
integrity checks are measured separately. RSS includes Python/native state and
temporary buffers, sampled every 5 ms. Its increment is relative to the child's
pre-load RSS, not weight-file size or allocation per document. Brief spikes,
paging and background PC activity can affect results; no server SLA is claimed.

MiniLM matched the simpler candidates' raw score but took roughly 33 times the
selected character model's median inference time and more memory. Added
complexity did not establish superior real-world generalization in this study.
Dependency versions and hardware are recorded in
[environment.json](docs/generalization/environment.json).

## 7. Errors, confidence and promotion blockers

The original raw classifier misses 18 source labels: 17 forms and one contract.
Ten forms become certificate, six other and one contract; one contract becomes
certificate. Its policy accepts 61 correct examples and sends 45 to review:
44 low-confidence cases and one ambiguous margin. This illustrates the difference
between raw prediction accuracy and cautious application behavior.

All augmented methods resolve this narrow test, but **language metadata alone
also separates all 106 final labels**: English means contract, French means form.
This shortcut diagnostic is not a deployed text classifier. It demonstrates
source/language/class confounding despite document-group separation. English
forms, French contracts, new publishers and three real categories remain missing.

| Historical diagnostic | Published | Word LR | Character LR | Word SVM | MiniLM + LR |
|---|---:|---:|---:|---:|---:|
| Synthetic raw accuracy, 20 examples | 1.00 | 0.80 | 0.85 | 0.85 | 1.00 |
| Synthetic unknown probes rejected, eight examples | 7 | 7 | 4 | 6 | 7 |

These are historical diagnostics, not independently collected real OOD rates.
For the selected character model, base historical accuracy is 80% and calibrated
accuracy 85%; calibration does not explain all the regression. French contracts
can become form before calibration and other afterward. Imbalance, vocabulary/
style shift and source-language confounding are plausible contributors; the
experiment does not isolate every cause. [Actual cases and rejection reasons](docs/generalization/analysis.json).

On the real-source test, selected-model log loss is 0.0190, multiclass Brier-sum
score 0.0010 and ten-bin ECE 0.0187; baseline values are 1.1132, 0.5613 and 0.4759.
Brier sums squared error over five probabilities per document. ECE compares
leading confidence with accuracy in occupied bins. Good in-domain calibration
does not establish OOD safety; the selected candidate rejects only four of eight
historical unknown probes. No real unknown ground truth was obtained, and no
threshold was retuned after those outcomes.

![Reliability diagnostic](docs/generalization/reliability.png)

The [promotion decision](docs/generalization/promotion-decision.json) retains the
original model. Partial gain and its conditional interval pass, but real category
coverage, independent five-way human annotation and historical regressions do not.
No other candidate was substituted after looking at final scores. Research
artifacts are not drop-in files for the production loader.

## 8. Integration, preservation and final checks

Two fictional functional uploads exercised actual Streamlit AppTest upload/queue,
the live Python worker/FastAPI, real Tesseract, the published classifier, structured
fields and native PostgreSQL. Saved results displayed in Streamlit; review
revision stayed zero. No human correction or approval was submitted. This is
AppTest/HTTP verification, not a new manual-browser claim.

[Runtime evidence](docs/generalization/runtime-verification.json) and
[preservation checks](docs/generalization/preservation.json) record all counts.
All 56 original document rows, seven reviews, 75 review events, 16 jobs and 100
automation events remain unchanged. Two functional uploads/jobs and 12 job events
were added. All 76 original upload/model/dataset hashes, private `.env` bytes,
published model and archived n8n workflow/encrypted credentials were preserved.

Final regression: **450 passed, 0 failed, 0 skipped** in 91.28 seconds, including
14 native PostgreSQL cases and real OCR/ML/encoder checks. Ruff lint and formatting,
pip check and Alembic current/schema checks passed; pip-audit found zero known
advisories in the scanned environment. These software results do not override
the failed model-promotion gates. Exact tool results are in
[checks.json](docs/generalization/checks.json). No database reset, production
promotion, staging or commit occurred. Optional research tools are pinned in
`requirements/research.txt`; the API's runtime requirements remain unchanged.

Before final scoring, two engineering issues were corrected: probability-metric
columns are ordered explicitly for log loss, and NumPy vocabulary indexes are
stored as equivalent native integers with compressed skops artifacts. Tests verify
unchanged predictions. Incomplete/uncompressed research artifacts were retained
privately. Neither change modified the original model or used final outcomes.
An isolated data-only reproduction reproduced the frozen split hash; no extra
model training is claimed for that check.

## 9. Reproduce and next work

Use the existing trusted baseline and a fresh ignored namespace:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m pip install -r requirements/research.txt
$env:DOCUMIND_RESEARCH_DIR = 'data/phase3-reproduction'
.\.venv\Scripts\python.exe -m experiments.generalization_data --fetch
.\.venv\Scripts\python.exe -m scripts.train_generalization
.\.venv\Scripts\python.exe -m scripts.evaluate_generalization
Remove-Item Env:DOCUMIND_RESEARCH_DIR
# Original application:
.\.venv\Scripts\python.exe -m scripts.local_stack
```

The recorded run refuses to overwrite selection/results. Source/split checksums,
pinned dependencies and the trusted baseline are required; changed files fail
verification rather than silently substituting data. Data preparation is
idempotent for an existing frozen corpus. A new namespace preserves published
evidence. Reusing this final set is reproducibility, not new independent validation.

Before another deployment candidate, obtain licensed real invoices, certificates
and other documents plus crossed EN/FR sources; independently annotate purpose,
adjudicate form/certificate boundaries, add a real rejection set and increase
rare-class calibration support. Follow the
[annotation guide](datasets/generalization_v1/ANNOTATION_GUIDE.md), freeze a new
untouched final set, and compare against the preserved production baseline.
Better data coverage is the main blocker; a larger neural model alone does not solve it.
