from __future__ import annotations

import uuid
from typing import Any

from qdrant_client import QdrantClient, models

from x_bookmark_memory.config import Settings
from x_bookmark_memory.embeddings import Embedder
from x_bookmark_memory.models import BookmarkRecord, SearchHit
from x_bookmark_memory.timeparse import parse_time, to_unix_seconds


POINT_NAMESPACE = uuid.UUID("e4f83f8d-3aac-4769-a92f-9ce830a4058b")


class VectorStore:
    def __init__(self, settings: Settings):
        if settings.qdrant_url:
            self.client = QdrantClient(
                url=settings.qdrant_url,
                api_key=settings.qdrant_api_key,
            )
        else:
            self.client = QdrantClient(path=str(settings.qdrant_path))
        self.collection = settings.qdrant_collection
        self.embedder = Embedder(settings.embedding_model)
        self.vector_size = self.client.get_embedding_size(settings.embedding_model)

    def ensure_collection(self) -> None:
        if self.client.collection_exists(self.collection):
            return
        self.client.create_collection(
            collection_name=self.collection,
            vectors_config=models.VectorParams(size=self.vector_size, distance=models.Distance.COSINE),
        )

    def close(self) -> None:
        self.client.close()

    def upsert_bookmarks(self, records: list[BookmarkRecord]) -> dict[str, str]:
        self.ensure_collection()
        vectors = self.embedder.embed(record.embedding_text for record in records)
        point_ids: dict[str, str] = {}
        points: list[models.PointStruct] = []
        for record, vector in zip(records, vectors, strict=True):
            point_id = point_id_for_tweet(record.tweet_id)
            point_ids[record.tweet_id] = point_id
            points.append(models.PointStruct(id=point_id, vector=vector, payload=record.payload()))
        if points:
            self.client.upsert(collection_name=self.collection, points=points, wait=True)
        return point_ids

    def search(
        self,
        query: str,
        *,
        limit: int,
        after: str | None = None,
        before: str | None = None,
        date_field: str = "bookmarked",
        author: str | None = None,
        folder: str | None = None,
    ) -> list[SearchHit]:
        self.ensure_collection()
        vector = self.embedder.embed_one(query)
        results = self.client.query_points(
            collection_name=self.collection,
            query=vector,
            query_filter=self._filter(
                after=after,
                before=before,
                date_field=date_field,
                author=author,
                folder=folder,
            ),
            limit=limit,
            with_payload=True,
        )
        return [_hit_from_point(point) for point in results.points]

    def _filter(
        self,
        *,
        after: str | None,
        before: str | None,
        date_field: str,
        author: str | None,
        folder: str | None,
    ) -> models.Filter:
        must: list[models.Condition] = [
            models.FieldCondition(key="source_type", match=models.MatchValue(value="x_bookmark"))
        ]
        if after or before:
            field = (
                "tweet_created_ts"
                if date_field in {"tweet", "tweet_created", "tweet_created_at"}
                else "first_seen_bookmarked_ts"
            )
            must.append(
                models.FieldCondition(
                    key=field,
                    range=models.Range(
                        gte=to_unix_seconds(parse_time(after)),
                        lte=to_unix_seconds(parse_time(before, end_of_day=True)),
                    ),
                )
            )
        if author:
            normalized = author.removeprefix("@")
            must.append(
                models.FieldCondition(
                    key="author_username",
                    match=models.MatchValue(value=normalized),
                )
            )
        if folder:
            must.append(models.FieldCondition(key="folder_names", match=models.MatchValue(value=folder)))
        return models.Filter(must=must)


def point_id_for_tweet(tweet_id: str) -> str:
    return str(uuid.uuid5(POINT_NAMESPACE, f"x-bookmark:{tweet_id}"))


def _hit_from_point(point: Any) -> SearchHit:
    payload = point.payload or {}
    return SearchHit(
        tweet_id=str(payload.get("tweet_id") or point.id),
        score=getattr(point, "score", None),
        url=str(payload.get("url") or ""),
        text=str(payload.get("text") or ""),
        author_username=payload.get("author_username"),
        author_name=payload.get("author_name"),
        tweet_created_at=payload.get("tweet_created_at"),
        first_seen_bookmarked_at=payload.get("first_seen_bookmarked_at"),
        folder_names=list(payload.get("folder_names") or []),
        payload=payload,
    )
