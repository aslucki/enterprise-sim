"""Cut every image of a dataset to the area a camera would be aimed at, as a second dataset beside the first."""

from pathlib import Path

import yaml
from PIL import Image

from opslab.vision.dataset import categories

CROPS = Path(__file__).resolve().parent / "crops.yaml"


def cropped(source: Path, target: Path, long_side: int = 672) -> Path:
    """Write the cropped copy, enlarged to `long_side` so that small details get more of a model's attention."""
    boxes = yaml.safe_load(CROPS.read_text())
    for category in categories(source):
        left, top, right, bottom = boxes.get(category.name, (0, 0, 1, 1))
        wanted = [(p, "train/good") for p in category.references]
        wanted += [(s.path, f"test/{s.kind}") for s in category.test]
        for path, folder in wanted:
            # Some datasets number the images within sub-folders; the parent's name keeps them apart.
            name = path.name if path.parent.name == Path(folder).name else f"{path.parent.name}-{path.name}"
            out = target / category.name / folder / name
            if out.exists():
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            image = Image.open(path).convert("RGB")
            if category.name in boxes:
                width, height = image.size
                box = (left * width, top * height, right * width, bottom * height)
                image = image.crop(tuple(round(v) for v in box))
                scale = long_side / max(image.size)
                image = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
            image.save(out)
    return target
