from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from x_bookmark_memory.auth import OAuthError, refresh_access_token
from x_bookmark_memory.config import Settings
from x_bookmark_memory.models import BookmarkRecord
from x_bookmark_memory.state import StateStore
from x_bookmark_memory.text import build_embedding_text, normalize_tweet_text, public_tweet_url
from x_bookmark_memory.timeparse import isoformat_z, to_unix_seconds
from x_bookmark_memory.vector_store import VectorStore
from x_bookmark_memory.x_api import XClient


@dataclass(frozen=True)
class SyncResult:
    sync_run_id: str
    user_id: str
    username: str | None
    pages_seen: int
    bookmarks_seen: int
    upserted: int
    removed_marked: int


def sync_bookmarks(
    settings: Settings,
    *,
    max_pages: int | None = None,
    include_folders: bool = True,
    mark_removed: bool = False,
) -> SyncResult:
    state = StateStore(settings.state_db_path)
    vector_store = VectorStore(settings)
    sync_run_id = str(uuid.uuid4())
    state.start_sync_run(sync_run_id)

    try:
        token = state.get_token()
        if token is None:
            raise OAuthError("No X OAuth token found. Run `x-bookmark-memory auth login` first.")
        if token.is_expired():
            if not token.refresh_token:
                raise OAuthError("X OAuth token expired and no refresh token is stored. Log in again.")
            token = refresh_access_token(settings, token.refresh_token)
            state.save_token(token)

        client = XClient(access_token=token.access_token, base_url=settings.x_api_base_url)
        try:
            user = client.me()
            user_id = str(user["id"])
            folder_names_by_tweet = _load_folder_names_by_tweet(client, user_id) if include_folders else {}
            page_count = 0
            bookmarks_seen = 0
            seen_tweet_ids: set[str] = set()
            observed_at = isoformat_z()
            observed_ts = to_unix_seconds(observed_at)
            if observed_ts is None:
                raise RuntimeError("Failed to produce sync timestamp.")

            for page in client.iter_bookmark_pages(user_id, max_pages=max_pages):
                page_count += 1
                records = _records_from_page(
                    page,
                    state=state,
                    observed_at=observed_at,
                    observed_ts=observed_ts,
                    folder_names_by_tweet=folder_names_by_tweet,
                )
                seen_tweet_ids.update(record.tweet_id for record in records)
                bookmarks_seen += len(records)
                point_ids = vector_store.upsert_bookmarks(records)
                state.upsert_bookmarks(records, point_ids)

            removed = (
                state.mark_removed_except(seen_tweet_ids, removed_at=observed_at)
                if mark_removed
                else 0
            )
            state.finish_sync_run(
                sync_run_id,
                status="success",
                bookmarks_seen=bookmarks_seen,
                pages_seen=page_count,
            )
            return SyncResult(
                sync_run_id=sync_run_id,
                user_id=user_id,
                username=user.get("username"),
                pages_seen=page_count,
                bookmarks_seen=bookmarks_seen,
                upserted=bookmarks_seen,
                removed_marked=removed,
            )
        finally:
            client.close()
            vector_store.close()
    except Exception as exc:
        state.finish_sync_run(sync_run_id, status="error", error=str(exc))
        raise
    finally:
        state.close()


def _load_folder_names_by_tweet(client: XClient, user_id: str) -> dict[str, list[tuple[str, str]]]:
    mapping: dict[str, list[tuple[str, str]]] = {}
    for folder in client.get_bookmark_folders(user_id):
        folder_id = str(folder["id"])
        folder_name = str(folder.get("name") or folder_id)
        for tweet_id in client.get_folder_post_ids(user_id, folder_id):
            mapping.setdefault(tweet_id, []).append((folder_id, folder_name))
    return mapping


def _records_from_page(
    page: dict[str, Any],
    *,
    state: StateStore,
    observed_at: str,
    observed_ts: int,
    folder_names_by_tweet: dict[str, list[tuple[str, str]]],
) -> list[BookmarkRecord]:
    includes = page.get("includes") or {}
    users_by_id = {str(user["id"]): user for user in includes.get("users") or [] if user.get("id")}
    tweets_by_id = {str(tweet["id"]): tweet for tweet in includes.get("tweets") or [] if tweet.get("id")}
    media_by_key = {
        str(media["media_key"]): media for media in includes.get("media") or [] if media.get("media_key")
    }

    records: list[BookmarkRecord] = []
    for tweet in page.get("data") or []:
        tweet_id = str(tweet["id"])
        existing_first_seen = state.existing_first_seen(tweet_id)
        first_seen_at, first_seen_ts = existing_first_seen or (observed_at, observed_ts)
        author = users_by_id.get(str(tweet.get("author_id")))
        folder_pairs = folder_names_by_tweet.get(tweet_id) or []
        folder_ids = [pair[0] for pair in folder_pairs]
        folder_names = [pair[1] for pair in folder_pairs]
        referenced = _referenced_tweets(tweet, tweets_by_id)
        media = _tweet_media(tweet, media_by_key)
        text = normalize_tweet_text(tweet)
        author_username = author.get("username") if author else tweet.get("username")
        embedding_text = build_embedding_text(
            tweet,
            author=author,
            referenced_tweets=referenced,
            media=media,
            folder_names=folder_names,
        )
        tweet_created_at = tweet.get("created_at")
        records.append(
            BookmarkRecord(
                tweet_id=tweet_id,
                url=public_tweet_url(author_username, tweet_id),
                text=text,
                embedding_text=embedding_text or text or tweet_id,
                tweet_created_at=tweet_created_at,
                tweet_created_ts=to_unix_seconds(tweet_created_at),
                author_id=str(tweet.get("author_id")) if tweet.get("author_id") else None,
                author_username=author_username,
                author_name=author.get("name") if author else None,
                first_seen_bookmarked_at=first_seen_at,
                first_seen_bookmarked_ts=first_seen_ts,
                last_seen_bookmarked_at=observed_at,
                last_seen_bookmarked_ts=observed_ts,
                folder_ids=folder_ids,
                folder_names=folder_names,
                raw={"tweet": tweet, "author": author, "referenced_tweets": referenced, "media": media},
            )
        )
    return records


def _referenced_tweets(
    tweet: dict[str, Any], tweets_by_id: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    referenced: list[dict[str, Any]] = []
    for item in tweet.get("referenced_tweets") or []:
        ref_id = str(item.get("id") or "")
        if ref_id in tweets_by_id:
            referenced.append(tweets_by_id[ref_id])
    return referenced


def _tweet_media(
    tweet: dict[str, Any], media_by_key: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    keys = (tweet.get("attachments") or {}).get("media_keys") or []
    return [media_by_key[str(key)] for key in keys if str(key) in media_by_key]
