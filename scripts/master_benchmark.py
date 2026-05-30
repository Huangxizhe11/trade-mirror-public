#!/usr/bin/env python3
"""
交易镜 · 高手对标引擎 (v2)
Master Benchmark Engine — 27位大师数据库 + 场景级对比

vs v1 升级:
- 硬编码5位大师 → 从 data/masters/preset/ 动态加载27位大师JSON
- 12维匹配 → 24维匹配
- 新增: 场景对比引擎（你做的 vs 大师做的）
- 新增: 知行偏差检测集成

Usage:
    python master_benchmark.py --profile data/user_profile.json --output data/benchmark.json
    python master_benchmark.py --mode demo
"""

import json
import sys
import os
import glob
from typing import Dict, List, Any, Optional, Tuple

sys.path.insert(0, os.path.dirname(__file__))
from config import MASTERS_PRESET_DIR as MASTERS_DIR


def load_all_masters() -> Dict[str, Dict]:
    """从文件系统加载所有大师JSON"""
    masters = {}
    if not os.path.isdir(MASTERS_DIR):
        return _get_fallback_masters()

    for fpath in sorted(glob.glob(os.path.join(MASTERS_DIR, "*.json"))):
        # 跳过 _enriched 后缀的（是补充数据）
        if "_enriched" in os.path.basename(fpath):
            continue
        try:
            with open(fpath) as f:
                data = json.load(f)
                name = data.get("name", os.path.basename(fpath)[:-5])
                masters[name] = data

            # 也尝试加载对应的 enriched 补充数据
            enriched_path = fpath.replace(".json", "_enriched.json")
            if os.path.exists(enriched_path):
                with open(enriched_path) as f:
                    enriched = json.load(f)
                    if "additional_quotes" in enriched:
                        masters[name].setdefault("quotes", []).extend(enriched["additional_quotes"])
                    if "famous_trades" in enriched:
                        masters[name]["famous_trades"] = enriched["famous_trades"]
        except (json.JSONDecodeError, OSError, KeyError) as e:
            print(f"  ⚠ 加载大师 {name} 失败: {e}")
            continue

    return masters if masters else _get_fallback_masters()


def _get_fallback_masters() -> Dict:
    """备用大师库（当无法从文件加载时）"""
    return {
        "炒股养家": {
            "name": "炒股养家", "category": "A股游资",
            "dimensions": {"追涨倾向": 7, "止损纪律": 8, "持仓周期": 2, "情绪控制": 9,
                          "仓位管理": 7, "交易频率": 9, "知行合一度": 9},
            "quotes": ["赚钱效应在哪，我就在哪。亏钱效应来了，我第一个跑。"],
            "philosophy": "情绪周期是打板的核心。退潮期不打板。",
        },
        "巴菲特": {
            "name": "沃伦·巴菲特", "category": "国际价值派",
            "dimensions": {"追涨倾向": 2, "止损纪律": 3, "持仓周期": 10, "情绪控制": 10,
                          "仓位管理": 9, "交易频率": 1, "知行合一度": 10},
            "quotes": ["规则一：不要亏钱。规则二：不要忘记规则一。"],
            "philosophy": "别人贪婪时我恐惧，别人恐惧时我贪婪。",
        },
    }


# ── 24维 → 10维(大师) 维度映射 ──────────────────────────────

DIMENSION_MAP = {
    "chase_high": "追涨倾向",
    "stop_loss": "止损纪律",
    "hold_period": "持仓周期",
    "emotion_drive": "情绪控制",
    "concentration": "仓位管理",
    "pnl_asymmetry": "盈亏比不对称",
    "switch_rate": "交易频率",
    "drawdown_tolerance": "回撤容忍度",
    "info_dependency": "信息依赖度",
    "consistency_gap": "知行合一度",
}

# 大师维度→描述性标签
MASTER_DIM_LABELS = {
    "追涨倾向": {"high": "敢追龙头", "low": "从不追高"},
    "止损纪律": {"high": "铁血止损", "low": "很少止损"},
    "持仓周期": {"high": "超长期持有", "low": "超短线"},
    "情绪控制": {"high": "机器般冷静", "low": "情绪波动大"},
    "仓位管理": {"high": "精准控仓", "low": "仓位随意"},
    "知行合一度": {"high": "言行高度一致", "low": "言行有偏差"},
    "回撤容忍度": {"high": "容忍大幅回撤", "low": "回撤即砍"},
    "交易频率": {"high": "高频交易", "low": "极少出手"},
    "信息依赖度": {"high": "独立判断", "low": "听消息下单"},
    "盈亏比不对称": {"high": "赢大亏小", "low": "赢小亏大"},
}


def match_master(profile: Dict, masters: Dict = None) -> Dict:
    """
    将用户24维画像与27位大师匹配
    返回最佳匹配 + Top5 + 差距分析
    """
    if masters is None:
        masters = load_all_masters()

    user_dims = profile.get("dimensions", {})
    archetype = profile.get("archetype", {}).get("type", "")

    scores = {}
    for name, master in masters.items():
        mdims = master.get("dimensions", {})
        if not mdims:
            continue

        score = 0
        n = 0
        for user_key, master_key in DIMENSION_MAP.items():
            if user_key in user_dims and master_key in mdims:
                u_score = user_dims[user_key]["score"]
                m_score = mdims[master_key]
                diff = abs(m_score * 10 - u_score)  # 大师是1-10, 用户是1-100
                score += max(0, 100 - diff)
                n += 1

        scores[name] = round(score / max(n, 1), 1) if n else 0

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    if not ranked:
        return {"error": "no_masters_loaded"}

    best = ranked[0]

    # 差距分析
    best_master = masters[best[0]]
    gaps = _analyze_dimension_gaps(user_dims, best_master.get("dimensions", {}))

    # 生成场景对比
    scenarios = _generate_scenarios_v2(user_dims, best_master, archetype)

    return {
        "best_match": {
            "name": best[0],
            "similarity": best[1],
            "master": best_master,
        },
        "top5": [{"name": n, "similarity": s, "category": masters.get(n, {}).get("category", "")}
                 for n, s in ranked[:5]],
        "dimension_gaps": gaps,
        "scenarios": scenarios,
        "master_path": generate_master_path(profile),
        "master_count": len(masters),
        "master_categories": _summarize_categories(masters),
    }


def _analyze_dimension_gaps(user_dims, master_dims):
    """分析用户与大师在各个维度的差距"""
    gaps = []
    for user_key, master_key in DIMENSION_MAP.items():
        if user_key in user_dims and master_key in master_dims:
            u_score = user_dims[user_key]["score"]
            m_score = master_dims[master_key] * 10
            diff = m_score - u_score
            if abs(diff) > 15:
                direction = "大师更高" if diff > 0 else "你更高"
                gaps.append({
                    "dimension": user_key,
                    "dimension_name": user_dims[user_key]["name"],
                    "your_score": u_score,
                    "master_score": m_score,
                    "gap": diff,
                    "direction": direction,
                    "level": "large" if abs(diff) > 35 else "medium",
                })

    gaps.sort(key=lambda x: abs(x["gap"]), reverse=True)
    return {
        "largest_gaps": gaps[:5],
        "total_gaps": len(gaps),
    }


def _generate_scenarios_v2(user_dims, best_master, user_archetype):
    """场景对比引擎：'你做 vs 大师做'"""

    # 从大师JSON中提取场景对比
    scene_examples = best_master.get("scene_examples", {})

    scenarios = []
    for scene_name, comparison in scene_examples.items():
        dim_key = _map_scene_to_dimension(scene_name)
        if dim_key in user_dims:
            your_score = user_dims[dim_key]["score"]
        else:
            your_score = 50

        scenarios.append({
            "scene": scene_name,
            "your_score_in_dimension": your_score,
            "comparison": comparison,
            "master_name": best_master.get("name", ""),
            "master_quote": best_master.get("quotes", [""])[0] if best_master.get("quotes") else "",
        })

    # 如果没有 scene_examples，生成通用对比
    if not scenarios:
        quotes = best_master.get("quotes", [])
        philosophy = best_master.get("philosophy", "")
        if quotes:
            scenarios.append({
                "scene": "交易哲学",
                "comparison": f"{best_master['name']}的核心哲学: {philosophy}",
                "master_name": best_master.get("name", ""),
                "master_quote": quotes[0],
            })

    return scenarios[:3]


def _map_scene_to_dimension(scene_name: str) -> str:
    mapping = {
        "涨停板追高": "chase_high",
        "不止损死扛": "stop_loss",
        "频繁换股": "switch_rate",
        "恐慌割肉": "drawdown_tolerance",
        "追涨杀跌": "chase_high",
        "情绪交易": "emotion_drive",
        "仓位波动": "concentration",
    }
    return mapping.get(scene_name, "risk_control")


def generate_master_path(profile: Dict) -> Dict:
    """生成大师之路成长路径——5个等级，基于24维画像解锁"""
    dims = profile.get("dimensions", {})
    sl = dims.get("stop_loss", {}).get("score", 30)
    emo = dims.get("emotion_drive", {}).get("score", 30)
    chase = dims.get("chase_high", {}).get("score", 30)
    cons = dims.get("consistency_gap", {}).get("score", 30)
    dd = dims.get("drawdown_tolerance", {}).get("score", 30)
    trade_count = profile.get("trade_count", 0)

    stages = [
        {
            "name": "萌新股民",
            "icon": "🌱",
            "unlocked": True,
            "unlock_condition": "首次使用即解锁",
            "description": "开始认识自己的交易风格，建立复盘习惯",
            "perks": ["基础画像", "每日复盘"],
            "goal": f"连续7天完成每日复盘",
        },
        {
            "name": "入门散户",
            "icon": "📗",
            "unlocked": sl > 40,
            "unlock_condition": f"止损率 > 40%（当前：{sl}分）",
            "description": "止损执行率提升，开始有意识地控制风险",
            "perks": ["停手信号", "回撤分析"],
            "goal": f"止损率从 {sl}% 提升到 60%",
        },
        {
            "name": "纪律交易者",
            "icon": "📘",
            "unlocked": sl > 55 and emo > 45,
            "unlock_condition": f"止损率 > 55% 且 情绪稳定 > 45（当前：止损{sl}/情绪{emo}）",
            "description": "止损率过半，情绪控制改善，有一套稳定的交易纪律",
            "perks": ["高手对标", "行为回测热力图"],
            "goal": "追涨次数下降 50%，月度盈利天数 > 10 天",
        },
        {
            "name": "游资学徒",
            "icon": "📙",
            "unlocked": sl > 65 and chase > 55 and trade_count >= 100,
            "unlock_condition": f"止损 > 65 且 追涨控制 > 55 且 交易 >= 100笔（当前：{trade_count}笔）",
            "description": "有稳定的盈利模式，不跟风，有独立判断",
            "perks": ["交易大师构建器", "社区排行榜可见"],
            "goal": "月度胜率 > 50%，盈亏比 > 1.5",
        },
        {
            "name": "独立猎手",
            "icon": "👑",
            "unlocked": sl > 75 and cons > 70 and dd > 60 and trade_count >= 200,
            "unlock_condition": f"止损 > 75 且 知行合一 > 70 且 回撤控制 > 60 且 交易 >= 200笔",
            "description": "有自己的交易体系，知行高度合一，可被蒸馏为AI分身",
            "perks": ["社区蒸馏", "AI分身发布", "高手对标来源"],
            "goal": "成为社区认证高手，你的交易纪律被蒸馏为可订阅的AI Agent",
        },
    ]

    # 找当前阶段（第一个未解锁的）
    current = None
    next_goal = ""
    for i, s in enumerate(stages):
        if not s["unlocked"]:
            current = stages[i - 1] if i > 0 else stages[0]
            next_goal = s["goal"]
            break
    if not current:
        current = stages[-1]
        next_goal = "你已经走完大师之路！考虑蒸馏为AI分身？"

    return {
        "stages": stages,
        "current_stage": current["name"],
        "current_icon": current["icon"],
        "next_stage": next((s for s in stages if not s["unlocked"]), None),
        "next_goal": next_goal,
        "progress": {
            "stop_loss": {"current": sl, "target": 75},
            "consistency": {"current": cons, "target": 70},
            "trade_count": {"current": trade_count, "target": 200},
        },
    }


def _summarize_categories(masters):
    cats = {}
    for name, m in masters.items():
        cat = m.get("category", "其他")
        if cat not in cats:
            cats[cat] = []
        cats[cat].append(name)
    return {k: {"count": len(v), "masters": v} for k, v in cats.items()}


# ── CLI ──────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="高手对标引擎 v2")
    p.add_argument("--profile", required=True, help="profile.json")
    p.add_argument("--output", help="benchmark.json")
    args = p.parse_args()

    with open(args.profile) as f:
        profile = json.load(f)

    masters = load_all_masters()
    print(f"📚 已加载 {len(masters)} 位大师")

    result = match_master(profile, masters)

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"✅ 对标结果已保存: {args.output}")
        print(f"🏆 最匹配: {result['best_match']['name']} (相似度{result['best_match']['similarity']}%)")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
