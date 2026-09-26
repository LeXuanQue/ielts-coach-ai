"""ChromaDB wrapper: store passage chunks with their embeddings and search them."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import chromadb
from chromadb.api import ClientAPI
from chromadb.config import Settings as ChromaSettings

from ielts_coach.rag.embedding import Embedder
from ielts_coach.schemas import Chunk, Passage, RetrievedChunk

PASSAGE_COLLECTION = "passages"


def make_client(path: Path) -> ClientAPI:
    """Open (or create) a persistent Chroma database in the folder ``path``."""
    return chromadb.PersistentClient(
        path=str(path), settings=ChromaSettings(anonymized_telemetry=False)
    )


class ChunkStore:
    """Stores passage chunks in one Chroma collection and runs similarity queries.

    We compute embeddings ourselves (``embedder``) instead of letting Chroma do it,
    so the same model is used for documents and queries, and tests can swap in a fake.
    """

    def __init__(
        self, client: ClientAPI, embedder: Embedder, collection_name: str = PASSAGE_COLLECTION
    ) -> None:
        self.embedder = embedder
        self._collection = client.get_or_create_collection(
            name=collection_name,
            # Chroma defaults to L2 distance; cosine matches how MiniLM was trained.
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

    def count(self) -> int:
        """Number of chunks currently stored."""
        return self._collection.count()

    def add_chunks(self, chunks: Sequence[Chunk], passage: Passage) -> int:
        """Embed and upsert ``chunks`` of ``passage``; returns how many were written.

        Upsert (not add) means re-running ingest overwrites chunks with the same id.
        """
        if not chunks:
            return 0
        foreign = sorted({c.passage_id for c in chunks if c.passage_id != passage.passage_id})
        if foreign:
            raise ValueError(f"chunks from {foreign} passed with passage {passage.passage_id!r}")

        texts = [chunk.text for chunk in chunks]
        self._collection.upsert(
            ids=[chunk.chunk_id for chunk in chunks],
            documents=texts,
            embeddings=self.embedder.embed(texts),  # type: ignore[arg-type]
            metadatas=[_chunk_metadata(chunk, passage) for chunk in chunks],
        )
        return len(chunks)

    def delete_passage(self, passage_id: str) -> None:
        """Remove every chunk that belongs to ``passage_id``."""
        self._collection.delete(where={"passage_id": passage_id})

    def query_by_embedding(
        self,
        embedding: Sequence[float],
        n_results: int,
        where: Mapping[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        """Return up to ``n_results`` chunks nearest to ``embedding``, best first.

        ``where`` is a Chroma metadata filter, e.g. ``{"topic": "health"}`` or
        ``{"$and": [{"topic": "health"}, {"difficulty": "band_7_8"}]}``.
        ``score`` in the results is cosine similarity = 1 - cosine distance.
        """
        if n_results < 1:
            raise ValueError(f"n_results must be >= 1, got {n_results}")
        total = self.count()
        if total == 0:
            return []

        result = self._collection.query(
            query_embeddings=[list(embedding)],  # type: ignore[arg-type]  # stubs too narrow
            n_results=min(n_results, total),
            where=dict(where) if where else None,
            include=["documents", "metadatas", "distances"],
        )
        documents = (result["documents"] or [[]])[0]
        metadatas = (result["metadatas"] or [[]])[0]
        distances = (result["distances"] or [[]])[0]

        return [
            RetrievedChunk.model_validate(
                {
                    "passage_id": meta["passage_id"],
                    "chunk_index": meta["chunk_index"],
                    "text": document,
                    "score": 1.0 - float(distance),
                    "topic": meta["topic"],
                    "difficulty": meta["difficulty"],
                    "title": meta["title"],
                }
            )
            for document, meta, distance in zip(documents, metadatas, distances, strict=True)
        ]


def _chunk_metadata(chunk: Chunk, passage: Passage) -> dict[str, str | int]:
    # Only flat str/int/float/bool values are allowed in Chroma metadata.
    return {
        "passage_id": chunk.passage_id,
        "chunk_index": chunk.chunk_index,
        "word_count": chunk.word_count,
        "topic": passage.topic,
        "difficulty": passage.difficulty,
        "title": passage.title,
    }
