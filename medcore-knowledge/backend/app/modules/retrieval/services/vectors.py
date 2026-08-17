from __future__ import annotations

import threading
from dataclasses import dataclass

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.modules.retrieval.models.chunk import Chunk, ChunkEmbedding


@dataclass
class VectorHit:
    chunk_id: int
    document_id: int
    score: float


class MySQLVectorIndex:
    """Process-resident cosine index over float32 BLOBs (document 00, C3)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.chunk_ids = np.empty(0, dtype=np.int64)
        self.doc_ids = np.empty(0, dtype=np.int64)
        self.matrix = np.empty((0, 0), dtype=np.float32)
        self.model = ""
        self.dim = 0

    @property
    def size(self) -> int:
        return int(self.chunk_ids.size)

    def has_vectors(self) -> bool:
        return self.size > 0

    def ensure_table(self, db: Session) -> None:
        bind = db.get_bind()
        ChunkEmbedding.__table__.create(bind, checkfirst=True)

    def load(self, db: Session | None = None) -> int:
        own = db is None
        session = db or SessionLocal()
        try:
            self.ensure_table(session)
            settings = get_settings()
            model = settings.ollama_embed_model
            rows = (
                session.query(ChunkEmbedding, Chunk.document_id)
                .join(Chunk, Chunk.id == ChunkEmbedding.chunk_id)
                .filter(ChunkEmbedding.model == model)
                .all()
            )
            chunk_ids: list[int] = []
            doc_ids: list[int] = []
            vectors: list[np.ndarray] = []
            dim = 0
            for emb, document_id in rows:
                vec = np.frombuffer(emb.vector, dtype=np.float32)
                if vec.size == 0:
                    continue
                if dim and vec.size != dim:
                    continue
                dim = int(vec.size)
                norm = float(np.linalg.norm(vec))
                if norm > 0:
                    vec = vec / norm
                chunk_ids.append(emb.chunk_id)
                doc_ids.append(int(document_id))
                vectors.append(vec.astype(np.float32, copy=False))
            with self._lock:
                self.model = model
                self.dim = dim
                self.chunk_ids = np.asarray(chunk_ids, dtype=np.int64)
                self.doc_ids = np.asarray(doc_ids, dtype=np.int64)
                self.matrix = np.vstack(vectors) if vectors else np.empty((0, dim or 0), dtype=np.float32)
            return self.size
        finally:
            if own:
                session.close()

    def upsert(self, chunk_id: int, document_id: int, vector: np.ndarray) -> None:
        vec = np.asarray(vector, dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec = vec / norm
        with self._lock:
            if self.matrix.size == 0:
                self.dim = int(vec.size)
                self.chunk_ids = np.asarray([chunk_id], dtype=np.int64)
                self.doc_ids = np.asarray([document_id], dtype=np.int64)
                self.matrix = vec.reshape(1, -1)
                return
            if vec.size != self.matrix.shape[1]:
                return
            found = np.where(self.chunk_ids == chunk_id)[0]
            if found.size:
                idx = int(found[0])
                self.matrix[idx] = vec
                self.doc_ids[idx] = document_id
                return
            self.chunk_ids = np.append(self.chunk_ids, np.int64(chunk_id))
            self.doc_ids = np.append(self.doc_ids, np.int64(document_id))
            self.matrix = np.vstack([self.matrix, vec])

    def remove(self, chunk_ids: list[int]) -> None:
        if not chunk_ids:
            return
        with self._lock:
            if self.chunk_ids.size == 0:
                return
            keep = ~np.isin(self.chunk_ids, np.asarray(chunk_ids, dtype=np.int64))
            self.chunk_ids = self.chunk_ids[keep]
            self.doc_ids = self.doc_ids[keep]
            self.matrix = self.matrix[keep] if self.matrix.size else self.matrix

    def query(self, vector: np.ndarray, *, document_ids: set[int] | None = None, top_k: int = 40) -> list[VectorHit]:
        q = np.asarray(vector, dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(q))
        if norm > 0:
            q = q / norm
        with self._lock:
            if self.matrix.size == 0 or q.size != self.matrix.shape[1]:
                return []
            mask = np.ones(self.chunk_ids.size, dtype=bool)
            if document_ids is not None:
                mask &= np.isin(self.doc_ids, np.asarray(list(document_ids), dtype=np.int64))
            if not mask.any():
                return []
            scores = self.matrix[mask] @ q
            chunk_ids = self.chunk_ids[mask]
            doc_ids = self.doc_ids[mask]
        k = min(max(1, top_k), int(scores.size))
        order = np.argpartition(-scores, kth=k - 1)[:k]
        order = order[np.argsort(-scores[order])]
        return [
            VectorHit(chunk_id=int(chunk_ids[i]), document_id=int(doc_ids[i]), score=float(scores[i]))
            for i in order
            if float(scores[i]) > 0.12
        ]


_index: MySQLVectorIndex | None = None


def get_vector_index() -> MySQLVectorIndex:
    global _index
    if _index is None:
        _index = MySQLVectorIndex()
    return _index
