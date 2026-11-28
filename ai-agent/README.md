# AI Agent · 私有化部署

一个可运行的**本地大模型助手**：FastAPI 后端代理本机 Ollama，前端用原生 HTML/CSS/JS（无构建步骤），目标是在内网/离线环境完成 AI Agent 的私有化部署。

## 当前能力

- ✅ 多轮对话（流式输出，打字机效果）
- ✅ 模型切换（读取 Ollama 本地模型列表）
- ✅ 会话历史（本地 JSON 持久化，可新建/切换/删除）
- ✅ **LangGraph Agent**：工具调用（function calling）+ 多步 ReAct 循环 + 记忆（checkpointer）
- ✅ 内置工具：`calculator`（安全算术）、`get_current_time`（当前时间）、`search_knowledge`（知识库检索）
- ✅ 后端代理 Ollama，避免浏览器直连的 CORS 问题
- ✅ **Chroma 向量库**：本地持久化 + Ollama 向量化，提供写入 / 检索 API（RAG 底座）
- ✅ **文档导入**：页面上传 txt / md / pdf → 解析 → 切片 → 入库（侧栏「知识库」按钮）
- ✅ **切片浏览 / 文档管理**：侧栏点击文档名查看全部切片原文（含段落号、字数、来源），可单文档删除或一键清空
- ✅ **两段式检索（RAG + Rerank）**：向量粗召回 20 条 → FlashRank 交叉编码器精排 → 取 top-k 并过滤低分片段
- ✅ **回答带引用**：system prompt 强制标注「（来源：文件名 第N段）」，无依据时直说“知识库中没有相关内容”

## 技术栈

- 后端：Python 3.10+ / FastAPI / Uvicorn
- Agent：LangChain（`langchain-ollama`）+ LangGraph（`create_react_agent`）
- Ollama 代理：httpx（异步流式透传）
- 前端：原生 HTML / CSS / JS（无 Node 构建链）
- 存储：JSON 文件（会话历史）+ InMemorySaver（Agent 记忆，后续换 SQLite）+ Chroma（向量库）
- 检索：bge-m3（双塔，1024 维）+ FlashRank（ONNX cross-encoder 精排，无需 torch）

## 目录结构

```
ai-agent/
├── app/
│   ├── main.py          # FastAPI 入口：页面 + 代理 API
│   ├── agent.py         # LangGraph Agent（工具调用 + 多步循环 + 记忆）
│   ├── tools.py         # Agent 工具（calculator / get_current_time）
│   ├── vectorstore.py   # Chroma 向量库（写入 / 检索 / 统计 / 两段式 retrieve）
│   ├── rerank.py        # 精排（FlashRank 交叉编码器重排，含降级）
│   ├── ingest.py        # 文档解析与切片（txt / md / pdf → Chroma）
│   ├── config.py        # 配置（Ollama 地址、数据目录、向量库、embedding 模型）
│   ├── schemas.py       # Pydantic 请求/响应模型
│   ├── ollama_client.py # Ollama 代理客户端（流式）
│   ├── sessions.py      # 会话历史存储
│   ├── skills.py        # 技能：SKILL.md 发现 / 按需加载 / 增删改查
│   └── static/          # 前端（index.html / style.css / app.js）
├── skills/              # 技能目录，一个技能一个文件夹（skills/<name>/SKILL.md）
├── requirements.txt
└── README.md
```

## 快速开始

前置条件：已安装 Ollama 并 `ollama serve` 正在运行（默认 `127.0.0.1:11434`）。

```bash
cd ai-agent

# 1. 创建虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 2. 安装依赖
pip install -r requirements.txt

# 3. 启动（默认端口 8001，避免与同仓库 titanium-demo 的 8000 冲突）
uvicorn app.main:app --host 127.0.0.1 --port 8001
```

浏览器打开 **http://127.0.0.1:8001**。

## 配置（环境变量）

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama 服务地址 |
| `AI_AGENT_DATA_DIR` | `./data` | 会话数据目录（后续向量库也放这里） |
| `CHROMA_DIR` | `./data/chroma` | Chroma 持久化目录 |
| `EMBED_MODEL` | `bge-m3` | Ollama 向量化模型（需先 `ollama pull bge-m3`） |
| `RETRIEVE_TOP_K` | `4` | 精排后最终返回条数 |
| `RERANK_ENABLED` | `true` | 是否启用精排（关闭则只用向量粗召回） |
| `RERANK_MODEL` | `ms-marco-MultiBERT-L-12` | FlashRank 模型名 |
| `RERANK_MODEL_DIR` | `./data/rerank` | 精排模型目录（需含 `<RERANK_MODEL>/` 子目录，缺失自动降级） |
| `RETRIEVE_FETCH_K` | `20` | 粗召回候选数（精排输入规模） |
| `RERANK_MIN_SCORE` | `0.3` | 精排分数下限，低于此值丢弃 |
| `CHUNK_SIZE` | `800` | 文档切片大小（字符） |
| `CHUNK_OVERLAP` | `120` | 切片重叠（字符） |

可复制一份 `.env` 到项目根目录自定义（`.env` 已被 `.gitignore` 忽略），模板见 `.env.example`。

### 精排模型准备（首次）

模型文件约 99MB，放在 `data/rerank/ms-marco-MultiBERT-L-12/`。国内网络 HuggingFace 常连不通，用镜像手动下载：

```bash
mkdir -p data/rerank && curl -L -o /tmp/fr.zip \
  https://hf-mirror.com/prithivida/flashrank/resolve/main/ms-marco-MultiBERT-L-12.zip
unzip -oq /tmp/fr.zip -d data/rerank
```

目录缺失时不会联网下载，检索自动降级为纯向量（日志里有一条 `精排不可用，降级为向量排序` 警告）。

## 调用链可视化（LangSmith）

本地追踪看 `trace_agent.py`；要图形化看调用树，开启 LangSmith：

1. 注册 https://smith.langchain.com ，**Settings → API Keys → Create API Key**，复制 `lsv2_pt_...`（只显示一次）。
2. 在 `ai-agent/.env` 写入：

```bash
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_pt_xxx
LANGSMITH_PROJECT=ai-agent
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
```

3. 重启 uvicorn（或直接跑 `trace_agent.py`），每次对话自动上报。
4. 验证配置：`./.venv/bin/python trace_agent.py --check`

查看位置：

- **Tracing Projects → ai-agent → Runs**：列表页，点开一条 run 就是树状调用链
  `chat-<thread_id>` → `LangGraph` → `agent`（聊天模型）→ `tools`（工具）→ `agent`（最终回答）。
- 过滤：搜索框支持 `metadata.session_id = "xxx"`、`tags = "ai-agent"`、`status = "error"` 等。
- **Threads** 视图会按 `thread_id` 聚合多轮对话（`agent.py` 已把 `session_id` 写进 metadata）。
- 点单条 LLM run 的 **Playground** 可用该输入重跑；**Add to dataset** 可做回归评测。

> 数据外发提醒：开启后 prompt、工具参数与结果会上传到 LangSmith 云端。若数据敏感，可自托管 LangSmith（企业版）或改用开源的 Langfuse。

## API 一览

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/models` | 列出本地模型 |
| POST | `/api/models/pull` | 拉取模型（SSE 进度） |
| DELETE | `/api/models/{name}` | 删除模型 |
| GET/POST | `/api/sessions` | 列出 / 新建会话 |
| GET/PUT/DELETE | `/api/sessions/{id}` | 读 / 更新 / 删会话 |
| POST | `/api/chat` | LangGraph Agent 流式对话（SSE：token / tool / tool_result） |
| GET | `/api/knowledge/stats` | 向量库统计（集合名 / 条数 / 向量维度 / 目录 / 向量模型） |
| POST | `/api/knowledge` | 写入知识：`{"texts": [...], "metadatas": [...]}`，自动向量化 |
| POST | `/api/knowledge/search` | 两段式检索：粗召回 + 精排，`score` 为精排分、`vector_score` 为余弦相似度 |
| POST | `/api/knowledge/upload` | 上传文档（multipart `files`，支持 txt/md/pdf），自动切分入库 |
| GET | `/api/knowledge/documents` | 按来源文件列出知识库内容与切片数 |
| GET | `/api/knowledge/chunks` | 查看切片原文（`source` / `limit` / `offset` 分页） |
| DELETE | `/api/knowledge/documents?source=xxx` | 删除某个来源文件的全部切片 |
| DELETE | `/api/knowledge/all` | 清空整个知识库 |
| GET | `/api/skills` | 技能列表 + 当前技能目录（注入系统提示的那份） |
| GET | `/api/skills/{name}` | 读取单个 SKILL.md 详情（含正文） |
| POST | `/api/skills` | 新建技能 `{name, description, tools, body}`，重名返回 409 |
| PUT | `/api/skills/{name}` | 覆盖更新技能内容，改完立即生效（无需重启） |
| DELETE | `/api/skills/{name}` | 删除技能（删 `skills/<name>/SKILL.md` 及其空目录） |

## 路线图

1. ✅ **接入 LangChain / LangGraph**：`/api/chat` 已升级为 LangGraph ReAct Agent——工具调用（function calling）、多步循环、记忆（checkpointer）。内置 `calculator` / `get_current_time` 两个工具。Ollama 的 `gemma4` 已支持 `tools` 能力。记忆目前用 `InMemorySaver`（进程内，重启即清空），后续换 `SqliteSaver` 持久化。
2. ✅ **向量数据库**：已接入 Chroma（`langchain-chroma` + `chromadb`），数据落在 `data/chroma/`，写入与检索走 `/api/knowledge`。
3. **向量化（Embedding）模型**：通过 Ollama 拉取 embedding 模型（默认 `bge-m3`，中文效果好；也可用 `nomic-embed-text`），`ollama pull bge-m3` 后在 `.env` 里改 `EMBED_MODEL`。
4. ✅ **RAG 问答（闭环）**：`search_knowledge` 工具接入 Agent，模型会自动检索 Chroma 并引用片段作答；文档通过侧栏「知识库」上传 txt/md/pdf，自动解析、切片（默认 800/120）、向量化入库。
5. **权限与部署**：内网部署、鉴权、HTTPS、日志与监控。

> 说明：LangChain / LangGraph 是「Agent 编排 + 工作流」框架，用于把模型、工具、记忆、检索串起来；模型本身的训练/微调不在本工程范围内（本地推理由 Ollama 负责）。
