"""Load only locally trained, versioned skops artifacts with explicit type trust."""

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

import numpy
import scipy
import sklearn
import skops
import skops.io as sio
from sklearn.pipeline import Pipeline

from ml.dataset import LABELS
from ml.model import PREPROCESSING_VERSION, ClassificationError

TRUSTED_TYPES = {"ml.preprocessing.normalize_for_model"}


def dependency_versions() -> dict[str, str]:
    return {
        "sklearn": sklearn.__version__,
        "skops": skops.__version__,
        "numpy": numpy.__version__,
        "scipy": scipy.__version__,
    }


def load_current(root: Path) -> tuple[Pipeline, dict]:
    root = root.resolve()
    try:
        manifest = json.loads((root / "current.json").read_text(encoding="utf-8"))
        version = manifest["version"]
        if not isinstance(version, str) or not re.fullmatch(r"tfidf-lr-[a-f0-9]{16}", version):
            raise ValueError("Invalid model version.")
        directory = (root / version).resolve()
        if directory.parent != root:
            raise ValueError("Model directory escapes configured root.")
        model_path = directory / "pipeline.skops"
        metadata_path = directory / "metadata.json"
        if model_path.resolve().parent != directory or metadata_path.resolve().parent != directory:
            raise ValueError("Artifact path escapes version directory.")
        model_bytes = model_path.read_bytes()
        metadata_bytes = metadata_path.read_bytes()
        if len(model_bytes) > 25_000_000:
            raise ValueError("Model exceeds local size limit.")
        digest = hashlib.sha256(model_bytes).hexdigest()
        if (
            digest != manifest["model_sha256"]
            or hashlib.sha256(metadata_bytes).hexdigest() != manifest["metadata_sha256"]
        ):
            raise ValueError("Artifact integrity check failed.")
        metadata = json.loads(metadata_bytes)
        if (
            metadata["version"] != version
            or metadata["dependencies"] != dependency_versions()
            or metadata["preprocessing_version"] != PREPROCESSING_VERSION
            or not 0.0 < metadata["threshold"] <= 1.0
        ):
            raise ValueError("Incompatible model metadata.")
        # Cache by verified content, not just path: replacing current.json is picked up.
        pipeline = _deserialize(model_bytes, digest)
        return pipeline, metadata
    except FileNotFoundError as exc:
        raise ClassificationError(
            "model_missing",
            "No trained local model is available. Run python -m scripts.train_classifier.",
        ) from exc
    except ClassificationError:
        raise
    except Exception as exc:
        # Never expose paths, serialized internals, or exception details over HTTP.
        raise ClassificationError(
            "model_load_error",
            "The local model could not be verified or loaded. Retrain it locally.",
        ) from exc


@lru_cache(maxsize=2)
def _deserialize(model_bytes: bytes, digest: str) -> Pipeline:
    unknown = set(sio.get_untrusted_types(data=model_bytes))
    if unknown - TRUSTED_TYPES:
        raise ValueError("Artifact contains unapproved Python types.")
    pipeline = sio.loads(model_bytes, trusted=sorted(TRUSTED_TYPES))
    if not isinstance(pipeline, Pipeline) or set(pipeline.named_steps) != {"tfidf", "classifier"}:
        raise ValueError("Unexpected model structure.")
    if set(pipeline.classes_) != set(LABELS):
        raise ValueError("Unexpected model categories.")
    return pipeline
