from __future__ import annotations

import os
from typing import Any


class QdrantRetriever:
    def __init__(
        self,
        collection_name: str | None = None,
        url: str | None = None,
        local_path: str | None = None,
    ) -> None:
        from qdrant_client import QdrantClient

        # On Windows a system HTTP proxy can intercept localhost requests by
        # httpx (used by qdrant-client). Explicitly bypass it for local Qdrant.
        for key in ("NO_PROXY", "no_proxy"):
            current = os.environ.get(key, "")
            values = [v for v in current.split(",") if v]
            for host in ("127.0.0.1", "localhost"):
                if host not in values:
                    values.append(host)
            os.environ[key] = ",".join(values)
        self.collection_name = collection_name or os.environ.get(
            "QDRANT_COLLECTION", "cfpb_historical_narratives"
        )
        if local_path:
            self.client = QdrantClient(path=local_path)
        else:
            self.client = QdrantClient(
                url=url or os.environ.get("QDRANT_URL", "http://127.0.0.1:6333"),
                timeout=60,
            )

    def collection_info(self) -> Any:
        return self.client.get_collection(self.collection_name)

    def search(self, vector: list[float] | Any, k: int = 5) -> list[dict[str, Any]]:
        try:
            result = self.client.query_points(
                collection_name=self.collection_name,
                query=vector,
                limit=k,
                with_payload=True,
            )
            points = result.points
        except AttributeError:
            points = self.client.search(
                collection_name=self.collection_name,
                query_vector=vector,
                limit=k,
                with_payload=True,
            )
        return [
            {"id": str(point.id), "score": float(point.score), "payload": point.payload}
            for point in points
        ]
