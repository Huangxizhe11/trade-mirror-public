#!/usr/bin/env python3
"""
TradeMirror Core Analysis Engine
Multi-agent stock trading review system

Usage:
    python review_agent.py --mode analyze --input trades.json --output report.json
    python review_agent.py --mode stats --input trades.json
    python review_agent.py --mode sample > sample_trades.json
"""
import json
import sys
import os
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field


# ── Data Models ────────────────────────────────────────────

@dataclass
class TradeRecord:
    stock_code: str
    stock_name: str
    direction: str  # 'buy' or 'sell'
    price: float
    quantity: int
    amount: float
    trade_time: str
    reason: str = ""
    emotion_tag: str = ""
    profit_loss: Optional[float] = None

    @classmethod
    def from_dict(cls, d: dict) -> "TradeRecord":
        return cls(
            stock_code=d.get("stock_code", ""),
            stock_name=d.get("stock_name", ""),
            direction=d.get("direction", "buy"),
            price=float(d.get("price", 0)),
            quantity=int(d.get("quantity", 0)),
            amount=float(d.get("amount", 0)),
            trade_time=d.get("trade_time", ""),
            reason=d.get("reason", ""),
            emotion_tag=d.get("emotion_tag", ""),
            profit_loss=float(d["profit_loss"]) if d.get("profit_loss") is not None else None,
        )

@dataclass
class AgentResult:
    agent_name: str
    agent_role: str
    score: float
    key_findings: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    analysis_content: str = ""


# ── Statistical Engine ─────────────────────────────────────

def calculate_stats(trades: List[TradeRecord]) -> Dict[str, Any]:
    """Calculate comprehensive trading statistics."""
    if not trades:
        return {"trade_count": 0, "total_pnl": 0}

    winning = [t for t in trades if t.profit_loss and t.profit_loss > 0]
    losing = [t for t in trades if t.profit_loss and t.profit_loss < 0]
    total_pnl = sum(t.profit_loss or 0 for t in trades)

    # Max drawdown
    cumulative = 0
    peak = 0
    max_dd = 0
    for t in trades:
        cumulative += (t.profit_loss or 0)
        peak = max(peak, cumulative)
        max_dd = max(max_dd, peak - cumulative)

    # Profit factor
    total_profit = sum(t.profit_loss or 0 for t in winning)
    total_loss = abs(sum(t.profit_loss or 0 for t in losing))
    profit_factor = total_profit / max(total_loss, 1)

    # Best & worst
    best = max(trades, key=lambda t: t.profit_loss or float("-inf"), default=None)
    worst = min(trades, key=lambda t: t.profit_loss or float("inf"), default=None)

    return {
        "total_trades": len(trades),
        "win_trades": len(winning),
        "lose_trades": len(losing),
        "win_rate": round(len(winning) / len(trades) * 100, 1) if trades else 0,
        "total_pnl": round(total_pnl, 2),
        "avg_profit": round(sum(t.profit_loss or 0 for t in winning) / max(len(winning), 1), 2),
        "avg_loss": round(sum(t.profit_loss or 0 for t in losing) / max(len(losing), 1), 2),
        "profit_factor": round(profit_factor, 2),
        "max_drawdown": round(max_dd, 2),
        "buy_count": len([t for t in trades if t.direction == "buy"]),
        "sell_count": len([t for t in trades if t.direction == "sell"]),
        "best_trade": {
            "stock_name": best.stock_name,
            "profit_loss": best.profit_loss,
        } if best else None,
        "worst_trade": {
            "stock_name": worst.stock_name,
            "profit_loss": worst.profit_loss,
        } if worst else None,
    }


# ── Agent Analysis Functions ────────────────────────────────

BEHAVIORAL_BIASES = {
    "追涨杀跌": "价格上涨追买，下跌恐慌卖出",
    "处置效应": "盈利急于卖出，亏损不愿止损",
    "过度自信": "高估自己的判断能力",
    "锚定效应": "过分依赖某个参考价格",
    "损失厌恶": "对亏损的敏感度远大于盈利",
    "羊群效应": "盲目跟随大众操作",
    "确认偏差": "只关注支持自己判断的信息",
    "报复性交易": "亏损后急于翻本频繁交易",
}


def analyze_strategy(trades: List[TradeRecord], stats: Dict) -> AgentResult:
    """策略分析师：评估交易策略有效性"""
    holding_analysis = _analyze_holdings(trades)
    pattern_analysis = _analyze_patterns(trades)

    findings = []
    suggestions = []

    # Win rate assessment
    if stats["win_rate"] < 40:
        findings.append(f"胜率仅{stats['win_rate']}%，策略有效性严重不足")
        suggestions.append("暂停实盘交易，先通过模拟盘验证策略")
    elif stats["win_rate"] < 55:
        findings.append(f"胜率{stats['win_rate']}%，策略需要优化")
        suggestions.append("回顾每笔亏损交易，找出共性原因")

    # Profit factor
    if stats["profit_factor"] < 1.0:
        findings.append(f"盈亏比仅{stats['profit_factor']}，赚小亏大")
        suggestions.append("设置止盈止损比至少2:1，确保盈利覆盖亏损")
    elif stats["profit_factor"] >= 2.0:
        findings.append(f"盈亏比{stats['profit_factor']}，策略效率良好")

    # Hold time analysis
    if holding_analysis["avg_hold_days"] < 2:
        findings.append(f"平均持仓{holding_analysis['avg_hold_days']}天，过度交易")
        suggestions.append("将最低持仓时间提升至3天以上，减少摩擦成本")

    # Entry/exist pattern
    findings.extend(pattern_analysis["findings"])
    suggestions.extend(pattern_analysis["suggestions"])

    score = max(10, min(95, int(
        stats["win_rate"] * 0.4
        + min(stats["profit_factor"] * 15, 30)
        + (10 if holding_analysis["avg_hold_days"] >= 3 else 5)
        + (10 if not pattern_analysis["chase_high"] else 0)
    )))

    return AgentResult(
        agent_name="策略分析师",
        agent_role="strategy_analyst",
        score=score,
        key_findings=findings[:5],
        suggestions=suggestions[:5],
    )


def analyze_sentiment(trades: List[TradeRecord], stats: Dict) -> AgentResult:
    """情绪分析师：检测行为金融学偏差"""
    findings = []
    suggestions = []
    biases_detected = []

    # Detect chasing highs
    buy_trades = [t for t in trades if t.direction == "buy"]
    emotion_tags = [t.emotion_tag for t in trades if t.emotion_tag]

    excitement_count = sum(1 for e in emotion_tags if e in ["兴奋", "乐观", "期待"])
    panic_count = sum(1 for e in emotion_tags if e in ["恐慌", "焦虑", "后悔"])

    if excitement_count > len(trades) * 0.3:
        biases_detected.append("追涨杀跌")
        findings.append(f"追涨情绪明显：{excitement_count}笔交易带有兴奋/乐观情绪")
        suggestions.append("建立'买入冷静期'制度：看到机会至少等待30分钟再下单")

    # Detect disposition effect
    if stats["win_rate"] > 50 and stats["total_pnl"] < 0:
        biases_detected.append("处置效应")
        findings.append("存在处置效应：盈利小赚就跑，亏损死扛")
        suggestions.append("统一止盈止损规则：盈利15%或亏损5%必须执行")

    # Detect revenge trading
    losing_streak = 0
    for t in trades:
        if t.profit_loss and t.profit_loss < 0:
            losing_streak += 1
    if losing_streak >= 2:
        biases_detected.append("报复性交易")
        findings.append(f"连续{losing_streak}笔亏损后仍有交易，存在报复性倾向")
        suggestions.append("连续亏损2笔后强制休息1天")

    if panic_count > excitement_count:
        biases_detected.append("损失厌恶")
        findings.append("恐慌情绪多于乐观，损失厌恶偏差明显")
        suggestions.append("练习交易日志，记录每笔交易的情绪状态（0-10分）")

    if not biases_detected:
        biases_detected.append("无显著偏差")

    score = max(10, min(95, 100 - len(biases_detected) * 15))

    return AgentResult(
        agent_name="情绪分析师",
        agent_role="sentiment_analyst",
        score=score,
        key_findings=findings[:5],
        suggestions=suggestions[:5],
    )


def analyze_risk(trades: List[TradeRecord], stats: Dict) -> AgentResult:
    """风控审计师：评估风险管理水平"""
    findings = []
    suggestions = []

    # Max drawdown
    total_capital = sum(t.amount for t in trades if t.direction == "buy")
    if total_capital > 0:
        dd_ratio = stats["max_drawdown"] / total_capital * 100
        if dd_ratio > 15:
            findings.append(f"最大回撤{dd_ratio:.1f}%，远超合理上限8%")
            suggestions.append("总仓位回撤超10%时强制减仓至50%")
        elif dd_ratio > 8:
            findings.append(f"最大回撤{dd_ratio:.1f}%，略超合理范围")

    # Position concentration
    stock_amounts: Dict[str, float] = {}
    for t in trades:
        if t.direction == "buy":
            stock_amounts[t.stock_code] = stock_amounts.get(t.stock_code, 0) + t.amount
    if stock_amounts:
        max_pct = max(stock_amounts.values()) / total_capital * 100 if total_capital else 0
        if max_pct > 40:
            findings.append(f"单只股票仓位达{max_pct:.0f}%，过度集中")
            suggestions.append("单只股票仓位不超过总资金20%")

    # Stop loss check
    large_losses = [t for t in trades if t.profit_loss and t.profit_loss < -t.amount * 0.05]
    if large_losses:
        findings.append(f"有{len(large_losses)}笔亏损超5%的交易，无有效止损")
        suggestions.append("每笔交易必须预设止损（建议-5%），条件单自动执行")

    # Overtrading
    from collections import Counter
    trade_dates = Counter(t.trade_time[:10] for t in trades if t.trade_time)
    max_daily = max(trade_dates.values()) if trade_dates else 0
    if max_daily >= 3:
        findings.append(f"单日最多{max_daily}笔交易，过度交易严重")
        suggestions.append("限制单日交易不超过3笔，降低手续费损耗")

    score = max(10, min(95, int(
        100
        - (min(dd_ratio, 30) if total_capital > 0 else 15)
        - (min(max_pct - 20, 20) if stock_amounts else 10)
        - len(large_losses) * 10
    )))

    return AgentResult(
        agent_name="风控审计师",
        agent_role="risk_auditor",
        score=score,
        key_findings=findings[:5],
        suggestions=suggestions[:5],
    )


def synthesize_review(
    trades: List[TradeRecord],
    stats: Dict,
    strategy: AgentResult,
    sentiment: AgentResult,
    risk: AgentResult,
) -> AgentResult:
    """复盘总结师：综合各Agent结果，生成最终报告"""
    all_findings = strategy.key_findings + sentiment.key_findings + risk.key_findings
    all_suggestions = strategy.suggestions + sentiment.suggestions + risk.suggestions

    # Deduplicate and prioritize
    unique_suggestions = list(dict.fromkeys(all_suggestions))[:5]

    overall_score = round(
        strategy.score * 0.35 + sentiment.score * 0.30 + risk.score * 0.35, 1
    )

    # Grade
    if overall_score >= 80:
        grade = "优秀 🌟"
        summary = "整体交易表现良好，继续保持并在细节上精进。"
    elif overall_score >= 60:
        grade = "良好 👍"
        summary = "交易能力有一定基础，重点关注风险控制和情绪管理。"
    elif overall_score >= 40:
        grade = "一般 📈"
        summary = "存在较多需要改进的问题，建议暂停实盘，先完善交易系统。"
    else:
        grade = "需改进 💪"
        summary = "交易体系存在严重缺陷，强烈建议立即暂停交易，系统性重构策略和风控。"

    return AgentResult(
        agent_name="复盘总结师",
        agent_role="review_synthesizer",
        score=overall_score,
        key_findings=all_findings[:5],
        suggestions=unique_suggestions,
        analysis_content=f"""
## 综合复盘总结

**综合评分**: {overall_score}/100 ({grade})

> {summary}

### 各维度评分
| 维度 | Agent | 得分 |
|------|-------|------|
| 策略分析 | {strategy.agent_name} | {strategy.score}/100 |
| 情绪分析 | {sentiment.agent_name} | {sentiment.score}/100 |
| 风控审计 | {risk.agent_name} | {risk.score}/100 |

### 最关键的3个问题
{chr(10).join(f'{i+1}. {f}' for i, f in enumerate(all_findings[:3]))}

### 优先改进行动
{chr(10).join(f'{i+1}. {s}' for i, s in enumerate(unique_suggestions[:3]))}

---
*报告由 TradeMirror AI多智能体复盘系统生成 · {datetime.now().strftime('%Y-%m-%d %H:%M')}*
""",
    )


# ── Helper Functions ───────────────────────────────────────

def _analyze_holdings(trades: List[TradeRecord]) -> Dict:
    """Analyze holding patterns."""
    buy_sell_pairs = []
    current_buy: Optional[TradeRecord] = None

    for t in trades:
        if t.direction == "buy":
            current_buy = t
        elif t.direction == "sell" and current_buy:
            buy_sell_pairs.append((current_buy, t))
            current_buy = None

    if not buy_sell_pairs:
        return {"avg_hold_days": 0}

    hold_days = []
    for buy, sell in buy_sell_pairs:
        try:
            buy_dt = datetime.fromisoformat(buy.trade_time.replace("Z", "+00:00"))
            sell_dt = datetime.fromisoformat(sell.trade_time.replace("Z", "+00:00"))
            hold_days.append((sell_dt - buy_dt).total_seconds() / 86400)
        except (ValueError, AttributeError):
            pass

    return {
        "avg_hold_days": round(sum(hold_days) / len(hold_days), 1) if hold_days else 0,
        "pairs_count": len(buy_sell_pairs),
    }


def _analyze_patterns(trades: List[TradeRecord]) -> Dict:
    """Analyze trading patterns."""
    findings = []
    suggestions = []
    chase_high = False

    # Check if most trades are buys (chasing)
    buy_count = len([t for t in trades if t.direction == "buy"])
    if buy_count > len(trades) * 0.7:
        findings.append("交易偏向买入，可能存在频繁换股问题")
        chase_high = True
        suggestions.append("减少换股频率，专注于3-5只核心标的")

    # Check reason consistency
    reasons = [t.reason for t in trades if t.reason]
    if len(set(reasons)) < len(reasons) * 0.3:
        findings.append("交易理由重复度高，可能存在固化思维")
        suggestions.append("每次交易前用不同角度验证交易逻辑")

    return {
        "findings": findings,
        "suggestions": suggestions,
        "chase_high": chase_high,
    }


# ── Full Pipeline ───────────────────────────────────────────

def run_full_review(trades_data: List[Dict], review_period: str = "") -> Dict:
    """Run the complete multi-agent review pipeline."""
    trades = [TradeRecord.from_dict(t) for t in trades_data]
    stats = calculate_stats(trades)

    strategy = analyze_strategy(trades, stats)
    sentiment = analyze_sentiment(trades, stats)
    risk = analyze_risk(trades, stats)
    synthesis = synthesize_review(trades, stats, strategy, sentiment, risk)

    return {
        "report_id": f"TR-{datetime.now().strftime('%m%d%H%M')}",
        "review_period": review_period,
        "created_at": datetime.now().isoformat(),
        "trade_count": len(trades),
        "total_pnl": stats["total_pnl"],
        "win_rate": stats["win_rate"],
        "overall_score": synthesis.score,
        "stats": stats,
        "agents": [
            {
                "name": a.agent_name,
                "role": a.agent_role,
                "score": a.score,
                "key_findings": a.key_findings,
                "suggestions": a.suggestions,
                "analysis": a.analysis_content,
            }
            for a in [strategy, sentiment, risk, synthesis]
        ],
        "action_items": synthesis.suggestions,
    }


def generate_sample_trades() -> List[Dict]:
    """Generate sample trade data for demonstration."""
    base = datetime(2026, 5, 1, 9, 30)
    return [
        {"stock_code": "600519", "stock_name": "贵州茅台", "direction": "buy",
         "price": 1680, "quantity": 100, "amount": 168000,
         "trade_time": base.isoformat(), "reason": "看好白酒龙头长期价值",
         "emotion_tag": "自信"},
        {"stock_code": "600519", "stock_name": "贵州茅台", "direction": "sell",
         "price": 1710, "quantity": 100, "amount": 171000,
         "trade_time": (base + timedelta(days=3)).isoformat(),
         "reason": "短期获利了结", "emotion_tag": "满意", "profit_loss": 3000},
        {"stock_code": "000858", "stock_name": "五粮液", "direction": "buy",
         "price": 145, "quantity": 1000, "amount": 145000,
         "trade_time": (base + timedelta(days=2)).isoformat(),
         "reason": "白酒板块整体走强", "emotion_tag": "兴奋"},
        {"stock_code": "000858", "stock_name": "五粮液", "direction": "sell",
         "price": 138, "quantity": 1000, "amount": 138000,
         "trade_time": (base + timedelta(days=5)).isoformat(),
         "reason": "跌破支撑位止损", "emotion_tag": "恐慌", "profit_loss": -7000},
        {"stock_code": "300750", "stock_name": "宁德时代", "direction": "buy",
         "price": 210, "quantity": 500, "amount": 105000,
         "trade_time": (base + timedelta(days=6)).isoformat(),
         "reason": "新能源利好传闻", "emotion_tag": "期待"},
        {"stock_code": "300750", "stock_name": "宁德时代", "direction": "sell",
         "price": 225, "quantity": 500, "amount": 112500,
         "trade_time": (base + timedelta(days=10)).isoformat(),
         "reason": "利好兑现", "emotion_tag": "满意", "profit_loss": 7500},
        {"stock_code": "002594", "stock_name": "比亚迪", "direction": "buy",
         "price": 285, "quantity": 300, "amount": 85500,
         "trade_time": (base + timedelta(days=8)).isoformat(),
         "reason": "销量数据超预期", "emotion_tag": "乐观"},
        {"stock_code": "002594", "stock_name": "比亚迪", "direction": "sell",
         "price": 270, "quantity": 300, "amount": 81000,
         "trade_time": (base + timedelta(days=12)).isoformat(),
         "reason": "市场整体回调", "emotion_tag": "焦虑", "profit_loss": -4500},
        {"stock_code": "601318", "stock_name": "中国平安", "direction": "buy",
         "price": 52, "quantity": 2000, "amount": 104000,
         "trade_time": (base + timedelta(days=14)).isoformat(),
         "reason": "保险板块估值修复", "emotion_tag": "期待"},
        {"stock_code": "601318", "stock_name": "中国平安", "direction": "sell",
         "price": 53.5, "quantity": 2000, "amount": 107000,
         "trade_time": (base + timedelta(days=17)).isoformat(),
         "reason": "达到目标价位", "emotion_tag": "满足", "profit_loss": 3000},
    ]


# ── CLI Entry Point ─────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="TradeMirror Review Agent")
    parser.add_argument("--mode", choices=["analyze", "stats", "sample"], default="analyze")
    parser.add_argument("--input", help="Input JSON file with trades")
    parser.add_argument("--output", help="Output JSON file for report")
    parser.add_argument("--period", default="", help="Review period description")
    args = parser.parse_args()

    if args.mode == "sample":
        print(json.dumps(generate_sample_trades(), ensure_ascii=False, indent=2))
        sys.exit(0)

    if args.mode == "stats":
        if not args.input:
            print("Error: --input required for stats mode", file=sys.stderr)
            sys.exit(1)
        with open(args.input) as f:
            trades = json.load(f)
        stats = calculate_stats([TradeRecord.from_dict(t) for t in trades])
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        sys.exit(0)

    # analyze mode
    if args.input:
        with open(args.input) as f:
            trades_data = json.load(f)
    else:
        trades_data = json.loads(sys.stdin.read())

    report = run_full_review(trades_data, args.period)

    if args.output:
        with open(args.output, "w") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"Report saved to {args.output}")
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
