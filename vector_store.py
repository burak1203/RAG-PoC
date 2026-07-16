"""Chroma vektör katmanı (v2) — OpenAI embeddings, metadata pre-filter."""
import logging
from typing import List, Optional

import chromadb
import time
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


def upsert_chunks(collection, chunks, cooldown: float = 1.0, progress_cb=None) -> int:
    existing = set(collection.get(
        ids=[c.chunk_id for c in chunks], include=[])["ids"])
    todo = [c for c in chunks if c.chunk_id not in existing]

    # Mevcut chunk'ların metadata'sını tazele (embedding YOK, bedava):
    # linking sonradan değişmiş olabilir (item_slug, linked, is_bom_table).
    refresh = [c for c in chunks if c.chunk_id in existing]
    if refresh:
        collection.update(
            ids=[c.chunk_id for c in refresh],
            metadatas=[c.metadata for c in refresh])
        logger.info("Vektör: %d mevcut chunk'ın metadata'sı tazelendi", len(refresh))
    
    total = 0
    for i in range(0, len(todo), EMBED_BATCH_SIZE):
        batch = todo[i:i + EMBED_BATCH_SIZE]
        collection.upsert(
            ids=[c.chunk_id for c in batch],
            documents=[c.text for c in batch],
            metadatas=[c.metadata for c in batch])
        total += len(batch)
        if progress_cb:
            progress_cb("embed", total, len(todo), "")
        logger.info("Vektör upsert: %d/%d", total, len(todo))
        if i + EMBED_BATCH_SIZE < len(todo):
            time.sleep(cooldown)
    return total


def query_chunks(collection, question: str, ikn: Optional[str] = None,
                 item_slug: Optional[str] = None, n: int = 4,
                 level: str = "child", exclude_bom: bool = True) -> List[dict]:
    conds = [{"level": level}]
    if exclude_bom:
        conds.append({"is_bom_table": False})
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