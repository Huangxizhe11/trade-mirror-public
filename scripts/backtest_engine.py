#!/usr/bin/env python3
"""
交易镜 · 回测引擎 v3.0
Backtest Engine — 事件驱动回测 + 绩效指标 + 基准对比

Usage:
    python backtest_engine.py strategy.json --start 2024-01-01 --end 2025-12-31
    python backtest_engine.py --demo --template turtle
"""

import os
import sys
import json
import math
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict

import pandas as pd
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from config import REPORTS_DIR, DEFAULT_SYMBOLS, DEFAULT_SYMBOLS_EXTENDED, C
from data_fetcher import fetch_daily, fetch_index, _generate_demo_daily


# ── 绩效结果 ──────────────────────────────────────────────

@dataclass
class BacktestResult:
    total_return: float = 0.0           # 总收益率 %
    annual_return: float = 0.0          # 年化收益率 %
    sharpe_ratio: float = 0.0           # 夏普比率
    max_drawdown: float = 0.0           # 最大回撤 %
    max_drawdown_duration: int = 0      # 最大回撤持续天数
    win_rate: float = 0.0              # 胜率 %
    profit_factor: float = 0.0         # 盈亏比
    total_trades: int = 0              # 总交易次数
    avg_holding_days: float = 0.0      # 平均持仓天数
    benchmark_return: float = 0.0      # 基准收益率 %
    alpha: float = 0.0                # 超额收益
    equity_curve: list = field(default_factory=list)
    trades: list = field(default_factory=list)
    monthly_returns: dict = field(default_factory=dict)
    strategy_name: str = ""
    period: str = ""
    initial_cash: float = 100000.0

    def to_dict(self):
        d = asdict(self)
        return d


# ── 回测引擎 ──────────────────────────────────────────────

class BacktestEngine:
    """事件驱动回测引擎"""

    # 手续费
    BUY_COMMISSION = 0.0003    # 买入佣金万三
    SELL_COMMISSION = 0.0003   # 卖出佣金万三
    STAMP_TAX = 0.0005         # 印花税万五
    SLIPPAGE = 0.001           # 滑点 0.1%

    def __init__(self, strategy: dict, initial_cash=100000, symbols=None):
        self.strategy = strategy
        self.initial_cash = initial_cash
        self.cash = initial_cash
        self.positions = {}   # symbol → {qty, avg_price, entry_date, entry_idx, highest_price}
        self.trades = []
        self.equity_curve = []
        self.symbols = symbols or []
        self._bar_idx = 0

    def run(self, data: dict, benchmark_data=None) -> BacktestResult:
        """
        运行回测

        Args:
            data: {symbol: DataFrame[date, open, high, low, close, volume]}
            benchmark_data: 基准指数 DataFrame（可选）

        Returns:
            BacktestResult
        """
        if not data:
            return BacktestResult(strategy_name=self.strategy.get("name", "未知"))

        # 获取所有交易日期
        all_dates = set()
        for df in data.values():
            all_dates.update(df["date"].tolist())
        all_dates = sorted(all_dates)

        if not all_dates:
            return BacktestResult(strategy_name=self.strategy.get("name", "未知"))

        # 预构建每只股票的 date→row_index 映射
        self._date_to_idx = {}
        for sym, df in data.items():
            self._date_to_idx[sym] = {row["date"]: i for i, row in df.iterrows()}

        # 按日期迭代
        for i, date in enumerate(all_dates):
            self._bar_idx = i
            self._process_day(date, data, i)
            self._record_equity(date, data)

        # 计算基准收益
        benchmark_return = 0.0
        if benchmark_data is not None and not benchmark_data.empty:
            start_price = benchmark_data.iloc[0]["close"]
            end_price = benchmark_data.iloc[-1]["close"]
            benchmark_return = (end_price / start_price - 1) * 100

        return self._calculate_result(all_dates, benchmark_return)

    def _process_day(self, date, data, idx):
        """处理一天的逻辑"""
        # 1. 检查出场条件（卖出）
        sell_signals = []
        for sym in list(self.positions.keys()):
            if sym in data:
                df = data[sym]
                sym_idx = self._date_to_idx.get(sym, {}).get(date)
                if sym_idx is not None:
                    row = df.loc[[sym_idx]]
                    if not row.empty:
                        if self._check_exit(sym, row.iloc[0], df, sym_idx):
                            sell_signals.append(sym)

        # 执行卖出
        for sym in sell_signals:
            self._sell(sym, date, data)

        # 2. 检查入场条件（买入）
        if len(self.positions) < self.strategy.get("position", {}).get("max_positions", 5):
            buy_signals = []
            for sym, df in data.items():
                if sym in self.positions:
                    continue
                sym_idx = self._date_to_idx.get(sym, {}).get(date)
                if sym_idx is not None:
                    row = df.loc[[sym_idx]]
                    if not row.empty:
                        if self._check_entry(sym, row.iloc[0], df, sym_idx):
                            buy_signals.append(sym)

            # 按信号顺序买入（限制仓位）
            for sym in buy_signals:
                if len(self.positions) >= self.strategy.get("position", {}).get("max_positions", 5):
                    break
                self._buy(sym, date, data)

    def _check_entry(self, symbol, bar, df, idx):
        """检查入场条件"""
        entry_rules = self.strategy.get("entry", [])
        if not entry_rules:
            return False

        for rule in entry_rules:
            indicator = rule.get("indicator", "")
            params = rule.get("params", {})
            condition = rule.get("condition", "")

            if indicator == "ma":
                if not self._check_ma_entry(bar, df, idx, params, condition):
                    return False
            elif indicator == "rsi":
                if not self._check_rsi_entry(bar, df, idx, params, condition):
                    return False
            elif indicator == "macd":
                if not self._check_macd_entry(bar, df, idx, params, condition):
                    return False
            elif indicator == "volume":
                if not self._check_volume_entry(bar, df, idx, params, condition):
                    return False
            elif indicator == "breakout":
                if not self._check_breakout_entry(bar, df, idx, params, condition):
                    return False
            elif indicator == "pullback":
                if not self._check_pullback_entry(bar, df, idx, params, condition):
                    return False
            elif indicator == "pe":
                if not self._check_pe_entry(bar, params, condition):
                    return False

        return True

    def _check_exit(self, symbol, bar, df, idx):
        """检查出场条件"""
        exit_rules = self.strategy.get("exit", [])
        pos = self.positions[symbol]

        # 更新最高价（用于移动止损）
        pos["highest_price"] = max(pos.get("highest_price", pos["avg_price"]), bar["high"])

        for rule in exit_rules:
            indicator = rule.get("indicator", "")
            params = rule.get("params", {})
            condition = rule.get("condition", "")

            if indicator == "stop_loss":
                loss_pct = (bar["close"] / pos["avg_price"] - 1) * 100
                if loss_pct <= -params.get("pct", 8):
                    return True
            elif indicator == "take_profit":
                gain_pct = (bar["close"] / pos["avg_price"] - 1) * 100
                if gain_pct >= params.get("pct", 20):
                    return True
            elif indicator == "trailing_stop":
                drawdown = (bar["close"] / pos["highest_price"] - 1) * 100
                if drawdown <= -params.get("pct", 8):
                    return True
            elif indicator == "ma":
                if self._check_ma_exit(bar, df, idx, params, condition):
                    return True
            elif indicator == "max_hold_days":
                hold_days = (bar["date"] - pos["entry_date"]).days if hasattr(bar["date"], 'days') else idx - pos.get("entry_idx", 0)
                if hold_days >= params.get("days", 20):
                    return True

        return False

    # ── 技术指标计算 ──────────────────────────────────────

    def _calc_ma(self, df, idx, period):
        """计算移动平均线"""
        if idx < period - 1:
            return None
        start = max(0, idx - period + 1)
        return df.iloc[start:idx + 1]["close"].mean()

    def _calc_rsi(self, df, idx, period=14):
        """计算 RSI"""
        if idx < period:
            return 50  # 默认中性
        start = max(0, idx - period)
        prices = df.iloc[start:idx + 1]["close"].values
        if len(prices) < 2:
            return 50
        deltas = np.diff(prices)
        gains = deltas[deltas > 0]
        losses = -deltas[deltas < 0]
        avg_gain = gains.mean() if len(gains) > 0 else 0
        avg_loss = losses.mean() if len(losses) > 0 else 0.0001
        rs = avg_gain / avg_loss
        return 100 - (100 / (1 + rs))

    def _calc_macd(self, df, idx, fast=12, slow=26, signal=9):
        """计算 MACD"""
        if idx < slow:
            return 0, 0, 0
        prices = df.iloc[:idx + 1]["close"]
        ema_fast = prices.ewm(span=fast, adjust=False).mean().iloc[-1]
        ema_slow = prices.ewm(span=slow, adjust=False).mean().iloc[-1]
        dif = ema_fast - ema_slow
        # 简化：用 DIF 近似 MACD
        return dif, 0, dif

    # ── 入场条件检查 ──────────────────────────────────────

    def _check_ma_entry(self, bar, df, idx, params, condition):
        short_p = params.get("short", 5)
        long_p = params.get("long", 20)
        ma_short = self._calc_ma(df, idx, short_p)
        ma_long = self._calc_ma(df, idx, long_p)
        if ma_short is None or ma_long is None:
            return False
        if condition == "golden_cross":
            # 当前短均线 > 长均线，前一根短均线 < 长均线
            prev_short = self._calc_ma(df, idx - 1, short_p) if idx > 0 else None
            prev_long = self._calc_ma(df, idx - 1, long_p) if idx > 0 else None
            if prev_short and prev_long:
                return ma_short > ma_long and prev_short <= prev_long
            return ma_short > ma_long
        elif condition == "above":
            return ma_short > ma_long
        return False

    def _check_rsi_entry(self, bar, df, idx, params, condition):
        rsi = self._calc_rsi(df, idx, params.get("period", 14))
        if condition == "oversold":
            return rsi <= params.get("threshold", 30)
        elif condition == "overbought":
            return rsi >= params.get("threshold", 70)
        return False

    def _check_macd_entry(self, bar, df, idx, params, condition):
        dif, dea, macd = self._calc_macd(df, idx)
        if condition == "golden_cross":
            if idx < 1:
                return False
            prev_dif, _, _ = self._calc_macd(df, idx - 1)
            return dif > 0 and prev_dif <= 0
        elif condition == "above_zero":
            return dif > 0
        return False

    def _check_volume_entry(self, bar, df, idx, params, condition):
        ratio = params.get("ratio", 1.5)
        period = params.get("period", 20)
        if idx < period:
            return False
        avg_vol = df.iloc[idx - period:idx]["volume"].mean()
        if avg_vol <= 0:
            return False
        return bar["volume"] > avg_vol * ratio

    def _check_breakout_entry(self, bar, df, idx, params, condition):
        days = params.get("days", 20)
        if idx < days:
            return False
        highest = df.iloc[idx - days:idx]["high"].max()
        return bar["close"] > highest

    def _check_pullback_entry(self, bar, df, idx, params, condition):
        pct = params.get("pct", 10) / 100
        lookback = params.get("lookback", 60)
        if idx < lookback:
            return False
        highest = df.iloc[idx - lookback:idx]["high"].max()
        if highest <= 0:
            return False
        pullback = (highest - bar["close"]) / highest
        return pullback >= pct

    def _check_pe_entry(self, bar, params, condition):
        # PE 需要外部数据，这里用简单模拟
        return True  # PE 过滤在 screener 层面做

    def _check_ma_exit(self, bar, df, idx, params, condition):
        period = params.get("period", 20)
        ma = self._calc_ma(df, idx, period)
        if ma is None:
            return False
        if condition == "death_cross":
            prev_ma = self._calc_ma(df, idx - 1, period) if idx > 0 else None
            if prev_ma:
                return bar["close"] < ma and df.iloc[idx - 1]["close"] >= prev_ma
            return bar["close"] < ma
        elif condition == "below":
            return bar["close"] < ma
        return False

    # ── 交易执行 ──────────────────────────────────────────

    def _buy(self, symbol, date, data):
        """执行买入"""
        sym_idx = self._date_to_idx.get(symbol, {}).get(date)
        if sym_idx is None:
            return
        df = data[symbol]
        price = df.loc[sym_idx, "close"]
        price_with_slippage = price * (1 + self.SLIPPAGE)

        # 计算仓位
        pos_config = self.strategy.get("position", {})
        pct = pos_config.get("pct", 20) / 100
        target_amount = self.cash * pct

        # 最少买 100 股
        qty = int(target_amount / price_with_slippage / 100) * 100
        if qty < 100:
            return

        cost = qty * price_with_slippage
        commission = max(cost * self.BUY_COMMISSION, 5)  # 最低 5 元
        total_cost = cost + commission

        if total_cost > self.cash:
            return

        self.cash -= total_cost
        self.positions[symbol] = {
            "qty": qty,
            "avg_price": price_with_slippage,
            "entry_date": date,
            "entry_idx": self._bar_idx,
            "highest_price": price,
            "cost": total_cost,
        }
        self.trades.append({
            "date": str(date)[:10],
            "symbol": symbol,
            "action": "buy",
            "price": round(price_with_slippage, 2),
            "qty": qty,
            "amount": round(cost, 2),
            "commission": round(commission, 2),
        })

    def _sell(self, symbol, date, data):
        """执行卖出"""
        if symbol not in self.positions:
            return

        sym_idx = self._date_to_idx.get(symbol, {}).get(date)
        if sym_idx is None:
            return

        pos = self.positions[symbol]
        df = data[symbol]
        price = df.loc[sym_idx, "close"]
        price_with_slippage = price * (1 - self.SLIPPAGE)

        revenue = pos["qty"] * price_with_slippage
        commission = max(revenue * self.SELL_COMMISSION, 5)
        stamp_tax = revenue * self.STAMP_TAX
        net_revenue = revenue - commission - stamp_tax

        self.cash += net_revenue
        pnl = net_revenue - pos["cost"]
        hold_days = (date - pos["entry_date"]).days if hasattr(date, 'days') else self._bar_idx - pos.get("entry_idx", 0)

        self.trades.append({
            "date": str(date)[:10],
            "symbol": symbol,
            "action": "sell",
            "price": round(price_with_slippage, 2),
            "qty": pos["qty"],
            "amount": round(revenue, 2),
            "commission": round(commission + stamp_tax, 2),
            "pnl": round(pnl, 2),
            "pnl_pct": round(pnl / pos["cost"] * 100, 2),
            "hold_days": hold_days,
        })

        del self.positions[symbol]

    def _record_equity(self, date, data):
        """记录当日净值"""
        position_value = 0
        for sym, pos in self.positions.items():
            if sym in data:
                sym_idx = self._date_to_idx.get(sym, {}).get(date)
                if sym_idx is not None:
                    df = data[sym]
                    position_value += pos["qty"] * df.loc[sym_idx, "close"]

        total = self.cash + position_value
        self.equity_curve.append({
            "date": str(date)[:10],
            "equity": round(total, 2),
            "cash": round(self.cash, 2),
            "positions": round(position_value, 2),
        })

    # ── 绩效计算 ──────────────────────────────────────────

    def _calculate_result(self, all_dates, benchmark_return):
        result = BacktestResult(
            strategy_name=self.strategy.get("name", "未知"),
            initial_cash=self.initial_cash,
        )

        if not self.equity_curve:
            return result

        # 基本指标
        initial = self.initial_cash
        final = self.equity_curve[-1]["equity"]
        result.total_return = round((final / initial - 1) * 100, 2)

        days = len(all_dates)
        years = max(days / 252, 0.01)
        if final > 0 and initial > 0:
            result.annual_return = round(((final / initial) ** (1 / years) - 1) * 100, 2)

        result.period = f"{all_dates[0]} ~ {all_dates[-1]}"

        # 净值序列
        equities = [e["equity"] for e in self.equity_curve]
        result.equity_curve = self.equity_curve

        # 夏普比率
        if len(equities) > 1:
            returns = pd.Series(equities).pct_change().dropna()
            if returns.std() > 0:
                result.sharpe_ratio = round((returns.mean() / returns.std()) * math.sqrt(252), 2)

        # 最大回撤
        peak = equities[0]
        max_dd = 0
        dd_start = 0
        dd_duration = 0
        max_dd_duration = 0
        for i, eq in enumerate(equities):
            if eq > peak:
                peak = eq
                dd_duration = 0
            else:
                dd_duration += 1
                dd = (peak - eq) / peak * 100
                if dd > max_dd:
                    max_dd = dd
                    max_dd_duration = dd_duration

        result.max_drawdown = round(max_dd, 2)
        result.max_drawdown_duration = max_dd_duration

        # 交易统计
        sell_trades = [t for t in self.trades if t["action"] == "sell"]
        result.total_trades = len(sell_trades)

        if sell_trades:
            wins = [t for t in sell_trades if t.get("pnl", 0) > 0]
            losses = [t for t in sell_trades if t.get("pnl", 0) <= 0]
            result.win_rate = round(len(wins) / len(sell_trades) * 100, 1)

            total_profit = sum(t.get("pnl", 0) for t in wins)
            total_loss = abs(sum(t.get("pnl", 0) for t in losses))
            result.profit_factor = round(total_profit / max(total_loss, 1), 2)

            hold_days = [t.get("hold_days", 0) for t in sell_trades]
            result.avg_holding_days = round(sum(hold_days) / len(hold_days), 1)

        # 基准对比
        result.benchmark_return = round(benchmark_return, 2)
        result.alpha = round(result.total_return - benchmark_return, 2)

        # 月度收益
        monthly = {}
        for e in self.equity_curve:
            month = e["date"][:7]
            if month not in monthly:
                monthly[month] = {"start": e["equity"], "end": e["equity"]}
            monthly[month]["end"] = e["equity"]

        for month, vals in monthly.items():
            if vals["start"] > 0:
                result.monthly_returns[month] = round((vals["end"] / vals["start"] - 1) * 100, 2)

        return result


# ── Demo 回测 ──────────────────────────────────────────────

def run_demo_backtest(strategy, symbols=None, days=250):
    """使用模拟数据快速回测"""
    if symbols is None:
        symbols = DEFAULT_SYMBOLS_EXTENDED

    # 生成模拟数据
    data = {}
    for sym in symbols:
        data[sym] = _generate_demo_daily(sym, days=days)

    # 生成模拟基准
    benchmark = _generate_demo_daily("000001", days=days, base_price=3200)

    engine = BacktestEngine(strategy, symbols=symbols)
    return engine.run(data, benchmark)


# ── CLI ────────────────────────────────────────────────────

def main():
    import argparse
    p = argparse.ArgumentParser(description="回测引擎 v3.0")
    p.add_argument("strategy", nargs="?", help="策略 JSON 文件路径")
    p.add_argument("--demo", action="store_true", help="使用模拟数据")
    p.add_argument("--template", help="使用模板（仅 demo 模式）")
    p.add_argument("--start", default="2024-01-01")
    p.add_argument("--end", default=None)
    p.add_argument("--symbols", help="逗号分隔的股票代码")
    p.add_argument("--cash", type=float, default=100000)
    p.add_argument("--output", help="输出目录")
    args = p.parse_args()

    # 加载策略
    strategy = None
    if args.strategy:
        with open(args.strategy) as f:
            strategy = json.load(f)
    elif args.demo and args.template:
        # 从模板加载
        from strategy_engine import generate_strategy
        strategy = generate_strategy("template", {"name": args.template})

    if not strategy:
        print(f"  {C.RED}✗ 请指定策略文件或使用 --demo --template{C.RESET}")
        return

    symbols = args.symbols.split(",") if args.symbols else None

    if args.demo:
        print(f"  {C.CYAN}🎮 Demo 回测模式{C.RESET}")
        result = run_demo_backtest(strategy, symbols)
    else:
        print(f"  {C.CYAN}📊 真实数据回测{C.RESET}")
        if not symbols:
            symbols = DEFAULT_SYMBOLS
        data = {}
        for sym in symbols:
            data[sym] = fetch_daily(sym, args.start, args.end)
        benchmark = fetch_index("000001", args.start, args.end)
        engine = BacktestEngine(strategy, args.cash, symbols)
        result = engine.run(data, benchmark)

    # 打印结果
    _print_result(result)

    # 保存结果
    output_dir = args.output or REPORTS_DIR
    os.makedirs(output_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = os.path.join(output_dir, f"backtest_{ts}.json")
    with open(output_path, "w") as f:
        json.dump(result.to_dict(), f, ensure_ascii=False, indent=2)
    print(f"\n  {C.GREEN}✓{C.RESET} 结果已保存: {output_path}")


def _print_result(result):
    """打印回测结果"""
    print(f"\n{C.BOLD}{C.BLUE}{'─' * 50}")
    print(f"  📈 回测结果 · {result.strategy_name}")
    print(f"{'─' * 50}{C.RESET}\n")

    # 核心指标
    ret_c = C.GREEN if result.total_return > 0 else C.RED
    print(f"  总收益率:     {ret_c}{result.total_return:+.2f}%{C.RESET}")
    print(f"  年化收益:     {ret_c}{result.annual_return:+.2f}%{C.RESET}")
    print(f"  基准收益:     {result.benchmark_return:+.2f}%")
    alpha_c = C.GREEN if result.alpha > 0 else C.RED
    print(f"  Alpha:        {alpha_c}{result.alpha:+.2f}%{C.RESET}")
    print(f"  夏普比率:     {result.sharpe_ratio}")
    print(f"  最大回撤:     {C.RED}{result.max_drawdown:.2f}%{C.RESET} ({result.max_drawdown_duration}天)")
    print(f"  胜率:         {result.win_rate:.1f}%")
    print(f"  盈亏比:       {result.profit_factor}")
    print(f"  交易次数:     {result.total_trades}")
    print(f"  平均持仓:     {result.avg_holding_days:.1f} 天")
    print(f"  回测区间:     {result.period}")

    # 月度收益（最近 6 个月）
    if result.monthly_returns:
        print(f"\n  月度收益:")
        for month, ret in list(result.monthly_returns.items())[-6:]:
            c = C.GREEN if ret > 0 else C.RED
            print(f"    {month}: {c}{ret:+.2f}%{C.RESET}")


if __name__ == "__main__":
    main()
