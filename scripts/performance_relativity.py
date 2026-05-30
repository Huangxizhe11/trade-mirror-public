#!/usr/bin/env python3
"""
交易镜 · 相对表现引擎 v2
Performance Relativity Engine v2 — 七维评级，不只看赚亏

7个维度:
  ① vs 大盘      — 超额收益(Alpha)
  ② vs 大师      — 大师表现对比
  ③ vs 镜子人    — 你的 AI 分身模拟
  ④ vs 过去的你  — 时间序列对比
  ⑤ vs 海龟标准  — 纪律/风险/执行（参考海龟交易法则）
  ⑥ vs 交易体系  — 是否遵守你自己定的规则
  ⑦ 心理状态     — 恐惧/贪婪/情绪平衡（参考金钱心理学）

加权综合评分: ⭐S / 🟢A / 🟡B / 🟠C / 🔴D

用法: python performance_relativity.py --today trades.json --profile profile.json
"""

import json, os, sys
from datetime import datetime, timedelta
from typing import Dict, List, Any

sys.path.insert(0, os.path.dirname(__file__))
from config import RELATIVITY_DIR as RESULT_DIR


def calculate_relativity_v2(
    today_trades: List[Dict],
    profile: Dict,
    market_return: float = None,
    master_results: Dict = None,
    shadow_results: Dict = None,
    historical_baseline: Dict = None,
    trading_system: Dict = None,
) -> Dict:
    """七维评级"""
    dims = profile.get("dimensions", {})

    # ── 今日实际表现 ──
    today_pnl = sum(t.get("profit_loss", 0) or 0 for t in today_trades)
    today_volume = sum(t.get("amount", 0) or 0 for t in today_trades)
    today_pnl_pct = round(today_pnl / today_volume * 100, 2) if today_volume > 0 else 0
    trade_count = len(today_trades)

    scores = {}  # {dimension: score 0-100}
    details = {}
    grade_map = {}

    # ── ① vs 大盘 (Alpha) ──
    if market_return is not None:
        alpha = today_pnl_pct - market_return
        # 超额收益映射到0-100
        if alpha >= 3:       scores["alpha"] = 95
        elif alpha >= 1:     scores["alpha"] = 75
        elif alpha >= 0:     scores["alpha"] = 60
        elif alpha >= -1:    scores["alpha"] = 40
        elif alpha >= -3:    scores["alpha"] = 25
        else:                scores["alpha"] = 10
        details["alpha"] = f"超额{alpha:+.1f}%(你{today_pnl_pct:+.1f}% vs 大盘{market_return:+.1f}%)"
    else:
        scores["alpha"] = 50
        details["alpha"] = "无大盘数据"

    # ── ② vs 大师 ──
    if master_results and master_results.get("masters"):
        top5 = master_results["masters"][:5]
        master_avg = sum(m.get("return_pct", 0) for m in top5) / len(top5)
        diff = today_pnl_pct - master_avg
        if diff >= 2:        scores["master"] = 90
        elif diff >= 0.5:    scores["master"] = 70
        elif diff >= -0.5:   scores["master"] = 50
        elif diff >= -2:     scores["master"] = 30
        else:                scores["master"] = 15
        details["master"] = f"vs Top5大师均{master_avg:+.1f}%({top5[0]['name']} {top5[0]['return_pct']:+.1f}%)"
    else:
        scores["master"] = 50
        details["master"] = "暂无大师数据"

    # ── ③ vs 镜子人 ──
    if shadow_results and shadow_results.get("simulated_pnl_pct") is not None:
        shadow_pnl = shadow_results["simulated_pnl_pct"]
        diff = today_pnl_pct - shadow_pnl
        if diff >= 1:        scores["shadow"] = 85
        elif diff >= 0:      scores["shadow"] = 60
        elif diff >= -1:     scores["shadow"] = 40
        else:                scores["shadow"] = 20
        details["shadow"] = f"{'超越' if diff>=0 else '落后'}镜子人{abs(diff):.1f}%"
    else:
        scores["shadow"] = 50
        details["shadow"] = "镜子人未生成"

    # ── ④ vs 过去的你 ──
    if historical_baseline:
        past_pnl = historical_baseline.get("avg_monthly_pnl_pct", 0)
        diff = today_pnl_pct - past_pnl
        if diff >= 1:        scores["history"] = 80
        elif diff >= 0:      scores["history"] = 60
        elif diff >= -1:     scores["history"] = 40
        else:                scores["history"] = 20
        details["history"] = f"vs 月均{past_pnl:+.1f}%"
    else:
        scores["history"] = 50
        details["history"] = "暂无历史数据"

    # ── ⑤ vs 海龟标准 ──
    def _s(key, default=50):
        d = dims.get(key, default)
        return d.get("score", default) if isinstance(d, dict) else (d if isinstance(d, (int, float)) else default)

    sl = _s("stop_loss")
    pos = _s("concentration")
    kxhy = _s("consistency_gap")
    # 海龟标准: 止损>70, 仓位>60, 知行>75
    turtle_score = min(100, int(
        sl * 0.35 +           # 止损纪律最重要
        pos * 0.30 +          # 仓位管理
        kxhy * 0.35           # 知行合一
    ))
    scores["turtle"] = turtle_score

    turtle_items = []
    if sl < 70: turtle_items.append(f"止损{sl}/100(海龟要求>70)")
    if pos < 60: turtle_items.append(f"仓位{pos}/100(海龟要求>60)")
    if kxhy < 75: turtle_items.append(f"知行{kxhy}/100(海龟要求>75)")
    if turtle_items:
        details["turtle"] = "; ".join(turtle_items[:2])
    else:
        details["turtle"] = "海龟级纪律！"

    # ── ⑥ vs 交易体系 ──
    if trading_system and trading_system.get("rules"):
        rules = trading_system["rules"]
        violations = 0
        violation_details = []
        for t in today_trades:
            if "不追涨停" in str(rules) and t.get("direction") == "buy":
                if today_pnl_pct > 5:  # 简化: 单日涨超5%算追高
                    violations += 1
                    violation_details.append("追涨停板")
            if "止损" in str(rules) and t.get("profit_loss", 0) and t.get("profit_loss", 0) < -5000:
                violations += 1
                violation_details.append("未止损")

        if violations == 0:
            scores["system"] = 95
            details["system"] = "完全遵守交易体系"
        elif violations <= 1:
            scores["system"] = 65
            details["system"] = f"1次违规({violation_details[0]})"
        else:
            scores["system"] = 30
            details["system"] = f"{violations}次违规({'; '.join(violation_details[:2])})"
    else:
        scores["system"] = 60
        details["system"] = "未设定交易体系(建议设定)"

    # ── ⑦ 心理状态 ──
    emo = _s("emotion_fragility")
    loss_beh = _s("loss_behavior")
    profit_beh = _s("profit_behavior")
    psycho = int(100 - emo * 0.4 - ((loss_beh + profit_beh) / 2) * 0.3 + 50)
    psycho = max(10, min(100, psycho))
    scores["psycho"] = psycho
    if psycho >= 75: details["psycho"] = "冷静理性"
    elif psycho >= 50: details["psycho"] = "中性"
    elif psycho >= 30: details["psycho"] = "恐惧驱动"
    else: details["psycho"] = "极度情绪化"

    # ── 加权综合评分 ──
    weights = {
        "alpha": 0.15,     # 超额收益
        "master": 0.10,    # 大师对比
        "shadow": 0.15,    # 镜子人（权重高——跟自己比最重要）
        "history": 0.10,   # 历史对比
        "turtle": 0.20,    # 海龟标准（权重最高——纪律最重要）
        "system": 0.15,    # 交易体系
        "psycho": 0.15,    # 心理状态
    }
    total = sum(scores[k] * weights[k] for k in weights)

    # 综合评级
    if total >= 85:   grade, emoji, label = "S", "⭐", "大师级"
    elif total >= 70: grade, emoji, label = "A", "🟢", "优秀"
    elif total >= 55: grade, emoji, label = "B", "🟡", "良好"
    elif total >= 40: grade, emoji, label = "C", "🟠", "待改进"
    else:             grade, emoji, label = "D", "🔴", "需反思"

    result = {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "your_today": {
            "pnl": today_pnl, "pnl_pct": today_pnl_pct, "trades": trade_count,
        },
        "scores": {k: round(v) for k, v in scores.items()},
        "details": details,
        "total_score": round(total),
        "grade": grade,
        "grade_label": f"{emoji} {label}",
    }

    out = os.path.join(RESULT_DIR, f"relativity_{datetime.now().strftime('%Y%m%d')}.json")
    with open(out, "w") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    result["saved_to"] = out
    return result


def generate_push(result: Dict) -> str:
    g = result["grade_label"]
    s = result["scores"]
    d = result["details"]
    y = result["your_today"]
    pnl_s = f"+{y['pnl']}" if y['pnl'] >= 0 else str(y['pnl'])

    return (
        f"{g} · 今日交易者评分: {result['total_score']}/100\n"
        f"盈亏: {pnl_s} ({y['pnl_pct']:+.1f}%) | {y['trades']}笔\n"
        f"\n"
        f"📊 超额收益: {s['alpha']}分 — {d['alpha']}\n"
        f"⚔️ 大师对比: {s['master']}分 — {d['master']}\n"
        f"🪞 镜子人:   {s['shadow']}分 — {d['shadow']}\n"
        f"📈 历史对比: {s['history']}分 — {d['history']}\n"
        f"🐢 海龟标准: {s['turtle']}分 — {d['turtle']}\n"
        f"📋 交易体系: {s['system']}分 — {d['system']}\n"
        f"🧠 心理状态: {s['psycho']}分 — {d['psycho']}\n"
        f"\n"
        f"加权: 超收×15% 大师×10% 镜人×15% 历史×10% 海龟×20% 体系×15% 心理×15%"
    )


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="七维交易者评级 v2")
    p.add_argument("--today", required=True)
    p.add_argument("--profile")
    p.add_argument("--market-pct", type=float)
    p.add_argument("--masters")
    p.add_argument("--shadow")
    p.add_argument("--historical")
    p.add_argument("--system")
    args = p.parse_args()

    with open(args.today) as f:
        data = json.load(f)
    trades = data if isinstance(data, list) else data.get("trades", [])

    profile = {}
    if args.profile and os.path.exists(args.profile):
        with open(args.profile) as f: profile = json.load(f)

    master_results = None
    if args.masters and os.path.exists(args.masters):
        with open(args.masters) as f: master_results = json.load(f)

    shadow_results = None
    if args.shadow and os.path.exists(args.shadow):
        with open(args.shadow) as f: shadow_results = json.load(f)

    historical = None
    if args.historical and os.path.exists(args.historical):
        with open(args.historical) as f: historical = json.load(f)

    trading_system = None
    if args.system and os.path.exists(args.system):
        with open(args.system) as f: trading_system = json.load(f)

    result = calculate_relativity_v2(
        trades, profile, args.market_pct,
        master_results, shadow_results, historical, trading_system
    )
    print(generate_push(result))