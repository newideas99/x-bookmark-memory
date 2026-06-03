from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from x_bookmark_memory.config import ensure_runtime_dirs, load_settings
from x_bookmark_memory.state import StateStore
from x_bookmark_memory.sync import sync_bookmarks
from x_bookmark_memory.timeparse import parse_time, to_unix_seconds
from x_bookmark_memory.vector_store import VectorStore


mcp = FastMCP("X Bookmark Memory", json_response=True)


@mcp.tool()
def doctor_x_bookmarks() -> dict[str, Any]:
    """Check local X bookmark memory config, auth, and storage status."""
    settings = load_settings()
    ensure_runtime_dirs(settings)
    state = StateStore(settings.state_db_path)
    vector_store = VectorStore(settings)
    try:
        return {
            "data_dir": str(settings.data_dir),
            "collection": settings.qdrant_collection,
            "collection_exists": vector_store.client.collection_exists(settings.qdrant_collection),
            "embedding_model": settings.embedding_model,
            "x_client_id_configured": bool(settings.x_client_id),
            "auth": state.token_status(),
            "stats": state.stats(),
        }
    finally:
        vector_store.close()
        state.close()


@mcp.tool()
def sync_x_bookmarks(
    max_pages: int | None = None,
    include_folders: bool = True,
    mark_removed: bool = False,
) -> dict[str, Any]:
    """Sync saved X bookmarks into the local memory store."""
    settings = load_settings()
    ensure_runtime_dirs(settings)
    result = sync_bookmarks(
        settings,
        max_pages=max_pages,
        include_folders=include_folders,
        mark_removed=mark_removed,
    )
    return result.__dict__


@mcp.tool()
def search_x_bookmarks(
    query: str,
    limit: int = 8,
    after: str | None = None,
    before: str | None = None,
    date_field: str = "bookmarked",
    author: str | None = None,
    folder: str | None = None,
) -> list[dict[str, Any]]:
    """Semantic search local saved X bookmarks with optional date, author, and folder filters."""
    settings = load_settings()
    vector_store = VectorStore(settings)
    try:
        hits = vector_store.search(
            query,
            limit=limit,
            after=after,
            before=before,
            date_field=date_field,
            author=author,
            folder=folder,
        )
        return [hit.__dict__ for hit in hits]
    finally:
        vector_store.close()


@mcp.tool()
def recent_x_bookmarks(
    limit: int = 20,
    after: str | None = None,
    before: str | None = None,
    date_field: str = "bookmarked",
) -> list[dict[str, Any]]:
    """List recently observed bookmarks from local storage without semantic search."""
    settings = load_settings()
    state = StateStore(settings.state_db_path)
    field = "tweet_created_ts" if date_field == "tweet" else "first_seen_bookmarked_ts"
    try:
        return state.recent_bookmarks(
            limit=limit,
            after_ts=to_unix_seconds(parse_time(after)),
            before_ts=to_unix_seconds(parse_time(before, end_of_day=True)),
            date_field=field,
        )
    finally:
        state.close()


@mcp.tool()
def get_x_bookmark(tweet_id: str) -> dict[str, Any] | None:
    """Fetch one locally stored X bookmark by Post ID."""
    settings = load_settings()
    state = StateStore(settings.state_db_path)
    try:
        return state.get_bookmark(tweet_id)
    finally:
        state.close()


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
