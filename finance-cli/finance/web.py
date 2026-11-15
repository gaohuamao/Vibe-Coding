# -*- coding: utf-8 -*-
"""Streamlit Web 界面"""
from datetime import date

import pandas as pd
import streamlit as st

from finance.database import add_record, delete_record, get_stats, init_db, list_records
from finance.models import DEFAULT_CATEGORIES

# 1. 页面配置：标题 + 宽屏布局
st.set_page_config(
    page_title="个人记账助手",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "Get Help": None,
        "Report a bug": None,
        "About": "个人记账助手 · 用 Python + Streamlit + SQLite 写成的网页记账工具",
    },
)

# 主色：清新青绿
PRIMARY = "#14B8A6"
PRIMARY_DARK = "#0D9488"


def inject_css() -> None:
    """注入全局自定义样式。"""
    st.markdown(
        f"""
        <style>
        :root {{
            --primary: {PRIMARY};
            --primary-dark: {PRIMARY_DARK};
            --bg: #F6F8FB;
            --card: #FFFFFF;
            --text: #1F2937;
            --muted: #6B7280;
            --border: #E5E7EB;
        }}

        /* ===== 全局字体与背景 ===== */
        html, body, [class*="css"] {{
            font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei",
                         -apple-system, "Segoe UI", Roboto, sans-serif;
            color: var(--text);
        }}
        [data-testid="stAppViewContainer"] {{
            background: linear-gradient(180deg, #EFFAF7 0%, var(--bg) 320px);
        }}
        [data-testid="stHeader"] {{
            background: transparent;
        }}
        .block-container {{
            padding-top: 2rem;
            padding-bottom: 3rem;
            max-width: 1100px;
        }}

        /* ===== 标题 ===== */
        h1, h2, h3 {{
            color: #0F172A;
            font-weight: 700;
            letter-spacing: -0.01em;
        }}
        h2 {{
            border-left: 4px solid var(--primary);
            padding-left: 0.75rem;
            margin-bottom: 0.5rem;
        }}

        /* ===== 侧边栏 ===== */
        [data-testid="stSidebar"] {{
            background: #FFFFFF;
            border-right: 1px solid var(--border);
        }}
        [data-testid="stSidebar"] .block-container {{
            padding-top: 1.5rem;
        }}
        .app-logo {{
            font-size: 1.35rem;
            font-weight: 700;
            color: #0F172A;
            padding: 0.25rem 0 0.75rem;
        }}
        .app-logo .accent {{
            color: var(--primary);
        }}

        /* ===== 按钮 ===== */
        button[kind="primary"] {{
            background: var(--primary) !important;
            border: none !important;
            color: #FFFFFF !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
            transition: background .15s ease !important;
        }}
        button[kind="primary"]:hover {{
            background: var(--primary-dark) !important;
            color: #FFFFFF !important;
        }}
        button[kind="secondary"] {{
            border-radius: 10px !important;
            border: 1px solid var(--border) !important;
            font-weight: 500 !important;
        }}

        /* ===== 表单 ===== */
        [data-testid="stForm"] {{
            background: var(--card);
            border: 1px solid var(--border) !important;
            border-radius: 16px;
            padding: 1.5rem 1.5rem 1rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04),
                        0 10px 28px rgba(15, 23, 42, 0.05);
        }}

        /* ===== 输入控件 ===== */
        [data-testid="stNumberInput"] input,
        [data-testid="stDateInput"] input,
        [data-testid="stTextInput"] input {{
            border-radius: 10px;
        }}
        [data-testid="stSelectbox"] [data-baseweb="select"] > div {{
            border-radius: 10px;
        }}

        /* ===== 表格 ===== */
        [data-testid="stDataFrame"] {{
            border: 1px solid var(--border);
            border-radius: 12px;
            overflow: hidden;
        }}
        [data-testid="stDataFrame"] thead th {{
            background: #F1F5F9 !important;
            color: #0F172A !important;
            font-weight: 600 !important;
        }}

        /* ===== KPI 卡片 ===== */
        .stat-card {{
            background: var(--card);
            border: 1px solid var(--border);
            border-radius: 16px;
            padding: 1.1rem 1.25rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04),
                        0 8px 24px rgba(15, 23, 42, 0.04);
            min-height: 108px;
        }}
        .stat-label {{
            font-size: 0.85rem;
            color: var(--muted);
            margin-bottom: 0.35rem;
        }}
        .stat-value {{
            font-size: 1.65rem;
            font-weight: 700;
            color: #0F172A;
            line-height: 1.2;
            word-break: break-all;
        }}
        .stat-value.money {{
            color: var(--primary-dark);
        }}
        .stat-sub {{
            font-size: 0.8rem;
            color: var(--muted);
            margin-top: 0.35rem;
        }}

        /* ===== 提示条 ===== */
        [data-testid="stAlert"] {{
            border-radius: 12px;
        }}

        /* ===== 页脚 ===== */
        .app-footer {{
            text-align: center;
            color: var(--muted);
            font-size: 0.8rem;
            padding-top: 2rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def stat_card(label: str, value: str, sub: str | None = None, money: bool = False) -> None:
    """渲染一张 KPI 卡片。"""
    value_cls = "stat-value money" if money else "stat-value"
    sub_html = f'<div class="stat-sub">{sub}</div>' if sub else ""
    st.markdown(
        f"""
        <div class="stat-card">
            <div class="stat-label">{label}</div>
            <div class="{value_cls}">{value}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


inject_css()

# 6. 启动时确保数据库存在（建表 + 写入默认分类）
init_db()

# 操作成功后的提示（用 session_state 保存，重跑页面后仍能显示）
if "msg" in st.session_state:
    st.success(st.session_state["msg"])
    del st.session_state["msg"]


# 2. 侧边栏导航
st.sidebar.markdown(
    '<div class="app-logo">💰 <span class="accent">个人记账助手</span></div>',
    unsafe_allow_html=True,
)
st.sidebar.caption("本地记账 · 数据存于 ~/.finance-cli/data.db")
page = st.sidebar.radio("导航", ["添加记录", "账目列表", "分类统计"])


# ---------- 3. 添加记录 ----------
if page == "添加记录":
    st.header("添加记录")
    st.caption("记下每一笔，清楚每一天的开销")

    with st.form("add_form"):
        amount = st.number_input("金额（元）", min_value=0.0, step=0.01, format="%.2f")
        category = st.selectbox("分类", DEFAULT_CATEGORIES)
        day = st.date_input("日期", value=date.today())
        note = st.text_input("备注（可选）")
        submitted = st.form_submit_button("保存")

    if submitted:
        if amount <= 0:
            st.error("金额必须大于 0")
        else:
            add_record(amount, category, str(day), note)
            st.session_state["msg"] = f"已保存：{category} {amount:.2f} 元"
            st.rerun()


# ---------- 4. 账目列表 ----------
elif page == "账目列表":
    st.header("账目列表")
    st.caption("按月份与分类筛选，底部查看合计")

    # 月份选项：从已有记录里提取
    all_records = list_records()
    months = sorted({r.record_date[:7] for r in all_records if r.record_date}, reverse=True)

    col1, col2 = st.columns(2)
    with col1:
        selected_month = st.selectbox("按月份筛选", ["全部"] + months)
    with col2:
        selected_cat = st.selectbox("按分类筛选", ["全部"] + DEFAULT_CATEGORIES)

    month = None if selected_month == "全部" else selected_month
    category_name = None if selected_cat == "全部" else selected_cat

    records = list_records(month=month, category_name=category_name)

    if not records:
        st.info("暂无账目，先去「添加记录」记一笔吧")
    else:
        # 表格展示
        df = pd.DataFrame([
            {"ID": r.id, "日期": r.record_date, "分类": r.category_name,
             "金额": r.amount, "备注": r.note}
            for r in records
        ])
        st.dataframe(df, use_container_width=True, hide_index=True)

        # KPI 卡片：合计 / 笔数 / 平均
        total = df["金额"].sum()
        avg = total / len(df)
        k1, k2, k3 = st.columns(3)
        with k1:
            stat_card("合计金额", f"¥ {total:,.2f}", money=True)
        with k2:
            stat_card("记录笔数", f"{len(df)} 笔")
        with k3:
            stat_card("平均每笔", f"¥ {avg:,.2f}", money=True)

        # 删除记录（database.py 已提供 delete_record）
        st.divider()
        st.subheader("删除记录")
        del_id = st.number_input("输入要删除的记录 ID", min_value=1, step=1)
        if st.button("删除"):
            if del_id not in [r.id for r in records]:
                st.error(f"ID {del_id} 不存在，请核对上表")
            else:
                delete_record(del_id)
                st.session_state["msg"] = f"已删除 ID 为 {del_id} 的记录"
                st.rerun()


# ---------- 5. 分类统计 ----------
else:
    st.header("分类统计")
    st.caption("查看各分类的支出构成")

    all_records = list_records()
    months = sorted({r.record_date[:7] for r in all_records if r.record_date}, reverse=True)
    selected_month = st.selectbox("按月份筛选", ["全部"] + months)
    month = None if selected_month == "全部" else selected_month

    stats = get_stats(month)

    if not stats:
        st.info("暂无数据可统计")
    else:
        total = sum(s["total"] for s in stats)
        top = max(stats, key=lambda s: s["total"])

        k1, k2, k3 = st.columns(3)
        with k1:
            stat_card("总支出", f"¥ {total:,.2f}", money=True)
        with k2:
            stat_card("最大分类", top["category"])
        with k3:
            stat_card("该分类合计", f"¥ {top['total']:,.2f}", money=True)

        rows = [
            {"分类": s["category"], "笔数": s["count"],
             "合计": s["total"], "占比": f"{s['total'] / total * 100:.1f}%"}
            for s in stats
        ]
        stats_df = pd.DataFrame(rows)
        st.dataframe(stats_df, use_container_width=True, hide_index=True)

        # 柱状图
        chart = pd.DataFrame(
            {"分类": [s["category"] for s in stats], "金额": [s["total"] for s in stats]}
        )
        st.subheader("柱状图")
        st.bar_chart(chart, x="分类", y="金额", color=PRIMARY)

st.markdown('<div class="app-footer">💰 个人记账助手 · 数据本地存储，安心记每一笔</div>', unsafe_allow_html=True)
