#!/usr/bin/env python3
"""Astral Age Sprint — procedural 80s New Age space-magic pilot.

Renders a 60 s vertical video (540x960, 15 fps) entirely from code:
numpy gradients + PIL vector drawing. No borrowed footage, art or audio.
Every frame is drawn fresh (nebula drift, twinkling stars, rotating sigils,
a hooded traveller who opens and closes the film).

Shots (8 x 7.5 s, matching the 8 keyframe samples):
  0  Traveller before the chrome-ringed nebula planet (opening hook)
  1  Traveller crossing a chrome pyramid plain
  2  Close-up: a huge rotating sigil, the traveller's hand reaching
  3  Floating chrome monoliths, traveller small at their base
  4  A portal of concentric rings opens; traveller steps toward it
  5  Traveller among floating crystals
  6  Cliff edge under a giant ringed planet
  7  Traveller turns to camera, glowing eyes, sigil on chest (closing)

Frames are streamed as raw RGB24 to ffmpeg (libx264 + AAC audio).
"""
import math
import os
import random
import subprocess
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

W, H = 540, 960
FPS = 15
DUR = 60.0
NFRAMES = int(DUR * FPS)
SHOT_LEN = DUR / 8.0
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "video.mp4")
AUDIO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audio.wav")

rng = random.Random(1987)
np_rng = np.random.default_rng(1987)

# ---------------------------------------------------------------- palette
INK = (8, 6, 26)          # near-black indigo
VIOLET = (88, 28, 135)
MAGENTA = (219, 39, 160)
PINK = (255, 110, 199)
GOLD = (255, 199, 95)
CYAN = (64, 224, 255)
TEAL = (45, 190, 190)
CHROME_HI = (235, 245, 255)
CHROME_LO = (120, 130, 170)

# coordinate grids (float32, shared)
_yy, _xx = np.mgrid[0:H, 0:W].astype(np.float32)
_XN = _xx / W
_YN = _yy / H


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def vertical_gradient(top, mid, bot):
    """(H, W, 3) float sky: top -> mid (at 45%) -> bot."""
    img = np.zeros((H, W, 3), dtype=np.float32)
    for c in range(3):
        col = np.empty(H, dtype=np.float32)
        m = int(H * 0.45)
        col[:m] = np.linspace(top[c], mid[c], m)
        col[m:] = np.linspace(mid[c], bot[c], H - m)
        img[:, :, c] = col[:, None]
    return img


def nebula_base(seed, blobs):
    """Soft coloured gaussian clouds over a dark sky. blobs: (x, y, r, color, amp)."""
    base = vertical_gradient((10, 8, 34), (38, 14, 72), (16, 6, 40))
    for (bx, by, br, col, amp) in blobs:
        g = np.exp(-((( _XN - bx) ** 2) + ((_YN - by) * 1.6) ** 2) / (2 * br * br))
        for c in range(3):
            base[:, :, c] += g * col[c] * amp
    return np.clip(base, 0, 255)


def stars_layer(seed, n=420):
    r = random.Random(seed)
    pts = []
    for _ in range(n):
        x = r.uniform(0, W)
        y = r.uniform(0, H * 0.92)
        s = r.random()
        size = 1 if s < 0.75 else (2 if s < 0.95 else 3)
        bright = r.uniform(0.35, 1.0)
        phase = r.uniform(0, 6.283)
        pts.append((x, y, size, bright, phase))
    return pts


def draw_stars(dr, pts, t, layer_alpha=255):
    for (x, y, size, bright, phase) in pts:
        tw = 0.55 + 0.45 * math.sin(t * 1.7 + phase)
        v = int(255 * bright * tw)
        if v < 40:
            continue
        col = (v, v, min(255, v + 20))
        if size == 1:
            dr.point((x, y), fill=col)
        else:
            dr.ellipse([x - size / 2, y - size / 2, x + size / 2, y + size / 2],
                       fill=col)
        if size == 3:
            dr.line([x - 4, y, x + 4, y], fill=(v // 2, v // 2, v // 2))
            dr.line([x, y - 4, x, y + 4], fill=(v // 2, v // 2, v // 2))


def glow_paste(img, layer, blur=14):
    """Screen-blend a blurred glow copy of `layer` onto img."""
    g = layer.filter(ImageFilter.GaussianBlur(blur))
    return ImageChops.screen(img, g)


def draw_sigil(size, angle, color, glow_color, spokes=8):
    """A glowing magic circle on its own RGBA layer."""
    s = size
    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx = cy = s / 2
    r_out = s * 0.46
    r_in = s * 0.34
    d.ellipse([cx - r_out, cy - r_out, cx + r_out, cy + r_out],
              outline=color + (255,), width=max(2, s // 90))
    d.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in],
              outline=color + (200,), width=max(1, s // 120))
    for k in range(spokes):
        a = 2 * math.pi * k / spokes
        x1 = cx + r_in * math.cos(a)
        y1 = cy + r_in * math.sin(a)
        x2 = cx + r_out * math.cos(a)
        y2 = cy + r_out * math.sin(a)
        d.line([x1, y1, x2, y2], fill=color + (220,), width=max(1, s // 110))
        # rune tick: small triangle at the outer ring
        tx = cx + (r_out + s * 0.03) * math.cos(a)
        ty = cy + (r_out + s * 0.03) * math.sin(a)
        d.polygon([(tx, ty - s * 0.02), (tx - s * 0.018, ty + s * 0.015),
                   (tx + s * 0.018, ty + s * 0.015)], fill=glow_color + (230,))
    # inner star
    for k in range(5):
        a = -math.pi / 2 + 2 * math.pi * k / 5
        a2 = -math.pi / 2 + 2 * math.pi * (k + 2) / 5
        d.line([cx + r_in * 0.8 * math.cos(a), cy + r_in * 0.8 * math.sin(a),
                cx + r_in * 0.8 * math.cos(a2), cy + r_in * 0.8 * math.sin(a2)],
               fill=color + (200,), width=max(1, s // 130))
    d.ellipse([cx - s * 0.05, cy - s * 0.05, cx + s * 0.05, cy + s * 0.05],
              fill=glow_color + (255,))
    return layer.rotate(angle, resample=Image.BICUBIC, center=(cx, cy))


def draw_traveller(dr, cx, ground_y, scale, t, facing="back", staff=True,
                   rim=CYAN, cloak=(26, 18, 52)):
    """Hooded traveller silhouette. facing: 'back' | 'front' | 'side'."""
    bob = math.sin(t * 2.2) * 3 * scale
    gy = ground_y + bob * 0.4
    hgt = 300 * scale
    shoulder_w = 74 * scale
    hem_w = 128 * scale
    top_y = gy - hgt
    # cloak body
    dr.polygon([
        (cx - shoulder_w / 2, top_y + 46 * scale),
        (cx + shoulder_w / 2, top_y + 46 * scale),
        (cx + hem_w / 2, gy),
        (cx - hem_w / 2, gy),
    ], fill=cloak)
    # cloak folds
    for k in (-1, 0, 1):
        x0 = cx + k * 26 * scale
        dr.line([x0, top_y + 90 * scale, x0 + k * 8 * scale, gy - 6],
                fill=(48, 32, 78), width=max(1, int(3 * scale)))
    # hood: rounded with a small pointed tip so it reads as a hood
    hood_r = 40 * scale
    hood_cy = top_y + 34 * scale
    dr.polygon([(cx - hood_r * 0.55, hood_cy - hood_r * 0.75),
                (cx, hood_cy - hood_r * 1.55),
                (cx + hood_r * 0.55, hood_cy - hood_r * 0.75)],
               fill=cloak)
    dr.ellipse([cx - hood_r, hood_cy - hood_r * 1.15,
                cx + hood_r, hood_cy + hood_r * 0.9], fill=cloak)
    # face shadow
    face_r = 24 * scale
    if facing == "front":
        dr.ellipse([cx - face_r, hood_cy - face_r * 0.9,
                    cx + face_r, hood_cy + face_r * 0.95], fill=(4, 2, 10))
        # glowing eyes
        er = max(2, int(3.4 * scale))
        eo = int(9 * scale)
        ey = hood_cy - 2 * scale
        for ex in (cx - eo, cx + eo):
            dr.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(255, 220, 130))
    else:
        dr.ellipse([cx - face_r * 0.85, hood_cy - face_r * 0.75,
                    cx + face_r * 0.85, hood_cy + face_r * 0.8], fill=(5, 3, 12))
    # rim light on the hood / shoulder (side the light comes from)
    dr.arc([cx - hood_r, hood_cy - hood_r * 1.15,
            cx + hood_r, hood_cy + hood_r * 0.9],
           start=200, end=330, fill=rim, width=max(2, int(3 * scale)))
    dr.line([cx + shoulder_w / 2 - 2, top_y + 48 * scale,
             cx + hem_w / 2 - 4, gy - 4], fill=rim, width=max(1, int(2 * scale)))
    # staff with glowing orb held high, clear of the hood
    if staff:
        sx = cx + (76 if facing != "side" else 70) * scale
        orb_r = 13 * scale
        oy = top_y - 30 * scale
        dr.line([sx, oy, sx, gy - 2], fill=(52, 40, 70),
                width=max(2, int(4 * scale)))
        dr.ellipse([sx - orb_r, oy - orb_r, sx + orb_r, oy + orb_r],
                   fill=(255, 214, 120))
    return top_y


def draw_pyramid(dr, cx, base_y, w, h, left_col, right_col):
    apex = (cx, base_y - h)
    dr.polygon([apex, (cx - w / 2, base_y), (cx, base_y)], fill=left_col)
    dr.polygon([apex, (cx + w / 2, base_y), (cx, base_y)], fill=right_col)
    dr.line([apex, (cx - w / 2, base_y)], fill=CHROME_HI, width=2)
    dr.line([apex, (cx + w / 2, base_y)], fill=(200, 220, 255), width=1)


def draw_crystal(dr, cx, cy, s, tilt, c1, c2):
    pts_top = (cx, cy - s)
    pts_r = (cx + s * 0.45, cy)
    pts_b = (cx, cy + s)
    pts_l = (cx - s * 0.45, cy)
    dr.polygon([pts_top, pts_r, pts_b], fill=c1)
    dr.polygon([pts_top, pts_l, pts_b], fill=c2)
    dr.line([pts_top, pts_b], fill=CHROME_HI, width=1)


def draw_planet(img, cx, cy, r, ring=True):
    """Chrome-ringed planet disc with airbrushed bands."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # disc: horizontal bands
    for i in range(int(2 * r)):
        y = cy - r + i
        tt = i / (2 * r)
        col = lerp(MAGENTA, GOLD, abs(tt - 0.5) * 1.6)
        col = lerp(col, (90, 40, 160), tt * 0.35)
        d.line([cx - r, y, cx + r, y], fill=col + (255,))
    # round mask
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    layer.putalpha(ImageChops.multiply(layer.split()[3], mask))
    img.paste(layer, (0, 0), layer)
    if ring:
        d2 = ImageDraw.Draw(img)
        for k in range(7):
            rr = r * (1.25 + k * 0.045)
            col = lerp(CHROME_HI, CYAN, k / 6)
            d2.ellipse([cx - rr, cy - rr * 0.30, cx + rr, cy + rr * 0.30],
                       outline=col, width=3)
    return img


def ground(img, y0, top_col, bot_col):
    """Reflective floor gradient from y0 to bottom."""
    arr = np.asarray(img).astype(np.float32)
    h = H - y0
    for c in range(3):
        arr[y0:, :, c] = np.linspace(top_col[c], bot_col[c], h)[:, None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def horizon_glow(img, y, color, width=90):
    layer = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rectangle([0, y - width // 2, W, y + width // 2], fill=color)
    layer = layer.filter(ImageFilter.GaussianBlur(width // 2))
    return ImageChops.screen(img, layer)


# ---------------------------------------------------------------- shots
# Precomputed per-shot scenery
SHOT_SCENERY = {}


def scenery(idx):
    if idx in SHOT_SCENERY:
        return SHOT_SCENERY[idx]
    if idx == 0:
        sky = nebula_base(11, [(0.5, 0.30, 0.34, MAGENTA, 0.85),
                               (0.22, 0.16, 0.22, (120, 60, 220), 0.8),
                               (0.8, 0.55, 0.26, TEAL, 0.55),
                               (0.62, 0.10, 0.16, GOLD, 0.5)])
        pts = stars_layer(11, 460)
    elif idx == 1:
        sky = nebula_base(22, [(0.3, 0.2, 0.3, (150, 50, 200), 0.7),
                               (0.75, 0.35, 0.28, MAGENTA, 0.6),
                               (0.55, 0.12, 0.18, CYAN, 0.45)])
        pts = stars_layer(22, 380)
    elif idx == 2:
        sky = nebula_base(33, [(0.5, 0.45, 0.4, MAGENTA, 0.9),
                               (0.5, 0.45, 0.2, GOLD, 0.7),
                               (0.15, 0.15, 0.2, VIOLET, 0.6)])
        pts = stars_layer(33, 300)
    elif idx == 3:
        sky = nebula_base(44, [(0.25, 0.25, 0.26, (140, 60, 210), 0.75),
                               (0.8, 0.2, 0.24, CYAN, 0.5),
                               (0.5, 0.6, 0.3, MAGENTA, 0.5)])
        pts = stars_layer(44, 420)
    elif idx == 4:
        sky = nebula_base(55, [(0.5, 0.4, 0.38, (200, 60, 190), 0.9),
                               (0.5, 0.4, 0.18, GOLD, 0.8),
                               (0.2, 0.1, 0.2, VIOLET, 0.6)])
        pts = stars_layer(55, 320)
    elif idx == 5:
        sky = nebula_base(66, [(0.35, 0.3, 0.3, TEAL, 0.6),
                               (0.7, 0.25, 0.28, MAGENTA, 0.75),
                               (0.5, 0.7, 0.26, GOLD, 0.5)])
        pts = stars_layer(66, 400)
    elif idx == 6:
        sky = nebula_base(77, [(0.5, 0.3, 0.36, MAGENTA, 0.8),
                               (0.2, 0.12, 0.2, (120, 70, 230), 0.7),
                               (0.85, 0.6, 0.24, TEAL, 0.5)])
        pts = stars_layer(77, 480)
    else:
        sky = nebula_base(88, [(0.5, 0.42, 0.36, MAGENTA, 0.95),
                               (0.5, 0.42, 0.18, GOLD, 0.75),
                               (0.2, 0.15, 0.22, VIOLET, 0.7),
                               (0.85, 0.2, 0.18, CYAN, 0.5)])
        pts = stars_layer(88, 360)
    SHOT_SCENERY[idx] = (sky, pts)
    return SHOT_SCENERY[idx]


def base_frame(idx, t):
    """Sky + stars, with a slow drift (roll) for camera motion."""
    sky, pts = scenery(idx)
    drift = int(t * 2.2)
    arr = np.roll(sky, drift, axis=1)
    # gentle brightness breathing
    pulse = 1.0 + 0.05 * math.sin(t * 0.9 + idx)
    img = Image.fromarray(np.clip(arr * pulse, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    draw_stars(d, pts, t)
    return img


def shot0(t, f):
    # Opening hook: traveller centre, back to camera, huge planet + rings.
    img = base_frame(0, t)
    img = draw_planet(img, W // 2, 330, 210)
    img = horizon_glow(img, 700, (120, 40, 140), 110)
    img = ground(img, 700, (30, 12, 52), (8, 5, 20))
    d = ImageDraw.Draw(img)
    # chrome ring on the floor, reflecting the planet
    for k in range(5):
        rr = 150 + k * 16
        d.ellipse([W // 2 - rr, 700 - rr * 0.22, W // 2 + rr, 700 + rr * 0.22],
                  outline=lerp(CHROME_HI, CYAN, k / 4), width=2)
    # sigil faint in the sky
    sig = draw_sigil(180, t * 12, (255, 120, 210), (255, 190, 120))
    img.paste(sig, (W - 210, 90), sig)
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W // 2 - 60, 250, W // 2 + 60, 410], fill=(90, 30, 90))
    img = glow_paste(img, glow, 40)
    # backlight halo so the dark cloak separates from the dark floor
    halo = Image.new("RGB", (W, H), (0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.ellipse([W // 2 - 110, 480, W // 2 + 110, 860], fill=(70, 30, 100))
    img = glow_paste(img, halo, 50)
    d = ImageDraw.Draw(img)
    draw_traveller(d, W // 2, 830, 1.2, t, facing="back", staff=True)
    return img


def shot1(t, f):
    # Chrome pyramid plain, traveller walking left->right.
    img = base_frame(1, t)
    img = horizon_glow(img, 640, (140, 50, 130), 100)
    img = ground(img, 640, (34, 14, 58), (10, 6, 24))
    d = ImageDraw.Draw(img)
    draw_pyramid(d, 110, 660, 220, 260, (150, 90, 190), (70, 40, 110))
    draw_pyramid(d, 430, 660, 280, 330, (170, 100, 200), (80, 45, 120))
    draw_pyramid(d, 300, 620, 150, 190, (120, 80, 170), (60, 35, 95))
    # chrome monolith slab, shaded
    for s in range(10):
        x0 = 470 + s * 35 // 10
        x1 = 470 + (s + 1) * 35 // 10
        col = lerp((205, 215, 245), (90, 95, 135), s / 9)
        d.rectangle([x0, 300, x1, 640], fill=col)
    d.line([470, 300, 470, 640], fill=CHROME_HI, width=3)
    d.line([505, 300, 505, 640], fill=(60, 65, 100), width=2)
    # walking traveller: x drifts across the frame
    x = 90 + f * 360
    draw_traveller(d, int(x), 800, 0.95, t, facing="side", staff=True)
    return img


def shot2(t, f):
    # Sigil close-up: giant rotating sigil, hand reaching from below.
    img = base_frame(2, t)
    d = ImageDraw.Draw(img)
    # big sigil centre, slowly rotating + pulsing
    size = 640 + int(24 * math.sin(t * 1.4))
    sig = draw_sigil(size, t * 18, (255, 130, 215), (255, 200, 110), spokes=12)
    img.paste(sig, ((W - size) // 2, 130), sig)
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W // 2 - 150, 200, W // 2 + 150, 650], fill=(110, 40, 100))
    img = glow_paste(img, glow, 60)
    d = ImageDraw.Draw(img)
    # reaching hand + forearm from bottom edge: open palm, fingers spread,
    # reaching up toward the sigil
    hx = W // 2 + int(24 * math.sin(t * 0.8))
    hy = 940 - int(60 * f)
    skin = (238, 205, 185)
    # forearm / sleeve
    d.polygon([(hx - 52, 960), (hx + 52, 960), (hx + 30, hy + 90),
               (hx - 30, hy + 90)], fill=(26, 18, 52))
    # palm
    d.ellipse([hx - 34, hy, hx + 34, hy + 62], fill=skin)
    # five spread fingers
    for k, (dx, ln, tilt) in enumerate([(-30, 52, -28), (-16, 66, -12),
                                        (0, 72, 0), (16, 64, 12), (30, 48, 26)]):
        fx = hx + dx
        fy = hy + 4
        ex = fx + tilt * 0.7
        ey = fy - ln
        d.line([fx, fy, ex, ey], fill=skin, width=13)
        d.ellipse([ex - 7, ey - 7, ex + 7, ey + 7], fill=skin)
    # small traveller silhouette at the bottom corner, looking up
    draw_traveller(d, 92, 940, 0.55, t, facing="back", staff=False)
    return img


def shot3(t, f):
    # Floating chrome monoliths; traveller small at their base.
    img = base_frame(3, t)
    img = horizon_glow(img, 660, (120, 45, 140), 110)
    img = ground(img, 660, (28, 12, 50), (8, 5, 20))
    d = ImageDraw.Draw(img)
    # floating slabs bobbing gently, chrome-shaded with a vertical gradient
    for (x, y, w, h, ph) in [(90, 300, 70, 260, 0.0), (250, 210, 84, 330, 1.3),
                             (410, 330, 64, 230, 2.6)]:
        yy = y + int(12 * math.sin(t * 0.9 + ph))
        for s in range(12):
            x0 = x + s * w // 12
            x1 = x + (s + 1) * w // 12
            col = lerp((205, 215, 245), (85, 90, 130), s / 11)
            d.rectangle([x0, yy, x1, yy + h], fill=col)
        d.polygon([(x, yy), (x + w, yy), (x + w * 0.7, yy - 18), (x + w * 0.3, yy - 18)],
                  fill=(215, 228, 252))
        d.line([x, yy, x, yy + h], fill=CHROME_HI, width=3)
        d.line([x + w, yy, x + w, yy + h], fill=(60, 65, 100), width=2)
        # glow underneath
        d.ellipse([x - 10, yy + h - 6, x + w + 10, yy + h + 26],
                  outline=(255, 120, 200), width=2)
    # small sigil between slabs
    sig = draw_sigil(150, -t * 15, (120, 230, 255), (255, 190, 120))
    img.paste(sig, (W // 2 - 75, 430), sig)
    d = ImageDraw.Draw(img)
    draw_traveller(d, W // 2, 830, 0.8, t, facing="back", staff=True)
    return img


def shot4(t, f):
    # Portal: concentric rings opening, traveller stepping toward the light.
    img = base_frame(4, t)
    d = ImageDraw.Draw(img)
    cx, cy = W // 2, 430
    # rings expand with f
    for k in range(6):
        rr = 40 + k * 46 + f * 26
        alpha = max(0, 255 - k * 38)
        col = lerp(GOLD, MAGENTA, k / 5)
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col, width=4)
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gr = 90 + int(f * 60)
    gd.ellipse([cx - gr, cy - gr, cx + gr, cy + gr], fill=(150, 70, 120))
    img = glow_paste(img, glow, 55)
    img = ground(img, 720, (32, 13, 55), (9, 5, 22))
    d = ImageDraw.Draw(img)
    # light path on the floor
    d.polygon([(cx - 90, 960), (cx + 90, 960), (cx + 40, 720), (cx - 40, 720)],
              fill=(120, 50, 110))
    # traveller walks toward the portal (grows slightly, moves up)
    ty = 880 - int(f * 70)
    sc = 0.85 + f * 0.18
    draw_traveller(d, cx, ty, sc, t, facing="back", staff=True)
    return img


def shot5(t, f):
    # Crystal field: floating crystals orbit the traveller.
    img = base_frame(5, t)
    img = horizon_glow(img, 660, (110, 60, 140), 100)
    img = ground(img, 660, (30, 14, 54), (9, 5, 22))
    d = ImageDraw.Draw(img)
    # crystals at various depths, slow orbit around centre
    for k, (ox, oy, s, ph, sp) in enumerate([
            (-170, -160, 62, 0.0, 0.5), (150, -200, 78, 1.2, 0.4),
            (-120, -40, 46, 2.1, 0.7), (190, -60, 54, 3.0, 0.6),
            (0, -260, 88, 4.0, 0.35), (-210, -240, 42, 5.1, 0.8)]):
        a = ph + t * sp * 0.35
        x = W // 2 + ox * math.cos(a * 0.4) - oy * 0.12 * math.sin(a)
        y = 560 + oy + int(14 * math.sin(t * 1.1 + ph))
        c1 = lerp(CYAN, MAGENTA, (k % 3) / 2)
        c2 = lerp((60, 60, 120), (150, 60, 160), (k % 3) / 2)
        draw_crystal(d, int(x), int(y), s, a, c1, c2)
    draw_traveller(d, W // 2, 840, 1.0, t, facing="back", staff=True,
                   rim=GOLD)
    # sparkles
    for k in range(14):
        a = k * 0.45 + t * 0.6
        x = W // 2 + int(190 * math.cos(a))
        y = 620 + int(150 * math.sin(a * 1.3))
        d.line([x - 5, y, x + 5, y], fill=(255, 230, 150), width=2)
        d.line([x, y - 5, x, y + 5], fill=(255, 230, 150), width=2)
    return img


def shot6(t, f):
    # Cliff edge under a giant ringed planet; traveller small, looking up.
    img = base_frame(6, t)
    img = draw_planet(img, W // 2, 300, 165)
    img = horizon_glow(img, 700, (130, 45, 135), 110)
    d = ImageDraw.Draw(img)
    # cliff: dark angular rock
    d.polygon([(0, 960), (0, 760), (180, 700), (330, 730), (430, 690),
               (540, 720), (540, 960)], fill=(14, 9, 30))
    d.line([(0, 760), (180, 700), (330, 730), (430, 690), (540, 720)],
           fill=(120, 80, 150), width=3)
    # sigils in the sky
    sig = draw_sigil(120, t * 10, (255, 120, 210), (255, 190, 120))
    img.paste(sig, (60, 120), sig)
    sig2 = draw_sigil(90, -t * 14, (120, 230, 255), (255, 190, 120))
    img.paste(sig2, (400, 420), sig2)
    d = ImageDraw.Draw(img)
    draw_traveller(d, 300, 760, 0.85, t, facing="back", staff=True)
    return img


def shot7(t, f):
    # Closing: traveller turns to camera — glowing eyes, chest sigil,
    # nebula swirl and chrome ring behind. The face we remember.
    img = base_frame(7, t)
    img = draw_planet(img, W // 2, 250, 150)
    # big slow sigil halo behind the traveller
    sig = draw_sigil(520, t * 8, (255, 130, 215), (255, 200, 110), spokes=12)
    img.paste(sig, ((W - 520) // 2, 300), sig)
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W // 2 - 170, 380, W // 2 + 170, 800], fill=(120, 40, 105))
    img = glow_paste(img, glow, 60)
    img = ground(img, 760, (32, 13, 56), (9, 5, 22))
    d = ImageDraw.Draw(img)
    # chrome ring on the floor
    for k in range(4):
        rr = 130 + k * 15
        d.ellipse([W // 2 - rr, 760 - rr * 0.2, W // 2 + rr, 760 + rr * 0.2],
                  outline=lerp(CHROME_HI, GOLD, k / 3), width=2)
    # traveller facing camera, larger
    top = draw_traveller(d, W // 2, 900, 1.25, t, facing="front", staff=True,
                         rim=GOLD)
    # glowing chest sigil
    cs = 54 + int(6 * math.sin(t * 2.0))
    csig = draw_sigil(cs, -t * 20, (255, 200, 110), (255, 220, 140), spokes=8)
    img.paste(csig, (W // 2 - cs // 2, int(top + 150)), csig)
    return img


SHOTS = [shot0, shot1, shot2, shot3, shot4, shot5, shot6, shot7]


def render_frame(n):
    t_global = n / FPS
    idx = min(7, int(t_global // SHOT_LEN))
    t = t_global - idx * SHOT_LEN
    f = t / SHOT_LEN
    return SHOTS[idx](t, f).convert("RGB")


def main():
    if not os.path.exists(AUDIO):
        print("audio.wav missing — run gen_audio.py first", file=sys.stderr)
        sys.exit(1)
    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-",
        "-i", AUDIO,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19",
        "-preset", "medium",
        "-c:a", "aac", "-b:a", "128k",
        "-shortest", "-movflags", "+faststart",
        OUT,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for n in range(NFRAMES):
            frame = render_frame(n)
            proc.stdin.write(frame.tobytes())
            if n % 150 == 0:
                print(f"frame {n}/{NFRAMES} ({n / FPS:.0f}s)", flush=True)
    finally:
        proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        print("ffmpeg failed", rc, file=sys.stderr)
        sys.exit(1)
    print("wrote", OUT, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
