"""Native Windows alerts; no game content is included in the payload."""

import winreg
from functools import cache

from winrt.windows.data.xml.dom import XmlDocument
from winrt.windows.ui.notifications import (
    NotificationSetting,
    ToastNotification,
    ToastNotificationManager,
)

APP_ID = "WXQNotify.Desktop"
APP_NAME = "万象棋提醒"


@cache
def _register() -> None:
    path = rf"Software\Classes\AppUserModelId\{APP_ID}"
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE
    ) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)


def notify(*, test: bool = False) -> None:
    """Submit a local toast, or raise RuntimeError if Windows rejects it."""
    title = "测试通知" if test else "王者万象棋有未读消息"
    body = "Windows 桌面通知正常。" if test else "请切回游戏查看聊天。"
    try:
        _register()
        notifier = ToastNotificationManager.create_toast_notifier(APP_ID)
        try:
            enabled = notifier.setting == NotificationSetting.ENABLED
        except OSError as exc:
            # A new sender may have no settings until its first toast.
            if exc.winerror != -2147023728:  # HRESULT_FROM_WIN32(ERROR_NOT_FOUND)
                raise
            enabled = True
        if not enabled:
            raise RuntimeError(
                f"通知已禁用，请检查 Windows 设置 > 系统 > 通知 > {APP_NAME}。"
            )
        document = XmlDocument()
        document.load_xml(
            '<toast><visual><binding template="ToastGeneric">'
            f"<text>{title}</text><text>{body}</text>"
            "</binding></visual></toast>"
        )
        notifier.show(ToastNotification(document))
    except OSError as exc:
        raise RuntimeError(f"无法发送 Windows 通知：{exc}") from exc
