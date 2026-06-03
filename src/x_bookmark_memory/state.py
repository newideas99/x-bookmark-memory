from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from x_bookmark_memory.auth import TokenSet
from x_bookmark_memory.models import BookmarkRecord
from x_bookmark_memory.timeparse import isoformat_z, now_utc


SCHEMA = """
CREATE TABLE IF NOT EXISTS oauth_tokens (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  access_token TEXT NOT NULL,
  refresh_token TEXT,
  expires_at INTEGER,
  scope TEXT,
  token_type TEXT,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bookmarks (
  tweet_id TEXT PRIMARY KEY,
  url TEXT NOT NULL,
  text TEXT NOT NULL,
  embedding_text TEXT NOT NULL,
  tweet_created_at TEXT,
  tweet_created_ts INTEGER,
  author_id TEXT,
  author_username TEXT,
  author_name TEXT,
  first_seen_bookmarked_at TEXT NOT NULL,
  first_seen_bookmarked_ts INTEGER NOT NULL,
  last_seen_bookmarked_at TEXT NOT NULL,
  last_seen_bookmarked_ts INTEGER NOT NULL,
  removed_seen_at TEXT,
  folder_ids_json TEXT NOT NULL DEFAULT '[]',
  folder_names_json TEXT NOT NULL DEFAULT '[]',
  raw_json TEXT NOT NULL,
  point_id TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bookmarks_first_seen
  ON bookmarks(first_seen_bookmarked_ts);
CREATE INDEX IF NOT EXISTS idx_bookmarks_tweet_created
  ON bookmarks(tweet_created_ts);
CREATE INDEX IF NOT EXISTS idx_bookmarks_author
  ON bookmarks(author_username);

CREATE TABLE IF NOT EXISTS sync_runs (
  id TEXT PRIMARY KEY,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL,
  bookmarks_seen INTEGER NOT NULL DEFAULT 0,
  pages_seen INTEGER NOT NULL DEFAULT 0,
  error TEXT
);
"""


class StateStore:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def get_token(self) -> TokenSet | None:
        row = self._conn.execute("SELECT * FROM oauth_tokens WHERE id = 1").fetchone()
        if row is None:
            return None
        return TokenSet(
            access_token=row["access_token"],
            refresh_token=row["refresh_token"],
            expires_at=row["expires_at"],
            scope=row["scope"],
            token_type=row["token_type"],
        )

    def save_token(self, token: TokenSet) -> None:
        self._conn.execute(
            """
            INSERT INTO oauth_tokens (
              id, access_token, refresh_token, expires_at, scope, token_type, updated_at
            )
            VALUES (1, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              access_token = excluded.access_token,
              refresh_token = COALESCE(excluded.refresh_token, oauth_tokens.refresh_token),
              expires_at = excluded.expires_at,
              scope = excluded.scope,
              token_type = excluded.token_type,
              updated_at = excluded.updated_at
            """,
            (
                token.access_token,
                token.refresh_token,
                token.expires_at,
                token.scope,
                token.token_type,
                isoformat_z(),
            ),
        )
        self._conn.commit()

    def token_status(self) -> dict[str, Any]:
        row = self._conn.execute(
            "SELECT expires_at, scope, token_type, updated_at FROM oauth_tokens WHERE id = 1"
        ).fetchone()
        if row is None:
            return {"authenticated": False}
        expires_at = row["expires_at"]
        return {
            "authenticated": True,
            "expires_at": expires_at,
            "expired": bool(expires_at and expires_at <= int(now_utc().timestamp())),
            "scope": row["scope"],
            "token_type": row["token_type"],
            "updated_at": row["updated_at"],
        }

    def existing_first_seen(self, tweet_id: str) -> tuple[str, int] | None:
        row = self._conn.execute(
            """
            SELECT first_seen_bookmarked_at, first_seen_bookmarked_ts
            FROM bookmarks
            WHERE tweet_id = ?
            """,
            (tweet_id,),
        ).fetchone()
        if row is None:
            return None
        return row["first_seen_bookmarked_at"], row["first_seen_bookmarked_ts"]

    def upsert_bookmarks(self, records: Iterable[BookmarkRecord], point_ids: dict[str, str]) -> int:
        count = 0
        for record in records:
            self._conn.execute(
                """
                INSERT INTO bookmarks (
                  tweet_id, url, text, embedding_text, tweet_created_at, tweet_created_ts,
                  author_id, author_username, author_name,
                  first_seen_bookmarked_at, first_seen_bookmarked_ts,
                  last_seen_bookmarked_at, last_seen_bookmarked_ts,
                  removed_seen_at, folder_ids_json, folder_names_json, raw_json, point_id, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?)
                ON CONFLICT(tweet_id) DO UPDATE SET
                  url = excluded.url,
                  text = excluded.text,
                  embedding_text = excluded.embedding_text,
                  tweet_created_at = excluded.tweet_created_at,
                  tweet_created_ts = excluded.tweet_created_ts,
                  author_id = excluded.author_id,
                  author_username = excluded.author_username,
                  author_name = excluded.author_name,
                  last_seen_bookmarked_at = excluded.last_seen_bookmarked_at,
                  last_seen_bookmarked_ts = excluded.last_seen_bookmarked_ts,
                  removed_seen_at = NULL,
                  folder_ids_json = excluded.folder_ids_json,
                  folder_names_json = excluded.folder_names_json,
                  raw_json = excluded.raw_json,
                  point_id = excluded.point_id,
                  updated_at = excluded.updated_at
                """,
                (
                    record.tweet_id,
                    record.url,
                    record.text,
                    record.embedding_text,
                    record.tweet_created_at,
                    record.tweet_created_ts,
                    record.author_id,
                    record.author_username,
                    record.author_name,
                    record.first_seen_bookmarked_at,
                    record.first_seen_bookmarked_ts,
                    record.last_seen_bookmarked_at,
                    record.last_seen_bookmarked_ts,
                    json.dumps(record.folder_ids),
                    json.dumps(record.folder_names),
                    json.dumps(record.raw, ensure_ascii=False, sort_keys=True),
                    point_ids[record.tweet_id],
                    isoformat_z(),
                ),
            )
            count += 1
        self._conn.commit()
        return count

    def mark_removed_except(self, seen_tweet_ids: set[str], *, removed_at: str) -> int:
        if not seen_tweet_ids:
            return 0
        self._conn.execute("CREATE TEMP TABLE IF NOT EXISTS sync_seen(tweet_id TEXT PRIMARY KEY)")
        self._conn.execute("DELETE FROM sync_seen")
        self._conn.executemany(
            "INSERT OR IGNORE INTO sync_seen(tweet_id) VALUES (?)",
            [(tweet_id,) for tweet_id in seen_tweet_ids],
        )
        cursor = self._conn.execute(
            """
            UPDATE bookmarks
            SET removed_seen_at = ?, updated_at = ?
            WHERE removed_seen_at IS NULL
              AND NOT EXISTS (
                SELECT 1 FROM sync_seen WHERE sync_seen.tweet_id = bookmarks.tweet_id
              )
            """,
            (removed_at, isoformat_z()),
        )
        self._conn.commit()
        return cursor.rowcount

    def start_sync_run(self, sync_run_id: str) -> None:
        self._conn.execute(
            """
            INSERT INTO sync_runs (id, started_at, status)
            VALUES (?, ?, 'running')
            """,
            (sync_run_id, isoformat_z()),
        )
        self._conn.commit()

    def finish_sync_run(
        self,
        sync_run_id: str,
        *,
        status: str,
        bookmarks_seen: int = 0,
        pages_seen: int = 0,
        error: str | None = None,
    ) -> None:
        self._conn.execute(
            """
            UPDATE sync_runs
            SET finished_at = ?, status = ?, bookmarks_seen = ?, pages_seen = ?, error = ?
            WHERE id = ?
            """,
            (isoformat_z(), status, bookmarks_seen, pages_seen, error, sync_run_id),
        )
        self._conn.commit()

    def get_bookmark(self, tweet_id: str) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM bookmarks WHERE tweet_id = ?", (tweet_id,)).fetchone()
        return _row_to_bookmark(row) if row else None

    def recent_bookmarks(
        self,
        *,
        limit: int,
        after_ts: int | None = None,
        before_ts: int | None = None,
        date_field: str = "first_seen_bookmarked_ts",
    ) -> list[dict[str, Any]]:
        clauses = ["removed_seen_at IS NULL"]
        params: list[Any] = []
        if after_ts is not None:
            clauses.append(f"{date_field} >= ?")
            params.append(after_ts)
        if before_ts is not None:
            clauses.append(f"{date_field} <= ?")
            params.append(before_ts)
        params.append(limit)
        rows = self._conn.execute(
            f"""
            SELECT * FROM bookmarks
            WHERE {' AND '.join(clauses)}
            ORDER BY {date_field} DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
        return [_row_to_bookmark(row) for row in rows]

    def stats(self) -> dict[str, Any]:
        row = self._conn.execute(
            """
            SELECT
              COUNT(*) AS total,
              SUM(CASE WHEN removed_seen_at IS NULL THEN 1 ELSE 0 END) AS active,
              MAX(last_seen_bookmarked_at) AS last_seen
            FROM bookmarks
            """
        ).fetchone()
        return {
            "total_bookmarks": row["total"] or 0,
            "active_bookmarks": row["active"] or 0,
            "last_seen_bookmarked_at": row["last_seen"],
        }


def _row_to_bookmark(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["folder_ids"] = json.loads(data.pop("folder_ids_json") or "[]")
    data["folder_names"] = json.loads(data.pop("folder_names_json") or "[]")
    data["raw"] = json.loads(data.pop("raw_json") or "{}")
    return data
