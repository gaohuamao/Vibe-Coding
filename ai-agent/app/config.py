# -*- coding: utf-8 -*-
"""配置：从环境变量 / .env 读取。"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent

load_dotenv(PROJECT_DIR / ".env")

# Ollama 服务地址
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")

# 模型上下文长度：Ollama 默认 4096，技能目录 + 工具描述 + 历史容易把窗口撑满
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))

# 会话数据目录（向量库也放这里）
DATA_DIR = Path(os.getenv("AI_AGENT_DATA_DIR", PROJECT_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
SESSIONS_FILE = DATA_DIR / "sessions.json"

# ============================================================ 向量库（Chroma）
CHROMA_DIR = Path(os.getenv("CHROMA_DIR", DATA_DIR / "chroma"))
CHROMA_DIR.mkdir(parents=True, exist_ok=True)

# 向量化模型（Ollama 里的 embedding 模型，需先 ollama pull）
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3")

# 检索返回条数
RETRIEVE_TOP_K = int(os.getenv("RETRIEVE_TOP_K", "4"))

# ============================================================ 精排（Rerank）
# 开启后：向量粗召回 RETRIEVE_FETCH_K 条 → 交叉编码器精排 → 取 RETRIEVE_TOP_K 条
RERANK_ENABLED = os.getenv("RERANK_ENABLED", "true").lower() in {"1", "true", "yes", "on"}
# FlashRank 模型名与缓存目录（模型文件缺失且无法联网时自动降级为纯向量检索）
RERANK_MODEL = os.getenv("RERANK_MODEL", "ms-marco-MultiBERT-L-12")
RERANK_MODEL_DIR = Path(os.getenv("RERANK_MODEL_DIR", DATA_DIR / "rerank"))
# 粗召回候选数（精排的输入规模，建议 top_k 的 4–5 倍）
RETRIEVE_FETCH_K = int(os.getenv("RETRIEVE_FETCH_K", "20"))
# 精排分数下限（FlashRank 输出 0–1，0 表示完全无关）
RERANK_MIN_SCORE = float(os.getenv("RERANK_MIN_SCORE", "0.3"))

# 文档切片参数（字符数）
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "800"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "120"))
