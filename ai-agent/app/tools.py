# -*- coding: utf-8 -*-
"""Agent 可用工具。后续 RAG / 向量检索工具也加在这里。"""
import ast
import operator
from datetime import datetime

from langchain_core.tools import tool

from .config import RETRIEVE_TOP_K
from .vectorstore import retrieve as _retrieve


_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _safe_eval(expr: str):
    """仅允许算术表达式，禁止任意代码执行。"""
    node = ast.parse(expr, mode="eval")

    def _eval(n):
        if isinstance(n, ast.Expression):
            return _eval(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN_OPS:
            return _BIN_OPS[type(n.op)](_eval(n.left), _eval(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _BIN_OPS:
            return _BIN_OPS[type(n.op)](_eval(n.operand))
        raise ValueError(f"不支持的表达式: {type(n).__name__}")

    return _eval(node)


@tool
def calculator(expression: str) -> str:
    """计算一个算术表达式（支持 + - * / // % ** 和括号），返回结果字符串。例如 calculator('2*(3+4)')。"""
    try:
        return str(_safe_eval(expression))
    except Exception as e:  # noqa: BLE001
        return f"计算失败：{e}"


@tool
def get_current_time() -> str:
    """获取当前日期和时间，格式如 2026-11-26 20:30:00。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _cite(hit: dict) -> str:
    """拼引用：文件名 + 段落序号（chunk 从 0 开始，展示时 +1）。"""
    meta = hit.get("metadata") or {}
    source = meta.get("source", "未标注")
    chunk = meta.get("chunk")
    total = meta.get("total_chunks")
    if chunk is None:
        return source
    pos = f"第{int(chunk) + 1}段"
    if total:
        pos += f"/共{total}段"
    return f"{source} {pos}"


@tool
def search_knowledge(query: str, k: int = RETRIEVE_TOP_K) -> str:
    """检索本地知识库（Chroma 向量库 + 精排重排）。

    当问题涉及公司制度、项目文档、技术资料、业务流程等"可能已导入知识库"的内容时使用。
    query 用自然语言描述要查的内容，可用中文；k 是返回条数（默认 4）。
    返回若干条相关知识片段、精排相关性分数及来源；知识库为空或无相关内容时返回提示语。
    """
    try:
        hits = _retrieve(query, k=k)
    except Exception as e:  # noqa: BLE001
        return f"知识库检索失败（请确认 Ollama 已启动且向量模型可用）：{e}"
    if not hits:
        return "知识库中暂无相关内容。"
    return "\n\n".join(
        f"[{i}] 相关性 {h['score']}（来源：{_cite(h)}）：\n{h['content']}"
        for i, h in enumerate(hits, 1)
    )


TOOLS = [calculator, get_current_time, search_knowledge]
