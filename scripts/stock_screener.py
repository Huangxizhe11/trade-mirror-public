#!/usr/bin/env python3
"""
交易镜 · 选股引擎 v3.0
Stock Screener — 技术/基本面/大师风格 三类筛选器

Usage:
    python stock_screener.py --master 巴菲特 --top 20
    python stock_screener.py --filter ma_cross --filter rsi_oversold --top 10
    python stock_screener.py --profile --top 20
"""

import os
import sys
import json
from datetime import datetime

import pandas as pd
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from config import DATA_DIR, MASTERS_PRESET_DIR, PROFILE_DIR, C
from data_fetcher import fetch_daily, fetch_stock_list, HAS_AKSHARE

# ── 技术指标计算 ──────────────────────────────────────────

def _calc_ma(prices, period):
    return prices.rolling(period).mean()


def _calc_rsi(prices, period=14):
    deltas = prices.diff()
    gain = deltas.where(deltas > 0, 0).rolling(period).mean()
    loss = (-deltas.where(deltas < 0, 0)).rolling(period).mean()
    rs = gain / loss.replace(0, 0.0001)
    return 100 - (100 / (1 + rs))


def _calc_macd(prices, fast=12, slow=26, signal=9):
    ema_fast = prices.ewm(span=fast, adjust=False).mean()
    ema_slow = prices.ewm(span=slow, adjust=False).mean()
    dif = ema_fast - ema_slow
    dea = dif.ewm(span=signal, adjust=False).mean()
    macd = (dif - dea) * 2
    return dif, dea, macd


# ── 筛选器 ────────────────────────────────────────────────

# 技术筛选器：输入 (daily_df, params) → bool
# 检查最新一天是否满足条件

def filter_ma_cross(df, params=None):
    """短期均线上穿长期均线（金叉）"""
    p = {"short": 5, "long": 20}
    if params:
        p.update(params)
    if len(df) < p["long"] + 2:
        return False
    close = df["close"]
    ma_s = _calc_ma(close, p["short"])
    ma_l = _calc_ma(close, p["long"])
    return (ma_s.iloc[-1] > ma_l.iloc[-1] and
            ma_s.iloc[-2] <= ma_l.iloc[-2])


def filter_ma_above(df, params=None):
    """短期均线在长期均线上方（多头排列）"""
    p = {"short": 5, "long": 20}
    if params:
        p.update(params)
    if len(df) < p["long"]:
        return False
    close = df["close"]
    ma_s = _calc_ma(close, p["short"])
    ma_l = _calc_ma(close, p["long"])
    return ma_s.iloc[-1] > ma_l.iloc[-1]


def filter_rsi_oversold(df, params=None):
    """RSI 超卖"""
    p = {"period": 14, "threshold": 30}
    if params:
        p.update(params)
    if len(df) < p["period"] + 1:
        return False
    rsi = _calc_rsi(df["close"], p["period"])
    return rsi.iloc[-1] <= p["threshold"]


def filter_rsi_overbought(df, params=None):
    """RSI 超买"""
    p = {"period": 14, "threshold": 70}
    if params:
        p.update(params)
    if len(df) < p["period"] + 1:
        return False
    rsi = _calc_rsi(df["close"], p["period"])
    return rsi.iloc[-1] >= p["threshold"]


def filter_macd_golden(df, params=None):
    """MACD 金叉"""
    if len(df) < 30:
        return False
    dif, dea, macd = _calc_macd(df["close"])
    return dif.iloc[-1] > dea.iloc[-1] and dif.iloc[-2] <= dea.iloc[-2]


def filter_volume_surge(df, params=None):
    """放量（成交量 > N 日均量 × ratio）"""
    p = {"ratio": 1.5, "period": 20}
    if params:
        p.update(params)
    if len(df) < p["period"] + 1:
        return False
    avg_vol = df["volume"].iloc[-p["period"]:-1].mean()
    return avg_vol > 0 and df["volume"].iloc[-1] > avg_vol * p["ratio"]


def filter_breakout(df, params=None):
    """突破 N 日新高"""
    p = {"days": 20}
    if params:
        p.update(params)
    if len(df) < p["days"] + 1:
        return False
    highest = df["high"].iloc[-p["days"]-1:-1].max()
    return df["close"].iloc[-1] > highest


def filter_pullback(df, params=None):
    """从高点回调 N%"""
    p = {"pct": 10, "lookback": 60}
    if params:
        p.update(params)
    if len(df) < p["lookback"]:
        return False
    highest = df["high"].iloc[-p["lookback"]:].max()
    if highest <= 0:
        return False
    pullback = (highest - df["close"].iloc[-1]) / highest * 100
    return pullback >= p["pct"]


# 筛选器注册表
FILTER_REGISTRY = {
    "ma_cross": {"fn": filter_ma_cross, "name": "均线金叉", "desc": "短期均线上穿长期均线"},
    "ma_above": {"fn": filter_ma_above, "name": "多头排列", "desc": "短期均线在长期均线上方"},
    "rsi_oversold": {"fn": filter_rsi_oversold, "name": "RSI超卖", "desc": "RSI进入超卖区"},
    "rsi_overbought": {"fn": filter_rsi_overbought, "name": "RSI超买", "desc": "RSI进入超买区"},
    "macd_golden": {"fn": filter_macd_golden, "name": "MACD金叉", "desc": "MACD线上穿信号线"},
    "volume_surge": {"fn": filter_volume_surge, "name": "放量", "desc": "成交量放大1.5倍"},
    "breakout": {"fn": filter_breakout, "name": "突破新高", "desc": "突破20日最高价"},
    "pullback": {"fn": filter_pullback, "name": "回调低吸", "desc": "从高点回调10%以上"},
}


# ── 大师风格筛选 ──────────────────────────────────────────

def _master_to_filters(master_name):
    """根据大师维度生成筛选器列表"""
    path = os.path.join(MASTERS_PRESET_DIR, f"{master_name}.json")
    if not os.path.exists(path):
        return []

    with open(path) as f:
        master = json.load(f)

    dims = master.get("dimensions", {})
    filters = []

    chase = dims.get("追涨倾向", 5)
    if chase <= 3:
        # 低吸型：回调 + 多头排列
        filters.append(("pullback", {"pct": 10, "lookback": 60}))
        filters.append(("ma_above", {"short": 20, "long": 60}))
    elif chase >= 7:
        # 追涨型：突破 + 放量
        filters.append(("breakout", {"days": 20}))
        filters.append(("volume_surge", {"ratio": 1.5}))
    else:
        # 平衡型：均线金叉
        filters.append(("ma_cross", {"short": 10, "long": 30}))

    hold = dims.get("持仓周期", 5)
    if hold >= 8:
        # 长线型：加 RSI 超卖（低位买入）
        filters.append(("rsi_oversold", {"period": 14, "threshold": 35}))

    return filters


# ── 主选股函数 ────────────────────────────────────────────

def screen_stocks(filters=None, master_name=None, profile=None, top_n=20):
    """
    选股主函数

    Args:
        filters: 筛选器列表 [(name, params), ...]
        master_name: 大师名称（自动转换为筛选器）
        profile: 用户画像（自动推荐筛选器）
        top_n: 返回数量

    Returns:
        list of {code, name, price, change_pct, pe, pb, match_filters, score}
    """
    # 确定筛选器
    if master_name:
        filters = _master_to_filters(master_name)
        print(f"  {C.CYAN}大师风格: {master_name}{C.RESET}")
    elif profile:
        filters = _profile_to_filters(profile)
        print(f"  {C.CYAN}画像匹配选股{C.RESET}")

    if not filters:
        print(f"  {C.YELLOW}⚠ 未指定筛选条件{C.RESET}")
        return []

    # 获取股票列表
    stocks = fetch_stock_list()
    if not stocks:
        print(f"  {C.RED}✗ 无法获取股票列表{C.RESET}")
        return []

    print(f"  📊 扫描 {len(stocks)} 只股票...")

    # 筛选
    results = []
    for stock in stocks:
        code = stock["code"]
        try:
            df = fetch_daily(code, start="2024-01-01")
            if df is None or len(df) < 30:
                continue

            # 检查所有筛选器
            matched = []
            for filter_name, filter_params in filters:
                filter_info = FILTER_REGISTRY.get(filter_name)
                if filter_info and filter_info["fn"](df, filter_params):
                    matched.append(filter_name)

            # 必须满足所有筛选器
            if len(matched) == len(filters):
                stock["match_filters"] = matched
                stock["match_reasons"] = [
                    FILTER_REGISTRY[f]["desc"] for f in matched
                    if f in FILTER_REGISTRY
                ]
                stock["score"] = len(matched) * 10 + (100 - stock.get("change_pct", 0))
                results.append(stock)
        except Exception:
            continue

    # 排序
    results.sort(key=lambda x: x.get("score", 0), reverse=True)
    return results[:top_n]


def _profile_to_filters(profile):
    """根据用户画像生成筛选器"""
    dims = profile.get("dimensions", {})
    filters = []

    chase = dims.get("chase_high", {}).get("score", 50)
    bf = dims.get("bottom_fish", {}).get("score", 50)

    if chase < 40:
        # 低追涨 → 低吸
        filters.append(("pullback", {"pct": 10, "lookback": 60}))
    elif chase > 60:
        # 高追涨 → 突破
        filters.append(("breakout", {"days": 20}))
    else:
        filters.append(("ma_cross", {"short": 10, "long": 30}))

    if bf > 60:
        filters.append(("rsi_oversold", {"period": 14, "threshold": 35}))

    return filters


# ── CLI ────────────────────────────────────────────────────

def main():
    import argparse
    p = argparse.ArgumentParser(description="选股引擎 v3.0")
    p.add_argument("--master", help="大师名称（按大师风格选股）")
    p.add_argument("--profile", action="store_true", help="基于用户画像选股")
    p.add_argument("--filter", action="append", help="筛选器名称（可多次使用）")
    p.add_argument("--top", type=int, default=20, help="返回数量")
    p.add_argument("--list-filters", action="store_true", help="列出所有筛选器")
    args = p.parse_args()

    if args.list_filters:
        print(f"\n{C.BOLD}📋 可用筛选器{C.RESET}\n")
        for key, info in FILTER_REGISTRY.items():
            print(f"  {C.CYAN}{key}{C.RESET} — {info['name']}: {info['desc']}")
        return

    filters = None
    if args.filter:
        filters = [(f, None) for f in args.filter]

    profile = None
    if args.profile:
        profile_path = os.path.join(PROFILE_DIR, "profile.json")
        if os.path.exists(profile_path):
            with open(profile_path) as f:
                profile = json.load(f)
        else:
            print(f"  {C.RED}✗ 未找到画像，请先运行分析{C.RESET}")
            return

    results = screen_stocks(
        filters=filters,
        master_name=args.master,
        profile=profile,
        top_n=args.top,
    )

    if results:
        print(f"\n{C.BOLD}📊 选股结果 ({len(results)} 只){C.RESET}\n")
        for i, s in enumerate(results, 1):
            c = C.GREEN if s.get("change_pct", 0) > 0 else C.RED
            filters_str = ", ".join(s.get("match_filters", []))
            print(f"  {i}. {C.BOLD}{s['code']}{C.RESET} {s['name']}: "
                  f"¥{s['price']} {c}{s.get('change_pct', 0):+.2f}%{C.RESET} "
                  f"PE={s.get('pe', '-')} [{filters_str}]")
    else:
        print(f"  {C.YELLOW}⚠ 未找到满足条件的股票{C.RESET}")


if __name__ == "__main__":
    main()
