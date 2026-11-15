# -*- coding: utf-8 -*-
"""数据库操作层：负责所有与 SQLite 的读写"""
import sqlite3
from pathlib import Path

from finance.models import DEFAULT_CATEGORIES, Record

# 数据库文件放在用户主目录下
DB_PATH = Path.home() / ".finance-cli" / "data.db"


def get_conn():
    """建立数据库连接，并让查询结果能按列名访问（row["amount"] 这种写法）"""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)  # 目录不存在时先创建
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """创建 categories 表和 records 表，并写入 6 个默认分类"""
    conn = get_conn()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS categories (
            id   INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT    NOT NULL UNIQUE
        );

        CREATE TABLE IF NOT EXISTS records (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            amount      REAL    NOT NULL,                        -- 金额（元）
            category_id INTEGER NOT NULL,                        -- 分类 id
            record_date TEXT    NOT NULL,                        -- 记账日期 YYYY-MM-DD
            note        TEXT,                                    -- 备注
            created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (category_id) REFERENCES categories(id)
        );
        """
    )
    # 写入 6 个默认分类；INSERT OR IGNORE 保证重复执行不会出错
    for name in DEFAULT_CATEGORIES:
        conn.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (name,))
    conn.commit()
    conn.close()


def add_record(amount, category_name, date, note=""):
    """插入一笔账目；分类不存在时抛出 ValueError"""
    conn = get_conn()
    row = conn.execute(
        "SELECT id FROM categories WHERE name = ?", (category_name,)
    ).fetchone()
    if row is None:
        conn.close()
        raise ValueError(f"分类不存在：{category_name}")

    conn.execute(
        "INSERT INTO records (amount, category_id, record_date, note) VALUES (?, ?, ?, ?)",
        (amount, row["id"], date, note),
    )
    conn.commit()
    conn.close()


def list_records(month=None, category_name=None):
    """
    查询账目，返回 Record 对象列表（category_name 已通过 JOIN 填充）
    month         : 月份字符串，如 "2026-11"，None 表示全部
    category_name : 分类名，None 表示全部
    """
    conn = get_conn()
    query = """
        SELECT r.id, r.amount, r.category_id, r.record_date, r.note, r.created_at,
               c.name AS category_name
        FROM records r
        JOIN categories c ON r.category_id = c.id
    """
    conditions = []
    params = []

    if month:
        conditions.append("substr(r.record_date, 1, 7) = ?")   # 截取日期前 7 位作为月份
        params.append(month)
    if category_name:
        conditions.append("c.name = ?")
        params.append(category_name)

    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY r.record_date DESC, r.id DESC"

    rows = conn.execute(query, params).fetchall()
    conn.close()

    return [
        Record(
            id=row["id"],
            amount=row["amount"],
            category_id=row["category_id"],
            record_date=row["record_date"],
            note=row["note"] or "",
            created_at=row["created_at"],
            category_name=row["category_name"],
        )
        for row in rows
    ]


def delete_record(record_id):
    """按 id 删除一笔账目"""
    conn = get_conn()
    conn.execute("DELETE FROM records WHERE id = ?", (record_id,))
    conn.commit()
    conn.close()


def get_stats(month=None):
    """
    按分类统计支出，返回列表，每项形如：
    {"category": "餐饮", "count": 5, "total": 123.4}
    """
    conn = get_conn()
    query = """
        SELECT c.name AS category, COUNT(r.id) AS count, SUM(r.amount) AS total
        FROM records r
        JOIN categories c ON r.category_id = c.id
    """
    params = []
    if month:
        query += " WHERE substr(r.record_date, 1, 7) = ?"
        params.append(month)
    query += " GROUP BY c.name ORDER BY total DESC"

    rows = conn.execute(query, params).fetchall()
    conn.close()

    return [
        {"category": row["category"], "count": row["count"], "total": row["total"]}
        for row in rows
    ]
