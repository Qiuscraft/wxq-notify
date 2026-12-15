"""Capture only the WXQ game window, never the desktop or a launcher."""

import ctypes as ct
from contextlib import ExitStack
from ctypes.wintypes import HWND, POINT, RECT
from datetime import timedelta
from time import monotonic

from PIL import Image
from winrt.windows.graphics.capture import Direct3D11CaptureFramePool
from winrt.windows.graphics.capture.interop import create_for_window
from winrt.windows.graphics.directx import DirectXPixelFormat
from winrt.windows.graphics.directx.direct3d11.interop import create_direct3d11_device
from winrt.windows.graphics.imaging import SoftwareBitmap
from winrt.windows.storage.streams import Buffer

user32 = ct.windll.user32
user32.FindWindowW.restype = HWND
user32.GetForegroundWindow.restype = HWND
FORMAT = DirectXPixelFormat.B8_G8_R8_A8_UINT_NORMALIZED


def enable_dpi_awareness() -> None:
    user32.SetProcessDpiAwarenessContext(ct.c_void_p(-4))


def game_window() -> int | None:
    return user32.FindWindowW("UnityWndClass", "王者万象棋")


def _client_box(hwnd: int, size: tuple[int, int]) -> tuple[int, int, int, int]:
    bounds, client, origin = RECT(), RECT(), POINT()
    # WGC includes the title bar and visible borders, not the resize shadow.
    hr = ct.windll.dwmapi.DwmGetWindowAttribute(
        hwnd,
        9,
        ct.byref(bounds),
        ct.sizeof(bounds),  # DWMWA_EXTENDED_FRAME_BOUNDS
    )
    if (
        hr
        or not user32.GetClientRect(hwnd, ct.byref(client))
        or not user32.ClientToScreen(hwnd, ct.byref(origin))
    ):
        raise OSError("无法获取游戏窗口尺寸")
    if (client.right, client.bottom) == size:
        return 0, 0, *size
    x, y = origin.x - bounds.left, origin.y - bounds.top
    right, bottom = x + client.right, y + client.bottom
    if x < 0 or y < 0 or right > size[0] or bottom > size[1]:
        raise OSError("游戏窗口尺寸正在变化")
    return x, y, right, bottom


class Capture:
    def __init__(self):
        self.hwnd = None
        self._resources = ExitStack()
        self._buffer = None
        self._last_frame = 0.0

    def close(self) -> None:
        self.hwnd = None
        self._buffer = None
        self._resources.close()

    def _open(self, hwnd: int) -> None:
        self.close()
        with ExitStack() as stack:
            item = create_for_window(hwnd)
            device = stack.enter_context(create_direct3d11_device())
            self._pool = stack.enter_context(
                Direct3D11CaptureFramePool.create_free_threaded(
                    device, FORMAT, 2, item.size
                )
            )
            session = stack.enter_context(self._pool.create_capture_session(item))
            try:
                session.is_cursor_capture_enabled = False
                session.min_update_interval = timedelta(milliseconds=400)
            except (AttributeError, OSError):
                pass  # Optional on older Windows builds.
            session.start_capture()
            self._size = (item.size.width, item.size.height)
            self._resources = stack.pop_all()
        self.hwnd = hwnd
        self._last_frame = monotonic()

    @property
    def foreground(self) -> bool:
        return bool(self.hwnd and user32.GetForegroundWindow() == self.hwnd)

    def read(self) -> Image.Image | None:
        """None: no new frame yet. OSError: unavailable; retry on the next poll."""
        hwnd = game_window()
        if not hwnd or not user32.IsWindowVisible(hwnd):
            self.close()
            raise OSError("等待王者万象棋启动")
        if user32.IsIconic(hwnd):
            self.close()
            raise OSError("游戏已最小化，还原后自动继续")
        if hwnd != self.hwnd:
            self._open(hwnd)
        frame = self._pool.try_get_next_frame()
        if frame is None:
            if monotonic() - self._last_frame > 6:
                raise OSError("画面未刷新，正在重连")
            return None

        with frame:
            size = frame.content_size.width, frame.content_size.height
            if size != self._size or min(size) < 100:
                raise OSError("游戏窗口尺寸正在变化")
            box = _client_box(hwnd, size)
            with SoftwareBitmap.create_copy_from_surface_async(
                frame.surface
            ).get() as bitmap:
                if self._buffer is None:
                    self._buffer = Buffer(4 * size[0] * size[1])
                bitmap.copy_to_buffer(self._buffer)
                image = Image.frombytes(
                    "RGB", size, memoryview(self._buffer), "raw", "BGRX"
                )
        self._last_frame = monotonic()
        return image.crop(box)
