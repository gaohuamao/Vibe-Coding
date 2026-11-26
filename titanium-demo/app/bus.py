# -*- coding: utf-8 -*-
"""集成总线（Integration Bus）：跨系统业务流程 + 事件日志。

这里是"系统打通"的核心——每个跨系统动作都由本模块编排，
并在 bus_event 表落一条事件，供"集成日志"页和看板展示数据如何在系统间流转。
"""
from datetime import datetime

from . import db
from .db import STEP_TRACE_PREFIX, STEP_TRACE_TYPE


def log_event(source, target, kind, payload=""):
    conn = db.get_conn()
    conn.execute(
        "INSERT INTO bus_event (source, target, kind, payload) VALUES (?, ?, ?, ?)",
        (source, target, kind, payload),
    )
    conn.commit()
    conn.close()


def _today():
    return datetime.now().strftime("%Y%m%d")


def _seq(conn, table):
    row = conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()
    return int(row["c"]) + 1


# ============================================================ ERP
def create_sales_order(customer, plant, grade_code, spec_name, standard_code, qty_kg):
    """ERP 录入销售订单 → 自动下发 MES 生产工单（集成点 ERP→MES）。"""
    conn = db.get_conn()
    order_no = f"SO-{_today()}-{_seq(conn, 'erp_sales_order'):03d}"
    conn.execute(
        """INSERT INTO erp_sales_order
           (order_no, customer, plant, grade_code, spec_name, standard_code, qty_kg, status)
           VALUES (?, ?, ?, ?, ?, ?, ?, '已排产')""",
        (order_no, customer, plant, grade_code, spec_name, standard_code, qty_kg),
    )

    # 自动创建生产工单
    wo_no = f"WO-{_today()}-{_seq(conn, 'mes_work_order'):03d}"
    conn.execute(
        """INSERT INTO mes_work_order
           (wo_no, order_no, plant, grade_code, spec_name, qty_kg, status)
           VALUES (?, ?, ?, ?, ?, ?, '待开工')""",
        (wo_no, order_no, plant, grade_code, spec_name, qty_kg),
    )
    conn.commit()
    conn.close()

    log_event("ERP", "MES", "订单→工单", f"{order_no} 自动生成工单 {wo_no}")
    return order_no, wo_no


# ============================================================ WMS
def receive_material(item_no, item_name, item_type, batch_no, qty, plant, location="原料库"):
    """WMS 收货入库（原料/半成品）。"""
    conn = db.get_conn()
    receipt_no = f"RC-{_today()}-{_seq(conn, 'wms_receipt'):03d}"
    conn.execute(
        """INSERT INTO wms_receipt (receipt_no, item_no, item_name, item_type, batch_no, qty, plant)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (receipt_no, item_no, item_name, item_type, batch_no, qty, plant),
    )
    conn.execute(
        """INSERT INTO wms_inventory (item_no, item_name, item_type, batch_no, qty, location, plant)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (item_no, item_name, item_type, batch_no, qty, location, plant),
    )
    conn.commit()
    conn.close()
    log_event("WMS", "WMS", "收货入库", f"{item_name} {batch_no or item_no} ×{qty}")
    return receipt_no


def stock_finished_goods(lot_no, grade_code, spec_name, qty_kg, plant):
    """成品入库（QMS 合格后自动触发）。"""
    conn = db.get_conn()
    conn.execute(
        """INSERT INTO wms_inventory (item_no, item_name, item_type, batch_no, qty, location, plant)
           VALUES (?, ?, '成品', ?, ?, '成品库', ?)""",
        (lot_no, f"{grade_code} {spec_name}", lot_no, qty_kg, plant),
    )
    conn.commit()
    conn.close()
    log_event("QMS", "WMS", "成品入库", f"{lot_no} 合格成品 ×{qty_kg}kg")


def ship_order(order_no, lot_no, qty_kg):
    """ERP 发货 → WMS 出库（集成点 ERP→WMS），订单状态改为已发货。"""
    conn = db.get_conn()
    ship_no = f"SH-{_today()}-{_seq(conn, 'erp_shipment'):03d}"
    conn.execute(
        "INSERT INTO erp_shipment (ship_no, order_no, lot_no, qty_kg) VALUES (?, ?, ?, ?)",
        (ship_no, order_no, lot_no, qty_kg),
    )
    conn.execute(
        "UPDATE erp_sales_order SET status = '已发货' WHERE order_no = ?", (order_no,)
    )
    conn.execute(
        "INSERT INTO wms_outbound (out_no, item_no, batch_no, qty, to_where) VALUES (?, ?, ?, ?, ?)",
        (f"OB-{_today()}-{_seq(conn, 'wms_outbound'):03d}", lot_no, lot_no, qty_kg, "客户发货"),
    )
    # 成品出库冲减库存
    conn.execute(
        "UPDATE wms_inventory SET qty = qty - ? WHERE item_no = ? AND item_type = '成品'",
        (qty_kg, lot_no),
    )
    conn.commit()
    conn.close()
    log_event("ERP", "WMS", "发货出库", f"{order_no} 发运 {lot_no} ×{qty_kg}kg")
    return ship_no


# ============================================================ MES
def report_work(wo_no, step_name, qty_kg, params=""):
    """MES 报工：生成追溯节点、链到上一道工序，最后一道工序触发 QMS 检验。"""
    conn = db.get_conn()
    wo = conn.execute("SELECT * FROM mes_work_order WHERE wo_no = ?", (wo_no,)).fetchone()
    if wo is None:
        conn.close()
        raise ValueError(f"工单不存在：{wo_no}")

    trace_type = STEP_TRACE_TYPE[step_name]
    prefix = STEP_TRACE_PREFIX[step_name]
    n = _seq(conn, "mes_trace_node")
    trace_no = f"{prefix}-{_today()}-{n:03d}"

    # 父节点：该工单最近一个追溯节点（上一道工序）
    parent = conn.execute(
        "SELECT id FROM mes_trace_node WHERE wo_no = ? ORDER BY id DESC LIMIT 1", (wo_no,)
    ).fetchone()
    parent_id = parent["id"] if parent else None

    conn.execute(
        """INSERT INTO mes_work_report (wo_no, step_name, trace_no, qty_kg, params)
           VALUES (?, ?, ?, ?, ?)""",
        (wo_no, step_name, trace_no, qty_kg, params),
    )
    conn.execute(
        """INSERT INTO mes_trace_node
           (node_no, node_type, parent_id, wo_no, order_no, grade_code, spec_name, qty_kg, plant)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (trace_no, trace_type, parent_id, wo_no, wo["order_no"], wo["grade_code"],
         wo["spec_name"], qty_kg, wo["plant"]),
    )

    is_last = step_name == db.ROUTING_STEPS[-1]
    conn.execute(
        "UPDATE mes_work_order SET status = ? WHERE wo_no = ?",
        ("已完工" if is_last else "生产中", wo_no),
    )
    conn.commit()
    conn.close()

    log_event("MES", "MES", "工序报工", f"{wo_no} {step_name} → {trace_type} {trace_no}")

    if is_last:
        create_inspect_task(trace_no, wo["grade_code"], wo["spec_name"], wo["order_no"])
    return trace_no


# ============================================================ QMS
def create_inspect_task(lot_no, grade_code, spec_name, order_no):
    """MES 完工 → QMS 生成检验任务（集成点 MES→QMS）。"""
    conn = db.get_conn()
    task_no = f"QC-{_today()}-{_seq(conn, 'qms_inspect_task'):03d}"
    conn.execute(
        """INSERT INTO qms_inspect_task (task_no, lot_no, grade_code, spec_name)
           VALUES (?, ?, ?, ?)""",
        (task_no, lot_no, grade_code, spec_name),
    )
    conn.commit()
    conn.close()
    log_event("MES", "QMS", "报工→检验", f"{lot_no} 触发检验任务 {task_no}")
    return task_no


def record_inspection(task_no, measurements):
    """QMS 检验录入：逐项判定，全部合格则出具质保书并成品入库（QMS→WMS）。"""
    conn = db.get_conn()
    task = conn.execute("SELECT * FROM qms_inspect_task WHERE task_no = ?", (task_no,)).fetchone()
    if task is None:
        conn.close()
        raise ValueError(f"检验任务不存在：{task_no}")

    items = conn.execute("SELECT * FROM mdm_inspect_item ORDER BY id").fetchall()
    all_pass = True
    details = []

    for it in items:
        measured = measurements.get(it["code"], "")
        if it["val_type"] == "text":
            ok = (measured.strip() == it["pass_value"])
            verdict = "合格" if ok else "不合格"
        else:
            try:
                val = float(measured)
            except (TypeError, ValueError):
                ok = False
                val = None
            if val is None:
                verdict = "不合格"
                ok = False
            else:
                lo_ok = it["min_val"] is None or val >= it["min_val"]
                hi_ok = it["max_val"] is None or val <= it["max_val"]
                ok = lo_ok and hi_ok
                verdict = "合格" if ok else "不合格"
        if not ok:
            all_pass = False
        details.append((it, measured, verdict))
        conn.execute(
            """INSERT INTO qms_inspect_result
               (task_no, item_code, item_name, category, unit, measured, verdict)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (task_no, it["code"], it["name"], it["category"], it["unit"], str(measured), verdict),
        )

    if all_pass:
        conn.execute("UPDATE qms_inspect_task SET status = '已判定（合格）' WHERE task_no = ?", (task_no,))
        # 出质保书
        mtc_no = f"MTC-{_today()}-{_seq(conn, 'qms_mtc'):03d}"
        summary = "化学成分、力学性能、无损检测 全部合格"
        conn.execute(
            """INSERT INTO qms_mtc (mtc_no, lot_no, grade_code, spec_name, standard_code, summary)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (mtc_no, task["lot_no"], task["grade_code"], task["spec_name"], "GB/T 2965", summary),
        )
        conn.commit()
        conn.close()
        # 成品入库
        qty = _lot_qty(task["lot_no"])
        stock_finished_goods(task["lot_no"], task["grade_code"], task["spec_name"], qty, "一厂区")
        log_event("QMS", "QMS", "检验合格", f"{task_no} 全部合格 → 质保书 {mtc_no}")
        return {"all_pass": True, "mtc_no": mtc_no, "details": details}
    else:
        conn.execute("UPDATE qms_inspect_task SET status = '已判定（不合格）' WHERE task_no = ?", (task_no,))
        conn.commit()
        conn.close()
        log_event("QMS", "QMS", "检验不合格", f"{task_no} 存在不合格项，触发 NCR 隔离")
        return {"all_pass": False, "mtc_no": None, "details": details}


def _lot_qty(lot_no):
    conn = db.get_conn()
    row = conn.execute("SELECT qty_kg FROM mes_trace_node WHERE node_no = ?", (lot_no,)).fetchone()
    conn.close()
    return row["qty_kg"] if row else 0


# ============================================================ 追溯
def build_trace_view(node_no):
    """根据追溯号构建视图：祖先链 + 目标节点 + 后代子树。"""
    conn = db.get_conn()
    nodes = conn.execute(
        "SELECT * FROM mes_trace_node ORDER BY id"
    ).fetchall()
    conn.close()

    target = next((dict(n) for n in nodes if n["node_no"] == node_no), None)
    if target is None:
        return None

    by_id = {n["id"]: dict(n) for n in nodes}

    # 祖先链（根 → 目标父级）
    ancestors = []
    pid = target["parent_id"]
    while pid:
        a = by_id.get(pid)
        if not a:
            break
        ancestors.append(a)
        pid = a["parent_id"]
    ancestors.reverse()

    # 子树
    children = {}
    for n in nodes:
        children.setdefault(n["parent_id"], []).append(dict(n))

    def subtree(node):
        return {
            "node": node,
            "children": [subtree(c) for c in children.get(node["id"], [])],
        }

    return {"ancestors": ancestors, "target": target, "tree": subtree(target)}


# ============================================================ 一键演示
def run_full_demo():
    """一键跑通完整演示：订单→工单→报工→检验→质保书→入库→发货。"""
    results = []
    order_no, wo_no = create_sales_order(
        "航天客户 A", "一厂区", "TC4", "Φ50×3000 棒材", "GB/T 2965", 1000
    )
    results.append(f"① ERP 订单 {order_no} → MES 工单 {wo_no}")

    receive_material("SP-001", "海绵钛", "原料", "SP-001", 950, "一厂区")
    receive_material("AL-001", "Al-V 中间合金", "原料", "AL-001", 60, "一厂区")
    results.append("② WMS 原料收货（海绵钛 + Al-V 中间合金）")

    params = {
        "熔炼（VAR）": "电流 22kA / 真空度 0.8Pa",
        "锻造": "加热 980℃ / 保温 2h",
        "轧制": "道次 8 / 终轧 860℃",
        "热处理": "固溶 930℃ + 时效 540℃",
        "机加工·精整": "车削至 Φ50±0.1 / Ra 3.2",
    }
    for step in db.ROUTING_STEPS:
        report_work(wo_no, step, 1000, params[step])
    results.append("③ MES 五道工序报工，生成炉号→锻造批→…→成品批追溯链")

    # 找到该工单的成品批
    conn = db.get_conn()
    row = conn.execute(
        "SELECT task_no FROM qms_inspect_task WHERE lot_no IN "
        "(SELECT node_no FROM mes_trace_node WHERE wo_no = ? AND node_type = '成品批')",
        (wo_no,),
    ).fetchone()
    conn.close()
    task_no = row["task_no"]

    measurements = {
        "Al": "6.2", "V": "4.0", "Fe": "0.15", "O": "0.12", "H": "0.008",
        "σb": "935", "σ0.2": "850", "δ5": "12", "ψ": "28", "UT": "合格",
    }
    record_inspection(task_no, measurements)
    results.append(f"④ QMS 检验 {task_no} 全部合格 → 质保书 + 成品入库")

    conn = db.get_conn()
    lot = conn.execute(
        "SELECT node_no FROM mes_trace_node WHERE wo_no = ? AND node_type = '成品批'", (wo_no,)
    ).fetchone()
    conn.close()
    ship_order(order_no, lot["node_no"], 1000)
    results.append(f"⑤ ERP 发货 {order_no} → WMS 出库（成品批 {lot['node_no']}）")

    log_event("DEMO", "ALL", "一键演示完成", f"{order_no} 全流程跑通")
    return results, order_no, wo_no, lot["node_no"]
