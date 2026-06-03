from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


DEFAULT_SCOPES = "bookmark.read tweet.read users.read offline.access"
DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_DATA_DIR = Path.home() / ".local" / "share" / "x-bookmark-memory"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    state_db_path: Path
    qdrant_path: Path | None
    qdrant_url: str | None
    qdrant_api_key: str | None
    qdrant_collection: str
    embedding_model: str
    x_client_id: str | None
    x_client_secret: str | None
    x_redirect_uri: str
    x_scopes: str
    x_api_base_url: str

    @property
    def scopes_list(self) -> list[str]:
        return [scope for scope in self.x_scopes.split() if scope]


def load_settings(env_file: Path | None = None) -> Settings:
    if env_file:
        load_dotenv(env_file)
    else:
        load_dotenv()

    data_dir = Path(os.getenv("XBM_DATA_DIR") or DEFAULT_DATA_DIR).expanduser()
    qdrant_path_env = os.getenv("QDRANT_PATH")
    qdrant_path = Path(qdrant_path_env).expanduser() if qdrant_path_env else data_dir / "qdrant"
    qdrant_url = _empty_to_none(os.getenv("QDRANT_URL"))

    return Settings(
        data_dir=data_dir,
        state_db_path=data_dir / "state.db",
        qdrant_path=None if qdrant_url else qdrant_path,
        qdrant_url=qdrant_url,
        qdrant_api_key=_empty_to_none(os.getenv("QDRANT_API_KEY")),
        qdrant_collection=os.getenv("QDRANT_COLLECTION", "x_bookmarks"),
        embedding_model=os.getenv("EMBEDDING_MODEL", DEFAULT_MODEL),
        x_client_id=_empty_to_none(os.getenv("X_CLIENT_ID")),
        x_client_secret=_empty_to_none(os.getenv("X_CLIENT_SECRET")),
        x_redirect_uri=os.getenv("X_REDIRECT_URI", "http://127.0.0.1:8765/callback"),
        x_scopes=os.getenv("X_SCOPES", DEFAULT_SCOPES),
        x_api_base_url=os.getenv("X_API_BASE_URL", "https://api.x.com"),
    )


def ensure_runtime_dirs(settings: Settings) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    if settings.qdrant_path:
        settings.qdrant_path.mkdir(parents=True, exist_ok=True)


def _empty_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None
