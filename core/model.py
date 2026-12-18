"""Logistic regression with Platt calibration, in plain Python at inference time.

Training uses numpy (Newton/IRLS with L2). The exported artifact is a JSON file
of feature order, standardisation stats and coefficients, so the Lambda runtime
needs nothing beyond the standard library.
"""
from __future__ import annotations

import json
import math


class LogisticModel:
    def __init__(self, features, mean, scale, weights, bias, calib=(1.0, 0.0)):
        self.features = list(features)
        self.mean = list(mean)
        self.scale = list(scale)
        self.weights = list(weights)
        self.bias = float(bias)
        self.calib_a, self.calib_b = calib

    # -- inference (stdlib only) ------------------------------------------
    def logit(self, x: dict) -> float:
        z = self.bias
        for name, w, mu, sd in zip(self.features, self.weights, self.mean, self.scale):
            v = float(x.get(name, 0.0))
            z += w * ((v - mu) / (sd if sd else 1.0))
        return z

    def predict_proba(self, x: dict) -> float:
        raw = 1.0 / (1.0 + math.exp(-self.logit(x)))
        # Platt scaling on the logit keeps the shape, fixes the slope/intercept.
        logit = math.log(max(raw, 1e-9) / max(1e-9, 1 - raw))
        return 1.0 / (1.0 + math.exp(-(self.calib_a * logit + self.calib_b)))

    def contributions(self, x: dict) -> list[tuple[str, float]]:
        out = []
        for name, w, mu, sd in zip(self.features, self.weights, self.mean, self.scale):
            v = float(x.get(name, 0.0))
            out.append((name, w * ((v - mu) / (sd if sd else 1.0))))
        return sorted(out, key=lambda kv: abs(kv[1]), reverse=True)

    # -- persistence -------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "features": self.features,
            "mean": self.mean,
            "scale": self.scale,
            "weights": self.weights,
            "bias": self.bias,
            "calibration": {"a": self.calib_a, "b": self.calib_b},
        }

    @classmethod
    def from_dict(cls, d: dict) -> "LogisticModel":
        c = d.get("calibration") or {}
        return cls(d["features"], d["mean"], d["scale"], d["weights"], d["bias"],
                   (c.get("a", 1.0), c.get("b", 0.0)))

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=1)

    @classmethod
    def load(cls, path: str) -> "LogisticModel":
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))


def _sigmoid(z: float) -> float:
    return 1.0 / (1.0 + math.exp(-z))


def fit(X, y, l2: float = 1.0, iters: int = 60):
    """IRLS (Newton-Raphson) for L2-regularised logistic regression."""
    import numpy as np

    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    n, k = X.shape
    Xb = np.hstack([np.ones((n, 1)), X])
    w = np.zeros(k + 1)
    reg = l2 * np.eye(k + 1)
    reg[0, 0] = 0.0
    for _ in range(iters):
        p = 1.0 / (1.0 + np.exp(-(Xb @ w)))
        W = np.clip(p * (1 - p), 1e-6, None)
        grad = Xb.T @ (p - y) + reg @ w
        H = Xb.T @ (Xb * W[:, None]) + reg
        step = np.linalg.solve(H, grad)
        w -= step
        if np.max(np.abs(step)) < 1e-8:
            break
    return w[0], w[1:]


def fit_platt(logits, y):
    """Fit a 1-D logistic on the model logit (Platt scaling)."""
    a, b = 1.0, 0.0
    for _ in range(200):
        ga = gb = 0.0
        haa = hbb = hab = 0.0
        for z, t in zip(logits, y):
            p = _sigmoid(a * z + b)
            d = p - t
            ga += d * z
            gb += d
            w = max(p * (1 - p), 1e-6)
            haa += w * z * z
            hbb += w
            hab += w * z
        det = haa * hbb - hab * hab
        if abs(det) < 1e-9:
            break
        da = (hbb * ga - hab * gb) / det
        db = (haa * gb - hab * ga) / det
        a -= da
        b -= db
        if max(abs(da), abs(db)) < 1e-8:
            break
    return a, b


def train(features, rows, labels, l2: float = 1.0, folds: int = 5, seed: int = 7) -> tuple[LogisticModel, dict]:
    """Fit standardisation + weights on all rows, calibration on out-of-fold logits."""
    import numpy as np

    X = np.array([[float(r[f]) for f in features] for r in rows])
    y = np.array(labels, dtype=float)
    mean = X.mean(axis=0)
    scale = X.std(axis=0)
    scale[scale == 0] = 1.0
    Z = (X - mean) / scale
    bias, weights = fit(Z, y, l2=l2)

    # Out-of-fold logits for honest calibration.
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(y))
    oof = np.zeros(len(y))
    for f in range(folds):
        test_idx = idx[f::folds]
        train_idx = np.setdiff1d(idx, test_idx)
        b_f, w_f = fit(Z[train_idx], y[train_idx], l2=l2)
        oof[test_idx] = b_f + Z[test_idx] @ w_f
    a, b = fit_platt(list(oof), list(y))

    model = LogisticModel(features, list(mean), list(scale), list(weights), float(bias), (a, b))
    oof_prob = [1.0 / (1.0 + math.exp(-(a * z + b))) for z in oof]
    return model, {"oof_prob": oof_prob, "oof_logits": list(oof)}
