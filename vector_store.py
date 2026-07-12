"""Chroma vektör katmanı (v2) — OpenAI embeddings, metadata pre-filter."""
import logging
from typing import List, Optional

import chromadb
from chromadb.utils import embedding_functions

from config import (CHROMA_DIR, COLLECTION_NAME, EMBEDDING_MODEL,
                    EMBED_BATCH_SIZE, OPENAI_API_KEY, OPENAI_BASE_URL)

logger = logging.getLogger(__name__)


def get_collection():
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY yok; .env dosyasını doldurun.")
    kwargs = {"api_key": OPENAI_API_KEY, "model_name": EMBEDDING_MODEL}
    if OPENAI_BASE_URL:
        kwargs["api_base"] = OPENAI_BASE_URL   # boşsa gerçek OpenAI (varsayılan)
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    ef = embedding_functions.OpenAIEmbeddingFunction(**kwargs)
    return client.get_or_create_collection(
        COLLECTION_NAME, embedding_function=ef,
        metadata={"hnsw:space": "cosine"})


def upsert_chunks(collection, chunks) -> int:
    total = 0
    for i in range(0, len(chunks), EMBED_BATCH_SIZE):
        batch = chunks[i:i + EMBED_BATCH_SIZE]
        collection.upsert(
            ids=[c.chunk_id for c in batch],
            documents=[c.text for c in batch],
            metadatas=[c.metadata for c in batch])
        total += len(batch)
        logger.info("Vektör upsert: %d/%d", total, len(chunks))
    return total


def query_chunks(collection, question: str, ikn: Optional[str] = None,
                 item_slug: Optional[str] = None, n: int = 4,
                 level: str = "child") -> List[dict]:
    conds = [{"level": level}]
    if ikn:
        conds.append({"ikn": ikn})
    if item_slug:
        conds.append({"item_slug": item_slug})
    where = conds[0] if len(conds) == 1 else {"$and": conds}
    res = collection.query(query_texts=[question], n_results=n, where=where)
    return [
        {"id": i, "text": d, "metadata": m, "distance": round(dist, 4)}
        for i, d, m, dist in zip(res["ids"][0], res["documents"][0],
                                 res["metadatas"][0], res["distances"][0])
    ]
