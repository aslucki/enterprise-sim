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

## Protocol and figures

- **Task:** for each test image, decide good or defective. "Defective" is the positive class.
- **Threshold:** both methods give a score (for the language model, P(yes)). The threshold is the score that at most
  5 % of held-out good training images exceed, set per category. The 100 training images the detector learns from
  (and the model's reference image) are not among them. No test image and no defect is used.
- **Figures:** accuracy, balanced accuracy (mean of recall and specificity), precision, recall, specificity, F1 and
  AUROC, each the mean over the six categories. AUROC needs no threshold.
- **Baseline:** calling every part good, since accuracy alone flatters it.
- The language model's own yes/no answer is reported beside its thresholded score.

The 5 % level was fixed before these figures were computed. The test images had been scored before, so prompts and
crops were not new to them; neither was changed.

## Results (2026-12-30)

All 2,399 test images, 878 defective. Crops are what a camera would be aimed at (`--crop`); `underbody_pipes` is left
whole.

Cropped:

| Method | Accuracy | Balanced acc. | Precision | Recall | Specificity | F1 | AUROC |
|---|--:|--:|--:|--:|--:|--:|--:|
| Every part good | 0.643 | 0.500 | - | 0.000 | 1.000 | 0.000 | 0.500 |
| DINOv2 detector | 0.786 | 0.735 | 0.682 | 0.565 | 0.905 | 0.569 | 0.881 |
| Qwen3-VL-8B, image alone | 0.739 | 0.682 | 0.714 | 0.408 | 0.956 | 0.455 | 0.740 |
| Qwen3-VL-8B, beside a good part | 0.736 | 0.698 | 0.609 | 0.447 | 0.950 | 0.401 | 0.823 |
| Qwen own yes/no, image alone | 0.410 | 0.531 | 0.363 | 0.997 | 0.064 | 0.507 | - |
| Qwen own yes/no, beside a good part | 0.376 | 0.512 | 0.361 | 1.000 | 0.024 | 0.504 | - |

Whole images:

| Method | Accuracy | Balanced acc. | Precision | Recall | Specificity | F1 | AUROC |
|---|--:|--:|--:|--:|--:|--:|--:|
| DINOv2 detector | 0.709 | 0.590 | 0.472 | 0.272 | 0.907 | 0.296 | 0.695 |
| Qwen3-VL-8B, image alone | 0.711 | 0.616 | 0.546 | 0.286 | 0.945 | 0.329 | 0.633 |
| Qwen3-VL-8B, beside a good part | 0.726 | 0.649 | 0.571 | 0.342 | 0.957 | 0.331 | 0.738 |
| Qwen own yes/no, image alone | 0.369 | 0.509 | 0.360 | 0.999 | 0.019 | 0.502 | - |
| Qwen own yes/no, beside a good part | 0.431 | 0.539 | 0.364 | 1.000 | 0.079 | 0.511 | - |

Accuracy by category, cropped:

| Category | Test images | Defective | Every part good | DINOv2 | Qwen alone | Qwen beside a good part |
|---|--:|--:|--:|--:|--:|--:|
| engine_wiring | 607 | 322 | 0.47 | 0.55 | 0.50 | 0.49 |
| pipe_clip | 337 | 142 | 0.58 | 0.66 | 0.62 | 0.55 |
| pipe_staple | 305 | 117 | 0.62 | 0.88 | 0.60 | 0.64 |
| tank_screw | 413 | 95 | 0.77 | 0.79 | 0.79 | 0.84 |
| underbody_pipes | 345 | 184 | 0.47 | 0.92 | 0.92 | 0.97 |
| underbody_screw | 392 | 18 | 0.95 | 0.91 | 1.00 | 0.93 |

- The detector is best on average accuracy, balanced accuracy, recall, F1 and AUROC.
- It still misses 43 % of defects. Only `underbody_pipes` and `pipe_staple` reach a recall above 0.75.
- `underbody_screw` has 18 defective images; calling everything good already scores 0.95 there.
- The model's own answer is "defect" for nearly every part, so it cannot be used as it is.
- The detector takes about 0.05 s an image, the model about 0.12 s, one image at a time.
- One prompt per category and one reference image; neither was tuned. The detector is a plain version at one image
  size.
