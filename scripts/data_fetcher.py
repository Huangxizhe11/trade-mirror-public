#!/usr/bin/env python3
"""
交易镜 · 行情数据获取引擎 v3.0
Data Fetcher — akshare 封装 + CSV 缓存 + Demo 降级

Usage:
    python data_fetcher.py fetch 600519 --start 2024-01-01
    python data_fetcher.py realtime 600519,000858
    python data_fetcher.py index
    python data_fetcher.py stocks
"""

import os
import sys
import json
import random
from datetime import datetime, timedelta

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from config import OHLC_DIR, CACHE_DIR, C

# ── akshare 可用性检测 ─────────────────────────────────────

HAS_AKSHARE = False
try:
    import akshare as ak
    HAS_AKSHARE = True
except ImportError:
    pass


# ── 缓存管理 ──────────────────────────────────────────────

def _cache_path(symbol):
    return os.path.join(OHLC_DIR, f"{symbol}.csv")


def _read_cache(symbol):
    path = _cache_path(symbol)
    if not os.path.exists(path):
        return None
    try:
        df = pd.read_csv(path, parse_dates=["date"])
        return df
    except Exception:
        return None


def _write_cache(symbol, df):
    path = _cache_path(symbol)
    df.to_csv(path, index=False)


def _append_cache(symbol, new_df):
    """追加最新数据到缓存（去重）"""
    cached = _read_cache(symbol)
    if cached is not None:
        combined = pd.concat([cached, new_df]).drop_duplicates(subset=["date"]).sort_values("date").reset_index(drop=True)
    else:
        combined = new_df.sort_values("date").reset_index(drop=True)
    _write_cache(symbol, combined)
    return combined


def clear_cache():
    """清除所有缓存"""
    import glob
    files = glob.glob(os.path.join(OHLC_DIR, "*.csv"))
    for f in files:
        os.remove(f)
    return len(files)


# ── akshare 数据获取 ──────────────────────────────────────

def _fetch_daily_akshare(symbol, start="20200101", end=None):
    """通过 akshare 获取日线数据"""
    if not HAS_AKSHARE:
        return None

    if end is None:
        end = datetime.now().strftime("%Y%m%d")

    # akshare 的 stock_zh_a_hist 接口
    try:
        df = ak.stock_zh_a_hist(
            symbol=symbol,
            period="daily",
            start_date=start,
            end_date=end,
            adjust="qfq"  # 前复权
        )
        if df is None or df.empty:
            return None

        # 标准化列名
        df = df.rename(columns={
            "日期": "date",
            "开盘": "open",
            "收盘": "close",
            "最高": "high",
            "最低": "low",
            "成交量": "volume",
            "成交额": "amount",
            "振幅": "amplitude",
            "涨跌幅": "change_pct",
            "涨跌额": "change",
            "换手率": "turnover",
        })
        df["date"] = pd.to_datetime(df["date"])
        df["symbol"] = symbol

        # 只保留需要的列
        keep_cols = ["date", "open", "high", "low", "close", "volume", "amount", "symbol"]
        keep_cols = [c for c in keep_cols if c in df.columns]
        df = df[keep_cols]

        return df

    except Exception as e:
        print(f"  {C.YELLOW}⚠ akshare 获取 {symbol} 失败: {e}{C.RESET}")
        return None


def _fetch_index_akshare(symbol="000001", start="20200101", end=None):
    """获取指数日线"""
    if not HAS_AKSHARE:
        return None

    if end is None:
        end = datetime.now().strftime("%Y%m%d")

    try:
        df = ak.stock_zh_index_daily(symbol=f"sh{symbol}")
        if df is None or df.empty:
            return None

        df = df.rename(columns={"date": "date", "open": "open", "high": "high",
                                "low": "low", "close": "close", "volume": "volume"})
        df["date"] = pd.to_datetime(df["date"])
        df["symbol"] = symbol

        # 按日期过滤
        start_dt = pd.to_datetime(start)
        end_dt = pd.to_datetime(end) if end else datetime.now()
        df = df[(df["date"] >= start_dt) & (df["date"] <= end_dt)]

        return df.reset_index(drop=True)

    except Exception as e:
        print(f"  {C.YELLOW}⚠ 获取指数 {symbol} 失败: {e}{C.RESET}")
        return None


def _fetch_realtime_akshare(symbols):
    """获取实时行情"""
    if not HAS_AKSHARE:
        return {}

    try:
        df = ak.stock_zh_a_spot_em()
        if df is None or df.empty:
            return {}

        result = {}
        for sym in symbols:
            row = df[df["代码"] == sym]
            if not row.empty:
                r = row.iloc[0]
                result[sym] = {
                    "price": float(r.get("最新价", 0)),
                    "change_pct": float(r.get("涨跌幅", 0)),
                    "volume": float(r.get("成交量", 0)),
                    "amount": float(r.get("成交额", 0)),
                    "pe": float(r.get("市盈率-动态", 0) or 0),
                    "pb": float(r.get("市净率", 0) or 0),
                    "name": str(r.get("名称", "")),
                }
        return result

    except Exception as e:
        print(f"  {C.YELLOW}⚠ 获取实时行情失败: {e}{C.RESET}")
        return {}


def _fetch_stock_list_akshare():
    """获取全 A 股列表"""
    if not HAS_AKSHARE:
        return []

    try:
        df = ak.stock_zh_a_spot_em()
        if df is None or df.empty:
            return []

        result = []
        for _, r in df.iterrows():
            result.append({
                "code": str(r.get("代码", "")),
                "name": str(r.get("名称", "")),
                "price": float(r.get("最新价", 0)),
                "change_pct": float(r.get("涨跌幅", 0)),
                "pe": float(r.get("市盈率-动态", 0) or 0),
                "pb": float(r.get("市净率", 0) or 0),
                "market_cap": float(r.get("总市值", 0) or 0),
            })
        return result

    except Exception as e:
        print(f"  {C.YELLOW}⚠ 获取股票列表失败: {e}{C.RESET}")
        return []


# ── Demo 数据生成 ──────────────────────────────────────────

def _generate_demo_daily(symbol, days=120, base_price=None):
    """生成模拟日线数据（随机游走）"""
    if base_price is None:
        # 根据股票代码给一个合理的基准价格
        price_map = {
            "600519": 1500, "000858": 130, "601318": 48, "600036": 35,
            "600276": 45, "000725": 4.5, "601012": 18, "300750": 200,
            "600900": 28, "002594": 250, "601899": 15, "600030": 20,
            "000001": 11, "601398": 5, "600887": 28,
        }
        base_price = price_map.get(symbol, 30 + random.random() * 100)

    dates = pd.bdate_range(end=datetime.now(), periods=days)
    prices = [base_price]
    for _ in range(days - 1):
        change = random.gauss(0, 0.02) * prices[-1]
        prices.append(max(0.5, prices[-1] + change))

    df = pd.DataFrame({
        "date": dates,
        "open": [p * (1 + random.uniform(-0.01, 0.01)) for p in prices],
        "high": [p * (1 + abs(random.gauss(0, 0.015))) for p in prices],
        "low": [p * (1 - abs(random.gauss(0, 0.015))) for p in prices],
        "close": prices,
        "volume": [int(random.uniform(50000, 500000)) for _ in range(days)],
        "symbol": symbol,
    })
    df["amount"] = df["close"] * df["volume"]
    return df


def _generate_demo_index(days=120):
    """生成模拟指数数据"""
    return _generate_demo_daily("000001", days, base_price=3200)


def _generate_demo_stock_list():
    """生成模拟股票列表"""
    stocks = [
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
    return [{"code": c, "name": n, "price": p, "change_pct": round(random.uniform(-3, 3), 2),
             "pe": pe, "pb": pb, "market_cap": p * random.uniform(1e9, 1e11)}
            for c, n, p, pe, pb in stocks]


# ── 统一接口 ──────────────────────────────────────────────

def fetch_daily(symbol, start="2024-01-01", end=None, use_cache=True):
    """
    获取日线数据，优先缓存 → akshare → 失败返回 None

    Args:
        symbol: 股票代码，如 "600519"
        start: 开始日期，如 "2024-01-01"
        end: 结束日期，默认今天
        use_cache: 是否使用缓存

    Returns:
        DataFrame[date, open, high, low, close, volume, amount, symbol] 或 None（失败时）
    """
    start_fmt = start.replace("-", "")
    end_fmt = end.replace("-", "") if end else datetime.now().strftime("%Y%m%d")

    # 1. 尝试缓存
    if use_cache:
        cached = _read_cache(symbol)
        if cached is not None and not cached.empty:
            start_dt = pd.to_datetime(start)
            end_dt = pd.to_datetime(end) if end else datetime.now()
            filtered = cached[(cached["date"] >= start_dt) & (cached["date"] <= end_dt)]
            if len(filtered) > 10:  # 有足够数据就用缓存
                return filtered.reset_index(drop=True)

    # 2. 尝试 akshare
    if HAS_AKSHARE:
        df = _fetch_daily_akshare(symbol, start_fmt, end_fmt)
        if df is not None and not df.empty:
            _append_cache(symbol, df)
            return df

    # 3. 失败
    print(f"  {C.RED}✗ 获取 {symbol} 行情失败（网络不可用或 akshare 未安装）{C.RESET}")
    return None


def fetch_realtime(symbols):
    """获取实时行情"""
    return _fetch_realtime_akshare(symbols)


def fetch_index(symbol="000001", start="2024-01-01", end=None):
    """获取指数日线（回测基准）"""
    if HAS_AKSHARE:
        df = _fetch_index_akshare(symbol, start.replace("-", ""),
                                   end.replace("-", "") if end else None)
        if df is not None and not df.empty:
            return df

    print(f"  {C.RED}✗ 获取指数数据失败{C.RESET}")
    return None


def fetch_stock_list():
    """获取全 A 股列表"""
    if HAS_AKSHARE:
        stocks = _fetch_stock_list_akshare()
        if stocks:
            return stocks

    print(f"  {C.RED}✗ 获取股票列表失败（网络不可用或 akshare 未安装）{C.RESET}")
    return []


def fetch_financial(symbol):
    """获取基本面数据（PE/PB/ROE）"""
    if HAS_AKSHARE:
        try:
            df = ak.stock_financial_analysis_indicator(symbol=symbol)
            if df is not None and not df.empty:
                latest = df.iloc[0]
                return {
                    "symbol": symbol,
                    "roe": float(latest.get("净资产收益率(%)", 0) or 0),
                    "revenue_growth": float(latest.get("主营业务收入增长率(%)", 0) or 0),
                }
        except Exception:
            pass
    return {"symbol": symbol, "roe": 0, "revenue_growth": 0}


# ── CLI ────────────────────────────────────────────────────

def main():
    import argparse
    p = argparse.ArgumentParser(description="行情数据获取 v3.0")
    sub = p.add_subparsers(dest="cmd")

    p_fetch = sub.add_parser("fetch", help="获取日线")
    p_fetch.add_argument("symbol", help="股票代码")
    p_fetch.add_argument("--start", default="2024-01-01")
    p_fetch.add_argument("--end", default=None)

    p_rt = sub.add_parser("realtime", help="实时行情")
    p_rt.add_argument("symbols", help="逗号分隔的代码列表")

    sub.add_parser("index", help="指数日线")
    sub.add_parser("stocks", help="股票列表")
    sub.add_parser("clear", help="清除缓存")

    args = p.parse_args()

    if args.cmd == "fetch":
        df = fetch_daily(args.symbol, args.start, args.end)
        if df is not None:
            print(f"  获取 {args.symbol}: {len(df)} 条")
            print(df.tail(10).to_string(index=False))
    elif args.cmd == "realtime":
        syms = [s.strip() for s in args.symbols.split(",")]
        data = fetch_realtime(syms)
        for sym, info in data.items():
            print(f"  {sym} {info['name']}: ¥{info['price']} ({info['change_pct']:+.2f}%)")
    elif args.cmd == "index":
        df = fetch_index()
        if df is not None:
            print(f"  上证指数: {len(df)} 条")
            print(df.tail(10).to_string(index=False))
    elif args.cmd == "stocks":
        stocks = fetch_stock_list()
        print(f"  共 {len(stocks)} 只股票")
        for s in stocks[:20]:
            print(f"    {s['code']} {s['name']}: ¥{s['price']} PE={s['pe']}")
    elif args.cmd == "clear":
        n = clear_cache()
        print(f"  已清除 {n} 个缓存文件")
    else:
        p.print_help()


if __name__ == "__main__":
    main()
