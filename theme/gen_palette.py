#!/usr/bin/env python3
"""NotNova Material You palette generator.

Generates Material 3 style tonal palettes from a seed color or a wallpaper image
(OKLab/OKLCH based, with sRGB gamut mapping) and prints a CSS block overriding
the --nn-* variables used by theme/notnova-material.css.

Examples:
    python3 theme/gen_palette.py --seed '#6750A4' > /tmp/palette.css
    python3 theme/gen_palette.py --image ~/wallpaper.jpg --name wallpaper > /tmp/palette.css
    build/build.py --palette /tmp/palette.css
"""
from __future__ import annotations

import argparse
import colorsys
import math
import sys
from pathlib import Path


# --------------------------------------------------------------------------- #
# Color math (Björn Ottosson's OKLab)
# --------------------------------------------------------------------------- #

def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055


def hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) != 6:
        raise ValueError(f"Not a hex color: {hex_color!r}")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]


def rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    r, g, b = (max(0, min(255, round(c * 255))) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def rgb_to_oklab(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    r, g, b = (_srgb_to_linear(c) for c in rgb)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(v) ** (1 / 3), v) for v in (l, m, s))
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b_ = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, a, b_


def oklab_to_linear_srgb(L: float, a: float, b: float) -> tuple[float, float, float]:
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    r = +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    b_ = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return r, g, b_


def _in_gamut(lin: tuple[float, float, float]) -> bool:
    return all(-1e-4 <= c <= 1.0001 for c in lin)


def oklch_to_hex(L: float, C: float, H: float) -> str:
    """OKLCH -> sRGB hex, reducing chroma until the color fits in sRGB."""
    L = max(0.0, min(1.0, L))
    a = C * math.cos(math.radians(H))
    b = C * math.sin(math.radians(H))
    lin = oklab_to_linear_srgb(L, a, b)
    if not _in_gamut(lin):
        lo, hi = 0.0, C
        for _ in range(28):
            mid = (lo + hi) / 2
            lin_mid = oklab_to_linear_srgb(
                L, mid * math.cos(math.radians(H)), mid * math.sin(math.radians(H))
            )
            if _in_gamut(lin_mid):
                lo = mid
            else:
                hi = mid
        lin = oklab_to_linear_srgb(
            L, lo * math.cos(math.radians(H)), lo * math.sin(math.radians(H))
        )
    rgb = tuple(max(0.0, min(1.0, _linear_to_srgb(max(0.0, c)))) for c in lin)
    return rgb_to_hex(rgb)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- #
# Palette construction
# --------------------------------------------------------------------------- #

def pick_seed_from_image(path: str) -> tuple[float, float, float]:
    """Return OKLCH (L, C, H) of a representative vibrant color of an image."""
    from PIL import Image  # Pillow is optional unless --image is used

    img = Image.open(path).convert("RGB")
    img.thumbnail((96, 96))
    pixels = list(img.getdata())

    # Tiny deterministic k-means in OKLab (k=6).
    samples = []
    for r, g, b in pixels[:: max(1, len(pixels) // 1500)]:
        samples.append(rgb_to_oklab((r / 255, g / 255, b / 255)))
    k = min(6, len(samples))
    samples_sorted = sorted(samples, key=lambda c: c[0])
    centers = [
        list(samples_sorted[int((i + 0.5) * len(samples_sorted) / k)])
        for i in range(k)
    ]
    assign = [0] * len(samples)
    for _ in range(12):
        for i, s in enumerate(samples):
            best, bd = 0, 1e9
            for j, c in enumerate(centers):
                d = (s[0] - c[0]) ** 2 + (s[1] - c[1]) ** 2 + (s[2] - c[2]) ** 2
                if d < bd:
                    best, bd = j, d
            assign[i] = best
        for j in range(k):
            members = [samples[i] for i in range(len(samples)) if assign[i] == j]
            if members:
                centers[j] = [
                    sum(m[ch] for m in members) / len(members) for ch in range(3)
                ]

    best_score, best_lch = -1.0, (0.5, 0.12, 300.0)
    total = len(samples)
    for j, (L, a, b) in enumerate(centers):
        weight = sum(1 for x in assign if x == j) / total
        C = math.hypot(a, b)
        H = math.degrees(math.atan2(b, a)) % 360
        # Prefer colorful, mid-light colors — Material You style.
        if not (0.25 < L < 0.85):
            continue
        score = weight * (0.35 + min(C, 0.22))
        if score > best_score:
            best_score, best_lch = score, (L, C, H)
    return best_lch


def build_vars(L: float, C: float, H: float) -> dict[str, tuple[str, str]]:
    """Build light/dark pairs for all --nn-* color variables."""
    C = max(0.06, min(C, 0.2))
    primary, secondary, tertiary = H % 360, H % 360, (H + 60) % 360
    neutral_h = H % 360
    error_h = 27

    def tone(hue: float, chroma: float, t: int) -> str:
        return oklch_to_hex(t / 100.0, chroma, hue)

    def pair(hue: float, chroma: float, lt: int, dt: int) -> tuple[str, str]:
        return tone(hue, chroma, lt), tone(hue, chroma, dt)

    v: dict[str, tuple[str, str]] = {}
    # Accent roles
    v["primary"] = pair(primary, C, 40, 80)
    v["on-primary"] = pair(primary, C, 100, 20)
    v["primary-container"] = pair(primary, C, 90, 30)
    v["on-primary-container"] = pair(primary, C, 10, 90)
    v["secondary"] = pair(secondary, C * 0.42, 40, 80)
    v["on-secondary"] = pair(secondary, C * 0.42, 100, 20)
    v["secondary-container"] = pair(secondary, C * 0.42, 90, 30)
    v["on-secondary-container"] = pair(secondary, C * 0.42, 10, 90)
    v["tertiary"] = pair(tertiary, C * 0.72, 40, 80)
    v["on-tertiary"] = pair(tertiary, C * 0.72, 100, 20)
    v["tertiary-container"] = pair(tertiary, C * 0.72, 90, 30)
    v["on-tertiary-container"] = pair(tertiary, C * 0.72, 10, 90)
    v["error"] = pair(error_h, 0.16, 40, 80)
    v["on-error"] = pair(error_h, 0.16, 100, 20)
    # Neutrals (slightly tinted with the seed hue — the Material You look)
    nC = min(0.022, C * 0.16)
    v["surface"] = pair(neutral_h, nC, 98, 6)
    v["on-surface"] = pair(neutral_h, nC, 10, 90)
    v["surface-variant"] = pair(neutral_h, nC * 1.7, 90, 30)
    v["on-surface-variant"] = pair(neutral_h, nC * 1.7, 30, 80)
    v["surface-container-lowest"] = pair(neutral_h, nC, 100, 4)
    v["surface-container-low"] = pair(neutral_h, nC, 96, 10)
    v["surface-container"] = pair(neutral_h, nC, 94, 12)
    v["surface-container-high"] = pair(neutral_h, nC, 92, 17)
    v["surface-container-highest"] = pair(neutral_h, nC, 90, 22)
    v["outline"] = pair(neutral_h, nC * 1.6, 50, 60)
    v["outline-variant"] = pair(neutral_h, nC * 1.6, 80, 30)
    v["inverse-surface"] = pair(neutral_h, nC, 20, 90)
    v["inverse-on-surface"] = pair(neutral_h, nC, 95, 20)
    v["inverse-primary"] = pair(primary, C, 80, 40)
    return v


def render_css(v: dict[str, tuple[str, str]], name: str) -> str:
    lines = [
        f"/* NotNova Material You palette: {name} (generated by gen_palette.py) */",
        ":root {",
    ]
    for key, (light, dark) in v.items():
        lines.append(f"  --nn-{key}: light-dark({light}, {dark});")
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--seed", help="seed color, e.g. '#6750A4'")
    src.add_argument("--image", help="wallpaper image to extract the seed color from")
    ap.add_argument("--name", help="palette name for the header comment")
    args = ap.parse_args(argv)

    if args.seed:
        L, a, b = rgb_to_oklab(hex_to_rgb(args.seed))
        C, H = math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360
        name = args.name or args.seed
    else:
        L, C, H = pick_seed_from_image(args.image)
        name = args.name or Path(args.image).stem
    # Use the seed's chroma as the primary chroma, clamped to a pleasant range.
    chroma = max(0.09, min(C if args.image or args.seed else 0.14, 0.2))
    if args.seed:
        chroma = max(0.07, min(C, 0.2))
    sys.stdout.write(render_css(build_vars(L, chroma, H), name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
