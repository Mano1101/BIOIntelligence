"""Cut the module card pictures out of the design mockup and upscale them.

The pictures in the mockup are only about 122 x 86 pixels. Plain resampling
makes them mushy, so this runs them through EDSR x4 super-resolution
(OpenCV's dnn_superres) before the final fit, which recovers clean edges
without the halos a sharpening filter would add.

The EDSR model is not part of this project and is not shipped with it. It is
downloaded once at build time:

    mkdir -p srmodels && curl -L -o srmodels/EDSR_x4.pb \
      https://raw.githubusercontent.com/Saafke/EDSR_Tensorflow/master/models/EDSR_x4.pb

Without it this script falls back to a multi-step Lanczos upscale, which is
softer but needs no download.
"""
import os

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "biointel", "assets", "mockup_source.png")
OUT = os.path.join(HERE, "biointel", "assets", "thumbs")
MODEL = os.path.join(HERE, "srmodels", "EDSR_x4.pb")
W, H = 600, 416
INSET = 4                      # trim the card's rounded white border

BOXES = {
    "sequence":        (242, 326, 372, 420),
    "variants":        (388, 326, 519, 420),
    "chemistry":       (535, 326, 663, 420),
    "structure":       (699, 327, 827, 420),
    "structlab":       (845, 327, 976, 420),
    "dynamics":        (994, 327, 1124, 420),
    "transcriptomics": (245, 542, 373, 638),
    "assays":          (390, 542, 521, 637),
    "flow":            (538, 542, 668, 638),
    "imaging":         (699, 542, 827, 638),
    "omics":           (845, 542, 976, 638),
    "expression":      (994, 542, 1124, 638),
    "pathways":        (242, 761, 372, 855),
    "simulation":      (390, 761, 521, 855),
    "cellstim":        (538, 761, 668, 855),
    "discovery":       (700, 764, 914, 856),
    "design":          (932, 764, 1138, 856),
}


def make_upscaler():
    if os.path.isfile(MODEL):
        sr = cv2.dnn_superres.DnnSuperResImpl_create()
        sr.readModel(MODEL)
        sr.setModel("edsr", 4)
        return lambda t: sr.upsample(t)
    print("   EDSR model not found - falling back to Lanczos "
          "(see the note at the top of this file)")

    def steps(t):
        out = t
        while out.shape[1] < t.shape[1] * 4:
            h, w = out.shape[:2]
            out = cv2.resize(out, (min(w * 2, t.shape[1] * 4), min(h * 2, t.shape[0] * 4)),
                             interpolation=cv2.INTER_LANCZOS4)
        return out
    return steps


def fit(img, w, h):
    """Make the tile fill w x h.

    A tile close to the card's shape is scaled to cover and centre-cropped. A
    much wider tile - the two chart pictures - is scaled to fit instead, with
    the gap filled by a blurred, darkened copy of itself, because cropping a
    chart throws its axes away.
    """
    src_ar = img.shape[1] / img.shape[0]
    dst_ar = w / h
    if max(src_ar / dst_ar, dst_ar / src_ar) < 1.25:
        scale = max(w / img.shape[1], h / img.shape[0])
        out = cv2.resize(img, (max(w, round(img.shape[1] * scale)),
                               max(h, round(img.shape[0] * scale))),
                         interpolation=cv2.INTER_LANCZOS4)
        x = (out.shape[1] - w) // 2
        y = (out.shape[0] - h) // 2
        return out[y:y + h, x:x + w]

    bg = cv2.resize(img, (w, h), interpolation=cv2.INTER_LANCZOS4)
    bg = cv2.GaussianBlur(bg, (0, 0), max(w, h) / 22.0)
    bg = (bg.astype(np.float32) * 0.55).astype(np.uint8)
    scale = min(w / img.shape[1], h / img.shape[0])
    fw, fh = round(img.shape[1] * scale), round(img.shape[0] * scale)
    fg = cv2.resize(img, (fw, fh), interpolation=cv2.INTER_LANCZOS4)
    x, y = (w - fw) // 2, (h - fh) // 2
    bg[y:y + fh, x:x + fw] = fg
    return bg


def polish(img):
    """A little local contrast and colour, well short of looking processed."""
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(8, 8)).apply(l)
    img = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.07, 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)


def main():
    src = cv2.imread(SRC)
    if src is None:
        raise SystemExit(f"mockup not found: {SRC}")
    up = make_upscaler()
    os.makedirs(OUT, exist_ok=True)
    for slot, (x0, y0, x1, y1) in BOXES.items():
        tile = src[y0 + INSET:y1 - INSET, x0 + INSET:x1 - INSET]
        big = up(tile)
        big = polish(fit(big, W, H))
        cv2.imwrite(os.path.join(OUT, slot + ".png"), big)
        print("  ", slot, f"{tile.shape[1]}x{tile.shape[0]} -> {W}x{H}")
    print("card pictures written to", OUT)


if __name__ == "__main__":
    main()
