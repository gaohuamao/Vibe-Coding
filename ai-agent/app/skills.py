# -*- coding: utf-8 -*-
"""技能（Skill）加载与增删改查：skills/<name>/SKILL.md。

不是 function calling 意义上的"工具"，而是"操作说明书"：
- 系统提示里只放一行目录（name + description），省 token
- 模型判断需要时调用 load_skill(name)，拿到完整步骤后再按步骤执行
- 目录的增删改查直接操作磁盘文件，改完立即生效（下次请求重建 prompt）
"""
import re
import threading
from pathlib import Path

from langchain_core.tools import tool
from langsmith import traceable

from .config import PROJECT_DIR

SKILLS_DIR = Path(PROJECT_DIR) / "skills"

# 技能名规则：小写字母/数字开头，允许 - 和 _，最长 64
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

# SKILL.md 正文缓存（key=name），增删改后必须清掉
_cache: dict[str, str] = {}
_lock = threading.Lock()


def _parse_front_matter(text: str) -> tuple[dict, str]:
    """解析极简 YAML front matter（只支持 key: value 单行）。"""
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    meta: dict[str, str] = {}
    for line in parts[1].strip().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"')
    return meta, parts[2].strip()


def _compose(meta: dict) -> str:
    """把字段拼回 SKILL.md（front matter + 正文）。"""
    head = ["---", f"name: {meta['name']}", f"description: {meta['description']}"]
    if meta.get("tools"):
        head.append(f"tools: {meta['tools']}")
    head.append("---")
    body = meta.get("body", "").strip()
    return "\n".join(head) + "\n\n" + body + "\n"


def _validate_name(name: str) -> str:
    name = (name or "").strip()
    if not _NAME_RE.match(name):
        raise ValueError("技能名只能用小写字母/数字/连字符，且以字母或数字开头，如 knowledge-digest")
    return name


def _skill_path(name: str) -> Path:
    return SKILLS_DIR / _validate_name(name) / "SKILL.md"


def _clear_cache(name: str | None = None) -> None:
    with _lock:
        if name is None:
            _cache.clear()
        else:
            _cache.pop(name, None)


@traceable(run_type="tool", name="skills.discover")
def discover() -> list[dict]:
    """扫描 skills/ 目录，返回 [{name, description, path, body}]。"""
    found = []
    if not SKILLS_DIR.exists():
        return found
    for skill_md in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        meta, body = _parse_front_matter(skill_md.read_text(encoding="utf-8"))
        name = meta.get("name") or skill_md.parent.name
        found.append(
            {
                "name": name,
                "description": meta.get("description", ""),
                "tools": meta.get("tools", ""),
                "path": str(skill_md),
                "body": body,
            }
        )
    return found


@traceable(run_type="tool", name="skills.read")
def _read_skill(name: str) -> str:
    """读取某个技能的完整说明（正文），带进程内缓存。"""
    with _lock:
        if name in _cache:
            return _cache[name]
    for item in discover():
        if item["name"] == name:
            with _lock:
                _cache[name] = item["body"]
            return item["body"]
    available = ", ".join(i["name"] for i in discover()) or "（无）"
    return f"未找到技能 {name}。可用技能：{available}"


def skill_catalog() -> str:
    """给系统提示用的技能目录（每行一个，只有名字和描述）。"""
    items = discover()
    if not items:
        return "（当前没有可加载的技能）"
    return "\n".join(f"- {i['name']}：{i['description']}" for i in items)


# ============================================================ 增删改查（给 API 用）
def list_skills() -> list[dict]:
    """技能列表（不含正文，供侧栏展示）。"""
    items = []
    for item in discover():
        try:
            stat = Path(item["path"]).stat()
            updated = stat.st_mtime
            chars = len(item["body"])
        except OSError:
            updated, chars = None, 0
        items.append(
            {
                "name": item["name"],
                "description": item["description"],
                "tools": item.get("tools", ""),
                "chars": chars,
                "updated_at": updated,
            }
        )
    return items


def read_skill(name: str) -> dict:
    """单个技能详情（含正文），不存在抛 KeyError。"""
    path = _skill_path(name)
    if not path.exists():
        raise KeyError(name)
    meta, body = _parse_front_matter(path.read_text(encoding="utf-8"))
    return {
        "name": meta.get("name") or name,
        "description": meta.get("description", ""),
        "tools": meta.get("tools", ""),
        "body": body,
        "path": str(path),
        "updated_at": path.stat().st_mtime,
    }


def create_skill(name: str, description: str, body: str, tools: str = "") -> dict:
    """新建技能；同名已存在抛 FileExistsError。"""
    name = _validate_name(name)
    if not (description or "").strip():
        raise ValueError("description 不能为空（它决定模型什么时候加载这个技能）")
    path = _skill_path(name)
    if path.exists():
        raise FileExistsError(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        _compose({"name": name, "description": description.strip(), "tools": tools.strip(), "body": body}),
        encoding="utf-8",
    )
    _clear_cache(name)
    return read_skill(name)


def update_skill(name: str, description: str, body: str, tools: str = "") -> dict:
    """覆盖已有技能内容；不存在抛 KeyError。"""
    name = _validate_name(name)
    if not (description or "").strip():
        raise ValueError("description 不能为空")
    path = _skill_path(name)
    if not path.exists():
        raise KeyError(name)
    path.write_text(
        _compose({"name": name, "description": description.strip(), "tools": tools.strip(), "body": body}),
        encoding="utf-8",
    )
    _clear_cache(name)
    return read_skill(name)


def delete_skill(name: str) -> bool:
    """删除技能目录（只删 SKILL.md，目录空了才删目录）。"""
    name = _validate_name(name)
    path = _skill_path(name)
    if not path.exists():
        return False
    path.unlink()
    try:
        path.parent.rmdir()
    except OSError:
        pass
    _clear_cache(name)
    return True


@tool
def load_skill(name: str) -> str:
    """加载指定技能的完整操作说明（SKILL.md 正文）。

    当用户的需求符合某个技能描述时（见系统提示中的技能目录），先调用本工具取回步骤，
    再严格按说明执行。name 传技能名，例如 "knowledge-digest"。
    """
    return _read_skill(name)
