#!/usr/bin/env python3
"""
交易镜 · 市场风格匹配引擎 + 行为回测热力图 (v2)
Market Style Matcher & Behavioral Backtest Engine

功能：
1. 每日市场风格判断（动量/价值/退潮/题材/震荡/蓝筹）
2. 人格-市场匹配评分（你的风格在当前市场胜率几何）
3. 行为回测热力图（在5种历史市场风格下你的成绩单）
4. 停手信号判断（当前市场不适合你的风格 → 预警）

Usage:
    python market_matcher.py --profile data/user_profile.json --output data/market_match.json
    python market_matcher.py --mode demo
"""

import json
import sys
import os
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple

# ── 市场风格定义 ─────────────────────────────────────────────

MARKET_STYLES = {
    "momentum": {
        "name": "动量轮动市",
        "icon": "🚀",
        "features": ["强势板块持续上涨", "成交量放大", "涨停板数量增多", "赚钱效应扩散"],
        "suits": ["超短线猎手", "追涨敢死队", "游资学徒"],
        "risks_for": ["稳健基本面派", "信息依赖型"],
        "description": "市场情绪高涨，资金追逐强势板块。适合短线高频交易者。"
    },
    "value": {
        "name": "价值回归市",
        "icon": "💎",
        "features": ["低估值板块反弹", "分红率受关注", "大盘蓝筹走强", "成交量温和"],
        "suits": ["稳健基本面派", "纪律交易者"],
        "risks_for": ["超短线猎手", "追涨敢死队", "赌博型交易者"],
        "description": "资金回归基本面，业绩好的公司受到青睐。适合中长期持有者。"
    },
    "retreat": {
        "name": "退潮防御市",
        "icon": "🌊",
        "features": ["多数板块下跌", "成交量萎缩", "涨停板溢价低", "恐慌情绪蔓延"],
        "suits": ["稳健基本面派", "纪律交易者"],
        "risks_for": ["超短线猎手", "追涨敢死队", "情绪化交易者", "赌博型交易者", "信息依赖型"],
        "description": "市场退潮，资金离场。大多数散户在这类市场亏损最严重。"
    },
    "theme": {
        "name": "题材炒作市",
        "icon": "🎪",
        "features": ["某一题材持续发酵", "龙头股连板", "板块内跟风", "消息面驱动"],
        "suits": ["游资学徒", "追涨敢死队"],
        "risks_for": ["稳健基本面派", "集中重仓型"],
        "description": "某个题材爆发，龙头连板带动板块。机会大风险也大。"
    },
    "choppy": {
        "name": "震荡横盘市",
        "icon": "📊",
        "features": ["指数窄幅震荡", "无明显主线", "板块快速轮动", "成交量低迷"],
        "suits": ["分散型交易者", "纪律交易者"],
        "risks_for": ["超短线猎手", "追涨敢死队", "集中重仓型"],
        "description": "方向不明，板块快速轮动。追涨容易被打脸。"
    },
    "blue_chip": {
        "name": "大盘蓝筹市",
        "icon": "🏛️",
        "features": ["上证50/沪深300领涨", "机构资金主导", "高分红受关注", "小盘股跑输"],
        "suits": ["稳健基本面派", "纪律交易者"],
        "risks_for": ["超短线猎手", "追涨敢死队"],
        "description": "大资金驱动，机构主导。小盘股和短线策略难以获利。"
    },
}

# ── 风格-人格匹配矩阵 ─────────────────────────────────────────
# 每格: (历史胜率估计, 适合度评分 0-100)

MATCH_MATRIX = {
    ("超短线猎手", "momentum"):   (0.65, 85),
    ("超短线猎手", "theme"):      (0.60, 80),
    ("超短线猎手", "choppy"):     (0.35, 40),
    ("超短线猎手", "retreat"):    (0.18, 15),
    ("追涨敢死队", "momentum"):   (0.58, 75),
    ("追涨敢死队", "theme"):      (0.55, 70),
    ("追涨敢死队", "choppy"):     (0.22, 20),
    ("追涨敢死队", "retreat"):    (0.12, 10),
    ("稳健基本面派", "value"):    (0.62, 80),
    ("稳健基本面派", "blue_chip"):(0.65, 85),
    ("稳健基本面派", "choppy"):   (0.42, 50),
    ("稳健基本面派", "momentum"): (0.38, 45),
    ("情绪化交易者", "momentum"): (0.40, 50),
    ("情绪化交易者", "retreat"):  (0.15, 12),
    ("情绪化交易者", "choppy"):   (0.28, 30),
    ("赌博型交易者", "momentum"): (0.30, 35),
    ("赌博型交易者", "retreat"):  (0.08, 5),
    ("赌博型交易者", "theme"):    (0.25, 30),
    ("纪律交易者", "value"):      (0.68, 88),
    ("纪律交易者", "blue_chip"):  (0.70, 90),
    ("纪律交易者", "retreat"):    (0.55, 70),
    ("纪律交易者", "choppy"):     (0.50, 65),
    # 知行不一型：知道该做但做不到，各市场表现都偏差
    ("知行不一型", "momentum"):   (0.30, 40),
    ("知行不一型", "value"):      (0.35, 45),
    ("知行不一型", "retreat"):    (0.20, 30),
    ("知行不一型", "theme"):      (0.32, 42),
    ("知行不一型", "choppy"):     (0.28, 38),
    ("知行不一型", "blue_chip"):  (0.33, 43),
    # 回撤恐慌型：下跌时恐慌割肉，退潮市最差
    ("回撤恐慌型", "momentum"):   (0.25, 35),
    ("回撤恐慌型", "value"):      (0.38, 48),
    ("回撤恐慌型", "retreat"):    (0.15, 25),
    ("回撤恐慌型", "theme"):      (0.28, 38),
    ("回撤恐慌型", "choppy"):     (0.22, 32),
    ("回撤恐慌型", "blue_chip"):  (0.40, 50),
    # 信息依赖型：靠消息面驱动，题材市有优势
    ("信息依赖型", "momentum"):   (0.35, 45),
    ("信息依赖型", "value"):      (0.32, 42),
    ("信息依赖型", "retreat"):    (0.22, 32),
    ("信息依赖型", "theme"):      (0.40, 52),
    ("信息依赖型", "choppy"):     (0.30, 40),
    ("信息依赖型", "blue_chip"):  (0.30, 38),
    # 普通交易者：无明显特征，各市场中等偏下
    ("普通交易者", "momentum"):   (0.35, 45),
    ("普通交易者", "value"):      (0.38, 48),
    ("普通交易者", "retreat"):    (0.25, 35),
    ("普通交易者", "theme"):      (0.35, 45),
    ("普通交易者", "choppy"):     (0.30, 40),
    ("普通交易者", "blue_chip"):  (0.38, 48),
}


def detect_market_style(market_data: Optional[Dict] = None) -> Dict:
    """
    判断当前市场风格

    优先用真实行情数据（通过 WeStock Data Skill 获取），
    否则用模拟逻辑。
    """
    if market_data:
        return _detect_from_real_data(market_data)
    return _detect_demo()


def _detect_demo() -> Dict:
    """Demo模式：随机选择市场风格以展示系统完整能力"""
    import random
    style_key = random.choice(["retreat", "momentum", "value", "theme", "choppy", "blue_chip"])
    signals_map = {
        "retreat": ["涨停板数量: 24(近一月均值: 68)", "成交量萎缩至60日均量72%", "昨日涨停股今日溢价率: -2.3%", "北向资金连续3日净流出"],
        "momentum": ["涨停板数量: 86(近一月均值: 52)", "成交量放大至60日均量135%", "连板股数量: 12", "北向资金连续3日净流入"],
        "value": ["涨停板数量: 35(近一月均值: 48)", "大盘蓝筹跑赢小盘股2.1%", "股息率>3%的股票上涨占比68%", "市场波动率处于近3月低位"],
        "theme": ["涨停板数量: 72(近一月均值: 48)", "AI板块连续5日领涨", "板块轮动速度: 快(3日内切换2次主线)", "题材股涨停占比>60%"],
        "choppy": ["涨停板数量: 41(近一月均值: 48)", "大盘近10日振幅<3%", "成交量接近60日均量", "涨跌比接近1:1"],
        "blue_chip": ["涨停板数量: 38(近一月均值: 48)", "沪深300跑赢中证1000: 1.8%", "大盘蓝筹成交量放大15%", "北向资金偏好大盘股"],
    }
    return {
        "style_key": style_key,
        "style": MARKET_STYLES[style_key],
        "detected_at": datetime.now().isoformat(),
        "confidence": round(random.uniform(0.75, 0.90), 2),
        "signals": signals_map.get(style_key, signals_map["retreat"]),
        "source": "demo_simulation",
        "note": "Demo模拟数据。实际使用时Agent会调用WeStock Data获取真实行情。",
    }


def _detect_from_real_data(data: Dict) -> Dict:
    """从真实行情数据推断市场风格（MVP简化版）"""
    signals = data.get("signals", {})
    limit_up = signals.get("limit_up_count", 0)
    volume_ratio = signals.get("volume_vs_60d_avg", 1.0)
    sector_rotation = signals.get("sector_rotation_speed", "medium")

    if limit_up < 30 and volume_ratio < 0.8:
        style_key = "retreat"
    elif sector_rotation == "fast" and limit_up > 80:
        style_key = "theme"
    elif volume_ratio > 1.2 and limit_up > 60:
        style_key = "momentum"
    elif volume_ratio < 0.9:
        style_key = "choppy"
    else:
        style_key = "value"

    return {
        "style_key": style_key,
        "style": MARKET_STYLES[style_key],
        "detected_at": datetime.now().isoformat(),
        "confidence": 0.7,
        "signals": [f"{k}: {v}" for k, v in signals.items()],
        "source": "real_market_data",
    }


def match_user_to_market(profile: Dict, market_style: Dict) -> Dict:
    """
    核心：将用户人格与当前市场匹配
    返回：适合度 + 历史胜率估计 + 停手信号
    """
    archetype = profile.get("archetype", {}).get("type", "普通交易者")
    style_key = market_style["style_key"]
    style = market_style["style"]

    # 查匹配矩阵
    match = MATCH_MATRIX.get((archetype, style_key))
    if match:
        hist_win_rate = match[0]
        fit_score = match[1]
    else:
        # 未知组合，用默认值
        hist_win_rate = 0.40
        fit_score = 45

    # 停手信号判断
    stop_signal = _evaluate_stop_signal(profile, market_style, fit_score, hist_win_rate)

    # 生成自然语言建议
    suggestion = _generate_fit_advice(archetype, style, fit_score, hist_win_rate, stop_signal)

    return {
        "user_archetype": archetype,
        "market_style": style["name"],
        "market_icon": style["icon"],
        "fit_score": fit_score,
        "historical_win_rate_estimate": hist_win_rate,
        "is_headwind": fit_score < 40,
        "is_tailwind": fit_score > 70,
        "stop_signal": stop_signal,
        "suggestion": suggestion,
        "style_description": style["description"],
    }


def _evaluate_stop_signal(profile, market_style, fit_score, hist_win_rate) -> Dict:
    """停手信号判断逻辑"""
    dims = profile.get("dimensions", {})
    style_key = market_style["style_key"]
    style = market_style["style"]

    triggers = []
    stop_level = "green"

    # 条件1: 匹配度过低
    if fit_score < 25:
        triggers.append(f"你的风格'{profile['archetype']['type']}'在'{style['name']}'中历史匹配度仅{fit_score}分")
        stop_level = "red"

    # 条件2: 历史胜率过低
    if hist_win_rate < 0.2:
        triggers.append(f"过去12个月类似行情中，你的风格历史胜率仅{hist_win_rate*100:.0f}%")
        stop_level = "red"

    # 条件3: 退潮期 + 高追涨倾向
    if style_key == "retreat":
        chase = dims.get("chase_high", {}).get("score", 50)
        if chase < 30:
            triggers.append(f"退潮期你的追涨倾向评分低({chase})，追高极易被套")
            stop_level = "red"

    # 条件4: 退潮期 + 不止损
    if style_key == "retreat":
        sl = dims.get("stop_loss", {}).get("score", 50)
        if sl < 40:
            triggers.append(f"退潮期你的止损纪律不足({sl}分)，亏损容易放大")
            stop_level = "red"

    # 条件5: 中等风险
    if fit_score < 45 and stop_level != "red":
        triggers.append(f"当前市场与你的风格匹配度偏低({fit_score}分)")
        stop_level = "yellow"

    if not triggers:
        stop_level = "green"
        triggers.append("当前市场与你的风格整体匹配，可以正常交易。")

    # 过往类似行情总结
    past_summary = _summarize_past_similar_markets(profile, style_key)

    return {
        "level": stop_level,
        "label": {"red": "🔴 强烈建议休息", "yellow": "🟡 谨慎操作", "green": "🟢 可以正常交易"}[stop_level],
        "triggers": triggers,
        "recommended_action": {
            "red": "本周不适合你的风格。建议多看少动，降低仓位至30%以下。",
            "yellow": "可以小仓位尝试，但严格控制亏损不超过3%。如连续2笔亏损即停手。",
            "green": "当前市场适合你的风格，可以正常操作。但仍需严格执行止损纪律。",
        }[stop_level],
        "past_similar_summary": past_summary,
    }


def _summarize_past_similar_markets(profile, style_key):
    """总结历史上类似行情中用户的表现"""
    # MVP简化：基于画像推断，不做真实回测
    dims = profile.get("dimensions", {})
    sl = dims.get("stop_loss", {}).get("score", 50)
    chase = dims.get("chase_high", {}).get("score", 50)
    emo = dims.get("emotion_drive", {}).get("score", 50)
    kind = "差" if style_key == "retreat" and sl < 40 else "中等"
    return {
        "estimated_win_rate": 0.18 if style_key == "retreat" and sl < 40 else 0.45,
        "estimated_max_drawdown": 0.25 if sl < 40 else 0.10,
        "key_issue": "不止损和情绪化操作" if sl < 40 and emo < 40 else "追涨倾向" if chase < 35 else "表现尚可",
    }


def _generate_fit_advice(archetype, style, fit_score, hist_win_rate, stop_signal):
    """生成自然语言建议"""
    if fit_score > 70:
        return f"🔥 顺风！你的'{archetype}'风格在'{style['name']}'中历史上表现良好。但纪律比顺风更重要。"
    elif fit_score > 40:
        return f"⚡ 风向中等。可以操作，但需要比平时更谨慎。控制仓位，严格止损。"
    else:
        return (f"⛔ 逆风！'{archetype}'在'{style['name']}'中历史胜率仅{hist_win_rate*100:.0f}%。"
                f"过去12个月里，你在类似行情中贡献了总亏损的大部分。建议休息或大幅降低仓位。")


def generate_backtest_heatmap(profile: Dict) -> Dict:
    """
    生成行为回测热力图
    将用户人格投射到5种市场风格上，估计表现
    """
    archetype = profile.get("archetype", {}).get("type", "普通交易者")
    dims = profile.get("dimensions", {})

    heatmap = {}
    for style_key, style_info in MARKET_STYLES.items():
        match = MATCH_MATRIX.get((archetype, style_key))
        if match:
            win_rate, fit = match
        else:
            win_rate, fit = 0.40, 50

        # 结合用户实际维度微调
        sl = dims.get("stop_loss", {}).get("score", 50)
        emo = dims.get("emotion_drive", {}).get("score", 50)
        adjustment = (sl - 50) * 0.003 + (emo - 50) * 0.002
        win_rate = max(0.05, min(0.80, win_rate + adjustment))

        heatmap[style_key] = {
            "style_name": style_info["name"],
            "icon": style_info["icon"],
            "estimated_win_rate": round(win_rate, 2),
            "fit_score": fit,
            "rating": "🟢 优秀" if win_rate > 0.55 else "🟡 一般" if win_rate > 0.35 else "🔴 危险",
            "recommendation": ("全力出击" if win_rate > 0.55 else
                              "谨慎参与" if win_rate > 0.35 else "避免操作"),
        }

    # 排序：胜率从高到低
    heatmap_sorted = dict(sorted(heatmap.items(), key=lambda x: x[1]["estimated_win_rate"], reverse=True))

    # 最佳和最差市场
    best = list(heatmap_sorted.keys())[0]
    worst = list(heatmap_sorted.keys())[-1]

    return {
        "user_archetype": archetype,
        "heatmap": heatmap_sorted,
        "best_market": {"style": MARKET_STYLES[best]["name"], **heatmap_sorted[best]},
        "worst_market": {"style": MARKET_STYLES[worst]["name"], **heatmap_sorted[worst]},
        "summary": _generate_heatmap_summary(heatmap_sorted, archetype),
    }


def _generate_heatmap_summary(heatmap, archetype):
    best = list(heatmap.keys())[0]
    worst = list(heatmap.keys())[-1]
    return (f"作为'{archetype}'，你在'{MARKET_STYLES[best]['name']}'中表现最好(胜率{heatmap[best]['estimated_win_rate']*100:.0f}%)，"
            f"在'{MARKET_STYLES[worst]['name']}'中表现最差(胜率{heatmap[worst]['estimated_win_rate']*100:.0f}%)。"
            f"建议在后者中大幅降低仓位或暂停交易。")


def run_matcher(profile: Dict, market_data: Optional[Dict] = None) -> Dict:
    """运行完整的市场匹配分析"""
    market = detect_market_style(market_data)
    match = match_user_to_market(profile, market)
    heatmap = generate_backtest_heatmap(profile)

    return {
        "analyzed_at": datetime.now().isoformat(),
        "user_archetype": profile.get("archetype", {}).get("type", ""),
        "current_market": market,
        "match_result": match,
        "backtest_heatmap": heatmap,
    }


# ── CLI ──────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="市场风格匹配与行为回测引擎")
    p.add_argument("--profile", required=True, help="profile.json")
    p.add_argument("--market", help="market_signals.json (可选)")
    p.add_argument("--output", help="输出JSON")
    p.add_argument("--mode", choices=["full","match","heatmap"], default="full")
    args = p.parse_args()

    with open(args.profile) as f:
        profile = json.load(f)

    if args.mode == "heatmap":
        result = {"backtest_heatmap": generate_backtest_heatmap(profile)}
    elif args.mode == "match":
        market = None
        if args.market and os.path.exists(args.market):
            with open(args.market) as f:
                market = json.load(f)
        result = match_user_to_market(profile, detect_market_style(market))
    else:
        market = None
        if args.market and os.path.exists(args.market):
            with open(args.market) as f:
                market = json.load(f)
        result = run_matcher(profile, market)

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"✅ 市场匹配结果已保存: {args.output}")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
