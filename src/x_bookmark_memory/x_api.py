from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import httpx


BOOKMARK_TWEET_FIELDS = ",".join(
    [
        "article",
        "attachments",
        "author_id",
        "context_annotations",
        "conversation_id",
        "created_at",
        "entities",
        "id",
        "lang",
        "note_tweet",
        "public_metrics",
        "referenced_tweets",
        "text",
    ]
)
BOOKMARK_EXPANSIONS = ",".join(
    [
        "author_id",
        "attachments.media_keys",
        "referenced_tweets.id",
        "referenced_tweets.id.author_id",
    ]
)
USER_FIELDS = "id,name,username,verified,verified_type,profile_image_url,description"
MEDIA_FIELDS = "alt_text,media_key,preview_image_url,type,url,width,height"


class XApiError(RuntimeError):
    pass


class XApiCreditsDepletedError(XApiError):
    pass


class XClient:
    def __init__(self, *, access_token: str, base_url: str = "https://api.x.com"):
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=60,
        )

    def close(self) -> None:
        self._client.close()

    def me(self) -> dict[str, Any]:
        payload = self._get("/2/users/me", params={"user.fields": USER_FIELDS})
        return payload["data"]

    def iter_bookmark_pages(
        self,
        user_id: str,
        *,
        max_results: int = 100,
        max_pages: int | None = None,
    ) -> Iterator[dict[str, Any]]:
        token: str | None = None
        page_count = 0
        while True:
            params = {
                "max_results": max_results,
                "tweet.fields": BOOKMARK_TWEET_FIELDS,
                "expansions": BOOKMARK_EXPANSIONS,
                "user.fields": USER_FIELDS,
                "media.fields": MEDIA_FIELDS,
            }
            if token:
                params["pagination_token"] = token
            payload = self._get(f"/2/users/{user_id}/bookmarks", params=params)
            page_count += 1
            yield payload
            token = payload.get("meta", {}).get("next_token")
            if not token or (max_pages is not None and page_count >= max_pages):
                break

    def get_bookmark_folders(self, user_id: str) -> list[dict[str, Any]]:
        token: str | None = None
        folders: list[dict[str, Any]] = []
        while True:
            params: dict[str, Any] = {"max_results": 100}
            if token:
                params["pagination_token"] = token
            payload = self._get(f"/2/users/{user_id}/bookmarks/folders", params=params)
            folders.extend(payload.get("data") or [])
            token = payload.get("meta", {}).get("next_token")
            if not token:
                return folders

    def get_folder_post_ids(self, user_id: str, folder_id: str) -> list[str]:
        token: str | None = None
        post_ids: list[str] = []
        while True:
            params: dict[str, Any] = {}
            if token:
                params["pagination_token"] = token
            payload = self._get(f"/2/users/{user_id}/bookmarks/folders/{folder_id}", params=params)
            post_ids.extend(str(item["id"]) for item in payload.get("data") or [] if item.get("id"))
            token = payload.get("meta", {}).get("next_token")
            if not token:
                return post_ids

    def _get(self, path: str, *, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = self._client.get(path, params=params)
        if response.status_code == 429:
            reset = response.headers.get("x-rate-limit-reset")
            raise XApiError(f"X rate limit exceeded. Reset unix timestamp: {reset or 'unknown'}.")
        if response.status_code == 402:
            raise XApiCreditsDepletedError(
                "X API credits are depleted for this developer account. "
                "Add credits or wait until credits are available, then run sync again."
            )
        if response.status_code >= 400:
            raise XApiError(f"X API request failed: {response.status_code} {response.text}")
        return response.json()
