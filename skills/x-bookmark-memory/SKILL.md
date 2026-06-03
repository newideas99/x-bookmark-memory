---
name: x-bookmark-memory
description: Search, sync, and inspect Jacob's private saved X/Twitter bookmarks through the local x-bookmark-memory CLI or MCP server. Use when the user asks about X bookmarks, saved posts, Twitter saves, bookmark memory, semantic bookmark search, or filtering saved X posts by date, author, or folder.
---

# X Bookmark Memory

Use this skill when the user wants answers grounded in locally synced X bookmarks.

## Source Of Truth

- Project repo: use `X_BOOKMARK_MEMORY_REPO` if set, otherwise the installed wrapper reads `scripts/repo-root.txt`.
- CLI: `uv run x-bookmark-memory`
- Local state: `~/.local/share/x-bookmark-memory/state.db` unless `XBM_DATA_DIR` overrides it
- Vector store: local Qdrant by default, or `QDRANT_URL` when configured
- Historical bookmark save time is not available from X. Treat `first_seen_bookmarked_at` as first observation by this tool, not the true original save time.

## Workflow

1. Check health first:
   - `scripts/x-bookmark-memory.sh doctor --json`
2. Search existing memory:
   - `scripts/x-bookmark-memory.sh search "query" --limit 8 --json`
3. If the user asks for latest/new/today or explicitly asks to refresh, sync first:
   - `scripts/x-bookmark-memory.sh sync --json`
4. Use filters when helpful:
   - date observed by this tool: `--after 2026-05-01`
   - X post creation date: `--date-field tweet --after 2025-01-01`
   - author: `--author username`
   - folder: `--folder "Folder Name"`
5. Summarize only what retrieved bookmarks support. Include post URLs and distinguish post creation time from first observed bookmark time.

## Core Commands

- Mac setup wizard:
  - double-click `Setup X Bookmark Memory.command` in the project repo
- Doctor:
  - `scripts/x-bookmark-memory.sh doctor --json`
- Sync:
  - `scripts/x-bookmark-memory.sh sync --json`
- Search:
  - `scripts/x-bookmark-memory.sh search "local agents" --limit 10 --json`
- Recent:
  - `scripts/x-bookmark-memory.sh recent --limit 20 --json`
- One bookmark:
  - `scripts/x-bookmark-memory.sh get <tweet_id> --json`
- MCP server:
  - `scripts/x-bookmark-memory.sh mcp`

## Interpretation Rules

- Treat search results as evidence, not complete truth.
- For broad asks, run two or three searches with tighter wording before answering.
- If results are weak or the store is empty, say so directly and suggest syncing or changing the query.
- Do not expose OAuth tokens, `.env`, or raw local secret paths in answers.
