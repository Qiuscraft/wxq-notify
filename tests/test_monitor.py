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


@pytest.fixture(scope="module")
def desktop():
    root = app.tk.Tk()
    root.withdraw()
    yield root
    root.destroy()


def test_monitor_loop(monkeypatch, tmp_path, desktop):
    monkeypatch.setattr(app, "CONFIG", tmp_path / "sample.json")
    monkeypatch.setattr(app, "notify", Mock())
    root = app.tk.Toplevel(desktop)
    root.withdraw()
    monitor = app.Monitor(root)
    monitor.screen.set(True)
    monitor.change_mode()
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
    app.notify.assert_called_once_with(test=False, message="")
    assert monitor.sent == 1
    monitor.pause()
    monitor.poll()
    assert cap.read.call_count == 7
    assert monitor.latest is None
    monitor.configure(None)
    assert not app.CONFIG.exists()
    monitor.close()


def test_card_notification_and_privacy(monkeypatch, tmp_path, desktop):
    monkeypatch.setattr(app, "CONFIG", tmp_path / "sample.json")
    monkeypatch.setattr(app, "notify", Mock())
    monkeypatch.setattr(app, "message_text", Mock(return_value="测试棋友：你好"))
    monkeypatch.setattr(app, "find_cards", lambda image: [(0, 0, 220, 62)])
    root = app.tk.Toplevel(desktop)
    root.withdraw()
    monitor = app.Monitor(root)
    monitor.capture = Mock(foreground=False)
    image = Image.new("RGB", (1280, 720), "#434c51")
    monitor.display(image)
    monitor.display(image)
    app.notify.assert_called_once_with(test=False, message="测试棋友：你好")
    monitor.details.set(False)
    monitor.screen.set(True)
    monitor.save_options()
    monitor.close()
    root = app.tk.Toplevel(desktop)
    root.withdraw()
    monitor = app.Monitor(root)
    assert monitor.screen.get() and not monitor.details.get()
    monitor.capture = Mock(foreground=False)
    monitor.display(image)
    assert app.message_text.call_count == 1
    app.notify.assert_called_with(test=False, message="")
    monitor.close()


def test_minimized_uses_chat_without_touching_window(monkeypatch, tmp_path, desktop):
    monkeypatch.setattr(app, "CONFIG", tmp_path / "sample.json")
    monkeypatch.setattr(app, "notify", Mock())
    monkeypatch.setattr(app, "game_window", lambda: 42)
    monkeypatch.setattr(app, "user32", Mock())
    app.user32.GetForegroundWindow.return_value = 100
    app.user32.IsIconic.return_value = True
    root = app.tk.Toplevel(desktop)
    root.withdraw()
    monitor = app.Monitor(root)
    root.after_cancel(monitor.timer)
    monkeypatch.setattr(root, "after", Mock())
    assert not monitor.screen.get()
    monitor.capture = Mock()
    monitor.chat = Mock(ready=True, retrying=False)
    monitor.chat.poll.side_effect = [["测试棋友：你好"], [], ["前台消息"]]
    monitor.poll()
    monitor.poll()
    assert "最小化" in monitor.status.cget("text")
    app.user32.GetForegroundWindow.return_value = 42
    app.user32.IsIconic.return_value = False
    monitor.poll()
    app.notify.assert_called_once_with(test=False, message="测试棋友：你好")
    monitor.capture.read.assert_not_called()
    app.user32.ShowWindowAsync.assert_not_called()
    app.user32.SetWindowPos.assert_not_called()
    monitor.pause()
    monitor.poll()
    assert monitor.chat.poll.call_count == 3
    monitor.pause()
    assert isinstance(monitor.chat, app.FriendChat)
    monitor.close()
