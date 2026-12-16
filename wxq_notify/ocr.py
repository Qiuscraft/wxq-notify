"""Local-only recognition of the two text rows on a message card."""

import re
from functools import cache

from PIL import Image, ImageChops, ImageOps
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter


@cache
def _engine():
    return OcrEngine.try_create_from_language(Language("zh-Hans-CN"))


def _line(engine, gray: Image.Image) -> str:
    image = ImageOps.expand(
        gray.resize((gray.width * 3, gray.height * 3), Image.Resampling.LANCZOS),
        24,
        fill=255,
    )
    with DataWriter() as writer:
        writer.write_bytes(image.tobytes())
        with SoftwareBitmap.create_copy_from_buffer(
            writer.detach_buffer(), BitmapPixelFormat.GRAY8, *image.size
        ) as bitmap:
            text = engine.recognize_async(bitmap).get().text
    # WinRT inserts a space between every pair of Chinese characters.
    return re.sub(r"(?<=[^\x00-\x7f]) +| +(?=[^\x00-\x7f])", "", text).strip()


def message_text(card: Image.Image) -> str:
    try:
        engine = _engine()
        if engine is None:
            return ""
        card = card.resize((220, 62), Image.Resampling.LANCZOS)
        # Cyan text on a dark translucent panel: remove the scene behind it.
        body = card.crop((0, 31, 220, 62))
        r, _, b = body.split()
        ink = ImageChops.darker(b, ImageChops.subtract(b, r, scale=0.40, offset=50))
        text = _line(engine, ink.point(lambda v: (215 - v) * 3)).strip(' "“”')
        if not text:
            return ""
        name = card.crop((36, 0, 220, 31)).convert("L")
        sender = _line(engine, name.point(lambda v: (193 - v) * 3)).strip()
        return f"{sender}：{text}" if sender else text
    except (OSError, RuntimeError, ValueError):
        return ""
