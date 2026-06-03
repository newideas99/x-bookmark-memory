from __future__ import annotations

import base64
import hashlib
import secrets
import threading
import time
import urllib.parse
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx

from x_bookmark_memory.config import Settings


AUTH_URL = "https://x.com/i/oauth2/authorize"
TOKEN_URL = "https://api.x.com/2/oauth2/token"


@dataclass(frozen=True)
class TokenSet:
    access_token: str
    refresh_token: str | None
    expires_at: int | None
    scope: str | None
    token_type: str | None

    @classmethod
    def from_response(cls, payload: dict) -> "TokenSet":
        expires_in = payload.get("expires_in")
        expires_at = int(time.time()) + int(expires_in) - 60 if expires_in else None
        return cls(
            access_token=payload["access_token"],
            refresh_token=payload.get("refresh_token"),
            expires_at=expires_at,
            scope=payload.get("scope"),
            token_type=payload.get("token_type"),
        )

    def is_expired(self) -> bool:
        return self.expires_at is not None and self.expires_at <= int(time.time())


class OAuthError(RuntimeError):
    pass


def build_authorization_url(settings: Settings, *, state: str, code_verifier: str) -> str:
    if not settings.x_client_id:
        raise OAuthError("X_CLIENT_ID is required for OAuth login.")

    params = {
        "response_type": "code",
        "client_id": settings.x_client_id,
        "redirect_uri": settings.x_redirect_uri,
        "scope": " ".join(settings.scopes_list),
        "state": state,
        "code_challenge": _code_challenge(code_verifier),
        "code_challenge_method": "S256",
    }
    return f"{AUTH_URL}?{urllib.parse.urlencode(params)}"


def run_login_flow(settings: Settings, *, open_browser: bool = True, timeout_seconds: int = 300) -> TokenSet:
    state = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(64)
    redirect = urllib.parse.urlparse(settings.x_redirect_uri)
    server = _CallbackServer((redirect.hostname or "127.0.0.1", redirect.port or 80), state)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()

    auth_url = build_authorization_url(settings, state=state, code_verifier=code_verifier)
    if open_browser:
        webbrowser.open(auth_url)

    started = time.time()
    while not server.result and time.time() - started < timeout_seconds:
        time.sleep(0.1)

    if not server.result:
        raise OAuthError(f"Timed out waiting for OAuth callback. Open this URL manually:\n{auth_url}")

    if "error" in server.result:
        raise OAuthError(str(server.result["error"]))

    return exchange_code(settings, code=str(server.result["code"]), code_verifier=code_verifier)


def exchange_code(settings: Settings, *, code: str, code_verifier: str) -> TokenSet:
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.x_redirect_uri,
        "code_verifier": code_verifier,
        "client_id": settings.x_client_id or "",
    }
    response = httpx.post(TOKEN_URL, data=data, auth=_client_auth(settings), timeout=30)
    if response.status_code >= 400:
        raise OAuthError(f"Token exchange failed: {response.status_code} {response.text}")
    return TokenSet.from_response(response.json())


def refresh_access_token(settings: Settings, refresh_token: str) -> TokenSet:
    data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": settings.x_client_id or "",
    }
    response = httpx.post(TOKEN_URL, data=data, auth=_client_auth(settings), timeout=30)
    if response.status_code >= 400:
        raise OAuthError(f"Token refresh failed: {response.status_code} {response.text}")
    return TokenSet.from_response(response.json())


def _client_auth(settings: Settings) -> tuple[str, str] | None:
    if settings.x_client_id and settings.x_client_secret:
        return (settings.x_client_id, settings.x_client_secret)
    return None


def _code_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


class _CallbackServer(HTTPServer):
    def __init__(self, server_address: tuple[str, int], state: str):
        self.expected_state = state
        self.result: dict[str, str] = {}
        super().__init__(server_address, _OAuthCallbackHandler)


class _OAuthCallbackHandler(BaseHTTPRequestHandler):
    server: _CallbackServer

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        state = query.get("state", [""])[0]
        if state != self.server.expected_state:
            self.server.result = {"error": "OAuth state mismatch."}
            self._respond("OAuth state mismatch. You can close this tab.", status=400)
            return
        if "error" in query:
            self.server.result = {"error": query.get("error_description", query["error"])[0]}
            self._respond("X authorization was rejected. You can close this tab.", status=400)
            return
        code = query.get("code", [""])[0]
        if not code:
            self.server.result = {"error": "OAuth callback did not include a code."}
            self._respond("OAuth callback did not include a code.", status=400)
            return
        self.server.result = {"code": code}
        self._respond("X bookmark memory is authorized. You can close this tab.")

    def log_message(self, format: str, *args: object) -> None:
        return

    def _respond(self, body: str, *, status: int = 200) -> None:
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)
