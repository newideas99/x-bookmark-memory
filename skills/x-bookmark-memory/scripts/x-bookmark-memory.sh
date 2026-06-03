#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
skill_dir="$(cd "$script_dir/.." && pwd)"
repo="${X_BOOKMARK_MEMORY_REPO:-}"

if [[ -z "$repo" && -f "$script_dir/repo-root.txt" ]]; then
  repo="$(cat "$script_dir/repo-root.txt")"
fi

if [[ -z "$repo" && -f "$skill_dir/../../pyproject.toml" ]]; then
  repo="$(cd "$skill_dir/../.." && pwd)"
fi

if [[ -z "$repo" ]]; then
  echo "Set X_BOOKMARK_MEMORY_REPO to the x-bookmark-memory repo path." >&2
  exit 1
fi

cd "$repo"
exec uv run x-bookmark-memory "$@"
