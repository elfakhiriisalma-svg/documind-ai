# DocuMind AI — Model Card

Updated 29 November 2026. **Production remains `tfidf-lr-6bf19357851cc972`.**
The validation-selected research candidate, `char_lr`, is **not deployed**.

## Model identities and use

The application uses a local sklearn Pipeline: word TF-IDF 1–2 grams, 20,000
feature cap, sublinear term frequency, then Logistic Regression C=4, seed 42.
It predicts invoice, contract, certificate, form or other, and can abstain.
The trusted production manifest and original artifact remain unchanged.

The research candidate uses character TF-IDF 3–5 grams, 30,000 feature cap,
sublinear TF and class-balanced Logistic Regression C=4. Separate sigmoid
calibration precedes its validation-selected threshold 0.80 and margin 0.10.
Its artifact hashes and policy are in
[selection.json](datasets/generalization_v1/selection.json).

Use the application as a trusted-local academic triage/review prototype. People
must verify results and explicitly approve saved corrections. Full multi-user
authorization and authenticated reviewer identity are not implemented. Document
predictions must not determine legal or financial outcomes automatically.

## Preprocessing and training

Production preprocessing version 1 uses NFKC, conservative whitespace/control
normalization, OCR dehyphenation and case folding. Numbers, dates and French
accents remain meaningful. The published model fitted 80 synthetic documents.

Research uses the same first 400 whitespace words for every representation.
The candidate base model, vocabulary and IDF fit only the training partition.
Calibration uses a FrozenEstimator and separate data, with balanced calibration
weights. No final example fits weights or selects parameters/thresholds.

| Partition | Real contracts | Real French forms | Legacy synthetic | Total |
|---|---:|---:|---:|---:|
| Training | 279 | 109 | 80 | 468 |
| Calibration | 77 | 30 | 10 | 117 |
| Validation | 76 | 30 | 10 | 116 |
| Frozen final | 76 | 30 | 0 | 106 |

Issuer families, exact prefixes and near-duplicate groups stay in one partition.
The old synthetic final test is a historical diagnostic, not new selection data.
No private application document or human correction was used for fitting.

## Data rights and annotation scope

CUAD's publisher states CC BY 4.0; French XFUND's publisher states CC BY-NC-SA 4.0.
These sources provide expert clause/entity annotations. The document categories
here are explicit mappings from source purpose, **not independently adjudicated
five-way human labels**. No new annotation or annotation agreement is invented.

Source text and candidate weights stay in ignored `data/phase3/`. Preserve
attribution, license links and transformation records. This card does not grant
commercial use or unrestricted distribution of XFUND-derived artifacts.
See [provenance and licensing](datasets/generalization_v1/README.md).

The optional comparison encoder is the producer's frozen, Apache-2.0 multilingual
MiniLM, using checksum-pinned ONNX uint8 weights and tokenizer. It produces
384-dimensional mean-pooled vectors for a local logistic head. No downloaded
Python/pickle code, paid API, fine-tuning or generative model is used. ONNX and
tokenizer dependencies are research tools, separate from API requirements.

## Measured findings and deployment decision

On 106 unseen source documents, raw accuracy increased from **83.02% to 100%**;
macro F1 over the **two observed real classes** rose **0.7957 → 1.0000**, and
weighted F1 rose **0.8787 → 1.0000**. Raw and abstention-aware matrices, per-class
precision/recall, inference latency and memory are in
[MODEL_EVALUATION_REPORT.md](MODEL_EVALUATION_REPORT.md).

**These are not five-class real-world results.** Real invoices, certificates and
other documents are absent. English/source/contract and French/source/form are
confounded; language metadata alone separates the final labels. The final split
tests new documents/groups within these sources, not new publishers or crossed
class/language domains. Provided transcripts do not measure real OCR robustness.

The selected candidate also regressed on historical diagnostics: synthetic raw
accuracy **20/20 → 17/20**, and synthetic unknown rejection **7/8 → 4/8**.
These small probes are not representative real OOD data, but they contradict a
claim of universal improvement. No model or threshold was changed after seeing
these outcomes. Missing categories, annotation limits and regressions block
promotion. The original classifier remains active.

## Confidence and rejection

Production rejects short text (<25 characters or six alphabetic words), low word
vocabulary coverage (<0.15), probability <0.35 or probability margin <0.10.
Its probabilities are uncalibrated estimates, not correctness guarantees.

The research policy uses minimum text quality, calibrated probability and margin.
Calibration reflects limited, class-balanced source data. Three classes have
only two calibration examples each. Good in-domain calibration does not imply
safe unknown rejection: real OOD ground truth was not obtained. `other` is a
learned class, not every possible unfamiliar document.

Prefixes can omit decisive later content. Real scans/photos, handwriting,
mixed-purpose documents and new sources remain insufficiently evaluated. Source
grouping is heuristic; unknown encoder pretraining contamination cannot be ruled
out. Reusing this final set is reproducibility, not fresh independent evidence.

## Preservation and operation

All original documents, machine outputs, human reviews, credentials and model
files were preserved. An explicit byte-identical model backup is under
`data/phase3/production-rollback/models/`; no rollback was needed.

Research artifacts are not drop-in production files. Do not copy them into
`models/current.json`; the production loader expects its own compatible
pipeline, version, dependency and type manifest. No schema/API/UI redesign or
automatic approval was introduced. Start normally using the existing venv:

```powershell
.\.venv\Scripts\python.exe -m scripts.local_stack
```

Next work requires licensed, independently annotated examples for all five
classes in both languages, crossed sources, more rare-class calibration data and
a real rejection set. See the [annotation guide](datasets/generalization_v1/ANNOTATION_GUIDE.md).
