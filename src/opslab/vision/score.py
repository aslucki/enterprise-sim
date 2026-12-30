"""How good the scores of an inspection are: higher means "more likely defective"."""

from collections.abc import Sequence

# The share of good parts a threshold may throw out, on good images kept aside to set it.
FALSE_REJECTS = 0.05


def auroc(good: Sequence[float], defective: Sequence[float]) -> float:
    """The chance that a defective part scores above a good one; 0.5 is guessing."""
    if not good or not defective:
        return float("nan")
    wins = sum((d > g) + 0.5 * (d == g) for d in defective for g in good)
    return wins / (len(good) * len(defective))


def threshold(calibration: Sequence[float], false_rejects: float = FALSE_REJECTS) -> float:
    """The score that at most `false_rejects` of the calibration images, all good, exceed. No test image and no
    defect is looked at."""
    ordered = sorted(calibration, reverse=True)
    return ordered[min(len(ordered) - 1, int(false_rejects * len(ordered)))]


def decisions(said: Sequence[bool], actual: Sequence[bool]) -> dict[str, float]:
    """The usual figures of yes/no decisions, with "defective" as the positive class."""
    pairs = list(zip(said, actual, strict=True))
    tp, fp = sum(s and a for s, a in pairs), sum(s and not a for s, a in pairs)
    tn, fn = sum(not s and not a for s, a in pairs), sum(not s and a for s, a in pairs)

    def share(part: int, whole: int) -> float:
        return part / whole if whole else float("nan")

    recall, specificity = share(tp, tp + fn), share(tn, tn + fp)
    return {
        "accuracy": share(tp + tn, len(pairs)),
        "balanced_accuracy": (recall + specificity) / 2,
        "precision": share(tp, tp + fp),
        "recall": recall,
        "specificity": specificity,
        "f1": share(2 * tp, 2 * tp + fp + fn),
    }


def summary(records: list[dict], calibration: Sequence[float]) -> dict[str, float]:
    """Figures for one category from records of {kind, score, seconds, answer}; `calibration` holds the scores of
    the good images the threshold is set on."""
    actual = [r["kind"] != "good" for r in records]
    good = [r["score"] for r, bad in zip(records, actual, strict=True) if not bad]
    defective = [r["score"] for r, bad in zip(records, actual, strict=True) if bad]
    cut = threshold(calibration)
    result = {"images": len(records), "defective": len(defective), "auroc": auroc(good, defective)}
    result |= decisions([r["score"] > cut for r in records], actual)
    result["accuracy_all_good"] = len(good) / len(records)
    # A model that answers in words also has a decision of its own, without any threshold.
    if all(r.get("answer") is not None for r in records):
        result |= {f"own_{k}": v for k, v in decisions([r["answer"] for r in records], actual).items()}
    result["seconds"] = sum(r["seconds"] for r in records) / len(records)
    return result
