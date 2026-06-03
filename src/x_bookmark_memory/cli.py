from __future__ import annotations

import json
import sys
from typing import Annotated, Any

import typer

from x_bookmark_memory.auth import OAuthError, refresh_access_token, run_login_flow
from x_bookmark_memory.config import Settings, ensure_runtime_dirs, load_settings
from x_bookmark_memory.state import StateStore
from x_bookmark_memory.sync import sync_bookmarks
from x_bookmark_memory.timeparse import parse_time, to_unix_seconds
from x_bookmark_memory.vector_store import VectorStore
from x_bookmark_memory.x_api import XApiError


app = typer.Typer(help="Local semantic memory for your saved X bookmarks.")
auth_app = typer.Typer(help="Authenticate with X OAuth 2.0.")
app.add_typer(auth_app, name="auth")


@app.command("init")
def init_runtime() -> None:
    """Create the local state DB and Qdrant collection."""
    settings = _settings()
    ensure_runtime_dirs(settings)
    state = StateStore(settings.state_db_path)
    vector_store = VectorStore(settings)
    try:
        vector_store.ensure_collection()
    finally:
        vector_store.close()
        state.close()
    typer.echo(f"Initialized {settings.data_dir}")


@auth_app.command("login")
def auth_login(
    no_browser: Annotated[bool, typer.Option("--no-browser", help="Do not open the browser.")] = False,
) -> None:
    """Run OAuth login and store the user token locally."""
    settings = _settings()
    ensure_runtime_dirs(settings)
    state = StateStore(settings.state_db_path)
    try:
        token = run_login_flow(settings, open_browser=not no_browser)
        state.save_token(token)
    finally:
        state.close()
    typer.echo("Authenticated with X and stored the token locally.")


@auth_app.command("refresh")
def auth_refresh() -> None:
    """Refresh the stored access token."""
    settings = _settings()
    state = StateStore(settings.state_db_path)
    try:
        token = state.get_token()
        if token is None or not token.refresh_token:
            raise typer.BadParameter("No refresh token found. Run `x-bookmark-memory auth login`.")
        refreshed = refresh_access_token(settings, token.refresh_token)
        state.save_token(refreshed)
    finally:
        state.close()
    typer.echo("Refreshed X access token.")


@auth_app.command("status")
def auth_status(
    json_output: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
) -> None:
    """Show local auth status without printing secrets."""
    settings = _settings()
    state = StateStore(settings.state_db_path)
    try:
        status = state.token_status()
    finally:
        state.close()
    _print(status, json_output=json_output)


@app.command("sync")
def sync_command(
    max_pages: Annotated[
        int | None,
        typer.Option("--max-pages", min=1, help="Stop after this many bookmark pages."),
    ] = None,
    include_folders: Annotated[
        bool,
        typer.Option("--folders/--no-folders", help="Fetch bookmark folder membership."),
    ] = True,
    mark_removed: Annotated[
        bool,
        typer.Option(
            "--mark-removed",
            help="Mark previously seen bookmarks absent from this complete sync as removed.",
        ),
    ] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
) -> None:
    """Fetch saved X bookmarks, update SQLite, and upsert vectors into Qdrant."""
    settings = _settings()
    ensure_runtime_dirs(settings)
    result = sync_bookmarks(
        settings,
        max_pages=max_pages,
        include_folders=include_folders,
        mark_removed=mark_removed,
    )
    _print(result.__dict__, json_output=json_output)


@app.command("search")
def search_command(
    query: Annotated[str, typer.Argument(help="Semantic search query.")],
    limit: Annotated[int, typer.Option("--limit", "-n", min=1, max=50)] = 8,
    after: Annotated[str | None, typer.Option(help="Only include results on/after this date.")] = None,
    before: Annotated[str | None, typer.Option(help="Only include results on/before this date.")] = None,
    date_field: Annotated[
        str,
        typer.Option(help="Use `bookmarked` first-seen time or X `tweet` created time."),
    ] = "bookmarked",
    author: Annotated[str | None, typer.Option(help="Filter by author username.")] = None,
    folder: Annotated[str | None, typer.Option(help="Filter by bookmark folder name.")] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
) -> None:
    """Semantic search over your locally synced X bookmarks."""
    settings = _settings()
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
    finally:
        vector_store.close()
    _print([hit.__dict__ for hit in hits], json_output=json_output)


@app.command("recent")
def recent_command(
    limit: Annotated[int, typer.Option("--limit", "-n", min=1, max=100)] = 20,
    after: Annotated[str | None, typer.Option(help="Only include rows on/after this date.")] = None,
    before: Annotated[str | None, typer.Option(help="Only include rows on/before this date.")] = None,
    date_field: Annotated[
        str,
        typer.Option(help="Use `bookmarked` first-seen time or X `tweet` created time."),
    ] = "bookmarked",
    json_output: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
) -> None:
    """List recently observed bookmarks from SQLite without vector search."""
    settings = _settings()
    state = StateStore(settings.state_db_path)
    field = "tweet_created_ts" if date_field == "tweet" else "first_seen_bookmarked_ts"
    try:
        rows = state.recent_bookmarks(
            limit=limit,
            after_ts=to_unix_seconds(parse_time(after)),
            before_ts=to_unix_seconds(parse_time(before, end_of_day=True)),
            date_field=field,
        )
    finally:
        state.close()
    _print(rows, json_output=json_output)


@app.command("get")
def get_command(
    tweet_id: Annotated[str, typer.Argument(help="X Post/Tweet ID.")],
    json_output: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
) -> None:
    """Show one locally stored bookmark by Post ID."""
    settings = _settings()
    state = StateStore(settings.state_db_path)
    try:
        bookmark = state.get_bookmark(tweet_id)
    finally:
        state.close()
    if bookmark is None:
        raise typer.BadParameter(f"Bookmark not found: {tweet_id}")
    _print(bookmark, json_output=json_output)


@app.command("doctor")
def doctor_command(
    json_output: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
) -> None:
    """Check local config, auth state, SQLite, and Qdrant collection status."""
    settings = _settings()
    ensure_runtime_dirs(settings)
    state = StateStore(settings.state_db_path)
    vector_store = VectorStore(settings)
    try:
        status = {
            "data_dir": str(settings.data_dir),
            "state_db_path": str(settings.state_db_path),
            "qdrant": {
                "mode": "remote" if settings.qdrant_url else "local",
                "path": str(settings.qdrant_path) if settings.qdrant_path else None,
                "url_configured": bool(settings.qdrant_url),
                "collection": settings.qdrant_collection,
                "collection_exists": vector_store.client.collection_exists(settings.qdrant_collection),
                "embedding_model": settings.embedding_model,
                "embedding_size": vector_store.vector_size,
            },
            "x": {
                "client_id_configured": bool(settings.x_client_id),
                "redirect_uri": settings.x_redirect_uri,
                "scopes": settings.scopes_list,
            },
            "auth": state.token_status(),
            "stats": state.stats(),
        }
    finally:
        vector_store.close()
        state.close()
    _print(status, json_output=json_output)


@app.command("mcp")
def mcp_command() -> None:
    """Run the MCP server over stdio."""
    from x_bookmark_memory.mcp_server import main

    main()


def _settings() -> Settings:
    return load_settings()


def _print(value: Any, *, json_output: bool) -> None:
    if json_output:
        typer.echo(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=str))
        return

    if isinstance(value, list):
        for item in value:
            _print_bookmarkish(item)
        return
    if isinstance(value, dict) and {"tweet_id", "url", "text"}.issubset(value):
        _print_bookmarkish(value)
        return
    typer.echo(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=str))


def _print_bookmarkish(item: dict[str, Any]) -> None:
    tweet_id = item.get("tweet_id")
    score = item.get("score")
    author = item.get("author_username")
    first_seen = item.get("first_seen_bookmarked_at")
    created = item.get("tweet_created_at")
    folders = ", ".join(item.get("folder_names") or [])
    title = f"{tweet_id}"
    if author:
        title += f" @{author}"
    if score is not None:
        title += f" score={score:.3f}"
    typer.echo(title)
    if first_seen:
        typer.echo(f"  first seen bookmarked: {first_seen}")
    if created:
        typer.echo(f"  post created: {created}")
    if folders:
        typer.echo(f"  folders: {folders}")
    typer.echo(f"  {item.get('url')}")
    text = str(item.get("text") or "").replace("\n", " ")
    typer.echo(f"  {text[:500]}")
    typer.echo("")


def main() -> None:
    try:
        app()
    except OAuthError as exc:
        typer.echo(f"OAuth error: {exc}", err=True)
        sys.exit(1)
    except XApiError as exc:
        typer.echo(f"X API error: {exc}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
