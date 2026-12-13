# Visual inspection experiment

Can a model running on modest company hardware tell a good part from a defective one, and how often does it let a
defect through? The harness is here; no results yet.

## Data

[AutoVI](https://zenodo.org/records/10459003): photographs of parts on Renault assembly lines, licensed
CC BY-NC-SA 4.0 (non-commercial), so neither the images nor models trained on them go into this repository.
Download the six category archives in a browser and unpack them under `data/vision/autovi/` (ignored by git). Any
dataset with `<category>/train/good` and `<category>/test/<good or a kind of defect>` works.

## Methods

- `anomaly`: DINOv2 patch features compared with those of good parts only. No training, no words. The bar a
  language model has to clear.
- `vlm`: a vision-language model is asked for a yes or no, either on the image alone or beside a good part
  (`--reference`). What it is told to check per category is in `src/opslab/vision/tasks.yaml`, written before
  any scoring.

```sh
uv sync --group vision
uv run opslab inspect anomaly
docker compose -f infra/vlm/compose.yaml up --detach     # Qwen3-VL-8B on the GPU, port 8090
uv run opslab inspect vlm                                # add --reference for the second way
docker compose -f infra/vlm/compose.yaml down
```

## Figures

Per category and averaged: AUROC (0.5 is guessing), the share of defects missed when 1 %, 5 % or 10 % of good parts
may be thrown out, the model's own yes/no errors, and seconds per image. The missed shares use thresholds set on
the test images themselves, which flatters every method alike. Seconds are one image at a time, not the server's
throughput with many at once.
