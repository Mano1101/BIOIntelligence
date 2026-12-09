"""Render the module card artwork.

These are generated images, not photographs: everything here is drawn with
numpy and PIL. The aim is a rendered look - gradient light, glow, depth of
field, bokeh - rather than a flat plot, so the catalogue reads as a product
page. Run this to regenerate assets/thumbs/*.png.

To use a photograph of your own instead, drop it in assets/thumbs/custom/
(see the README.txt in that folder); nothing here is overwritten.
"""
from __future__ import annotations

import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "biointel", "assets", "thumbs")
os.makedirs(OUT, exist_ok=True)

W, H = 600, 416          # final size: crisp on a high-DPI screen
SS = 2                   # supersampling factor
CW, CH = W * SS, H * SS


# --------------------------------------------------------------- helpers
def canvas(top="#10385c", bottom="#050f1d", glow=None):
    """Vertical gradient background with an optional soft light source."""
    t = np.array([int(top[i:i + 2], 16) for i in (1, 3, 5)], float)
    b = np.array([int(bottom[i:i + 2], 16) for i in (1, 3, 5)], float)
    ramp = np.linspace(0, 1, CH)[:, None] ** 1.3
    img = (t[None, None, :] * (1 - ramp[..., None]) + b[None, None, :] * ramp[..., None])
    img = np.repeat(img, CW, axis=1)
    if glow:
        gx, gy, gr, gcol, gstr = glow
        yy, xx = np.mgrid[0:CH, 0:CW]
        d = np.hypot(xx - gx * CW, yy - gy * CH) / (gr * CW)
        falloff = np.exp(-d ** 2 * 2.2)[..., None]
        c = np.array([int(gcol[i:i + 2], 16) for i in (1, 3, 5)], float)
        img = img + falloff * c[None, None, :] * gstr
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")


def layer():
    return Image.new("RGBA", (CW, CH), (0, 0, 0, 0))


def glow_merge(base, art, radius=22, strength=1.25, passes=2):
    """Screen-blend a blurred copy of `art` under itself: cheap but convincing bloom."""
    out = base.convert("RGB")
    acc = np.asarray(out, float)
    for i in range(passes):
        blur = art.filter(ImageFilter.GaussianBlur(radius * (i + 1)))
        a = np.asarray(blur, float)
        rgb, alpha = a[..., :3], (a[..., 3:4] / 255.0)
        acc = 255.0 - (255.0 - acc) * (255.0 - rgb * alpha * strength) / 255.0
    out = Image.fromarray(np.clip(acc, 0, 255).astype(np.uint8), "RGB")
    out.paste(art, (0, 0), art)
    return out


def depth(base, art, blur=14, alpha=0.55, offset=(0, 0)):
    """Paste a blurred, dimmed copy behind the sharp art, for a sense of depth."""
    b = art.filter(ImageFilter.GaussianBlur(blur))
    b.putalpha(b.getchannel("A").point(lambda v: int(v * alpha)))
    base.paste(b, offset, b)
    return base


def bokeh(img, n=26, seed=0, colour=(150, 215, 255)):
    rng = np.random.default_rng(seed)
    lay = layer()
    d = ImageDraw.Draw(lay)
    for _ in range(n):
        x, y = rng.uniform(0, CW), rng.uniform(0, CH)
        r = rng.uniform(3, 15) * SS
        a = int(rng.uniform(16, 60))
        d.ellipse([x - r, y - r, x + r, y + r], fill=colour + (a,))
    lay = lay.filter(ImageFilter.GaussianBlur(5 * SS))
    img.paste(lay, (0, 0), lay)
    return img


def vignette(img, strength=0.55):
    yy, xx = np.mgrid[0:CH, 0:CW]
    d = np.hypot((xx - CW / 2) / (CW / 2), (yy - CH / 2) / (CH / 2))
    mask = np.clip(1 - strength * np.clip(d - 0.55, 0, None) ** 1.6 * 2.2, 0, 1)
    a = np.asarray(img, float) * mask[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")


def grain(img, amount=3.0, seed=1):
    rng = np.random.default_rng(seed)
    a = np.asarray(img, float) + rng.normal(0, amount, (CH, CW, 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")


def finish(img, name, seed=0):
    img = vignette(img)
    img = grain(img, seed=seed)
    img = img.resize((W, H), Image.LANCZOS)
    img.save(os.path.join(OUT, name + ".png"))
    print("  ", name)


def rgba(hexs, a=255):
    return tuple(int(hexs[i:i + 2], 16) for i in (1, 3, 5)) + (a,)


def tube(d, pts, colour, width, core="#ffffff", core_frac=0.34):
    """A stroked path with a brighter core, so it reads as a lit 3D tube."""
    d.line(pts, fill=rgba(colour), width=int(width), joint="curve")
    d.line(pts, fill=rgba(core, 150), width=max(1, int(width * core_frac)), joint="curve")


# --------------------------------------------------------------- subjects
def art_sequence():
    """Lit double helix with base-pair rungs receding into depth."""
    base = canvas("#123a63", "#040c18", glow=(0.30, 0.30, 0.55, "#1e7fb8", 0.55))
    art = layer(); d = ImageDraw.Draw(art)
    t = np.linspace(0, 4.4 * math.pi, 900)
    x = np.linspace(-0.08 * CW, 1.08 * CW, 900)
    amp = 0.30 * CH
    y1, y2 = CH / 2 + amp * np.sin(t), CH / 2 - amp * np.sin(t)
    dep = (np.sin(t) + 1) / 2                      # 1 = near, 0 = far
    for i in range(0, 900, 11):
        a = int(40 + 150 * dep[i])
        d.line([x[i], y1[i], x[i], y2[i]], fill=(120, 200, 255, a), width=int(2.2 * SS))
    for i in range(0, 890, 6):
        w1 = (3.0 + 5.0 * dep[i]) * SS
        w2 = (3.0 + 5.0 * (1 - dep[i])) * SS
        d.line(list(zip(x[i:i + 7], y2[i:i + 7])), fill=rgba("#7b5cff", 230), width=int(w2))
        d.line(list(zip(x[i:i + 7], y1[i:i + 7])), fill=rgba("#34c6f4", 245), width=int(w1))
    img = glow_merge(base, art, radius=16, strength=1.0)
    return bokeh(img, 20, 2)


def art_variants():
    """Protein bar with coloured domains and a lit variant marker."""
    base = canvas("#0f3357", "#050e1b", glow=(0.52, 0.62, 0.5, "#1668a0", 0.5))
    back = layer(); d = ImageDraw.Draw(back)
    y0, y1 = CH * 0.47, CH * 0.57
    d.rounded_rectangle([CW * 0.06, y0, CW * 0.94, y1], radius=int(14 * SS),
                        fill=rgba("#28506f"))
    for x0, x1, col in ((0.10, 0.31, "#2fb7f0"), (0.37, 0.67, "#2bd6a4"),
                        (0.73, 0.91, "#f6c445")):
        d.rounded_rectangle([CW * x0, CH * 0.41, CW * x1, CH * 0.63],
                            radius=int(16 * SS), fill=rgba(col))
        d.rounded_rectangle([CW * x0 + 6 * SS, CH * 0.425, CW * x1 - 6 * SS, CH * 0.49],
                            radius=int(10 * SS), fill=(255, 255, 255, 54))
    mx = CW * 0.52
    d.line([mx, CH * 0.63, mx, CH * 0.80], fill=rgba("#ff5f7e"), width=int(4 * SS))
    d.polygon([(mx - 16 * SS, CH * 0.80), (mx + 16 * SS, CH * 0.80), (mx, CH * 0.92)],
              fill=rgba("#ff5f7e"))
    d.ellipse([mx - 9 * SS, CH * 0.60, mx + 9 * SS, CH * 0.66], fill=rgba("#ffd0d9"))
    img = glow_merge(base, back, radius=18, strength=0.85)
    return bokeh(img, 16, 5)


def art_chemistry():
    """Ball-and-stick molecule with specular highlights."""
    base = canvas("#123655", "#04101c", glow=(0.62, 0.34, 0.5, "#1c6f9e", 0.5))
    art = layer(); d = ImageDraw.Draw(art)
    cx, cy, r = CW * 0.36, CH * 0.52, CH * 0.27
    ring = [(cx + r * math.cos(math.radians(a + 30)), cy + r * math.sin(math.radians(a + 30)))
            for a in range(0, 360, 60)]
    for i in range(6):
        tube(d, [ring[i], ring[(i + 1) % 6]], "#9fb6c9", 7 * SS)
    # substituents leave from the two right-hand vertices, straight outward
    out_up, out_dn = ring[5], ring[0]          # upper-right and lower-right
    sub_up = (out_up[0] + CW * 0.19, out_up[1] - CH * 0.16)
    sub_dn = (out_dn[0] + CW * 0.19, out_dn[1] + CH * 0.16)
    tube(d, [out_up, sub_up], "#9fb6c9", 7 * SS)
    tube(d, [out_dn, sub_dn], "#9fb6c9", 7 * SS)
    atoms = [(p[0], p[1], 15 * SS, "#8fa8bd") for p in ring]
    atoms += [(sub_up[0], sub_up[1], 24 * SS, "#ff5f6d"),
              (sub_dn[0], sub_dn[1], 24 * SS, "#2fb7f0")]
    for ax, ay, ar, col in atoms:
        if ar <= 0:
            continue
        d.ellipse([ax - ar, ay - ar, ax + ar, ay + ar], fill=rgba(col))
        d.ellipse([ax - ar * 0.45 - ar * 0.22, ay - ar * 0.45 - ar * 0.22,
                   ax - ar * 0.45 + ar * 0.30, ay - ar * 0.45 + ar * 0.30],
                  fill=(255, 255, 255, 170))
    img = glow_merge(base, art, radius=14, strength=0.7)
    return bokeh(img, 18, 7)


def art_structure():
    """Ribbon helices, the near ones brighter and sharper."""
    base = canvas("#0e3a5e", "#050f1c", glow=(0.5, 0.45, 0.6, "#1b7ab0", 0.55))
    far, near = layer(), layer()
    df, dn = ImageDraw.Draw(far), ImageDraw.Draw(near)
    cols = ["#2fb7f0", "#2bd6a4", "#9b7bff", "#f6c445", "#ff7e9d"]
    for k, (xc, col, front) in enumerate(zip(
            [0.16, 0.33, 0.50, 0.67, 0.85], cols, [0, 1, 1, 0, 1])):
        tt = np.linspace(0, 1, 260)
        xs = CW * xc + 0.052 * CW * np.sin(tt * 17 + k * 1.3)
        ys = CH * 0.10 + CH * 0.80 * tt
        pts = list(zip(xs, ys))
        tgt, wd = (dn, 15) if front else (df, 12)
        tube(tgt, pts, col, wd * SS, core_frac=0.30)
    img = base.copy()
    img = depth(img.convert("RGBA"), far, blur=9 * SS // 2, alpha=0.8).convert("RGB")
    img = glow_merge(img, near, radius=18, strength=1.0)
    return bokeh(img, 14, 11)


def art_structlab():
    """Molecular surface shaded by depth, with a dark pocket picked out."""
    gx, gy = np.meshgrid(np.linspace(-3.2, 3.2, CW), np.linspace(-2.2, 2.2, CH))
    z = (1.15 * np.exp(-(gx ** 2 + gy ** 2) / 3.1)
         + 0.55 * np.exp(-((gx + 1.7) ** 2 + (gy - 0.8) ** 2) / 1.0)
         + 0.45 * np.exp(-((gx - 1.9) ** 2 + (gy + 0.9) ** 2) / 1.1)
         - 1.30 * np.exp(-((gx - 0.85) ** 2 + (gy + 0.30) ** 2) / 0.17))
    zn = (z - z.min()) / (np.ptp(z) + 1e-9)
    gyy, gxx = np.gradient(zn)
    shade = np.clip(0.70 + 5.0 * (-gxx * 0.7 - gyy * 0.7), 0.35, 1.5)
    ramp = np.stack([np.interp(zn, [0, .30, .60, .85, 1], [16, 26, 70, 150, 226]),
                     np.interp(zn, [0, .30, .60, .85, 1], [44, 118, 196, 232, 250]),
                     np.interp(zn, [0, .30, .60, .85, 1], [86, 182, 232, 246, 255])], -1)
    img = np.clip(ramp * shade[..., None], 0, 255).astype(np.uint8)
    out = Image.fromarray(img, "RGB").filter(ImageFilter.GaussianBlur(1.2 * SS))
    # thin contour lines read as a surface rather than a soft blob
    bands = (zn * 11).astype(int)
    edge = (np.abs(np.diff(bands, axis=0, prepend=bands[:1])) > 0) | \
           (np.abs(np.diff(bands, axis=1, prepend=bands[:, :1])) > 0)
    a = np.asarray(out, float)
    a[edge] = np.clip(a[edge] * 0.62, 0, 255)
    out = Image.fromarray(a.astype(np.uint8), "RGB").filter(
        ImageFilter.GaussianBlur(0.6 * SS))
    ring = layer(); d = ImageDraw.Draw(ring)
    px, py, pr = CW * 0.633, CH * 0.432, 34 * SS
    d.ellipse([px - pr, py - pr, px + pr, py + pr], outline=rgba("#ffd166"),
              width=int(3 * SS))
    return glow_merge(out, ring, radius=10, strength=0.8)


def art_dynamics():
    """RMSD trace settling onto a plateau, with faint earlier runs behind it."""
    base = canvas("#0b3a44", "#04121a", glow=(0.35, 0.62, 0.55, "#14806f", 0.45))
    art = layer(); d = ImageDraw.Draw(art)
    for i in range(1, 5):
        d.line([0, CH * i / 5, CW, CH * i / 5], fill=(130, 200, 200, 30), width=int(1.4 * SS))
    rng = np.random.default_rng(4)
    tt = np.linspace(0, 1, 420)
    xs = np.linspace(0, CW, 420)

    def trace(scale, jitter, seed):
        g = np.random.default_rng(seed)
        r = 0.05 + 0.62 * scale * (1 - np.exp(-tt * 5.2)) + np.cumsum(g.normal(0, jitter, 420)) * .05
        return CH * (0.90 - np.clip(r, 0.02, 0.80) * 0.88)

    for col, sc, al, sd in (("#0f6b63", 0.86, 130, 10), ("#18897c", 0.94, 170, 11)):
        d.line(list(zip(xs, trace(sc, .016, sd))), fill=rgba(col, al), width=int(5 * SS))
    pts = list(zip(xs, trace(1.0, .014, 4)))
    tube(d, pts, "#2bd6a4", 7 * SS, core_frac=0.30)
    _ = rng
    img = glow_merge(base, art, radius=16, strength=0.95)
    return bokeh(img, 14, 13, (140, 255, 220))


def art_transcriptomics():
    """Volcano plot with glowing significant genes."""
    base = canvas("#101c3c", "#04080f", glow=(0.5, 0.85, 0.7, "#1b3a86", 0.42))
    dim, hot = layer(), layer()
    dd, dh = ImageDraw.Draw(dim), ImageDraw.Draw(hot)
    rng = np.random.default_rng(9)
    n = 1300
    lx = rng.normal(0, 1.15, n); ly = np.abs(rng.normal(0, 1.15, n))
    lx = np.concatenate([lx, rng.normal(2.35, .33, 70), rng.normal(-2.3, .33, 60)])
    ly = np.concatenate([ly, rng.uniform(3.1, 5.6, 70), rng.uniform(3.0, 5.4, 60)])
    px = CW * (lx + 3.5) / 7.0
    py = CH * (1 - np.clip(ly, 0, 6) / 6.3) * 0.94 + CH * 0.03
    sig = (np.abs(lx) > 1.5) & (ly > 2.6)
    for i in range(len(px)):
        if sig[i]:
            r = 6 * SS
            dh.ellipse([px[i] - r, py[i] - r, px[i] + r, py[i] + r],
                       fill=rgba("#ff5f7e" if lx[i] > 0 else "#2fb7f0", 240))
        else:
            r = 3.0 * SS
            dd.ellipse([px[i] - r, py[i] - r, px[i] + r, py[i] + r],
                       fill=(120, 160, 200, 110))
    img = base.convert("RGBA"); img.paste(dim, (0, 0), dim)
    return glow_merge(img.convert("RGB"), hot, radius=13, strength=1.05)


def art_assays():
    """4PL standard curve with lit sample points."""
    base = canvas("#0d3356", "#040e1a", glow=(0.72, 0.28, 0.5, "#1668a0", 0.5))
    art = layer(); d = ImageDraw.Draw(art)
    for i in range(1, 5):
        y = CH * i / 5
        d.line([0, y, CW, y], fill=(130, 180, 220, 34), width=int(1.4 * SS))
    c = np.logspace(-1, 3, 300)
    sig = 0.07 + (1.55 - 0.07) / (1 + (50 / c) ** 1.25)
    xs = CW * (np.log10(c) + 1) / 4
    ys = CH * (0.93 - sig / 1.75 * 0.80)
    tube(d, list(zip(xs, ys)), "#2fb7f0", 8 * SS, core_frac=0.3)
    pts = np.logspace(-0.75, 2.8, 8)
    psig = 0.07 + (1.55 - 0.07) / (1 + (50 / pts) ** 1.25)
    for xv, yv in zip(CW * (np.log10(pts) + 1) / 4, CH * (0.93 - psig / 1.75 * 0.80)):
        r = 11 * SS
        d.ellipse([xv - r, yv - r, xv + r, yv + r], fill=rgba("#f6c445"))
        d.ellipse([xv - r * .4, yv - r * .7, xv + r * .2, yv - r * .1],
                  fill=(255, 255, 255, 180))
    img = glow_merge(base, art, radius=15, strength=0.95)
    return bokeh(img, 14, 17, (255, 225, 150))


def art_flow():
    """Density clouds with a gate drawn round one population."""
    base = canvas("#0b1c38", "#04080f", glow=(0.35, 0.65, 0.6, "#15336f", 0.45))
    rng = np.random.default_rng(21)
    acc = np.zeros((CH, CW), float)
    clouds = [(0.32, 0.66, 0.085, 12000), (0.66, 0.33, 0.075, 9000),
              (0.46, 0.52, 0.05, 3000)]
    for mx, my, sd, k in clouds:
        xs = np.clip(rng.normal(mx, sd, k) * CW, 0, CW - 1).astype(int)
        ys = np.clip(rng.normal(my, sd, k) * CH, 0, CH - 1).astype(int)
        np.add.at(acc, (ys, xs), 1.0)
    from scipy.ndimage import gaussian_filter
    acc = gaussian_filter(acc, 5 * SS)
    acc = acc / (acc.max() + 1e-9)
    acc = acc ** 0.45
    ramp = np.stack([np.interp(acc, [0, .3, .6, .85, 1], [10, 20, 120, 250, 255]),
                     np.interp(acc, [0, .3, .6, .85, 1], [26, 120, 200, 230, 255]),
                     np.interp(acc, [0, .3, .6, .85, 1], [48, 200, 220, 170, 220])], -1)
    bg = np.asarray(base, float)
    img = np.clip(bg * (1 - acc[..., None]) + ramp * acc[..., None], 0, 255)
    out = Image.fromarray(img.astype(np.uint8), "RGB")
    gate = layer(); d = ImageDraw.Draw(gate)
    d.rounded_rectangle([CW * .50, CH * .12, CW * .92, CH * .52], radius=int(10 * SS),
                        outline=rgba("#ffd166"), width=int(3 * SS))
    return glow_merge(out, gate, radius=9, strength=0.7)


def art_imaging():
    """Fluorescent nuclei: bright cores, haloes, a little defocus."""
    base = canvas("#061427", "#02060d", glow=(0.5, 0.5, 0.8, "#0d2a55", 0.4))
    far, near = layer(), layer()
    rng = np.random.default_rng(33)
    placed = []
    for _ in range(600):
        if len(placed) >= 24:
            break
        x, y = rng.uniform(0.07, 0.93) * CW, rng.uniform(0.10, 0.90) * CH
        r = rng.uniform(0.045, 0.072) * CH
        if any(math.hypot(x - a, y - b) < (r + c) * 1.12 for a, b, c in placed):
            continue
        placed.append((x, y, r))
        front = rng.random() > 0.35
        d = ImageDraw.Draw(near if front else far)
        d.ellipse([x - r * 1.5, y - r * 1.5, x + r * 1.5, y + r * 1.5],
                  fill=(40, 120, 230, 60))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(60, 170, 255, 215))
        d.ellipse([x - r * .62, y - r * .62, x + r * .62, y + r * .62],
                  fill=(190, 240, 255, 240))
        if rng.random() > 0.55:
            rr = r * 0.42
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 150, 90, 220))
    img = depth(base.convert("RGBA"), far, blur=7 * SS, alpha=0.85).convert("RGB")
    return glow_merge(img, near, radius=14, strength=1.1)


def art_omics():
    """Three data planes stacked in perspective, linked by light."""
    base = canvas("#102a52", "#040b16", glow=(0.5, 0.42, 0.6, "#1a5ea8", 0.5))
    art = layer(); d = ImageDraw.Draw(art)
    rng = np.random.default_rng(41)
    for i, col in enumerate(("#2bd6a4", "#9b7bff", "#2fb7f0")):
        yb = CH * (0.30 + i * 0.21)
        quad = [(CW * .50, yb - CH * .13), (CW * .90, yb), (CW * .50, yb + CH * .13),
                (CW * .10, yb)]
        d.polygon(quad, fill=rgba(col, 190))
        d.line(quad + [quad[0]], fill=(255, 255, 255, 90), width=int(2 * SS))
        for _ in range(16):
            u, v = rng.random(), rng.random()
            if u + v > 1:
                u, v = 1 - u, 1 - v
            px = CW * .50 + (u - v) * CW * .36
            py = yb + (u + v - 0.5) * CH * .11
            r = 3.4 * SS
            d.ellipse([px - r, py - r, px + r, py + r], fill=(255, 255, 255, 170))
    img = glow_merge(base, art, radius=16, strength=0.8)
    return bokeh(img, 14, 43)


def art_expression():
    """Tissue bars with a glass sheen."""
    base = canvas("#0d3356", "#040e1a", glow=(0.2, 0.3, 0.55, "#1668a0", 0.45))
    art = layer(); d = ImageDraw.Draw(art)
    rng = np.random.default_rng(55)
    vals = np.sort(rng.uniform(0.22, 1.0, 9))[::-1]
    for i, v in enumerate(vals):
        y = CH * (0.07 + i * 0.100)
        h = CH * 0.066
        x1 = CW * 0.06 + v * CW * 0.86
        d.rounded_rectangle([CW * 0.06, y, x1, y + h], radius=int(h / 2),
                            fill=rgba("#2fb7f0" if i else "#5ad1ff"))
        d.rounded_rectangle([CW * 0.06 + 3 * SS, y + 3 * SS, x1 - 3 * SS, y + h * 0.46],
                            radius=int(h / 3), fill=(255, 255, 255, 60))
    img = glow_merge(base, art, radius=14, strength=0.75)
    return bokeh(img, 12, 57)


def art_pathways():
    """Interaction network: lit edges, a bright hub."""
    base = canvas("#0c2b4e", "#040b15", glow=(0.5, 0.35, 0.55, "#1a5ea8", 0.5))
    art = layer(); d = ImageDraw.Draw(art)
    pos = {0: (.50, .22), 1: (.24, .46), 2: (.76, .44), 3: (.14, .76),
           4: (.49, .82), 5: (.86, .76), 6: (.62, .59)}
    for i, j in [(0, 1), (0, 2), (1, 3), (1, 6), (2, 6), (2, 5), (3, 4), (4, 6), (4, 5)]:
        p, q = pos[i], pos[j]
        tube(d, [(p[0] * CW, p[1] * CH), (q[0] * CW, q[1] * CH)], "#2a6b96", 5 * SS,
             core="#8fd8ff", core_frac=0.35)
    for i, (px, py) in pos.items():
        r = (26 if i == 0 else 18) * SS
        col = "#f6c445" if i == 0 else "#2fb7f0"
        x, y = px * CW, py * CH
        d.ellipse([x - r, y - r, x + r, y + r], fill=rgba(col))
        d.ellipse([x - r * .42 - r * .2, y - r * .42 - r * .2,
                   x - r * .42 + r * .3, y - r * .42 + r * .3],
                  fill=(255, 255, 255, 185))
    img = glow_merge(base, art, radius=16, strength=0.95)
    return bokeh(img, 14, 61)


def art_simulation():
    """Two oscillating species, out of phase, over a faint grid."""
    base = canvas("#0b2b4c", "#040c18", glow=(0.5, 0.5, 0.65, "#1a5ea8", 0.45))
    art = layer(); d = ImageDraw.Draw(art)
    for i in range(1, 6):
        d.line([0, CH * i / 6, CW, CH * i / 6], fill=(130, 180, 220, 28), width=int(1.4 * SS))
    tt = np.linspace(0, 1, 500)
    xs = tt * CW
    for col, ph, amp in (("#2fb7f0", 0.0, 0.30), ("#ff5f7e", 1.15, 0.22)):
        ys = CH * (0.5 - amp * np.sin(tt * 19 - ph))
        tube(d, list(zip(xs, ys)), col, 8 * SS, core_frac=0.3)
    img = glow_merge(base, art, radius=18, strength=1.05)
    return bokeh(img, 12, 67)


def art_cellstim():
    """Cells in a stimulus gradient, the nearest ones responding."""
    base = canvas("#3a1248", "#0c0418", glow=(0.82, 0.5, 0.8, "#8c2bb0", 0.55))
    far, near = layer(), layer()
    rng = np.random.default_rng(71)
    for _ in range(14):
        x, y = rng.uniform(0.08, 0.92) * CW, rng.uniform(0.12, 0.88) * CH
        r = rng.uniform(0.055, 0.085) * CH
        front = rng.random() > 0.4
        d = ImageDraw.Draw(near if front else far)
        d.ellipse([x - r * 1.4, y - r * 1.4, x + r * 1.4, y + r * 1.4],
                  fill=(245, 170, 255, 50))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(238, 160, 252, 220))
        rr = r * 0.4
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(120, 40, 190, 240))
        d.ellipse([x - r * .55, y - r * .62, x - r * .1, y - r * .25],
                  fill=(255, 255, 255, 110))
    img = depth(base.convert("RGBA"), far, blur=7 * SS, alpha=0.8).convert("RGB")
    return glow_merge(img, near, radius=14, strength=0.9)


def art_discovery():
    """A ligand sitting in a glowing binding pocket."""
    gx, gy = np.meshgrid(np.linspace(-3, 3, CW), np.linspace(-2.1, 2.1, CH))
    z = np.exp(-(gx ** 2 + gy ** 2) / 2.6) - 0.85 * np.exp(-(gx ** 2 + gy ** 2) / 0.30)
    zn = (z - z.min()) / (np.ptp(z) + 1e-9)
    ramp = np.stack([np.interp(zn, [0, .5, 1], [6, 30, 120]),
                     np.interp(zn, [0, .5, 1], [22, 110, 200]),
                     np.interp(zn, [0, .5, 1], [44, 180, 255])], -1)
    out = Image.fromarray(np.clip(ramp, 0, 255).astype(np.uint8), "RGB")
    art = layer(); d = ImageDraw.Draw(art)
    ang = np.deg2rad(np.arange(6) * 60 + 18)
    lx = CW * 0.5 + 0.19 * CW * np.cos(ang)
    ly = CH * 0.5 + 0.27 * CH * np.sin(ang)
    pts = list(zip(lx, ly)) + [(lx[0], ly[0])]
    tube(d, pts, "#ff9a3c", 12 * SS, core="#ffe0b8", core_frac=0.35)
    for x, y in zip(lx, ly):
        r = 15 * SS
        d.ellipse([x - r, y - r, x + r, y + r], fill=rgba("#ffc078"))
    img = glow_merge(out, art, radius=16, strength=1.0)
    return bokeh(img, 14, 83, (190, 225, 255))


def art_design():
    """Power curve approaching its target, with error bars."""
    base = canvas("#0d3356", "#040e1a", glow=(0.25, 0.75, 0.55, "#1668a0", 0.45))
    art = layer(); d = ImageDraw.Draw(art)
    nn = np.arange(1, 10)
    pw = 1 - np.exp(-nn / 2.7)
    xs = CW * (0.08 + (nn - 1) / 8 * 0.84)
    ys = CH * (0.90 - pw * 0.74)
    d.line([0, CH * (0.90 - 0.8 * 0.74), CW, CH * (0.90 - 0.8 * 0.74)],
           fill=rgba("#f6c445", 150), width=int(3 * SS))
    tube(d, list(zip(xs, ys)), "#2fb7f0", 7 * SS, core_frac=0.3)
    for x, y in zip(xs, ys):
        e = CH * 0.05
        d.line([x, y - e, x, y + e], fill=(190, 220, 240, 190), width=int(2.4 * SS))
        d.line([x - 7 * SS, y - e, x + 7 * SS, y - e], fill=(190, 220, 240, 190),
               width=int(2.4 * SS))
        d.line([x - 7 * SS, y + e, x + 7 * SS, y + e], fill=(190, 220, 240, 190),
               width=int(2.4 * SS))
        r = 9 * SS
        d.ellipse([x - r, y - r, x + r, y + r], fill=rgba("#e8f4ff"))
    img = glow_merge(base, art, radius=14, strength=0.85)
    return bokeh(img, 12, 91)


SUBJECTS = {
    "sequence": art_sequence, "variants": art_variants, "chemistry": art_chemistry,
    "structure": art_structure, "structlab": art_structlab, "dynamics": art_dynamics,
    "transcriptomics": art_transcriptomics, "assays": art_assays, "flow": art_flow,
    "imaging": art_imaging, "omics": art_omics, "expression": art_expression,
    "pathways": art_pathways, "simulation": art_simulation, "cellstim": art_cellstim,
    "discovery": art_discovery, "design": art_design,
}

if __name__ == "__main__":
    for i, (name, fn) in enumerate(SUBJECTS.items()):
        finish(fn(), name, seed=i)
    print("artwork written to", OUT)
