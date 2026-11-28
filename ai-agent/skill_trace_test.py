# -*- coding: utf-8 -*-
"""技能层自检：技能目录 / 技能读取 / LangSmith 追踪（不调用任何大模型）。

用法：
    ./.venv/bin/python skill_trace_test.py
跑完把打印出来的 RUN_ID / URL 打开，就能在 LangSmith 看到：
    skill-test[chain] -> load_skill[tool] -> skills.read[tool]
"""
from langsmith import traceable
from langsmith.run_helpers import get_current_run_tree

from app.config import PROJECT_DIR
from app.skills import discover, load_skill, skill_catalog

PROJECT_ID = "2ade830e-3cd7-4a5a-940e-94305437b8ad"


@traceable(run_type="chain", name="skill-test")
def run() -> None:
    print("== 1. 系统提示里的技能目录 ==")
    print(skill_catalog())
    print()

    print("== 2. 扫描到的技能 ==")
    print([item["name"] for item in discover()])
    print()

    print("== 3. 模拟模型调用 load_skill('knowledge-digest') ==")
    body = load_skill.invoke({"name": "knowledge-digest"})
    print(f"返回 {len(body)} 字，首行：{body.splitlines()[0] if body else '(空)'}")
    print()

    print("== 4. 未知技能名（兜底） ==")
    print(load_skill.invoke({"name": "not-exists"})[:60])
    print()

    tree = get_current_run_tree()
    if tree is not None:
        print(f"RUN_ID={tree.id}")
        print(
            "URL=https://smith.langchain.com/o/c12dc0dc-2262-447e-8de2-45a86fbe03a1"
            f"/projects/p/{PROJECT_ID}/r/{tree.id}"
        )
    else:
        print("RUN_ID=none（追踪未启用）")


if __name__ == "__main__":
    print(f"项目目录：{PROJECT_DIR}")
    run()
