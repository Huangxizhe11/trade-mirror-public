#!/usr/bin/env python3
"""
交易镜 · 策略引擎 v3.0
Strategy Engine — 模板/大师克隆/画像匹配 三种策略生成模式

Usage:
    python strategy_engine.py list
    python strategy_engine.py template ma_crossover
    python strategy_engine.py clone 巴菲特
    python strategy_engine.py match --profile profile.json
"""

import os
import sys
import json
import copy
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))
from config import DATA_DIR, STRATEGIES_DIR, PROFILE_DIR, MASTERS_PRESET_DIR, C

# ── 模板加载 ──────────────────────────────────────────────

TEMPLATES_PATH = os.path.join(DATA_DIR, "strategy_templates.json")


def _load_templates():
    try:
        with open(TEMPLATES_PATH) as f:
            return json.load(f)["templates"]
    except (FileNotFoundError, json.JSONDecodeError, KeyError) as e:
        print(f"  {C.RED}✗ 加载策略模板失败: {e}{C.RESET}")
        return {}


def list_templates():
    """列出所有策略模板"""
    templates = _load_templates()
    result = []
    for key, t in templates.items():
        result.append({
            "key": key,
            "name": t["name"],
            "description": t["description"],
            "difficulty": t["difficulty"],
            "best_market": t.get("best_market", ""),
            "worst_market": t.get("worst_market", ""),
        })
    return result


def get_template(name):
    """获取单个模板"""
    templates = _load_templates()
    return templates.get(name)


# ── 模式 A：模板生成 ─────────────────────────────────────

def generate_from_template(template_name, overrides=None):
    """
    基于模板生成策略，可覆盖参数

    Args:
        template_name: 模板名称
        overrides: 覆盖参数 {"entry": [...], "stop_loss": {"pct": 5}}

    Returns:
        完整策略 dict
    """
    template = get_template(template_name)
    if not template:
        print(f"  {C.RED}✗ 未找到模板: {template_name}{C.RESET}")
        return None

    strategy = copy.deepcopy(template)
    strategy["source"] = "template"
    strategy["source_name"] = template_name
    strategy["created_at"] = datetime.now().isoformat()

    # 应用覆盖
    if overrides:
        for key, val in overrides.items():
            if key in strategy:
                if isinstance(val, dict) and isinstance(strategy[key], dict):
                    strategy[key].update(val)
                else:
                    strategy[key] = val

    return strategy


# ── 模式 B：大师克隆 ──────────────────────────────────────

# 大师维度 → 策略参数映射
_DIMENSION_STRATEGY_MAP = {
    "追涨倾向": {
        "low": {  # 1-3: 低吸型
            "entry_type": "pullback",
            "entry_desc": "回调低吸",
        },
        "mid": {  # 4-7: 平衡型
            "entry_type": "mixed",
            "entry_desc": "趋势+低吸混合",
        },
        "high": {  # 8-10: 追涨型
            "entry_type": "breakout",
            "entry_desc": "突破追涨",
        },
    },
    "止损纪律": {
        "low": {"stop_pct": 12, "trailing": False},
        "mid": {"stop_pct": 8, "trailing": True},
        "high": {"stop_pct": 5, "trailing": True},
    },
    "持仓周期": {
        "low": {"hold_max": 5, "timeframe": "daily"},    # 短线
        "mid": {"hold_max": 20, "timeframe": "daily"},   # 波段
        "high": {"hold_max": 60, "timeframe": "weekly"}, # 中长线
    },
    "仓位管理": {
        "low": {"position_pct": 30, "max_positions": 3},
        "mid": {"position_pct": 20, "max_positions": 5},
        "high": {"position_pct": 15, "max_positions": 6},
    },
    "交易频率": {
        "low": {"sensitivity": "low"},
        "mid": {"sensitivity": "mid"},
        "high": {"sensitivity": "high"},
    },
    "盈亏比不对称": {
        "low": {"take_profit_pct": 10},
        "mid": {"take_profit_pct": 15},
        "high": {"take_profit_pct": 25},
    },
}


def _dim_level(score):
    """1-10 分转 low/mid/high"""
    if score <= 3:
        return "low"
    elif score <= 7:
        return "mid"
    return "high"


def _load_master(name):
    """加载大师 JSON"""
    path = os.path.join(MASTERS_PRESET_DIR, f"{name}.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path) as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        print(f"  {C.YELLOW}⚠ 加载大师 {name} 失败: {e}{C.RESET}")
        return None


def clone_master_strategy(master_name):
    """
    根大师的 10 维度自动生成策略

    Args:
        master_name: 大师名称

    Returns:
        完整策略 dict
    """
    master = _load_master(master_name)
    if not master:
        print(f"  {C.RED}✗ 未找到大师: {master_name}{C.RESET}")
        return None

    dims = master.get("dimensions", {})
    strategy = {
        "name": f"大师克隆_{master_name}",
        "source": "master_clone",
        "source_name": master_name,
        "created_at": datetime.now().isoformat(),
        "timeframe": "daily",
        "entry": [],
        "exit": [],
        "position": {"type": "fixed_pct", "pct": 20, "max_positions": 5},
        "stop_loss": {"type": "fixed", "pct": 8},
        "take_profit": {"type": "fixed", "pct": 15},
        "master_info": {
            "name": master_name,
            "category": master.get("category", ""),
            "philosophy": master.get("philosophy", ""),
            "dimensions": dims,
        },
    }

    # ── 入场条件（基于追涨倾向）──────────
    chase = dims.get("追涨倾向", 5)
    chase_cfg = _DIMENSION_STRATEGY_MAP["追涨倾向"][_dim_level(chase)]

    if chase_cfg["entry_type"] == "pullback":
        strategy["entry"].append({
            "indicator": "pullback",
            "params": {"pct": 10, "lookback": 60},
            "condition": "above"
        })
        strategy["entry"].append({
            "indicator": "ma",
            "params": {"short": 20, "long": 60},
            "condition": "above"
        })
    elif chase_cfg["entry_type"] == "breakout":
        strategy["entry"].append({
            "indicator": "breakout",
            "params": {"days": 20},
            "condition": "above"
        })
        strategy["entry"].append({
            "indicator": "volume",
            "params": {"ratio": 1.5, "period": 20},
            "condition": "above"
        })
    else:  # mixed
        strategy["entry"].append({
            "indicator": "ma",
            "params": {"short": 10, "long": 30},
            "condition": "golden_cross"
        })

    # ── 止损（基于止损纪律）──────────
    sl = dims.get("止损纪律", 5)
    sl_cfg = _DIMENSION_STRATEGY_MAP["止损纪律"][_dim_level(sl)]
    if sl_cfg["trailing"]:
        strategy["stop_loss"] = {"type": "trailing", "pct": sl_cfg["stop_pct"]}
        strategy["exit"].append({
            "indicator": "trailing_stop",
            "params": {"pct": sl_cfg["stop_pct"]},
            "condition": "below"
        })
    else:
        strategy["stop_loss"] = {"type": "fixed", "pct": sl_cfg["stop_pct"]}
        strategy["exit"].append({
            "indicator": "stop_loss",
            "params": {"pct": sl_cfg["stop_pct"]},
            "condition": "below"
        })

    # ── 持仓周期（基于持仓周期）──────────
    hold = dims.get("持仓周期", 5)
    hold_cfg = _DIMENSION_STRATEGY_MAP["持仓周期"][_dim_level(hold)]
    strategy["timeframe"] = hold_cfg["timeframe"]
    strategy["exit"].append({
        "indicator": "max_hold_days",
        "params": {"days": hold_cfg["hold_max"]},
        "condition": "above"
    })

    # ── 仓位（基于仓位管理）──────────
    pos_mgmt = dims.get("仓位管理", 5)
    pos_cfg = _DIMENSION_STRATEGY_MAP["仓位管理"][_dim_level(pos_mgmt)]
    strategy["position"]["pct"] = pos_cfg["position_pct"]
    strategy["position"]["max_positions"] = pos_cfg["max_positions"]

    # ── 止盈（基于盈亏比）──────────
    pnl_asym = dims.get("盈亏比不对称", 5)
    tp_cfg = _DIMENSION_STRATEGY_MAP["盈亏比不对称"][_dim_level(pnl_asym)]
    strategy["take_profit"] = {"type": "fixed", "pct": tp_cfg["take_profit_pct"]}
    strategy["exit"].append({
        "indicator": "take_profit",
        "params": {"pct": tp_cfg["take_profit_pct"]},
        "condition": "above"
    })

    # ── 默认出场：MA 死叉 ──
    strategy["exit"].append({
        "indicator": "ma",
        "params": {"period": 20},
        "condition": "death_cross"
    })

    return strategy


# ── 模式 C：画像匹配 ──────────────────────────────────────

def match_strategy_for_profile(profile=None):
    """
    根据用户 24 维画像推荐策略

    Args:
        profile: 24 维画像 dict（为 None 时尝试加载本地）

    Returns:
        list of {strategy, score, reason}
    """
    if profile is None:
        profile_path = os.path.join(PROFILE_DIR, "profile.json")
        if os.path.exists(profile_path):
            with open(profile_path) as f:
                profile = json.load(f)
        else:
            print(f"  {C.YELLOW}⚠ 未找到画像，请先运行分析{C.RESET}")
            return []

    dims = profile.get("dimensions", {})
    templates = _load_templates()

    results = []

    # 评估每个模板
    for key, tmpl in templates.items():
        score, reason = _score_template(tmpl, dims)
        strategy = generate_from_template(key)
        results.append({
            "strategy": strategy,
            "score": round(score, 1),
            "reason": reason,
        })

    # 评估大师克隆（最匹配的 3 位大师）
    masters = _load_all_master_names()
    for name in masters[:10]:  # 只评估前 10 个
        master = _load_master(name)
        if not master:
            continue
        score, reason = _score_master(master, dims)
        strategy = clone_master_strategy(name)
        if strategy:
            results.append({
                "strategy": strategy,
                "score": round(score, 1),
                "reason": reason,
            })

    # 按分数排序，返回 top-3
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:3]


def _score_template(template, user_dims):
    """计算模板与用户画像的匹配度"""
    score = 50  # 基础分
    reasons = []

    chase = user_dims.get("chase_high", {}).get("score", 50)
    stop_loss = user_dims.get("stop_loss", {}).get("score", 50)
    hold_period = user_dims.get("hold_period", {}).get("score", 50)
    emotion = user_dims.get("emotion_drive", {}).get("score", 50)

    tmpl_name = template.get("name", "")

    # 动量/突破策略适合追涨倾向高的人
    if "动量" in tmpl_name or "突破" in tmpl_name:
        if chase >= 60:
            score += 20
            reasons.append("你的追涨倾向高，适合动量突破策略")
        else:
            score -= 10
            reasons.append("你追涨倾向低，动量策略可能不适合你的风格")

    # 低吸策略适合抄底型
    if "低吸" in tmpl_name or "回调" in tmpl_name:
        bf = user_dims.get("bottom_fish", {}).get("score", 50)
        if bf > 60:
            score += 15
            reasons.append("你的抄底倾向高，低吸策略契合")

    # RSI 反转适合情绪化交易者（反向操作）
    if "RSI" in tmpl_name:
        if emotion < 40:
            score += 10
            reasons.append("RSI 纪律化操作可帮你对抗情绪")

    # 海龟系统适合纪律性强的人
    if "海龟" in tmpl_name:
        if stop_loss > 60 and emotion > 60:
            score += 20
            reasons.append("你的止损纪律和情绪控制适合海龟系统")
        else:
            reasons.append("海龟系统需要严格执行纪律")

    # 仓位管理匹配
    position_pct = template.get("position", {}).get("pct", 20)
    concentration = user_dims.get("concentration", {}).get("score", 50)
    if concentration < 40 and position_pct > 25:
        score -= 10
        reasons.append("你倾向集中持仓，但此策略仓位分散")

    if not reasons:
        reasons.append("基础匹配")

    return score, "; ".join(reasons[:2])


def _score_master(master, user_dims):
    """计算大师与用户画像的匹配度"""
    master_dims = master.get("dimensions", {})
    total_diff = 0
    count = 0
    reasons = []

    # 大师维度（1-10）与用户维度（1-100）映射
    dim_map = {
        "追涨倾向": "chase_high",
        "止损纪律": "stop_loss",
        "持仓周期": "hold_period",
        "情绪控制": "emotion_drive",
        "交易频率": "frequency",
        "回撤容忍度": "drawdown_tolerance",
        "信息依赖度": "info_dependency",
        "知行合一度": "consistency_gap",
    }

    for master_dim, user_dim in dim_map.items():
        m_score = master_dims.get(master_dim, 5)
        u_score = user_dims.get(user_dim, {}).get("score", 50)
        # 大师分 1-10 → 10-100
        m_normalized = m_score * 10
        diff = abs(m_normalized - u_score)
        total_diff += diff
        count += 1

        if diff > 40:
            if m_normalized > u_score:
                reasons.append(f"{master_dim}差距大，大师更激进")
            else:
                reasons.append(f"{master_dim}差距大，大师更保守")

    avg_diff = total_diff / max(count, 1)
    score = max(0, 100 - avg_diff)

    if not reasons:
        reasons.append(f"与{master.get('name', '大师')}风格接近")

    return score, "; ".join(reasons[:2])


def _load_all_master_names():
    """加载所有大师名称"""
    names = []
    if os.path.exists(MASTERS_PRESET_DIR):
        for f in sorted(os.listdir(MASTERS_PRESET_DIR)):
            if f.endswith(".json") and not f.endswith("_enriched.json"):
                names.append(f[:-5])
    return names


# ── 策略保存/加载 ─────────────────────────────────────────

def save_strategy(strategy, filename=None):
    """保存策略到文件"""
    os.makedirs(STRATEGIES_DIR, exist_ok=True)
    if filename is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"strategy_{ts}.json"
    path = os.path.join(STRATEGIES_DIR, filename)
    with open(path, "w") as f:
        json.dump(strategy, f, ensure_ascii=False, indent=2)
    return path


def load_strategy(path):
    """加载策略文件"""
    with open(path) as f:
        return json.load(f)


# ── 策略可读描述 ──────────────────────────────────────────

def describe_strategy(strategy):
    """生成策略的可读描述"""
    lines = []
    lines.append(f"📋 策略: {strategy.get('name', '未知')}")
    lines.append(f"   来源: {strategy.get('source', '未知')}")

    # 入场
    entry_rules = strategy.get("entry", [])
    if entry_rules:
        lines.append("   入场条件:")
        for r in entry_rules:
            ind = r.get("indicator", "")
            params = r.get("params", {})
            cond = r.get("condition", "")
            if ind == "ma":
                lines.append(f"     · MA{params.get('short',5)}/MA{params.get('long',20)} 金叉")
            elif ind == "rsi":
                lines.append(f"     · RSI({params.get('period',14)}) < {params.get('threshold',30)}")
            elif ind == "breakout":
                lines.append(f"     · 突破 {params.get('days',20)} 日新高")
            elif ind == "pullback":
                lines.append(f"     · 从高点回调 {params.get('pct',10)}%")
            elif ind == "volume":
                lines.append(f"     · 成交量 > {params.get('ratio',1.5)}x 均量")
            elif ind == "macd":
                lines.append(f"     · MACD 金叉")

    # 出场
    exit_rules = strategy.get("exit", [])
    if exit_rules:
        lines.append("   出场条件:")
        for r in exit_rules:
            ind = r.get("indicator", "")
            params = r.get("params", {})
            if ind == "stop_loss":
                lines.append(f"     · 固定止损 {params.get('pct', 8)}%")
            elif ind == "trailing_stop":
                lines.append(f"     · 移动止损 {params.get('pct', 8)}%")
            elif ind == "take_profit":
                lines.append(f"     · 止盈 {params.get('pct', 20)}%")
            elif ind == "ma":
                lines.append(f"     · 跌破 MA{params.get('period', 20)}")
            elif ind == "max_hold_days":
                lines.append(f"     · 最长持有 {params.get('days', 20)} 天")

    # 仓位
    pos = strategy.get("position", {})
    lines.append(f"   仓位: {pos.get('pct', 20)}%/票, 最多 {pos.get('max_positions', 5)} 票")

    return "\n".join(lines)


# ── 生成入口 ──────────────────────────────────────────────

def generate_strategy(mode, params):
    """
    统一策略生成入口

    Args:
        mode: 'template' / 'master_clone' / 'profile_match'
        params: dict
            - template: {"name": "ma_crossover", "overrides": {...}}
            - master_clone: {"master_name": "巴菲特"}
            - profile_match: {"profile": profile_dict or None}

    Returns:
        strategy dict (template/master_clone) or list of {strategy, score, reason} (profile_match)
    """
    if mode == "template":
        return generate_from_template(params.get("name"), params.get("overrides"))
    elif mode == "master_clone":
        return clone_master_strategy(params.get("master_name", ""))
    elif mode == "profile_match":
        return match_strategy_for_profile(params.get("profile"))
    else:
        print(f"  {C.RED}✗ 未知模式: {mode}{C.RESET}")
        return None


# ── CLI ────────────────────────────────────────────────────

def main():
    import argparse
    p = argparse.ArgumentParser(description="策略引擎 v3.0")
    sub = p.add_subparsers(dest="cmd")

    sub.add_parser("list", help="列出所有模板")

    p_tmpl = sub.add_parser("template", help="基于模板生成策略")
    p_tmpl.add_argument("name", help="模板名称")

    p_clone = sub.add_parser("clone", help="大师克隆策略")
    p_clone.add_argument("master", help="大师名称")

    p_match = sub.add_parser("match", help="画像匹配推荐")
    p_match.add_argument("--profile", help="画像 JSON 路径")

    p_show = sub.add_parser("show", help="查看策略详情")
    p_show.add_argument("path", help="策略 JSON 路径")

    args = p.parse_args()

    if args.cmd == "list":
        templates = list_templates()
        print(f"\n{C.BOLD}📋 策略模板库 ({len(templates)} 个){C.RESET}\n")
        for t in templates:
            print(f"  {C.CYAN}{t['key']}{C.RESET} — {t['name']} ({t['difficulty']})")
            print(f"    {t['description']}")
            print(f"    最佳: {t['best_market']} | 最差: {t['worst_market']}")
            print()

    elif args.cmd == "template":
        strategy = generate_from_template(args.name)
        if strategy:
            print(describe_strategy(strategy))
            path = save_strategy(strategy)
            print(f"\n  {C.GREEN}✓{C.RESET} 策略已保存: {path}")

    elif args.cmd == "clone":
        strategy = clone_master_strategy(args.master)
        if strategy:
            print(describe_strategy(strategy))
            path = save_strategy(strategy)
            print(f"\n  {C.GREEN}✓{C.RESET} 策略已保存: {path}")

    elif args.cmd == "match":
        profile = None
        if args.profile:
            with open(args.profile) as f:
                profile = json.load(f)
        results = match_strategy_for_profile(profile)
        if results:
            print(f"\n{C.BOLD}🎯 为你推荐的策略 (Top {len(results)}){C.RESET}\n")
            for i, r in enumerate(results, 1):
                s = r["strategy"]
                print(f"  {C.BOLD}#{i}{C.RESET} {s['name']} — 匹配度 {C.GREEN}{r['score']}%{C.RESET}")
                print(f"     {r['reason']}")
                path = save_strategy(s)
                print(f"     保存至: {path}")
                print()

    elif args.cmd == "show":
        strategy = load_strategy(args.path)
        print(describe_strategy(strategy))

    else:
        p.print_help()


if __name__ == "__main__":
    main()
