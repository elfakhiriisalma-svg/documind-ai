# SYNTHETIC proof-of-concept document corpus

Source: fictional examples authored in this workspace for Milestone 4; no external
dataset, customer document, verification upload, or personal data was used.
`synthetic_documents.jsonl` is the authoritative source, directly editable as UTF-8.
Each line contains id, text, label, group, and language. Labels were assigned by
the author from the intended document purpose, not by the trained classifier.

There are **120 examples: 24 per class** (invoice, contract, certificate, form,
other), 60 English and 60 French. Each class has 12 template families, each with
one English and one French counterpart. Fictional examples include several
invoice formats, commercial agreements, attestations, blank questionnaires, and
miscellaneous prose such as letters, recipes and reports. No sample generation
or modification of original uploaded OCR verification documents is involved.

Whole families, including translations, stay together. `split_groups(seed=42)`
sorts family names, deterministically shuffles within each class, reserves two
families for test, two for validation, and eight for training. Therefore each
class has 16 training, 4 validation and 4 test texts; totals are **80 / 20 / 20**.
This group-aware split maintains exact class balance and prevents a translation
of a training template from entering validation/test. The report records every
ID and group. The TF-IDF vocabulary/IDF is fitted on training text only.

`abstention_challenges.json` adds eight validation and eight separate test probes
with unfamiliar vocabulary, numeric/short content, or ambiguous category wording.
They are policy probes with author-assigned expectations, not a representative
sample of unknown documents. They are not part of classifier fitting. Validation
probes select the threshold; final test probes are used only for reporting.

Limitations: clean short texts, obvious category terms, small vocabulary, balanced
classes, bilingual translations and related writing style make this task easy.
Only two independent families per class appear in the final test. No real OCR
corruption, diverse real layouts, multi-purpose documents, or naturally occurring
class frequencies are represented. “Other” covers only the sampled prose genres;
its boundary with an unknown document is inherently uncertain. High synthetic
scores must never be presented as production or real-world accuracy.

Do not change the final test to improve metrics. With a real annotated corpus,
hold out sources/vendors/layout families (and duplicates) together, reserve a
larger untouched final test, and record an annotation guide and dataset version.
