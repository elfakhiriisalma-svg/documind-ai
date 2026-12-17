# Locally trained artifacts

Run `python -m scripts.train_classifier` from the project root. The trainer writes
an immutable version directory containing `pipeline.skops`, `metadata.json`, and
`evaluation.json`, then atomically updates `current.json`. Generated models are
ignored by Git; source datasets and measured evaluation reports live elsewhere.

Only use artifacts created by this project's local trainer. No model download,
upload, user-selected path, or network model repository is supported. Loading
checks directory containment, SHA-256 integrity, preprocessing/dependency versions,
and an explicit skops type allowlist. Hashes detect corruption, not a malicious
person who can also rewrite the manifest. Restrict write access to this folder.
Never copy third-party serialized files here. Restart the API after retraining
if you need to clear any already-running request; new requests read current.json.
