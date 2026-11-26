# 中核特材 · 钛合金制造系统集成演示

一个**可运行的演示系统**，用代码模拟 ERP / MES / WMS / QMS / 主数据（MDM）五个系统，并通过一个**集成总线**把它们"打通"，展示钛合金（如 TC4）从订单到交付的完整闭环与批次追溯。

对应设计文档见仓库根目录：
- [integration-architecture-template.md](../integration-architecture-template.md) —— 通用集成架构模板
- [titanium-alloy-demo-design.md](../titanium-alloy-demo-design.md) —— 钛合金行业演示设计

## 演示主线（一键跑通）

```
销售订单(ERP) → 生产工单(MES) → 熔炼/锻造/轧制/热处理/机加工 报工(MES，生成追溯号)
  → 成分/力学/无损 检验(QMS) → 质保书 MTC(QMS) → 成品入库(WMS) → 发货出库(ERP→WMS)
  → 扫码追溯（正/反向，炉号→…→成品批）
```

## 技术栈

- **后端**：Python 3.10+ / FastAPI / Uvicorn
- **数据库**：SQLite（单文件，标准库自带，零配置）
- **前端**：Jinja2 服务端渲染 + 原生 HTML/CSS（复用中核特材现有 MVP 设计语言：深藏蓝 `#123f66` + 铜金 `#b0763c`）

## 目录结构

```
titanium-demo/
├── app/
│   ├── main.py          # FastAPI 路由 + 页面渲染（入口）
│   ├── db.py            # SQLite 连接、建表、主数据种子（五系统表 + 事件表）
│   ├── bus.py           # 集成总线：跨系统编排 + 事件日志 + 一键演示
│   ├── templates/       # Jinja2 页面（总览/主数据/ERP/MES/WMS/QMS/追溯/集成日志）
│   └── static/style.css # 复用现有设计语言
├── data/                # SQLite 数据库文件（运行时自动生成）
├── requirements.txt
└── README.md
```

## 安装与运行

```bash
cd titanium-demo

# 1. 创建虚拟环境
python3 -m venv .venv

# 2. 激活
source .venv/bin/activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 启动
uvicorn app.main:app --reload
```

浏览器打开 **http://127.0.0.1:8000**。

## 三种演示方式

1. **一键跑通**：点右上角「▶ 一键跑通演示」，自动生成订单→工单→五道工序报工→检验→质保书→入库→发货的完整链路，并跳到追溯页展示追溯树。这是最快、最直观的演示。
2. **按系统手动操作**：依次进入「订单 ERP」建单 →「生产 MES」逐道报工 →「质量 QMS」录入检验 →「订单 ERP」发货，体会数据在系统间自动流转。
3. **看追溯 + 集成日志**：在「追溯」页选任意追溯号看正/反向链路；在「集成日志」页看每次跨系统流转的事件记录。

## 数据重置

删除 `data/titanium_demo.db` 即可清空全部业务数据（主数据会在下次启动时重新播种）。

## 说明

- 五个系统在演示中用**同一套代码 + 同一张库的不同表**模拟；`bus.py` 是集成中枢，`bus_event` 表是集成日志。生产环境可将每个系统的表替换为真实 ERP/MES/WMS/QMS 的 API 对接（见设计文档第 10 节）。
- 检验判定依据来自主数据 `mdm_inspect_item`（化学成分/力学性能/无损），不是写死在代码里。
