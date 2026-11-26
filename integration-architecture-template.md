# 制造企业系统集成架构模板

> ERP / MES / WMS / QMS / 主数据（MDM）系统对接
> 适用场景：制造业信息化集成规划、选型、落地分阶段实施

---

## 1. 总体定位

一句话原则：**五个系统不是"做一个大系统"，而是"各司其职 + 一个集成中枢 + 一套主数据"。**

| 系统 | 一句话职责 | 管什么 |
|------|-----------|--------|
| **ERP** | 管钱、管订单、管计划 | 财务、采购、销售、库存价值、成本、生产计划（MRP） |
| **MES** | 管车间执行 | 生产工单、报工、设备、在制品（WIP）、追溯、工艺防错 |
| **WMS** | 管仓库 | 收货、上架、拣货、发运、库位级库存、盘点 |
| **QMS** | 管质量 | 检验计划、来料/过程/成品检验、不合格（NCR）、CAPA、审核、SPC |
| **主数据 MDM** | 所有系统的"共同语言" | 物料、BOM、供应商、客户、组织/工厂、仓库、工艺路线、设备、计量单位 |

**关键认知**：ERP/MES/WMS/QMS 各自是成熟产品（买来的），真正"自己开发"的部分，往往只是**集成中枢 + 统一门户/看板**。所以"不用写代码"是现实可行的——用集成平台（iPaaS）+ 低代码/报表工具就能搭出来。

---

## 2. 总体架构

```mermaid
flowchart TB
    subgraph L1["① 前端层（统一门户）"]
        direction TB
        A1["统一门户 / SSO 单点登录"]
        A2["数据看板 / 大屏 / 报表"]
        A3["移动端（PDA 扫码、审批）"]
        A4["流程中心 / 审批中心"]
    end

    subgraph L2["② 集成层（中枢，核心自建部分）"]
        direction TB
        B1["API 网关"]
        B2["ESB / iPaaS（编排与路由）"]
        B3["事件总线（Kafka / MQ）"]
        B4["ETL / CDC 数据同步"]
        B5["主数据服务 MDM"]
    end

    subgraph L3["③ 业务系统层（多为成熟产品）"]
        direction LR
        C1["ERP"]
        C2["MES"]
        C3["WMS"]
        C4["QMS"]
    end

    subgraph L4["④ 数据层"]
        direction LR
        D1["集成库 / 操作库（PG/MySQL）"]
        D2["数据仓库（Doris/ClickHouse）"]
        D3["缓存（Redis）"]
    end

    A1 --> B1
    A4 --> B1
    A3 --> B1
    A2 --> D2

    B1 --> B2
    B2 --> B3
    B2 --> B5
    B5 --> C1 & C2 & C3 & C4
    B3 --> C1 & C2 & C3 & C4

    C1 & C2 & C3 & C4 --> B4
    B4 --> D2
    B2 --> D1
    D1 --> B4
```

### 分层说明

| 层 | 作用 | 无代码落地方式 |
|----|------|--------------|
| ① 前端层 | 统一入口、看板、移动端 | 低代码平台（简道云/活字格）+ 报表工具（FineReport/Grafana） |
| ② 集成层 | **核心**：路由、编排、同步、主数据 | iPaaS（华为云 ROMA / 阿里云数据集成 / n8n 自建） |
| ③ 业务系统层 | 各领域系统 | 成熟产品（金蝶/用友 ERP、自研或采购 MES/WMS/QMS） |
| ④ 数据层 | 集成数据落地、分析 | 数据库 + 数据仓库 + BI 工具 |

---

## 3. 集成方式对比（选型关键）

| 方式 | 描述 | 优点 | 缺点 | 适合 |
|------|------|------|------|------|
| **点对点（Spaghetti）** | 系统两两直连 | 初期简单 | 网状混乱、难维护、N×(N-1)/2 条线 | ❌ 不推荐 |
| **ESB 总线** | 所有系统连到一个总线 | 集中治理、协议转换 | 重、贵、单体瓶颈 | 大型集团、SOA 时代 |
| **API 网关 + 事件总线** | 同步走网关，异步走消息 | 现代、解耦、可扩展 | 需要一定开发 | ✅ 推荐（自研时） |
| **iPaaS（集成平台）** | 云上拖拽式编排 | **几乎零代码**、可视化管理 | 按量收费、受制于平台 | ✅✅ 推荐（无代码首选） |

**推荐结论**：
- 想"不写代码" → 用 **iPaaS**（华为云 ROMA Connect / 阿里云数据集成 / 腾讯云 iPaaS / 自建 n8n）。
- 团队有开发能力 → 用 **API 网关 + Kafka 事件总线 + CDC**。

---

## 4. 主数据 MDM（先立地基）

主数据是集成的**地基**，所有系统必须先"对齐语言"，否则接口再多也是错数据。

### 4.1 主数据域

| 数据域 | 典型字段 | 权威源（Single Source of Truth） |
|--------|---------|--------------------------------|
| 物料 | 料号、名称、规格、单位、分类 | ERP 或 MDM |
| BOM | 父料、子料、用量、损耗 | PLM / ERP |
| 供应商/客户 | 编码、名称、税号、银行 | ERP |
| 组织/工厂/仓库 | 公司、工厂、库位 | ERP / WMS |
| 工艺路线 | 工序、设备、工时 | ERP / MES |
| 设备/资产 | 设备编码、类型、状态 | MES / 设备台账 |
| 计量单位 | UOM 及换算 | MDM |
| 财务科目 | 科目、成本中心 | ERP |

### 4.2 分发机制

```mermaid
flowchart LR
    MDM["主数据服务 MDM<br/>(权威源)"]
    MDM -->|"发布/订阅"| ERP["ERP"]
    MDM -->|"发布/订阅"| MES["MES"]
    MDM -->|"发布/订阅"| WMS["WMS"]
    MDM -->|"发布/订阅"| QMS["QMS"]
    ERP -.->|"反向同步（若 ERP 为权威源）"| MDM
```

**原则**：
- 每类数据**只有一个权威源**，其他系统只读。
- 变更通过**发布/订阅**（消息）分发，不靠人工邮件/Excel 同步。
- 用 **编码规则统一**（如物料编码、客户编码全公司一致），否则对接必失败。

---

## 5. 后端架构（如果要写代码时的参考）

> 用户目标是不写代码，此节仅供理解架构全貌；无代码方案见第 7 节。

```mermaid
flowchart TB
    subgraph GW["接入层"]
        G1["API 网关<br/>Kong / Apisix / Spring Cloud Gateway"]
    end
    subgraph SVC["集成微服务层"]
        S1["主数据服务"]
        S2["数据同步服务<br/>(ETL/CDC)"]
        S3["编排服务<br/>(工作流引擎)"]
        S4["接口适配服务<br/>(各系统 Connector)"]
        S5["定时任务服务"]
    end
    subgraph MQ["消息层"]
        M1["Kafka / RabbitMQ"]
        M2["Redis"]
    end
    subgraph DB["数据层"]
        D1["集成库 PostgreSQL/MySQL"]
        D2["数仓 Doris/ClickHouse"]
    end
    subgraph SYS["外部系统"]
        E1["ERP"] & E2["MES"] & E3["WMS"] & E4["QMS"]
    end

    GW --> SVC
    SVC --> MQ
    SVC --> DB
    S4 --> E1 & E2 & E3 & E4
    S1 --> E1 & E2 & E3 & E4
```

### 技术栈建议（国内制造常见）

| 层 | 选型 |
|----|------|
| 后端框架 | Java Spring Boot / Spring Cloud 或 Go |
| API 网关 | Kong / Apisix / Spring Cloud Gateway |
| 消息 | Kafka（吞吐大）/ RabbitMQ（易用） |
| 缓存 | Redis |
| 数据库 | PostgreSQL / MySQL |
| 数据同步 | Flink CDC / Debezium / SeaTunnel |
| 工作流 | Camunda / Flowable / 或 iPaaS 自带编排 |
| 接口协议 | REST（同步）+ Webhook/消息（异步）+ 文件/SFTP（老系统） |

---

## 6. 前端架构

| 模块 | 作用 | 技术/工具 |
|------|------|----------|
| 统一门户 | 单点登录、统一菜单 | 钉钉/企微工作台 或 自研门户 |
| 数据看板/大屏 | 生产、库存、质量 KPI | FineReport/FineBI、Grafana、ECharts |
| 移动端 | PDA 扫码（入库/报工/检验） | 原生 H5、低代码移动端 |
| 流程/审批中心 | 请假、请购、不合格评审 | 钉钉/企微审批 + 低代码表单 |

**若自研前端**：Vue3 + Element Plus / React + Ant Design，微前端（qiankun）做多系统聚合。

---

## 7. 无代码 / 低代码方案（重点）

想"不写任何代码"，有三条路，通常**组合使用**：

### 路线 A：iPaaS 做集成（零代码连线现有系统）

| 平台 | 定位 | 特点 |
|------|------|------|
| **华为云 ROMA Connect** | 企业级 iPaaS | 多协议、可视化编排、适合制造 |
| **阿里云数据集成 / DTS** | 数据集成 | 库表同步、API 编排 |
| **腾讯云 iPaaS** | 集成平台 | 连接器生态 |
| **金蝶云苍穹集成 / 用友 YonLinker** | ERP 原生集成 | 若用金蝶/用友，对接最顺 |
| **钉钉宜搭连接器** | 轻量集成 | 与钉钉审批/表单联动 |
| **n8n（自建，免费开源）** | 开源工作流自动化 | 可私有部署、成本低、社区连接器多 |
| MuleSoft / Boomi / Workato / Zapier / Make | 国际 iPaaS | SaaS 场景更成熟 |

**用途**：ERP↔WMS 收货/发货同步、ERP↔MES 工单下发/报工回传、定时数据同步、异常告警。

### 路线 B：低代码平台搭应用（表单/流程/台账）

| 平台 | 定位 | 适合场景 |
|------|------|---------|
| **活字格（Forguncy）** | 面向制造的低代码 | 自建 MES 表单、仓库作业、质量记录 |
| **简道云 / 明道云 / 织信 / 宜搭 / 氚云** | 通用低代码 | 审批流、台账、日报、看板 |
| Mendix / OutSystems / Power Apps | 国际低代码 | 复杂业务应用 |

**用途**：把各系统之间"缺口"的流程/表单快速搭起来，如检验记录、设备点检、异常上报。

### 路线 C：报表 / 看板（零代码数据可视化）

| 工具 | 特点 |
|------|------|
| **FineReport / FineBI** | 国内制造报表事实标准，连接数据库自动生成 |
| **Grafana / Metabase** | 开源，直连 DB 做监控看板 |
| 简道云/明道云仪表盘 | 低代码平台自带 |

### 推荐组合（最省力）

```
集成层：iPaaS（首选 n8n 自建免费，或华为云 ROMA）
前端看板：FineReport 或 Grafana
主数据维护：低代码平台（简道云/活字格）
审批流程：钉钉/企微审批 + 低代码表单
数据仓库：Doris/ClickHouse（iPaaS 定时同步进去）
```

---

## 8. 典型数据流示例

### 场景 1：销售订单 → 生产 → 发货（顺向）

```mermaid
sequenceDiagram
    participant ERP as ERP
    participant MES as MES
    participant WMS as WMS
    ERP->>MES: 下发生产工单（订单转工单）
    MES->>MES: 排产、报工、完工
    MES->>ERP: 完工入库、工时/成本回传
    MES->>WMS: 成品入库指令
    WMS->>WMS: 上架
    ERP->>WMS: 销售发货单
    WMS->>WMS: 拣货、出库
    WMS->>ERP: 出库回传（减库存、开票）
```

### 场景 2：采购收货（逆向）

```mermaid
sequenceDiagram
    participant ERP as ERP
    participant WMS as WMS
    participant QMS as QMS
    ERP->>WMS: 采购订单/到货通知
    WMS->>WMS: 收货、暂存
    WMS->>QMS: 触发来料检验
    QMS->>QMS: 检验、判定
    QMS->>WMS: 合格→上架 / 不合格→隔离
    WMS->>ERP: 收货回传（库存、应付）
```

### 场景 3：质量闭环

```mermaid
sequenceDiagram
    participant MES as MES
    participant QMS as QMS
    participant ERP as ERP
    MES->>QMS: 报工触发过程检验
    QMS->>QMS: 检出不合格（NCR）
    QMS->>MES: 隔离/返工指令
    QMS->>ERP: 不良品扣料、废品成本
```

### 场景 4：主数据分发

```mermaid
sequenceDiagram
    participant MDM as MDM
    participant Down as 下游系统
    MDM->>MDM: 新增/修改物料、供应商
    MDM->>Down: 发布主数据变更（消息/API）
    Down->>MDM: 确认接收（ACK）
```

---

## 9. 落地分阶段路线（建议）

| 阶段 | 目标 | 内容 | 无代码工具 |
|------|------|------|-----------|
| **P1** | 立地基 | 主数据治理 + ERP 打通（物料/供应商/客户统一） | 低代码平台建主数据台账 |
| **P2** | 管仓库 | ERP ↔ WMS（采购收货 / 销售发货 / 库存对账） | iPaaS 编排接口 |
| **P3** | 管车间 | ERP ↔ MES（工单下发 / 报工 / 成本回传） | iPaaS 编排接口 |
| **P4** | 管质量 + 看板 | QMS 接入 + 统一数据看板 | 报表工具 + iPaaS |

**经验提示**：
1. 先做主数据，再做接口——主数据不统一，后面全部返工。
2. 接口优先用**消息/异步**，避免系统间强耦合、一个系统宕机拖垮全局。
3. 老系统没有 API 时，用 **CDC（数据库同步）或 SFTP 文件对接**兜底。
4. 每对接一个系统，先定好**失败重试、幂等、对账**机制，否则出现"账实不符"难排查。

---

## 10. 附：选型速查表

| 场景 | 首选 | 备选 |
|------|------|------|
| 无代码集成 | n8n（免费自建）/ 华为云 ROMA | 阿里云数据集成、腾讯云 iPaaS |
| 金蝶/用友 ERP 对接 | 金蝶苍穹集成 / 用友 YonLinker | 通用 iPaaS |
| 低代码搭应用 | 活字格（制造）/ 简道云 | 明道云、织信、宜搭 |
| 报表看板 | FineReport / FineBI | Grafana、Metabase |
| 数仓 | Doris / ClickHouse | PostgreSQL + BI |
| 审批流程 | 钉钉/企微审批 | 低代码平台自带流程 |
