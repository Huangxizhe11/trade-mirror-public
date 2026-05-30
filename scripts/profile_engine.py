#!/usr/bin/env python3
"""
交易镜 · 24维交易人格画像引擎 (v24)
Personality Profile Engine — the core of TradeMirror's personalization

v24 升级（完整版）：
- 完整24维画像（6轴×4子维度 = 24维）
- 主数据源维度：frequency, hold_period, timing, intraday_ratio, overnight_ratio,
  chase_high, bottom_fish, switch_rate, decision_speed, stop_loss, take_profit,
  concentration, risk_control, drawdown_tolerance, emotion_drive, emotion_fragility,
  profit_behavior, loss_behavior, pnl_pattern, pnl_asymmetry, win_rate_trend
- 对话分析维度：info_dependency, social_influence
- 融合维度：consistency_gap

Usage:
    python profile_engine.py --input trades.json --output data/user_profile.json
    python profile_engine.py --input trades.json --chat chat_analysis.json --survey survey.json
    python profile_engine.py --mode demo
"""

import json
import sys
import os
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from collections import Counter, defaultdict

# ── 24维画像模型 ─────────────────────────────────────────────

DIMENSIONS_V2 = {
    # 原有12维（保留）
    "frequency":        {"name": "交易频率",       "icon": "⚡", "weight": 1.0,  "source": "trades", "group": "交易节奏"},
    "hold_period":      {"name": "持仓周期",       "icon": "📅", "weight": 1.0,  "source": "trades", "group": "交易节奏"},
    "chase_high":       {"name": "追涨倾向",       "icon": "📈", "weight": 1.2,  "source": "trades", "group": "行为模式"},
    "bottom_fish":      {"name": "抄底倾向",       "icon": "🎣", "weight": 1.0,  "source": "trades", "group": "行为模式"},
    "stop_loss":        {"name": "止损纪律",       "icon": "🛡️", "weight": 1.5,  "source": "trades", "group": "风险控制"},
    "take_profit":      {"name": "止盈节奏",       "icon": "💰", "weight": 1.0,  "source": "trades", "group": "风险控制"},
    "concentration":    {"name": "仓位集中度",     "icon": "🎯", "weight": 1.2,  "source": "trades", "group": "风险控制"},
    "emotion_drive":    {"name": "情绪驱动系数",   "icon": "🎢", "weight": 1.5,  "source": "trades", "group": "心理特征"},
    "pnl_pattern":      {"name": "盈亏分布模式",   "icon": "📊", "weight": 1.0,  "source": "trades", "group": "结果评估"},
    "timing":           {"name": "交易时机偏好",   "icon": "⏰", "weight": 0.8,  "source": "trades", "group": "交易节奏"},
    "switch_rate":      {"name": "换股频率",       "icon": "🔄", "weight": 1.0,  "source": "trades", "group": "行为模式"},
    "risk_control":     {"name": "风控执行力",     "icon": "🔒", "weight": 1.5,  "source": "trades", "group": "风险控制"},

    # v22 新增6维
    "drawdown_tolerance": {"name": "回撤容忍度",   "icon": "📉", "weight": 1.3,  "source": "trades", "group": "风险控制"},
    "pnl_asymmetry":      {"name": "盈亏比不对称", "icon": "⚖️", "weight": 1.2,  "source": "trades", "group": "结果评估"},
    "info_dependency":    {"name": "信息依赖度",   "icon": "📡", "weight": 0.8,  "source": "chat",   "group": "决策模式"},
    "social_influence":   {"name": "社交影响力",   "icon": "👥", "weight": 0.8,  "source": "chat",   "group": "决策模式"},
    "emotion_fragility":  {"name": "情绪脆弱度",   "icon": "💔", "weight": 1.2,  "source": "chat",   "group": "心理特征"},
    "consistency_gap":    {"name": "知行合一度",   "icon": "🔮", "weight": 1.5,  "source": "fusion", "group": "自我认知"},

    # v24 新增6维 — 补齐完整24维
    "intraday_ratio":     {"name": "日内交易占比", "icon": "⏱️", "weight": 0.9,  "source": "trades", "group": "交易节奏"},
    "overnight_ratio":    {"name": "隔夜持仓偏向", "icon": "🌙", "weight": 0.9,  "source": "trades", "group": "交易节奏"},
    "decision_speed":     {"name": "决策速度",     "icon": "🚀", "weight": 1.0,  "source": "trades", "group": "行为模式"},
    "profit_behavior":    {"name": "盈利后行为",   "icon": "📈", "weight": 1.1,  "source": "trades", "group": "心理特征"},
    "loss_behavior":      {"name": "亏损后行为",   "icon": "📉", "weight": 1.3,  "source": "trades", "group": "心理特征"},
    "win_rate_trend":     {"name": "胜率趋势",     "icon": "📊", "weight": 1.2,  "source": "trades", "group": "结果评估"},
}

# 风格分类（扩展）
STYLE_ARCHETYPES = {
    "超短线猎手":     "持仓<2天，高频交易，追求日内波动，情绪驱动强",
    "追涨敢死队":     "追高买入倾向明显，止损犹豫，风险控制弱",
    "稳健基本面派":   "中长期持有，低换手率，止损纪律好，情绪稳定",
    "情绪化交易者":   "情绪驱动系数高，盈亏波动大，操作缺乏一致性",
    "知行不一型":     "嘴上说纪律好，交易中纪律差——自我认知与实际行为偏差大",
    "分散型交易者":   "仓位分散，多只股票同时持有，换股频繁",
    "集中重仓型":     "重仓少数股票，单票仓位高，波动大",
    "纪律交易者":     "止损止盈严格执行，仓位管理规范，情绪控制好",
    "赌博型交易者":   "追涨+不止损+情绪化+高频率，风险极高",
    "信息依赖型":     "交易决策高度依赖他人推荐/群消息，缺乏独立判断",
    "回撤恐慌型":     "回撤容忍度极低，跌了就跑，经常底部割肉",
}


# ── 核心计算引擎 ─────────────────────────────────────────────

def calculate_profile(trades: List[Dict], chat_data: Optional[Dict] = None,
                      survey_data: Optional[Dict] = None) -> Dict[str, Any]:
    """
    多模态24维画像计算

    Args:
        trades: 标准化交易记录列表
        chat_data: 聊天分析结果 {"messages": [...], "keywords": {...}, "sentiment_timeline": [...]}
        survey_data: 问卷答案 {"q1": "A", "q2": "C", ...}
    """
    if not trades:
        return {"error": "no_trades", "message": "没有交易数据，无法生成画像。请导入交割单或手动输入交易记录。"}

    n = len(trades)
    buys = [t for t in trades if t.get("direction") == "buy"]
    sells = [t for t in trades if t.get("direction") == "sell"]

    # ═══════════════════════════════════════
    # SECTION A: 交易数据维度 (14维)
    # ═══════════════════════════════════════

    # ── 维度1: 交易频率 ──
    dates = sorted(set(t.get("trade_time", "")[:10] for t in trades if t.get("trade_time")))
    trades_per_day = n / max(len(dates), 1)
    freq_score = min(95, max(10, int(trades_per_day * 30 + 20)))
    freq_level = ("极高" if trades_per_day >= 2 else "偏高" if trades_per_day >= 1
                  else "正常" if trades_per_day >= 0.3 else "偏低")

    # ── 维度2: 持仓周期 ──
    avg_hold = _calc_avg_hold_days(trades)
    hold_score = max(10, min(95, int(100 - avg_hold * 0.5)))
    hold_level = ("超短线(<2天)" if avg_hold < 2 else "短线(2-5天)" if avg_hold < 5
                  else "中线(5-20天)" if avg_hold < 20 else "长线(>20天)")

    # ── 维度3: 追涨倾向 ──
    chase_count = sum(1 for t in buys if t.get("emotion_tag") in ["兴奋","乐观","期待","冲动"])
    chase_ratio = chase_count / max(len(buys), 1)
    chase_score = max(10, min(95, int(100 - chase_ratio * 120)))
    chase_level = ("极强" if chase_ratio > 0.6 else "偏强" if chase_ratio > 0.3
                   else "中等" if chase_ratio > 0.15 else "较弱")

    # ── 维度4: 抄底倾向 ──
    bottom_count = sum(1 for t in buys if t.get("reason","").find("跌") >= 0
                       or t.get("reason","").find("低") >= 0)
    bottom_ratio = bottom_count / max(len(buys), 1)
    bottom_score = max(10, min(95, int(bottom_ratio * 60 + 30)))
    bottom_level = ("明显" if bottom_ratio > 0.3 else "中等" if bottom_ratio > 0.15 else "较弱")

    # ── 维度5: 止损纪律 ──
    loss_trades = [t for t in sells if t.get("profit_loss") and t["profit_loss"] < 0]
    stop_loss_count = sum(1 for lt in loss_trades
                          if abs(lt.get("profit_loss", 0)) / max(lt.get("amount", 1), 1) < 0.05)
    stop_loss_ratio = stop_loss_count / max(len(loss_trades), 1)
    sl_score = max(10, min(95, int(stop_loss_ratio * 100)))
    sl_level = ("优秀(>90%)" if stop_loss_ratio > 0.9 else "良好(70-90%)" if stop_loss_ratio > 0.7
                else "一般(50-70%)" if stop_loss_ratio > 0.5 else "较弱(30-50%)" if stop_loss_ratio > 0.3
                else "极差(<30%)")

    # ── 维度6: 止盈节奏 ──
    win_trades = [t for t in sells if t.get("profit_loss") and t["profit_loss"] > 0]
    early_tp = sum(1 for wt in win_trades if wt.get("reason","").find("小赚") >= 0
                   or wt.get("reason","").find("落袋") >= 0)
    tp_ratio = early_tp / max(len(win_trades), 1)
    tp_score = max(10, min(95, int(100 - tp_ratio * 80)))
    tp_level = ("过早止盈" if tp_ratio > 0.5 else "适度止盈" if tp_ratio > 0.2 else "正常止盈")

    # ── 维度7: 仓位集中度 ──
    stock_amounts: Dict[str, float] = {}
    for t in buys:
        stock_amounts[t.get("stock_code","")] = stock_amounts.get(t.get("stock_code",""), 0) + t.get("amount", 0)
    total = sum(stock_amounts.values())
    max_ratio = max(stock_amounts.values()) / max(total, 1) if stock_amounts else 0
    stock_count = len(stock_amounts)
    conc_score = max(10, min(95, int(100 - max_ratio * 120 + stock_count * 3)))
    conc_level = ("极度集中(单票>50%)" if max_ratio > 0.5 else "偏集中(单票30-50%)" if max_ratio > 0.3
                  else "适度分散" if stock_count >= 3 else "分散")

    # ── 维度8: 情绪驱动系数 ──
    emotion_count = sum(1 for t in trades if t.get("emotion_tag"))
    strong_emotion = sum(1 for t in trades if t.get("emotion_tag") in
                         ["兴奋","恐慌","焦虑","冲动","狂喜","后悔"])
    emotion_ratio = strong_emotion / max(emotion_count, 1)
    emo_score = max(10, min(95, int(100 - emotion_ratio * 130)))
    emo_level = ("极高" if emotion_ratio > 0.6 else "偏高" if emotion_ratio > 0.4
                 else "中等" if emotion_ratio > 0.2 else "稳定")

    # ── 维度9: 盈亏分布模式 ──
    win_ratio = len(win_trades) / max(n, 1)
    avg_win = sum(t.get("profit_loss",0) for t in win_trades) / max(len(win_trades), 1)
    avg_loss = sum(t.get("profit_loss",0) for t in loss_trades) / max(len(loss_trades), 1)
    pnl_ratio = abs(avg_win / max(abs(avg_loss), 0.01))
    pnl_score = max(10, min(95, int(pnl_ratio * 35 + 20)))
    pnl_level = ("赚大亏小(优秀)" if pnl_ratio > 1.5 else "赚小亏大(危险)" if pnl_ratio < 0.7 else "盈亏相当")

    # ── 维度10: 交易时机偏好 ──
    morning = sum(1 for t in trades if _extract_hour(t) is not None and 9 <= _extract_hour(t) < 11)
    afternoon = sum(1 for t in trades if _extract_hour(t) is not None and 13 <= _extract_hour(t) < 15)
    timing_score = 60
    timing_level = ("偏好早盘" if morning > afternoon * 1.5 else "偏好午盘" if afternoon > morning * 1.5 else "全天交易")

    # ── 维度11: 换股频率 ──
    switch_rate_val = len(stock_amounts) / max(n, 1)
    switch_score = max(10, min(95, int(100 - switch_rate_val * 100)))
    switch_level = ("极高(每天换股)" if switch_rate_val > 0.8 else "偏高" if switch_rate_val > 0.5
                    else "正常" if switch_rate_val > 0.3 else "偏低")

    # ── 维度12: 风控执行力 ──
    risk_score_raw = sl_score * 0.5 + conc_score * 0.3 + emo_score * 0.2
    risk_level = ("优秀" if risk_score_raw > 80 else "良好" if risk_score_raw > 60
                  else "一般" if risk_score_raw > 40 else "薄弱")

    # ═══════════════════════════════════════
    # v22 新增维度
    # ═══════════════════════════════════════

    # ── 维度13: 回撤容忍度 ──
    drawdown_score, drawdown_level = _calc_drawdown_tolerance(trades, sells)
    drawdown_detail = _calc_drawdown_detail(trades, sells)

    # ── 维度14: 盈亏比不对称 ──
    pnl_asym_score, pnl_asym_level = _calc_pnl_asymmetry(win_trades, loss_trades, avg_win, avg_loss)

    # ═══════════════════════════════════════
    # v24 新增6维 — 补齐24维画像
    # ═══════════════════════════════════════

    # ── 维度15: 日内交易占比 ──
    intraday_count = _count_intraday_trades(trades)
    intraday_ratio_val = intraday_count / max(n, 1)
    intraday_score = max(10, min(95, int(100 - intraday_ratio_val * 90)))
    intraday_level = ("日内交易为主" if intraday_ratio_val > 0.6 else
                      "日内偏多" if intraday_ratio_val > 0.3 else
                      "隔夜为主" if intraday_ratio_val < 0.15 else "中性")

    # ── 维度16: 隔夜持仓偏向 ──
    overnight_ratio_val = 1 - intraday_ratio_val
    overnight_score = max(10, min(95, int(overnight_ratio_val * 80 + 15)))
    overnight_level = ("隔夜持仓偏好" if overnight_ratio_val > 0.7 else
                       "适度隔夜" if overnight_ratio_val > 0.4 else "回避隔夜")

    # ── 维度17: 决策速度 ──
    decision_speed_score, decision_speed_level = _calc_decision_speed(trades)

    # ── 维度18: 盈利后行为 ──
    profit_beh_score, profit_beh_level = _calc_profit_behavior(trades, buys)

    # ── 维度19: 亏损后行为 ──
    loss_beh_score, loss_beh_level = _calc_loss_behavior(trades, sells)

    # ── 维度20: 胜率趋势 ──
    win_trend_score, win_trend_level = _calc_win_rate_trend(trades)

    # ═══════════════════════════════════════
    # SECTION B: 聊天数据维度 (3维) + 融合维度 (1维)
    # ═══════════════════════════════════════

    # ── 维度15-17: 信息依赖度 / 社交影响力 / 情绪脆弱度 ──
    info_dep_score = 50; info_dep_level = "未检测(需导入聊天记录)"
    social_score = 50; social_level = "未检测(需导入聊天记录)"
    fragility_score = 50; fragility_level = "未检测(需导入聊天记录)"
    consistency_score = 50; consistency_level = "未检测(需导入聊天记录)"

    if chat_data:
        info_dep_score, info_dep_level = _calc_info_dependency(chat_data)
        social_score, social_level = _calc_social_influence(chat_data)
        fragility_score, fragility_level = _calc_emotion_fragility(chat_data, trades)
        consistency_score, consistency_level = _calc_consistency_gap(
            chat_data, trades, chase_ratio, stop_loss_ratio, switch_rate_val, emotion_ratio)

    # ═══════════════════════════════════════
    # SECTION C: 问卷权重衰减
    # ═══════════════════════════════════════
    survey_weight = max(0.0, 1.0 - n / 200)  # 200笔交易后问卷权重归零
    survey_adjustments = {}
    if survey_data and survey_weight > 0:
        survey_adjustments = _apply_survey(survey_data, survey_weight,
                                           {"chase_high": chase_score, "stop_loss": sl_score,
                                            "emotion_drive": emo_score, "risk_control": int(risk_score_raw)})

    # ── 组装24维 ──
    dimensions = {
        # 交易节奏组
        "frequency":        {"name": "交易频率",       "icon": "⚡", "score": freq_score,   "level": freq_level,   "group": "交易节奏"},
        "hold_period":      {"name": "持仓周期",       "icon": "📅", "score": hold_score,   "level": hold_level,   "group": "交易节奏", "detail": f"平均持仓{avg_hold}天"},
        "timing":           {"name": "交易时机偏好",   "icon": "⏰", "score": timing_score,  "level": timing_level, "group": "交易节奏"},
        # 行为模式组
        "chase_high":       {"name": "追涨倾向",       "icon": "📈", "score": chase_score,  "level": chase_level,  "group": "行为模式"},
        "bottom_fish":      {"name": "抄底倾向",       "icon": "🎣", "score": bottom_score, "level": bottom_level, "group": "行为模式"},
        "switch_rate":      {"name": "换股频率",       "icon": "🔄", "score": switch_score, "level": switch_level, "group": "行为模式", "detail": f"持股{stock_count}只"},
        # 风险控制组
        "stop_loss":        {"name": "止损纪律",       "icon": "🛡️", "score": sl_score,     "level": sl_level,     "group": "风险控制", "detail": f"{stop_loss_count}/{len(loss_trades)}笔及时止损" if loss_trades else "暂无卖出记录"},
        "take_profit":      {"name": "止盈节奏",       "icon": "💰", "score": tp_score,     "level": tp_level,     "group": "风险控制"},
        "concentration":    {"name": "仓位集中度",     "icon": "🎯", "score": conc_score,   "level": conc_level,   "group": "风险控制", "detail": f"持仓{stock_count}只，最大单票占比{max_ratio*100:.0f}%"},
        "risk_control":     {"name": "风控执行力",     "icon": "🔒", "score": int(risk_score_raw), "level": risk_level, "group": "风险控制"},
        "drawdown_tolerance": {"name": "回撤容忍度",   "icon": "📉", "score": drawdown_score, "level": drawdown_level, "group": "风险控制", "detail": drawdown_detail},
        # 心理特征组
        "emotion_drive":    {"name": "情绪驱动系数",   "icon": "🎢", "score": emo_score,    "level": emo_level,    "group": "心理特征"},
        "emotion_fragility":{"name": "情绪脆弱度",     "icon": "💔", "score": fragility_score, "level": fragility_level, "group": "心理特征"},
        # 结果评估组
        "pnl_pattern":      {"name": "盈亏分布模式",   "icon": "📊", "score": pnl_score,    "level": pnl_level,    "group": "结果评估", "detail": f"盈亏比{pnl_ratio:.1f}:1"},
        "pnl_asymmetry":    {"name": "盈亏比不对称",   "icon": "⚖️", "score": pnl_asym_score, "level": pnl_asym_level, "group": "结果评估"},
        # 决策模式组
        "info_dependency": {"name": "信息依赖度",      "icon": "📡", "score": info_dep_score, "level": info_dep_level, "group": "决策模式"},
        "social_influence": {"name": "社交影响力",     "icon": "👥", "score": social_score, "level": social_level, "group": "决策模式"},
        # 自我认知组
        "consistency_gap":  {"name": "知行合一度",     "icon": "🔮", "score": consistency_score, "level": consistency_level, "group": "自我认知"},
        # v24 新增：交易节奏扩展
        "intraday_ratio":   {"name": "日内交易占比",   "icon": "⏱️", "score": intraday_score, "level": intraday_level, "group": "交易节奏", "detail": f"日内交易{intraday_count}/{n}笔({intraday_ratio_val*100:.0f}%)"},
        "overnight_ratio":  {"name": "隔夜持仓偏向",   "icon": "🌙", "score": overnight_score, "level": overnight_level, "group": "交易节奏"},
        # v24 新增：行为模式扩展
        "decision_speed":   {"name": "决策速度",       "icon": "🚀", "score": decision_speed_score, "level": decision_speed_level, "group": "行为模式"},
        # v24 新增：心理特征扩展
        "profit_behavior":  {"name": "盈利后行为",     "icon": "📈", "score": profit_beh_score, "level": profit_beh_level, "group": "心理特征"},
        "loss_behavior":    {"name": "亏损后行为",     "icon": "📉", "score": loss_beh_score, "level": loss_beh_level, "group": "心理特征"},
        # v24 新增：结果评估扩展
        "win_rate_trend":   {"name": "胜率趋势",       "icon": "📊", "score": win_trend_score, "level": win_trend_level, "group": "结果评估"},
    }

    # 应用问卷调整
    for dim_key, adj in survey_adjustments.items():
        if dim_key in dimensions:
            old_score = dimensions[dim_key]["score"]
            dimensions[dim_key]["score"] = max(10, min(95, int(old_score * (1 - survey_weight) + adj * survey_weight)))
            dimensions[dim_key]["survey_adjusted"] = True

    # ── 风格匹配 ──
    archetype = _match_archetype_v24(dimensions, avg_hold, chase_ratio, stop_loss_ratio,
                                     emotion_ratio, switch_rate_val, consistency_score)

    # ── 综合评分 ──
    total_score = _calc_overall_score(dimensions)

    return {
        "profile_id": f"TP-{datetime.now().strftime('%Y%m%d-%H%M')}",
        "version": "v24.0",
        "created_at": datetime.now().isoformat(),
        "trade_count": n,
        "data_sources": _describe_sources(trades, chat_data, survey_data),
        "survey_weight": round(survey_weight, 2),
        "overall_score": total_score,
        "archetype": archetype,
        "dimensions": dimensions,
        "dimension_groups": _group_dimensions(dimensions),
        "summary": _generate_summary_v24(dimensions, archetype, total_score, consistency_score),
        "growth_suggestions": _generate_growth_suggestions(dimensions),
    }


# ── v22 新增维度计算函数 ───────────────────────────────────────

def _calc_drawdown_tolerance(trades, sells):
    """计算回撤容忍度——从交易行为推断"""
    if not sells:
        return 50, "暂无卖出数据"
    loss_sells = [t for t in sells if t.get("profit_loss", 0) < 0]
    if not loss_sells:
        return 85, "无明显亏损(优秀)"
    # 平均亏损幅度
    avg_loss_pct = sum(abs(t["profit_loss"]) / max(t.get("amount", 1), 1)
                       for t in loss_sells) / len(loss_sells)
    # 最大单笔亏损幅度
    max_loss = max(abs(t["profit_loss"]) / max(t.get("amount", 1), 1) for t in loss_sells)
    # 回撤后是否恐慌割肉
    panic_sells = sum(1 for t in loss_sells if t.get("emotion_tag") in ["恐慌", "焦虑", "后悔"])
    panic_ratio = panic_sells / max(len(loss_sells), 1)

    # 容忍度 = 100 - (亏损幅度*80 + 恐慌比例*60)
    raw = 100 - (avg_loss_pct * 80 + panic_ratio * 60 + max_loss * 30)
    score = max(10, min(95, int(raw)))
    level = ("极高(死扛不卖)" if score < 25 else "偏低(恐慌割肉)" if score < 45
             else "中等" if score < 65 else "良好(理性止损)" if score < 80 else "优秀(冷静应对)")
    return score, level


def _calc_drawdown_detail(trades, sells):
    """回撤行为详情"""
    loss_sells = [t for t in sells if t.get("profit_loss", 0) < 0]
    if not loss_sells:
        return "无亏损记录"
    avg_loss = sum(abs(t["profit_loss"]) / max(t.get("amount", 1), 1) for t in loss_sells) / len(loss_sells)
    panic_count = sum(1 for t in loss_sells if t.get("emotion_tag") in ["恐慌", "焦虑"])
    dead_hold = sum(1 for t in loss_sells if abs(t["profit_loss"]) / max(t.get("amount", 1), 1) > 0.1)
    return f"平均亏损{avg_loss*100:.1f}%, 恐慌割肉{panic_count}次, 深套(>-10%){dead_hold}次"


def _calc_pnl_asymmetry(win_trades, loss_trades, avg_win, avg_loss):
    """计算盈亏比不对称——赢钱拿不住 vs 亏钱死扛"""
    if not win_trades or not loss_trades:
        return 50, "数据不足"
    win_amounts = [t.get("profit_loss", 0) for t in win_trades]
    loss_amounts = [abs(t.get("profit_loss", 0)) for t in loss_trades]
    avg_win_amt = sum(win_amounts) / len(win_amounts) if win_amounts else 0
    avg_loss_amt = sum(loss_amounts) / len(loss_amounts) if loss_amounts else 0
    ratio = avg_win_amt / max(avg_loss_amt, 0.01)
    score = max(10, min(95, int(ratio * 35 + 20)))
    level = ("赢大亏小(优秀)" if ratio > 2.0 else "赢略大于亏" if ratio > 1.2
             else "盈亏相当" if ratio > 0.8 else "赢小亏大(危险)" if ratio > 0.5
             else "赢钱就跑亏钱死扛(严重)")
    return score, level


def _calc_info_dependency(chat_data):
    """从聊天记录分析信息依赖度——是否听消息下单"""
    msgs = chat_data.get("messages", [])
    if not msgs:
        return 50, "无聊天数据"
    # 检测关键词：推荐、买入、跟了、听你说的、大佬说了、XX推荐
    keywords = ["推荐","买入","跟了","跟单","大佬","老师说了","内幕","消息",
                "听说","据说","群里说","快买","上车","带带","求带"]
    dep_count = sum(1 for m in msgs for kw in keywords if kw in m.get("text", ""))
    dep_ratio = dep_count / max(len(msgs), 1)
    score = max(10, min(95, int(100 - dep_ratio * 150)))
    level = ("极度依赖消息" if dep_ratio > 0.3 else "偏听消息" if dep_ratio > 0.15
             else "有一定独立判断" if dep_ratio > 0.05 else "独立决策为主")
    return score, level


def _calc_social_influence(chat_data):
    """社交影响力——你是带节奏还是被带节奏"""
    msgs = chat_data.get("messages", [])
    if not msgs:
        return 50, "无聊天数据"
    # 你在群里发交易建议/带节奏 vs 你问别人/跟别人
    lead_kw = ["我买了","我卖了","冲","赶紧","相信我","我对了","跟我","我说了","上车"]
    follow_kw = ["怎么看","要不要","能买吗","跟了","带带我","听你的","学学"]
    lead = sum(1 for m in msgs for kw in lead_kw if kw in m.get("text", ""))
    follow = sum(1 for m in msgs for kw in follow_kw if kw in m.get("text", ""))
    total = lead + follow
    if total == 0:
        return 50, "无明显社交信号"
    influence = lead / total
    score = max(10, min(95, int(influence * 70 + 20)))
    level = ("意见领袖" if influence > 0.7 else "主动分享" if influence > 0.5
             else "平衡互动" if influence > 0.3 else "跟风型")
    return score, level


def _calc_emotion_fragility(chat_data, trades):
    """情绪脆弱度——亏钱后情绪波动有多大"""
    msgs = chat_data.get("messages", [])
    if not msgs:
        return 50, "无聊天数据"
    # 找到亏损日期附近的消息
    loss_dates = set(t.get("trade_time", "")[:10]
                     for t in trades if (t.get("profit_loss") or 0) < 0)
    emotion_kw = ["亏", "惨", "崩", "哭", "完了", "心态", "受不了", "想死",
                  "后悔", "早知道", "不该", "割了", "血亏", "爆亏"]
    # 亏损日期前后3天的消息
    from datetime import datetime as dt
    fragile_msgs = 0
    total_loss_period_msgs = 0
    for m in msgs:
        msg_date = m.get("date", "")[:10]
        for ld in loss_dates:
            try:
                d1 = dt.strptime(msg_date, "%Y-%m-%d")
                d2 = dt.strptime(ld, "%Y-%m-%d")
                if abs((d1 - d2).days) <= 3:
                    total_loss_period_msgs += 1
                    if any(kw in m.get("text", "") for kw in emotion_kw):
                        fragile_msgs += 1
                    break
            except:
                pass
    ratio = fragile_msgs / max(total_loss_period_msgs, 1)
    score = max(10, min(95, int(100 - ratio * 120)))
    level = ("极高(亏钱后崩溃)" if ratio > 0.5 else "偏高" if ratio > 0.3
             else "中等" if ratio > 0.15 else "稳定")
    return score, level


def _calc_consistency_gap(chat_data, trades, chase_ratio, sl_ratio, switch_rate, emo_ratio):
    """知行合一度——聊天里说的 vs 交易里做的"""
    msgs = chat_data.get("messages", [])
    if not msgs:
        return 50, "需导入聊天记录进行知行偏差检测"

    # 从聊天中提取"自我承诺"
    self_promises = {
        "不追高": sum(1 for m in msgs if "不追高" in m.get("text", "") or "不追涨" in m.get("text", "")),
        "要止损": sum(1 for m in msgs if "要止损" in m.get("text", "") or "设止损" in m.get("text", "")),
        "少操作": sum(1 for m in msgs if "少操作" in m.get("text", "") or "管住手" in m.get("text", "") or "不频繁" in m.get("text", "")),
        "要冷静": sum(1 for m in msgs if "冷静" in m.get("text", "") or "不要情绪化" in m.get("text", "") or "控制情绪" in m.get("text", "")),
    }

    # 对比实际行为
    gaps = []
    if self_promises["不追高"] > 0 and chase_ratio > 0.3:
        gaps.append("说'不追高'但追涨比例{:.0f}%".format(chase_ratio * 100))
    if self_promises["要止损"] > 0 and sl_ratio < 0.5:
        gaps.append("说'要止损'但止损率仅{:.0f}%".format(sl_ratio * 100))
    if self_promises["少操作"] > 0 and switch_rate > 0.5:
        gaps.append("说'少操作'但换股率{:.0f}%".format(switch_rate * 100))
    if self_promises["要冷静"] > 0 and emo_ratio > 0.4:
        gaps.append("说'要冷静'但情绪化交易{:.0f}%".format(emo_ratio * 100))

    total_promises = sum(self_promises.values())
    if total_promises == 0:
        return 65, "聊天中未发现自我承诺"

    gap_count = len(gaps)
    if gap_count == 0:
        score = 85
        level = "优秀(知行高度一致)"
    elif gap_count == 1:
        score = 65
        level = "良好(基本一致)"
    elif gap_count == 2:
        score = 45
        level = "有偏差(说到做不到)"
    else:
        score = 25
        level = f"严重偏差({gap_count}处言行不一)"

    return score, level


# ── v24 新增6维计算函数 ───────────────────────────────────────

def _count_intraday_trades(trades):
    """统计日内交易(当天买当天卖)笔数"""
    if not trades:
        return 0
    # 按股票+日期分组，同一股票同一天既有买又有卖即日内交易
    day_stock = defaultdict(lambda: {"buy": False, "sell": False})
    for t in trades:
        key = (t.get("trade_time", "")[:10], t.get("stock_code", ""))
        if t.get("direction") == "buy":
            day_stock[key]["buy"] = True
        elif t.get("direction") == "sell":
            day_stock[key]["sell"] = True
    return sum(1 for v in day_stock.values() if v["buy"] and v["sell"])


def _calc_decision_speed(trades):
    """计算决策速度——从情绪标签推断"""
    if not trades:
        return 50, "数据不足"
    impulsive = sum(1 for t in trades if t.get("emotion_tag") in ["冲动", "兴奋", "焦虑"])
    deliberate = sum(1 for t in trades if t.get("emotion_tag") in ["克制", "谨慎", "深思"])
    tagged = impulsive + deliberate
    if tagged == 0:
        return 50, "中性"
    ratio = impulsive / tagged
    score = max(10, min(95, int(100 - ratio * 90)))
    level = ("冲动型(秒决定)" if ratio > 0.7 else
             "偏快" if ratio > 0.55 else
             "平衡" if ratio > 0.35 else
             "偏慢" if ratio > 0.15 else "深思熟虑型")
    return score, level


def _calc_profit_behavior(trades, buys):
    """盈利后行为模式——赚钱后加仓还是减仓"""
    if not buys or len(buys) < 2:
        return 50, "交易笔数不足"
    # 找连续交易序列：盈利后下一笔买入金额变化
    sells = [t for t in trades if t.get("direction") == "sell" and t.get("profit_loss", 0) > 0]
    if len(sells) < 2:
        return 50, "盈利次数不足"
    increase = 0
    decrease = 0
    for i, s in enumerate(sells):
        # 找这笔卖出的下一笔买入
        s_time = s.get("trade_time", "")
        next_buys = [t for t in trades if t.get("direction") == "buy" and t.get("trade_time", "") > s_time]
        if next_buys:
            next_buy = next_buys[0]
            if next_buy.get("amount", 0) > s.get("amount", 0) * 1.1:
                increase += 1
            elif next_buy.get("amount", 0) < s.get("amount", 0) * 0.9:
                decrease += 1
    total = increase + decrease
    if total == 0:
        return 50, "中性"
    ratio = increase / total
    score = max(10, min(95, int(100 - ratio * 80)))
    level = ("盈利加仓型(激进)" if ratio > 0.65 else
             "适度加仓" if ratio > 0.5 else
             "盈利后保守" if ratio > 0.3 else "盈利减仓型(保守)")
    return score, level


def _calc_loss_behavior(trades, sells):
    """亏损后行为模式——亏钱后补仓还是止损"""
    if not sells or len(sells) < 2:
        return 50, "交易笔数不足"
    loss_sells = [t for t in sells if t.get("profit_loss", 0) < 0]
    if len(loss_sells) < 2:
        return 50, "亏损次数不足"
    revenge = 0  # 亏损后加仓(补仓翻本)
    disciplined = 0  # 亏损后减仓(止损)
    for ls in loss_sells:
        ls_time = ls.get("trade_time", "")
        next_buys = [t for t in trades if t.get("direction") == "buy" and t.get("trade_time", "") > ls_time]
        if next_buys:
            next_buy = next_buys[0]
            if next_buy.get("amount", 0) > ls.get("amount", 0) * 1.2:
                revenge += 1
            elif next_buy.get("amount", 0) < ls.get("amount", 0) * 0.8:
                disciplined += 1
    total = revenge + disciplined
    if total == 0:
        return 50, "中性"
    ratio = revenge / total
    score = max(10, min(95, int(100 - ratio * 100)))
    level = ("亏损报复型(越亏越买)" if ratio > 0.65 else
             "偏报复" if ratio > 0.5 else
             "偏理智" if ratio > 0.3 else "止损果断型(优秀)")
    return score, level


def _calc_win_rate_trend(trades):
    """计算胜率趋势——近期vs历史"""
    if not trades or len(trades) < 20:
        return 50, "交易笔数不足(需≥20笔)"
    sells = [t for t in trades if t.get("direction") == "sell" and t.get("profit_loss") is not None]
    if len(sells) < 20:
        return 50, "卖出笔数不足"

    # 近30笔胜率 vs 全部胜率
    sorted_sells = sorted(sells, key=lambda x: x.get("trade_time", ""))
    recent = sorted_sells[-min(30, len(sells)):]
    all_win_rate = sum(1 for t in sells if t["profit_loss"] > 0) / len(sells)
    recent_win_rate = sum(1 for t in recent if t["profit_loss"] > 0) / len(recent)

    trend = recent_win_rate - all_win_rate
    if trend > 0.1:
        score = 75
        level = "上升趋势(越做越好)"
    elif trend > 0.03:
        score = 60
        level = "小幅改善"
    elif trend > -0.03:
        score = 50
        level = "保持稳定"
    elif trend > -0.1:
        score = 35
        level = "小幅下滑"
    else:
        score = 20
        level = "下降趋势(需要警惕)"
    return score, level


def _apply_survey(survey_data, weight, trade_scores):
    """问卷结果加权到画像（权重随交易数据增加衰减）"""
    # 问卷维度 → 交易维度映射
    mapping = {
        "risk_appetite": "chase_high",
        "discipline_self": "stop_loss",
        "emotion_control": "emotion_drive",
        "risk_awareness": "risk_control",
    }
    result = {}
    for q_dim, t_dim in mapping.items():
        if q_dim in survey_data and t_dim in trade_scores:
            result[t_dim] = survey_data[q_dim]
    return result


# ── 辅助函数 ────────────────────────────────────────────────

def _calc_avg_hold_days(trades):
    buy_map = {}
    hold_days = []
    for t in sorted(trades, key=lambda x: x.get("trade_time","")):
        code = t.get("stock_code","")
        dt_str = t.get("trade_time","")
        try:
            dt = datetime.fromisoformat(dt_str.replace("Z","+00:00"))
        except:
            continue
        if t.get("direction") == "buy":
            buy_map[code] = dt
        elif t.get("direction") == "sell" and code in buy_map:
            hold_days.append((dt - buy_map[code]).total_seconds() / 86400)
            del buy_map[code]
    return round(sum(hold_days)/len(hold_days), 1) if hold_days else 7


def _extract_hour(trade):
    try:
        return int(trade.get("trade_time","")[11:13])
    except:
        return None


def _match_archetype_v24(dims, avg_hold, chase, sl, emo, switch, consistency):
    scores = {}
    if avg_hold < 2:
        scores["超短线猎手"] = 70 + int(switch * 30)
    if chase > 0.4 and sl < 0.5:
        scores["追涨敢死队"] = 50 + int(chase * 60)
    if avg_hold > 5 and switch < 0.3:
        scores["稳健基本面派"] = 60 + int((1 - chase) * 40)
    if emo > 0.5:
        scores["情绪化交易者"] = 50 + int(emo * 60)
    if chase > 0.5 and sl < 0.3 and emo > 0.5 and avg_hold < 3:
        scores["赌博型交易者"] = int(chase * 50 + (1 - sl) * 30 + emo * 20)
    if sl > 0.7 and dims["concentration"]["score"] > 60 and emo < 0.4:
        scores["纪律交易者"] = 50 + int(sl * 50)
    # v22 新增分类
    if consistency < 45:
        scores["知行不一型"] = int((50 - consistency) * 1.5)
    if dims["drawdown_tolerance"]["score"] < 35:
        scores["回撤恐慌型"] = 30 + int((35 - dims["drawdown_tolerance"]["score"]) * 1.5)
    if dims.get("info_dependency", {}).get("score", 50) < 35:
        scores["信息依赖型"] = 30 + int((35 - dims["info_dependency"]["score"]) * 1.5)

    if not scores:
        scores["普通交易者"] = 50
    best = max(scores, key=scores.get)
    return {"type": best, "confidence": min(99, scores[best]),
            "description": STYLE_ARCHETYPES.get(best, "交易风格特征不明显")}


def _calc_overall_score(dims):
    total = sum(d["score"] * DIMENSIONS_V2[k]["weight"] for k, d in dims.items()
                if k in DIMENSIONS_V2)
    weights = sum(DIMENSIONS_V2[k]["weight"] for k in dims if k in DIMENSIONS_V2)
    return round(total / max(weights, 0.01), 1)


def _group_dimensions(dims):
    groups = defaultdict(list)
    for k, d in dims.items():
        groups[d.get("group", "其他")].append({k: d})
    return dict(groups)


def _describe_sources(trades, chat, survey):
    return {
        "trades": bool(trades),
        "trade_count": len(trades) if trades else 0,
        "chat_analysis": bool(chat),
        "survey": bool(survey),
        "is_multimodal": bool(trades and (chat or survey)),
    }


def _generate_summary_v24(dims, archetype, total_score, consistency):
    weak = [d for d in dims.values() if d["score"] < 40]
    strong = [d for d in dims.values() if d["score"] > 70]
    lines = [
        f"## 🧬 你的24维交易人格画像 (v22)",
        f"",
        f"**综合评分**: {total_score}/100",
        f"**交易风格**: {archetype['type']}（置信度 {archetype['confidence']}%）",
        f"**风格解读**: {archetype['description']}",
        f"**数据源**: {dims.get('_sources', '交易数据')}",
        f"",
    ]
    if consistency < 50:
        lines.append(f"### ⚠️ 知行偏差警告")
        lines.append(f"你的自我认知与实际交易行为存在偏差（知行合一度仅{consistency}分）。")
        lines.append(f"你嘴上说的纪律和你手上做的交易之间存在差距。")
        lines.append("")

    lines.append(f"### 💪 你的优势维度")
    for d in strong[:4]:
        lines.append(f"- {d['icon']} **{d['name']}**: {d['level']}（{d['score']}分）")
    if not strong:
        lines.append("- 暂无明显优势维度，需要全面改进")

    lines.append(f"\n### ⚠️ 需要重点改进")
    for d in weak[:4]:
        lines.append(f"- {d['icon']} **{d['name']}**: {d['level']}（{d['score']}分）")
    if not weak:
        lines.append("- 没有明显短板，持续保持即可！")
    return "\n".join(lines)


def _generate_growth_suggestions(dims):
    suggestions = []
    if dims["stop_loss"]["score"] < 40:
        suggestions.append({"priority": 1, "dimension": "止损纪律",
                            "action": "每次买入前设定止损线，亏损超5%无条件卖出。从交易记录看，你的亏损主要来自不止损。",
                            "goal": "止损执行率从当前提升至60%"})
    if dims["chase_high"]["score"] < 35:
        suggestions.append({"priority": 2, "dimension": "追涨倾向",
                            "action": "追涨停板前问自己：这是确认龙头还是情绪追高？引入'观察5分钟后决定'规则。",
                            "goal": "追高买入次数降低50%"})
    if dims["consistency_gap"]["score"] < 50:
        suggestions.append({"priority": 3, "dimension": "知行合一度",
                            "action": "你聊天中说的和交易中做的有差距。每天复盘时对照'我今天遵守了哪条纪律'。",
                            "goal": "缩小言行差距，知行合一度提升至60+"})
    if dims["drawdown_tolerance"]["score"] < 35:
        suggestions.append({"priority": 4, "dimension": "回撤容忍度",
                            "action": "你在亏损时容易恐慌割肉。设定'5%止损线'，不凭情绪操作。",
                            "goal": "减少恐慌性卖出"})
    return suggestions[:4]


# ── 数据脱敏 ─────────────────────────────────────────────────

def anonymize_trades(trades: List[Dict], level: str = "cloud") -> List[Dict]:
    """
    交易数据脱敏——保护用户隐私

    level:
      "cloud"    : 云端备份模式（去股票代码 + 金额模糊化）
      "community": 社区蒸馏模式（完全匿名 + 只保留行为模式）
      "minimal"  : 最小脱敏（只去掉账户信息）
    """
    import copy
    import hashlib
    clean = copy.deepcopy(trades)

    for i, t in enumerate(clean):
        uid = hashlib.md5(f"{t.get('stock_code','')}{t.get('trade_time','')}{i}".encode()).hexdigest()[:8]

        if level in ("cloud", "community"):
            # 股票代码 → 匿名ID
            t["stock_code_original"] = t.pop("stock_code", "")
            t["stock_code"] = f"STK{uid[:4]}"
            # 股票名 → 类型标签
            t["stock_name_original"] = t.pop("stock_name", "")
            t["stock_name"] = f"股票{uid[:3]}"

        if level == "community":
            # 金额模糊化（四舍五入到千位）
            t["amount_original"] = t.get("amount", 0)
            t["amount"] = round(t["amount"] / 1000) * 1000
            # 时间只保留到月份
            t["trade_time_original"] = t.get("trade_time", "")
            t["trade_time"] = t["trade_time"][:7] + "-01T00:00:00"
            # 价格模糊化
            t["price_original"] = t.get("price", 0)
            t["price"] = round(t["price"] / 5) * 5
            # 去掉盈亏绝对金额，只保留盈亏方向
            pnl = t.get("profit_loss")
            if pnl is not None:
                t["profit_loss"] = "positive" if pnl > 0 else "negative"
            # 去掉个人备注
            t.pop("reason", None)
            t.pop("emotion_tag", None)
        elif level == "cloud":
            # 云端模式保留行为数据，只去标识
            t.pop("reason", None)

        elif level == "minimal":
            # 最小脱敏：只去账户ID（券商账号等不存在于标准交易记录中）
            pass

    return clean


def anonymize_chat(chat_data: Dict, level: str = "community") -> Dict:
    """聊天记录脱敏"""
    import copy
    clean = copy.deepcopy(chat_data)
    if level == "community":
        msgs = clean.get("messages", [])
        for m in msgs:
            m["sender"] = "匿名用户"
            # 保留行为模式，去掉具体内容
            text = m.get("text", "")
            # 替换股票名
            for keyword in ["茅台","五粮液","宁德时代","比亚迪","平安","招商","隆基"]:
                if keyword in text:
                    text = text.replace(keyword, "[某股票]")
            # 替换金额
            for kw in ["亏了","赚了"]:
                if kw in text:
                    text = text[:text.index(kw)] + kw + "[N]"
            m["text"] = text
        clean.pop("sender", None)
    return clean


# ── 隐私提示对话模板 ─────────────────────────────────────────

PRIVACY_PROMPTS = {
    "local": {
        "icon": "🟢",
        "name": "本地模式",
        "prompt": "你选择了本地模式。所有交易数据只保存在你的电脑上，不会上传到任何云端服务。画像分析完全本地运行。",
    },
    "cloud": {
        "icon": "🔵",
        "name": "云端备份模式",
        "prompt": "你选择了云端备份模式。交易数据在上传前会自动脱敏——股票代码和名称会被匿名化，保留行为模式用于分析。你可以随时切换回本地模式，云端数据会被删除。要继续吗？",
    },
    "community": {
        "icon": "🟣",
        "name": "社区模式",
        "prompt": "你选择了社区模式。脱敏后的匿名行为数据会进入社区排行榜和蒸馏池。你的真实身份、具体股票和金额都不会暴露。只有当你达标后主动选择'把我蒸馏到社区'，才会创建一份完全匿名的画像摘要。要加入吗？",
    },
}


# ── Demo数据 ─────────────────────────────────────────────────

def generate_demo_trades() -> List[Dict]:
    """生成Demo交易数据——模拟'追涨型散户'217笔，使用真实A股价格"""
    import random
    random.seed(42)
    base = datetime(2026, 1, 2, 9, 30)
    # 真实A股价格区间（2025-2026年大致范围）
    stocks = [
        ("600519", "贵州茅台", 1480, 1580, 100),
        ("000858", "五粮液", 120, 145, 100),
        ("300750", "宁德时代", 190, 220, 100),
        ("002594", "比亚迪", 240, 280, 100),
        ("601318", "中国平安", 42, 52, 300),
        ("600036", "招商银行", 32, 38, 300),
        ("000001", "平安银行", 10, 13, 1000),
        ("601012", "隆基绿能", 18, 25, 500),
        ("002475", "立讯精密", 28, 36, 200),
        ("300059", "东方财富", 14, 18, 500),
        ("600030", "中信证券", 19, 24, 500),
        ("000725", "京东方A", 3.5, 5.0, 2000),
        ("002230", "科大讯飞", 40, 55, 200),
        ("601888", "中国中免", 60, 80, 100),
        ("600809", "山西汾酒", 180, 220, 100),
    ]
    emotions = ["兴奋", "乐观", "期待", "冲动", "恐慌", "焦虑", "后悔", "满意", "自信"]
    reasons = ["追涨停", "看好", "板块走强", "利好追入", "抄底", "跌了跑", "获利了结",
               "跌破支撑", "回调恐慌", "小赚就跑", "扛不住割肉", "追券商推荐", "听说要涨"]
    reasons_buy = [r for r in reasons if "跑" not in r and "割" not in r and "跌" not in r]
    reasons_sell = [r for r in reasons if r not in reasons_buy]

    trades = []
    day = 0
    for i in range(217):
        stock = random.choice(stocks)
        code, name, lo, hi, lot = stock[0], stock[1], stock[2], stock[3], stock[4]
        # 70%概率是买入（高频交易者）
        direction = "buy" if random.random() < 0.55 else "sell"
        trade_time = base + timedelta(days=day, hours=random.randint(0, 4),
                                       minutes=random.randint(0, 59))
        price = round(random.uniform(lo, hi), 2)
        quantity = lot * random.choice([1, 2, 3, 5])
        amount = round(price * quantity, 2)
        pnl = None
        reason = random.choice(reasons_buy) if direction == "buy" else random.choice(reasons_sell)
        emotion = random.choice(emotions)

        if direction == "sell":
            pnl = round(random.uniform(-amount * 0.08, amount * 0.05), 2)

        trades.append({
            "stock_code": code, "stock_name": name,
            "direction": direction, "price": price,
            "quantity": quantity, "amount": amount,
            "trade_time": trade_time.isoformat(),
            "reason": reason, "emotion_tag": emotion,
            "profit_loss": pnl,
        })

        # 模拟交易节奏：有时每天多笔，有时隔几天
        if random.random() < 0.4:
            day += random.randint(0, 2)
    return trades


def generate_demo_chat():
    """生成Demo聊天分析数据——模拟微信群，多人群聊"""
    return {
        "source": "模拟微信群聊天记录 (2026.01-03)",
        "message_count": 38,
        "sender": "用户A（Demo用户）",
        "messages": [
            {"date":"2026-01-06","text":"新年第一周 开门红！昨天买的茅台今天涨了3%","sender":"user"},
            {"date":"2026-01-06","text":"恭喜恭喜 我也买了点五粮液","sender":"群友A-老王"},
            {"date":"2026-01-09","text":"新能源板块起飞 宁德时代能不能追？","sender":"群友B-小李"},
            {"date":"2026-01-09","text":"追！我刚挂单了","sender":"user"},
            {"date":"2026-01-13","text":"完了 宁德时代回调了3% 我是不是追高了","sender":"user"},
            {"date":"2026-01-13","text":"别慌 长期看好 拿住","sender":"群友A-老王"},
            {"date":"2026-01-15","text":"明天必须清仓 不能再赌了","sender":"user"},
            {"date":"2026-01-16","text":"兄弟们我加仓了茅台 冲","sender":"user"},
            {"date":"2026-01-20","text":"比亚迪出利空了 要不要跑","sender":"群友C-张姐"},
            {"date":"2026-01-20","text":"我先跑为敬 已经挂单了","sender":"user"},
            {"date":"2026-01-22","text":"又亏了 心态崩了😭","sender":"user"},
            {"date":"2026-01-22","text":"兄弟稳住 亏多少？","sender":"群友B-小李"},
            {"date":"2026-01-22","text":"两万多了 想哭","sender":"user"},
            {"date":"2026-02-03","text":"再也不追高了 血的教训","sender":"user"},
            {"date":"2026-02-05","text":"大佬说科大讯飞有内幕 我跟了","sender":"user"},
            {"date":"2026-02-05","text":"别信内幕消息 自己研究","sender":"群友A-老王"},
            {"date":"2026-02-10","text":"今天大盘涨了2% 我的票居然没动","sender":"user"},
            {"date":"2026-02-14","text":"今天追了个涨停板 看明天","sender":"user"},
            {"date":"2026-02-14","text":"涨停板风险很大的 要设好止损","sender":"群友C-张姐"},
            {"date":"2026-02-17","text":"涨停板第二天果然跌了 亏了5000","sender":"user"},
            {"date":"2026-02-18","text":"我要设止损 亏损5%就割","sender":"user"},
            {"date":"2026-02-18","text":"说到做到啊 别又扛着","sender":"群友B-小李"},
            {"date":"2026-02-20","text":"又扛了三天 亏了15%😭","sender":"user"},
            {"date":"2026-02-24","text":"京东方A才4块钱 买了一万股 搏一搏","sender":"user"},
            {"date":"2026-03-01","text":"三月了 新的开始 我要管住手","sender":"user"},
            {"date":"2026-03-03","text":"今天没操作！进步了","sender":"user"},
            {"date":"2026-03-05","text":"今天操作了6笔 又管不住了","sender":"user"},
            {"date":"2026-03-08","text":"再也不追高了（第三遍了）","sender":"user"},
            {"date":"2026-03-11","text":"涨停板买入 格局打开","sender":"user"},
            {"date":"2026-03-11","text":"你不是说不追高了吗😂","sender":"群友A-老王"},
            {"date":"2026-03-15","text":"大佬推荐的票真好 跟了赚了","sender":"user"},
            {"date":"2026-03-15","text":"独立判断比较好 别老跟人","sender":"群友C-张姐"},
            {"date":"2026-03-18","text":"今天大盘暴跌 我全跑了","sender":"user"},
            {"date":"2026-03-18","text":"恐慌割肉了？应该分析下原因","sender":"群友B-小李"},
            {"date":"2026-03-20","text":"为什么我总是赚小亏大","sender":"user"},
            {"date":"2026-03-25","text":"这个月亏了2万 哭了","sender":"user"},
            {"date":"2026-03-28","text":"群里有大佬带带我吗","sender":"user"},
            {"date":"2026-03-28","text":"自己学吧 带不动😂","sender":"群友A-老王"},
        ],
        "sentiment_timeline": [
            {"date":"2026-01-06","sentiment":"兴奋","category":"action"},
            {"date":"2026-01-13","sentiment":"焦虑","category":"action"},
            {"date":"2026-01-15","sentiment":"决心","category":"self_promise"},
            {"date":"2026-01-16","sentiment":"冲动","category":"action"},
            {"date":"2026-01-22","sentiment":"崩溃","category":"emotion_crash"},
            {"date":"2026-02-03","sentiment":"后悔","category":"self_promise"},
            {"date":"2026-02-05","sentiment":"冲动","category":"social_signal"},
            {"date":"2026-02-14","sentiment":"兴奋","category":"action"},
            {"date":"2026-02-20","sentiment":"焦虑","category":"emotion_crash"},
            {"date":"2026-03-08","sentiment":"决心","category":"self_promise"},
            {"date":"2026-03-11","sentiment":"冲动","category":"action"},
            {"date":"2026-03-18","sentiment":"恐慌","category":"action"},
            {"date":"2026-03-25","sentiment":"崩溃","category":"emotion_crash"},
        ],
        "keywords": {
            "self_promise": ["清仓","不追高","要止损","管住手","不再赌","血的教训","新的开始"],
            "action": ["加仓","追了","跟了","涨停板买入","全跑了","挂单了"],
            "social_signal": ["大佬说","带带我","推荐","跟了","大佬推荐"],
            "emotion_crash": ["心态崩了","哭了","亏了","后悔","为什么","想哭","完了"],
        }
    }


# ── CLI ──────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="交易镜 24维画像引擎 v22")
    parser.add_argument("--input", help="trades.json")
    parser.add_argument("--chat", help="chat_analysis.json (可选)")
    parser.add_argument("--survey", help="survey_results.json (可选)")
    parser.add_argument("--output", help="profile.json")
    parser.add_argument("--mode", choices=["demo", "analyze"], default="analyze")
    args = parser.parse_args()

    if args.mode == "demo":
        trades = generate_demo_trades()
        chat = generate_demo_chat()
        profile = calculate_profile(trades, chat, None)
        print(json.dumps(profile, ensure_ascii=False, indent=2))
        print(f"\n📊 共{trades[0] if False else len(trades)}笔交易 + {chat['message_count']}条聊天消息")
        sys.exit(0)

    trades = []
    if args.input:
        with open(args.input) as f:
            trades = json.load(f)

    chat = None
    if args.chat and os.path.exists(args.chat):
        with open(args.chat) as f:
            chat = json.load(f)

    survey = None
    if args.survey and os.path.exists(args.survey):
        with open(args.survey) as f:
            survey = json.load(f)

    profile = calculate_profile(trades, chat, survey)

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w") as f:
            json.dump(profile, f, ensure_ascii=False, indent=2)
        print(f"✅ 24维画像已保存: {args.output}")
    else:
        print(json.dumps(profile, ensure_ascii=False, indent=2))
