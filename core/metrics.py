"""Evaluation metrics: no accuracy theatre, only the numbers that matter here."""
from __future__ import annotations


def confusion(probs, labels, threshold):
    tp = fp = tn = fn = 0
    for p, y in zip(probs, labels):
        pred = 1 if p >= threshold else 0
        if pred and y:
            tp += 1
        elif pred and not y:
            fp += 1
        elif not pred and y:
            fn += 1
        else:
            tn += 1
    return tp, fp, tn, fn


def prf(probs, labels, threshold):
    tp, fp, tn, fn = confusion(probs, labels, threshold)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    accuracy = (tp + tn) / max(1, tp + tn + fp + fn)
    return {
        "threshold": round(threshold, 3),
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "specificity": round(specificity, 3),
        "f1": round(f1, 3),
        "accuracy": round(accuracy, 3),
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
    }


def brier(probs, labels):
    return round(sum((p - y) ** 2 for p, y in zip(probs, labels)) / max(1, len(labels)), 4)


def brier_skill(probs, labels, reference_probs):
    b = brier(probs, labels)
    bref = brier(reference_probs, labels)
    return round(1 - b / bref, 3) if bref else 0.0


def auc(probs, labels):
    pairs = sorted(zip(probs, labels))
    n_pos = sum(labels)
    n_neg = len(labels) - n_pos
    if not n_pos or not n_neg:
        return 0.5
    rank_sum = 0.0
    i = 0
    ranks = [0.0] * len(pairs)
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        avg = (i + j) / 2.0 + 1
        for k in range(i, j + 1):
            ranks[k] = avg
        i = j + 1
    for (p, y), r in zip(pairs, ranks):
        if y:
            rank_sum += r
    return round((rank_sum - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg), 3)


def reliability(probs, labels, bins=5):
    out = []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, p in enumerate(probs) if (lo <= p < hi) or (b == bins - 1 and p == 1.0)]
        if not idx:
            continue
        out.append({
            "bin": f"{int(lo * 100)}-{int(hi * 100)}%",
            "n": len(idx),
            "mean_predicted": round(sum(probs[i] for i in idx) / len(idx), 3),
            "observed_rate": round(sum(labels[i] for i in idx) / len(idx), 3),
        })
    return out


def best_threshold(probs, labels):
    best = (0.5, -1)
    for t in [x / 100 for x in range(5, 96)]:
        m = prf(probs, labels, t)
        score = (m["recall"] + m["specificity"]) / 2
        if score > best[1]:
            best = (t, score)
    return best[0]
