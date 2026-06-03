#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path


SERVER_NAME = "x-bookmark-memory"
SKILL_NAME = "x-bookmark-memory"


def main() -> None:
    parser = argparse.ArgumentParser(description="Install x-bookmark-memory agent integrations.")
    parser.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--codex", action="store_true", help="Install Codex skill and MCP config.")
    parser.add_argument("--claude", action="store_true", help="Install Claude skill and Desktop MCP config.")
    parser.add_argument("--all", action="store_true", help="Install every supported integration.")
    parser.add_argument("--dry-run", action="store_true", help="Print actions without writing files.")
    args = parser.parse_args()

    repo_root = Path(args.repo_root).expanduser().resolve()
    install_codex = args.all or args.codex or not (args.codex or args.claude)
    install_claude = args.all or args.claude or not (args.codex or args.claude)

    actions: list[str] = []
    if install_codex:
        actions.extend(install_codex_integrations(repo_root, dry_run=args.dry_run))
    if install_claude:
        actions.extend(install_claude_integrations(repo_root, dry_run=args.dry_run))

    print(json.dumps({"actions": actions, "dry_run": args.dry_run}, indent=2))


def install_codex_integrations(repo_root: Path, *, dry_run: bool) -> list[str]:
    actions: list[str] = []
    codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser()
    skill_dest = codex_home / "skills" / SKILL_NAME
    copy_skill(repo_root, skill_dest, dry_run=dry_run)
    actions.append(f"Installed Codex skill: {skill_dest}")

    config_path = codex_home / "config.toml"
    block = toml_mcp_block(repo_root)
    update_toml_block(
        config_path,
        header=f"[mcp_servers.{SERVER_NAME}]",
        block=block,
        dry_run=dry_run,
    )
    actions.append(f"Installed Codex MCP server config: {config_path}")
    return actions


def install_claude_integrations(repo_root: Path, *, dry_run: bool) -> list[str]:
    actions: list[str] = []
    skill_dest = Path.home() / ".claude" / "skills" / SKILL_NAME
    copy_skill(repo_root, skill_dest, dry_run=dry_run)
    actions.append(f"Installed Claude Code skill: {skill_dest}")

    config_path = (
        Path.home()
        / "Library"
        / "Application Support"
        / "Claude"
        / "claude_desktop_config.json"
    )
    update_claude_desktop_config(config_path, repo_root=repo_root, dry_run=dry_run)
    actions.append(f"Installed Claude Desktop MCP server config: {config_path}")
    return actions


def copy_skill(repo_root: Path, destination: Path, *, dry_run: bool) -> None:
    source = repo_root / "skills" / SKILL_NAME
    if not source.exists():
        raise FileNotFoundError(f"Skill source not found: {source}")
    if dry_run:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination)
    repo_path_file = destination / "scripts" / "repo-root.txt"
    repo_path_file.write_text(str(repo_root) + "\n")


def toml_mcp_block(repo_root: Path) -> str:
    args = [
        "--directory",
        str(repo_root),
        "run",
        "x-bookmark-memory",
        "mcp",
    ]
    return (
        f"[mcp_servers.{SERVER_NAME}]\n"
        'command = "uv"\n'
        f"args = {json.dumps(args)}\n"
    )


def update_toml_block(config_path: Path, *, header: str, block: str, dry_run: bool) -> None:
    text = config_path.read_text() if config_path.exists() else ""
    pattern = re.compile(
        rf"(?ms)^{re.escape(header)}\n.*?(?=^\[[^\n]+\]\s*$|\Z)",
    )
    if pattern.search(text):
        updated = pattern.sub(block.rstrip() + "\n\n", text)
    else:
        separator = "" if not text or text.endswith("\n") else "\n"
        updated = text + separator + "\n" + block
    if dry_run:
        return
    config_path.parent.mkdir(parents=True, exist_ok=True)
    backup_if_exists(config_path)
    config_path.write_text(updated)


def update_claude_desktop_config(config_path: Path, *, repo_root: Path, dry_run: bool) -> None:
    if config_path.exists():
        try:
            data = json.loads(config_path.read_text())
        except json.JSONDecodeError as exc:
            raise ValueError(f"Claude Desktop config is not valid JSON: {config_path}") from exc
    else:
        data = {}

    if not isinstance(data, dict):
        raise ValueError(f"Claude Desktop config must be a JSON object: {config_path}")

    mcp_servers = data.setdefault("mcpServers", {})
    if not isinstance(mcp_servers, dict):
        raise ValueError("Claude Desktop config field `mcpServers` must be an object.")

    mcp_servers[SERVER_NAME] = {
        "command": "uv",
        "args": [
            "--directory",
            str(repo_root),
            "run",
            "x-bookmark-memory",
            "mcp",
        ],
    }

    if dry_run:
        return
    config_path.parent.mkdir(parents=True, exist_ok=True)
    backup_if_exists(config_path)
    config_path.write_text(json.dumps(data, indent=2, sort_keys=False) + "\n")


def backup_if_exists(path: Path) -> None:
    if not path.exists():
        return
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    backup = path.with_name(f"{path.name}.bak.{stamp}")
    shutil.copy2(path, backup)


if __name__ == "__main__":
    main()
