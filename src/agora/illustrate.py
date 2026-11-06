"""An engraved-style illustration of a post's scene, for when no photo fits.

A wrong photo is worse than none, so when the picture search finds nothing
that names the brand or the scene, Nora draws the scene instead: fine ink
outlines and hatching on warm paper, in the brand's colours, the way an
editorial plate is cut. The scene is assembled in code from the post's own
words (a queue, a price board, a clock, a phone, a meal, a cup, a football,
a bag, a counter); no model is involved and nothing in it is a fact (no
prices, no logos, no text).

:func:`illustrate` returns a 1080x1350 PNG.
"""

from __future__ import annotations

import io
import math
import re
from collections.abc import Callable

from PIL import Image, ImageChops, ImageDraw

W, H = 1080, 1350
PAPER = (246, 240, 226)
INK = (34, 38, 48)

# Words in the post that call for each drawn element, most specific first.
_ELEMENTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("queue", re.compile(r"queue|line up|lining|waiting|wait\b|crowd|busy", re.I)),
    ("board", re.compile(r"price|menu|deal|value|cost|cheap|afford|budget|\$|£|€", re.I)),
    ("clock", re.compile(r"minute|hour|clock|time|quick|fast|break|late|morning|night", re.I)),
    ("phone", re.compile(r"app|phone|order|mobile|deliver|tap|online|notification", re.I)),
    ("meal", re.compile(r"burger|meal|fries|lunch|dinner|food|eat|box|bite|snack", re.I)),
    ("cup", re.compile(r"coffee|drink|\bcup\b|soda|cola|shake|\btea\b|\bcan\b|bottle", re.I)),
    ("ball", re.compile(r"football|soccer|match|five-a-side|game|team|training|pitch", re.I)),
    ("bag", re.compile(r"bag|takeaway|take-away|to go|shopping|grocer", re.I)),
)


def _rgb(hex_colour: str | None, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    match = re.fullmatch(r"#?([0-9a-fA-F]{6})", (hex_colour or "").strip())
    if not match:
        return fallback
    n = int(match.group(1), 16)
    return (n >> 16, (n >> 8) & 255, n & 255)


def pick_elements(text: str, limit: int = 3) -> list[str]:
    """The elements a post's words call for, in a fixed order; a meal when none do."""
    found = [name for name, pattern in _ELEMENTS if pattern.search(text or "")]
    return (found or ["meal", "counter"])[:limit]


class _Plate:
    """A canvas with hatching helpers."""

    def __init__(self, brand: tuple[int, int, int], second: tuple[int, int, int]) -> None:
        self.img = Image.new("RGB", (W, H), PAPER)
        self.draw = ImageDraw.Draw(self.img)
        self.brand = brand
        self.second = second

    def hatch(
        self,
        shape: Callable[[ImageDraw.ImageDraw], None],
        colour: tuple[int, int, int],
        gap: int = 9,
        angle: float = 45,
        width: int = 2,
    ) -> None:
        """Fill the area ``shape`` draws with parallel lines in ``colour``."""
        mask = Image.new("L", (W, H), 0)
        shape(ImageDraw.Draw(mask))
        lines = Image.new("L", (W, H), 0)
        ld = ImageDraw.Draw(lines)
        dx, dy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        span = W + H
        for offset in range(-span, span, gap):
            # A line through (offset * normal) along the hatch direction.
            cx, cy = W / 2 - dy * offset, H / 2 + dx * offset
            ld.line(
                [(cx - dx * span, cy - dy * span), (cx + dx * span, cy + dy * span)],
                fill=255,
                width=width,
            )
        self.img.paste(colour, (0, 0), ImageChops.multiply(mask, lines))

    def solid(
        self, shape: Callable[[ImageDraw.ImageDraw], None], colour: tuple[int, int, int]
    ) -> None:
        mask = Image.new("L", (W, H), 0)
        shape(ImageDraw.Draw(mask))
        self.img.paste(colour, (0, 0), mask)


# ------------------------------------------------------------------ elements


def _person(p: _Plate, x: float, y: float, s: float, coat: tuple[int, int, int]) -> None:
    """A standing figure seen from behind, feet at (x, y), height about 520*s."""
    head_r = 46 * s
    body = (x - 70 * s, y - 430 * s, x + 70 * s, y - 170 * s)
    legs = (x - 52 * s, y - 190 * s, x + 52 * s, y)
    p.hatch(lambda d: d.rounded_rectangle(legs, radius=18 * s, fill=255), INK, 7, 90, 2)
    p.hatch(lambda d: d.rounded_rectangle(body, radius=50 * s, fill=255), coat, 8, 60, 3)
    p.draw.rounded_rectangle(body, radius=50 * s, outline=INK, width=3)
    p.draw.rounded_rectangle(legs, radius=18 * s, outline=INK, width=3)
    p.draw.line([(x, y - 190 * s), (x, y)], fill=PAPER, width=max(2, int(6 * s)))
    hy = y - 430 * s - head_r * 0.85
    p.hatch(
        lambda d: d.ellipse((x - head_r, hy - head_r, x + head_r, hy + head_r), fill=255),
        INK,
        6,
        120,
        2,
    )
    p.draw.ellipse((x - head_r, hy - head_r, x + head_r, hy + head_r), outline=INK, width=3)


def _queue(p: _Plate, box: tuple[float, float, float, float]) -> None:
    x0, y0, x1, y1 = box
    steps = 4
    for i in range(steps):
        t = i / (steps - 1)
        scale = 0.82 - 0.32 * t
        x = x0 + (x1 - x0) * (0.12 + 0.7 * t)
        y = y1 - (y1 - y0) * 0.22 * t
        coat = p.brand if i == 0 else (INK if i % 2 else p.second)
        _person(p, x, y, scale, coat)


def _board(p: _Plate, box: tuple[float, float, float, float]) -> None:
    x0, y0, x1, y1 = box
    p.hatch(lambda d: d.rectangle(box, fill=255), INK, 6, 0, 2)
    p.draw.rectangle(box, outline=INK, width=5)
    head = (x0, y0, x1, y0 + (y1 - y0) * 0.2)
    p.solid(lambda d: d.rectangle(head, fill=255), p.brand)
    p.draw.rectangle(head, outline=INK, width=5)
    rows = 4
    for i in range(rows):
        ry = y0 + (y1 - y0) * (0.32 + 0.16 * i)
        p.draw.line([(x0 + 40, ry), (x0 + (x1 - x0) * 0.62, ry)], fill=PAPER, width=8)
        tag = (x1 - 150, ry - 22, x1 - 40, ry + 22)
        p.solid(lambda d, t=tag: d.rounded_rectangle(t, radius=10, fill=255), p.second)
        p.draw.rounded_rectangle(tag, radius=10, outline=PAPER, width=3)


def _clock(p: _Plate, box: tuple[float, float, float, float]) -> None:
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    r = min(x1 - x0, y1 - y0) / 2
    p.hatch(lambda d: d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255), p.second, 10, 30, 2)
    p.solid(
        lambda d: d.ellipse((cx - r * 0.8, cy - r * 0.8, cx + r * 0.8, cy + r * 0.8), fill=255),
        PAPER,
    )
    p.draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=INK, width=6)
    p.draw.ellipse((cx - r * 0.8, cy - r * 0.8, cx + r * 0.8, cy + r * 0.8), outline=INK, width=3)
    for i in range(12):
        a = i * math.pi / 6
        inner = r * (0.62 if i % 3 == 0 else 0.7)
        p.draw.line(
            [
                (cx + math.cos(a) * inner, cy + math.sin(a) * inner),
                (cx + math.cos(a) * r * 0.76, cy + math.sin(a) * r * 0.76),
            ],
            fill=INK,
            width=5 if i % 3 == 0 else 3,
        )
    p.draw.line([(cx, cy), (cx + r * 0.45, cy - r * 0.2)], fill=INK, width=8)
    p.draw.line([(cx, cy), (cx - r * 0.1, cy - r * 0.6)], fill=p.brand, width=6)
    p.draw.ellipse((cx - 10, cy - 10, cx + 10, cy + 10), fill=INK)


def _phone(p: _Plate, box: tuple[float, float, float, float]) -> None:
    x0, y0, x1, y1 = box
    p.solid(lambda d: d.rounded_rectangle(box, radius=48, fill=255), INK)
    screen = (x0 + 18, y0 + 50, x1 - 18, y1 - 50)
    p.solid(lambda d: d.rounded_rectangle(screen, radius=20, fill=255), PAPER)
    sx0, sy0, sx1, sy1 = screen
    for i in range(3):
        ry = sy0 + 40 + i * (sy1 - sy0) * 0.2
        item = (sx0 + 24, ry, sx1 - 24, ry + (sy1 - sy0) * 0.14)
        p.hatch(lambda d, it=item: d.rounded_rectangle(it, radius=12, fill=255), INK, 7, 0, 2)
        p.draw.rounded_rectangle(item, radius=12, outline=INK, width=3)
    button = (sx0 + 24, sy1 - 110, sx1 - 24, sy1 - 40)
    p.solid(lambda d: d.rounded_rectangle(button, radius=30, fill=255), p.brand)


def _meal(p: _Plate, box: tuple[float, float, float, float]) -> None:
    x0, y0, x1, y1 = box
    w = x1 - x0
    tray = (x0, y1 - 40, x1, y1)
    p.hatch(lambda d: d.rounded_rectangle(tray, radius=14, fill=255), INK, 6, 0, 2)
    p.draw.rounded_rectangle(tray, radius=14, outline=INK, width=4)
    # Clamshell box.
    base = [
        (x0 + w * 0.05, y1 - 40),
        (x0 + w * 0.55, y1 - 40),
        (x0 + w * 0.5, y1 - 190),
        (x0 + w * 0.1, y1 - 190),
    ]
    p.solid(lambda d: d.polygon(base, fill=255), p.second)
    p.draw.polygon(base, outline=INK, width=4)
    # The lid's flat edge sits on the box's top edge.
    lid = (x0 + w * 0.08, y1 - 280, x0 + w * 0.52, y1 - 100)
    p.hatch(lambda d: d.chord(lid, 180, 360, fill=255), p.brand, 8, 135, 3)
    p.draw.chord(lid, 180, 360, outline=INK, width=4)
    # Fries carton.
    carton = [
        (x0 + w * 0.66, y1 - 40),
        (x0 + w * 0.94, y1 - 40),
        (x0 + w * 0.98, y1 - 230),
        (x0 + w * 0.62, y1 - 230),
    ]
    for i in range(7):
        fx = x0 + w * (0.65 + i * 0.045)
        p.solid(
            lambda d, fx=fx, i=i: d.rectangle(
                (fx, y1 - 300 - (i % 3) * 22, fx + 18, y1 - 200), fill=255
            ),
            p.second,
        )
        p.draw.rectangle((fx, y1 - 300 - (i % 3) * 22, fx + 18, y1 - 200), outline=INK, width=2)
    p.solid(lambda d: d.polygon(carton, fill=255), p.brand)
    p.draw.polygon(carton, outline=INK, width=4)


def _cup(p: _Plate, box: tuple[float, float, float, float]) -> None:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    top_y = y0 + 0.14 * h

    def edge(y: float) -> tuple[float, float]:
        t = (y - top_y) / (y1 - top_y)
        return x0 + w * (0.15 + 0.1 * t), x1 - w * (0.15 + 0.1 * t)

    body = [
        (*[edge(top_y)[0]], top_y),
        (edge(top_y)[1], top_y),
        (edge(y1)[1], y1),
        (edge(y1)[0], y1),
    ]
    p.hatch(lambda d: d.polygon(body, fill=255), INK, 7, 90, 2)
    b0, b1 = top_y + 0.25 * h, top_y + 0.45 * h
    band = [(edge(b0)[0], b0), (edge(b0)[1], b0), (edge(b1)[1], b1), (edge(b1)[0], b1)]
    p.solid(lambda d: d.polygon(band, fill=255), p.brand)
    p.draw.polygon(body, outline=INK, width=4)
    lid = (x0 + w * 0.1, y0 + 0.07 * h, x1 - w * 0.1, top_y)
    p.solid(lambda d: d.rounded_rectangle(lid, radius=14, fill=255), p.second)
    p.draw.rounded_rectangle(lid, radius=14, outline=INK, width=4)
    p.draw.line([(x0 + w * 0.55, y0 + 0.07 * h), (x0 + w * 0.7, y0)], fill=INK, width=12)


def _ball(p: _Plate, box: tuple[float, float, float, float]) -> None:
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    r = min(x1 - x0, y1 - y0) / 2
    p.solid(lambda d: d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255), PAPER)

    def pentagon(px: float, py: float, pr: float) -> list[tuple[float, float]]:
        return [
            (px + math.cos(a) * pr, py + math.sin(a) * pr)
            for a in (math.radians(-90 + 72 * k) for k in range(5))
        ]

    centre = pentagon(cx, cy, r * 0.3)
    p.solid(lambda d: d.polygon(centre, fill=255), INK)
    for k in range(5):
        a = math.radians(-90 + 72 * k)
        px, py = cx + math.cos(a) * r * 0.72, cy + math.sin(a) * r * 0.72
        p.hatch(
            lambda d, px=px, py=py: d.polygon(pentagon(px, py, r * 0.2), fill=255), INK, 6, 45, 3
        )
        p.draw.line(
            [centre[k], (cx + math.cos(a) * r * 0.6, cy + math.sin(a) * r * 0.6)], fill=INK, width=4
        )
    p.draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=INK, width=6)


def _bag(p: _Plate, box: tuple[float, float, float, float]) -> None:
    x0, y0, x1, y1 = box
    w = x1 - x0
    body = (x0 + w * 0.1, y0 + 120, x1 - w * 0.1, y1)
    p.hatch(lambda d: d.rectangle(body, fill=255), p.second, 9, 90, 2)
    p.draw.rectangle(body, outline=INK, width=4)
    fold = (x0 + w * 0.1, y0 + 120, x1 - w * 0.1, y0 + 180)
    p.solid(lambda d: d.rectangle(fold, fill=255), p.brand)
    p.draw.rectangle(fold, outline=INK, width=4)
    p.draw.arc((x0 + w * 0.3, y0 + 30, x1 - w * 0.3, y0 + 200), 180, 360, fill=INK, width=8)


def _counter(p: _Plate, box: tuple[float, float, float, float]) -> None:
    x0, y0, x1, y1 = box
    top = (x0, y0, x1, y0 + 40)
    front = (x0 + 20, y0 + 40, x1 - 20, y1)
    p.hatch(lambda d: d.rectangle(front, fill=255), INK, 8, 90, 2)
    p.solid(lambda d: d.rectangle(top, fill=255), p.brand)
    p.draw.rectangle(front, outline=INK, width=4)
    p.draw.rectangle(top, outline=INK, width=4)
    till = (x1 - 260, y0 - 150, x1 - 80, y0)
    p.solid(lambda d: d.rectangle(till, fill=255), PAPER)
    p.draw.rectangle(till, outline=INK, width=4)
    p.hatch(
        lambda d: d.rectangle((till[0] + 20, till[1] + 20, till[2] - 20, till[1] + 80), fill=255),
        INK,
        5,
        0,
        2,
    )


_DRAW = {
    "queue": _queue,
    "board": _board,
    "clock": _clock,
    "phone": _phone,
    "meal": _meal,
    "cup": _cup,
    "ball": _ball,
    "bag": _bag,
    "counter": _counter,
}

# Where each element sits: wall pieces up high, things on the floor or table low.
_HIGH = {"board", "clock"}


def illustrate(text: str, brand_hex: str | None = None, second_hex: str | None = None) -> bytes:
    """Draw the scene the post's words describe; returns PNG bytes."""
    brand = _rgb(brand_hex, (29, 63, 110))
    second = _rgb(second_hex, (214, 170, 72))
    p = _Plate(brand, second)
    # Wall and floor: fine horizontal rules above, perspective lines below.
    # The floor sits high: the post's words are laid over the lower part.
    floor_y = 700
    p.hatch(lambda d: d.rectangle((0, 0, W, floor_y), fill=255), (226, 216, 194), 14, 0, 1)
    for i in range(-8, 9):
        p.draw.line(
            [(W / 2 + i * 40, floor_y), (W / 2 + i * 260, H)], fill=(214, 202, 178), width=2
        )
    p.draw.line([(0, floor_y), (W, floor_y)], fill=INK, width=3)

    elements = pick_elements(text)
    high = [e for e in elements if e in _HIGH]
    low = [e for e in elements if e not in _HIGH]
    for i, name in enumerate(high[:2]):
        width = 460 if name == "board" else 300
        x0 = (W - width) / 2 if len(high) == 1 else (120 if i == 0 else W - width - 120)
        y0 = 90 if name == "board" else 110
        height = 300 if name == "board" else 260
        _DRAW[name](p, (x0, y0, x0 + width, y0 + height))
    if "queue" in low:
        _queue(p, (80, floor_y - 200, W - 120, floor_y + 290))
        low.remove("queue")
    slots = {
        1: [(W * 0.3, W * 0.72)],
        2: [(W * 0.12, W * 0.48), (W * 0.54, W * 0.9)],
    }.get(len(low), [(W * 0.06, W * 0.36), (W * 0.38, W * 0.62), (W * 0.66, W * 0.94)])
    for (sx0, sx1), name in zip(slots, low, strict=False):
        size = sx1 - sx0
        y1 = floor_y + 160
        tall = 1.25 if name in {"cup", "phone", "bag"} else 0.9
        _DRAW[name](p, (sx0, y1 - size * tall, sx1, y1))
    # A thin plate border, as on a printed engraving.
    p.draw.rectangle((24, 24, W - 24, H - 24), outline=INK, width=2)
    out = io.BytesIO()
    p.img.save(out, format="PNG", optimize=True)
    return out.getvalue()
