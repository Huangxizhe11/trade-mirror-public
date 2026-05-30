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

# 自动创建用户目录
for _d in [USER_DATA_ROOT, PROFILE_DIR, REPORTS_DIR, RAW_DIR,
           MARKET_DATA_DIR, ACCOUNTS_DIR, RELATIVITY_DIR, MASTERS_CUSTOM_DIR,
           CACHE_DIR, OHLC_DIR, STRATEGIES_DIR]:
    os.makedirs(_d, exist_ok=True)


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
