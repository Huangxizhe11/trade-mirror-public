#!/usr/bin/env python3
"""
交易镜 · 回撤行为分析器 + 停手信号引擎 (v2)
Drawdown Behavior Analyzer & Stop Signal Generator

回撤分析不是告诉你"最大回撤8.3%"，而是告诉你：
"当回撤超过5%，你下一笔仓位暴涨2.3x——这是你的恐慌阈值"

Usage:
    python drawdown_analyzer.py --profile data/user_profile.json --output data/drawdown.json
"""

import json
import sys
import os
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple

# ── 回撤行为模式库 ────────────────────────────────────────────

DRAWDOWN_PATTERNS = {
    "panic_sell": {
        "name": "恐慌割肉型",
        "icon": "😱",
        "pattern": "回撤→恐慌→割肉→底部割肉",
        "description": "每次回撤都恐慌卖出，经常卖在最低点。",
        "advice": "设定机械止损线(如-5%)，不凭情绪操作。到了就割，没到就别动。",
    },
    "dead_hold": {
        "name": "死扛不割型",
        "icon": "🧟",
        "pattern": "回撤→加仓→深套→死扛",
        "description": "越跌越加仓，从不认输。单票亏损可能达到30-50%。",
        "advice": "补仓不是摊低成本，是追加错误。设硬止损线，亏损超10%不加仓。",
    },
    "revenge_trade": {
        "name": "报复性交易型",
        "icon": "🤬",
        "pattern": "亏损→愤怒→加倍交易→更大亏损",
        "description": "亏钱后情绪失控，频繁操作试图'赚回来'，结果越亏越多。",
        "advice": "连续亏损2笔后强制休息24小时。亏损后仓位降低到正常的50%。",
    },
    "cool_rational": {
        "name": "冷静理性型",
        "icon": "🧊",
        "pattern": "回撤→评估→按计划操作",
        "description": "回撤时保持冷静，按既定策略操作。",
        "advice": "保持现状。你的回撤应对能力优于大多数散户。",
    },
}

# ── 恐慌阈值等级 ──────────────────────────────────────────────

PANIC_THRESHOLDS = {
    "level_1": {"threshold_pct": 3, "name": "轻度不安", "description": "开始关注但不影响操作"},
    "level_2": {"threshold_pct": 5, "name": "中度焦虑", "description": "开始频繁看盘，操作犹豫"},
    "level_3": {"threshold_pct": 8, "name": "高度恐慌", "description": "情绪驱动决策，容易犯错"},
    "level_4": {"threshold_pct": 12, "name": "崩溃边缘", "description": "割肉或死扛，失去理性判断"},
}

# ── 仓位波动模式 ──────────────────────────────────────────────

POSITION_PATTERNS = {
    "winner_boost": "连续盈利后仓位自动加{:.1f}x——赢钱后膨胀",
    "loser_boost": "连续亏损后仓位也加{:.1f}x——输钱后想翻本",
    "stable": "仓位保持稳定，不受盈亏影响——纪律良好",
    "shrinking": "连续亏损后仓位降低——风险意识好",
}


# ═══════════════════════════════════════════════════════════════

def analyze_drawdown(profile: Dict, trades: Optional[List[Dict]] = None) -> Dict:
    """
    核心：回撤行为分析

    从24维画像中提取回撤相关信号，生成行为诊断。
    """
    dims = profile.get("dimensions", {})
    archetype = profile.get("archetype", {}).get("type", "")

    # ── 1. 恐慌阈值推断 ──
    panic_threshold = _infer_panic_threshold(dims)

    # ── 2. 回撤后行为模式 ──
    pattern = _detect_drawdown_pattern(dims)

    # ── 3. 仓位波动分析 ──
    position_analysis = _analyze_position_swing(dims, trades)

    # ── 4. 自然语言总结 ──
    summary = _generate_drawdown_summary(dims, pattern, panic_threshold, position_analysis, archetype)

    return {
        "analyzed_at": datetime.now().isoformat(),
        "user_archetype": archetype,
        "panic_threshold": panic_threshold,
        "drawdown_pattern": pattern,
        "position_analysis": position_analysis,
        "summary": summary,
        "advice": _generate_advice(pattern, panic_threshold, position_analysis),
        "warnings": _generate_warnings(dims),
    }


def _infer_panic_threshold(dims) -> Dict:
    """从画像推断用户的恐慌阈值"""
    dd_tol = dims.get("drawdown_tolerance", {}).get("score", 50)
    emo_frag = dims.get("emotion_fragility", {}).get("score", 50)
    sl = dims.get("stop_loss", {}).get("score", 50)

    # 恐慌阈值 = f(回撤容忍度, 情绪脆弱度, 止损纪律)
    # 回撤容忍度越低、情绪越脆弱、止损越差 → 恐慌阈值越低
    raw = dd_tol * 0.4 + emo_frag * 0.3 + sl * 0.3

    if raw < 30:
        threshold_pct = 3
        level = PANIC_THRESHOLDS["level_1"]
    elif raw < 50:
        threshold_pct = 5
        level = PANIC_THRESHOLDS["level_2"]
    elif raw < 70:
        threshold_pct = 8
        level = PANIC_THRESHOLDS["level_3"]
    else:
        threshold_pct = 12
        level = PANIC_THRESHOLDS["level_4"]

    return {
        "score": round(raw, 1),
        "threshold_pct": threshold_pct,
        "level_name": level["name"],
        "level_description": level["description"],
        "detail": f"当回撤超过{threshold_pct}%时，你可能进入{level['name']}状态",
    }


def _detect_drawdown_pattern(dims) -> Dict:
    dd_tol = dims.get("drawdown_tolerance", {}).get("score", 50)
    sl = dims.get("stop_loss", {}).get("score", 50)
    emo = dims.get("emotion_drive", {}).get("score", 50)
    chase = dims.get("chase_high", {}).get("score", 50)

    # 恐慌割肉型：回撤容忍度低 + 止损纪律差
    if dd_tol < 35 and sl < 40:
        return {"key": "panic_sell", **DRAWDOWN_PATTERNS["panic_sell"]}
    # 死扛型：回撤容忍度极高 + 止损纪律差
    if dd_tol > 65 and sl < 35:
        return {"key": "dead_hold", **DRAWDOWN_PATTERNS["dead_hold"]}
    # 报复交易型：情绪驱动高 + 追逐倾向高
    if emo < 35 and chase < 35:
        return {"key": "revenge_trade", **DRAWDOWN_PATTERNS["revenge_trade"]}
    # 冷静型
    if dd_tol > 50 and sl > 55:
        return {"key": "cool_rational", **DRAWDOWN_PATTERNS["cool_rational"]}
    # 混合型
    return {"key": "mixed", "name": "混合型", "icon": "🤔",
            "pattern": "回撤行为不固定",
            "description": "不同股票回撤行为不同，缺乏一致性。",
            "advice": "建立统一的风控规则，每只股票都用同样的止损逻辑。"}


def _analyze_position_swing(dims, trades=None) -> Dict:
    """仓位波动分析"""
    emo = dims.get("emotion_drive", {}).get("score", 50)
    conc = dims.get("concentration", {}).get("score", 50)
    chase = dims.get("chase_high", {}).get("score", 50)

    # 赢钱后加仓倾向
    if chase < 35:
        winner_boost = 1.8
        loser_boost = 1.6
        pattern = "winner_boost"
        pattern_desc = POSITION_PATTERNS["winner_boost"].format(winner_boost)
    elif emo < 35:
        winner_boost = 1.0
        loser_boost = 2.0
        pattern = "loser_boost"
        pattern_desc = POSITION_PATTERNS["loser_boost"].format(loser_boost)
    elif conc < 40:
        winner_boost = 0.8
        loser_boost = 0.7
        pattern = "shrinking"
        pattern_desc = POSITION_PATTERNS["shrinking"]
    else:
        winner_boost = 1.0
        loser_boost = 1.0
        pattern = "stable"
        pattern_desc = POSITION_PATTERNS["stable"]

    return {
        "after_win_position_multiplier": winner_boost,
        "after_loss_position_multiplier": loser_boost,
        "pattern": pattern,
        "description": pattern_desc,
        "risk_warning": (f"⚠️ 连续盈利后仓位自动加{winner_boost}x，连续亏损后也加{loser_boost}x"
                        if winner_boost > 1.3 or loser_boost > 1.3
                        else "✅ 仓位管理稳定，不受盈亏情绪影响"),
    }


def _generate_drawdown_summary(dims, pattern, panic_threshold, position, archetype):
    lines = [
        f"## 📉 你的回撤行为画像",
        f"",
        f"**恐慌阈值**: 当回撤超过 **{panic_threshold['threshold_pct']}%** 时，"
        f"你进入 _{panic_threshold['level_name']}_ 状态。",
        f"",
        f"**回撤模式**: {pattern['icon']} **{pattern['name']}**",
        f"- 行为特征: {pattern['pattern']}",
        f"- {pattern['description']}",
        f"",
        f"**仓位波动**: {position['description']}",
        f"",
        f"**风格关联**: 作为'{archetype}'，你的回撤模式与你的交易人格高度一致。",
    ]
    return "\n".join(lines)


def _generate_advice(pattern, panic_threshold, position):
    advices = [pattern.get("advice", "建立止损纪律")]
    advices.append(f"当回撤接近你的恐慌阈值({panic_threshold['threshold_pct']}%)时，"
                   f"强制自己冷静24小时再做决定。")
    if position.get("risk_warning", "").startswith("⚠️"):
        advices.append(position["risk_warning"])
    return advices


def _generate_warnings(dims):
    warnings = []
    sl = dims.get("stop_loss", {}).get("score", 50)
    dd = dims.get("drawdown_tolerance", {}).get("score", 50)
    emo = dims.get("emotion_drive", {}).get("score", 50)

    if sl < 35:
        warnings.append({
            "level": "red",
            "message": f"止损纪律极差({sl}分)。回撤时你最容易犯错。建议设置硬性5%止损线。"
        })
    if dd < 35:
        warnings.append({
            "level": "red",
            "message": f"回撤容忍度极低({dd}分)。你容易在底部恐慌割肉。每次回撤都是一次'底部卖出测试'。"
        })
    if emo < 35:
        warnings.append({
            "level": "yellow",
            "message": f"情绪驱动强({emo}分)。亏损后情绪容易失控，建议连续亏损2笔后强制休息。"
        })
    return warnings


# ── CLI ──────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="回撤行为分析器")
    p.add_argument("--profile", required=True, help="profile.json")
    p.add_argument("--trades", help="trades.json (可选)")
    p.add_argument("--output", help="输出JSON")
    args = p.parse_args()

    with open(args.profile) as f:
        profile = json.load(f)
    trades = None
    if args.trades and os.path.exists(args.trades):
        with open(args.trades) as f:
            trades = json.load(f)

    result = analyze_drawdown(profile, trades)

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"✅ 回撤分析已保存: {args.output}")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
