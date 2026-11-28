# -*- coding: utf-8 -*-
"""精排（Rerank）：向量粗召回之后，用交叉编码器对候选逐条打分重排。

粗召回（bge-m3 双塔 + 余弦）负责“别漏”，精排（cross-encoder）负责“别错”。
模型用 FlashRank（ONNX，CPU 几十毫秒），模型文件缺失时自动降级为纯向量检索。
"""
import logging
from functools import lru_cache

from flashrank import Ranker, RerankRequest
from langsmith import traceable

from .config import (
    RERANK_ENABLED,
    RERANK_MIN_SCORE,
    RERANK_MODEL,
    RERANK_MODEL_DIR,
)

logger = logging.getLogger(__name__)


def _trim_inputs(inputs: dict) -> dict:
    """避免把全部候选原文塞进 trace。"""
    return {
        "query": inputs.get("query"),
        "candidates": len(inputs.get("hits") or []),
        "top_k": inputs.get("top_k"),
        "min_score": inputs.get("min_score"),
    }


def _trim_outputs(output: list[dict]) -> list[dict]:
    return [
        {
            "score": h.get("score"),
            "vector_score": h.get("vector_score"),
            "source": (h.get("metadata") or {}).get("source"),
            "chunk": (h.get("metadata") or {}).get("chunk"),
        }
        for h in output
    ]


@lru_cache(maxsize=1)
def get_ranker() -> Ranker:
    """懒加载重排模型；本地无模型文件时不触发下载，直接抛错让上层降级。"""
    model_dir = RERANK_MODEL_DIR / RERANK_MODEL
    if not model_dir.exists():
        raise FileNotFoundError(f"未找到重排模型：{model_dir}")
    return Ranker(model_name=RERANK_MODEL, cache_dir=str(RERANK_MODEL_DIR))


@traceable(
    run_type="retriever",
    name="flashrank.rerank",
    process_inputs=_trim_inputs,
    process_outputs=_trim_outputs,
)
def rerank_hits(
    query: str,
    hits: list[dict],
    top_k: int,
    min_score: float = RERANK_MIN_SCORE,
) -> list[dict]:
    """对候选片段重排，返回 top_k；任何异常都退回原始向量排序。"""
    if not hits:
        return []
    if not RERANK_ENABLED:
        return hits[:top_k]

    try:
        ranker = get_ranker()
        request = RerankRequest(
            query=query,
            passages=[
                {"id": i, "text": hit.get("content", "")}
                for i, hit in enumerate(hits)
            ],
        )
        ranked = ranker.rerank(request)
    except Exception as e:  # noqa: BLE001
        logger.warning("精排不可用，降级为向量排序：%s", e)
        return hits[:top_k]

    out = []
    for item in ranked[:top_k]:
        hit = dict(hits[item["id"]])
        hit["vector_score"] = hit.get("score")       # 保留余弦相似度，便于对比
        hit["score"] = round(float(item["score"]), 4)  # 用精排分数作为最终分数
        if hit["score"] >= min_score:
            out.append(hit)
    return out
