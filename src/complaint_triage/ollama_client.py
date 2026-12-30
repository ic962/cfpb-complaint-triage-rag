from __future__ import annotations

import json
import os
import time
from typing import Any

import requests


class OllamaError(RuntimeError):
    pass


class OllamaClient:
    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: int = 300,
    ) -> None:
        self.base_url = (
            base_url or os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        ).rstrip("/")
        self.model = model or os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
        self.timeout = timeout
        self.session = requests.Session()

    def health(self) -> dict[str, Any]:
        try:
            response = self.session.get(f"{self.base_url}/api/tags", timeout=10)
            response.raise_for_status()
            return response.json()
        except Exception as exc:  # noqa: BLE001
            raise OllamaError(
                f"Ollama server is not reachable at {self.base_url}: {exc}"
            ) from exc

    def require_model(self) -> None:
        payload = self.health()
        names = [item.get("name", "") for item in payload.get("models", [])]
        if self.model not in names and f"{self.model}:latest" not in names:
            raise OllamaError(
                f"Model {self.model!r} not installed. Available: {names}"
            )

    def chat(
        self,
        messages: list[dict[str, str]],
        json_mode: bool = True,
        temperature: float = 0.1,
        num_ctx: int = 4096,
        num_predict: int = 320,
    ) -> tuple[str, dict[str, Any]]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": num_ctx,
                "num_predict": num_predict,
                "top_p": 0.9,
            },
        }
        if os.environ.get("OLLAMA_NUM_GPU") is not None:
            payload["options"]["num_gpu"] = int(os.environ["OLLAMA_NUM_GPU"])
        if json_mode:
            payload["format"] = "json"
        started = time.perf_counter()
        try:
            response = self.session.post(
                f"{self.base_url}/api/chat", json=payload, timeout=self.timeout
            )
            response.raise_for_status()
        except Exception as exc:  # noqa: BLE001
            raise OllamaError(f"Ollama chat request failed: {exc}") from exc
        body = response.json()
        content = body.get("message", {}).get("content", "")
        elapsed = time.perf_counter() - started
        meta = {
            "model": self.model,
            "elapsed_seconds": round(elapsed, 3),
            "prompt_eval_count": body.get("prompt_eval_count"),
            "eval_count": body.get("eval_count"),
            "total_duration_ns": body.get("total_duration"),
            "done_reason": body.get("done_reason"),
        }
        return content, meta

    def chat_json(self, messages: list[dict[str, str]], **kwargs: Any) -> tuple[Any, dict[str, Any]]:
        content, meta = self.chat(messages=messages, json_mode=True, **kwargs)
        text = content.strip()
        if text.startswith("```"):
            text = text.strip("`")
            if text.lower().startswith("json"):
                text = text[4:].lstrip()
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise OllamaError(
                f"Model returned invalid JSON: {exc}; raw={content[:500]!r}"
            ) from exc
        return parsed, meta
