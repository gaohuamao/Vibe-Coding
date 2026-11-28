# -*- coding: utf-8 -*-
"""Pydantic 请求/响应模型。"""
from typing import List, Literal, Optional

from pydantic import BaseModel


class Message(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str


class AgentChatRequest(BaseModel):
    model: str
    thread_id: str = ""
    message: str


class SessionUpdate(BaseModel):
    title: Optional[str] = None
    model: Optional[str] = None
    messages: Optional[List[Message]] = None


class PullRequest(BaseModel):
    name: str
    insecure: bool = False


class CreateSessionRequest(BaseModel):
    model: str = ""


class KnowledgeAddRequest(BaseModel):
    texts: List[str]
    metadatas: Optional[List[dict]] = None
    ids: Optional[List[str]] = None


class KnowledgeSearchRequest(BaseModel):
    query: str
    k: int = 4


class SkillPayload(BaseModel):
    name: str = ""
    description: str
    tools: str = ""
    body: str = ""
