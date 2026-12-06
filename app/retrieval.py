"""Dependency-free retrieval pipeline used by the adaptive router.

It implements the same contract a vector database would expose: ingest,
tokenize, score, and return attributable chunks. Keeping it local makes the
hackathon demo reliable; replacing ``search`` with FAISS/Chroma is isolated.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any


STOP_WORDS = {"a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how", "in", "is", "it", "of", "on", "or", "the", "to", "what", "with", "will"}


def tokenize(text: str) -> list[str]:
    return [word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in STOP_WORDS]


class LocalVectorRetriever:
    def __init__(self) -> None:
        path = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.json"
        self.documents: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
        self.vectors = [Counter(tokenize(f"{item['title']} {item['content']}")) for item in self.documents]

    @staticmethod
    def _cosine(a: Counter[str], b: Counter[str]) -> float:
        dot = sum(a[key] * b[key] for key in a.keys() & b.keys())
        magnitude_a = math.sqrt(sum(value * value for value in a.values()))
        magnitude_b = math.sqrt(sum(value * value for value in b.values()))
        return dot / (magnitude_a * magnitude_b) if magnitude_a and magnitude_b else 0.0

    def search(self, query: str, limit: int = 2) -> list[dict[str, Any]]:
        vector = Counter(tokenize(query))
        scored = [(self._cosine(vector, document_vector), document) for document_vector, document in zip(self.vectors, self.documents)]
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {"id": document["id"], "title": document["title"], "chunk": document["content"], "score": round(score, 2)}
            for score, document in scored[:limit]
            if score > 0
        ]
