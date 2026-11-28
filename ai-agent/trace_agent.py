# -*- coding: utf-8 -*-
"""查看 LangChain / LangGraph 的完整调用过程。

用法：
    .venv/bin/python trace_agent.py "帮我算 (12+8)*3，再告诉我现在几点"
    .venv/bin/python trace_agent.py --model gemma4:e4b --mode events "..."
    .venv/bin/python trace_agent.py --graph          # 只看图结构（Mermaid）
    .venv/bin/python trace_agent.py --check          # 检查 LangSmith 追踪是否已生效

mode:
    debug  （默认）图视角：节点 task 开始/结束、LLM 消息流、状态更新
    events        链视角：astream_events 全量事件（chain / llm / tool / retriever ...）
"""
import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

# 必须在导入 langchain/langgraph 之前加载 .env，否则 tracing 开关读不到
load_dotenv(Path(__file__).resolve().parent / ".env")

from langchain_core.messages import HumanMessage

from app.agent import build_agent


def log(tag: str, msg: str = "") -> None:
    print(f"[{_ELAPSED():>7.2f}s] {tag:<14} {msg}", flush=True)


_T0 = time.perf_counter()


def _ELAPSED() -> float:
    return time.perf_counter() - _T0


def _brief(value, limit: int = 500) -> str:
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, ensure_ascii=False, default=str)
        except Exception:  # noqa: BLE001
            text = str(value)
    text = text.replace("\n", " ")
    return text if len(text) <= limit else text[:limit] + f"...(共{len(text)}字)"


def _chunk_text(chunk) -> str:
    content = getattr(chunk, "content", chunk)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            c if isinstance(c, str) else (c.get("text", "") if isinstance(c, dict) else "")
            for c in content
        )
    return ""


async def run_debug(agent, message: str, model: str) -> None:
    config = {"configurable": {"thread_id": f"trace-{int(time.time())}"}}
    streaming_text = False

    async for mode, chunk in agent.astream(
        {"messages": [HumanMessage(content=message)]},
        config=config,
        stream_mode=["debug", "messages", "updates"],
    ):
        if mode == "debug":
            kind = chunk.get("type")
            payload = chunk.get("payload", {})
            if kind == "task":
                name = payload.get("name")
                inputs = payload.get("input")
                if isinstance(inputs, dict) and "messages" in inputs:
                    last = inputs["messages"][-1]
                    log("▶ 节点", f"{name} | 输入消息={type(last).__name__}: {_brief(getattr(last, 'content', last), 120)}")
                else:
                    log("▶ 节点", f"{name} | 输入={_brief(inputs, 160)}")
            elif kind == "task_result":
                if streaming_text:
                    print()
                    streaming_text = False
                name = payload.get("name")
                log("✔ 节点", f"{name} | 输出={_brief(payload.get('result'), 200)}")
            elif kind == "checkpoint":
                log("  checkpoint", _brief(payload.get("values", {}).get("messages", [])[-1:], 160))

        elif mode == "messages":
            msg_chunk, meta = chunk
            node = meta.get("langgraph_node", "?")
            # 工具调用意图（stream 模式下以 tool_call_chunk 出现）
            for tc in getattr(msg_chunk, "tool_call_chunks", []) or []:
                if tc.get("name"):
                    streaming_text and print()
                    streaming_text = False
                    log("  → 调用工具", f"{tc['name']} args={_brief(tc.get('args'), 160)}")
            text = _chunk_text(msg_chunk) if node == "agent" else ""  # 工具节点的输出不当作回答打印
            if text:
                if not streaming_text:
                    print(f"[{_ELAPSED():>7.2f}s] ● LLM流式      ({node}) ", end="", flush=True)
                    streaming_text = True
                print(text, end="", flush=True)

        elif mode == "updates":
            if streaming_text:
                print()
                streaming_text = False
            for node, update in chunk.items():
                log("  ⇢ 状态更新", f"{node} -> {_brief(update, 260)}")

    if streaming_text:
        print()


async def run_events(agent, message: str) -> None:
    config = {"configurable": {"thread_id": f"trace-{int(time.time())}"}}
    async for event in agent.astream_events(
        {"messages": [HumanMessage(content=message)]}, config=config, version="v2"
    ):
        kind = event["event"]
        name = event.get("name", "")
        data = event.get("data", {})
        if kind == "on_chat_model_stream":
            text = _chunk_text(data.get("chunk"))
            if text:
                print(text, end="", flush=True)
        elif kind == "on_chat_model_start":
            print()
            log("LLM 开始", f"{name} | 输入消息数={len(data.get('input', {}).get('messages', []))}")
        elif kind == "on_chat_model_end":
            log("LLM 结束", f"{name} | 输出={_brief(getattr(data.get('output'), 'content', data.get('output')), 200)}")
        elif kind in ("on_tool_start", "on_tool_end", "on_tool_error"):
            log(kind.replace("on_", "").upper(), f"{name} | {_brief(data.get('input') or data.get('output'), 260)}")
        elif kind in ("on_chain_start", "on_chain_end"):
            log(kind.replace("on_", "").upper(), name)


def check_langsmith() -> None:
    """打印 LangSmith 追踪配置状态，便于排查“为什么没上报”。"""
    from langsmith import utils

    tracing = utils.tracing_is_enabled()
    api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
    project = (
        os.getenv("LANGSMITH_PROJECT")
        or os.getenv("LANGCHAIN_PROJECT")
        or "default"
    )
    endpoint = (
        os.getenv("LANGSMITH_ENDPOINT")
        or os.getenv("LANGCHAIN_ENDPOINT")
        or "https://api.smith.langchain.com"
    )
    print(f"追踪开关 tracing_is_enabled : {tracing}")
    print(f"API Key 已配置             : {bool(api_key)}  ({'lsv2_pt_****' + api_key[-4:] if api_key else '缺失'})")
    print(f"项目名 project             : {project}")
    print(f"上报地址 endpoint          : {endpoint}")
    print(f"查看入口                   : https://smith.langchain.com  →  Projects → {project}")
    if not tracing:
        print("\n未启用：在 ai-agent/.env 设置 LANGSMITH_TRACING=true 与 LANGSMITH_API_KEY 后重启进程。")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("message", nargs="?", default="帮我算一下 (12+8)*3 等于多少，再告诉我现在几点")
    parser.add_argument("--model", default="gemma4:e4b")
    parser.add_argument("--mode", choices=["debug", "events"], default="debug")
    parser.add_argument("--graph", action="store_true", help="打印 Mermaid 图结构后退出")
    parser.add_argument("--check", action="store_true", help="检查 LangSmith 追踪配置后退出")
    args = parser.parse_args()

    if args.check:
        check_langsmith()
        return

    agent = build_agent(args.model)

    if args.graph:
        print(agent.get_graph().draw_mermaid())
        return

    log("开始", f"model={args.model} mode={args.mode}")
    log("用户输入", args.message)
    if args.mode == "debug":
        await run_debug(agent, args.message, args.model)
    else:
        await run_events(agent, args.message)
    print()
    log("结束", f"总耗时 {_ELAPSED():.2f}s")


if __name__ == "__main__":
    asyncio.run(main())
