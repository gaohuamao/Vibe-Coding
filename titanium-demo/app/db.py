# -*- coding: utf-8 -*-
"""数据库层：SQLite 连接、建表、种子数据。

演示用单文件 SQLite，五个系统共用一张库，通过表前缀区分：
  mdm_*  主数据
  erp_*  销售订单 / 发货
  mes_*  工单 / 报工 / 追溯节点
  wms_*  库存 / 收货 / 出库
  qms_*  检验任务 / 检验结果 / 质保书
  bus_*  集成事件日志（集成总线）
"""
import sqlite3
from datetime import datetime
from pathlib import Path

# 数据库文件放在项目目录下，便于演示时查看/重置
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "titanium_demo.db"

# 三个厂区（对应业务现状：多厂区）
PLANTS = ["一厂区", "二厂区", "三厂区"]

# 工艺路线（按顺序）
ROUTING_STEPS = ["熔炼（VAR）", "锻造", "轧制", "热处理", "机加工·精整"]

# 追溯节点类型：与工艺路线一一对应
STEP_TRACE_TYPE = {
    "熔炼（VAR）": "炉号",
    "锻造": "锻造批",
    "轧制": "轧制批",
    "热处理": "热处理批",
    "机加工·精整": "成品批",
}
# 追溯号前缀
STEP_TRACE_PREFIX = {
    "熔炼（VAR）": "H",
    "锻造": "F",
    "轧制": "R",
    "热处理": "T",
    "机加工·精整": "L",
}


def get_conn():
    """建立连接，结果可按列名访问。"""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


SCHEMA = """
-- ===== 主数据 MDM =====
CREATE TABLE IF NOT EXISTS mdm_grade (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    code     TEXT NOT NULL UNIQUE,          -- 牌号，如 TC4
    name     TEXT NOT NULL,                 -- 对应合金，如 Ti-6Al-4V
    category TEXT                            -- 类别，如 α+β钛合金
);

CREATE TABLE IF NOT EXISTS mdm_spec (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name   TEXT NOT NULL UNIQUE,            -- 规格，如 Φ50×3000 棒材
    kind   TEXT NOT NULL,                   -- 棒材 / 板材 / 线材
    dims   TEXT                             -- 尺寸说明
);

CREATE TABLE IF NOT EXISTS mdm_standard (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,              -- 标准号，如 GB/T 2965
    name TEXT NOT NULL                      -- 标准名称
);

-- 检验项：min/max 用于数值判定，pass_value 用于文本判定（如无损"合格"）
CREATE TABLE IF NOT EXISTS mdm_inspect_item (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    code       TEXT NOT NULL UNIQUE,        -- 检验项编码，如 σb
    name       TEXT NOT NULL,               -- 检验项名称，如 抗拉强度
    category   TEXT NOT NULL,               -- 化学成分 / 力学性能 / 无损检测
    unit       TEXT,                        -- 单位，如 MPa / %
    val_type   TEXT NOT NULL DEFAULT 'numeric',  -- numeric / text
    min_val    REAL,                        -- 下限（数值型）
    max_val    REAL,                        -- 上限（数值型）
    pass_value TEXT                          -- 文本型判定通过值，如"合格"
);

-- ===== 销售订单 ERP =====
CREATE TABLE IF NOT EXISTS erp_sales_order (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no      TEXT NOT NULL UNIQUE,
    customer      TEXT NOT NULL,
    plant         TEXT NOT NULL,
    grade_code    TEXT NOT NULL,
    spec_name     TEXT NOT NULL,
    standard_code TEXT NOT NULL,
    qty_kg        REAL NOT NULL,
    status        TEXT NOT NULL DEFAULT '已下单',  -- 已下单 / 已排产 / 已发货
    created_at    TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS erp_shipment (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ship_no    TEXT NOT NULL UNIQUE,
    order_no   TEXT NOT NULL,
    lot_no     TEXT NOT NULL,
    qty_kg     REAL NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- ===== 工单 / 报工 / 追溯 MES =====
CREATE TABLE IF NOT EXISTS mes_work_order (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    wo_no      TEXT NOT NULL UNIQUE,
    order_no   TEXT NOT NULL,
    plant      TEXT NOT NULL,
    grade_code TEXT NOT NULL,
    spec_name  TEXT NOT NULL,
    qty_kg     REAL NOT NULL,
    status     TEXT NOT NULL DEFAULT '待开工',   -- 待开工 / 生产中 / 已完工
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS mes_work_report (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    wo_no       TEXT NOT NULL,
    step_name   TEXT NOT NULL,               -- 工序名
    trace_no    TEXT NOT NULL,               -- 生成的追溯号
    qty_kg      REAL NOT NULL,
    params      TEXT,                        -- 关键工艺参数（如熔炼电流）
    reported_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- 追溯树节点（正向/反向追溯的核心）
CREATE TABLE IF NOT EXISTS mes_trace_node (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    node_no     TEXT NOT NULL UNIQUE,        -- 追溯号（炉号/批号/成品批）
    node_type   TEXT NOT NULL,               -- 炉号 / 锻造批 / 成品批 ...
    parent_id   INTEGER,                     -- 上一道工序节点
    wo_no       TEXT NOT NULL,
    order_no    TEXT NOT NULL,
    grade_code  TEXT NOT NULL,
    spec_name   TEXT NOT NULL,
    qty_kg      REAL NOT NULL,
    plant       TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    FOREIGN KEY (parent_id) REFERENCES mes_trace_node(id)
);

-- ===== 库存 / 收发 WMS =====
CREATE TABLE IF NOT EXISTS wms_inventory (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    item_no   TEXT NOT NULL,                 -- 物料号（原料批号或成品批号）
    item_name TEXT NOT NULL,                 -- 名称
    item_type TEXT NOT NULL,                 -- 原料 / 半成品 / 成品
    batch_no  TEXT,                          -- 批次
    qty       REAL NOT NULL,
    location  TEXT NOT NULL,                 -- 库位
    plant     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wms_receipt (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_no TEXT NOT NULL UNIQUE,
    item_no    TEXT NOT NULL,
    item_name  TEXT NOT NULL,
    item_type  TEXT NOT NULL,
    batch_no   TEXT,
    qty        REAL NOT NULL,
    plant      TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS wms_outbound (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    out_no     TEXT NOT NULL UNIQUE,
    item_no    TEXT NOT NULL,
    batch_no   TEXT,
    qty        REAL NOT NULL,
    to_where   TEXT NOT NULL,                -- 去向（客户/发货）
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- ===== 质量 QMS =====
CREATE TABLE IF NOT EXISTS qms_inspect_task (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    task_no    TEXT NOT NULL UNIQUE,
    lot_no     TEXT NOT NULL,                -- 成品批号（来自最后一道工序追溯号）
    grade_code TEXT NOT NULL,
    spec_name  TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT '待检验',  -- 待检验 / 已判定
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS qms_inspect_result (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    task_no    TEXT NOT NULL,
    item_code  TEXT NOT NULL,
    item_name  TEXT NOT NULL,
    category   TEXT NOT NULL,
    unit       TEXT,
    measured   TEXT,                         -- 实测值（数值或文本）
    verdict    TEXT NOT NULL,                -- 合格 / 不合格
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- 质保书 MTC（Material Test Certificate）
CREATE TABLE IF NOT EXISTS qms_mtc (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    mtc_no      TEXT NOT NULL UNIQUE,
    lot_no      TEXT NOT NULL,
    grade_code  TEXT NOT NULL,
    spec_name   TEXT NOT NULL,
    standard_code TEXT NOT NULL,
    summary     TEXT NOT NULL,               -- 结论，如"化学成分/力学/无损 全部合格"
    status      TEXT NOT NULL DEFAULT '已出具',
    created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- ===== 集成事件日志（集成总线） =====
CREATE TABLE IF NOT EXISTS bus_event (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    source  TEXT NOT NULL,                   -- 来源系统
    target  TEXT NOT NULL,                   -- 目标系统
    kind    TEXT NOT NULL,                   -- 事件类型
    payload TEXT,                            -- 摘要
    status  TEXT NOT NULL DEFAULT '成功'
);
"""


def init_db():
    """建表并写入种子数据（幂等）。"""
    conn = get_conn()
    conn.executescript(SCHEMA)

    # ---- 牌号 ----
    grades = [
        ("TC4", "Ti-6Al-4V", "α+β 钛合金"),
        ("TA1", "工业纯钛", "纯钛"),
        ("TC11", "Ti-6.5Al-3.5Mo-1.5Zr-0.3Si", "α+β 钛合金"),
    ]
    for code, name, cat in grades:
        conn.execute(
            "INSERT OR IGNORE INTO mdm_grade (code, name, category) VALUES (?, ?, ?)",
            (code, name, cat),
        )

    # ---- 规格 ----
    specs = [
        ("Φ50×3000 棒材", "棒材", "直径 50mm，长度 3000mm"),
        ("Φ30×3000 棒材", "棒材", "直径 30mm，长度 3000mm"),
        ("δ5×1000×2000 板材", "板材", "厚度 5mm"),
    ]
    for name, kind, dims in specs:
        conn.execute(
            "INSERT OR IGNORE INTO mdm_spec (name, kind, dims) VALUES (?, ?, ?)",
            (name, kind, dims),
        )

    # ---- 标准 ----
    standards = [
        ("GB/T 2965", "钛及钛合金棒材"),
        ("GB/T 3621", "钛及钛合金板材"),
        ("AMS 4928", "Ti-6Al-4V 棒材（航空）"),
    ]
    for code, name in standards:
        conn.execute(
            "INSERT OR IGNORE INTO mdm_standard (code, name) VALUES (?, ?)",
            (code, name),
        )

    # ---- 检验项（TC4 模板，演示统一使用） ----
    # 字段：code, name, category, unit, val_type, min, max, pass_value
    items = [
        ("Al", "铝含量", "化学成分", "%", "numeric", 5.5, 6.75, None),
        ("V", "钒含量", "化学成分", "%", "numeric", 3.5, 4.5, None),
        ("Fe", "铁含量", "化学成分", "%", "numeric", None, 0.30, None),
        ("O", "氧含量", "化学成分", "%", "numeric", None, 0.20, None),
        ("H", "氢含量", "化学成分", "%", "numeric", None, 0.015, None),
        ("σb", "抗拉强度", "力学性能", "MPa", "numeric", 895, None, None),
        ("σ0.2", "屈服强度", "力学性能", "MPa", "numeric", 825, None, None),
        ("δ5", "延伸率", "力学性能", "%", "numeric", 10, None, None),
        ("ψ", "断面收缩率", "力学性能", "%", "numeric", 25, None, None),
        ("UT", "超声检测", "无损检测", "", "text", None, None, "合格"),
    ]
    for code, name, cat, unit, vt, mn, mx, pv in items:
        conn.execute(
            """INSERT OR IGNORE INTO mdm_inspect_item
               (code, name, category, unit, val_type, min_val, max_val, pass_value)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (code, name, cat, unit, vt, mn, mx, pv),
        )

    conn.commit()
    conn.close()


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# 业务表（重置时清空，主数据 mdm_* 保留）
BUSINESS_TABLES = [
    "erp_shipment", "erp_sales_order",
    "mes_work_report", "mes_trace_node", "mes_work_order",
    "wms_outbound", "wms_receipt", "wms_inventory",
    "qms_inspect_result", "qms_inspect_task", "qms_mtc",
    "bus_event",
]


def reset_business_data():
    """清空全部业务数据，保留主数据种子。"""
    conn = get_conn()
    conn.execute("PRAGMA foreign_keys = OFF")
    for t in BUSINESS_TABLES:
        conn.execute(f"DELETE FROM {t}")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.commit()
    conn.close()
