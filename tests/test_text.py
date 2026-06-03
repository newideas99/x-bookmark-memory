from x_bookmark_memory.text import build_embedding_text, normalize_tweet_text, public_tweet_url


def test_note_tweet_text_wins() -> None:
    tweet = {"text": "short", "note_tweet": {"text": "long form"}}
    assert normalize_tweet_text(tweet) == "long form"


def test_build_embedding_text_includes_metadata() -> None:
    tweet = {
        "text": "Saved idea",
        "entities": {"urls": [{"expanded_url": "https://example.com"}]},
    }
    text = build_embedding_text(
        tweet,
        author={"name": "Ada", "username": "ada"},
        folder_names=["Ideas"],
        media=[{"alt_text": "screenshot of a workflow"}],
    )
    assert "Saved idea" in text
    assert "Ada @ada" in text
    assert "https://example.com" in text
    assert "Ideas" in text
    assert "screenshot of a workflow" in text


def test_public_tweet_url_falls_back_without_author() -> None:
    assert public_tweet_url(None, "123") == "https://x.com/i/web/status/123"
