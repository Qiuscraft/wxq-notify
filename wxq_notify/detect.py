"""Pixel-only badge detection. All coordinates refer to the game client."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from PIL import Image

Box = tuple[int, int, int, int]


@dataclass(frozen=True)
class Sample:
    x: float
    y: float
    rgb: tuple[int, int, int]

    def __post_init__(self):
        if not (0 <= self.x < 1 and 0 <= self.y < 1):
            raise ValueError("坐标无效")
        if len(self.rgb) != 3 or not all(
            type(v) is int and 0 <= v <= 255 for v in self.rgb
        ):
            raise ValueError("颜色无效")

    @classmethod
    def pick(cls, image: Image.Image, x: int, y: int):
        return cls(x / image.width, y / image.height, image.getpixel((x, y)))

    @classmethod
    def load(cls, path: Path):
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(data["x"], data["y"], tuple(data["rgb"]))

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self)), encoding="utf-8")


@dataclass(frozen=True)
class Reading:
    visible: bool | None
    preview: Box
    targets: tuple[Box, ...]


def _bubble(image: Image.Image) -> tuple[int, int] | None:
    # Locate the three dark dots of the lobby speech bubble along the
    # bottom toolbar. Its distance from the left scales with UI size.
    w, h = image.size
    left, right = round(h * 0.29), min(w, round(h * 0.65))
    top = h - round(h * 0.085)
    if right - left < 32:
        return None
    pixels = image.crop((left, top, right, h)).convert("L").load()
    best, position = 0, None
    for x in range(16, right - left - 16):
        cx = x + left
        gap = max(3, round(cx / 62))
        edge = round(gap * 2.3)
        if x < edge or x + edge >= right - left:
            continue
        dy = max(2, round(gap * 0.57))
        cy = h - top - round(cx * 0.1)
        for y in range(max(dy, cy - 5), min(h - top - dy, cy + 6)):
            mid = pixels[x, y]
            if mid > 208 or pixels[x, y - dy] < mid + 20:
                continue
            contrast = [
                (pixels[i, y - dy] + pixels[i, y + dy]) / 2 - pixels[i, y]
                for i in (x - gap, x, x + gap)
            ]
            if min(contrast) < 18:
                continue
            # Text and other dotted shapes don't have the solid bubble body.
            body = [pixels[x + i, y + dy] for i in (-gap, -gap // 2, 0, gap // 2, gap)]
            if min(body) < 115 or max(body) - min(body) > 64:
                continue
            if min(pixels[x + i, y] for i in (-gap // 2, gap // 2)) < mid + 15:
                continue
            outside = min(pixels[x - edge, y + dy], pixels[x + edge, y + dy])
            if outside > sum(body) / 5 - 18:
                continue
            score = sum(contrast) + min(contrast) - abs(cx / h - 0.444) * 240
            if score > max(116, best):
                best, position = score, (cx, top + y)
    return position


def _warm_badge(tile: Image.Image) -> bool:
    # Compare a fixed-size patch across resolutions. Reject broad warm scenery.
    patch = tile.resize((44, 32), Image.Resampling.BILINEAR)
    count = 0
    for r, g, b in patch.get_flattened_data():
        if r >= 195 and (
            (r - g > 65 and r - b > 48) or (g > 145 and r - b > 70 and r >= g - 6)
        ):
            count += 1
    return 20 <= count <= 860


def inspect_frame(image: Image.Image, sample: Sample | None = None) -> Reading:
    w, h = image.size
    if sample:
        x, y = round(sample.x * w), round(sample.y * h)
        d = max(4, round(h * 0.006))
        box = x - d, y - d, x + d, y + d
        preview = x - 16 * d, y - 6 * d, x + 16 * d, y + 6 * d
        tile = image.crop(box)
        if not tile.getbbox():
            return Reading(None, preview, (box,))
        matches = sum(
            all(abs(a - b) <= 38 for a, b in zip(color, sample.rgb))
            for color in tile.get_flattened_data()
        )
        return Reading(
            matches >= max(5, 0.12 * tile.width * tile.height), preview, (box,)
        )

    anchor = _bubble(image)
    x, y = anchor or (round(0.444 * h), round(0.955 * h))
    scale = x / 592

    def region(a, b, c, d):
        return (
            x + round(a * scale),
            y + round(b * scale),
            x + round(c * scale),
            y + round(d * scale),
        )

    preview = region(-205, -55, 51, 41)
    if not anchor:
        return Reading(None, preview, ())
    # Avoid the scrolling chat text to the right of the bubble.
    targets = (region(-130, -40, -71, 3), region(-6, -40, 37, -1))
    return Reading(
        any(_warm_badge(image.crop(box)) for box in targets), preview, targets
    )
