"""Semantic search over the L2 ChromaDB index."""

from __future__ import annotations

from typing import Any, Optional

from memory.embedder import (
    COLLECTION_PREFERENCES,
    COLLECTION_SKILLS,
    COLLECTION_STAR_STORIES,
    _make_client,
    _make_ef,
)

_TYPE_TO_COLLECTION = {
    "skill": COLLECTION_SKILLS,
    "star_story": COLLECTION_STAR_STORIES,
    "preference": COLLECTION_PREFERENCES,
}


def query(
    text: str,
    type: str = "skill",
    domain: Optional[str] = None,
    seniority: Optional[str] = None,
    top_k: int = 8,
    client: Any = None,
    embedding_function: Any = None,
) -> list[dict[str, Any]]:
    """Query the L2 ChromaDB semantic index.

    Args:
        text: Natural-language query string.
        type: Collection type — "skill", "star_story", or "preference".
        domain: Optional metadata filter by domain tag.
        seniority: Optional metadata filter by seniority tag.
        top_k: Maximum number of results (capped at collection size).
        client: ChromaDB client — inject in tests.
        embedding_function: EmbeddingFunction — inject in tests.

    Returns:
        List of ``{text, metadata, distance}`` dicts ordered by ascending distance.
        Returns an empty list if the collection is empty or does not exist.

    Raises:
        ValueError: If ``type`` is not one of the known collection types.
    """
    collection_name = _TYPE_TO_COLLECTION.get(type)
    if collection_name is None:
        raise ValueError(
            f"Unknown type: {type!r}. Must be one of {list(_TYPE_TO_COLLECTION)}"
        )

    c = client or _make_client()
    ef = embedding_function or _make_ef()

    try:
        collection = c.get_collection(name=collection_name, embedding_function=ef)
    except Exception:
        return []

    count = collection.count()
    if count == 0:
        return []

    actual_top_k = min(top_k, count)

    where_clauses = []
    if domain:
        where_clauses.append({"domain": {"$eq": domain}})
    if seniority:
        where_clauses.append({"seniority": {"$eq": seniority}})

    where: Optional[dict] = None
    if len(where_clauses) == 1:
        where = where_clauses[0]
    elif len(where_clauses) > 1:
        where = {"$and": where_clauses}

    try:
        kwargs: dict[str, Any] = {
            "query_texts": [text],
            "n_results": actual_top_k,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        results = collection.query(**kwargs)
    except Exception:
        return []

    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    return [
        {"text": doc, "metadata": meta, "distance": dist}
        for doc, meta, dist in zip(documents, metadatas, distances)
    ]
