# Underwater Image Dehazing and Suspected Corrosion Segmentation for ROV Inspection

A website that clears up hazy underwater photos and highlights **suspected** corrosion for an inspector to check. Group project for BERR4723 Digital Image Processing.

**Website:** https://jemi41.github.io/rov-corrosion-inspection/

The Python and OpenCV code runs inside the visitor's browser with [Pyodide](https://pyodide.org), so there is no server and photos stay on the visitor's device.

## How it works

```mermaid
flowchart TD
    A[Underwater photo] --> B["Scale to 800 px or less<br>(geometric transformation)"]
    B --> C["Restore red, gray-world balance<br>(colour processing)"]
    C --> D["Median filter<br>(restoration)"]
    D --> E["Dehaze with the dark channel prior<br>(restoration)"]
    E --> F["CLAHE on lightness only<br>(enhancement)"]
    F --> G["HSV threshold, opening, closing<br>(segmentation)"]
    B -- same detector, for comparison --> G
    G --> H["Area, position, roundness, GLCM texture<br>(feature extraction)"]
    H --> I[Highlighted regions and measurements]
```

| Step | Why this method |
|---|---|
| Restore red | Water absorbs red first. Green survives, so it guides how much red to put back. |
| Gray-world balance | Removes the blue-green cast that is left. |
| Median filter | Removes specks and keeps edges sharper than a mean filter. |
| Dark channel dehazing | Estimates the haze in each area instead of treating the whole image alike. It runs after colour correction because it was designed for grey fog. |
| CLAHE on L (LAB) | Improves local contrast without changing the colours the detector needs. |
| HSV threshold | Separates hue from brightness, so one threshold works in light and shade. |
| Opening and closing | Removes isolated specks, then fills small holes. |
| Connected regions and GLCM | Gives each region an area, position, shape and texture value. |

## Files

| File | What it does |
|---|---|
| `python/pipeline.py` | **All the image processing.** Used by the website and the scripts. |
| `python/evaluate.py` | Runs a folder of images and saves pictures and a table for the report. |
| `python/make_test_images.py` | Draws the simulated test images. |
| `python/web.py` | Passes images between the page and `pipeline.py`. |
| `index.html`, `style.css`, `app.js`, `worker.js` | The web page. |
| `samples/` | Test images. |
| `tests/` | Automatic checks. |
| `vendor/pyodide/` | Python, NumPy and OpenCV for the browser. Not written by us. |

## Run it on your computer

You need Python 3.10 or newer.

```
pip install -r requirements.txt
python python/evaluate.py samples results
python -m pytest
```

For your own photos, put them in a folder and give that folder's name instead of `samples`. To measure accuracy, add a mask for each photo: `plate.jpg` needs `plate-mask.png`, white where there is corrosion and black elsewhere.

To open the website locally, run `python -m http.server` in this folder and go to http://localhost:8000. Opening `index.html` directly does not work, because browsers block Python from loading that way.

## Results on the simulated images

These are drawings with a known mask, made with the same haze model that the dehazing step assumes. They show that the code works. **They do not show how accurate it is on real photos.**

| Image | Version | Precision | Recall | IoU | Wrongly highlighted | PSNR | SSIM |
|---|---|---|---|---|---|---|---|
| sim-1-light-haze | original | n/a | 0.00 | 0.00 | 0.00% | 17.4 dB | 0.90 |
| sim-1-light-haze | enhanced | 0.97 | 0.93 | 0.90 | 0.26% | 18.6 dB | 0.69 |
| sim-2-heavy-haze | original | n/a | 0.00 | 0.00 | 0.00% | 13.9 dB | 0.87 |
| sim-2-heavy-haze | enhanced | 0.99 | 0.66 | 0.65 | 0.03% | 17.6 dB | 0.66 |
| sim-3-no-corrosion | original | n/a | n/a | n/a | 0.00% | 15.8 dB | 0.89 |
| sim-3-no-corrosion | enhanced | n/a | n/a | n/a | 0.00% | 17.6 dB | 0.65 |

The enhanced images are closer to the clean versions by PSNR but further by SSIM, because CLAHE makes noise and local contrast stronger than in the clean scene. Enhancement here helps detection. It is not an exact reconstruction.

## What we saw on real photos

There is no training: the detector uses fixed colour rules. The default thresholds were adjusted by looking at 11 pictures found online, nine of them real underwater photos. None has a trustworthy corrosion mask, so **these are observations, not accuracy figures**.

- It worked best on a rusty chain, a wreck's bow and a corroded pile next to blue or green water.
- Raising the minimum saturation from 80 to 110 removed many false areas on sand and concrete, but not all.
- Red-painted hulls are highlighted as if the paint were rust.
- Very dark or heavily overgrown objects can be missed.

`samples/real-pier-pile.jpg` is one of them. The others are not included because their licences are unclear.

## Limits

- It detects rust **colour**. Sponges, coral, sand and red paint can be highlighted by mistake.
- Black corrosion, and rust under paint or marine growth, will be missed.
- Areas are a percentage of the image, not real sizes.
- Colour correction can create false red patches.
- Browser and desktop results can differ slightly in the last digits.

## References

- C. O. Ancuti et al., "Color Balance and Fusion for Underwater Image Enhancement", *IEEE Trans. Image Processing*, 2018 (red compensation).
- K. He, J. Sun, X. Tang, "Single Image Haze Removal Using Dark Channel Prior", *CVPR*, 2009.
- K. He, J. Sun, X. Tang, "Guided Image Filtering", *ECCV*, 2010.
- K. Zuiderveld, "Contrast Limited Adaptive Histogram Equalization", *Graphics Gems IV*, 1994.

Test photo: "Trefor pier underwater shot" by Anthony Buckley, geograph.org.uk, [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/).

Bundled software: Pyodide (MPL-2.0), OpenCV (Apache-2.0), NumPy (BSD-3-Clause), Archivo font (OFL-1.1).
