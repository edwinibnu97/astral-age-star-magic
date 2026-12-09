#!/usr/bin/env python3
"""Astral Age — procedural 80s New Age space magic fantasy video.

Renders 60 seconds of vertical video (540x960 @ 12 fps, upscaled to
1080x1920 @ 24 fps by ffmpeg) from pure code: numpy nebulae, PIL-drawn
chrome geometry, glowing sigils, a hooded traveller, a synthwave sun.
No borrowed footage, art, music or characters — everything is generated
here, frame by frame.

Structure: 6 shots x 10 s, 0.5 s crossfades at the boundaries.
  1. The Traveller — hooded traveller, glowing staff orb, purple nebula
  2. Synthwave Sun — striped sun over a neon grid horizon
  3. Chrome Rings — rotating chrome rings + chrome diamond
  4. The Sigil — giant glowing rune sigil, orbiting orbs
  5. Crystal Drift — chrome polyhedron + floating crystals
  6. The Return — the traveller returns, backlit by sun + sigil

Usage: python3 generate_video.py [out_dir]
Writes frame-0000.png ... frame-0719.png into out_dir (default ./frames).
"""
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 540, 960
FPS = 12
DUR = 60
NFRAMES = FPS * DUR
SHOT_LEN = 10.0  # seconds per shot
NSHOTS = 6
XFADE = 0.5  # crossfade seconds at each shot boundary


# ---------------------------------------------------------------- helpers
def lerp(a, b, t):
    return a + (b - a) * t


def clamp(v, lo=0, hi=255):
    return max(lo, min(hi, v))


def vgrad(w, h, c_top, c_mid, c_bot):
    """Vertical 3-stop gradient, returns float (h, w, 3) array."""
    y = np.linspace(0.0, 1.0, h)[:, None, None]
    top = np.array(c_top, dtype=np.float64)
    mid = np.array(c_mid, dtype=np.float64)
    bot = np.array(c_bot, dtype=np.float64)
    top_half = top + (mid - top) * np.clip(y * 2.0, 0, 1)
    bot_half = mid + (bot - mid) * np.clip((y - 0.5) * 2.0, 0, 1)
    grad = np.where(y < 0.5, top_half, bot_half)
    return np.repeat(np.repeat(grad, w, axis=1), 1, axis=2)


def nebula(seed, palette, n_clouds=7):
    """Soft glowing nebula clouds over a dark gradient. palette = list of
    (r,g,b) cloud colours. Returns float (H, W, 3)."""
    rng = random.Random(seed)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    img = np.zeros((H, W, 3), dtype=np.float64)
    for _ in range(n_clouds):
        cx = rng.uniform(0, W)
        cy = rng.uniform(0, H * 0.75)
        sx = rng.uniform(90, 260)
        sy = rng.uniform(60, 200)
        col = np.array(rng.choice(palette), dtype=np.float64)
        amp = rng.uniform(28, 70)
        g = np.exp(-(((xx - cx) / sx) ** 2 + ((yy - cy) / sy) ** 2))
        img += g[:, :, None] * col * (amp / 255.0)
    return img


def make_stars(seed, n=260):
    rng = random.Random(seed)
    stars = []
    for _ in range(n):
        x = rng.uniform(0, W)
        y = rng.uniform(0, H)
        r = rng.choice([1, 1, 1, 2, 2, 3])
        b = rng.uniform(0.5, 1.0)
        col = rng.choice([(255, 255, 255), (255, 255, 255), (200, 230, 255),
                          (255, 220, 240), (255, 240, 200)])
        phase = rng.uniform(0, 2 * math.pi)
        speed = rng.uniform(0.5, 2.0)
        stars.append((x, y, r, b, col, phase, speed))
    return stars


def draw_stars(draw, stars, t, alpha=1.0):
    for (x, y, r, b, col, phase, speed) in stars:
        tw = 0.65 + 0.35 * math.sin(t * speed + phase)
        v = int(clamp(b * tw * 255 * alpha))
        c = (int(col[0] * v / 255), int(col[1] * v / 255), int(col[2] * v / 255))
        if r <= 1:
            draw.point((x, y), fill=c)
        else:
            draw.ellipse([x - r, y - r, x + r, y + r], fill=c)


def screen_blend(base, glow, strength=1.0):
    """Screen-blend a glow layer (PIL RGB) onto base (PIL RGB)."""
    b = np.asarray(base, dtype=np.float64) / 255.0
    g = np.asarray(glow, dtype=np.float64) / 255.0 * strength
    out = 1.0 - (1.0 - b) * (1.0 - g)
    return Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8))


def glow_layer(size, draw_fn, radius=10):
    """Draw bright shapes on black, blur, return the blurred layer."""
    layer = Image.new("RGB", size, (0, 0, 0))
    d = ImageDraw.Draw(layer)
    draw_fn(d)
    return layer.filter(ImageFilter.GaussianBlur(radius))


# ------------------------------------------------------- vignette / scanlines
def _vignette_mask():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    dx = (xx - W / 2) / (W / 2)
    dy = (yy - H / 2) / (H / 2)
    d = np.sqrt(dx * dx + dy * dy)
    v = np.clip(1.0 - 0.38 * np.clip(d - 0.55, 0, 1) ** 1.5, 0.55, 1.0)
    return (v * 255).astype(np.uint8)


VIGNETTE = _vignette_mask()
SCAN = Image.new("RGBA", (W, H), (0, 0, 0, 0))
_sd = ImageDraw.Draw(SCAN)
for _y in range(0, H, 4):
    _sd.line([(0, _y), (W, _y)], fill=(0, 0, 0, 26))


def finish(img):
    """Vignette + scanlines + slight saturation lift."""
    arr = np.asarray(img, dtype=np.float64)
    arr *= (VIGNETTE[:, :, None] / 255.0)
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    out = Image.alpha_composite(out.convert("RGBA"), SCAN).convert("RGB")
    return out


# ------------------------------------------------------------- chrome shapes
def chrome_diamond(draw, cx, cy, s, rot, palette):
    """A rotating chrome octahedron (diamond) with metallic face shading."""
    c = math.cos(rot)
    s_ = math.sin(rot)
    # 3D-ish projection: top, bottom, left, right, near, far points
    pts = {
        "t": (cx, cy - s),
        "b": (cx, cy + s),
        "l": (cx - s * 0.62, cy),
        "r": (cx + s * 0.62, cy),
        "n": (cx + s * 0.30 * c, cy - s * 0.18 * s_),
        "f": (cx - s * 0.30 * c, cy + s * 0.18 * s_),
    }
    faces = [
        (("t", "r", "n"), palette[0]),
        (("t", "n", "l"), palette[1]),
        (("l", "n", "b"), palette[2]),
        (("b", "n", "r"), palette[3]),
        (("t", "f", "r"), palette[2]),
        (("t", "l", "f"), palette[3]),
        (("l", "b", "f"), palette[0]),
        (("b", "r", "f"), palette[1]),
    ]
    for keys, col in faces:
        draw.polygon([pts[k] for k in keys], fill=col)
    for keys, _ in faces:
        p = [pts[k] for k in keys]
        draw.line(p + [p[0]], fill=(255, 255, 255), width=2)
    # bright highlight streak
    draw.line([(cx - s * 0.28, cy - s * 0.55), (cx + s * 0.05, cy + s * 0.35)],
              fill=(255, 255, 255), width=3)


def chrome_ring(draw, cx, cy, rx, ry, rot, col, width=10):
    """A tilted metallic ring: ellipse outline with a bright arc."""
    bbox = [cx - rx, cy - ry, cx + rx, cy + ry]
    draw.ellipse(bbox, outline=col, width=width)
    # bright arc on the upper-left quadrant
    draw.arc(bbox, start=140 + rot * 20, end=260 + rot * 20,
             fill=(255, 255, 255), width=width)
    draw.arc(bbox, start=300 + rot * 20, end=340 + rot * 20,
             fill=(255, 255, 255), width=max(3, width // 2))


# --------------------------------------------------------------- the traveller
def draw_traveller(draw, cx, base_y, s, rim=(120, 240, 255), eye=(140, 250, 255)):
    """Hooded traveller silhouette, s = height in px. base_y = ground line."""
    h = s
    w = s * 0.42
    top = base_y - h
    # robe: flared trapezoid with a wavy hem
    robe = [
        (cx - w * 0.30, top + h * 0.34),
        (cx + w * 0.30, top + h * 0.34),
        (cx + w * 0.52, base_y - h * 0.02),
        (cx + w * 0.34, base_y),
        (cx + w * 0.12, base_y - h * 0.03),
        (cx - w * 0.10, base_y),
        (cx - w * 0.30, base_y - h * 0.02),
        (cx - w * 0.52, base_y - h * 0.04),
    ]
    draw.polygon(robe, fill=(8, 6, 16))
    # hood: pointed arch over the head
    hood = [
        (cx - w * 0.34, top + h * 0.36),
        (cx - w * 0.30, top + h * 0.10),
        (cx - w * 0.12, top + h * 0.02),
        (cx, top - h * 0.05),
        (cx + w * 0.12, top + h * 0.02),
        (cx + w * 0.30, top + h * 0.10),
        (cx + w * 0.34, top + h * 0.36),
    ]
    draw.polygon(hood, fill=(8, 6, 16))
    # face void: darker ellipse inside the hood
    draw.ellipse([cx - w * 0.16, top + h * 0.10, cx + w * 0.16, top + h * 0.30],
                 fill=(2, 2, 6))
    # glowing eyes
    ey = top + h * 0.19
    for ex in (cx - w * 0.07, cx + w * 0.07):
        draw.ellipse([ex - 3, ey - 3, ex + 3, ey + 3], fill=eye)
    # rim light on the hood's right edge
    draw.line([(cx + w * 0.30, top + h * 0.10), (cx + w * 0.34, top + h * 0.36),
               (cx + w * 0.50, base_y - h * 0.03)], fill=rim, width=3)
    draw.line([(cx + w * 0.12, top + h * 0.02), (cx, top - h * 0.05)],
              fill=rim, width=3)
    return top


def draw_staff(draw, cx, base_y, s, orb_c, orb_r, pulse):
    """A tall staff beside the traveller, topped with a glowing orb."""
    x = cx + s * 0.30
    top = base_y - s * 1.02
    draw.line([(x, base_y), (x, top)], fill=(30, 22, 46), width=6)
    draw.line([(x, base_y), (x, top)], fill=(90, 70, 130), width=2)
    r = orb_r * (1.0 + 0.12 * math.sin(pulse))
    draw.ellipse([x - r, top - r, x + r, top + r], fill=orb_c)
    draw.ellipse([x - r * 0.45, top - r * 0.45, x + r * 0.15, top + r * 0.15],
                 fill=(255, 255, 255))


# ------------------------------------------------------------ synthwave sun
def draw_sun(img, cx, cy, r, t):
    """Striped gradient sun: yellow core fading to magenta, with the
    classic horizontal slats cut out of its lower half. Drawn on its own
    layer and clipped to a true circle with a mask."""
    S = 2 * r + 4
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    n = 48
    for i in range(n):
        y0 = S * i / n
        y1 = S * (i + 1) / n
        f = i / (n - 1)
        col = (255, int(lerp(230, 60, f)), int(lerp(120, 190, f)))
        d.rectangle([0, y0, S, y1], fill=col + (255,))
    # slats: gaps widening toward the bottom of the disc
    for k in range(7):
        y = (r + 2) + r * (0.08 + k * 0.13)
        gap = 3 + k * 2.2
        d.rectangle([0, y, S, y + gap], fill=(10, 4, 26, 255))
    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([2, 2, S - 2, S - 2], fill=255)
    img.paste(layer, (int(cx - r - 2), int(cy - r - 2)), mask)
    return img


def draw_grid(draw, horizon, col=(255, 60, 200), alpha=220):
    """Neon perspective grid below the horizon."""
    # horizontal lines, spacing grows toward the viewer
    y = horizon
    step = 6.0
    while y < H:
        draw.line([(0, y), (W, y)], fill=col, width=2)
        y += step
        step *= 1.28
    # vertical lines converging on the centre
    for k in range(-6, 7):
        x_top = W / 2 + k * 26
        x_bot = W / 2 + k * 150
        draw.line([(x_top, horizon), (x_bot, H)], fill=col, width=2)


def draw_mountains(draw, horizon, seed, col=(16, 6, 34)):
    rng = random.Random(seed)
    pts = [(0, H)]
    x = 0
    while x < W:
        pts.append((x, horizon - rng.uniform(20, 130)))
        x += rng.uniform(40, 110)
    pts.append((W, horizon - rng.uniform(20, 90)))
    pts.append((W, H))
    draw.polygon(pts, fill=col)


# ------------------------------------------------------------------- sigil
def draw_sigil(draw, cx, cy, r, t, gold=(255, 205, 90), cyan=(90, 240, 255)):
    """Concentric rings + radial glyphs + rotating outer ticks."""
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=gold, width=5)
    draw.ellipse([cx - r * 0.78, cy - r * 0.78, cx + r * 0.78, cy + r * 0.78],
                 outline=cyan, width=3)
    draw.ellipse([cx - r * 0.45, cy - r * 0.45, cx + r * 0.45, cy + r * 0.45],
                 outline=gold, width=3)
    # radial glyphs: short ticks and dots around the middle ring
    for k in range(24):
        a = 2 * math.pi * k / 24 + t * 0.15
        x0 = cx + math.cos(a) * r * 0.58
        y0 = cy + math.sin(a) * r * 0.58
        x1 = cx + math.cos(a) * r * 0.72
        y1 = cy + math.sin(a) * r * 0.72
        draw.line([(x0, y0), (x1, y1)], fill=gold if k % 2 else cyan, width=3)
        if k % 3 == 0:
            draw.ellipse([x1 - 3, y1 - 3, x1 + 3, y1 + 3], fill=cyan)
    # rotating outer ticks
    for k in range(12):
        a = 2 * math.pi * k / 12 - t * 0.25
        x0 = cx + math.cos(a) * r * 0.94
        y0 = cy + math.sin(a) * r * 0.94
        x1 = cx + math.cos(a) * r * 1.06
        y1 = cy + math.sin(a) * r * 1.06
        draw.line([(x0, y0), (x1, y1)], fill=gold, width=4)
    # centre star
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2 + t * 0.1
        x1 = cx + math.cos(a) * r * 0.30
        y1 = cy + math.sin(a) * r * 0.30
        draw.line([(cx, cy), (x1, y1)], fill=(255, 255, 255), width=3)
    draw.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=(255, 255, 255))


# ------------------------------------------------------------------- shots
# Each shot: (base gradient colours, nebula palette, stars seed)
SHOT_STYLE = [
    ((10, 5, 28), (46, 14, 74), (16, 6, 40)),   # 1 traveller: deep purple
    ((8, 4, 30), (60, 10, 70), (90, 20, 90)),   # 2 sun: magenta dusk
    ((6, 8, 34), (16, 30, 90), (10, 8, 44)),    # 3 rings: blue night
    ((12, 6, 30), (70, 40, 12), (20, 8, 44)),   # 4 sigil: gold dusk
    ((10, 6, 32), (90, 20, 70), (14, 10, 50)),  # 5 crystals: pink nebula
    ((10, 5, 30), (60, 14, 80), (100, 30, 60)), # 6 return: violet dawn
]
NEBULA_PAL = [
    [(150, 60, 220), (255, 90, 180), (80, 160, 255)],
    [(255, 90, 160), (255, 150, 60), (140, 60, 220)],
    [(60, 140, 255), (150, 60, 220), (90, 240, 255)],
    [(255, 190, 80), (255, 120, 60), (150, 60, 220)],
    [(255, 90, 180), (90, 240, 255), (150, 60, 220)],
    [(180, 90, 255), (255, 120, 90), (90, 240, 255)],
]

_bases = {}
_stars = {}


def base_layer(shot):
    """Precomputed nebula + gradient for a shot (float array)."""
    if shot in _bases:
        return _bases[shot]
    top, mid, bot = SHOT_STYLE[shot]
    g = vgrad(W, H, top, mid, bot)
    n = nebula(100 + shot, NEBULA_PAL[shot])
    _bases[shot] = np.clip(g + n, 0, 255)
    _stars[shot] = make_stars(200 + shot)
    return _bases[shot]


def shot_frame(shot, tl, tg):
    """Render one frame of a shot. tl = seconds inside the shot,
    tg = global seconds (drives twinkle / rotation)."""
    base = Image.fromarray(base_layer(shot).astype(np.uint8))
    draw = ImageDraw.Draw(base, "RGBA")

    if shot == 0:  # --- The Traveller
        zoom = 1.0 + tl * 0.006
        draw_stars(draw, _stars[shot], tg)
        cx = W / 2
        ground = int(H * 0.86)
        # mist: soft pink glow near the ground
        glow = glow_layer((W, H), lambda d: d.ellipse(
            [cx - 260, ground - 60, cx + 260, ground + 90],
            fill=(255, 90, 180)), radius=24)
        base = screen_blend(base, glow, 0.55)
        draw = ImageDraw.Draw(base, "RGBA")
        s = int(430 * zoom)
        draw_traveller(draw, cx, ground, s)
        draw_staff(draw, cx, ground, s, (120, 240, 255), 26,
                   tg * 1.4)
        # orb glow
        orb = glow_layer((W, H), lambda d: d.ellipse(
            [cx + s * 0.30 - 30, ground - s * 1.02 - 30,
             cx + s * 0.30 + 30, ground - s * 1.02 + 30],
            fill=(120, 240, 255)), radius=18)
        base = screen_blend(base, orb, 0.9)

    elif shot == 1:  # --- Synthwave Sun
        draw_stars(draw, _stars[shot], tg)
        horizon = int(H * 0.62)
        sun_r = 190 + int(6 * math.sin(tg * 0.6))
        # the sun slowly sets over the shot: visibly lower by the 2nd still
        sun_cy = horizon - 260 + tl * 7.0
        draw_sun(base, W / 2, sun_cy, sun_r, tg)
        draw = ImageDraw.Draw(base, "RGBA")
        draw_mountains(draw, horizon, 7)
        draw_grid(draw, horizon)
        # sun glow follows the descending sun
        glow = glow_layer((W, H), lambda d: d.ellipse(
            [W / 2 - 200, sun_cy - 210, W / 2 + 200, sun_cy + 210],
            fill=(255, 120, 80)), radius=30)
        base = screen_blend(base, glow, 0.5)

    elif shot == 2:  # --- Chrome Rings
        draw_stars(draw, _stars[shot], tg)
        cx, cy = W / 2, int(H * 0.44)
        rot = tg * 0.35
        # glow behind the rings
        glow = glow_layer((W, H), lambda d: d.ellipse(
            [cx - 190, cy - 190, cx + 190, cy + 190],
            fill=(90, 200, 255)), radius=28)
        base = screen_blend(base, glow, 0.5)
        draw = ImageDraw.Draw(base, "RGBA")
        chrome_ring(draw, cx, cy, 185, 62, rot, (200, 230, 255), 12)
        chrome_ring(draw, cx, cy, 150, 150, -rot, (160, 220, 255), 10)
        chrome_ring(draw, cx, cy, 105, 40, rot * 1.6, (255, 150, 220), 9)
        pal = [(235, 245, 255), (170, 200, 235), (120, 150, 200), (200, 220, 245)]
        chrome_diamond(draw, cx, cy, 74, rot, pal)
        # small orbiting orbs
        for k in range(3):
            a = rot * 1.4 + k * 2.09
            ox = cx + math.cos(a) * 210
            oy = cy + math.sin(a) * 66
            draw.ellipse([ox - 9, oy - 9, ox + 9, oy + 9],
                         fill=(255, 220, 130))
        # small crystals drifting in the lower half, so the frame is full
        for k, (kx, ky, ks) in enumerate([(110, 700, 26), (420, 760, 34),
                                          (300, 830, 22)]):
            bob = math.sin(tg * 0.8 + k * 1.7) * 10
            col = [(255, 150, 210), (120, 220, 255), (255, 220, 150)][k]
            draw.polygon([
                (kx, ky + bob - ks), (kx + ks * 0.45, ky + bob),
                (kx, ky + bob + ks), (kx - ks * 0.45, ky + bob),
            ], fill=col, outline=(255, 255, 255))

    elif shot == 3:  # --- The Sigil
        draw_stars(draw, _stars[shot], tg)
        cx, cy = W / 2, int(H * 0.42)
        pulse = 1.0 + 0.10 * math.sin(tg * 1.8)
        r = int(185 * pulse)
        glow = glow_layer((W, H), lambda d: d.ellipse(
            [cx - r, cy - r, cx + r, cy + r], fill=(255, 190, 80)), radius=26)
        base = screen_blend(base, glow, 0.65)
        draw = ImageDraw.Draw(base, "RGBA")
        draw_sigil(draw, cx, cy, r, tg)
        # orbiting orbs on the sigil ring
        for k in range(4):
            a = tg * 0.5 + k * math.pi / 2
            ox = cx + math.cos(a) * r * 0.78
            oy = cy + math.sin(a) * r * 0.78
            draw.ellipse([ox - 10, oy - 10, ox + 10, oy + 10],
                         fill=(90, 240, 255))
        # ground glow
        glow2 = glow_layer((W, H), lambda d: d.ellipse(
            [cx - 220, H * 0.82, cx + 220, H * 0.98], fill=(255, 190, 80)),
            radius=22)
        base = screen_blend(base, glow2, 0.4)

    elif shot == 4:  # --- Crystal Drift
        draw_stars(draw, _stars[shot], tg)
        cx, cy = W / 2, int(H * 0.46)
        rot = tg * 0.3
        glow = glow_layer((W, H), lambda d: d.ellipse(
            [cx - 200, cy - 200, cx + 200, cy + 200],
            fill=(255, 110, 200)), radius=30)
        base = screen_blend(base, glow, 0.5)
        draw = ImageDraw.Draw(base, "RGBA")
        pal = [(255, 200, 230), (200, 160, 230), (140, 110, 210), (235, 210, 245)]
        chrome_diamond(draw, cx, cy, 120, rot, pal)
        # floating crystals
        rng = random.Random(42)
        for k in range(6):
            kx = rng.uniform(60, W - 60)
            ky = rng.uniform(120, H - 220)
            ks = rng.uniform(18, 42)
            bob = math.sin(tg * 0.9 + k * 1.3) * 12
            col = rng.choice([(255, 150, 210), (120, 220, 255), (255, 220, 150)])
            draw.polygon([
                (kx, ky + bob - ks), (kx + ks * 0.45, ky + bob),
                (kx, ky + bob + ks), (kx - ks * 0.45, ky + bob),
            ], fill=col, outline=(255, 255, 255))

    else:  # shot 5 --- The Return
        draw_stars(draw, _stars[shot], tg)
        cx, cy = W / 2, int(H * 0.40)
        horizon = int(H * 0.66)
        # sun + sigil behind the traveller
        draw_sun(base, cx, cy, 150, tg)
        draw = ImageDraw.Draw(base, "RGBA")
        draw_sigil(draw, cx, cy, 205, tg * 0.6)
        glow = glow_layer((W, H), lambda d: d.ellipse(
            [cx - 210, cy - 210, cx + 210, cy + 210], fill=(255, 170, 90)),
            radius=30)
        base = screen_blend(base, glow, 0.55)
        draw = ImageDraw.Draw(base, "RGBA")
        ground = int(H * 0.88)
        s = int(400 * (1.0 + tl * 0.004))
        draw_traveller(draw, cx, ground, s, rim=(255, 210, 120),
                       eye=(255, 220, 140))
        draw_staff(draw, cx, ground, s, (255, 205, 90), 30, tg * 1.4)
        orb = glow_layer((W, H), lambda d: d.ellipse(
            [cx + s * 0.30 - 34, ground - s * 1.02 - 34,
             cx + s * 0.30 + 34, ground - s * 1.02 + 34],
            fill=(255, 205, 90)), radius=20)
        base = screen_blend(base, orb, 0.95)

    if shot == 4:  # slow push-in on the crystal drift, so its two stills differ
        z = 1.0 + tl * 0.012
        w, h = base.size
        nw, nh = int(w / z), int(h / z)
        left, top = (w - nw) // 2, (h - nh) // 2
        base = base.crop((left, top, left + nw, top + nh)).resize(
            (w, h), Image.LANCZOS)

    return finish(base)


def frame_at(fi):
    """Frame index -> final PIL image, with crossfades at shot boundaries."""
    t = fi / FPS
    shot = min(int(t // SHOT_LEN), NSHOTS - 1)
    tl = t - shot * SHOT_LEN
    # crossfade from previous shot at the start of shots 1..5
    if shot > 0 and tl < XFADE:
        a = tl / XFADE
        prev = shot_frame(shot - 1, SHOT_LEN + tl, t)
        cur = shot_frame(shot, tl, t)
        return Image.blend(prev, cur, a)
    return shot_frame(shot, tl, t)


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "frames"
    os.makedirs(out_dir, exist_ok=True)
    import time
    t0 = time.time()
    for fi in range(NFRAMES):
        img = frame_at(fi)
        img.save(os.path.join(out_dir, f"frame-{fi:04d}.png"))
        if fi % 120 == 0:
            el = time.time() - t0
            print(f"frame {fi}/{NFRAMES} ({fi / FPS:.0f}s) "
                  f"elapsed {el:.1f}s eta {(el / max(fi, 1) * (NFRAMES - fi)):.0f}s",
                  flush=True)
    print(f"done: {NFRAMES} frames in {time.time() - t0:.1f}s -> {out_dir}")


if __name__ == "__main__":
    main()
