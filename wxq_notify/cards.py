"""Recognize the top-right private message stack without reading its text."""

from PIL import Image, ImageChops


def _is_card(corner: Image.Image, x: int, y: int) -> bool:
    # The X button center is about five button radii from the right edge.
    radius = (corner.width - x) / 5
    arrow = x + round(2.44 * radius)
    d = round(0.58 * radius)
    pixels = corner.load()
    if max(pixels[x, y - d]) > 152 or max(pixels[x, y + d]) > 152:
        return False
    for offset in (-d, d):
        r, g, b = pixels[arrow + offset, y]
        if b < 110 or b - r < 58 or b - g < 24:
            return False

    # Look for white strokes on both buttons, allowing for antialiasing.
    def strokes(cx, points):
        return sum(
            any(
                min(pixels[cx + round(dx * radius) + i, y + round(dy * radius) + j])
                >= 171
                for i in range(-2, 3)
                for j in range(-2, 3)
            )
            for dx, dy in points
        )

    if strokes(x, [(i, j) for i in (-0.3, 0.3) for j in (-0.3, 0.3)]) < 3:
        return False
    if strokes(arrow, [(-0.1, -0.34), (0.18, 0), (-0.1, 0.34)]) < 2:
        return False

    # A small fraction of the message line must be light blue, not a solid fill.
    line = corner.crop((x - round(9.6 * radius), y + 2, x - round(radius), y + d * 2))
    count = sum(
        r > 95 and g - r >= 16 and b - g >= 10 and b >= 168
        for r, g, b in line.get_flattened_data()
    )
    return 0.003 * line.width * line.height <= count <= 0.42 * line.width * line.height


def find_cards(image: Image.Image) -> list[tuple[int, int, int, int]]:
    """Return name + message boxes in original client pixels, top to bottom."""
    w, h = image.size
    scale = h / 991
    if h < 240 or w < h * 0.6:
        return []
    corner = image.crop((w - round(500 * scale), 0, w, round(360 * scale)))
    corner = corner.resize((500, 360), Image.Resampling.BILINEAR).convert("RGB")
    pixels = corner.load()
    rows = []
    y = 24
    while y < 320:
        for x in range(337, 405):
            if min(pixels[x, y]) >= 175 and _is_card(corner, x, y):
                # Center the X using its white strokes before extrapolating
                # the card width, so a few pixels' offset doesn't crop letters.
                d = round((corner.width - x) * 0.13)
                patch = corner.crop((x - d, y - d, x + d + 1, y + d + 1))
                l, t, r, b = (
                    patch.convert("L").point(lambda v: 255 if v >= 162 else 0).getbbox()
                )
                cx = x - d + (l + r - 1) / 2
                cy = y - d + (t + b - 1) / 2
                unit = (corner.width - cx) / 126
                rows.append(
                    (
                        w - round(372 * unit * scale),
                        max(0, round((cy - 31 * unit) * scale)),
                        w - round(152 * unit * scale),
                        round((cy + 31 * unit) * scale),
                    )
                )
                y += round(62 * unit)
                break
        else:
            y += 1
    return rows


def _signature(card: Image.Image) -> int:
    """Compact mask of the cyan message strokes, independent of stack position."""
    card = card.resize((220, 62), Image.Resampling.BILINEAR)
    r, _, b = card.crop((0, 31, 220, 62)).split()
    mask = ImageChops.darker(
        b.point(lambda v: 255 if v >= 160 else 0),
        ImageChops.subtract(b, r).point(lambda v: 255 if v >= 40 else 0),
    )
    box = mask.getbbox()
    if not box:
        return 0
    # Align translated text without stretching short messages to full width.
    aligned = Image.new("L", mask.size)
    aligned.paste(mask.crop(box))
    small = aligned.resize((73, 10), Image.Resampling.BILINEAR)
    return int.from_bytes(
        small.point(lambda v: 255 if v >= 62 else 0, mode="1").tobytes()
    )


def _similar(a: int, b: int) -> bool:
    return (a ^ b).bit_count() <= (a | b).bit_count() * 0.24


class CardTracker:
    """Match visible rows one-to-one as old cards slide up and expire."""

    def __init__(self):
        self._recent: list[tuple[int, float]] = []

    def new_cards(self, cards: list[Image.Image], now: float) -> list[Image.Image]:
        previous = [(key, t) for key, t in self._recent if now - t < 2.5]
        current = []
        fresh = []
        for card in cards:
            key = _signature(card)
            for index, (old, _) in enumerate(previous):
                if _similar(key, old):
                    previous.pop(index)
                    break
            else:
                fresh.append(card)
            current.append((key, now))
        self._recent = current + previous
        return fresh
