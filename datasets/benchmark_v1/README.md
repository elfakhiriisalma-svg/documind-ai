# Benchmark v1 — frozen challenge corpus

Created 29 November 2026. This is **synthetic proof-of-concept data**, authored
and checked by the coding assistant. There was no independent human annotator,
real customer sampling, or inter-annotator agreement study. Field annotations
are explicit expected values, including nulls, checked against the fictional
source strings. They are not a substitute for manually verified real documents.

| Split | Invoice | Contract | Certificate | Form | Other | Total |
|---|---:|---:|---:|---:|---:|---:|
| Development | 4 | 4 | 4 | 4 | 4 | 20 |
| Frozen final | 6 | 6 | 6 | 6 | 6 | 30 |

English and French texts include label variations, semicolons, multiple amounts,
blank fields and deliberately ambiguous values. High-quality raster fixtures
use Arial with a few explicit degraded-image cases. They do not simulate the
variety of real scanners, handwriting, stamps, photographs or complex tables.
No original verification documents, published model bytes or old datasets were
modified. Supported-category documents have every schema field annotated;
`other` has no invented field schema.

## Protocol

`frozen.json` records SHA-256 hashes before experimentation. Separate source
groups and texts are used for development and final evaluation. No new corpus
rows enter training. `leakage-audit.json` checks all 50 examples against all 120
old classification examples and 32 old field examples (exact/near-duplicate
rejection at SequenceMatcher 0.90). Group IDs and low lexical overlap cannot
prove independent authorship or remove synthetic-template/style bias.

Development compared English OCR, image upscaling, English+French OCR and their
combination. It also compared semicolon label parsing and an exploratory
character TF-IDF classifier trained only on the original 80 training examples.
`selection.json` freezes the decision **before** final evaluation. The final
30 examples were scored once for quality and repeated three times for latency;
repeats are not additional independent accuracy examples. No threshold was
changed using final or external-source outcomes. Do not overwrite the frozen
selection to make later experiments appear independent; create a new version
and a new untouched evaluation set instead.

## External-source check

`public-sources.json` records attempted official-source PDF downloads, failures,
source URLs and successful hashes. Three native PDFs use their first page only.
`official-excerpts.json` contains short web-text excerpts for three sources whose
native PDF could not be downloaded. Those excerpts are **not OCR inputs**.
Source bytes are cached under ignored `data/phase2/public/`; excerpts are
identified separately in every result. The Arizona source was excluded because
its accessible text was insufficient. All source labels were assigned from the
publisher's document purpose by the assistant, without independent adjudication.
The blank French Cerfa is labelled `form` despite “certificat” in its title.

Six purposively selected external sources cover all five labels (forms: two,
other categories: one each). This is a distribution-shift diagnostic, not a
representative or statistically reliable test set. No external source was used
to train, select or tune the model. External OCR/field accuracy cannot be scored
without independently transcribed and annotated ground truth.

## Reproduction

From the project root, use the existing trusted model and native Tesseract:

```powershell
.\.venv\Scripts\python.exe -m scripts.setup_ocr_languages --destination data/phase2/tessdata
.\.venv\Scripts\python.exe -m benchmarks.run --final --repeats 3
.\.venv\Scripts\python.exe -m benchmarks.analyze
.\.venv\Scripts\python.exe -m benchmarks.external --fetch
```

The last command fetches missing native PDFs and verifies recorded hashes. It fails
rather than silently replacing a changing official PDF. Native source licensing
must be checked before redistributing cached documents; PDFs are not committed.
French data comes from the pinned Apache-2.0 Tesseract tessdata_fast commit in
`ocr-data.json`; the installed English data is copied unchanged and verified.
See [the benchmark report](../../BENCHMARK_REPORT.md) for measured results and limits.
