"""Small helpers for Server-Sent Events formatting."""


def format_event(event: str, data: str | None = None) -> str:
    lines = [f"event: {event}"]
    if data is not None:
        data_lines = str(data).splitlines() or [""]
        lines.extend(f"data: {line}" for line in data_lines)
    return "\n".join(lines) + "\n\n"
