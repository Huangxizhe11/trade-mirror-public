#!/usr/bin/env python3
"""
交易镜 · 每日晨报引擎 v2
Morning Briefing Engine — 实际拉取新闻 + 人格化推送

Agent 调用流程:
  1. 读用户画像 → 确定风格偏好 + 持仓股
  2. 调用 multi-search-engine Skill（16引擎全覆盖）→ 搜索相关关键词
  3. 调用 WeStock Data → 获取市场概况
  4. 调用 灵犀金融搜索 → 持仓股F10数据
  5. 调用 Earnings Tracker → 财报日历预警
  6. 基于24维人格 → 定制推送内容

Usage:
    python morning_briefing.py --profile profile.json --output briefing.json
"""

import json, os, sys, argparse
from datetime import datetime
from typing import Dict, List, Any, Optional

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def generate_news_queries(profile: Dict, portfolio: List[str] = None) -> Dict:
    """基于用户画像生成新闻搜索策略"""
    archetype = profile.get("archetype", {}).get("type", "")
    dims = profile.get("dimensions", {})
    chase = dims.get("chase_high", {}).get("score", 50)
    info_dep = dims.get("info_dependency", {}).get("score", 50)

    queries = {"portfolio": [], "market": [], "style": []}

    # 1. 持仓股相关
    if portfolio:
        queries["portfolio"] = [f"{s} 最新消息" for s in portfolio[:5]]

    # 2. 市场风格偏好
    if chase < 40:  # 追涨型 → 关注涨停相关
        queries["market"] = ["A股涨停板", "龙虎榜", "今日涨停个股", "连板股票"]
    elif chase > 60:  # 稳健型 → 关注基本面
        queries["market"] = ["A股大盘走势", "北向资金流向", "行业板块轮动", "高分红个股"]
    else:
        queries["market"] = ["A股今日行情", "市场热点", "资金流向"]

    # 3. 人格特化
    if "追涨" in archetype or "短线" in archetype:
        queries["style"] = ["短线操作技巧", "游资动向", "涨停板战法"]
    elif "稳健" in archetype or "价值" in archetype:
        queries["style"] = ["价值投资策略", "低估值蓝筹", "长期持有心得"]
    elif "情绪" in archetype:
        queries["style"] = ["交易心理学", "情绪控制方法", "止损纪律"]
    else:
        queries["style"] = ["A股投资策略", "交易技巧"]

    if info_dep < 40:  # 信息依赖型
        queries["style"].append("独立分析方法")

    return {
        "search_keywords": queries,
        "total_queries": sum(len(v) for v in queries.values()),
        "agent_instruction": (
            "请逐一调用 multi-search-engine Skill（16引擎）搜索以上关键词。\n"
            "每条搜索取前 3 条结果摘要。\n"
            "然后根据用户的24维画像筛选最相关的新闻——\n"
            f"用户是「{archetype}」，重点推送跟其风格匹配的内容。"
        ),
    }


def generate_portfolio_alerts(portfolio: List[str] = None) -> Dict:
    """生成持仓股预警指令"""
    if not portfolio:
        return {"has_alerts": False, "instruction": "用户暂无持仓数据，跳过财报预警"}

    return {
        "has_alerts": True,
        "stocks": portfolio[:5],
        "agent_instruction": (
            f"调用 Earnings Tracker Skill 查询以下股票的财报日历:\n"
            f"{', '.join(portfolio[:5])}\n"
            f"如有未来 7 天内发财报的，标注出来。"
        ),
    }


def generate_market_snapshot_queries() -> Dict:
    """生成市场快照查询指令"""
    return {
        "agent_instruction": (
            "调用 WeStock Data Skill 获取:\n"
            "1. 今日大盘指数（上证/深证/创业板）涨跌\n"
            "2. 昨日涨停板数量和溢价率\n"
            "3. 今日热点板块 Top 3\n"
            "4. 北向资金流向\n"
            "综合判断当前市场风格（动量/价值/退潮/题材/震荡/蓝筹）"
        ),
    }


# ── 晨报生成 ────────────────────────────────────────────────

def generate_morning_briefing(profile: Dict, market_data: Dict = None,
                               news_results: Dict = None,
                               portfolio: List[str] = None) -> Dict:
    """生成完整晨报（v2：含真实数据时渲染，无数据时生成搜索计划）"""
    dims = profile.get("dimensions", {})
    archetype = profile.get("archetype", {}).get("type", "普通交易者")
    today = datetime.now().strftime("%Y-%m-%d %A")

    briefing = {
        "date": today,
        "greeting": _greeting(),
        "sections": [],
    }

    # Section 1: 市场快照
    market_section = _build_market_section(archetype, dims, market_data)
    briefing["sections"].append(market_section)

    # Section 2: 持仓动态
    if news_results and portfolio:
        briefing["sections"].append(_build_portfolio_news_section(news_results, portfolio))
    else:
        briefing["sections"].append({
            "title": "📋 持仓动态",
            "needs_data": True,
            "agent_task": generate_portfolio_alerts(portfolio),
        })

    # Section 3: 个性化提醒
    briefing["sections"].append(_build_personality_section(archetype, dims))

    # Section 4: 相关资讯
    news_queries = generate_news_queries(profile, portfolio)
    briefing["sections"].append({
        "title": "📰 今日为你精选的资讯",
        "needs_data": True,
        "agent_task": news_queries,
    })

    # Section 5: 停手信号（最后判断）
    ss = _quick_stop_signal(dims, archetype, market_data)
    if ss["triggered"]:
        briefing["sections"].append({
            "title": "⛔ 停手提醒",
            "content": ss["reasons"],
            "advice": "建议多看少动，降低仓位至 30% 以下",
        })

    briefing["push_text"] = _push_text(briefing, ss)

    return briefing


def _greeting():
    h = datetime.now().hour
    if h < 9: return "早上好"
    if h < 12: return "上午好"
    return "中午好"


def _build_market_section(archetype, dims, market_data):
    if market_data:
        s = market_data.get("style", market_data.get("style_key", ""))
        name = {"momentum":"动量轮动","value":"价值回归","retreat":"退潮防御",
                "theme":"题材炒作","choppy":"震荡横盘","blue_chip":"大盘蓝筹"}.get(s, s)
        return {"title": f"📈 今日市场 · {name}", "content": [f"判断: {name}"] + market_data.get("signals", [])[:3]}

    chase = dims.get("chase_high", {}).get("score", 50)
    return {
        "title": "📈 市场概况（待获取实时数据）",
        "needs_data": True,
        "agent_task": generate_market_snapshot_queries(),
    }


def _build_portfolio_news_section(news, portfolio):
    items = []
    for s in portfolio[:3]:
        if s in news:
            items.append(f"• {s}: {news[s][:80]}...")
    return {"title": "📋 你的持仓动态", "content": items or ["暂无相关新闻"]}


def _build_personality_section(archetype, dims):
    tips = {
        "超短线猎手": ["快进快出——盯住最强板块，不追杂毛", "单票不超过30%，日内亏3%就停"],
        "追涨敢死队": ["⚠️ 涨停板前问自己：确认龙头了吗？封单够吗？板块联动吗？", "炒股养家：打板的核心不是追，是等"],
        "稳健基本面派": ["不看分时图，关注日线级别趋势", "段永平：买股票就是买公司"],
        "情绪化交易者": ["⚠️ 设3条铁律：不止损不操作、不追涨不操作、连续亏2笔停手", "巴菲特：别人贪婪时我恐惧"],
        "知行不一型": ["🔮 你说过要止损但没做到——今天试试下单前写一句纪律", "缩小知行差距：把纪律写纸上，交易前看一遍"],
        "赌博型交易者": ["🚨 今天最多操作2笔，亏损超5%立刻停手", "徐翔铁律：亏损超10%无条件斩仓"],
        "回撤恐慌型": ["跌了别急着割——先看是不是正常波动", "巴菲特：市场短期是投票机，长期是称重机"],
        "信息依赖型": ["📡 听完别人推荐后自己研究10分钟再决定", "炒股养家：赚钱效应在哪我就在哪——不是消息在哪我就在哪"],
    }.get(archetype, ["今天开盘前花2分钟看昨晚美股走势", "纪律比感觉重要"])

    sl = dims.get("stop_loss", {}).get("score", 50)
    chase = dims.get("chase_high", {}).get("score", 50)
    extra = []
    if sl < 35: extra.append("⚠️ 止损是你最大短板——今天每笔交易先设止损线")
    if chase < 35: extra.append("⚠️ 追涨倾向明显——涨停板前三思")
    return {"title": "🧬 今日个性化提醒", "content": tips[:2] + extra}


def _quick_stop_signal(dims, archetype, market_data):
    sl = dims.get("stop_loss", {}).get("score", 50)
    chase = dims.get("chase_high", {}).get("score", 50)
    style = ""
    if market_data:
        style = market_data.get("style_key", market_data.get("style", ""))

    triggered = False
    reasons = []
    if style == "retreat" and archetype in ["超短线猎手","追涨敢死队","赌博型交易者"]:
        triggered = True; reasons.append("退潮期不适合你的短线风格")
    if style == "retreat" and sl < 40:
        triggered = True; reasons.append("你的止损纪律不足，退潮期容易大亏")
    return {"triggered": triggered, "reasons": reasons}


def _push_text(briefing, ss):
    parts = [_greeting() + "！"]
    for s in briefing["sections"]:
        if "🧬" in s.get("title", ""):
            tips = s.get("content", [])
            if tips: parts.append(tips[0])
            break
    parts.append("晨报已生成。")
    if ss["triggered"]:
        parts.append("⛔ 今日退潮，建议休息。")
    return " ".join(parts)


# ── CLI ──────────────────────────────────────────────────────

if __name__ == "__main__":
    p = argparse.ArgumentParser(description="每日晨报引擎 v2")
    p.add_argument("--profile", required=True)
    p.add_argument("--portfolio")
    p.add_argument("--market")
    p.add_argument("--news")
    p.add_argument("--output")
    args = p.parse_args()

    with open(args.profile) as f: profile = json.load(f)
    portfolio = None
    if args.portfolio and os.path.exists(args.portfolio):
        with open(args.portfolio) as f:
            data = json.load(f)
            portfolio = data.get("stocks", data) if isinstance(data, dict) else data
    market = None
    if args.market and os.path.exists(args.market):
        with open(args.market) as f: market = json.load(f)
    news = None
    if args.news and os.path.exists(args.news):
        with open(args.news) as f: news = json.load(f)

    briefing = generate_morning_briefing(profile, market, news, portfolio)

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w") as f:
            json.dump(briefing, f, ensure_ascii=False, indent=2)
        print(f"✅ {args.output}")
    else:
        import argparse
        print(json.dumps(briefing, ensure_ascii=False, indent=2))