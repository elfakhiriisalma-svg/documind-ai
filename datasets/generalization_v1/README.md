# Generalization v1 — licensed, partial real-source research corpus

This corpus is a **noncommercial academic research experiment**, not a complete
five-class real-world benchmark. Its data and candidate weights stay in ignored
`data/phase3/`. No raw source text, scans, private uploads or model weights are
published in this directory. Existing documents and reviews are not training data.

## Sources and rights reviewed before use

- **CUAD**, The Atticus Project: [publisher](https://www.atticusprojectai.org/cuad/),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Real commercial
  contracts with expert clause annotations; this experiment maps document purpose
  to `contract`. It does not pretend those clause annotations are five-way class labels.
- **French XFUND**, Xu et al.: [publisher repository and license](https://github.com/doc-analysis/XFUND#license),
  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
  Human-annotated forms mapped to `form`. The license is noncommercial/share-alike;
  attribution and transformations must be retained. Do not infer commercial eligibility.
- **Frozen multilingual MiniLM**, Sentence Transformers:
  [producer model card](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2),
  Apache-2.0. Official quantized ONNX weights and tokenizer are pinned by revision
  and SHA-256. No downloaded Python, pickle/joblib model or custom operator is used.

Attribution: Dan Hendrycks, Collin Burns, Anya Chen and Spencer Ball, *CUAD: An
Expert-Annotated NLP Dataset for Legal Contract Review*, NeurIPS 2021; Yiheng Xu,
Tengchao Lv, Lei Cui, Guoxin Wang, Yijuan Lu, Dinei Florencio, Cha Zhang and Furu
Wei, *XFUND: A Benchmark Dataset for Multilingual Visually Rich Form Understanding*,
Findings of ACL 2022. Credit the original authors; they do not endorse this project.

`sources.json` records other investigated datasets and why they were not used.
FUNSD has custom research terms and underlying image-rights caveats; RVL-CDIP
points to upstream copyright conditions; DocILE requires a separate research
access request. No permission/token was obtained or bypassed. Public availability
and a code repository's license are not sufficient proof of data reuse rights.
Synthetic invoice/LLM corpora were not substituted for missing real documents.

`source-lock.json` pins native download hashes; `encoder.json` records producer
license, revision and pooling. No automatic public redistribution occurs. Any
future release of derivative data/weights must separately satisfy source terms.

## Assembly, annotation scope and known limitations

510 CUAD contracts and 199 French XFUND forms were acquired. Contract contexts
are taken once per source document, not repeated once per QA annotation. XFUND
uses supplied block text, without feeding entity-label names, boxes, IDs or
filenames as features. All models receive the same first 400 whitespace words.
MiniLM uses masked-mean pooling over 126-token chunks plus special tokens, then
averages chunks and L2-normalizes. It is frozen; only its logistic head is fitted.

Issuer families, exact normalized prefixes and character-TF-IDF cosine >=0.90
near-duplicate pairs are unioned before splitting. Two exact-prefix duplicates
were removed and 43 near-duplicate pairs grouped, leaving **707 unique documents**.
The unsupervised grouping vectorizer sees source text solely for duplicate
prevention; its features/IDF are never reused in a predictive model.

Category labels are **source-purpose mappings**, not fabricated new expert
annotations. Existing expert annotations concern clauses/entities, not this
five-class task. No independent annotator adjudicated these category mappings.
Forms can contain certificate wording; source-based mapping may be ambiguous.
These are provided transcripts, not results of the application's Tesseract OCR.

| Partition | Real contracts | Real French forms | Legacy synthetic | Total |
|---|---:|---:|---:|---:|
| Training | 279 | 109 | 80 | 468 |
| Calibration | 77 | 30 | 10 | 117 |
| Validation / policy selection | 76 | 30 | 10 | 116 |
| Frozen final | 76 | 30 | 0 | 106 |

Split seed is 20261129; issuer/near-duplicate groups are disjoint. The original
80 synthetic training rows supplement all five classes. Each translated family
in the old validation set stays together: one family per class for calibration,
one for selection. The old synthetic test and Phase2 six-source results are
historical diagnostics, never new training or selection examples.

**Missing real invoice, certificate and other data is a promotion blocker.**
English/source/contract and French/source/form are confounded. Source metadata
can separate these two categories, so even perfect held-out scores would not
prove document understanding across organizations or languages. English forms,
French contracts and unseen publishers are not independently covered. The final
106 examples are unseen by the fitted classifiers, but not a new-source benchmark.
Pretraining contamination of a web-trained encoder cannot be ruled out.

## Frozen experiment and calibration

`protocol.json` declares four candidates and a validation-only selection rule.
Training uses balanced class weights to address 295 contract /125 form /16 each
other category in the combined training set. This does not invent real examples
or establish natural deployment priors. Sigmoid calibration uses separate data,
balanced calibration weights and a FrozenEstimator; the base model/vectorizer
are not refitted. Three classes have only two calibration examples each, so
calibration is especially uncertain there. Isotonic fitting was not added.

Abstention thresholds and margins use only validation plus eight existing
synthetic unknown probes. These probes are not a real open-set evaluation.
`other` remains a learned class, not all possible unfamiliar documents.
`selection.json` is written before any final prediction and must not be retuned
from its outcomes. The production model remains the original trusted artifact.

`profiling-protocol.json` fixes 30 documents (15 sorted IDs per real class),
three repetitions, fresh child processes, no embedding cache during timing,
BLAS1 / ONNX4 threads and 5ms RSS sampling. All 106 examples are used for quality;
timing repetitions are not additional independent accuracy examples.

## Reproduce without overwriting published evidence

Install only optional research tools into the existing venv:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m pip install -r requirements/research.txt
# Use a fresh ignored namespace; never overwrite the recorded run or production model.
$env:DOCUMIND_RESEARCH_DIR = 'data/phase3-reproduction'
.\.venv\Scripts\python.exe -m experiments.generalization_data --fetch
.\.venv\Scripts\python.exe -m scripts.train_generalization
.\.venv\Scripts\python.exe -m scripts.evaluate_generalization
Remove-Item Env:DOCUMIND_RESEARCH_DIR
```

The exact trusted baseline must still be available in `models/`; its original
manifest is recorded in `baseline-model.json`, with a local rollback copy under
`data/phase3/production-rollback/models/`. Source bytes, split hash and protocol
are verified. Changing dependency versions or source hashes may prevent exact
reproduction; scripts fail rather than silently substitute data. The recorded
run refuses to overwrite selection/results. A reproduction using the same final
set is a reproducibility check, not new independent evidence. A new model search
requires a new untouched real final set.

See [MODEL_EVALUATION_REPORT.md](../../MODEL_EVALUATION_REPORT.md) and
[MODEL_CARD.md](../../MODEL_CARD.md) for actual results, memory/latency, licensing
limits and the production decision.


## Protected historical examples

A 76-example exclusion audit covers the original synthetic final set, Phase2
challenge texts and six previous external cases. No exact or unresolved content
overlap was found. Two initial character-cosine flags arose from repeated blank/
punctuation formatting and were manually investigated with content/word evidence;
initial and resolved reports are retained under docs/generalization. Those
historical documents were not new model-selection or training data. Text checks
cannot prove absence of every source variant or unknown pretraining exposure.
