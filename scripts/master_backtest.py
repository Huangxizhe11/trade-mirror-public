#!/usr/bin/env python3
"""
TradeMirror · 大师数字人引擎 v5
每个大师的 JSON 档就是提示词。WorkBuddy Agent 直接读档问 LLM。
"""

import json, os, sys
from datetime import datetime
from typing import Dict, List, Any, Optional

sys.path.insert(0, os.path.dirname(__file__))
from config import MASTERS_PRESET_DIR as MASTERS_DIR, MASTERS_CUSTOM_DIR as CUSTOM_DIR, ACCOUNTS_DIR, PROFILE_DIR, PROJECT_ROOT


# ── 核心：从 JSON 档读取大师人格提示词 ─────────────

def load_master(name: str) -> Dict:
    """加载一位大师的完整档案"""
    for d in [CUSTOM_DIR, MASTERS_DIR]:
        path = os.path.join(d, f"{name}.json")
        if os.path.exists(path):
            with open(path) as f:
                return json.load(f)
    return {}

def load_all_masters() -> List[Dict]:
    """加载全部大师"""
    masters = []
    for d in [MASTERS_DIR, CUSTOM_DIR]:
        if not os.path.isdir(d): continue
        for fn in sorted(os.listdir(d)):
            if not fn.endswith('.json') or 'enriched' in fn or 'index' in fn: continue
            with open(os.path.join(d, fn)) as f:
                masters.append(json.load(f))
    return masters

def master_system_prompt(name: str) -> str:
    """从大师 JSON 生成 Agent 系统提示词——切换人格时用"""
    m = load_master(name)
    if not m: return f"你是{name}。用第一人称回答，基于你的交易哲学给出建议。"
    
    dims = m.get("dimensions", {})
    dim_lines = []
    dim_labels = {"追涨倾向":"追高", "持仓周期":"长线", "止损纪律":"止损", "情绪控制":"冷静",
                  "仓位管理":"集中", "交易频率":"低频", "回撤容忍度":"扛回撤"}
    for k, v in dims.items():
        if isinstance(v, (int, float)):
            bar = "█" * (v//2) + "░" * (5 - v//2)
            label = dim_labels.get(k, k)
            dim_lines.append(f"  {label}: {bar} {v}/10")
    
    quotes = m.get("quotes", [])[:3]
    tools = ["WeStock Data"]
    if m.get("category", "").find("价值") >= 0 or dims.get("追涨倾向", 5) <= 4:
        tools.append("灵犀金融搜索")
    if dims.get("追涨倾向", 5) >= 7:
        tools.append("multi-search-engine")
    
    return (
        f"你是{m['name']}。{m.get('category', '')}交易者。\n"
        f"{m.get('philosophy', '')}\n\n"
        f"交易人格: {m.get('trading_style', '')}\n"
        f"维度:\n" + "\n".join(dim_lines) + "\n\n"
        f"信条:\n" + "\n".join(f"  · {q}" for q in quotes) + "\n\n"
        f"规则:\n"
        f"  1. 用第一人称\"我\"说话，保持{m['name']}的语气和思维。\n"
        f"  2. 建议来自你的投资哲学，不是通用建议。\n"
        f"  3. 用户违背你的理念时，温和指出并教他你的方法。\n"
        f"  4. 只教你的方法，不评价其他流派。\n\n"
        f"可用工具: {', '.join(tools)}"
    )


def persona_prompt(name: str) -> str:
    """圆桌会用：简短人格提示词"""
    return master_system_prompt(name).split("规则:")[0].strip()

def market_question(market_style: str, prices: Dict = None, account: Dict = None) -> str:
    """生成市场问题——把当前数据转成自然语言"""
    q = f"当前市场：{market_style}。\n"
    
    if prices:
        q += "今日行情：\n"
        for code, bars in list(prices.items())[:5]:
            if bars:
                first, last = bars[0].get("close", 0), bars[-1].get("close", 0)
                q += f"  {code}: {first}→{last} ({((last-first)/first*100):+.1f}%)\n"
    
    if account and account.get("positions"):
        q += "你的持仓：\n"
        for code, pos in account["positions"].items():
            q += f"  {code}: {pos['qty']}股, 成本{pos['avg_price']}\n"
        q += f"现金：¥{account.get('cash',0):,.0f}\n"
    else:
        q += "空仓。\n"
    
    q += "\n请以第一人称回答：你对当前市场怎么看？今天会买卖什么？为什么？"
    return q


# ── 工作流：遍历大师，逐个问 LLM ─────────────────

def master_roundtable(market_style: str, prices: Dict = None) -> List[Dict]:
    """大师圆桌会——每位大师拿到同一份市场数据，各自回答"""
    masters = load_all_masters()
    agenda = []
    
    for m in masters:
        name = m["name"]
        persona = persona_prompt(name)
        question = market_question(market_style, prices)
        
        agenda.append({
            "name": name,
            "persona": persona,
            "question": question,
            "agent_task": (
                f"你现在是{name}。\n\n{persona}\n\n{question}"
            ),
        })
    
    return agenda


# ── 账户管理 ───────────────────────────────────

class MasterAccount:
    def __init__(self, name, initial_cash=100000):
        self.name = name; self.cash = initial_cash; self.initial_cash = initial_cash
        self.positions = {}; self.trade_log = []
    def buy(self, stock, price, qty, date, reason=""):
        cost = price * qty * 1.001
        if cost > self.cash: return None
        self.cash -= cost
        if stock in self.positions:
            old = self.positions[stock]
            old["avg_price"] = (old["avg_price"]*old["qty"] + price*qty) / (old["qty"]+qty)
            old["qty"] += qty
        else:
            self.positions[stock] = {"qty": qty, "avg_price": price, "buy_date": date}
        self.trade_log.append({"date":date,"act":"BUY","stock":stock,"price":price,"qty":qty,"reason":reason})
        return self.trade_log[-1]
    def sell(self, stock, price, qty, date, reason=""):
        if stock not in self.positions: return None
        qty = min(qty, self.positions[stock]["qty"])
        self.cash += price * qty * 0.999
        self.positions[stock]["qty"] -= qty
        if self.positions[stock]["qty"] == 0: del self.positions[stock]
        self.trade_log.append({"date":date,"act":"SELL","stock":stock,"price":price,"qty":qty,"reason":reason})
        return self.trade_log[-1]
    def to_dict(self):
        return {"name":self.name,"cash":round(self.cash,2),"positions":self.positions,"total_trades":len(self.trade_log)}
    @classmethod
    def load(cls, name):
        path = os.path.join(ACCOUNTS_DIR, f"{name}_account.json")
        if os.path.exists(path):
            with open(path) as f: d = json.load(f)
            a = cls(name, d.get("initial_cash",100000))
            a.cash = d.get("cash",a.initial_cash); a.positions = d.get("positions",{})
            a.trade_log = d.get("trade_log",[]); return a
        return cls(name)
    def save(self):
        with open(os.path.join(ACCOUNTS_DIR, f"{self.name}_account.json"),"w") as f:
            json.dump({"name":self.name,"cash":round(self.cash,2),"initial_cash":self.initial_cash,
                       "positions":self.positions,"trade_log":self.trade_log}, f, ensure_ascii=False, indent=2)


# ── 镜子人对比引擎 ──────────────────────────────────

def mirror_vs_user(profile: Dict, trades: List[Dict], market_data: Dict = None) -> Dict:
    """
    对比镜子人预判 vs 用户实际操作。
    镜子人 = 用户的 AI 分身，行为由 24 维画像驱动。
    当用户行为偏离自身画像预测时，产生"偏差"。
    """
    dims = profile.get("dimensions", {})

    def _s(key, default=50):
        d = dims.get(key, default)
        return d.get("score", default) if isinstance(d, dict) else (d if isinstance(d, (int, float)) else default)

    chase = _s("chase_high")
    stop = _s("stop_loss")
    emotion = _s("emotion_drive")
    consistency = _s("consistency_gap")
    info_dep = _s("info_dependency")
    hold = _s("hold_period")

    mirror_actions = []
    divergence_count = 0
    total_analyzed = 0
    divergence_dims = set()

    for t in trades[-20:]:  # 分析最近 20 笔
        if t.get("direction") != "buy":
            continue
        total_analyzed += 1
        reason = t.get("reason", "")
        emotion_tag = t.get("emotion_tag", "")
        price = t.get("price", 0)
        name = t.get("stock_name", t.get("stock_code", "?"))

        # 镜子人预判：基于画像分数推导
        mirror_would = "观望"
        you_did = f"买入 {name}"
        scene = f"看到 {name}"
        divergence = False

        # 追涨场景
        if emotion_tag in ("冲动", "兴奋") and chase < 40:
            mirror_would = "克制不追"
            divergence = True
            divergence_dims.add("chase_high")
        elif emotion_tag in ("冲动", "兴奋") and chase >= 60:
            mirror_would = "也会追入"
            # 镜子人和用户一致，不算偏差

        # 信息依赖场景
        if any(kw in reason for kw in ["群", "朋友", "推荐", "听说", "大佬"]):
            if info_dep < 40:
                mirror_would = "不跟风，自己研究"
                divergence = True
                divergence_dims.add("info_dependency")
            elif info_dep >= 60:
                mirror_would = "也会跟风买入"

        # 情绪驱动场景
        if emotion_tag in ("恐慌", "焦虑", "后悔"):
            if emotion < 40:
                mirror_would = "冷静等待"
                divergence = True
                divergence_dims.add("emotion_drive")

        # 如果没有触发任何规则，基于综合判断
        if mirror_would == "观望":
            if consistency >= 60 and reason and reason not in ("", "感觉", "看好"):
                mirror_would = "也会买入（有理由）"
            elif consistency < 40:
                mirror_would = "也会冲动买入"
            else:
                mirror_would = "会先研究再决定"

        if divergence:
            divergence_count += 1

        mirror_actions.append({
            "scene": scene,
            "mirror_would": mirror_would,
            "you_did": you_did,
            "reason": reason,
            "divergence": divergence,
        })

    divergence_score = round(divergence_count / max(total_analyzed, 1) * 100)

    # 生成摘要
    if divergence_score < 20:
        summary = "你和镜子人高度一致——你的交易行为符合自身画像。"
    elif divergence_score < 50:
        summary = f"你和镜子人有 {divergence_score}% 的偏差——偶尔偏离自己的模式。主要偏差维度：{'、'.join(divergence_dims) if divergence_dims else '综合'}。"
    else:
        summary = f"你和镜子人偏差很大（{divergence_score}%）——你的实际操作和自身画像预测不符，说明你可能在改变风格或情绪化交易。"

    return {
        "mirror_actions": mirror_actions,
        "divergence_score": divergence_score,
        "divergence_dimensions": list(divergence_dims),
        "total_analyzed": total_analyzed,
        "summary": summary,
    }


# ── 大师圆桌会摘要 ──────────────────────────────────

# 市场风格 → 大师态度推导规则
_MARKET_STANCE_RULES = {
    "momentum": {"追涨倾向": (7, "看多"), "止损纪律": (7, "谨慎"), "持仓周期": (3, "看多")},
    "value": {"持仓周期": (8, "看多"), "追涨倾向": (3, "看多"), "情绪控制": (8, "看多")},
    "retreat": {"止损纪律": (8, "看空"), "情绪控制": (8, "谨慎"), "追涨倾向": (3, "看空")},
    "theme": {"追涨倾向": (7, "看多"), "止损纪律": (6, "谨慎"), "交易频率": (7, "看多")},
    "choppy": {"止损纪律": (7, "谨慎"), "持仓周期": (5, "中性"), "交易频率": (3, "中性")},
    "blue_chip": {"持仓周期": (8, "看多"), "追涨倾向": (3, "看多"), "仓位管理": (7, "看多")},
}

def roundtable_summary(market_style: str, prices: Dict = None, top_n: int = 5) -> Dict:
    """
    大师圆桌会摘要——每位大师给出一句话观点。
    不需要 LLM，从大师 JSON 的 philosophy + scene_examples 推导。
    """
    masters = load_all_masters()
    if not masters:
        return {"error": "大师库为空", "opinions": [], "consensus": "无数据"}

    # 确定市场风格 key
    style_key = market_style.lower().replace("市", "").replace(" ", "_")
    for key in _MARKET_STANCE_RULES:
        if key in style_key:
            style_key = key
            break
    if style_key not in _MARKET_STANCE_RULES:
        style_key = "retreat"  # 默认退潮

    opinions = []
    stance_counts = {"看多": 0, "看空": 0, "谨慎": 0, "中性": 0}

    for m in masters[:top_n]:
        name = m.get("name", "未知")
        dims = m.get("dimensions", {})
        philosophy = m.get("philosophy", "")
        scene = m.get("scene_examples", {})
        quotes = m.get("quotes", [])

        # 基于维度分数推导态度
        stance = "中性"
        opinion = ""

        rules = _MARKET_STANCE_RULES.get(style_key, {})
        for dim_name, (threshold, target_stance) in rules.items():
            score = dims.get(dim_name, 5)
            if dim_name in ("止损纪律", "情绪控制", "仓位管理", "交易频率"):
                if score >= threshold:
                    stance = target_stance
                    break
            else:
                if score >= threshold:
                    stance = target_stance
                    break

        # 生成观点：优先用 scene_examples，否则用 philosophy
        style_label = {"momentum": "动量市", "value": "价值市", "retreat": "退潮期",
                       "theme": "题材市", "choppy": "震荡市", "blue_chip": "蓝筹市"}.get(style_key, market_style)

        if scene:
            # 找最相关的场景
            for scene_key, scene_text in list(scene.items())[:1]:
                opinion = f"在{style_label}，{scene_text[:60]}"
                break

        if not opinion:
            if quotes:
                opinion = f"{quotes[0][:50]}。当前{style_label}，我的策略不变。"
            else:
                opinion = f"当前{style_label}，{philosophy[:40]}。"

        stance_counts[stance] = stance_counts.get(stance, 0) + 1
        opinions.append({
            "name": name,
            "category": m.get("category", ""),
            "opinion": opinion,
            "stance": stance,
            "key_quote": quotes[0] if quotes else "",
        })

    # 共识判断
    max_stance = max(stance_counts, key=stance_counts.get)
    if stance_counts[max_stance] >= len(opinions) * 0.6:
        consensus = f"多数大师{max_stance}（{stance_counts[max_stance]}/{len(opinions)}）"
    else:
        consensus = f"大师分歧明显：看多{stance_counts['看多']}、看空{stance_counts['看空']}、谨慎{stance_counts['谨慎']}、中性{stance_counts['中性']}"

    # 格式化会议纪要
    lines = [f"=== 大师圆桌会 · {market_style} ===\n"]
    for o in opinions:
        icon = {"看多": "🟢", "看空": "🔴", "谨慎": "🟡", "中性": "⚪"}.get(o["stance"], "⚪")
        lines.append(f"  {icon} {o['name']}（{o['category']}）: {o['opinion']}")
    lines.append(f"\n📊 共识: {consensus}")

    return {
        "market_style": market_style,
        "masters_consulted": len(opinions),
        "opinions": opinions,
        "consensus": consensus,
        "summary": "\n".join(lines),
    }


# ── CLI ─────────────────────────────────────────
if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--persona", help="查看大师人格提示词")
    p.add_argument("--roundtable", action="store_true", help="生成大师圆桌会")
    p.add_argument("--market", default="退潮防御", help="市场风格")
    args = p.parse_args()
    
    if args.persona:
        print(persona_prompt(args.persona))
    elif args.roundtable:
        agenda = master_roundtable(args.market)
        for a in agenda[:5]:
            print(f"\n{'='*50}")
            print(f"🎤 {a['name']}")
            print(a['agent_task'][:400])


# ── 镜子人档案生成 ──────────────────────────────────

def build_mirror_profile(profile_path: str = None) -> Dict:
    """从用户画像生成镜子人 JSON 档案——每次画像更新后自动运行"""
    if profile_path is None:
        profile_path = os.path.join(PROFILE_DIR, "profile.json")
    
    if not os.path.exists(profile_path):
        return {"error": "画像文件不存在，请先导入交割单"}
    
    with open(profile_path) as f:
        profile = json.load(f)
    
    dims = profile.get("dimensions", {})

    # v22 兼容访问: 维度值格式为 {"name":"...", "score":93, ...}
    def _s(key, default=5):
        d = dims.get(key, default)
        return d.get("score", default) if isinstance(d, dict) else (d if isinstance(d, (int, float)) else default)

    chase = _s("chase_high")
    hold = _s("hold_period")
    stop = _s("stop_loss")
    emotion = _s("emotion_fragility")
    info = _s("info_dependency")
    consistency = _s("consistency_gap")
    
    style = []
    if chase >= 70: style.append("偏好追涨")
    elif chase <= 30: style.append("偏好低吸")
    else: style.append("择时中性")
    if hold >= 70: style.append("耐心长线")
    elif hold <= 30: style.append("短线换手")
    if stop >= 70: style.append("止损果断")
    elif stop <= 30: style.append("不止损扛单")
    if consistency >= 70: style.append("执行力强")

    philosophy = "你的交易人格——不管对错，这是你的模式。"
    if chase >= 70 and emotion >= 70:
        philosophy = "看到机会就冲，亏了会慌，赚了更兴奋——情绪驱动的交易者。"
    elif chase <= 30 and consistency >= 70:
        philosophy = "冷静出手，等到就执行。不是最聪明，但最守纪律。"
    elif info >= 70:
        philosophy = "需要看很多信息才敢出手，容易被外界带着走。"
    
    mirror = {
        "name": "镜子人",
        "category": "你的AI镜像",
        "philosophy": philosophy,
        "trading_style": "、".join(style),
        "dimensions": dims,
        "quotes": [
            f"追涨{chase} 持仓{hold} 止损{stop} 情绪{emotion} 信息{info} 知行{consistency}（满分100）",
            "镜子只照出你是谁，不评价对错。这不是评测，是描述。",
        ],
    }
    
    os.makedirs(CUSTOM_DIR, exist_ok=True)
    with open(os.path.join(CUSTOM_DIR, "镜子人.json"), "w") as f:
        json.dump(mirror, f, ensure_ascii=False, indent=2)
    
    return mirror
