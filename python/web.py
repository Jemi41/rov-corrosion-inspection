"""Small bridge between the web page and pipeline.py. No image processing here."""

import json

import numpy as np

import pipeline

STEPS = ("original", "colour", "median", "dehazed", "enhanced")


def rgba_bytes(rgb):
    """The browser's canvas needs a fourth channel for opacity (255 = solid)."""
    opaque = np.full(rgb.shape[:2] + (1,), 255, np.uint8)
    return np.dstack([rgb, opaque]).tobytes()


def process(pixels, width, height, mask, settings):
    """pixels and mask are RGBA bytes from a canvas; settings is a JSON string."""
    as_rgb = lambda data: np.frombuffer(data.to_py(), np.uint8).reshape(height, width, 4)[..., :3]
    # A marked mask is white (or any bright colour) on black.
    truth = None if mask is None else (as_rgb(mask).max(axis=2) > 127).astype(np.uint8) * 255

    result = pipeline.run(as_rgb(pixels).copy(), pipeline.Settings(**json.loads(settings)), truth)

    rows, cols = result["steps"]["original"].shape[:2]
    report = {
        "width": cols, "height": rows,
        **{side: {k: v for k, v in result[side].items() if k != "mask"}
           for side in ("before", "after")},
    }
    return [json.dumps(report),
            *(rgba_bytes(result["steps"][name]) for name in STEPS),
            result["before"]["mask"].tobytes(), result["after"]["mask"].tobytes()]
