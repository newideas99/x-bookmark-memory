#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
env_file="$repo_root/.env"
redirect_uri="http://127.0.0.1:8765/callback"
scopes="bookmark.read tweet.read users.read offline.access"
x_portal_url="https://developer.x.com/en/portal/projects-and-apps"
local_oauth_guide="$repo_root/docs/x-oauth-setup.html"

bold="$(printf '\033[1m')"
reset="$(printf '\033[0m')"

say() {
  printf "\n%s\n" "$*"
}

ask_yes_no() {
  local prompt="$1"
  local default="${2:-n}"
  local suffix="[y/N]"
  if [[ "$default" == "y" ]]; then
    suffix="[Y/n]"
  fi
  local answer
  read -r -p "$prompt $suffix " answer
  answer="${answer:-$default}"
  [[ "$answer" =~ ^[Yy]$ ]]
}

require_macos() {
  if [[ "$(uname -s)" != "Darwin" ]]; then
    say "This setup wizard is designed for macOS. Use the README commands on other platforms."
    exit 1
  fi
}

ensure_uv() {
  if command -v uv >/dev/null 2>&1; then
    return
  fi

  say "uv is not installed. It is needed to run x-bookmark-memory."
  if ask_yes_no "Install uv now using Astral's official installer?" "y"; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  fi

  if ! command -v uv >/dev/null 2>&1; then
    say "uv is still not available. Install it, then double-click this setup file again:"
    say "https://docs.astral.sh/uv/getting-started/installation/"
    open "https://docs.astral.sh/uv/getting-started/installation/" >/dev/null 2>&1 || true
    exit 1
  fi
}

write_env() {
  local client_id="$1"
  local client_secret="$2"
  python3 - "$env_file" "$client_id" "$client_secret" "$redirect_uri" "$scopes" <<'PY'
from __future__ import annotations

import sys
from pathlib import Path

path = Path(sys.argv[1])
updates = {
    "X_CLIENT_ID": sys.argv[2],
    "X_CLIENT_SECRET": sys.argv[3],
    "X_REDIRECT_URI": sys.argv[4],
    "X_SCOPES": sys.argv[5],
}

if not path.exists():
    example = path.with_name(".env.example")
    text = example.read_text() if example.exists() else ""
else:
    text = path.read_text()

lines = text.splitlines()
seen: set[str] = set()
next_lines: list[str] = []
for line in lines:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in line:
        next_lines.append(line)
        continue
    key = line.split("=", 1)[0].strip()
    if key in updates:
        next_lines.append(f"{key}={updates[key]}")
        seen.add(key)
    else:
        next_lines.append(line)

if next_lines and next_lines[-1].strip():
    next_lines.append("")

for key, value in updates.items():
    if key not in seen:
        next_lines.append(f"{key}={value}")

path.write_text("\n".join(next_lines).rstrip() + "\n")
PY
}

print_x_instructions() {
  cat <<EOF

${bold}X developer app setup${reset}

This wizard will open a local setup guide and the X developer portal.

The guide is there because X first shows Consumer Key / Secret / Bearer Token,
but this setup needs the value labeled OAuth 2.0 Client ID.

Fast path in the X portal:

1. Create or select a Project and App.
2. If X shows Consumer Key / Secret / Bearer Token, close that modal.
3. Open the App's Settings tab, not Keys and tokens.
4. Open user authentication / OAuth settings.
5. Select Read permissions and Native App / Public client.
6. Use this callback / redirect URI exactly:

   $redirect_uri

7. Save.
8. Copy the OAuth 2.0 Client ID from the OAuth modal/section.

Use your own X developer app for local/open-source installs. Do not publish a shared client secret.

Do not use the API Key / Consumer Key, API Secret / Consumer Secret, Bearer Token,
Access Token, or Access Token Secret. This wizard needs the value specifically labeled:

   OAuth 2.0 Client ID

EOF
}

main() {
  require_macos
  cd "$repo_root"

  say "${bold}x-bookmark-memory Mac setup${reset}"
  say "Repo: $repo_root"

  ensure_uv
  say "Installing Python dependencies..."
  uv sync --extra dev

  print_x_instructions
  if ask_yes_no "Do you already have the OAuth 2.0 Client ID copied?" "n"; then
    say "Great. Paste it at the next prompt."
  else
    say "Opening the local guide and the X developer portal..."
    open "$local_oauth_guide" >/dev/null 2>&1 || true
    open "$x_portal_url" >/dev/null 2>&1 || true
  fi

  say "When you have the OAuth 2.0 Client ID, paste it here."
  say "Do not paste the Consumer/API Key, Secret Key, Bearer Token, or Access Token."
  local client_id
  read -r -p "OAuth 2.0 Client ID: " client_id
  while [[ -z "${client_id// }" ]]; do
    read -r -p "Client ID cannot be empty. Paste OAuth 2.0 Client ID: " client_id
  done

  local client_secret=""
  if ask_yes_no "Did you intentionally create a confidential/web app with a client secret?" "n"; then
    read -r -s -p "OAuth 2.0 Client Secret (input hidden): " client_secret
    printf "\n"
  fi

  if [[ ! -f "$env_file" && -f "$repo_root/.env.example" ]]; then
    cp "$repo_root/.env.example" "$env_file"
  fi
  write_env "$client_id" "$client_secret"
  say "Wrote OAuth settings to $env_file"

  say "Initializing local state and vector storage..."
  uv run x-bookmark-memory init

  say "Installing Codex and Claude integrations..."
  python3 "$repo_root/scripts/install_integrations.py" --all

  if ask_yes_no "Run X OAuth login now?" "y"; then
    uv run x-bookmark-memory auth login
  else
    say "You can run login later:"
    say "cd \"$repo_root\" && uv run x-bookmark-memory auth login"
  fi

  if ask_yes_no "Run the first bookmark sync now? This may consume X API credits." "n"; then
    if ! uv run x-bookmark-memory sync; then
      say "First sync did not complete. Run this after resolving the X API account issue:"
      say "cd \"$repo_root\" && uv run x-bookmark-memory sync"
    fi
  else
    say "You can sync later:"
    say "cd \"$repo_root\" && uv run x-bookmark-memory sync"
  fi

  cat <<EOF

${bold}Done.${reset}

Try:
  cd "$repo_root"
  uv run x-bookmark-memory doctor
  uv run x-bookmark-memory search "product ideas"

Codex:
  Start a fresh Codex session so it reloads the x-bookmark-memory MCP server and skill.

Claude Desktop:
  Restart Claude Desktop, then check Settings > Developer or Connectors for x-bookmark-memory.

Claude Code:
  The skill was copied to ~/.claude/skills/x-bookmark-memory. Use /reload-skills in an open session.

EOF

  read -r -p "Press Return to close this window. "
}

main "$@"
