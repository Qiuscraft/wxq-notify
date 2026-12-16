from unittest.mock import Mock

from PIL import Image

from wxq_notify import ocr


def test_card_text(monkeypatch):
    engine = Mock()
    engine.recognize_async.return_value.get.side_effect = [
        Mock(text="“今 天 一 起 玩 吗”"),
        Mock(text="测 试 棋 友"),
    ]
    monkeypatch.setattr(ocr, "_engine", lambda: engine)
    assert ocr.message_text(Image.new("RGB", (220, 62))) == "测试棋友：今天一起玩吗"


def test_ocr_not_installed_or_failed(monkeypatch):
    monkeypatch.setattr(ocr, "_engine", lambda: None)
    card = Image.new("RGB", (220, 62))
    assert not ocr.message_text(card)
    monkeypatch.setattr(ocr, "_engine", Mock(side_effect=OSError()))
    assert not ocr.message_text(card)
