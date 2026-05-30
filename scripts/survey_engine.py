#!/usr/bin/env python3
"""
交易镜 · 智能问卷引擎 (v2)
Smart Survey Engine — 数据优先，只问数据说不出来的

核心逻辑：
1. 先看交易数据能回答什么（自动跳过已覆盖维度）
2. 从150题库中动态选择数据说不出来的维度
3. 每多一笔交易进来，下次问卷就更短
4. 问卷结果带权重衰减（200笔交易后问卷权重归零）

Usage:
    python survey_engine.py --profile data/user_profile.json --output survey_plan.json
    python survey_engine.py --profile data/user_profile.json --answers survey_answers.json --output adjusted_profile.json
"""

import json
import sys
import os
from datetime import datetime
from typing import Dict, List, Set, Optional

sys.path.insert(0, os.path.dirname(__file__))
from config import SURVEY_DECAY_TRADES

# ── 题库加载 ────────────────────────────────────────────────

QUESTION_BANK_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                   "data", "question_bank.json")

def load_question_bank() -> Dict:
    """从 JSON 加载 150 题完整题库"""
    if os.path.exists(QUESTION_BANK_PATH):
        with open(QUESTION_BANK_PATH) as f:
            return json.load(f)
    return {"total": 0, "questions": [], "categories": []}

# ── 维度-数据覆盖度 ──────────────────────────────────────────

# 哪些维度可以从交易数据直接计算（高置信度）
DATA_COVERED_DIMENSIONS = {
    "frequency": 0.95,
    "hold_period": 0.95,
    "switch_rate": 0.90,
    "concentration": 0.90,
    "chase_high": 0.75,
    "stop_loss": 0.80,
    "take_profit": 0.70,
    "pnl_pattern": 0.85,
    "pnl_asymmetry": 0.85,
    "drawdown_tolerance": 0.80,
    "timing": 0.70,
    "risk_control": 0.85,
    "emotion_drive": 0.60,   # 部分可以从交易情绪标签推断
}

# 哪些维度需要聊天数据 / 问卷补充
NEEDS_EXTERNAL = {
    "info_dependency": "你的交易决策主要来自哪里？（自己研究/朋友推荐/群消息/大V推荐）",
    "social_influence": "在炒股群里你是带节奏还是被带节奏？",
    "emotion_fragility": "亏钱后你的心态变化？（无感/焦虑/愤怒/崩溃）",
    "consistency_gap": "你觉得自己的交易纪律执行率有多少？",
}

# ── 150题库分类索引 ──

QUESTION_BANK_INDEX = {
    "behavioral_bias": {
        "name": "行为偏差",
        "count": 20,
        "sample_topics": ["处置效应", "过度自信", "损失厌恶", "锚定效应", "FOMO"],
        "related_dimensions": ["chase_high", "stop_loss", "take_profit", "drawdown_tolerance"],
    },
    "risk_preference": {
        "name": "风险偏好",
        "count": 22,
        "sample_topics": ["仓位管理", "回撤承受", "杠杆态度", "止损习惯"],
        "related_dimensions": ["concentration", "drawdown_tolerance", "risk_control", "stop_loss"],
    },
    "emotion_control": {
        "name": "情绪控制",
        "count": 22,
        "sample_topics": ["复仇交易", "过度兴奋", "恐慌反应", "后悔处理"],
        "related_dimensions": ["emotion_drive", "emotion_fragility", "consistency_gap"],
    },
    "decision_style": {
        "name": "决策模式",
        "count": 18,
        "sample_topics": ["信息来源", "决策速度", "跟风程度", "独立判断"],
        "related_dimensions": ["info_dependency", "social_influence", "timing"],
    },
    "info_source": {
        "name": "信息依赖",
        "count": 18,
        "sample_topics": ["群消息影响", "大V推荐", "内幕传闻", "独立研究"],
        "related_dimensions": ["info_dependency", "social_influence"],
    },
    "self_awareness": {
        "name": "自我认知",
        "count": 18,
        "sample_topics": ["纪律自评", "能力认知", "成长意愿", "知行偏差"],
        "related_dimensions": ["consistency_gap", "risk_control"],
    },
    "trading_discipline": {
        "name": "交易纪律",
        "count": 20,
        "sample_topics": ["止损执行", "止盈规则", "仓位纪律", "复盘习惯"],
        "related_dimensions": ["stop_loss", "take_profit", "concentration", "risk_control"],
    },
    "scenario_composite": {
        "name": "综合场景",
        "count": 12,
        "sample_topics": ["涨停板决策", "黑天鹅应对", "连续亏损", "牛市踏空"],
        "related_dimensions": ["chase_high", "drawdown_tolerance", "emotion_fragility"],
    },
}


def analyze_data_coverage(profile: Dict) -> Dict:
    """
    分析当前画像的数据覆盖情况
    返回：哪些维度已经被数据回答（可以跳过问卷），哪些需要补充
    """
    dims = profile.get("dimensions", {})
    trade_count = profile.get("trade_count", 0)
    has_chat = profile.get("data_sources", {}).get("chat_analysis", False)
    has_survey = profile.get("data_sources", {}).get("survey", False)

    covered = {}   # 维度 -> 覆盖度
    gaps = {}      # 维度 -> 缺失原因

    for dim_key, cov in DATA_COVERED_DIMENSIONS.items():
        # 覆盖度取决于交易数量
        actual_cov = min(cov, trade_count / 50)  # 50笔以上数据开始可靠
        if dim_key in dims:
            covered[dim_key] = actual_cov
        else:
            covered[dim_key] = 0
            gaps[dim_key] = "缺少交易数据"

    for dim_key, desc in NEEDS_EXTERNAL.items():
        if has_chat:
            covered[dim_key] = 0.4  # 聊天数据可以部分覆盖
        else:
            covered[dim_key] = 0.0
            gaps[dim_key] = f"需要问卷补充: {desc}"

    # 问卷权重
    survey_weight = max(0.0, 1.0 - trade_count / SURVEY_DECAY_TRADES)

    # 动态选择需要问的维度（覆盖度<0.6）
    need_survey = [k for k, v in covered.items() if v < 0.6]

    return {
        "trade_count": trade_count,
        "has_chat_data": has_chat,
        "has_survey_data": has_survey,
        "survey_weight": round(survey_weight, 2),
        "dimension_coverage": {k: round(v, 2) for k, v in covered.items()},
        "dimensions_need_survey": need_survey,
        "survey_question_count_estimate": len(need_survey) * 2,  # 每个缺口约2题
        "skip_reason": "数据已充分覆盖" if len(need_survey) == 0 else
                       f"{len(need_survey)}个维度需要问卷补充",
    }


def generate_survey_plan(profile: Dict, coverage: Dict) -> Dict:
    """
    生成定制化问卷方案
    从150题库中根据数据缺口动态选题
    """
    need_survey = coverage.get("dimensions_need_survey", [])
    if not need_survey:
        return {"questions": [], "note": "数据已充分覆盖所有维度，无需问卷。可以直接进入对话确认画像。"}

    # 找到相关题库分类
    selected_categories = set()
    for dim_key in need_survey:
        for cat_key, cat_info in QUESTION_BANK_INDEX.items():
            if dim_key in cat_info["related_dimensions"]:
                selected_categories.add(cat_key)

    # 从题库 JSON 中按分类和维度动态选题
    qbank = load_question_bank()
    all_questions = qbank.get("questions", [])
    plan_questions = []
    used_ids = set()

    if all_questions:
        # 从150题库中找匹配的题目
        for dim_key in need_survey:
            matches = [q for q in all_questions
                       if any(kw in q.get("dimension", "") for kw in [dim_key, dim_key.replace("_", "")])]
            # 每维度最多选2题
            for m in matches[:2]:
                if m["id"] not in used_ids:
                    used_ids.add(m["id"])
                    plan_questions.append({
                        "id": len(plan_questions) + 1,
                        "bank_id": m["id"],
                        "category": m["category"],
                        "question": m["question"],
                        "options": m.get("options", []),
                        "dimension": dim_key,
                    })
    else:
        # 题库未加载，回退到占位
        for cat_key in selected_categories:
            cat = QUESTION_BANK_INDEX[cat_key]
            for i in range(min(3, cat["count"])):
                plan_questions.append({
                    "id": len(plan_questions) + 1,
                    "category": cat_key,
                    "category_name": cat["name"],
                    "dimension": cat["related_dimensions"][i % len(cat["related_dimensions"])],
                    "question": f"[{cat['name']}题库 第{i+1}题]",
                })

    return {
        "plan_id": f"SP-{datetime.now().strftime('%m%d%H')}",
        "generated_at": datetime.now().isoformat(),
        "user_archetype": profile.get("archetype", {}).get("type", ""),
        "trade_count": coverage["trade_count"],
        "data_covered_dimensions": len(DATA_COVERED_DIMENSIONS) - len(need_survey),
        "survey_question_count": len(plan_questions),
        "estimated_time_minutes": max(3, len(plan_questions) * 0.5),
        "survey_weight": coverage["survey_weight"],
        "questions": plan_questions,
        "instruction": "以上题目为数据不能自动回答的维度。用户答题后，答案将以衰减权重合并到画像中。"
    }


def apply_survey_answers(profile: Dict, answers: Dict) -> Dict:
    """
    将问卷答案应用到画像
    使用权重衰减算法：问卷权重随交易数据增加而降低
    """
    trade_count = profile.get("trade_count", 0)
    survey_weight = max(0.0, 1.0 - trade_count / SURVEY_DECAY_TRADES)

    dims = profile.get("dimensions", {})

    # 答案→维度映射规则
    answer_map = {
        "info_dependency": {"A": 85, "B": 65, "C": 45, "D": 25, "E": 15},
        "social_influence": {"A": 85, "B": 65, "C": 50, "D": 35, "E": 20},
        "emotion_fragility": {"A": 90, "B": 70, "C": 45, "D": 25, "E": 10},
        "consistency_gap": {"A": 90, "B": 70, "C": 50, "D": 30, "E": 15},
    }

    adjustments = []
    for dim_key, dim_answers in answer_map.items():
        if dim_key in answers and dim_key in dims:
            q_answer = answers[dim_key]
            if isinstance(q_answer, int):
                q_answer = chr(64 + q_answer) if 1 <= q_answer <= 5 else "C"
            survey_score = dim_answers.get(q_answer, 50)
            old_score = dims[dim_key]["score"]
            new_score = int(old_score * (1 - survey_weight) + survey_score * survey_weight)
            new_score = max(10, min(95, new_score))
            dims[dim_key]["score"] = new_score
            dims[dim_key]["survey_adjusted"] = True
            adjustments.append({
                "dimension": dim_key,
                "dimension_name": dims[dim_key]["name"],
                "old_score": old_score,
                "survey_score": survey_score,
                "new_score": new_score,
                "weight_applied": round(survey_weight, 2),
            })

    profile["dimensions"] = dims
    profile["survey_applied"] = True
    profile["survey_weight_used"] = round(survey_weight, 2)

    return {
        "adjusted_profile": profile,
        "adjustments": adjustments,
        "survey_weight": round(survey_weight, 2),
        "note": f"问卷权重{survey_weight*100:.0f}%。{200-trade_count}笔交易后问卷权重将归零。",
    }


# ── CLI ──────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="智能问卷引擎")
    p.add_argument("--profile", required=True, help="profile.json")
    p.add_argument("--answers", help="survey_answers.json (可选)")
    p.add_argument("--output", help="输出JSON")
    p.add_argument("--mode", choices=["plan","apply","coverage"], default="coverage")
    args = p.parse_args()

    with open(args.profile) as f:
        profile = json.load(f)

    coverage = analyze_data_coverage(profile)

    if args.mode == "coverage":
        result = coverage
    elif args.mode == "plan":
        result = {"coverage": coverage, "survey_plan": generate_survey_plan(profile, coverage)}
    elif args.mode == "apply":
        if not args.answers:
            print("错误: --answers 必填")
            sys.exit(1)
        with open(args.answers) as f:
            answers = json.load(f)
        result = apply_survey_answers(profile, answers)
    else:
        result = coverage

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"✅ 问卷分析已保存: {args.output}")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
