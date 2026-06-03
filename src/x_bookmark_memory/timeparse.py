from __future__ import annotations

from datetime import UTC, datetime, time


def now_utc() -> datetime:
    return datetime.now(UTC)


def isoformat_z(value: datetime | None = None) -> str:
    value = value or now_utc()
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def parse_time(value: str | None, *, end_of_day: bool = False) -> datetime | None:
    if not value:
        return None
    raw = value.strip()
    if not raw:
        return None

    if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
        day = datetime.fromisoformat(raw).date()
        return datetime.combine(day, time.max if end_of_day else time.min, tzinfo=UTC)

    normalized = raw.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def to_unix_seconds(value: datetime | str | None) -> int | None:
    if value is None:
        return None
    parsed = parse_time(value) if isinstance(value, str) else value
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return int(parsed.astimezone(UTC).timestamp())
