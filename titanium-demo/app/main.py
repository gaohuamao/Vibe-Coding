# -*- coding: utf-8 -*-
"""FastAPI 入口：路由 + 页面渲染。"""
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import bus, db

app = FastAPI(title="中核特材 · 钛合金制造系统集成演示")

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.on_event("startup")
def _startup():
    db.init_db()


def render(request: Request, name: str, **ctx):
    ctx.setdefault("plants", db.PLANTS)
    ctx.setdefault("routing_steps", db.ROUTING_STEPS)
    return templates.TemplateResponse(request, name, ctx)


def _rows(sql, params=()):
    conn = db.get_conn()
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    return rows


def _one(sql, params=()):
    conn = db.get_conn()
    r = conn.execute(sql, params).fetchone()
    conn.close()
    return dict(r) if r else None


# ============================================================ 总览
@app.get("/")
def dashboard(request: Request):
    kpis = {
        "orders": _one("SELECT COUNT(*) AS c FROM erp_sales_order")["c"],
        "work_orders": _one("SELECT COUNT(*) AS c FROM mes_work_order WHERE status != '已完工'")["c"],
        "inventory": _one("SELECT COUNT(*) AS c FROM wms_inventory")["c"],
        "mtc": _one("SELECT COUNT(*) AS c FROM qms_mtc")["c"],
        "trace": _one("SELECT COUNT(*) AS c FROM mes_trace_node")["c"],
    }
    judged = _one("SELECT COUNT(*) AS c FROM qms_inspect_task WHERE status LIKE '已判定%'")["c"]
    ok = _one("SELECT COUNT(*) AS c FROM qms_inspect_task WHERE status = '已判定（合格）'")["c"]
    kpis["pass_rate"] = round(ok / judged * 100, 1) if judged else None

    orders = _rows("SELECT * FROM erp_sales_order ORDER BY id DESC LIMIT 6")
    events = _rows("SELECT * FROM bus_event ORDER BY id DESC LIMIT 10")
    plant_wo = _rows(
        "SELECT plant, COUNT(*) AS c FROM mes_work_order GROUP BY plant ORDER BY c DESC"
    )
    grade_orders = _rows(
        "SELECT grade_code, COUNT(*) AS c FROM erp_sales_order GROUP BY grade_code ORDER BY c DESC"
    )
    return render(
        request, "dashboard.html",
        active="dashboard", kpis=kpis, orders=orders, events=events,
        plant_wo=plant_wo, grade_orders=grade_orders,
    )


# ============================================================ 主数据
@app.get("/mdm")
def mdm(request: Request):
    grades = _rows("SELECT * FROM mdm_grade ORDER BY id")
    specs = _rows("SELECT * FROM mdm_spec ORDER BY id")
    standards = _rows("SELECT * FROM mdm_standard ORDER BY id")
    items = _rows("SELECT * FROM mdm_inspect_item ORDER BY id")
    return render(
        request, "mdm.html", active="mdm",
        grades=grades, specs=specs, standards=standards, items=items,
    )


# ============================================================ ERP
@app.get("/erp")
def erp(request: Request):
    orders = _rows("SELECT * FROM erp_sales_order ORDER BY id DESC")
    shipments = _rows("SELECT * FROM erp_shipment ORDER BY id DESC")
    lots = _rows(
        "SELECT node_no, grade_code, spec_name, qty_kg FROM mes_trace_node WHERE node_type = '成品批' ORDER BY id DESC"
    )
    grades = _rows("SELECT code FROM mdm_grade ORDER BY code")
    specs = _rows("SELECT name FROM mdm_spec ORDER BY id")
    standards = _rows("SELECT code FROM mdm_standard ORDER BY id")
    return render(
        request, "erp.html", active="erp",
        orders=orders, shipments=shipments, lots=lots,
        grades=grades, specs=specs, standards=standards,
    )


@app.post("/erp/order")
async def erp_create_order(request: Request):
    f = await request.form()
    bus.create_sales_order(
        f["customer"], f["plant"], f["grade_code"], f["spec_name"],
        f["standard_code"], float(f["qty_kg"]),
    )
    return RedirectResponse("/erp", status_code=303)


@app.post("/erp/ship")
async def erp_ship(request: Request):
    f = await request.form()
    bus.ship_order(f["order_no"], f["lot_no"], float(f["qty_kg"]))
    return RedirectResponse("/erp", status_code=303)


# ============================================================ MES
@app.get("/mes")
def mes(request: Request):
    work_orders = _rows("SELECT * FROM mes_work_order ORDER BY id DESC")
    reports = _rows("SELECT * FROM mes_work_report ORDER BY id DESC LIMIT 30")
    nodes = _rows("SELECT * FROM mes_trace_node ORDER BY id DESC LIMIT 30")
    open_wos = _rows("SELECT * FROM mes_work_order WHERE status != '已完工' ORDER BY id")
    return render(
        request, "mes.html", active="mes",
        work_orders=work_orders, reports=reports, nodes=nodes, open_wos=open_wos,
    )


@app.post("/mes/report")
async def mes_report(request: Request):
    f = await request.form()
    bus.report_work(f["wo_no"], f["step_name"], float(f["qty_kg"]), f.get("params", ""))
    return RedirectResponse("/mes", status_code=303)


# ============================================================ WMS
@app.get("/wms")
def wms(request: Request):
    inventory = _rows("SELECT * FROM wms_inventory ORDER BY id DESC")
    receipts = _rows("SELECT * FROM wms_receipt ORDER BY id DESC")
    outbounds = _rows("SELECT * FROM wms_outbound ORDER BY id DESC")
    return render(
        request, "wms.html", active="wms",
        inventory=inventory, receipts=receipts, outbounds=outbounds,
    )


@app.post("/wms/receive")
async def wms_receive(request: Request):
    f = await request.form()
    bus.receive_material(
        f["item_no"], f["item_name"], f["item_type"], f.get("batch_no", ""),
        float(f["qty"]), f["plant"], f.get("location", "原料库"),
    )
    return RedirectResponse("/wms", status_code=303)


# ============================================================ QMS
@app.get("/qms")
def qms(request: Request):
    tasks = _rows("SELECT * FROM qms_inspect_task ORDER BY id DESC")
    results = _rows("SELECT * FROM qms_inspect_result ORDER BY id DESC LIMIT 40")
    mtcs = _rows("SELECT * FROM qms_mtc ORDER BY id DESC")
    items = _rows("SELECT * FROM mdm_inspect_item ORDER BY id")
    pending = _rows("SELECT * FROM qms_inspect_task WHERE status = '待检验' ORDER BY id")
    return render(
        request, "qms.html", active="qms",
        tasks=tasks, results=results, mtcs=mtcs, items=items, pending=pending,
    )


@app.post("/qms/inspect")
async def qms_inspect(request: Request):
    f = await request.form()
    task_no = f["task_no"]
    measurements = {}
    for k, v in f.items():
        if k.startswith("m_"):
            measurements[k[2:]] = v
    bus.record_inspection(task_no, measurements)
    return RedirectResponse("/qms", status_code=303)


# ============================================================ 追溯
@app.get("/trace")
def trace(request: Request, node: str = ""):
    view = bus.build_trace_view(node) if node else None
    nodes = _rows(
        "SELECT node_no, node_type, grade_code, spec_name, wo_no FROM mes_trace_node ORDER BY id DESC"
    )
    ctx = {"active": "trace", "nodes": nodes, "node": node, "view": view}
    if view:
        # 补充目标节点对应的质保书信息
        mtc = _one("SELECT * FROM qms_mtc WHERE lot_no = ?", (view["target"]["node_no"],))
        ctx["mtc"] = mtc
    return render(request, "trace.html", **ctx)


# ============================================================ 集成日志
@app.get("/integration")
def integration(request: Request):
    events = _rows("SELECT * FROM bus_event ORDER BY id DESC LIMIT 300")
    return render(request, "integration.html", active="integration", events=events)


# ============================================================ 一键演示
def demo_context(lot_no):
    """根据成品批号，把"一键演示"刚才执行的结果从数据库里重建出来。"""
    view = bus.build_trace_view(lot_no)
    if not view:
        return None
    target = view["target"]
    chain = view["ancestors"] + [target]
    order = _one("SELECT * FROM erp_sales_order WHERE order_no = ?", (target["order_no"],))
    wo = _one("SELECT * FROM mes_work_order WHERE wo_no = ?", (target["wo_no"],))
    mtc = _one("SELECT * FROM qms_mtc WHERE lot_no = ?", (lot_no,))
    ship = _one("SELECT * FROM erp_shipment WHERE lot_no = ?", (lot_no,))
    receipts = _rows("SELECT * FROM wms_receipt ORDER BY id DESC LIMIT 4")
    return {
        "chain": chain, "order": order, "wo": wo, "mtc": mtc, "ship": ship,
        "receipts": receipts, "target": target,
    }


@app.get("/demo")
def demo_result(request: Request, lot: str = ""):
    ctx = demo_context(lot) or {}
    return render(request, "demo.html", active="dashboard", lot=lot, **ctx)


@app.post("/demo/run")
def demo_run():
    results, order_no, wo_no, lot_no = bus.run_full_demo()
    return RedirectResponse(f"/demo?lot={lot_no}", status_code=303)


@app.post("/demo/reset")
def demo_reset():
    db.reset_business_data()
    return RedirectResponse("/demo", status_code=303)
