from datetime import UTC, datetime

from x_bookmark_memory.timeparse import parse_time, to_unix_seconds


def test_parse_date_defaults_to_start_of_day() -> None:
    assert parse_time("2026-06-02") == datetime(2026, 6, 2, tzinfo=UTC)


def test_parse_date_end_of_day() -> None:
    parsed = parse_time("2026-06-02", end_of_day=True)
    assert parsed is not None
    assert parsed.hour == 23
    assert parsed.minute == 59


def test_to_unix_seconds_accepts_iso_z() -> None:
    assert to_unix_seconds("1970-01-01T00:00:05Z") == 5
