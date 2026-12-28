"""
Underwater image enhancement and suspected-corrosion detection.
BERR4723 Digital Image Processing, group project.

The website (through Pyodide) and the command-line scripts both import THIS
file, so the results in the report and on the website come from the same code.

Processing order
    0. Scale the image down               geometric transformation
    1. Restore red, balance the colours   colour image processing
    2. Median filter                      restoration (noise removal)
    3. Dehaze (dark channel prior)        restoration
    4. CLAHE on lightness only            enhancement
    5. HSV threshold + morphology         segmentation
    6. Area, shape and texture            feature extraction

Notation follows the lecture slides: f is an input image, g is an output image,
T is a transformation, so every step is g = T[f]. Images are RGB, uint8, 0-255.
"""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Settings:
    """Every number that can be tuned, in one place."""

    max_side: int = 800           # longest side after scaling, in pixels

    red_strength: float = 1.0     # 0 = leave red alone, 1 = full compensation
    max_gain: float = 2.5         # limit on how much one channel may be amplified

    median_size: int = 3          # median filter window (odd number)
    haze_strength: float = 0.8    # 0 = no dehazing, 1 = remove all estimated haze
    haze_patch: int = 15          # window used to find the dark channel
    min_transmission: float = 0.25  # stops very hazy pixels from blowing up

    clahe_clip: float = 2.0       # higher = more local contrast, but more noise
    clahe_tiles: int = 8          # the image is split into tiles x tiles blocks

    hue_low: int = 170            # OpenCV hue runs 0-179. Red wraps around 0,
    hue_high: int = 20            # so the rust range is 170-179 and 0-20.
    sat_min: int = 110            # below this the pixel is too grey to be rust
    val_min: int = 35             # below this it is too dark to judge
    val_max: int = 225            # above this it is probably glare
    kernel_size: int = 5          # structuring element for the morphology
    min_area_percent: float = 0.05  # drop regions smaller than this % of the image


# ---------------------------------------------------------------------------
# Step 0: scaling
# ---------------------------------------------------------------------------
def scale_down(f, max_side):
    """Shrink large photos so every image is processed at a similar size.

    INTER_AREA averages the pixels it merges, which avoids the aliasing that
    nearest-neighbour or bilinear sampling causes when shrinking.
    """
    rows, cols = f.shape[:2]
    s = max_side / max(rows, cols)
    if s >= 1:
        return f.copy()  # never enlarge: that would only invent pixels
    size = (max(1, round(cols * s)), max(1, round(rows * s)))
    return cv2.resize(f, size, interpolation=cv2.INTER_AREA)


# ---------------------------------------------------------------------------
# Step 1: colour correction
# ---------------------------------------------------------------------------
def restore_red(f, strength):
    """Give back part of the red light that the water absorbed.

    Water absorbs red first, while green survives much better. So green is used
    as a guide to what red should have been (Ancuti et al., 2018):

        R' = R + a * (mean(G) - mean(R)) * (1 - R) * G        (values in 0-1)

    (1 - R) protects pixels that are already red, and G makes sure that black
    shadows do not turn red. If red is not weaker than green, nothing changes.
    """
    x = f.astype(np.float32) / 255
    r, g = x[..., 0], x[..., 1]
    missing = max(0.0, float(g.mean() - r.mean()))
    x[..., 0] = r + strength * missing * (1 - r) * g
    return to_uint8(x * 255)


def gray_world(f, max_gain):
    """Remove the overall blue-green cast.

    Gray-world assumption: averaged over a whole scene, the colours should come
    out grey. Each channel is multiplied by (overall mean / channel mean).
    The gain is limited because a huge gain would amplify noise into false red.
    """
    x = f.astype(np.float32)
    channel_means = x.reshape(-1, 3).mean(axis=0)
    gains = channel_means.mean() / np.maximum(channel_means, 1)
    return to_uint8(x * np.clip(gains, 1 / max_gain, max_gain))


def correct_colour(f, s):
    return gray_world(restore_red(f, s.red_strength), s.max_gain)


# ---------------------------------------------------------------------------
# Steps 2 and 3: restoration
# ---------------------------------------------------------------------------
def remove_noise(f, size):
    """Median filter: removes specks (sensor noise, floating particles) but keeps
    edges sharper than an averaging filter would."""
    return cv2.medianBlur(f, size)


def guided_filter(guide, p, radius=30, eps=1e-3):
    """Smooth p, but keep the edges that exist in the guide image (He et al.).

    In each window the output is a straight-line function of the guide:
    q = a * guide + b. Where the guide has an edge, so does q.
    """
    size = (2 * radius + 1, 2 * radius + 1)
    mean = lambda x: cv2.blur(x, size)
    mean_i, mean_p = mean(guide), mean(p)
    a = (mean(guide * p) - mean_i * mean_p) / (mean(guide * guide) - mean_i**2 + eps)
    b = mean_p - a * mean_i
    return mean(a) * guide + mean(b)


def dehaze(f, s):
    """Remove haze with the dark channel prior (He, Sun and Tang, 2009).

    Haze model:   I = J * t + A * (1 - t)
        I = the hazy image we have      J = the clear image we want
        A = colour of the haze          t = transmission (1 = clear, 0 = all haze)

    In a clear image almost every small patch has at least one very dark value.
    Haze lifts those dark values, so their brightness tells us how much haze
    there is. This step runs AFTER colour correction because the method was made
    for grey fog, not for blue-green water.
    """
    image = f.astype(np.float32) / 255
    window = np.ones((s.haze_patch, s.haze_patch), np.uint8)

    # Dark channel: smallest of R, G, B, then the smallest value in the window.
    dark = cv2.erode(image.min(axis=2), window)

    # A: average colour of the haziest 0.1% of pixels (at least 10 pixels).
    count = min(dark.size, max(10, dark.size // 1000))
    haziest = np.argpartition(dark.ravel(), -count)[-count:]
    haze_colour = np.maximum(image.reshape(-1, 3)[haziest].mean(axis=0), 0.1)

    # t: the darker the dark channel, the clearer the patch.
    t = 1 - s.haze_strength * cv2.erode((image / haze_colour).min(axis=2), window)

    # The window makes t blocky, so smooth it while following the real edges.
    grey = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
    t = np.clip(guided_filter(grey, t.astype(np.float32)), s.min_transmission, 1)

    # Rearrange the haze model to get J.
    clear = (image - haze_colour) / t[..., None] + haze_colour
    return to_uint8(clear * 255)


# ---------------------------------------------------------------------------
# Step 4: enhancement
# ---------------------------------------------------------------------------
def enhance_contrast(f, s):
    """CLAHE: histogram equalisation done block by block, with a clip limit.

    Only L (lightness) is changed. Equalising R, G and B separately would shift
    the colours, and the rust detection depends on colour.
    """
    lightness, a, b = cv2.split(cv2.cvtColor(f, cv2.COLOR_RGB2LAB))
    clahe = cv2.createCLAHE(s.clahe_clip, (s.clahe_tiles, s.clahe_tiles))
    return cv2.cvtColor(cv2.merge([clahe.apply(lightness), a, b]), cv2.COLOR_LAB2RGB)


# ---------------------------------------------------------------------------
# Step 5: segmentation
# ---------------------------------------------------------------------------
def segment_rust(f, s):
    """Return a binary mask: 255 = suspected corrosion, 0 = everything else.

    HSV is used because hue describes the colour separately from how bright it
    is, so one threshold works in both lit and shaded areas.
    """
    h, sat, val = cv2.split(cv2.cvtColor(f, cv2.COLOR_RGB2HSV))
    if s.hue_low > s.hue_high:                       # range wraps around red
        hue_ok = (h >= s.hue_low) | (h <= s.hue_high)
    else:
        hue_ok = (h >= s.hue_low) & (h <= s.hue_high)
    rust = hue_ok & (sat >= s.sat_min) & (val >= s.val_min) & (val <= s.val_max)
    mask = rust.astype(np.uint8) * 255

    # Opening removes isolated specks, then closing fills small holes.
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (s.kernel_size,) * 2)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    # Remove connected regions that are too small to matter.
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = stats[:, cv2.CC_STAT_AREA] >= mask.size * s.min_area_percent / 100
    keep[0] = False                                  # label 0 is the background
    return keep[labels].astype(np.uint8) * 255


# ---------------------------------------------------------------------------
# Step 6: feature extraction
# ---------------------------------------------------------------------------
def glcm_contrast(grey, inside, levels=16):
    """Texture from a grey-level co-occurrence matrix (GLCM).

    Counts how often grey level i sits next to grey level j, then computes
    contrast = sum of P(i, j) * (i - j)^2. Smooth paint gives a value near 0;
    rough, pitted surfaces give a larger one. Only pixel pairs that lie fully
    inside the region are counted, so the background does not affect it.
    """
    q = (grey.astype(np.int32) * levels) // 256
    total = pairs = 0
    for a, b, ma, mb in (
        (q[:, :-1], q[:, 1:], inside[:, :-1], inside[:, 1:]),   # left-right
        (q[:-1, :], q[1:, :], inside[:-1, :], inside[1:, :]),   # up-down
    ):
        both = ma & mb
        P = np.bincount(a[both] * levels + b[both], minlength=levels**2)
        i, j = np.divmod(np.arange(levels**2), levels)
        total += float((P * (i - j) ** 2).sum())
        pairs += int(P.sum())
    return total / pairs if pairs else 0.0


def measure_regions(f, mask):
    """Measure every suspected region, largest first."""
    grey = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
    count, labels, stats, centres = cv2.connectedComponentsWithStats(mask, connectivity=8)
    regions = []
    for n in range(1, count):
        x, y, w, h, area = (int(v) for v in stats[n])
        inside = labels[y:y + h, x:x + w] == n
        outline, _ = cv2.findContours(
            inside.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        perimeter = cv2.arcLength(max(outline, key=len), True)
        regions.append({
            "x": x, "y": y, "width": w, "height": h,
            "centre_x": round(float(centres[n][0]), 1),
            "centre_y": round(float(centres[n][1]), 1),
            "area_px": area,
            "area_percent": 100 * area / mask.size,
            # 1 = perfect circle, close to 0 = long or ragged outline
            "circularity": min(1.0, 4 * np.pi * area / perimeter**2) if perimeter else 1.0,
            "texture": glcm_contrast(grey[y:y + h, x:x + w], inside),
        })
    return sorted(regions, key=lambda r: -r["area_px"])


# ---------------------------------------------------------------------------
# Measurements used to compare "before" with "after"
# ---------------------------------------------------------------------------
def image_quality(f):
    """Simple measurements that need no reference image."""
    grey = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
    p = np.bincount(grey.ravel(), minlength=256) / grey.size
    p = p[p > 0]
    r, g, b = f.reshape(-1, 3).mean(axis=0)
    return {
        "contrast": float(grey.std()),                  # spread of grey levels
        "entropy": float(-(p * np.log2(p)).sum()),      # information, max 8 bits
        "mean_red": float(r), "mean_green": float(g), "mean_blue": float(b),
    }


def compare_masks(found, truth):
    """Compare a detected mask with one marked by a person.

    precision = how much of what we highlighted really is corrosion
    recall    = how much of the real corrosion we highlighted
    iou       = overlap / union (1 = perfect match, 0 = no overlap)
    A ratio with nothing to divide by is None ("not applicable"), not 0.
    """
    found, truth = found > 127, truth > 127
    tp = int((found & truth).sum())
    fp = int((found & ~truth).sum())
    fn = int((~found & truth).sum())
    ratio = lambda top, bottom: top / bottom if bottom else None
    return {
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "iou": ratio(tp, tp + fp + fn),
        "false_percent": 100 * fp / found.size,   # wrongly highlighted area
    }


def to_uint8(x):
    """Round and limit to 0-255 so that values cannot wrap around."""
    return np.clip(np.rint(x), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# The whole pipeline
# ---------------------------------------------------------------------------
def run(f, settings=None, truth=None):
    """Run every step on an RGB uint8 image.

    truth (optional) is a mask marked by a person, white where there is corrosion.
    The SAME detector with the SAME thresholds runs on the original and on the
    enhanced image, so any difference is caused by the enhancement alone.
    """
    s = settings or Settings()

    original = scale_down(f, s.max_side)
    colour = correct_colour(original, s)
    clean = remove_noise(colour, s.median_size)
    clear = dehaze(clean, s)
    enhanced = enhance_contrast(clear, s)

    result = {"steps": {
        "original": original, "colour": colour, "median": clean,
        "dehazed": clear, "enhanced": enhanced,
    }}
    if truth is not None:
        rows, cols = original.shape[:2]
        # Nearest neighbour keeps the mask strictly black and white.
        truth = cv2.resize(truth, (cols, rows), interpolation=cv2.INTER_NEAREST)

    for name, image in (("before", original), ("after", enhanced)):
        mask = segment_rust(image, s)
        result[name] = {
            "mask": mask,
            "regions": measure_regions(image, mask),
            "area_percent": 100 * float((mask > 0).mean()),
            "quality": image_quality(image),
            "score": compare_masks(mask, truth) if truth is not None else None,
        }
    return result
