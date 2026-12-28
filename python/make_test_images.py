"""
Make the SIMULATED test images in samples/.

Real underwater photos do not come with a clean version or an exact corrosion
mask. Here we draw a steel plate, so we know both, then put it "under water"
with the haze model  I = J*t + A*(1 - t),  using a different t for each colour
because water absorbs red fastest.

These are drawings, not photographs. They test whether the code works, not how
well it will do in the sea.

    python python/make_test_images.py
"""

from pathlib import Path

import cv2
import numpy as np

ROWS, COLS = 520, 800
OUT = Path(__file__).resolve().parent.parent / "samples"


def cloud(rng, smallest=4, largest=256):
    """Natural-looking random pattern, 0-1: noise added up at several sizes."""
    total = np.zeros((ROWS, COLS), np.float32)
    size = largest
    while size >= smallest:
        small = rng.random((ROWS // size + 2, COLS // size + 2)).astype(np.float32)
        total += size * cv2.resize(small, (COLS, ROWS), interpolation=cv2.INTER_CUBIC)
        size //= 2
    return cv2.normalize(total, None, 0, 1, cv2.NORM_MINMAX)


def blend(image, colour, amount):
    return image * (1 - amount[..., None]) + np.asarray(colour, np.float32) * amount[..., None]


def steel_plate(rng, rust_amount):
    """Return a clean plate (RGB, 0-1) and its exact corrosion mask."""
    plate = np.ones((ROWS, COLS, 3), np.float32) * (0.50, 0.53, 0.55)
    plate *= (0.82 + 0.3 * cloud(rng))[..., None]

    # Two welded seams, with a row of bolts beside each.
    for x in (COLS // 3, 2 * COLS // 3 + 30):
        plate[:, x - 5:x + 5] *= 0.72
        plate[:, x - 2:x + 1] *= 1.25
        for y in range(40, ROWS, 88):
            cv2.circle(plate, (x + 26, y + 2), 9, (0.2, 0.22, 0.24), -1, cv2.LINE_AA)
            cv2.circle(plate, (x + 25, y), 8, (0.55, 0.57, 0.58), -1, cv2.LINE_AA)

    # Green-brown marine growth: a distractor the detector should ignore.
    growth = np.clip((cloud(rng, 4, 128) - 0.66) * 9, 0, 1)
    plate = blend(plate, (0.27, 0.34, 0.16), growth * 0.85)

    mask = np.zeros((ROWS, COLS), np.uint8)
    if rust_amount:
        pattern = cloud(rng, 4, 128)
        edge = np.quantile(pattern, 1 - rust_amount)
        rust = np.clip((pattern - edge) * 14, 0, 1)
        shade = cloud(rng, 2, 16)[..., None]
        colour = np.float32([0.36, 0.15, 0.07]) * (1 - shade) + np.float32([0.72, 0.36, 0.15]) * shade
        plate = plate * (1 - rust[..., None]) + colour * rust[..., None]
        mask[rust > 0.5] = 255
    return np.clip(plate, 0, 1), mask


def put_under_water(rng, clean, haze, noise=0.012):
    """haze is roughly the optical distance: 0.5 = clear water, 1.5 = murky."""
    distance = haze * (0.75 + 0.5 * np.linspace(0, 1, COLS, dtype=np.float32))[None, :, None]
    distance = distance * (0.9 + 0.2 * cloud(rng, 64, 256))[..., None]
    absorb = np.float32([1.35, 0.55, 0.45])            # red is lost fastest
    water = np.float32([0.05, 0.42, 0.47])             # colour of the water, A
    t = np.exp(-absorb * distance)
    hazy = clean * t + water * (1 - t)
    hazy = hazy + rng.normal(0, noise, hazy.shape).astype(np.float32)
    for _ in range(140):                               # floating particles
        centre = (int(rng.integers(COLS)), int(rng.integers(ROWS)))
        cv2.circle(hazy, centre, 1, (0.55, 0.75, 0.75), -1)
    return np.clip(hazy, 0, 1)


def save(name, image):
    if image.ndim == 3:
        image = cv2.cvtColor((image * 255).round().astype(np.uint8), cv2.COLOR_RGB2BGR)
    cv2.imwrite(str(OUT / name), image)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, seed, rust, haze in (
        ("sim-1-light-haze", 11, 0.12, 0.6),
        ("sim-2-heavy-haze", 23, 0.10, 1.2),
        ("sim-3-no-corrosion", 37, 0.0, 0.9),
    ):
        rng = np.random.default_rng(seed)
        clean, mask = steel_plate(rng, rust)
        save(f"{name}.png", put_under_water(rng, clean, haze))
        save(f"{name}-clean.png", clean)
        save(f"{name}-mask.png", mask)
        print("wrote", name)
