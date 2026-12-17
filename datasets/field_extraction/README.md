# SYNTHETIC structured-field evaluation dataset

Source: fictional, manually authored examples and ground truth created for
Milestone 5. No customer data, downloaded corpus, existing upload, classifier
training/test document, or original OCR verification document was modified.
The documents are UTF-8 text with explicit category/classification status and
**every applicable schema field annotated**, including null. Money is stored as
decimal strings, dates as ISO strings, and ambiguous/unresolvable values as null.
Form dictionaries and party lists are annotated explicitly and compared strictly.

- `development.json`: 12 documents, three each for invoice, contract, certificate,
  form. Used for implementing/debugging the rules and as clean live OCR samples.
- `test.json`: 20 separate final documents: four each for the four supported
  categories, two other, two unknown. Of the 16 specialized documents, four use
  French wording and twelve English. Other/unknown probes add four English texts.
  The final split has 112 applicable top-level schema field slots, with 89
  nonnull and 23 absent/intentionally unresolved annotations.

The final examples/annotations were written before final evaluation. Rule
development used the development split and isolated unit cases. The final run
was used to report results, not to add rules for its missed prose/labels.
Each split has distinct IDs/texts; category labels and common field labels still
overlap as expected for a label-based extractor. SHA-256 is in each report.
There is no model fitting or statistical train/test split for these rules.

Coverage: reordered fields, English/French labels, accents, multiple parties,
invoice/due dates, different decimal/grouping/currency formats, missing totals,
no stated currency, conflicting totals/recipients, invalid/ambiguous dates,
blank forms, OCR-like extra spaces, unfamiliar form labels and prose-only facts.
Null annotations mean absent or not safely resolvable, never a guessed value.

Limitations: very small, clean and authored, with common label conventions.
Development OCR samples are not held-out real-world evaluation. The final field
evaluation takes the annotated category as input, isolating extraction quality;
it does not measure the classifier's generalization or combined OCR/ML accuracy.
There are no genuine photographed documents, handwriting, complex tables,
multi-column layouts or human annotation agreement estimates. These scores must
not be described as real-world accuracy. Keep the final split frozen and collect
independently annotated real documents for future evaluation.
