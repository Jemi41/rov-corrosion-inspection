"""
Run the pipeline on a folder of images and save results for the report.

    python python/evaluate.py samples results

For every photo it saves a before-and-after picture. It also writes results.csv.

File names:
    plate.jpg            the underwater photo
    plate-mask.png       optional: corrosion marked by a person, white on black
    plate-clean.png      optional: the same scene without water (simulations only)
"""

import csv
import sys
from pathlib import Path

import cv2
import numpy as np

import pipeline

YELLOW = (255, 210, 31)


def read_rgb(path):
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise SystemExit(f"Could not open {path}")
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)    # OpenCV loads files as BGR


def partner(photo, ending):
    """Find plate-mask.png for plate.jpg, whatever the file extension is."""
    for ext in (".png", ".bmp", ".jpg", ".jpeg"):
        path = photo.with_name(f"{photo.stem}-{ending}{ext}")
        if path.exists():
            return path
    return None


def psnr(f, g):
    """Peak signal-to-noise ratio in dB. Higher means closer to the reference."""
    mse = np.mean((f.astype(np.float64) - g) ** 2)
    return float("inf") if mse == 0 else 10 * np.log10(255**2 / mse)


def ssim(f, g):
    """Structural similarity on grey images. 1 means identical."""
    f, g = (cv2.cvtColor(x, cv2.COLOR_RGB2GRAY).astype(np.float64) for x in (f, g))
    blur = lambda x: cv2.GaussianBlur(x, (11, 11), 1.5)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mf, mg = blur(f), blur(g)
    vf, vg, cov = blur(f * f) - mf**2, blur(g * g) - mg**2, blur(f * g) - mf * mg
    return float((((2 * mf * mg + c1) * (2 * cov + c2)) /
                  ((mf**2 + mg**2 + c1) * (vf + vg + c2))).mean())


def with_outline(image, mask):
    lines, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return cv2.drawContours(image.copy(), lines, -1, YELLOW, 2)


def main(folder, out):
    out.mkdir(parents=True, exist_ok=True)
    photos = sorted(p for p in folder.iterdir()
                    if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp")
                    and not p.stem.endswith(("-mask", "-clean")))
    if not photos:
        raise SystemExit(f"No images found in {folder}")

    table = []
    for photo in photos:
        mask_file, clean_file = partner(photo, "mask"), partner(photo, "clean")
        truth = None
        if mask_file:
            truth = (read_rgb(mask_file).max(axis=2) > 127).astype(np.uint8) * 255
        result = pipeline.run(read_rgb(photo), truth=truth)
        steps = result["steps"]

        panels = []
        for side, step in (("before", "original"), ("after", "enhanced")):
            r = result[side]
            row = {"image": photo.stem, "version": step,
                   "corrosion_percent": r["area_percent"], "regions": len(r["regions"]),
                   **(r["score"] or {}), **r["quality"]}
            if clean_file:
                clean = pipeline.scale_down(read_rgb(clean_file), pipeline.Settings.max_side)
                row |= {"psnr_db": psnr(steps[step], clean), "ssim": ssim(steps[step], clean)}
            table.append(row)
            panels += [steps[step], with_outline(steps[step], r["mask"])]

        # Top row: original and its detection. Bottom row: enhanced and its detection.
        picture = np.vstack([np.hstack(panels[:2]), np.hstack(panels[2:])])
        cv2.imwrite(str(out / f"{photo.stem}-result.png"), cv2.cvtColor(picture, cv2.COLOR_RGB2BGR))

        iou = [result[side]["score"]["iou"] if truth is not None else None for side in ("before", "after")]
        text = lambda v: "n/a" if v is None else f"{v:.2f}"
        print(f"{photo.stem}: suspected corrosion {result['before']['area_percent']:.2f}% -> "
              f"{result['after']['area_percent']:.2f}%, IoU {text(iou[0])} -> {text(iou[1])}")

    columns = list(dict.fromkeys(key for row in table for key in row))
    with open(out / "results.csv", "w", newline="") as file:
        writer = csv.DictWriter(file, columns)
        writer.writeheader()
        writer.writerows({k: round(v, 4) if isinstance(v, float) else v for k, v in row.items()}
                         for row in table)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
