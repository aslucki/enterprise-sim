"""How good the scores of an inspection are: higher means "more likely defective"."""

from collections.abc import Sequence

FALSE_REJECT_LIMITS = (0.01, 0.05, 0.10)


def auroc(good: Sequence[float], defective: Sequence[float]) -> float:
    """The chance that a defective part scores above a good one; 0.5 is guessing."""
    if not good or not defective:
        return float("nan")
    wins = sum((d > g) + 0.5 * (d == g) for d in defective for g in good)
    return wins / (len(good) * len(defective))


def miss_rate(good: Sequence[float], defective: Sequence[float], false_rejects: float) -> float:
    """The share of defects let through when at most `false_rejects` of the good parts may be thrown out.

    The threshold is set on the very images it is judged on, so it flatters every method alike.
    """
    if not good or not defective:
        return float("nan")
    ordered = sorted(good, reverse=True)
    threshold = ordered[min(len(ordered) - 1, int(false_rejects * len(ordered)))]
    return sum(d <= threshold for d in defective) / len(defective)


def summary(records: list[dict]) -> dict[str, float]:
    """Figures for one category from records of {kind, score, seconds, answer}."""
    good = [r["score"] for r in records if r["kind"] == "good"]
    bad = [r["score"] for r in records if r["kind"] != "good"]
    result = {"images": len(records), "defective": len(bad), "auroc": auroc(good, bad)}
    for limit in FALSE_REJECT_LIMITS:
        result[f"missed_at_{limit:.0%}"] = miss_rate(good, bad, limit)
    # A model that answers in words also has a decision of its own, without any threshold tuned here.
    if all(r.get("answer") is not None for r in records):
        result["said_defect_on_good"] = sum(r["answer"] for r in records if r["kind"] == "good") / max(1, len(good))
        result["said_fine_on_defect"] = sum(not r["answer"] for r in records if r["kind"] != "good") / max(1, len(bad))
    result["seconds"] = sum(r["seconds"] for r in records) / len(records)
    return result
