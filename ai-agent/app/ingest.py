# -*- coding: utf-8 -*-
"""文档导入：txt / md / pdf → 文本 → 切片 → 写入 Chroma。"""
import io
import logging
import re
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from .config import CHUNK_OVERLAP, CHUNK_SIZE
from .vectorstore import add_texts

# pypdf 解析中文字体时会刷大量 cmap 警告，这里安静掉
logging.getLogger("pypdf").setLevel(logging.ERROR)

SUPPORTED_SUFFIXES = {".txt", ".md", ".markdown", ".pdf"}
MAX_BYTES = 20 * 1024 * 1024  # 单文件 20MB 上限
_CJK_GAP = re.compile(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])")


def extract_text(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
        text = "\n\n".join(p for p in pages if p)
        # PDF 里中文常被排成"中 核 特 材"，去掉汉字之间的空格
        return _CJK_GAP.sub("", text)
    if suffix in {".txt", ".md", ".markdown"}:
        for encoding in ("utf-8", "gb18030"):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        return data.decode("utf-8", errors="ignore")
    raise ValueError(f"不支持的文件类型：{suffix}（仅支持 {'/'.join(sorted(SUPPORTED_SUFFIXES))}）")


def split_text(text: str) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", "。", "！", "？", "；", " ", ""],
        keep_separator=True,
    )
    return [s.strip() for s in splitter.split_text(text) if s.strip()]


def ingest_file(filename: str, data: bytes) -> dict:
    """解析单个文件并写入知识库，返回 {source, chunks, ids}。"""
    if len(data) > MAX_BYTES:
        raise ValueError(f"文件过大（{len(data) / 1024 / 1024:.1f}MB），上限 20MB")
    text = extract_text(filename, data).strip()
    if not text:
        raise ValueError("未解析出文本（可能是扫描版 PDF 或空文件）")

    name = Path(filename).name
    chunks = split_text(text)
    metadatas = [
        {"source": name, "chunk": i, "total_chunks": len(chunks)}
        for i in range(len(chunks))
    ]
    ids = add_texts(chunks, metadatas)
    return {"source": name, "chars": len(text), "chunks": len(chunks), "ids": ids}
