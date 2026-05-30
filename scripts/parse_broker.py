#!/usr/bin/env python3
"""
Brokerage Trade Data Parser
Parses trading records exported from major Chinese brokerages.

Supported formats:
- Generic CSV/Excel (configurable column mapping)
- 华泰证券 涨乐财富通
- 东方财富
- 同花顺
- 中信证券
- 交割单 image/PDF (via AI vision, handled by the Agent)

Usage:
    python parse_broker.py --input trades.csv --broker auto
    python parse_broker.py --input trades.xlsx --broker ht
    python parse_broker.py --input 交割单.png --mode vision
"""
import csv
import json
import sys
import os
import re
from datetime import datetime
from typing import List, Dict, Optional, Tuple


# ── Brokerage Column Mappings ──────────────────────────────

BROKER_MAPPINGS = {
    "generic": {
        "date": ["成交日期", "交易日期", "日期", "委托日期", "date", "trade_date"],
        "code": ["证券代码", "股票代码", "代码", "code", "stock_code"],
        "name": ["证券名称", "股票名称", "名称", "name", "stock_name"],
        "direction": ["买卖标志", "操作", "方向", "买卖方向", "direction"],
        "price": ["成交价格", "成交价", "价格", "price"],
        "quantity": ["成交数量", "成交量", "数量", "quantity", "volume"],
        "amount": ["成交金额", "成交额", "金额", "amount"],
        "time": ["成交时间", "交易时间", "时间", "time", "trade_time"],
        "commission": ["手续费", "佣金", "commission", "fee"],
        "pnl": ["盈亏", "浮动盈亏", "profit_loss", "pnl"],
    },
    "ht": {  # 华泰 涨乐财富通
        "date": ["成交日期", "委托日期"],
        "code": ["证券代码"],
        "name": ["证券名称"],
        "direction": ["买卖标志", "买卖"],
        "price": ["成交均价", "成交价格"],
        "quantity": ["成交数量"],
        "amount": ["成交金额", "发生金额"],
        "time": ["成交时间"],
        "commission": ["手续费", "佣金"],
        "pnl": ["盈亏"],
    },
    "eastmoney": {  # 东方财富
        "date": ["成交日期", "委托日期"],
        "code": ["证券代码"],
        "name": ["证券名称"],
        "direction": ["操作", "买卖"],
        "price": ["成交均价", "成交价"],
        "quantity": ["成交数量"],
        "amount": ["成交金额"],
        "time": ["成交时间"],
        "commission": ["手续费"],
        "pnl": ["盈亏", "浮动盈亏"],
    },
    "ths": {  # 同花顺
        "date": ["交易日期", "成交日期"],
        "code": ["交易代码", "证券代码"],
        "name": ["股票名称", "证券名称"],
        "direction": ["买卖方向", "操作"],
        "price": ["成交价格"],
        "quantity": ["成交数量", "成交量"],
        "amount": ["成交金额"],
        "time": ["成交时间"],
        "commission": ["手续费", "佣金"],
        "pnl": ["盈亏金额", "盈亏"],
    },
    "citic": {  # 中信证券
        "date": ["交易日期", "成交日期"],
        "code": ["证券代码"],
        "name": ["证券名称"],
        "direction": ["买卖方向", "BS"],
        "price": ["成交价格"],
        "quantity": ["成交数量"],
        "amount": ["成交金额"],
        "time": ["成交时间"],
        "commission": ["佣金", "手续费"],
        "pnl": ["盈亏"],
    },
}


# ── Direction Detection ────────────────────────────────────

def detect_direction(value: str) -> str:
    """Detect buy/sell from various brokerage formats."""
    v = str(value).strip().lower()
    # Buy indicators
    if any(x in v for x in ["买入", "买", "buy", "b", "申购", "认购"]):
        return "buy"
    # Sell indicators
    if any(x in v for x in ["卖出", "卖", "sell", "s", "赎回"]):
        return "sell"
    return "buy"  # default


# ── Date Parsing ───────────────────────────────────────────

def parse_date(value: str) -> str:
    """Parse various date formats to ISO format."""
    v = str(value).strip()
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d",
        "%Y%m%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(v, fmt)
            return dt.strftime("%Y-%m-%dT%H:%M:%S")
        except ValueError:
            continue
    # Try with Chinese date format
    cn_match = re.match(r"(\d{4})年(\d{1,2})月(\d{1,2})日", v)
    if cn_match:
        y, m, d = cn_match.groups()
        return f"{y}-{int(m):02d}-{int(d):02d}T09:30:00"
    return v


# ── Main Parser ────────────────────────────────────────────

def parse_csv(filepath: str, broker: str = "auto") -> Tuple[List[Dict], str]:
    """
    Parse a brokerage CSV/Excel file into standardized trade records.

    Returns: (trades_list, detected_broker)
    """
    rows = []
    with open(filepath, "r", encoding="utf-8-sig") as f:
        # Try to detect delimiter
        sample = f.read(4096)
        f.seek(0)
        delimiter = "," if sample.count(",") > sample.count("\t") else "\t"
        reader = csv.DictReader(f, delimiter=delimiter)
        for row in reader:
            rows.append({k.strip(): v.strip() for k, v in row.items() if k})

    if not rows:
        return [], "unknown"

    # Auto-detect broker by checking column names
    if broker == "auto":
        broker = detect_broker(rows[0].keys())
        if broker == "unknown":
            broker = "generic"

    mapping = BROKER_MAPPINGS.get(broker, BROKER_MAPPINGS["generic"])
    columns = list(rows[0].keys())

    # Build column index
    col_idx = {}
    for field, aliases in mapping.items():
        for alias in aliases:
            for col in columns:
                if alias.lower() == col.lower() or alias in col:
                    col_idx[field] = col
                    break
            if field in col_idx:
                break

    # Parse rows
    trades = []
    for row in rows:
        try:
            date_val = row.get(col_idx.get("date", ""), "")
            code_val = row.get(col_idx.get("code", ""), "")
            name_val = row.get(col_idx.get("name", ""), code_val)
            direction_val = row.get(col_idx.get("direction", ""), "买入")
            price_val = row.get(col_idx.get("price", ""), "0")
            qty_val = row.get(col_idx.get("quantity", ""), "0")
            amount_val = row.get(col_idx.get("amount", ""), "0")
            time_val = row.get(col_idx.get("time", ""), date_val)
            commission_val = row.get(col_idx.get("commission", ""), "0")
            pnl_val = row.get(col_idx.get("pnl", ""), "")

            price = _parse_number(price_val)
            quantity = int(_parse_number(qty_val) or 0)
            amount = _parse_number(amount_val) or (price * quantity)
            commission = _parse_number(commission_val) or 0

            trade = {
                "stock_code": _clean_code(code_val),
                "stock_name": name_val,
                "direction": detect_direction(direction_val),
                "price": price,
                "quantity": quantity,
                "amount": round(amount, 2),
                "trade_time": parse_date(time_val or date_val),
                "reason": "",
                "emotion_tag": "",
            }

            if commission_val and float(commission_val) > 0:
                trade["commission"] = round(commission, 2)

            if pnl_val and pnl_val.strip():
                pnl = _parse_number(pnl_val)
                if pnl is not None:
                    trade["profit_loss"] = round(pnl, 2)

            if trade["price"] > 0 and trade["quantity"] > 0:
                trades.append(trade)

        except (ValueError, KeyError) as e:
            continue

    return trades, broker


def detect_broker(columns: List[str]) -> str:
    """Auto-detect brokerage from column names."""
    cols_lower = [c.lower() for c in columns]
    all_cols = " ".join(cols_lower)

    if "发生金额" in all_cols or "成交均价" in all_cols:
        return "ht"
    if "浮动盈亏" in all_cols:
        return "eastmoney"
    if "交易代码" in all_cols and "买卖方向" in all_cols:
        return "ths"
    if "bs" in all_cols or any("bs" in c for c in cols_lower):
        return "citic"
    return "generic"


def _parse_number(val: str) -> Optional[float]:
    """Parse a numeric value, handling Chinese formatting."""
    if not val:
        return None
    v = str(val).strip().replace(",", "").replace("，", "").replace("¥", "").replace("元", "")
    try:
        return float(v)
    except ValueError:
        return None


def _clean_code(code: str) -> str:
    """Clean stock code (remove exchange prefix like sh.600519)."""
    code = str(code).strip().upper()
    code = re.sub(r"^(SH\.|SZ\.|SH|SZ|BJ)", "", code)
    return code


# ── CLI ────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Parse brokerage trade data")
    parser.add_argument("--input", required=True, help="Input CSV/Excel file")
    parser.add_argument("--broker", default="auto",
                       choices=["auto", "generic", "ht", "eastmoney", "ths", "citic"],
                       help="Brokerage name (auto-detect by default)")
    parser.add_argument("--output", help="Output JSON file")
    args = parser.parse_args()

    ext = os.path.splitext(args.input)[1].lower()

    if ext == ".xlsx" or ext == ".xls":
        # Try converting xlsx to CSV first
        try:
            import subprocess
            csv_path = args.input.replace(ext, ".csv")
            subprocess.run([
                "python3", "-c",
                f"import pandas as pd; pd.read_excel('{args.input}').to_csv('{csv_path}', index=False)"
            ], check=True, capture_output=True)
            args.input = csv_path
        except Exception:
            print("Error: Excel parsing requires pandas. Install: pip install pandas openpyxl", file=sys.stderr)
            sys.exit(1)

    trades, detected = parse_csv(args.input, args.broker)
    result = {
        "source_file": args.input,
        "detected_broker": detected,
        "trade_count": len(trades),
        "trades": trades,
    }

    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w") as f:
            f.write(output)
        print(f"Parsed {len(trades)} trades → {args.output}")
    else:
        print(output)
