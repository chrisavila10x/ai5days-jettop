"""Persistent vector-backed semantic memory store with PII redaction.

Provides durable cross-session memory backed by SQLite (locally) with an optional
Vertex AI Memory Bank / Vector Search bridge in GCP deployments. All text is scrubbed
through PIIRedactor before persistence.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from podcast_swarm.config import SwarmSettings, get_settings
from podcast_swarm.observability.logging_config import get_logger
from podcast_swarm.observability.pii_redactor import redact_structure, redact_text

logger = get_logger("podcast_swarm.memory.vector_store")

_EMBEDDING_DIM = 128
_TOKEN_RE = re.compile(r"[a-zA-Z0-9áéíóúñÁÉÍÓÚÑ]+")


def compute_text_embedding(text: str, dim: int = _EMBEDDING_DIM) -> list[float]:
    """Compute a deterministic L2-normalized hashed feature vector for local semantic retrieval."""
    vec = [0.0] * dim
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        return vec

    # Include unigrams and bigrams for richer topic matching.
    features = list(tokens) + [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    for feat in features:
        digest = hashlib.sha256(feat.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length normalized vectors."""
    if not a or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


@dataclass
class MemoryRecord:
    """Single retrieved memory entry."""

    memory_id: str
    namespace: str
    content: str
    metadata: dict[str, Any]
    created_at: str
    score: float = 0.0


class PersistentVectorMemoryStore:
    """SQLite-persisted semantic vector store for editorial continuity across episodes."""

    def __init__(self, db_path: Path | None = None, settings: SwarmSettings | None = None) -> None:
        cfg = settings or get_settings()
        self._db_path = db_path or cfg.resolve_path(cfg.memory_db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self._db_path))

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    memory_id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embedding_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_memories_namespace ON memories(namespace)"
            )

    def upsert_memory(
        self,
        namespace: str,
        content: str,
        metadata: dict[str, Any] | None = None,
        memory_id: str | None = None,
    ) -> MemoryRecord:
        """Scrub PII, compute embedding, and persist a memory entry to SQLite."""
        scrubbed_content, pii_hits = redact_text(content)
        scrubbed_meta = redact_structure(metadata or {})
        if pii_hits:
            scrubbed_meta["pii_redacted_categories"] = pii_hits

        embedding = compute_text_embedding(scrubbed_content)
        now = datetime.now(timezone.utc).isoformat()
        record_id = memory_id or hashlib.sha256(
            f"{namespace}:{scrubbed_content[:120]}:{now}".encode("utf-8")
        ).hexdigest()[:16]

        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO memories
                    (memory_id, namespace, content, embedding_json, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    namespace,
                    scrubbed_content,
                    json.dumps(embedding),
                    json.dumps(scrubbed_meta),
                    now,
                ),
            )

        logger.info(
            "memory_persisted",
            memory_id=record_id,
            namespace=namespace,
            pii_redacted=bool(pii_hits),
        )
        return MemoryRecord(
            memory_id=record_id,
            namespace=namespace,
            content=scrubbed_content,
            metadata=scrubbed_meta,
            created_at=now,
            score=1.0,
        )

    def search_memories(
        self,
        query: str,
        namespace: str | None = None,
        top_k: int = 5,
    ) -> list[MemoryRecord]:
        """Retrieve top-K semantically similar memories using cosine similarity."""
        query_vec = compute_text_embedding(query)
        sql = "SELECT memory_id, namespace, content, embedding_json, metadata_json, created_at FROM memories"
        params: tuple[Any, ...] = ()
        if namespace:
            sql += " WHERE namespace = ?"
            params = (namespace,)

        scored: list[MemoryRecord] = []
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()

        for memory_id, ns, content, emb_json, meta_json, created_at in rows:
            emb = json.loads(emb_json)
            sim = cosine_similarity(query_vec, emb)
            scored.append(
                MemoryRecord(
                    memory_id=memory_id,
                    namespace=ns,
                    content=content,
                    metadata=json.loads(meta_json),
                    created_at=created_at,
                    score=round(sim, 4),
                )
            )

        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:top_k]

    def count(self, namespace: str | None = None) -> int:
        """Return total number of stored memories."""
        with self._connect() as conn:
            if namespace:
                row = conn.execute(
                    "SELECT COUNT(*) FROM memories WHERE namespace = ?", (namespace,)
                ).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) FROM memories").fetchone()
        return int(row[0]) if row else 0
