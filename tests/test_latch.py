from wxq_notify.latch import BadgeLatch


def test_rejects_flicker_and_lost_frames():
    latch = BadgeLatch()
    frames = [True, False, True, None, True, True, True]
    alerts = [
        t
        for t, frame in enumerate(frames)
        if latch.update(frame, foreground=False, now=t)
    ]
    assert alerts == [5]


def test_needs_three_consecutive_clear_frames_to_rearm():
    latch = BadgeLatch()
    frames = [True, True, False, False, None, False, True, True]
    frames += [False, False, False, True, True]
    alerts = [
        t
        for t, frame in enumerate(frames)
        if latch.update(frame, foreground=False, now=t * 10)
    ]
    assert alerts == [1, 12]


def test_cooldown_delays_a_new_badge_until_expiry():
    latch = BadgeLatch()
    frames = [True, True, False, False, False] + [True] * 9
    alerts = [
        t
        for t, frame in enumerate(frames)
        if latch.update(frame, foreground=False, now=t)
    ]
    assert alerts == [1, 11]


def test_foreground_badge_is_handled_but_does_not_start_cooldown():
    latch = BadgeLatch()
    frames = [True, True, True, True, False, False, False, True, True]
    alerts = [
        t
        for t, frame in enumerate(frames)
        if latch.update(frame, foreground=t < 2, now=t)
    ]
    assert alerts == [8]


def test_new_cards_win_over_badge_and_cooldown():
    latch = BadgeLatch()
    assert latch.update(True, digits=60, new_card=True, now=0, foreground=False)
    assert not latch.update(True, digits=254, now=0.6, foreground=False)
    assert latch.update(True, digits=254, new_card=True, now=1, foreground=False)
    assert not latch.update(True, digits=1, now=1.5, foreground=False)
    assert not latch.update(True, digits=1, now=4, foreground=False)
    assert not latch.update(True, digits=1, new_card=True, now=5, foreground=True)
    assert not latch.update(True, digits=1, now=6, foreground=False)


def test_stable_count_change_without_card():
    latch = BadgeLatch()
    masks = [255, 255, 254, 512, 255, 512, 512, 512]
    assert [
        t
        for t, d in enumerate(masks)
        if latch.update(True, digits=d, foreground=False, now=t)
    ] == [1, 6]
