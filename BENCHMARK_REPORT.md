# DocuMind AI — Benchmark Report

Phase 2, 29 November 2026. Evidence-first evaluation; local inference only.

## Assessment

The application is a working, tested engineering prototype. **Real-world AI
accuracy is not established.** No representative, independently human-annotated
collection was available in the workspace. New synthetic challenge data and six
external-source diagnostic cases were evaluated separately. Synthetic raw text
classification reaches 30/30, while the external raw classifier gets only 4/6
and the deployed confidence policy accepts one correct and one wrong case.
This gap is the main finding, not a claim of near-perfect classification.

OCR language coverage and a narrowly defined field-rule gap were improved using
development data. The published classifier, confidence threshold and training
corpus were preserved. No model was retrained or replaced for application use.
An exploratory classifier was fitted in memory only, using the old training
partition; it was not deployed. Human approval remains explicit and manual.

## Evidence and reproducibility

- [Frozen dataset and provenance](datasets/benchmark_v1/README.md), split hashes,
  [development selection](datasets/benchmark_v1/selection.json).
- [All final observations, predictions and timings](docs/benchmark-results.json).
- [Derived confusion matrices and failure cases](docs/benchmark-analysis.json).
- [External source results](docs/benchmark-external-results.json),
  [paired-input integrity](docs/benchmark-protocol-checks.json).
- [Worker integration](docs/phase2-worker-verification.json),
  [preservation](docs/phase2-preservation.json), [security](docs/phase2-security.json).
- [Real browser review](docs/phase2-screenshots/browser-verification.json).

The original 120 synthetic classification rows use source groups and an 80/20/20
train/validation/test split. The published model is `tfidf-lr-6bf19357851cc972`,
word TF-IDF (1–2 grams) + Logistic Regression, loaded as a trusted local skops
artifact. Its existing threshold is 0.35; probabilities are uncalibrated.

New challenge distribution: 20 development rows (4 per class) and 30 final rows
(6 per class). All five classes are invoice, contract, certificate, form and
other. Development/final groups and texts are disjoint; no new rows enter
training. Against all old classification/field texts, maximum SequenceMatcher
similarity was 0.6325; development-to-final maximum was 0.6034. Exact duplicates
were absent. This reduces lexical leakage but cannot establish independent
human authorship or remove shared synthetic style bias.

The coding assistant authored and checked fictional source strings and explicit
field annotations, including nulls. **No independent human ground-truth review
or agreement study was performed.** External source labels were assigned from
publisher purpose, also without independent adjudication. An independently
human-annotated real benchmark remains required before claiming representative
performance. No final/external case was used for tuning.

`selection.json` was frozen before the final run. Final quality uses 30 unique
images, with three repetitions per condition for latency only (90 timings each).
Before/after use identical original image SHA-256 hashes, English data bytes,
model, threshold, hardware and serial processing. Condition order alternates
between repetitions. Repetitions are not counted as 90 accuracy examples.

## Controlled development experiments

| Experiment | Development evidence | Decision before final test |
|---|---|---|
| English OCR baseline | CER 0.5790%, WER 1.4315% | Reference |
| 2× upscaling of small images | Same aggregate CER/WER as baseline | Reject extra processing |
| English + pinned French data | CER 0.5238%, WER 1.0225% | Select language coverage |
| Bilingual + upscaling | Same aggregate CER/WER as bilingual | Keep simpler bilingual only |
| Semicolon label separator | Fields 73 TP / 1 FN → 74 TP / 0 FN; no FP | Promote rules-1.1.0 |
| Character TF-IDF (3–5), LR C=4 | Accuracy 95%, macro F1 0.9492 | No gain over published word model; do not deploy |

The character experiment fitted only the original 80 training rows with seed 42.
There was no final-set hyperparameter search, threshold lowering, model artifact
replacement or retraining on challenge/external data. Both word and character
models scored 95% on the 20 development texts. More tuning on such a small set
would not establish generalization.

A Windows configuration issue was found during setup: quoted `--tessdata-dir`
was passed literally by pytesseract. The production service now temporarily sets
and restores TESSDATA_PREFIX within the existing serialized OCR path. Language
files stay project-local; Program Files and original English bytes are unchanged.
The initial failed run produced no complete final scores; no final-set tuning
followed it. French data is pinned by URL and SHA-256 in ocr-data.json.

## Final OCR and field results

Each fixture is a real raster image passed to native Tesseract 5.4, not mocked
recognition or direct PDF extraction. Primary quality figures cover PNG fixtures;
existing JPEG/scanned/multi-page/mixed PDF cases are regression tests, not extra
independent benchmark observations.

CER = character Levenshtein edits / reference characters. WER uses whitespace
word tokens. Both use NFC Unicode normalization and collapsed whitespace;
case, accents and punctuation remain significant. Counts are summed before
corpus division (micro aggregation), with 5,658 reference characters and 776
reference words. Rates can exceed 100% when insertions are numerous.

| Measure | Before | After |
|---|---:|---:|
| CER | 0.58% (33 edits) | 0.44% (25 edits) |
| WER | 2.45% (19 edits) | 1.42% (11 edits) |
| Fields: correct text + known category, F1 | 0.9817 | 1.0000 |
| Fields: OCR text + known category, precision | 0.9340 | 0.9554 |
| Fields: OCR text + known category, recall | 0.8919 | 0.9640 |
| Fields: OCR text + known category, F1 | 0.9124 | 0.9596 |
| Fields: OCR text + known category, exact match | 155/168 (92.26%) | 163/168 (97.02%) |
| Fields: actual OCR + actual classification, precision | 0.9583 | 0.9868 |
| Fields: actual OCR + actual classification, recall | 0.6216 | 0.6757 |
| Fields: actual OCR + actual classification, F1 | 0.7541 | 0.8021 |
| Fields: full pipeline exact match | 126/168 (75.00%) | 132/168 (78.57%) |

There are 24 schema-bearing final documents, 168 top-level slots, 111 positive
values and 57 nulls. Six `other` documents have no schema. Exact Decimal-equivalent
amounts and ISO dates are compared; strings remain case/accent-sensitive. A wrong
non-null value contributes FP and FN; a correct null is TN, never TP. Nested
identified_fields dictionaries require a whole-field match. F1 does not receive
credit for the many correctly absent fields. In the full pipeline, abstention
leaves expected positive fields missing; it is not discarded from the metric.

The known-category figures isolate field rules/OCR, not full application quality.
After improvement, 107 TP / 5 FP / 4 FN remain under that oracle category setting.
The actual pipeline has 75 TP / 1 FP / 36 FN. Correct synthetic oracle results do
not imply reliable real field extraction or meaningful field probabilities.

## Classification metrics and confusion matrices

On untouched reference text, raw five-way classification is 30/30: accuracy,
macro precision, recall and F1 are all 1.000. Its confusion matrix has 6 on each
diagonal and zero elsewhere. A most-frequent DummyClassifier fitted only on the
old training partition scores 20% accuracy and macro F1 0.0667 on this balanced
challenge. These are **synthetic** results.

The real application includes abstention. With correct reference text it accepts
23/30 (76.67% coverage), all correct. With real OCR text it accepts 21/30 (70.00%
coverage), all correct, before and after. Counting abstentions as unsuccessful
classifications gives **70% full-pipeline accuracy**, not 100%. Over the five
supported target classes, macro precision is 1.000, recall 0.700 and F1 0.7723.
High precision coexists with poor coverage; confidence is not calibrated accuracy.

| Class after OCR | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| invoice | 1.000 | 1.000 | 1.000 | 6 |
| contract | 1.000 | 0.500 | 0.667 | 6 |
| certificate | 1.000 | 1.000 | 1.000 | 6 |
| form | 1.000 | 0.167 | 0.286 | 6 |
| other | 1.000 | 0.833 | 0.909 | 6 |

Both before/after full-pipeline confusion matrices are identical. Rows are true
labels, columns predicted labels; `unknown` is an abstention output and has no
true examples in this five-class challenge. A separate open-set quality study
was not possible with these annotations.

| Actual / predicted | invoice | contract | certificate | form | other | unknown |
|---|---|---|---|---|---|---|
| invoice | 6 | 0 | 0 | 0 | 0 | 0 |
| contract | 0 | 3 | 0 | 0 | 0 | 3 |
| certificate | 0 | 0 | 6 | 0 | 0 | 0 |
| form | 0 | 0 | 0 | 1 | 0 | 5 |
| other | 0 | 0 | 0 | 0 | 5 | 1 |
| unknown | 0 | 0 | 0 | 0 | 0 | 0 |

### External-source diagnostic — keep separate

Six official-source cases comprise three native PDFs (first page direct text)
and three explicitly marked short web-text excerpts. Download failures are
recorded; the insufficient Arizona excerpt was excluded. Source types differ,
forms are overrepresented, template covers are short, and these are not filled
customer documents. No OCR CER/WER or field score is invented for these sources.

Raw accuracy = 4/6 (66.67%); macro precision = 0.600, recall = 0.800, F1 = 0.6667.
The unchanged application policy accepts 2/6 (33.33% coverage), with 1/2 accepted
predictions correct (50%). Counting abstentions as errors, accuracy = 1/6
(16.67%). Do not infer a stable population rate from six cases.

| Source | Label | Raw prediction | Application output | Uncalibrated probability |
|---|---|---|---|---:|
| ca-invoice-excerpt | invoice | invoice | unknown | 0.281 |
| tx-certificate-excerpt | certificate | certificate | certificate | 0.378 |
| usgs-report-excerpt | other | other | unknown | 0.323 |
| irs-w9 | form | other | unknown | 0.233 |
| fr-cerfa | form | certificate | certificate | 0.418 |
| uk-contract | contract | contract | unknown | 0.261 |

Raw external confusion matrix:

| Actual / predicted | invoice | contract | certificate | form | other |
|---|---|---|---|---|---|
| invoice | 1 | 0 | 0 | 0 | 0 |
| contract | 0 | 1 | 0 | 0 | 0 |
| certificate | 0 | 0 | 1 | 0 | 0 |
| form | 0 | 0 | 1 | 0 | 1 |
| other | 0 | 0 | 0 | 0 | 1 |

The blank Cerfa title contains “certificat” but its intended purpose is a form.
The word model predicts certificate at 0.418 and accepts it: a concrete confident
semantic error. IRS W-9 is predicted other at 0.233 and safely abstained. Lowering
the threshold using these final observations would leak evaluation information
and would not correct the Cerfa semantic error, so it was not done.

## Processing time

Hardware: Intel Core i5-10210U, 4 cores / 8 threads, approximately 8 GB RAM;
Windows 11, Python 3.14.3, Tesseract 5.4, CPU only. Dependency versions, model version,
per-document durations, input hashes and condition order are in the results JSON.

Seconds per document, 90 serial measurements per condition:

| Stage | Before p50 | After p50 | Before p95 | After p95 |
|---|---:|---:|---:|---:|
| input preparation | 0.000698 | 0.000731 | 0.001119 | 0.001124 |
| ocr | 0.296239 | 0.380840 | 0.376266 | 0.536270 |
| classification | 0.001238 | 0.001209 | 0.001770 | 0.002152 |
| fields | 0.000241 | 0.000237 | 0.000471 | 0.000479 |
| pipeline | 0.298285 | 0.382785 | 0.378785 | 0.538550 |

The pipeline timer includes fixture file writing/preparation, real OCR,
classification and fields. Fixture rendering, trusted model cold load, HTTP,
PostgreSQL transactions, Streamlit rerender, queue waiting and human review are
excluded. This is not upload-to-approval latency or a concurrent throughput/SLA
claim. OCR dominates. Bilingual OCR improves the measured errors at a latency
cost; no speedup is claimed. Three repeats on one PC cannot establish robust
production latency confidence intervals. Per-document detail is retained rather
than only aggregate timing.

## Main failure causes and next experiments

1. **Synthetic-to-real distribution shift.** Tiny template-driven training data
   misses blank official forms and contextual purpose. Acquire consented,
   independently annotated real documents; split by organization/template/time.
2. **Abstention and vocabulary coverage.** Five of six synthetic forms and three
   of six contracts abstain after OCR. Measure calibration, risk/coverage and
   unknown-type rejection on new human-labelled validation data; freeze a new
   independent final set before selecting any threshold.
3. **OCR accents and blank lines.** After improvement, test-14 loses the accent in
   PRÉSENCE; test-20 reads Accès as Accés; test-23 drops É; test-22 recognizes blank
   underscore lines as `|`, creating spurious name/email values. These final
   failures are recorded, not used to tune another undocumented rule.
4. **Separator coverage.** Semicolon-labelled dates were missed. A small dev-only
   change closed that verified gap without replacing the extractor. Existing
   persisted machine outputs and human corrections were not backfilled.
5. **Cascade errors.** Unknown classification intentionally prevents category
   fields, explaining much of the gap between known-category F1 and pipeline F1.
   Do not silently force a category to inflate extraction coverage.
6. **Input realism.** Next OCR study needs manually transcribed real scans,
   photographs, skew, blur, stamps and tables; CER/WER and latency should be
   stratified by source, language, layout and resolution. Add field-level human
   adjudication and a second annotator before quoting real extraction accuracy.

## Automation security decision

Fresh local npm audit: n8n 2.45.7 has 166 affected package entries (28 critical,
76 high, 59 moderate, 3 low). These include transitive metavulnerabilities and
are not 166 unique proven exploits. A separate same-day lockfile-only 2.49.8
candidate still reports 146 entries, including 30 critical. It was not installed.
Blind npm repair proposed an unverified downgrade to1.17.0 and was rejected.

Maintainer advisories and dependency paths were reviewed, including
[expression sandbox escape](https://github.com/n8n-io/n8n/security/advisories),
[tar drive-relative hardlink traversal](https://github.com/advisories/GHSA-qffp-2rhf-9h96)
and Axios prototype-pollution advisories in the recorded audit. Some connector/
archive paths may not be reachable through this specific HTTP-only workflow;
absence of a proof of exploit is not a clean-runtime security assessment.
[npm audit documentation](https://docs.npmjs.com/cli/npm-audit/) explains dependency
reporting/remediation behavior. No exploit was executed against retained data.

The project's needs are only polling and four authenticated stage calls. The
**default replacement is scripts/automation_worker.py**, using existing FastAPI
business services and durable PostgreSQL leases/retries/checkpoints. It accepts
only loopback URLs, disables environment proxy routing for its token, logs no
lease capabilities or source text, and never approves reviews. No new runtime
dependency or workflow engine is needed. Default CMD/PowerShell startup uses it;
Docker Compose places n8n behind an explicit legacy profile. Port 5678 was closed.

Legacy n8n code/store/workflow/encrypted credentials remain intact and offline.
`--legacy-n8n` is explicit compatibility opt-in with a warning. **Archived npm
vulnerabilities remain unresolved; they were removed from the default running
path, not patched or declared harmless.** Resuming n8n requires a new security
assessment. Python pip-audit scanned the installed environment and found zero
known advisories; pip check passed. Neither scan proves production security.
The document APIs still lack full end-user authorization; trusted local use only.

Real replacement-worker evidence includes synthetic invoice/certificate OCR and
classification, unknown→needs_review, persisted fields, Streamlit display,
queued jobs surviving API restart, model-missing retry, worker restart and second
attempt using the same OCR timestamp. These were actual child processes/HTTP/
PostgreSQL operations, separate from mocked fault tests. No n8n execution is
claimed for the replacement-worker run.

## UI, preservation and regression verification

All seven tabs were reviewed in a real browser. Search returned the four new
p2-worker samples, unfiltered library pagination reached page 2, selected invoice
remained available in Analysis/Review/Monitor, model/version/evidence displayed,
unreviewed approval remained disabled, and recovery job showed ready_for_review
with 2/3 attempts. No review save/approval was clicked. Duplicate headings/footer
were removed; technical metadata remains optional. At the narrow default browser
viewport, some metric labels truncate and tab navigation scrolls; desktop/mobile
layout refinement remains a presentation limitation. Screenshots are real, not
mockups: [dashboard](docs/phase2-screenshots/dashboard.jpg),
[library](docs/phase2-screenshots/library.jpg), [analysis](docs/phase2-screenshots/analysis.jpg),
[review](docs/phase2-screenshots/review.jpg), [automation](docs/phase2-screenshots/automation.jpg).

Phase 2 preservation: all 52 original document rows, 7 human reviews, 75 review
events, 12 original jobs, 75 original automation events and 63 original upload/model/
dataset files verified unchanged. Four fictional uploads/jobs and 25 new job
events were added; totals are 56/7/75/16/100. Original .env values are unchanged;
only nonsecret optional OCR_ADDITIONAL_LANGUAGE and OCR_TESSDATA_DIR were appended.
Legacy workflow/encrypted credential hashes match the checkpoint. Backups remain
private under ignored data/phase2, including PostgreSQL dump and n8n SQLite copy.

Final full regression: **436 passed, 0 failed, 0 skipped** (14 native PostgreSQL
cases). Ruff lint/format, pip check and Alembic checks passed. See [phase2-checks.json](docs/phase2-checks.json) for the final test
count, tool results and schema revision. The initial full regression exposed
three unit tests inheriting local optional OCR language environment values from
Streamlit dotenv initialization. Test fixture configuration was isolated; no
assertion was weakened. Subsequent full regression passed. Real OCR, trained ML,
PostgreSQL, fields, reviews/exports and auth/concurrency/retry regressions are
included. No records were reset; nothing was staged or committed.

## Run and reproduce

From PowerShell in this preserved checkout:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m scripts.local_stack
# UI http://127.0.0.1:8501 ; Swagger http://127.0.0.1:8000/docs
```

For benchmark reproduction, use the commands in datasets/benchmark_v1/README.md.
The recorded selection is frozen: running --development again intentionally
fails. New experiments need a versioned protocol and a new untouched final set.
A credible interview presentation should show both the controlled improvements
and the external failures, explain abstention and provenance, and describe the
real-data annotation/calibration work still needed.
