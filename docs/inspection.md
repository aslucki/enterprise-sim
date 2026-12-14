# Visual inspection experiment

Can a model running on modest company hardware tell a good part from a defective one, and how often does it let a
defect through? First reference results are below.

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

`--crop` first cuts each image to where a camera would be aimed (`src/opslab/vision/crops.yaml`, chosen on good
images) and enlarges it.

## Figures

Per category and averaged: AUROC (0.5 is guessing), the share of defects missed when 1 %, 5 % or 10 % of good parts
may be thrown out, the model's own yes/no errors, and seconds per image. The missed shares use thresholds set on
the test images themselves, which flatters every method alike. Seconds are one image at a time, not the server's
throughput with many at once.

## First results (2026-12-14)

All 2,399 test images, 878 of them defective. AUROC; 0.5 is guessing.

| Category | DINOv2 detector | Qwen3-VL-8B, image alone | Qwen3-VL-8B, beside a good part |
|---|---|---|---|
| engine_wiring | 0.70 | 0.51 | 0.53 |
| pipe_clip | 0.57 | 0.52 | 0.55 |
| pipe_staple | 0.62 | 0.31 | 0.71 |
| tank_screw | 0.55 | 0.51 | 0.67 |
| underbody_pipes | 0.99 | 0.98 | 1.00 |
| underbody_screw | 0.75 | 0.96 | 0.98 |
| average | 0.70 | 0.63 | 0.74 |
| defects missed, 5 % of good parts rejected | 75 % | 68 % | 66 % |

- Only the two underbody categories are anywhere near usable, and `underbody_screw` has just 18 defective images.
- Qwen's own yes/no is useless here: it says "defect" for 98 % of good parts alone and 92 % beside a good part.
  Only its P(yes), with a threshold set afterwards, tells anything.
- One fixed prompt per category and one reference image; neither was tuned. The detector is a plain version at one
  image size.

## Cropped (2026-12-14)

The same images cut to the inspected area and enlarged (`--crop`); `underbody_pipes` is left whole. AUROC, with the
uncropped figure in brackets.

| Category | DINOv2 detector | Qwen3-VL-8B, image alone | Qwen3-VL-8B, beside a good part |
|---|---|---|---|
| engine_wiring | 0.75 (0.70) | 0.60 (0.51) | 0.67 (0.53) |
| pipe_clip | 0.79 (0.57) | 0.69 (0.52) | 0.50 (0.55) |
| pipe_staple | 0.96 (0.62) | 0.43 (0.31) | 0.87 (0.71) |
| tank_screw | 0.86 (0.55) | 0.74 (0.51) | 0.90 (0.67) |
| underbody_pipes | 0.99 (0.99) | 0.98 (0.98) | 1.00 (1.00) |
| underbody_screw | 0.94 (0.75) | 1.00 (0.96) | 1.00 (0.98) |
| average | 0.88 (0.70) | 0.74 (0.63) | 0.82 (0.74) |
| defects missed, 5 % of good parts rejected | 57 % (75 %) | 59 % (68 %) | 48 % (66 %) |

- The detector now ranks best on average, at about 0.05 s an image against Qwen's 0.12 s.
- Ranking well is not yet catching defects: with 5 % of good parts thrown out, about half of the defects still pass.
- Qwen still answers "defect" for nearly every good part (94 % alone, 98 % beside a good part).
- Crops were chosen on good images and are kept as first set.

## What makes a category easy or hard

- `underbody_pipes`: the defect adds something, a dark pipe across a bright yellow platform.
- `underbody_screw`: the same framing every time on a flat, dull background; a bright dot is there or not. Only 18
  defective images, so its figures are rough.
- Size of the defect alone does not explain it: the missing screw marks about the same share of the picture on the
  tank as on the underbody, but the tank scene is busy and overexposed.
- Not tested: the detector matches each patch against patches from anywhere in the good images, so a missing part can
  pass when what it leaves behind looks like something seen elsewhere.

All variants are scored on the same test images, so that they stay comparable. Choosing among variants by these
figures makes the best of them look somewhat better than it would on new images.
