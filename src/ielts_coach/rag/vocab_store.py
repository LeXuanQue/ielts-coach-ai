"""Chroma collection for vocabulary entries (kept apart from the passage chunks)."""

from collections.abc import Sequence
from typing import Any

from chromadb.api import ClientAPI

from ielts_coach.rag.embedding import Embedder
from ielts_coach.schemas import VocabEntry

VOCAB_COLLECTION = "vocab"


def _document(entry: VocabEntry) -> str:
    """The text that gets embedded: enough meaning for a future semantic vocab search."""
    parts = [f"{entry.headword} ({entry.part_of_speech}): {entry.definition}"]
    if entry.collocations:
        parts.append("Collocations: " + ", ".join(entry.collocations))
    return " ".join(parts)


class VocabStore:
    """Stores vocab entries in Chroma and reads them back by id or by metadata filter.

    ``embedder`` is only needed to write; read-only callers (the API) may pass ``None``
    so they never load the embedding model.
    """

    def __init__(
        self,
        client: ClientAPI,
        embedder: Embedder | None = None,
        collection_name: str = VOCAB_COLLECTION,
    ) -> None:
        self.embedder = embedder
        self._collection = client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

    def count(self) -> int:
        return self._collection.count()

    def add_entries(self, entries: Sequence[VocabEntry]) -> int:
        """Embed and upsert ``entries``; re-running overwrites entries with the same id."""
        if not entries:
            return 0
        if self.embedder is None:
            raise RuntimeError("VocabStore needs an embedder to add entries")
        documents = [_document(entry) for entry in entries]
        self._collection.upsert(
            ids=[entry.vocab_id for entry in entries],
            documents=documents,
            embeddings=self.embedder.embed(documents),  # type: ignore[arg-type]
            metadatas=[
                {
                    "topic": entry.topic,
                    "band_level": entry.band_level,
                    "headword": entry.headword,
                    # Chroma metadata must be flat, so the full entry travels as a JSON string.
                    "entry_json": entry.model_dump_json(),
                }
                for entry in entries
            ],
        )
        return len(entries)

    def get_entry(self, vocab_id: str) -> VocabEntry | None:
        result = self._collection.get(ids=[vocab_id], include=["metadatas"])
        return _entries_from(result["metadatas"])[0] if result["ids"] else None

    def list_entries(
        self, topic: str | None = None, band_level: str | None = None
    ) -> list[VocabEntry]:
        """Entries matching the filters (``None`` = any), sorted by vocab_id."""
        clauses: list[dict[str, str]] = []
        if topic is not None:
            clauses.append({"topic": topic})
        if band_level is not None:
            clauses.append({"band_level": band_level})
        where: dict[str, Any] | None = None
        if len(clauses) == 1:
            where = clauses[0]
        elif clauses:
            where = {"$and": clauses}

        result = self._collection.get(where=where, include=["metadatas"])
        return sorted(_entries_from(result["metadatas"]), key=lambda entry: entry.vocab_id)


def _entries_from(metadatas: Any) -> list[VocabEntry]:
    return [VocabEntry.model_validate_json(meta["entry_json"]) for meta in metadatas or []]
