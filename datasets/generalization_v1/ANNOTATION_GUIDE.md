# Proposed guide for independent real-document annotation

This guide is for the next collection. It does not claim that the current
source-purpose mappings have received independent human adjudication.

Obtain reuse permission for every source and keep personal data private. Record
organization, template family, language, document date and license as metadata,
separate from classifier input. Group translations, amendments and duplicates.

| Label | Primary purpose |
|---|---|
| invoice | Request payment for identified goods/services; facture |
| contract | Define an agreement, rights or obligations; contrat |
| certificate | Attest a status, completion or verified fact; attestation/certificat |
| form | Collect answers, declarations or an application; formulaire |
| other | Legible documents with a clearly different purpose, within agreed scope |
| needs adjudication | Unreadable, mixed-purpose, incomplete or ambiguous examples |

Annotate purpose, not a heading keyword. A vehicle-transfer application can be a
form despite “certificat” in its title. An unsigned agreement can remain a
contract. Agree on the treatment of blank certificate templates before labeling;
do not retrofit the boundary to predictions. Split bundles or flag them.

Use two independent annotators who do not see predictions. Retain their original
labels, disagreements and adjudicated decisions, and measure agreement. Define
in-taxonomy `other` separately from insufficient/ambiguous/out-of-scope rejection.

Collect all five classes in both English and French across unrelated sources.
A preliminary minimum is 20 real final documents per class plus a separate real
rejection set; more is needed for stable language/source estimates. Separate
training, calibration, selection and final testing before experimentation.

Machine predictions and source directories are not human ground truth. Do not
reuse application reviews for training without a separate authorized plan.
