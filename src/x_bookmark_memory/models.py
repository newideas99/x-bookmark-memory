from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BookmarkRecord:
    tweet_id: str
    url: str
    text: str
    embedding_text: str
    tweet_created_at: str | None
    tweet_created_ts: int | None
    author_id: str | None
    author_username: str | None
    author_name: str | None
    first_seen_bookmarked_at: str
    first_seen_bookmarked_ts: int
    last_seen_bookmarked_at: str
    last_seen_bookmarked_ts: int
    folder_ids: list[str] = field(default_factory=list)
    folder_names: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    def payload(self) -> dict[str, Any]:
        return {
            "source_type": "x_bookmark",
            "tweet_id": self.tweet_id,
            "url": self.url,
            "text": self.text,
            "embedding_text": self.embedding_text,
            "tweet_created_at": self.tweet_created_at,
            "tweet_created_ts": self.tweet_created_ts,
            "author_id": self.author_id,
            "author_username": self.author_username,
            "author_name": self.author_name,
            "first_seen_bookmarked_at": self.first_seen_bookmarked_at,
            "first_seen_bookmarked_ts": self.first_seen_bookmarked_ts,
            "last_seen_bookmarked_at": self.last_seen_bookmarked_at,
            "last_seen_bookmarked_ts": self.last_seen_bookmarked_ts,
            "folder_ids": self.folder_ids,
            "folder_names": self.folder_names,
            "raw": self.raw,
        }


@dataclass(frozen=True)
class SearchHit:
    tweet_id: str
    score: float | None
    url: str
    text: str
    author_username: str | None
    author_name: str | None
    tweet_created_at: str | None
    first_seen_bookmarked_at: str | None
    folder_names: list[str]
    payload: dict[str, Any]
