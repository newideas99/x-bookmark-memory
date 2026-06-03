# x-bookmark-memory

Local-first memory for your saved X bookmarks.

It syncs your private X bookmarks through the official X API, stores durable state in SQLite,
stores vectors in Qdrant, and exposes both a CLI and MCP tools so agents like Codex or Claude can
search your saved posts by meaning, author, folder, or time range.

## Why

Bookmarks are good intent signals, but most of them disappear into the void. This project turns
them into a searchable personal memory without handing raw OAuth tokens to an LLM prompt.

## What it stores

- Raw X API payloads in SQLite for audit/debugging
- Normalized post text, author, URL, folder names, and X post creation time
- `first_seen_bookmarked_at`: when this tool first observed the post in your bookmarks
- `last_seen_bookmarked_at`: most recent sync where the post was still present
- Local FastEmbed vectors in Qdrant

Important timestamp caveat: the X bookmark lookup endpoint returns Post objects, not a
`bookmarked_at` field. Historical import can only record when this tool first saw the bookmark.
After the first sync, subsequent timestamps are accurate observation times.

## Requirements

- Python 3.12+
- `uv`
- X developer project/app with OAuth 2.0 enabled
- X API credits for bookmark reads

The default vector setup is local Qdrant storage at `~/.local/share/x-bookmark-memory/qdrant`.
Set `QDRANT_URL` and `QDRANT_API_KEY` if you want Qdrant Cloud or a separate Qdrant server.

## Setup

### Mac one-click setup

On macOS, double-click:

```text
Setup X Bookmark Memory.command
```

That opens Terminal and walks through setup. It will:

- Install Python dependencies with `uv`
- Open a local X OAuth setup guide and the X developer portal
- Ask for your OAuth 2.0 Client ID
- Write `.env`
- Initialize local SQLite/Qdrant storage
- Install the Codex skill and MCP config
- Install the Claude Code skill and Claude Desktop MCP config
- Offer to run OAuth login and the first sync

It does not open Claude Desktop. Restart Claude Desktop after setup so it reloads the MCP config.
In an open Claude Code session, use `/reload-skills`.

The local guide is [docs/x-oauth-setup.html](docs/x-oauth-setup.html). It explicitly calls out the
X console trap: Consumer Key, Secret Key, Bearer Token, and Access Tokens are not the OAuth 2.0
Client ID.

### Manual setup

```bash
git clone https://github.com/newideas99/x-bookmark-memory.git
cd x-bookmark-memory
cp .env.example .env
uv sync
```

Edit `.env`:

```bash
X_CLIENT_ID=...
X_REDIRECT_URI=http://127.0.0.1:8765/callback
X_SCOPES=bookmark.read tweet.read users.read offline.access
```

Configure the same redirect URI in the X developer console.

### Open-source app credentials

For a local open-source tool, each user should create their own X developer app and set their own
`X_CLIENT_ID`. Do not ship your personal X app credentials in the repo.

OAuth client IDs for public PKCE-style apps are not secrets in the same way client secrets are, but
publishing your own client ID would let other people authorize through your X app if their redirect
URI matches one you configured. That pushes usage, quota, billing, policy compliance, and abuse risk
onto your developer account.

Use your own app credentials only if you are intentionally running a hosted service where users are
authorizing your hosted app. In that case, keep any `X_CLIENT_SECRET` server-side and never commit it.

## Commands

```bash
uv run x-bookmark-memory init
uv run x-bookmark-memory auth login
uv run x-bookmark-memory sync
uv run x-bookmark-memory search "agents that browse saved research" --limit 8
uv run x-bookmark-memory recent --limit 20
uv run x-bookmark-memory doctor
```

Useful filters:

```bash
uv run x-bookmark-memory search "pricing strategy" --after 2026-05-01
uv run x-bookmark-memory search "local models" --date-field tweet --before 2025-12-31
uv run x-bookmark-memory search "design systems" --author linear
uv run x-bookmark-memory search "ads ideas" --folder "Marketing"
```

Use `--json` on most commands for machine-readable output.

## MCP

Run the MCP server over stdio:

```bash
uv run x-bookmark-memory mcp
```

Tools exposed:

- `doctor_x_bookmarks`
- `sync_x_bookmarks`
- `search_x_bookmarks`
- `recent_x_bookmarks`
- `get_x_bookmark`

Example Codex/Claude-style command config:

```json
{
  "command": "uv",
  "args": [
    "--directory",
    "/absolute/path/to/x-bookmark-memory",
    "run",
    "x-bookmark-memory",
    "mcp"
  ]
}
```

The Mac setup script installs this config automatically for Codex and Claude Desktop. It also copies
the skill into `~/.codex/skills/x-bookmark-memory` and `~/.claude/skills/x-bookmark-memory`.

## Sync behavior

By default, `sync` does not mark missing posts as removed. This is conservative because platform
limits and partial syncs can make absence ambiguous.

If you intentionally run a full sync and want local removal tracking:

```bash
uv run x-bookmark-memory sync --mark-removed
```

## Data location

Default:

```text
~/.local/share/x-bookmark-memory/
  state.db
  qdrant/
```

Override with:

```bash
XBM_DATA_DIR=/path/to/data
QDRANT_PATH=/path/to/qdrant
```

## Privacy

- OAuth tokens are stored in the local SQLite state DB.
- MCP tools return search results and bookmark payloads, not raw tokens.
- Keep `.env`, `.runtime`, and your data directory out of git.
- Treat bookmarks as private data.

## Development

```bash
uv sync --extra dev
uv run pytest
uv run ruff check .
```

## License

MIT
