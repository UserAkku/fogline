"""A fingerprint of the model artifacts.

One definition, used by the Lambda and by the local server, so a number served
anywhere can be matched to the model that produced it.
"""
from __future__ import annotations

import hashlib
import os

ARTIFACTS = ("heads.json", "window_calibration.json", "meta.json")


def model_version(root: str) -> str:
    digest = hashlib.sha256()
    for name in ARTIFACTS:
        path = os.path.join(root, "data", "model", name)
        if os.path.exists(path):
            with open(path, "rb") as fh:
                digest.update(fh.read())
    return digest.hexdigest()[:12]
