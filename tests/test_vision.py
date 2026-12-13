"""Scoring of visual inspection. The models themselves need a GPU and are not tested here."""

import math

from opslab.vision import score
from opslab.vision.dataset import categories
from opslab.vision.vlm import p_yes


def test_scores_that_separate_good_from_defective_miss_nothing():
    assert score.auroc([0.1, 0.2], [0.8, 0.9]) == 1
    assert score.miss_rate([0.1, 0.2], [0.8, 0.9], 0.01) == 0
    assert score.auroc([0.5, 0.5], [0.5, 0.5]) == 0.5


def test_allowing_more_good_parts_to_be_thrown_out_lets_fewer_defects_through():
    good = [i / 100 for i in range(100)]
    bad = [0.90, 0.93, 0.97, 0.995]
    assert score.miss_rate(good, bad, 0.01) > score.miss_rate(good, bad, 0.10)


def test_the_weight_of_yes_is_read_from_the_likeliest_words():
    top = [{"token": "Yes", "logprob": math.log(0.6)}, {"token": " no", "logprob": math.log(0.2)},
           {"token": "maybe", "logprob": math.log(0.2)}]  # fmt: skip
    assert abs(p_yes(top) - 0.75) < 1e-9
    assert p_yes([]) == 0.5


def test_categories_are_found_however_deeply_they_were_unpacked(tmp_path):
    for name in ["x/screw/train/good/1.png", "x/screw/test/good/2.png", "x/screw/test/missing/3.png"]:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).touch()
    (found,) = categories(tmp_path)
    assert found.name == "screw" and len(found.references) == 1
    assert sorted(s.defective for s in found.test) == [False, True]
