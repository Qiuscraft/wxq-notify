"""Combine new cards with debounced changes to the unread badge."""


class BadgeLatch:
    def __init__(self) -> None:
        self._seen = 0
        self._clear = 0
        self._handled = False
        self._next_alert = float("-inf")
        self._last_card = float("-inf")
        self._digits = None
        self._candidate = None

    def update(
        self,
        visible: bool | None,
        *,
        foreground: bool,
        now: float,
        digits: int | None = None,
        new_card: bool = False,
    ) -> bool:
        """Return whether to notify. Pass monotonic seconds and None for lost frames."""
        self._seen = self._seen + 1 if visible is True else 0
        self._clear = self._clear + 1 if visible is False else 0
        if self._clear >= 3:
            self._handled = False
            self._digits = None

        # A fresh card is a distinct event even while the badge stays lit.
        # Absorb the corresponding count transition a few frames later.
        if new_card:
            self._last_card = now
            self._handled = True
            self._digits = digits
            self._candidate = None
            return not foreground
        if now - self._last_card < 2 and visible:
            self._handled = True
            self._digits = digits
            return False

        if digits is None:
            self._candidate = None
        elif (
            self._handled
            and self._digits is not None
            and (digits ^ self._digits).bit_count() > 4
        ):
            if (
                self._candidate is not None
                and (digits ^ self._candidate).bit_count() <= 4
            ):
                self._digits = digits
                self._candidate = None
                return not foreground
            self._candidate = digits
        else:
            self._candidate = None
            self._digits = digits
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
