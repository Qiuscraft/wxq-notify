"""Debounce the chat badge and alert once per unread period."""


class BadgeLatch:
    def __init__(self) -> None:
        self._seen = 0
        self._clear = 0
        self._handled = False
        self._next_alert = float("-inf")

    def update(self, visible: bool | None, *, foreground: bool, now: float) -> bool:
        """Return whether to notify. Pass monotonic seconds and None for lost frames."""
        self._seen = self._seen + 1 if visible is True else 0
        self._clear = self._clear + 1 if visible is False else 0
        if self._clear >= 3:
            self._handled = False
        if self._handled or self._seen < 2:
            return False

        if foreground:
            self._handled = True
            return False
        if now < self._next_alert:
            # Leave the badge pending if it is still visible after cooldown.
            return False

        self._handled = True
        self._next_alert = now + 10
        return True
