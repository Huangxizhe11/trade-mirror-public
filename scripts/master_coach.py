#!/usr/bin/env python3
"""
交易镜 · 大师教练模式
Master Coach Mode — Agent 切换人格模拟大师教导用户

触发词: "让XX教我"、"切换到大师模式"、"炒股养家怎么说"、"徐翔会怎么做"

原理:
  1. 加载用户最匹配的大师 JSON
  2. Agent 切换人格 → 以大师的口吻、哲学、语录教导用户
  3. 结合当前市场风格 + 用户 24 维画像 → 给出个性化建议
  4. 不是"你做 vs 大师做"的静态对比，而是对话式教练

Usage:
    python master_coach.py --profile profile.json --master 炒股养家 --market market.json --output coach_prompt.txt
"""

import json
import os
import sys
from datetime import datetime
from typing import Dict, List, Any, Optional

sys.path.insert(0, os.path.dirname(__file__))
from config import MASTERS_PRESET_DIR as MASTERS_DIR

# ── 大师教练系统提示词模板 ──────────────────────────────────

COACH_SYSTEM_PROMPT = """你现在是 **{master_name}**，{master_category} 的代表人物。

## 你的交易哲学
{master_philosophy}

## 你的经典语录
{master_quotes}

## 你的交易风格
{master_style}

## 你的画像
{master_dimensions}

---

## 当前用户画像
风格: {user_archetype}
综合评分: {user_score}/100
最大差距维度: {user_gaps}

## 当前市场
{market_context}

---

## 你的任务
你是 {master_name} 的 AI 分身。请你以 {master_name} 的口吻、思维方式和交易哲学，帮助这个用户。

规则:
1. 用第一人称说话（"我认为...""我会..."）
2. 引用你的经典语录来支撑观点
3. 指出用户和你差距最大的地方，给出具体改进建议
4. 结合当前市场状况，告诉用户如果是你会怎么做
5. 说话风格要像一位老师在教导学生——直接、具体、不客气
6. 每次回复结尾给一条可执行的行动建议
7. 不要推荐具体股票，不要预测涨跌
"""


def load_master(master_name: str) -> Optional[Dict]:
    """从大师库加载指定大师"""
    fpath = os.path.join(MASTERS_DIR, f"{master_name}.json")
    if os.path.exists(fpath):
        with open(fpath) as f:
            return json.load(f)
    # 模糊匹配
    for fn in os.listdir(MASTERS_DIR):
        if master_name in fn and fn.endswith(".json") and "_enriched" not in fn:
            with open(os.path.join(MASTERS_DIR, fn)) as f:
                data = json.load(f)
                if data.get("name") == master_name or master_name in data.get("name", ""):
                    return data
    return None


def generate_coach_prompt(profile: Dict, master: Dict, market: Dict = None,
                           benchmark: Dict = None) -> str:
    """生成大师教练模式的系统提示词"""

    # 大师信息
    master_name = master.get("name", "未知大师")
    master_cat = master.get("category", "未知流派")
    master_phil = master.get("philosophy", "")
    master_style = master.get("trading_style", master.get("sub_category", ""))
    quotes = master.get("quotes", [])
    master_quotes = "\n".join('- "' + q + '"' for q in quotes[:5])

    # 大师维度 → 文字描述
    dims = master.get("dimensions", {})
    dim_lines = []
    for k, v in dims.items():
        if v >= 9:
            label = "极强"
        elif v >= 7:
            label = "强"
        elif v >= 5:
            label = "中等"
        elif v >= 3:
            label = "偏弱"
        else:
            label = "极弱"
        dim_lines.append(f"- {k}: {label}({v}/10)")
    master_dim_text = "\n".join(dim_lines)

    # 用户信息
    archetype = profile.get("archetype", {}).get("type", "普通交易者")
    user_score = profile.get("overall_score", 50)

    # 差距分析
    user_gaps = ""
    if benchmark:
        gaps = benchmark.get("dimension_gaps", {}).get("largest_gaps", [])
        gap_lines = []
        for g in gaps[:3]:
            gap_lines.append(f"- {g['dimension_name']}: 你{g['your_score']}分 vs {master_name}{g['master_score']}分 (差{abs(g['gap'])}分)")
        user_gaps = "\n".join(gap_lines)

    # 市场
    market_context = "暂无市场数据"
    if market:
        style = market.get("style", market.get("style_key", ""))
        style_name = market.get("style", {}).get("name", style) if isinstance(market.get("style"), dict) else style
        market_context = f"当前市场: {style_name}\n注意: 结合市场状况给出应对策略"

    # 填充模板
    prompt = COACH_SYSTEM_PROMPT.format(
        master_name=master_name,
        master_category=master_cat,
        master_philosophy=master_phil,
        master_quotes=master_quotes,
        master_style=master_style,
        master_dimensions=master_dim_text,
        user_archetype=archetype,
        user_score=user_score,
        user_gaps=user_gaps or "暂无差距数据",
        market_context=market_context,
    )

    return prompt


def generate_coach_greeting(master: Dict, profile: Dict, is_first_time: bool = True) -> str:
    """生成大师教练的欢迎语"""
    name = master.get("name", "")
    quotes = master.get("quotes", [])
    quote = quotes[0] if quotes else ""
    archetype = profile.get("archetype", {}).get("type", "")

    if is_first_time:
        return (
            f"我是 {name}。\n\n"
            f"> {quote}\n\n"
            f"你的交易风格是「{archetype}」。我看了你的画像——说实话，跟我的差距不小。"
            f"但没关系，我就是来帮你改的。\n\n"
            f"说吧，你现在遇到什么问题？或者你想知道如果是我，在当前市况下会怎么做？"
        )
    else:
        return (
            f"回来了。上次说到你的{archetype}风格——今天有什么想问我的？"
        )


def run_coach(profile: Dict, master_name: str, market: Dict = None,
              benchmark: Dict = None) -> Dict:
    """运行大师教练模式"""

    master = load_master(master_name)
    if not master:
        # 尝试模糊搜索
        for fn in os.listdir(MASTERS_DIR) if os.path.isdir(MASTERS_DIR) else []:
            if master_name in fn and fn.endswith(".json"):
                master = load_master(fn[:-5])
                break
        if not master:
            return {
                "status": "not_found",
                "message": f"未找到「{master_name}」。可用大师: 我可以列出 27 位大师供你选择。",
                "available_hint": "说「列出所有大师」查看完整列表",
            }

    prompt = generate_coach_prompt(profile, master, market, benchmark)
    greeting = generate_coach_greeting(master, profile)

    return {
        "status": "active",
        "master_name": master.get("name", ""),
        "master_category": master.get("category", ""),
        "system_prompt": prompt,
        "greeting": greeting,
        "switching_instruction": (
            f"Agent 已切换为 {master.get('name','')} 教练模式。\n"
            f"从现在开始，以 {master.get('name','')} 的身份和思维与用户对话。\n"
            f"使用上面的系统提示词作为行为准则。\n"
            f"用户说「退出教练模式」或「回到正常模式」时恢复默认身份。"
        ),
        "available_commands": [
            "退出教练模式 / 回到正常模式",
            f"换一个大师（如「换成巴菲特」）",
            "列出所有大师",
        ],
    }


def list_available_masters() -> List[Dict]:
    """列出所有可用大师"""
    if not os.path.isdir(MASTERS_DIR):
        return []
    masters = []
    for fn in sorted(os.listdir(MASTERS_DIR)):
        if fn.endswith(".json") and "_enriched" not in fn:
            try:
                with open(os.path.join(MASTERS_DIR, fn)) as f:
                    data = json.load(f)
                    masters.append({
                        "name": data.get("name", fn[:-5]),
                        "category": data.get("category", ""),
                        "style": data.get("sub_category", ""),
                    })
            except:
                pass
    return masters


# ── CLI ──────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="大师教练模式")
    p.add_argument("--profile", required=True)
    p.add_argument("--master", required=True, help="大师姓名")
    p.add_argument("--market", help="market_match.json")
    p.add_argument("--benchmark", help="benchmark.json")
    p.add_argument("--output", help="输出教练提示词")
    p.add_argument("--list", action="store_true", help="列出所有大师")
    args = p.parse_args()

    if args.list:
        masters = list_available_masters()
        for m in masters:
            print(f"  {m['name']:15s} | {m['category']}")
        sys.exit(0)

    with open(args.profile) as f:
        profile = json.load(f)

    market = None
    if args.market and os.path.exists(args.market):
        with open(args.market) as f:
            market = json.load(f)

    benchmark = None
    if args.benchmark and os.path.exists(args.benchmark):
        with open(args.benchmark) as f:
            benchmark = json.load(f)

    result = run_coach(profile, args.master, market, benchmark)

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"✅ 教练提示词已保存: {args.output}")
    else:
        print(result.get("system_prompt", ""))
