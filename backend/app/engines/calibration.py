"""Calibration maths (pure functions, no I/O).

Task: a decision has a confidence c in [0,1] (how strongly the evidence supports it). The label is whether the
decision turned out CORRECT (predicted problem == actual problem). A calibrated confidence is an estimate of
P(correct | c), fitted by isotonic regression (pool-adjacent-violators). Because fitting and judging on the same
data flatters the fit, the improvement test uses k-fold cross-validation; a calibration is applied only if its
out-of-sample Brier score beats the raw confidence."""
import numpy as np


def _ratio(a, b):
    return round(a / b, 4) if b else None


def classification_metrics(pred_pos: list[bool], actual_pos: list[bool]) -> dict:
    tp = sum(p and a for p, a in zip(pred_pos, actual_pos))
    fp = sum(p and not a for p, a in zip(pred_pos, actual_pos))
    fn = sum((not p) and a for p, a in zip(pred_pos, actual_pos))
    tn = sum((not p) and (not a) for p, a in zip(pred_pos, actual_pos))
    n = tp + fp + fn + tn
    prec, rec = (tp / (tp + fp) if tp + fp else None), (tp / (tp + fn) if tp + fn else None)
    f1 = 2 * prec * rec / (prec + rec) if prec is not None and rec is not None and prec + rec else None
    return {"n": n, "tp": tp, "fp": fp, "fn": fn, "tn": tn, "accuracy": _ratio(tp + tn, n),
            "precision": None if prec is None else round(prec, 4), "recall": None if rec is None else round(rec, 4),
            "f1": None if f1 is None else round(f1, 4), "false_positive_rate": _ratio(fp, fp + tn)}


def calibration_metrics(conf: list[float], correct: list[bool], bins: int = 10) -> dict:
    n = len(conf)
    if n == 0:
        return {"n": 0, "brier": None, "ece": None, "bins": []}
    c, y = np.asarray(conf, dtype=float), np.asarray(correct, dtype=float)
    brier = float(np.mean((c - y) ** 2))
    idx = np.minimum((c * bins).astype(int), bins - 1)
    ece, out = 0.0, []
    for b in range(bins):
        m = idx == b
        k = int(m.sum())
        if k:
            ac, acc = float(c[m].mean()), float(y[m].mean())
            ece += abs(acc - ac) * k / n
            out.append({"bin_low": round(b / bins, 4), "bin_high": round((b + 1) / bins, 4), "n": k,
                        "avg_confidence": round(ac, 4), "accuracy": round(acc, 4)})
    return {"n": n, "brier": round(brier, 6), "ece": round(float(ece), 6), "bins": out}


def fit_isotonic(conf: list[float], correct: list[bool]) -> dict:
    """Pool-adjacent-violators. Returns knots {xs, ys}; prediction is linear interpolation (monotone non-decreasing).
    Tied confidence values are aggregated first (weight = count) so identical inputs always get one identical output."""
    x = np.asarray(conf, dtype=float)
    y = np.asarray(correct, dtype=float)
    ux, inv = np.unique(x, return_inverse=True)
    sums, wts = np.bincount(inv, weights=y), np.bincount(inv).astype(float)
    blocks = []  # [sum_y, weight, x_min, x_max]
    for xi, si, wi in zip(ux, sums, wts):
        blocks.append([si, wi, xi, xi])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            s, w, lo, hi = blocks.pop()
            blocks[-1][0] += s
            blocks[-1][1] += w
            blocks[-1][3] = hi
    xs, ys = [], []
    for s, w, lo, hi in blocks:
        mean = s / w
        for px in ((lo, hi) if hi > lo else (lo,)):
            xs.append(float(px))
            ys.append(float(mean))
    return {"xs": xs, "ys": ys}


def apply_isotonic(params: dict, conf):
    out = np.interp(np.asarray(conf, dtype=float), params["xs"], params["ys"])
    return np.clip(out, 0.0, 1.0)


def cross_validated_predictions(conf: list[float], correct: list[bool], folds: int) -> list[float]:
    """Out-of-sample calibrated confidences: each fold is predicted by a model fitted on the other folds.
    Folds come from a seeded random permutation so ordering patterns in the data cannot bias the estimate."""
    n = len(conf)
    fold_of = np.random.default_rng(0).permutation(n) % folds  # seeded shuffle: deterministic, independent of row order
    out = np.zeros(n)
    c = np.asarray(conf, dtype=float)
    for f in range(folds):
        test, train = fold_of == f, fold_of != f
        if not test.any() or not train.any():
            out[test] = c[test]
            continue
        params = fit_isotonic(c[train].tolist(), [bool(v) for v in np.asarray(correct)[train]])
        out[test] = apply_isotonic(params, c[test])
    return out.tolist()
