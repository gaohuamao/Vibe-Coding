# -*- coding: utf-8 -*-
"""FastAPI 入口：页面 + 代理 Ollama 的 API。"""
import asyncio
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import agent, ingest, ollama_client, sessions, skills, vectorstore
from .config import BASE_DIR
from .schemas import (
    AgentChatRequest,
    CreateSessionRequest,
    KnowledgeAddRequest,
    KnowledgeSearchRequest,
    PullRequest,
    SessionUpdate,
    SkillPayload,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # 预热精排模型（首次加载 onnx 较慢，别让第一条检索等十几秒）
    await asyncio.to_thread(vectorstore.warmup)
    yield


app = FastAPI(title="AI Agent · 私有化部署", lifespan=lifespan)


@app.middleware("http")
async def no_cache_static(request, call_next):
    """开发期避免浏览器缓存旧版前端资源。"""
    response = await call_next(request)
    if request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.get("/")
def index():
    return FileResponse(str(BASE_DIR / "static" / "index.html"))


# ============================================================ 模型
@app.get("/api/models")
async def api_models():
    data = await ollama_client.list_models()
    models = [
        {
            "name": m.get("name"),
            "size": m.get("size"),
            "modified_at": m.get("modified_at"),
            "capabilities": m.get("capabilities", []),
            "details": m.get("details", {}),
        }
        for m in data.get("models", [])
    ]
    return {"models": models}


@app.post("/api/models/pull")
async def api_pull_model(payload: PullRequest):
    async def gen():
        try:
            async for line in ollama_client.pull_model(payload.name, payload.insecure):
                yield f"data: {line}\n\n"
        except Exception as e:  # noqa: BLE001
            yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.delete("/api/models/{name}")
async def api_delete_model(name: str):
    try:
        return await ollama_client.delete_model(name)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"删除失败：{e}")


# ============================================================ 会话
@app.get("/api/sessions")
def api_list_sessions():
    return {"sessions": sessions.list_sessions()}


@app.post("/api/sessions")
def api_create_session(payload: CreateSessionRequest):
    return sessions.create_session(payload.model)


@app.get("/api/sessions/{sid}")
def api_get_session(sid: str):
    s = sessions.get_session(sid)
    if not s:
        raise HTTPException(404, "会话不存在")
    return s


@app.put("/api/sessions/{sid}")
def api_update_session(sid: str, update: SessionUpdate):
    s = sessions.update_session(
        sid,
        title=update.title,
        model=update.model,
        messages=[m.model_dump() for m in update.messages]
        if update.messages is not None
        else None,
    )
    if not s:
        raise HTTPException(404, "会话不存在")
    return s


@app.delete("/api/sessions/{sid}")
def api_delete_session(sid: str):
    if not sessions.delete_session(sid):
        raise HTTPException(404, "会话不存在")
    return {"ok": True}


# ============================================================ 知识库（Chroma）
@app.get("/api/knowledge/stats")
def api_knowledge_stats():
    return vectorstore.stats()


@app.post("/api/knowledge")
def api_knowledge_add(req: KnowledgeAddRequest):
    ids = vectorstore.add_texts(req.texts, req.metadatas, req.ids)
    return {"ids": ids, "count": vectorstore.stats()["count"]}


@app.post("/api/knowledge/search")
def api_knowledge_search(req: KnowledgeSearchRequest):
    """两段式检索：向量粗召回 + 精排（返回 score 为精排分数，vector_score 为余弦相似度）。"""
    return {"results": vectorstore.retrieve(req.query, k=req.k)}


@app.post("/api/knowledge/upload")
async def api_knowledge_upload(files: list[UploadFile] = File(...)):
    """上传文档（txt / md / pdf），解析 → 切片 → 向量化入库。"""
    results, errors = [], []
    for f in files:
        data = await f.read()
        try:
            # 解析和向量化都是阻塞调用，放到线程池避免挡住事件循环
            item = await asyncio.to_thread(ingest.ingest_file, f.filename or "unnamed", data)
            results.append(item)
        except Exception as e:  # noqa: BLE001
            errors.append({"file": f.filename, "error": str(e)})
    return {
        "files": [{k: v for k, v in r.items() if k != "ids"} for r in results],
        "errors": errors,
        "count": vectorstore.stats()["count"],
    }


@app.get("/api/knowledge/documents")
def api_knowledge_documents():
    """按来源文件列出知识库内容（切片数）。"""
    return {"documents": vectorstore.list_documents()}


@app.get("/api/knowledge/chunks")
def api_knowledge_chunks(
    source: str | None = None,
    limit: int = 20,
    offset: int = 0,
):
    """查看切片原文（可按 source 过滤、分页）。"""
    return vectorstore.list_chunks(source=source, limit=max(1, min(limit, 100)), offset=max(0, offset))


@app.delete("/api/knowledge/documents")
def api_knowledge_delete_document(source: str):
    """删除某个来源文件的全部切片。"""
    removed = vectorstore.delete_source(source)
    if not removed:
        raise HTTPException(404, f"没有找到来源为 {source} 的切片")
    return {"source": source, "removed": removed, "count": vectorstore.stats()["count"]}


@app.delete("/api/knowledge/all")
def api_knowledge_clear():
    """清空整个知识库。"""
    vectorstore.delete_collection()
    return {"ok": True, "count": 0}


# ============================================================ 技能（SKILL.md 增删改查）
@app.get("/api/skills")
def api_skills_list():
    items = skills.list_skills()
    return {"skills": items, "count": len(items), "catalog": skills.skill_catalog()}


@app.get("/api/skills/{name}")
def api_skill_get(name: str):
    try:
        return skills.read_skill(name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except KeyError:
        raise HTTPException(404, f"技能 {name} 不存在")


@app.post("/api/skills")
def api_skill_create(payload: SkillPayload):
    try:
        return skills.create_skill(
            payload.name, payload.description, payload.body, payload.tools
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    except FileExistsError:
        raise HTTPException(409, f"技能 {payload.name} 已存在")


@app.put("/api/skills/{name}")
def api_skill_update(name: str, payload: SkillPayload):
    try:
        return skills.update_skill(name, payload.description, payload.body, payload.tools)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except KeyError:
        raise HTTPException(404, f"技能 {name} 不存在")


@app.delete("/api/skills/{name}")
def api_skill_delete(name: str):
    try:
        removed = skills.delete_skill(name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not removed:
        raise HTTPException(404, f"技能 {name} 不存在")
    return {"ok": True, "name": name, "count": len(skills.list_skills())}


# ============================================================ 聊天（LangGraph Agent，流式）
@app.post("/api/chat")
async def api_chat(req: AgentChatRequest):
    async def gen():
        try:
            async for ev in agent.stream_agent(req.model, req.thread_id, req.message):
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        except Exception as e:  # noqa: BLE001
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
