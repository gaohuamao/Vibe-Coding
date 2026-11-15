# 个人记账助手（finance-cli）

一个用 **Python + Streamlit + SQLite** 写成的网页记账工具，运行在浏览器里，数据存在本地。

## 功能

- **添加记录**：金额、分类、日期、备注
- **账目列表**：按月份和分类筛选，表格展示，底部显示合计；支持按 ID 删除
- **分类统计**：统计表（分类 / 笔数 / 合计 / 占比）+ 柱状图

预设 6 个分类：餐饮、交通、购物、娱乐、居住、其他。

## 技术栈

- Python（>= 3.10）
- [Streamlit](https://streamlit.io/) —— 网页界面
- `sqlite3` —— Python 标准库，无需额外安装

## 目录结构

```
finance-cli/
├── finance/
│   ├── __init__.py     # 让 finance 成为一个可导入的包
│   ├── models.py       # 数据模型：DEFAULT_CATEGORIES、Category、Record
│   ├── database.py     # 数据库操作层：建表、增删查、统计
│   └── web.py          # Streamlit 网页界面（程序入口）
├── pyproject.toml      # 项目信息和依赖
├── .gitignore
└── README.md
```

分层说明：

- **models.py** —— 定义数据结构（分类、账目记录）
- **database.py** —— 负责所有数据库读写
- **web.py** —— 负责页面展示，调用 database.py

## 安装与运行

```bash
# 1. 创建虚拟环境
python3 -m venv .venv

# 2. 激活（可选，激活后可省略 .venv/bin/ 前缀）
source .venv/bin/activate

# 3. 安装依赖
pip install -e .

# 4. 启动
streamlit run finance/web.py
```

启动后浏览器会自动打开（或手动访问 http://localhost:8501）。

## 数据存放位置

所有账目存在本地 SQLite 数据库文件：

```
~/.finance-cli/data.db
```

删除这个文件即可清空全部数据。
