from datetime import timedelta


PERIOD_SECONDS = {
    "7d": 7 * 24 * 60 * 60,
    "3d": 3 * 24 * 60 * 60,
}


def get_period_bounds(period, now):
    if period in PERIOD_SECONDS:
        end_ts = int(now.timestamp())
        return end_ts - PERIOD_SECONDS[period], end_ts

    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "today":
        return int(today_start.timestamp()), int(now.timestamp())
    if period == "yesterday":
        yesterday_start = today_start - timedelta(days=1)
        return int(yesterday_start.timestamp()), int(today_start.timestamp())
    raise ValueError(f"Unknown statistics period: {period}")


def calculate_period_durations(start_ts, end_ts, events):
    """Return seconds with power on, off, and known during the requested period."""
    ordered = sorted(
        ((ts, state) for ts, state in events if ts <= end_ts),
        key=lambda event: event[0],
    )
    previous = [event for event in ordered if event[0] <= start_ts]

    if previous:
        state = previous[-1][1]
        cursor = start_ts
        changes = [event for event in ordered if event[0] > start_ts]
    else:
        state = None
        cursor = None
        changes = [event for event in ordered if event[0] >= start_ts]

    on_seconds = 0
    off_seconds = 0
    for ts, new_state in changes:
        if cursor is not None:
            duration = ts - cursor
            if state:
                on_seconds += duration
            else:
                off_seconds += duration
        cursor = ts
        state = new_state

    if cursor is not None:
        duration = end_ts - cursor
        if state:
            on_seconds += duration
        else:
            off_seconds += duration

    return on_seconds, off_seconds, on_seconds + off_seconds
