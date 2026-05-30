#!/usr/bin/env python3
"""
TradeMirror 集中配置
Single source of truth for all paths and settings.
"""

import os

# ── 项目路径 ──────────────────────────────────────────────────

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

# 项目内数据目录
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
MASTERS_PRESET_DIR = os.path.join(DATA_DIR, "masters", "preset")
MASTERS_CUSTOM_DIR = os.path.join(DATA_DIR, "masters", "custom")
MASTERS_INDEX_PATH = os.path.join(DATA_DIR, "masters", "index.json")
QUESTION_BANK_PATH = os.path.join(DATA_DIR, "question_bank.json")
PROFILE_DIMENSIONS_PATH = os.path.join(DATA_DIR, "profile_dimensions.json")

# 项目内资产目录
ASSETS_DIR = os.path.join(PROJECT_ROOT, "assets")
RADAR_TEMPLATE_PATH = os.path.join(ASSETS_DIR, "profile_radar.html")
REPORT_TEMPLATE_PATH = os.path.join(ASSETS_DIR, "report_template.html")
BACKTEST_TEMPLATE_PATH = os.path.join(ASSETS_DIR, "backtest_report.html")
MASTER_PROFILES_DIR = os.path.join(ASSETS_DIR, "master_profiles")

# 项目内 demo 目录
DEMO_DIR = os.path.join(PROJECT_ROOT, "demo")
DEMO_TRADES_PATH = os.path.join(DEMO_DIR, "demo_trades.json")
DEMO_CHAT_PATH = os.path.join(DEMO_DIR, "demo_chat.json")

# ── 用户数据目录（~/TradeMirror/）──────────────────────────────

USER_HOME = os.path.expanduser("~")
USER_DATA_ROOT = os.path.join(USER_HOME, "TradeMirror")
PROFILE_DIR = os.path.join(USER_DATA_ROOT, "profiles")
REPORTS_DIR = os.path.join(USER_DATA_ROOT, "reports")
RAW_DIR = os.path.join(USER_DATA_ROOT, "raw")
MARKET_DATA_DIR = os.path.join(USER_DATA_ROOT, "market_data")
ACCOUNTS_DIR = os.path.join(USER_DATA_ROOT, "master_backtest", "accounts")
RELATIVITY_DIR = os.path.join(USER_DATA_ROOT, "master_backtest", "relativity")
CACHE_DIR = os.path.join(USER_DATA_ROOT, "cache")
OHLC_DIR = os.path.join(CACHE_DIR, "ohlc")
STRATEGIES_DIR = os.path.join(USER_DATA_ROOT, "strategies")
IDENTITY_FILE = os.path.join(USER_DATA_ROOT, "user_identity.json")
SETTINGS_FILE = os.path.join(USER_DATA_ROOT, "settings.json")
REMINDER_COUNTER_PATH = os.path.join(USER_DATA_ROOT, "reminder_counter.json")

# ── 默认股票池 ───────────────────────────────────────────────

DEFAULT_SYMBOLS = ["600519", "000858", "601318", "600036", "300750"]
DEFAULT_SYMBOLS_EXTENDED = [
    "600519", "000858", "601318", "600036", "300750",
    "000725", "601012", "600900", "002594", "601899",
]

# Demo 用的股票基础信息
DEMO_STOCKS = [
    ("600519", "贵州茅台", 1500, 35, 10.2),
    ("000858", "五粮液", 130, 22, 5.1),
    ("601318", "中国平安", 48, 8.5, 1.1),
    ("600036", "招商银行", 35, 6.2, 0.9),
    ("600276", "恒瑞医药", 45, 55, 8.3),
    ("000725", "京东方A", 4.5, 28, 1.2),
    ("601012", "隆基绿能", 18, 15, 2.1),
    ("300750", "宁德时代", 200, 28, 5.8),
    ("600900", "长江电力", 28, 22, 3.5),
    ("002594", "比亚迪", 250, 32, 6.2),
    ("601899", "紫金矿业", 15, 12, 2.8),
    ("600030", "中信证券", 20, 18, 1.5),
    ("000001", "平安银行", 11, 5.5, 0.6),
    ("601398", "工商银行", 5, 5.8, 0.7),
    ("600887", "伊利股份", 28, 20, 4.2),
]

# 自动创建用户目录
for _d in [USER_DATA_ROOT, PROFILE_DIR, REPORTS_DIR, RAW_DIR,
           MARKET_DATA_DIR, ACCOUNTS_DIR, RELATIVITY_DIR, MASTERS_CUSTOM_DIR,
           CACHE_DIR, OHLC_DIR, STRATEGIES_DIR]:
    os.makedirs(_d, exist_ok=True)


# ── 维度访问 Helper ─────────────────────────────────────────

def get_dim_score(dims, key, default=5):
    """从 dimensions dict 中获取分数（兼容嵌套和平铺格式）.

    dims 格式: {"chase_high": {"name":"追涨倾向", "score":93, ...}, ...}
    兼容旧格式: {"追涨倾向": 93, ...}
    """
    d = dims.get(key, default)
    if isinstance(d, dict):
        return d.get("score", d.get("value", default))
    if isinstance(d, (int, float)):
        return int(d)
    return default


SURVEY_DECAY_TRADES = 200  # 问卷权重衰减的交易笔数阈值


# ── ANSI 颜色码 ──────────────────────────────────────────────

class C:
    """终端颜色码，不依赖外部库"""
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    DIM     = "\033[2m"
    ITALIC  = "\033[3m"
    ULINE   = "\033[4m"
    RED     = "\033[31m"
    GREEN   = "\033[32m"
    YELLOW  = "\033[33m"
    BLUE    = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN    = "\033[36m"
    WHITE   = "\033[37m"
    GRAY    = "\033[90m"
    BG_RED  = "\033[41m"
    BG_GREEN = "\033[42m"
    BG_YELLOW = "\033[43m"
    BG_BLUE = "\033[44m"

    @staticmethod
    def disable():
        """禁用所有颜色（非 TTY 环境）"""
        for attr in dir(C):
            if attr.isupper() and not attr.startswith("_"):
                setattr(C, attr, "")

# 非交互终端自动禁用颜色
if not os.isatty(1):
    C.disable()
