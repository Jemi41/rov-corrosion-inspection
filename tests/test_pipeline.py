"""Run with:  python -m pytest"""

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import pipeline as p  # noqa: E402

RUST, STEEL, WEED = (150, 75, 35), (128, 135, 140), (60, 90, 40)


def flat(colour, rows=200, cols=300):
    return np.full((rows, cols, 3), colour, np.uint8)


def load(name):
    image = cv2.cvtColor(cv2.imread(str(ROOT / "samples" / f"{name}.png")), cv2.COLOR_BGR2RGB)
    return image, cv2.imread(str(ROOT / "samples" / f"{name}-mask.png"), cv2.IMREAD_GRAYSCALE)


def test_scaling_keeps_shape_and_never_enlarges():
    assert p.scale_down(flat(STEEL, 1000, 2000), 800).shape == (400, 800, 3)
    assert p.scale_down(flat(STEEL, 50, 60), 800).shape == (50, 60, 3)


def test_red_is_restored_only_when_it_is_missing():
    assert p.restore_red(flat((40, 140, 130)), 1.0)[..., 0].mean() > 40
    warm = flat((160, 100, 60))
    assert np.array_equal(p.restore_red(warm, 1.0), warm)


def test_gray_world_balances_a_mild_cast():
    means = p.gray_world(flat((90, 120, 130)), 2.5).reshape(-1, 3).mean(axis=0)
    assert np.ptp(means) <= 1


def test_median_removes_a_speck():
    image = flat(STEEL)
    image[100, 100] = 255
    assert np.array_equal(p.remove_noise(image, 3), flat(STEEL))


def test_clahe_leaves_colour_channels_alone():
    image, _ = load("sim-1-light-haze")
    lab = lambda x: cv2.cvtColor(x, cv2.COLOR_RGB2LAB).astype(int)
    change = np.abs(lab(p.enhance_contrast(image, p.Settings())) - lab(image))
    assert np.median(change[..., 1:]) <= 1


def test_segmentation_finds_rust_but_not_steel_or_weed():
    image = flat(STEEL)
    image[50:100, 50:120] = RUST
    image[120:180, 150:250] = WEED
    mask = p.segment_rust(image, p.Settings())
    assert mask[75, 85] == 255 and mask[150, 200] == 0 and mask[10, 10] == 0
    assert abs((mask > 0).sum() - 50 * 70) < 60


def test_region_measurements():
    image, mask = flat(STEEL), np.zeros((200, 300), np.uint8)
    mask[50:100, 50:120] = 255
    (region,) = p.measure_regions(image, mask)
    assert region["area_px"] == 3500
    assert (region["centre_x"], region["centre_y"]) == (84.5, 74.5)
    assert region["texture"] == 0                      # flat colour has no texture


def test_texture_is_higher_for_a_rough_surface():
    rough = np.random.default_rng(1).integers(0, 256, (50, 50), dtype=np.uint8)
    everywhere = np.ones((50, 50), bool)
    assert p.glcm_contrast(rough, everywhere) > 10


def test_mask_scores():
    found, truth = np.zeros((2, 10, 10), np.uint8)
    found[:, :5] = 255
    truth[:, :4] = 255
    score = p.compare_masks(found, truth)
    assert score["precision"] == pytest.approx(0.8)
    assert score["recall"] == 1 and score["iou"] == pytest.approx(0.8)
    assert p.compare_masks(found * 0, truth * 0)["iou"] is None


@pytest.mark.parametrize("name", ["sim-1-light-haze", "sim-2-heavy-haze"])
def test_enhancement_improves_detection_on_simulated_images(name):
    image, truth = load(name)
    result = p.run(image, truth=truth)
    assert result["after"]["score"]["iou"] > result["before"]["score"]["iou"] + 0.3


def test_few_false_alarms_when_there_is_no_corrosion():
    image, truth = load("sim-3-no-corrosion")
    assert p.run(image, truth=truth)["after"]["score"]["false_percent"] < 1


@pytest.mark.parametrize("image", [
    flat((0, 0, 0)), flat((255, 255, 255)), flat(STEEL, 1, 1), flat(RUST, 3, 900),
])
def test_unusual_images_do_not_crash(image):
    p.run(image)
