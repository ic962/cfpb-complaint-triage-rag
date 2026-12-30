from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

import numpy as np


def _configure_hf_environment() -> None:
    """Use the accessible mirror by default while keeping official HF optional."""
    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")


class Embedder:
    def __init__(
        self,
        model_name: str = "BAAI/bge-small-en-v1.5",
        cache_folder: str | Path | None = None,
        device: str | None = None,
    ) -> None:
        _configure_hf_environment()
        if cache_folder:
            cache_root = Path(cache_folder)
            model_cache = cache_root / ("models--" + model_name.replace("/", "--"))
            if model_cache.exists():
                # Avoid repeated metadata calls / rate limits once weights exist.
                os.environ.setdefault("HF_HUB_OFFLINE", "1")
        import torch
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        if self.device.startswith("cuda"):
            torch.backends.cuda.matmul.allow_tf32 = True
        self.model = SentenceTransformer(
            model_name,
            device=self.device,
            cache_folder=str(cache_folder) if cache_folder else None,
        )
        self.model.max_seq_length = 512
        get_dim = getattr(self.model, "get_embedding_dimension", None)
        if callable(get_dim):
            self.dimension = int(get_dim())
        else:
            self.dimension = int(self.model.get_sentence_embedding_dimension())

    def encode(
        self, texts: Iterable[str], batch_size: int = 128
    ) -> np.ndarray:
        texts = list(texts)
        if not texts:
            return np.zeros((0, self.dimension), dtype="float32")
        vectors = self.model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
            device=self.device,
        )
        return np.asarray(vectors, dtype="float32")

    def encode_one(self, text: str) -> np.ndarray:
        return self.encode([text], batch_size=1)[0]

    def encode_query(self, text: str, query_prefix: str | None = None) -> np.ndarray:
        # BGE v1.5 recommends an instruction prefix for short query-to-passage
        # retrieval; document embeddings deliberately remain unprefixed.
        prefix = (
            "Represent this sentence for searching relevant passages: "
            if query_prefix is None
            else query_prefix
        )
        return self.encode_one(prefix + text)
