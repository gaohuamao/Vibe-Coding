# -*- coding: utf-8 -*-
"""Chroma 向量库：本地持久化 + Ollama 向量化，作为后续 RAG 检索底座。

用法：
    from .vectorstore import add_texts, search, stats
    add_texts(["第一段知识", "第二段知识"], [{"source": "manual"}])
    search("问什么", k=4)
"""
from functools import lru_cache

from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings
from langsmith import traceable

from .config import (
    CHROMA_DIR,
    EMBED_MODEL,
    OLLAMA_BASE_URL,
    RERANK_ENABLED,
    RETRIEVE_FETCH_K,
    RETRIEVE_TOP_K,
)
from .rerank import rerank_hits

COLLECTION = "knowledge"


@lru_cache(maxsize=1)
def get_embeddings() -> OllamaEmbeddings:
    return OllamaEmbeddings(model=EMBED_MODEL, base_url=OLLAMA_BASE_URL)


@lru_cache(maxsize=1)
def get_vectorstore(collection: str = COLLECTION) -> Chroma:
    return Chroma(
        collection_name=collection,
        embedding_function=get_embeddings(),
        persist_directory=str(CHROMA_DIR),
        collection_metadata={"hnsw:space": "cosine"},
    )


def add_texts(
    texts: list[str],
    metadatas: list[dict] | None = None,
    ids: list[str] | None = None,
    collection: str = COLLECTION,
) -> list[str]:
    """写入文本并向量化，返回写入的 id。"""
    store = get_vectorstore(collection)
    return store.add_texts(texts=texts, metadatas=metadatas, ids=ids)


def _trim_hits(hits: list[dict]) -> list[dict]:
    """trace 里只保留摘要，避免上传整段原文。"""
    return [
        {
            "score": h.get("score"),
            "source": (h.get("metadata") or {}).get("source"),
            "chunk": (h.get("metadata") or {}).get("chunk"),
            "preview": (h.get("content") or "")[:60],
        }
        for h in hits
    ]


@traceable(run_type="retriever", name="chroma.vector_search", process_outputs=_trim_hits)
def search(query: str, k: int = RETRIEVE_TOP_K, collection: str = COLLECTION) -> list[dict]:
    """相似度检索，按余弦相似度返回 top-k（1 最相关）。"""
    store = get_vectorstore(collection)
    results = store.similarity_search_with_score(query, k=k)
    return [
        {
            "content": doc.page_content,
            "metadata": doc.metadata,
            "score": round(1.0 - float(distance), 4),  # cosine 距离 -> 相似度
        }
        for doc, distance in results
    ]


def retrieve(
    query: str,
    k: int = RETRIEVE_TOP_K,
    fetch_k: int | None = None,
    collection: str = COLLECTION,
) -> list[dict]:
    """两段式检索：向量粗召回 fetch_k 条 → 精排 → 返回 top_k。"""
    fetch_k = max(fetch_k or RETRIEVE_FETCH_K, k)
    hits = search(query, k=fetch_k, collection=collection)
    return rerank_hits(query, hits, top_k=k)


def warmup() -> None:
    """启动时预热精排模型，避免第一条查询等十几秒；失败只记日志。"""
    if not RERANK_ENABLED:
        return
    try:
        from .rerank import get_ranker

        get_ranker()
    except Exception as e:  # noqa: BLE001
        import logging

        logging.getLogger(__name__).warning("精排模型预热失败（将降级为向量检索）：%s", e)


def stats(collection: str = COLLECTION) -> dict:
    store = get_vectorstore(collection)
    col = store._collection
    count = col.count()
    dim = None
    if count:
        try:
            emb = col.get(limit=1, include=["embeddings"])["embeddings"]
            dim = len(emb[0])
        except Exception:  # noqa: BLE001
            dim = None
    return {
        "collection": collection,
        "count": count,
        "dim": dim,
        "rerank": RERANK_ENABLED,
        "persist_dir": str(CHROMA_DIR),
        "embed_model": EMBED_MODEL,
    }


def list_documents(collection: str = COLLECTION) -> list[dict]:
    """按来源文件聚合：每个文件有多少切片。"""
    col = get_vectorstore(collection)._collection
    data = col.get(include=["metadatas"])
    agg: dict[str, dict] = {}
    for meta in data["metadatas"]:
        meta = meta or {}
        src = meta.get("source") or "未知来源"
        item = agg.setdefault(src, {"source": src, "chunks": 0, "total_chunks": 0})
        item["chunks"] += 1
        item["total_chunks"] = max(item["total_chunks"], int(meta.get("total_chunks") or 0))
    return sorted(agg.values(), key=lambda x: (-x["chunks"], x["source"]))


def list_chunks(
    source: str | None = None,
    limit: int = 20,
    offset: int = 0,
    collection: str = COLLECTION,
) -> dict:
    """列出切片原文与元数据，可按来源过滤、分页。"""
    col = get_vectorstore(collection)._collection
    where = {"source": source} if source else None
    data = col.get(where=where, include=["documents", "metadatas"])
    ids, docs, metas = data["ids"], data["documents"], data["metadatas"]
    order = sorted(
        range(len(ids)),
        key=lambda i: ((metas[i] or {}).get("source") or "", int((metas[i] or {}).get("chunk") or 0)),
    )
    total = len(order)
    page = order[offset : offset + limit]
    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "items": [
            {
                "id": ids[i],
                "text": docs[i],
                "metadata": metas[i] or {},
                "chars": len(docs[i] or ""),
            }
            for i in page
        ],
    }


def delete_source(source: str, collection: str = COLLECTION) -> int:
    """删除某个来源文件的全部切片，返回删除条数。"""
    col = get_vectorstore(collection)._collection
    before = col.count()
    col.delete(where={"source": source})
    return before - col.count()


def delete_collection(collection: str = COLLECTION) -> None:
    """清空整个集合（谨慎使用）。"""
    store = get_vectorstore(collection)
    try:
        store.delete_collection()
    finally:
        get_vectorstore.cache_clear()
