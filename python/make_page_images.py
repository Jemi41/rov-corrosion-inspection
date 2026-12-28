"""
Make the pictures that the home page uses, with the same pipeline as the tool.

    python python/make_page_images.py <large photo of noaa-3-nevada-mast> <output folder>

The large photo is only for the full-width picture at the top. All other
pictures use the 800 pixel test photos and the default settings.
"""

import sys
from pathlib import Path

import cv2
import numpy as np

import pipeline
from evaluate import partner, read_rgb, with_outline

REAL = Path(__file__).parent.parent / "samples" / "real"
WHITE = (255, 255, 255)


def save(path, image, quality=80):
    options = [cv2.IMWRITE_JPEG_QUALITY, quality, cv2.IMWRITE_JPEG_PROGRESSIVE, 1]
    cv2.imwrite(str(path), cv2.cvtColor(image, cv2.COLOR_RGB2BGR), options)


def main(large, out):
    out.mkdir(parents=True, exist_ok=True)

    # Top picture: twice as large, so the windows are twice as large too.
    big = pipeline.Settings(max_side=1600, haze_patch=31, median_size=5)
    steps = pipeline.run(read_rgb(large), big)["steps"]
    for name in ("original", "enhanced"):
        save(out / f"wreck-{name}.jpg", steps[name], 76)

    plate = read_rgb(REAL.parent / "sim-1-light-haze-clean.png")
    save(out / "rust-plate.jpg", cv2.resize(plate, (640, 416), interpolation=cv2.INTER_AREA), 85)

    # The wreck after every step, for the scrolling explanation.
    result = pipeline.run(read_rgb(REAL / "noaa-3-nevada-mast.jpg"))
    for name, image in result["steps"].items():
        save(out / f"step-{name}.jpg", image)
    save(out / "step-found.jpg", with_outline(result["steps"]["enhanced"], result["after"]["mask"]))

    # Scored images: what the system found, and the marked rust.
    simulated = [REAL.parent / "sim-1-light-haze.png", REAL.parent / "sim-2-heavy-haze.png"]
    for photo in simulated + sorted(REAL.glob("*.jpg")):
        mask = partner(photo, "mask")
        if not mask or "no-rust" in photo.stem:
            continue
        image = read_rgb(photo)
        result = pipeline.run(image)
        save(out / f"{photo.stem}-found.jpg", with_outline(result["steps"]["enhanced"], result["after"]["mask"]))
        truth = (read_rgb(mask).max(axis=2) > 127).astype(np.uint8) * 255
        lines, _ = cv2.findContours(truth, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        save(out / f"{photo.stem}-marked.jpg", cv2.drawContours(image.copy(), lines, -1, WHITE, 2))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
