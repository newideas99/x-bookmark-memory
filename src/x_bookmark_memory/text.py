from __future__ import annotations

from typing import Any


def normalize_tweet_text(tweet: dict[str, Any]) -> str:
    note_text = tweet.get("note_tweet", {}).get("text")
    return str(note_text or tweet.get("text") or "").strip()


def build_embedding_text(
    tweet: dict[str, Any],
    *,
    author: dict[str, Any] | None = None,
    referenced_tweets: list[dict[str, Any]] | None = None,
    media: list[dict[str, Any]] | None = None,
    folder_names: list[str] | None = None,
) -> str:
    parts: list[str] = []

    text = normalize_tweet_text(tweet)
    if text:
        parts.append(f"Post: {text}")

    if author:
        handle = author.get("username")
        name = author.get("name")
        if handle or name:
            parts.append(f"Author: {name or ''} @{handle or ''}".strip())

    urls = _expanded_urls(tweet)
    if urls:
        parts.append("Links: " + " ".join(urls))

    tags = _hashtags(tweet)
    if tags:
        parts.append("Hashtags: " + " ".join(tags))

    if folder_names:
        parts.append("Bookmark folders: " + ", ".join(sorted(set(folder_names))))

    if media:
        alt_texts = [str(item.get("alt_text", "")).strip() for item in media if item.get("alt_text")]
        if alt_texts:
            parts.append("Media alt text: " + " | ".join(alt_texts))

    for ref in referenced_tweets or []:
        ref_text = normalize_tweet_text(ref)
        if ref_text:
            parts.append(f"Referenced post: {ref_text}")

    return "\n".join(parts).strip()


def public_tweet_url(author_username: str | None, tweet_id: str) -> str:
    if author_username:
        return f"https://x.com/{author_username}/status/{tweet_id}"
    return f"https://x.com/i/web/status/{tweet_id}"


def _expanded_urls(tweet: dict[str, Any]) -> list[str]:
    entities = tweet.get("entities") or {}
    urls = entities.get("urls") or []
    expanded: list[str] = []
    for item in urls:
        url = item.get("expanded_url") or item.get("url")
        if url:
            expanded.append(str(url))
    note_entities = tweet.get("note_tweet", {}).get("entities") or {}
    for item in note_entities.get("urls") or []:
        url = item.get("expanded_url") or item.get("url")
        if url:
            expanded.append(str(url))
    return sorted(set(expanded))


def _hashtags(tweet: dict[str, Any]) -> list[str]:
    entities = tweet.get("entities") or {}
    tags = [str(item.get("tag")) for item in entities.get("hashtags") or [] if item.get("tag")]
    note_entities = tweet.get("note_tweet", {}).get("entities") or {}
    tags.extend(
        str(item.get("tag")) for item in note_entities.get("hashtags") or [] if item.get("tag")
    )
    return sorted(set(tags))
