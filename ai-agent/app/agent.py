# -*- coding: utf-8 -*-
"""LangGraph ReAct Agent：工具调用 + 多步循环 + 记忆（checkpointer）。"""
import json

from langchain_core.messages import HumanMessage
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.prebuilt import create_react_agent

from .config import OLLAMA_BASE_URL, OLLAMA_NUM_CTX
from .skills import load_skill, skill_catalog
from .tools import TOOLS

_memory = InMemorySaver()

SYSTEM_PROMPT = """你是企业内部知识库助手，回答要准确、可追溯。

规则：
1. 涉及公司制度、项目经历、技术资料、业务流程等"可能已导入知识库"的问题，先调用 search_knowledge 检索，再作答。
2. 回答末尾必须列出依据，格式：（来源：文件名 第N段）；多条依据依次列出。
3. 检索结果为空或与问题无关时，直接说"知识库中没有相关内容"，不要编造。
4. 闲聊、算术、时间等与知识库无关的问题，不必检索，正常回答即可。
5. 用户要求"速览/整理/总结某主题资料"这类系统性任务时，先调用 load_skill 取回对应技能说明，再按说明执行。

可用技能（需要时调用 load_skill(name) 获取完整步骤）：
{catalog}"""


def _prompt() -> str:
    return SYSTEM_PROMPT.format(catalog=skill_catalog())


def _llm(model: str) -> ChatOllama:
    return ChatOllama(
        model=model, base_url=OLLAMA_BASE_URL, temperature=0, num_ctx=OLLAMA_NUM_CTX
    )


def build_agent(model: str):
    return create_react_agent(
        _llm(model),
        [*TOOLS, load_skill],
        prompt=_prompt(),
        checkpointer=_memory,
    )


def _chunk_text(chunk) -> str:
    content = chunk.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for c in content:
            if isinstance(c, str):
                parts.append(c)
            elif isinstance(c, dict) and isinstance(c.get("text"), str):
                parts.append(c["text"])
        return "".join(parts)
    return ""


def _stringify(value) -> str:
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False, default=str)
    except Exception:  # noqa: BLE001
        return str(value)


async def stream_agent(model: str, thread_id: str, user_message: str):
    """流式运行 Agent，逐条 yield 事件 dict：token / tool / tool_result。"""
    agent = build_agent(model)
    config = {
        "configurable": {"thread_id": thread_id or "default"},
        # 供 LangSmith 过滤/定位：run 名称、标签、元数据
        "run_name": f"chat-{thread_id or 'default'}",
        "tags": ["ai-agent", model],
        "metadata": {"session_id": thread_id or "default", "model": model},
    }
    async for event in agent.astream_events(
        {"messages": [HumanMessage(content=user_message)]},
        config=config,
        version="v2",
    ):
        kind = event["event"]
        if kind == "on_chat_model_start":
            yield {"type": "model", "name": model}
        elif kind == "on_chat_model_stream":
            text = _chunk_text(event["data"]["chunk"])
            if text:
                yield {"type": "token", "content": text}
        elif kind == "on_tool_start":
            yield {
                "type": "tool",
                "name": event["name"],
                "input": _stringify(event["data"].get("input")),
            }
        elif kind == "on_tool_end":
            out = event["data"].get("output")
            content = getattr(out, "content", out)
            yield {
                "type": "tool_result",
                "name": event["name"],
                "output": _stringify(content),
            }
