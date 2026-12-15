import pytest
from PIL import Image, ImageDraw

from wxq_notify.detect import Sample, inspect_frame
from wxq_notify.latch import BadgeLatch


def lobby(badge=None):
    im = Image.new("RGB", (2560, 1334), "#466391")
    draw = ImageDraw.Draw(im)
    draw.rectangle((574, 1263, 610, 1288), "#dce5ff")
    for x in [582, 592, 602]:
        draw.ellipse((x - 2, 1272, x + 2, 1276), "#466391")
    if badge:
        draw.ellipse((601, 1251, 619, 1269), badge)
    return im


@pytest.mark.parametrize("size", [(2560, 1334), (1920, 1000), (1280, 667), (1024, 534)])
@pytest.mark.parametrize("badge", [None, "#ffde35", "#fe414a"])
def test_lobby(size, badge):
    assert inspect_frame(lobby(badge).resize(size)).visible is bool(badge)


def test_no_anchor_or_whole_warm_scene():
    assert inspect_frame(Image.new("RGB", (1280, 720), "#fbd644")).visible is None
    im = lobby()
    ImageDraw.Draw(im).rectangle((445, 1220, 530, 1290), "#ffde35")
    assert inspect_frame(im).visible is False


def test_sample_is_local_and_scales(tmp_path):
    im = lobby("orange")
    sample = Sample.pick(im, 610, 1260)
    path = tmp_path / "sample.json"
    sample.save(path)
    assert Sample.load(path) == sample
    assert inspect_frame(im.resize((1280, 667)), sample).visible
    assert not inspect_frame(lobby(), sample).visible
    assert inspect_frame(Image.new("RGB", im.size), sample).visible is None


def test_three_dots_without_bubble_do_not_trigger():
    im = Image.new("RGB", (1280, 667), "#436697")
    draw = ImageDraw.Draw(im)
    for x in [291, 296, 301]:
        draw.rectangle((x - 1, 636, x + 1, 638), "black")
    draw.ellipse((300, 626, 310, 636), "red")
    assert inspect_frame(im).visible is None


def test_detection_to_alert():
    idle, unread = [inspect_frame(lobby(c)).visible for c in (None, "gold")]
    frames = [idle, unread, unread, None, unread, idle, idle, idle, unread, unread]
    latch = BadgeLatch()
    assert [
        i for i, v in enumerate(frames) if latch.update(v, foreground=False, now=i * 2)
    ] == [2, 9]
