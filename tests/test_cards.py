import pytest
from PIL import Image, ImageDraw

from wxq_notify.cards import CardTracker, find_cards


def stack(count, *, ui=1.0, missing=None):
    image = Image.new("RGB", (1920, 991), "#ebd2ae")
    draw = ImageDraw.Draw(image)
    for row in range(count):
        y = 48 + row * 85

        def p(x, dy, y=y):
            return (1920 - round(x * ui), round((y + dy) * ui))

        draw.rectangle([p(400, -38), p(34, 38)], "#584850")
        draw.ellipse([p(151, -25), p(101, 25)], "#343743")
        draw.ellipse([p(90, -25), p(40, 25)], "#335cc5")
        if missing != "cross":
            for dy in (-10, 10):
                draw.line([p(136, dy), p(116, -dy)], "white", width=2)
        if missing != "arrow":
            draw.line([p(69, -11), p(60, 0), p(69, 11)], "white", width=2)
        if missing != "message":
            for offset in range(0, 120, 10):
                draw.rectangle([p(356 - offset, 7), p(354 - offset, 21)], "#a6cffa")
    return image


@pytest.mark.parametrize("ui", [0.8, 1, 1.22])
@pytest.mark.parametrize("height", [540, 991, 1440])
def test_cards_detected_in_order(ui, height):
    w = round(height * 1920 / 991)
    result = find_cards(stack(3, ui=ui).resize((w, height)))
    assert len(result) == 3
    for row, box in enumerate(result):
        ratio = ui * height / 991
        expected = (
            w - 372 * ratio,
            (17 + 85 * row) * ratio,
            w - 152 * ratio,
            (79 + 85 * row) * ratio,
        )
        assert box == pytest.approx(expected, abs=max(4, height / 220))


@pytest.mark.parametrize("missing", ["cross", "arrow", "message"])
def test_incomplete_cards_ignored(missing):
    assert not find_cards(stack(1, missing=missing))


def test_blue_backdrop_is_not_a_card():
    assert not find_cards(Image.new("RGB", (1280, 720), "#335cc5"))


def test_card_stack_shift_and_repeat():
    tracker = CardTracker()
    im = stack(1)
    card = im.crop(find_cards(im)[0])
    other = card.copy()
    ImageDraw.Draw(other).rectangle((50, 34, 135, 60), fill="#584850")
    assert tracker.new_cards([card], 0) == [card]
    assert tracker.new_cards([card, other], 0.5) == [other]
    assert not tracker.new_cards([other], 1)
    assert not tracker.new_cards([], 1.5)
    assert not tracker.new_cards([other], 2)
    assert tracker.new_cards([other, other], 2.5) == [other]
    assert tracker.new_cards([other], 6) == [other]
