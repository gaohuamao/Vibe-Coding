# -*- coding: utf-8 -*-
"""数据模型定义"""
from dataclasses import dataclass

# 6 个预设分类
DEFAULT_CATEGORIES = ["餐饮", "交通", "购物", "娱乐", "居住", "其他"]


@dataclass
class Category:
    """分类"""
    id: int
    name: str


@dataclass
class Record:
    """一条账目记录"""
    id: int
    amount: float          # 金额（元）
    category_id: int       # 分类 id，对应 categories 表
    record_date: str       # 记账日期，格式 YYYY-MM-DD
    note: str = ""         # 备注，可留空
    created_at: str = ""   # 创建时间
    # 运行时填充，非数据库字段：查询时通过 JOIN 分类表得到分类名
    category_name: str = ""
