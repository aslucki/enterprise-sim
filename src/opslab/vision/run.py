"""Score a method on every test image, keep the single results, and print the figures by category."""

import json
import time
from math import isnan
from pathlib import Path

import yaml

from opslab.vision import score
from opslab.vision.dataset import Category, categories, split

TASKS = Path(__file__).resolve().parent / "tasks.yaml"
RESULTS = Path(__file__).resolve().parents[3] / "data" / "vision" / "results"


def tasks() -> dict[str, str]:
    """What to check in each category, in words, for the models that take words."""
    return yaml.safe_load(TASKS.read_text()) or {}


def _timed(call) -> tuple[float, float]:
    started = time.perf_counter()
    value = call()
    return value, time.perf_counter() - started


def anomaly(category: Category, detector) -> tuple[list[dict], list[float]]:
    """The records of the test images and the scores of the good images kept aside for the threshold."""
    learnt, aside = split(category.references)
    detector.fit(learnt)
    records = []
    for sample in category.test:
        value, seconds = _timed(lambda s=sample: detector.score(s.path))
        records.append({"image": sample.path.name, "kind": sample.kind, "score": value, "seconds": seconds})
    return records, [detector.score(p) for p in aside]


def words(category: Category, model, task: str, with_reference: bool) -> tuple[list[dict], list[float]]:
    learnt, aside = split(category.references)
    reference = learnt[0] if with_reference else None
    records = []
    for sample in category.test:
        value, seconds = _timed(lambda s=sample: model.score(s.path, task, reference))
        records.append({"image": sample.path.name, "kind": sample.kind, "score": value, "answer": value > 0.5,
                        "seconds": seconds})  # fmt: skip
    return records, [model.score(p, task, reference) for p in aside]


def table(results: dict[str, dict]) -> str:
    """One row per category and their plain average."""
    keys = list(next(iter(results.values())))
    mean = {k: sum(r[k] for r in results.values()) / len(results) for k in keys}
    mean["images"], mean["defective"] = (sum(r[k] for r in results.values()) for k in ("images", "defective"))
    rows = [["category", *keys]]
    for name, figures in [*results.items(), ("average", mean)]:
        rows.append([name] + ["-" if isnan(v) else f"{v:.0f}" if k in ("images", "defective") else f"{v:.3f}"
                              for k, v in figures.items()])  # fmt: skip
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(cell.rjust(w) for cell, w in zip(row, widths, strict=True)) for row in rows)


def inspect(data: Path, label: str, method: str, model: str, url: str, reference: bool, log=print) -> str:
    chosen = categories(data)
    if method == "anomaly":
        from opslab.vision.anomaly import Detector

        detector = Detector()
    else:
        from opslab.vision.vlm import Model

        described, asked = tasks(), Model(model, url)
        if missing := [c.name for c in chosen if c.name not in described]:
            raise ValueError(f"{TASKS.name} says nothing about {missing}")
    results, every, calibration = {}, {}, {}
    for category in chosen:
        log(f"{category.name}: {len(category.test)} images")
        if method == "anomaly":
            records, aside = anomaly(category, detector)
        else:
            records, aside = words(category, asked, described[category.name], reference)
        every[category.name], calibration[category.name] = records, aside
        results[category.name] = score.summary(records, aside)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{label}.json").write_text(
        json.dumps({"label": label, "records": every, "calibration": calibration, "summary": results})
    )
    return table(results)
