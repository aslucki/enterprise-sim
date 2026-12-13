"""An inspection dataset laid out as <category>/train/good and <category>/test/<good or a kind of defect>."""

from dataclasses import dataclass
from pathlib import Path

IMAGES = (".png", ".jpg", ".jpeg")
GOOD = "good"


@dataclass(frozen=True)
class Sample:
    path: Path
    kind: str  # "good", or the name of the defect

    @property
    def defective(self) -> bool:
        return self.kind != GOOD


@dataclass(frozen=True)
class Category:
    name: str
    references: list[Path]  # good images to learn from or to compare against
    test: list[Sample]


def _images(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*") if p.suffix.lower() in IMAGES)


def categories(root: Path) -> list[Category]:
    """Every category under `root`, however deeply the archives were unpacked."""
    found = []
    for test in sorted(root.rglob("test")):
        train = test.parent / "train" / GOOD
        if not test.is_dir() or not train.is_dir():
            continue
        samples = [Sample(p, folder.name) for folder in sorted(test.iterdir()) if folder.is_dir()
                   for p in _images(folder)]  # fmt: skip
        found.append(Category(test.parent.name, _images(train), samples))
    if not found:
        raise ValueError(f"no category with train/good and test folders under {root}")
    return found
