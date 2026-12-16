from unittest.mock import Mock, PropertyMock
from xml.etree import ElementTree

import pytest

from wxq_notify import toast


@pytest.fixture
def notifier(monkeypatch):
    monkeypatch.setattr(toast, "_register", Mock())
    manager = Mock()
    monkeypatch.setattr(toast, "ToastNotificationManager", manager)
    sender = manager.create_toast_notifier.return_value
    sender.setting = toast.NotificationSetting.ENABLED
    return sender


@pytest.mark.parametrize(
    "test, title", [(True, "测试通知"), (False, "王者万象棋有未读消息")]
)
def test_native_payload(notifier, test, title):
    toast.notify(test=test)
    toast.ToastNotificationManager.create_toast_notifier.assert_called_once_with(
        toast.APP_ID
    )
    notifier.show.assert_called_once()
    notification = notifier.show.call_args.args[0]
    xml = ElementTree.fromstring(notification.content.get_xml())
    assert xml.findtext("./visual/binding[@template='ToastGeneric']/text") == title


def test_new_sender_has_no_settings_yet(notifier):
    type(notifier).setting = PropertyMock(
        side_effect=OSError(22, "not found", None, -2147023728)
    )
    toast.notify()
    notifier.show.assert_called_once()


def test_disabled_notifier(notifier):
    notifier.setting = toast.NotificationSetting.DISABLED_FOR_APPLICATION
    with pytest.raises(RuntimeError, match="通知已禁用"):
        toast.notify()
    notifier.show.assert_not_called()


def test_registration_error(notifier):
    toast._register.side_effect = PermissionError("Access denied")
    with pytest.raises(RuntimeError, match="无法发送 Windows 通知"):
        toast.notify()
    notifier.show.assert_not_called()


def test_message_is_only_text(notifier):
    message = "测试棋友：<text> & 你好\x01"
    toast.notify(message=message)
    notification = notifier.show.call_args.args[0]
    xml = ElementTree.fromstring(notification.content.get_xml())
    lines = xml.findall("./visual/binding/text")
    assert [line.text for line in lines] == ["王者万象棋有未读消息", message[:-1]]
