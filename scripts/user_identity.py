#!/usr/bin/env python3
"""
TradeMirror · 用户个人数据引擎 v1
User Identity Engine — 成长追踪 + 段位 + 标签

参考: TCMM交易成熟度模型 / FxLocus四阶段 / TurtleTrace情绪标签 / TradeZella成长路径
"""

import json, os, sys
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional

sys.path.insert(0, os.path.dirname(__file__))
from config import USER_DATA_ROOT as USER_DIR, PROFILE_DIR, IDENTITY_FILE


# ── 维度访问 Helper（兼容 v22 嵌套结构）─────────────────────

def _get_dim_score(dims: Dict, key: str, default: int = 5) -> int:
    """从 v22 风格的 dimensions dict 中获取分数.

    dims 格式: {"chase_high": {"name":"追涨倾向", "score":93, "level":"极高", ...}, ...}
    兼容旧格式: {"追涨倾向": 93, ...}
    """
    d = dims.get(key, default)
    if isinstance(d, dict):
        return d.get("score", d.get("value", default))
    if isinstance(d, (int, float)):
        return int(d)
    return default


def _get_dim_name(dims: Dict, key: str) -> str:
    """获取维度的中文名称"""
    d = dims.get(key, "")
    if isinstance(d, dict):
        return d.get("name", key)
    return key


# ── 行为标签系统 ────────────────────────────────────

def generate_tags(profile: Dict) -> Dict:
    """从24维画像自动生成人类可读标签"""
    dims = profile.get("dimensions", {})

    # 标签规则（参考 TurtleTrace 情绪标签思路，但自动推导）
    # 使用 English key 访问嵌套结构
    tags = []
    rules = [
        # (English key, 阈值, 标签, 类型, 方向)
        # direction: "high" = val >= threshold, "low" = val < threshold
        ("chase_high", 70, "追高型", "style", "high"),
        ("chase_high", 30, "低吸型", "style", "low"),
        ("bottom_fish", 70, "抄底型", "style", "high"),
        ("hold_period", 80, "长线持有者", "horizon", "high"),
        ("hold_period", 30, "短线交易者", "horizon", "low"),
        ("switch_rate", 70, "高频换手", "horizon", "high"),
        ("switch_rate", 30, "低频交易", "horizon", "low"),
        ("stop_loss", 70, "严格止损", "discipline", "high"),
        ("stop_loss", 30, "止损犹豫", "discipline", "low"),
        ("concentration", 80, "重仓集中", "risk", "high"),
        ("concentration", 30, "分散投资", "risk", "low"),
        ("drawdown_tolerance", 70, "扛单型", "risk", "high"),
        ("emotion_fragility", 70, "情绪敏感", "psych", "high"),
        ("emotion_fragility", 30, "心态稳定", "psych", "low"),
        ("consistency_gap", 70, "知行合一", "discipline", "high"),
        ("consistency_gap", 30, "知行偏差", "discipline", "low"),
        ("info_dependency", 70, "信息依赖型", "psych", "high"),
        ("info_dependency", 30, "独立判断", "psych", "low"),
        ("social_influence", 70, "社交驱动", "psych", "high"),
        ("social_influence", 30, "独立思考", "psych", "low"),
    ]

    for key, threshold, label, category, direction in rules:
        val = _get_dim_score(dims, key)
        if key in dims:
            if direction == "high" and val >= threshold:
                tags.append({"label": label, "category": category,
                             "value": val, "dimension": _get_dim_name(dims, key)})
            elif direction == "low" and val < threshold:
                tags.append({"label": label, "category": category,
                             "value": val, "dimension": _get_dim_name(dims, key)})
    
    # 去重：同一维度取最高分
    seen = {}
    for t in tags:
        dim = t["dimension"]
        if dim not in seen or t["value"] > seen[dim]["value"]:
            seen[dim] = t
    
    # 合成一句话描述
    style_tag = next((t["label"] for t in seen.values() if t["category"] == "style"), "")
    horizon_tag = next((t["label"] for t in seen.values() if t["category"] == "horizon"), "")
    risk_tag = next((t["label"] for t in seen.values() if t["category"] == "risk"), "")
    
    description = f"{style_tag}{horizon_tag}{risk_tag}交易者" if style_tag else "均衡型交易者"
    
    return {
        "description": description,
        "tags": list(seen.values()),
        "generated_at": datetime.now().isoformat(),
    }


# ── 交易者段位 ──────────────────────────────────────

def assess_maturity(profile: Dict, relativity: Dict = None, benchmark: Dict = None) -> Dict:
    """基于 TCMM 五级 + FxLocus 四阶段 评估交易者段位
    
    阶段三（系统验证）使用相对表现而非绝对阈值：
    不是看你胜率多少，是看你在当前市场跑赢同类大师多少。
    """
    dims = profile.get("dimensions", {})
    
    # 阶段一：规则理解（基本面+风控意识）
    info_score = _get_dim_score(dims, "info_dependency")
    risk_score = _get_dim_score(dims, "risk_control")
    rule_ok = info_score <= 50 and risk_score >= 50  # 信息依赖度低 + 风控意识强

    # 阶段二：执行稳定性
    consistency_score = _get_dim_score(dims, "consistency_gap")
    stop_loss_score = _get_dim_score(dims, "stop_loss")
    exec_ok = consistency_score >= 60 and stop_loss_score >= 60

    # 阶段三：系统验证（相对表现）
    verify_ok, verify_detail = _check_system_verification(profile, relativity, benchmark)

    # 阶段四：长期优化（逆向思维+足够样本维度）
    bottom_score = _get_dim_score(dims, "bottom_fish")
    dim_count = sum(1 for k, v in dims.items()
                    if isinstance(v, dict) and v.get("score", 0) > 0)
    optimize_ok = bottom_score >= 60 and dim_count >= 12
    
    checks = {
        "规则理解": rule_ok,
        "执行稳定性": exec_ok,
        "系统验证": verify_ok,
        "长期优化": optimize_ok,
    }
    
    passed = sum(1 for v in checks.values() if v)
    
    # 段位映射
    if passed == 4:
        level, name, emoji = 5, "大师", "⭐"
    elif passed == 3:
        level, name, emoji = 4, "专业", "🟢"
    elif passed == 2:
        level, name, emoji = 3, "进阶", "🟡"
    elif passed == 1:
        level, name, emoji = 2, "见习", "🟠"
    else:
        level, name, emoji = 1, "新手", "🔵"
    
    next_level = min(level + 1, 5)
    
    return {
        "level": level,
        "name": name,
        "emoji": emoji,
        "checks": checks,
        "passed_count": passed,
        "verify_detail": verify_detail,
        "next_level": next_level,
        "next_level_name": ["新手","见习","进阶","专业","大师"][next_level - 1],
        "advice": _maturity_advice(passed, checks, verify_detail),
    }


def _check_system_verification(profile: Dict, relativity: Dict = None, benchmark: Dict = None):
    """阶段三：系统验证 — 相对表现，不是绝对胜率
    
    核心逻辑:
      你的策略类型在当下市场本来胜率就不高（如追涨在退潮期）
      → 不要求你绝对胜率高
      → 只要求你比同类大师跑得好
    
    检查项:
      ① 样本量: ≥ 50 笔交易
      ② vs 大师: 你的表现 ≥ 同类大师中位数
      ③ vs 镜子人: 你 ≥ 你的 AI 分身
    """
    detail = {}
    
    # ① 样本量
    trade_count = profile.get("trade_count", 0)
    sample_ok = trade_count >= 50
    detail["样本量"] = {"value": trade_count, "threshold": 50, "ok": sample_ok}
    
    if not relativity:
        # 无相对数据 → 回退到简单检查
        simple_ok = sample_ok and _get_dim_score(profile.get("dimensions", {}), "pnl_pattern") >= 30
        detail["说明"] = "无相对数据，仅检查样本量+基础胜率"
        return simple_ok and sample_ok, detail
    
    # ② vs 大师
    vs_masters = relativity.get("vs_masters", {})
    user_pnl = relativity.get("user", {}).get("pnl_pct", 0)
    master_median = vs_masters.get("master_median_pnl", 0)
    master_ok = user_pnl >= master_median
    detail["vs大师"] = {
        "your_pnl": round(user_pnl, 2),
        "master_median": round(master_median, 2),
        "gap": round(user_pnl - master_median, 2),
        "ok": master_ok,
    }
    
    # ③ vs 镜子人
    vs_shadow = relativity.get("vs_shadow", {})
    shadow_pnl = vs_shadow.get("shadow_pnl", 0)
    shadow_ok = user_pnl >= shadow_pnl
    detail["vs镜子人"] = {
        "your_pnl": round(user_pnl, 2),
        "shadow_pnl": round(shadow_pnl, 2),
        "gap": round(user_pnl - shadow_pnl, 2),
        "ok": shadow_ok,
    }
    
    # ④ vs 大盘
    vs_market = relativity.get("vs_market", {})
    market_pnl = vs_market.get("market_pnl", 0)
    market_ok = user_pnl >= market_pnl
    detail["vs大盘"] = {
        "your_pnl": round(user_pnl, 2),
        "market_pnl": round(market_pnl, 2),
        "gap": round(user_pnl - market_pnl, 2),
        "ok": market_ok,
    }
    
    # 通过条件：样本够 + 至少2项相对对比通过
    relative_passed = sum(1 for k in ["vs大师", "vs镜子人", "vs大盘"] if detail[k]["ok"])
    detail["相对通过"] = f"{relative_passed}/3"
    
    overall_ok = sample_ok and relative_passed >= 2
    detail["overall"] = overall_ok
    
    return overall_ok, detail


def _maturity_advice(passed: int, checks: Dict, verify_detail: Dict = None) -> str:
    if passed == 4:
        return "四阶段全通过——你的交易体系已成熟。继续保持基于证据的优化。"
    
    failed = [k for k, v in checks.items() if not v]
    
    if "系统验证" in failed and verify_detail:
        # 给具体的系统验证建议
        parts = []
        if not verify_detail.get("样本量", {}).get("ok"):
            parts.append(f"样本不足(当前{verify_detail['样本量']['value']}笔，需50笔)")
        vs_m = verify_detail.get("vs大师", {})
        if vs_m and not vs_m.get("ok"):
            parts.append(f"跑输同类大师{vs_m['gap']:+.1f}%")
        vs_s = verify_detail.get("vs镜子人", {})
        if vs_s and not vs_s.get("ok"):
            parts.append(f"跑输镜子人{vs_s['gap']:+.1f}%")
        return f"已通过 {passed}/4 阶段。系统验证未过：{'；'.join(parts)}。"
    
    if passed >= 2:
        return f"已通过 {passed}/4 阶段。下一步：{' → '.join(failed[:2])}"
    else:
        return "阶段一：建议先建立明确的交易规则（单票≤30%仓位，固定止损线）。"


def seen_values(dims: Dict) -> List:
    return [v for v in dims.values() if isinstance(v, (int, float)) and v != 5]


# ── 成长曲线 ────────────────────────────────────────

def growth_curve() -> Dict:
    """追踪关键维度随时间的变化"""
    snapshots = []
    if not os.path.isdir(PROFILE_DIR):
        return {"snapshots": [], "message": "暂无历史画像数据"}

    for fn in sorted(os.listdir(PROFILE_DIR)):
        if not fn.endswith(".json") or fn == "profile.json":
            continue
        fpath = os.path.join(PROFILE_DIR, fn)
        with open(fpath) as f:
            p = json.load(f)
        dims = p.get("dimensions", {})
        snapshots.append({
            "date": fn.replace("profile_", "").replace(".json", ""),
            "score": p.get("overall_score", 0),
            "chase_high": _get_dim_score(dims, "chase_high"),
            "stop_loss": _get_dim_score(dims, "stop_loss"),
            "consistency_gap": _get_dim_score(dims, "consistency_gap"),
            "hold_period": _get_dim_score(dims, "hold_period"),
            "emotion_fragility": _get_dim_score(dims, "emotion_fragility"),
            "drawdown_tolerance": _get_dim_score(dims, "drawdown_tolerance"),
        })

    if len(snapshots) < 2:
        return {"snapshots": snapshots, "message": "至少需要2个月度快照才能生成成长曲线"}

    # 计算趋势
    first = snapshots[0]
    last = snapshots[-1]
    trends = {}
    for key in ["chase_high", "stop_loss", "consistency_gap", "hold_period", "emotion_fragility", "drawdown_tolerance"]:
        delta = last.get(key, 5) - first.get(key, 5)
        if delta >= 2:
            trends[key] = f"↑ 显著提升 (+{delta})"
        elif delta >= 0.5:
            trends[key] = f"↗ 轻微改善 (+{delta:.1f})"
        elif delta <= -2:
            trends[key] = f"↓ 显著下降 ({delta})"
        elif delta <= -0.5:
            trends[key] = f"↘ 轻微退步 ({delta:.1f})"
        else:
            trends[key] = f"→ 持平"

    return {
        "snapshots": snapshots,
        "total_snapshots": len(snapshots),
        "period": f"{first['date']} → {last['date']}",
        "trends": trends,
        "score_delta": last["score"] - first["score"],
        "improving": [k for k, v in trends.items() if "提升" in v or "改善" in v],
        "declining": [k for k, v in trends.items() if "下降" in v or "退步" in v],
    }


# ── 统一用户看板 ────────────────────────────────────

def user_dashboard(profile: Dict = None) -> Dict:
    """拉取用户完整数据看板"""
    if profile is None:
        profile_path = os.path.join(PROFILE_DIR, "profile.json")
        if not os.path.exists(profile_path):
            return {"error": "画像不存在，请先导入交割单"}
        with open(profile_path) as f:
            profile = json.load(f)

    tags = generate_tags(profile)
    maturity = assess_maturity(profile)
    growth = growth_curve()

    return {
        "profile": {
            "score": profile.get("overall_score", 0),
            "dimensions": len(profile.get("dimensions", {})),
            "trades": profile.get("trade_count", 0),
            "sources": profile.get("data_sources", ""),
        },
        "_raw_profile": profile,
        "identity": tags,
        "maturity": maturity,
        "growth": growth,
        "actions": [
            "看看我的画像",
            "我的交易标签是什么",
            "我的段位是多少",
            "我的成长曲线",
            "我的个人年鉴",
            "导出我的画像报告",
        ],
    }


def dashboard_text(d: Dict) -> str:
    p = d["profile"]
    t = d["identity"]
    m = d["maturity"]
    g = d["growth"]

    lines = [
        f"🧬 你的交易者看板",
        "─" * 40,
        f"画像分数: {p['score']:.1f}/100  |  段位: {m['emoji']} {m['name']} (Lv{m['level']})",
        f"一句话: {t['description']}",
        f"交易笔数: {p['trades']}  |  数据源: {p['sources']}",
        "",
        "🏷️ 行为标签:",
    ]
    for tag in t["tags"][:8]:
        lines.append(f"  {tag['label']} ({tag['category']})")

    if g.get("snapshots") and len(g["snapshots"]) >= 2:
        lines.append(f"\n📈 成长趋势 ({g.get('period', '')}):")
        lines.append(f"  总分变化: {g['score_delta']:+.1f}")
        for k, v in g.get("trends", {}).items():
            lines.append(f"  {k}: {v}")
    else:
        lines.append(f"\n📈 成长趋势: {g.get('message', '至少需要2个月度快照')}")

    lines.append(f"\n💡 {m['advice']}")

    # 成就系统
    ach = check_achievements(d.get("_raw_profile", {}))
    if ach["unlocked_count"] > 0:
        lines.append(f"\n🏆 成就: {ach['unlocked_count']}/{ach['total']} ({ach['progress_pct']}%)")
        for a in ach["unlocked"][:5]:
            lines.append(f"  ✅ {a['icon']} {a['name']} — {a['description']}")
        if len(ach["unlocked"]) > 5:
            lines.append(f"  ... 还有 {len(ach['unlocked'])-5} 个")
    locked_preview = [a for a in ach["locked"][:3]]
    if locked_preview:
        lines.append(f"  🔒 下一个: {locked_preview[0]['icon']} {locked_preview[0]['name']} — {locked_preview[0]['description']}")

    lines.append(f"\n你可以:")
    for a in d["actions"]:
        lines.append(f"  · {a}")
    return "\n".join(lines)


# ── 成就系统 ────────────────────────────────────────

ACHIEVEMENTS = {
    "first_stop_loss": {
        "name": "初次止损",
        "icon": "🛡️",
        "description": "止损纪律维度 > 30",
        "check": lambda p: _get_dim_score(p.get("dimensions", {}), "stop_loss") > 30,
    },
    "emotion_master": {
        "name": "情绪管理师",
        "icon": "🧊",
        "description": "情绪驱动系数降到 50 以下",
        "check": lambda p: _get_dim_score(p.get("dimensions", {}), "emotion_drive") < 50,
    },
    "consistency_hero": {
        "name": "知行合一",
        "icon": "🔮",
        "description": "知行合一度达到 70+",
        "check": lambda p: _get_dim_score(p.get("dimensions", {}), "consistency_gap") >= 70,
    },
    "hundred_trades": {
        "name": "百笔交易",
        "icon": "💯",
        "description": "累计交易 100 笔以上",
        "check": lambda p: p.get("trade_count", 0) >= 100,
    },
    "drawdown_survivor": {
        "name": "回撤幸存者",
        "icon": "💪",
        "description": "回撤容忍度提升到 60+",
        "check": lambda p: _get_dim_score(p.get("dimensions", {}), "drawdown_tolerance") >= 60,
    },
    "independent_thinker": {
        "name": "独立思考者",
        "icon": "🧠",
        "description": "信息依赖度降到 40 以下",
        "check": lambda p: _get_dim_score(p.get("dimensions", {}), "info_dependency") < 40,
    },
    "strict_risk": {
        "name": "风控达人",
        "icon": "🔒",
        "description": "风控执行力达到 70+",
        "check": lambda p: _get_dim_score(p.get("dimensions", {}), "risk_control") >= 70,
    },
    "calm_trader": {
        "name": "冷静交易者",
        "icon": "🧘",
        "description": "情绪脆弱度降到 40 以下",
        "check": lambda p: _get_dim_score(p.get("dimensions", {}), "emotion_fragility") < 40,
    },
}


def check_achievements(profile: Dict) -> Dict:
    """检查成就解锁状态"""
    unlocked = []
    locked = []
    for key, ach in ACHIEVEMENTS.items():
        entry = {"key": key, "name": ach["name"], "icon": ach["icon"],
                 "description": ach["description"], "unlocked": False}
        try:
            if ach["check"](profile):
                entry["unlocked"] = True
                unlocked.append(entry)
            else:
                locked.append(entry)
        except Exception:
            locked.append(entry)

    return {
        "unlocked": unlocked,
        "locked": locked,
        "total": len(ACHIEVEMENTS),
        "unlocked_count": len(unlocked),
        "progress_pct": round(len(unlocked) / max(len(ACHIEVEMENTS), 1) * 100),
    }


def progress_bar_cli(current: int, target: int, width: int = 30) -> str:
    """生成文本进度条"""
    ratio = min(1.0, current / max(target, 1))
    filled = int(width * ratio)
    bar = "█" * filled + "░" * (width - filled)
    return f"[{bar}] {current}/{target} ({int(ratio*100)}%)"


def check_level_up(old_identity: Dict, new_identity: Dict) -> Dict:
    """检查是否升级"""
    old_level = old_identity.get("maturity", {}).get("level", 1)
    new_level = new_identity.get("maturity", {}).get("level", 1)
    if new_level > old_level:
        return {
            "leveled_up": True,
            "old_level": old_level,
            "new_level": new_level,
            "new_name": new_identity.get("maturity", {}).get("name", ""),
            "message": f"LEVEL UP! {old_level} → {new_level}: {new_identity['maturity']['name']}",
        }
    return {"leveled_up": False}
