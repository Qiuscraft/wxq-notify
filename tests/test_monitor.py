from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw

from wxq_notify import app, capture
from wxq_notify.detect import Sample


@pytest.mark.parametrize("hwnd", [None, 42])
def test_missing_or_minimized_closes_capture(monkeypatch, hwnd):
    cap = capture.Capture()
    cap.hwnd = 42
    monkeypatch.setattr(capture, "game_window", lambda: hwnd)
    monkeypatch.setattr(capture, "user32", Mock(IsIconic=Mock(return_value=True)))
    with pytest.raises(OSError, match="最小化" if hwnd else "启动"):
        cap.read()
    assert cap.hwnd is None


def test_monitor_loop(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "CONFIG", tmp_path / "sample.json")
    monkeypatch.setattr(app, "notify", Mock())
    root = app.tk.Tk()
    root.withdraw()
    monitor = app.Monitor(root)
    root.after_cancel(monitor.timer)
    monkeypatch.setattr(root, "after", Mock())
    idle = Image.new("RGB", (1280, 720), "#305070")
    unread = idle.copy()
    ImageDraw.Draw(unread).ellipse((390, 642, 410, 662), fill="gold")
    monitor.configure(Sample.pick(unread, 400, 652))
    cap = monitor.capture = Mock(foreground=False)
    cap.read.side_effect = [idle, unread, None, unread, OSError("重连"), unread, unread]
    for _ in range(7):
        monitor.poll()
    cap.close.assert_called_once()
    app.notify.assert_called_once_with(test=False)
    assert monitor.sent == 1
    monitor.pause()
    monitor.poll()
    assert cap.read.call_count == 7
    assert monitor.latest is None
    monitor.configure(None)
    assert not app.CONFIG.exists()
    monitor.close()
