"""An anomaly detector that only ever sees good parts: how unlike them is each patch of a new image?

DINOv2 patch features compared with their nearest neighbours among the reference images, after AnomalyDINO
(Damm et al., 2024). Nothing is trained.
"""

from pathlib import Path

import numpy as np
import torch
from PIL import Image
from transformers import AutoModel

MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
PATCH = 14


class Detector:
    def __init__(self, model: str = "facebook/dinov2-base", long_side: int = 672, device: str = "cuda"):
        self.model = AutoModel.from_pretrained(model).to(device).eval()
        self.long_side, self.device = long_side, device
        self.memory: torch.Tensor | None = None

    def _features(self, path: Path) -> torch.Tensor:
        image = Image.open(path).convert("RGB")
        scale = self.long_side / max(image.size)
        # The network wants sides that are whole numbers of patches.
        size = tuple(max(PATCH, round(side * scale / PATCH) * PATCH) for side in image.size)
        pixels = np.asarray(image.resize(size, Image.BICUBIC), dtype=np.float32) / 255
        pixels = (pixels - np.array(MEAN, dtype=np.float32)) / np.array(STD, dtype=np.float32)
        tensor = torch.from_numpy(pixels).permute(2, 0, 1)[None].to(self.device)
        with torch.inference_mode():
            tokens = self.model(tensor).last_hidden_state[0, 1:]
        return torch.nn.functional.normalize(tokens, dim=1)

    def fit(self, references: list[Path], limit: int = 100) -> None:
        """Remember the patches of up to `limit` good images, evenly spread over those there are."""
        chosen = references[:: max(1, len(references) // limit)][:limit]
        self.memory = torch.cat([self._features(p) for p in chosen])

    def score(self, path: Path) -> float:
        """Mean distance of the most unusual 1 % of patches: a defect is small, so an average would hide it."""
        features = self._features(path)
        nearest = torch.cat([(chunk @ self.memory.T).max(dim=1).values for chunk in features.split(512)])
        distances = 1 - nearest
        return float(distances.topk(max(1, len(distances) // 100)).values.mean())
