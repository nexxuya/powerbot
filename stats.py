def calculate_weekly_durations(start_ts, end_ts, events):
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
