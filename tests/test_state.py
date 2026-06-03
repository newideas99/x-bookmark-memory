from x_bookmark_memory.models import BookmarkRecord
from x_bookmark_memory.state import StateStore


def test_state_round_trips_bookmark(tmp_path) -> None:
    store = StateStore(tmp_path / "state.db")
    record = BookmarkRecord(
        tweet_id="123",
        url="https://x.com/i/web/status/123",
        text="hello",
        embedding_text="Post: hello",
        tweet_created_at="2026-01-01T00:00:00Z",
        tweet_created_ts=1767225600,
        author_id="1",
        author_username="ada",
        author_name="Ada",
        first_seen_bookmarked_at="2026-06-01T00:00:00Z",
        first_seen_bookmarked_ts=1780272000,
        last_seen_bookmarked_at="2026-06-01T00:00:00Z",
        last_seen_bookmarked_ts=1780272000,
        folder_ids=["10"],
        folder_names=["Ideas"],
        raw={"tweet": {"id": "123"}},
    )
    try:
        store.upsert_bookmarks([record], {"123": "00000000-0000-0000-0000-000000000123"})
        row = store.get_bookmark("123")
    finally:
        store.close()

    assert row is not None
    assert row["author_username"] == "ada"
    assert row["folder_names"] == ["Ideas"]
    assert row["raw"]["tweet"]["id"] == "123"
