# -*- coding: utf-8 -*-
"""Ollama HTTP 代理客户端（异步，httpx）。"""
import httpx

from .config import OLLAMA_BASE_URL


async def _stream_lines(method: str, path: str, payload: dict):
    """向 Ollama 发起流式请求，逐行 yield NDJSON 字符串。"""
    async with httpx.AsyncClient(timeout=None) as client:
        async with client.stream(method, f"{OLLAMA_BASE_URL}{path}", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line.strip():
                    yield line


async def stream_chat(model: str, messages: list, options: dict | None = None):
    payload = {"model": model, "messages": messages, "stream": True}
    if options:
        payload["options"] = options
    async for line in _stream_lines("POST", "/api/chat", payload):
        yield line


async def chat(model: str, messages: list, options: dict | None = None) -> dict:
    """非流式对话，返回完整响应。"""
    payload = {"model": model, "messages": messages, "stream": False}
    if options:
        payload["options"] = options
    async with httpx.AsyncClient(timeout=None) as client:
        r = await client.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload)
        r.raise_for_status()
        return r.json()


async def list_models() -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
        r.raise_for_status()
        return r.json()


async def pull_model(name: str, insecure: bool = False):
    payload = {"name": name, "stream": True, "insecure": insecure}
    async for line in _stream_lines("POST", "/api/pull", payload):
        yield line


async def delete_model(name: str) -> dict:
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.request("DELETE", f"{OLLAMA_BASE_URL}/api/delete", json={"name": name})
        r.raise_for_status()
        return r.json()
