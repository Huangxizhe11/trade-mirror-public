#!/usr/bin/env python3
"""
交易镜 · 可视化报告生成器 v3.0
Report Generator — 生成含雷达图 + 多看板的自包含 HTML 报告

输入: profile + benchmark + market + drawdown + mirror_comparison
输出: HTML 报告（可直接在浏览器打开）

Usage:
    python report_gen.py --profile profile.json --benchmark benchmark.json --output report.html
"""

import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))
from config import ASSETS_DIR, REPORTS_DIR


def _dim_bar_html(key, d):
    """生成单个维度条 HTML"""
    color = "#34c759" if d["score"] >= 70 else "#1677ff" if d["score"] >= 50 else "#ff9500" if d["score"] >= 35 else "#ff3b30"
    badge = f' <span class="tm-badge" style="color:{color}">问卷</span>' if d.get("survey_adjusted") else ""
    return f'''<div class="tm-dim" data-group="{d.get('group','')}">
  <span style="min-width:18px">{d.get('icon','')}</span>
  <span style="min-width:55px;font-size:11px">{d['name']}</span>
  <div class="tm-dim-bar"><div class="tm-dim-fill" style="width:{d['score']}%;background:{color}"></div></div>
  <span class="tm-dim-score" style="color:{color}">{d['score']}</span>
  <span style="font-size:10px;color:#8e8e93;min-width:45px;text-align:right">{d.get('level','')}{badge}</span>
</div>'''


def _master_cards_html(benchmark):
    """生成大师对标卡片 HTML"""
    if not benchmark:
        return '<p style="color:#8e8e93;font-size:12px">暂无大师对标数据</p>'

    best = benchmark.get("best_match", {})
    gaps = benchmark.get("dimension_gaps", {}).get("largest_gaps", [])
    scenarios = benchmark.get("scenarios", [])

    master_name = best.get("name", "未知")
    similarity = best.get("similarity", 0)
    category = best.get("master", {}).get("category", "")
    quotes = best.get("master", {}).get("quotes", [])[:2]

    # 差距维度
    gap_html = ""
    for g in gaps[:4]:
        gap_html += f'''<div class="tm-master-bar">
  <span style="min-width:50px">{g.get("dimension_name","")}</span>
  <div class="tm-master-bar-fill"><div class="tm-master-bar-inner" style="width:{min(g.get("your_score",50),100)}%;background:#185FA5"></div></div>
  <span style="min-width:30px;text-align:right">{g.get("your_score",0)}</span>
  <span style="color:#8e8e93;font-size:10px">vs {g.get("direction","")}{abs(g.get("gap",0))}</span>
</div>'''

    # 场景对比
    scenario_html = ""
    for s in scenarios[:3]:
        scenario_html += f'<div class="tm-sug" style="border-color:#ff9500;background:#FFF8EE;font-size:11px"><b>{s.get("scene","")}</b><br>{s.get("comparison","")}</div>'

    quotes_html = "".join(f'<p style="font-size:11px;color:#6e6e73;font-style:italic;margin:4px 0">"{q}"</p>' for q in quotes)

    return f'''
    <div style="display:flex;gap:16px;flex-wrap:wrap">
      <div style="flex:1;min-width:200px">
        <div style="text-align:center;padding:12px;background:#fafafa;border-radius:10px">
          <div style="font-size:28px">⚔️</div>
          <div style="font-size:16px;font-weight:600;margin:4px 0">{master_name}</div>
          <div style="font-size:11px;color:#8e8e93">{category}</div>
          <div style="font-size:24px;font-weight:700;color:#185FA5;margin:8px 0">{similarity}%</div>
          <div style="font-size:11px;color:#8e8e93">相似度</div>
          {quotes_html}
        </div>
      </div>
      <div style="flex:2;min-width:250px">
        <h3 style="font-size:13px;margin-bottom:8px">维度差距</h3>
        {gap_html}
        {scenario_html}
      </div>
    </div>'''


def _market_dashboard_html(market):
    """生成市场仪表盘 HTML"""
    if not market:
        return '<p style="color:#8e8e93;font-size:12px">暂无市场数据</p>'

    match = market.get("match_result", {})
    ss = match.get("stop_signal", {})

    style_icon = match.get("market_icon", "📊")
    style_name = match.get("market_style", "未知")
    fit_score = match.get("fit_score", 0)
    is_tailwind = match.get("is_tailwind", False)
    is_headwind = match.get("is_headwind", False)
    hist_wr = match.get("historical_win_rate_estimate", 0)

    # 停手信号
    level = ss.get("level", "green")
    label = ss.get("label", "未知")
    action = ss.get("recommended_action", "")
    triggers = ss.get("triggers", [])

    light_class = "tm-stop-red" if level == "red" else "tm-stop-yellow" if level == "yellow" else "tm-stop-green"
    light_icon = "🔴" if level == "red" else "🟡" if level == "yellow" else "🟢"

    fit_color = "#34c759" if is_tailwind else "#ff3b30" if is_headwind else "#ff9500"
    fit_text = "顺风" if is_tailwind else "逆风" if is_headwind else "中等"

    triggers_html = "".join(f'<li style="font-size:11px;margin:2px 0">{t}</li>' for t in triggers[:3])

    return f'''
    <div class="tm-market-dash">
      <div class="tm-stop-light {light_class}">{light_icon}</div>
      <div style="flex:1">
        <div style="font-size:14px;font-weight:600">{style_icon} {style_name}</div>
        <div style="font-size:12px;margin-top:4px">匹配度: <b style="color:{fit_color}">{fit_score}分 · {fit_text}</b> | 历史胜率估计: {int(hist_wr*100)}%</div>
        <div style="font-size:12px;margin-top:6px;font-weight:600;color:{'#ff3b30' if level=='red' else '#ff9500' if level=='yellow' else '#34c759'}">停手信号: {label}</div>
        <div style="font-size:11px;color:#6e6e73;margin-top:2px">{action}</div>
        {"<ul style='margin:4px 0 0 16px'>"+triggers_html+"</ul>" if triggers_html else ""}
      </div>
    </div>'''


def _drawdown_section_html(drawdown):
    """生成回撤分析 HTML"""
    if not drawdown:
        return '<p style="color:#8e8e93;font-size:12px">暂无回撤数据</p>'

    pattern = drawdown.get("drawdown_pattern", {})
    panic = drawdown.get("panic_threshold", {})
    warnings = drawdown.get("warnings", [])
    advice = drawdown.get("advice", [])

    pattern_icon = pattern.get("icon", "🤔")
    pattern_name = pattern.get("name", "未知")
    threshold = panic.get("threshold_pct", 0)
    level_name = panic.get("level_name", "")

    advice_html = "".join(f'<div style="font-size:11px;margin:3px 0;color:#6e6e73">· {a}</div>' for a in advice[:3])
    warn_html = "".join(f'<div style="font-size:11px;margin:3px 0;color:#ff3b30">⚠ {w}</div>' for w in warnings[:2])

    bar_pct = min(100, max(5, threshold * 5))

    return f'''
    <div class="tm-drawdown">
      <div class="tm-drawdown-pattern">{pattern_icon} {pattern_name}</div>
      <div style="font-size:12px;margin-top:4px">恐慌阈值: <b>-{threshold}%</b> ({level_name})</div>
      <div class="tm-drawdown-bar"><div class="tm-drawdown-fill" style="width:{bar_pct}%"></div></div>
      {advice_html}
      {warn_html}
    </div>'''


def _mirror_comparison_html(mirror_data):
    """生成镜子人对比 HTML"""
    if not mirror_data:
        return '<p style="color:#8e8e93;font-size:12px">暂无镜子人对比数据</p>'

    score = mirror_data.get("divergence_score", 0)
    summary = mirror_data.get("summary", "")
    actions = mirror_data.get("mirror_actions", [])

    rows = ""
    for a in actions[:8]:
        cls = "diverge" if a.get("divergence") else "align"
        icon = "❌" if a.get("divergence") else "✅"
        rows += f'''<tr>
  <td>{a.get("scene","")}</td>
  <td>{a.get("you_did","")}</td>
  <td>{a.get("mirror_would","")}</td>
  <td class="{cls}">{icon}</td>
</tr>'''

    score_color = "#ff3b30" if score > 50 else "#ff9500" if score > 25 else "#34c759"

    return f'''
    <div style="margin-bottom:10px">
      <span style="font-size:13px">偏差分数: <b style="color:{score_color};font-size:18px">{score}%</b></span>
      <span style="font-size:11px;color:#6e6e73;margin-left:12px">{summary}</span>
    </div>
    <table class="tm-mirror">
      <thead><tr><th>场景</th><th>你的操作</th><th>镜子人预判</th><th>一致</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>'''


def generate_radar_report(profile: dict, benchmark: dict = None,
                          market: dict = None, drawdown: dict = None,
                          mirror_comparison: dict = None,
                          output_path: str = None) -> str:
    """生成含 24 维雷达图的完整自包含 HTML 报告"""

    template_path = os.path.join(ASSETS_DIR, "profile_radar.html")
    try:
        with open(template_path) as f:
            template = f.read()
    except FileNotFoundError:
        print(f"  ✗ 报告模板不存在: {template_path}")
        return output_path or ""

    dims = profile.get("dimensions", {})
    archetype = profile.get("archetype", {})

    # ── 雷达图标签缩写（24标签太密） ──
    SHORT = {
        "交易频率": "频率", "持仓周期": "持仓", "追涨倾向": "追涨", "抄底倾向": "抄底",
        "止损纪律": "止损", "止盈节奏": "止盈", "仓位集中度": "集中", "情绪驱动系数": "情绪驱动",
        "盈亏分布模式": "盈亏", "交易时机偏好": "时机", "换股频率": "换股", "风控执行力": "风控",
        "回撤容忍度": "回撤", "盈亏比不对称": "盈亏比", "信息依赖度": "信息", "社交影响力": "社交",
        "情绪脆弱度": "情绪", "知行合一度": "知行", "日内交易占比": "日内", "隔夜持仓偏向": "隔夜",
        "决策速度": "决策", "盈利后行为": "盈利后", "亏损后行为": "亏损后", "胜率趋势": "胜率",
    }

    # ── 雷达图数据（用户） ──
    radar_data = []
    for key, d in sorted(dims.items(), key=lambda x: x[1].get("group", "")):
        full_name = d['name']
        short = SHORT.get(full_name, full_name[:4])
        radar_data.append({
            "name": f"{d.get('icon','')}{short}",
            "score": d["score"],
            "group": d.get("group", ""),
        })
    template = template.replace("{{RADAR_DATA}}", json.dumps(radar_data, ensure_ascii=False))

    # ── 雷达图数据（大师叠加） ──
    master_radar = []
    if benchmark and benchmark.get("best_match"):
        best_master = benchmark["best_match"].get("master", {})
        master_dims = best_master.get("dimensions", {})
        # 大师维度是 1-10，需要映射到 1-100
        for key, d in sorted(dims.items(), key=lambda x: x[1].get("group", "")):
            dim_name = d["name"]
            m_score = master_dims.get(dim_name, 5) * 10  # 1-10 → 1-100
            master_radar.append({"name": f"{d.get('icon','')}{SHORT.get(d['name'], d['name'][:4])}", "score": m_score, "group": d.get("group", "")})
    template = template.replace("{{RADAR_DATA_MASTER}}", json.dumps(master_radar, ensure_ascii=False))

    # ── 维度详情条 ──
    dim_bars = "".join(_dim_bar_html(k, d) for k, d in sorted(dims.items(), key=lambda x: x[1].get("group", "") + x[1]["name"]))
    template = template.replace("{{DIMENSION_BARS}}", dim_bars)

    # ── 分组标签 ──
    groups = sorted(set(d.get("group", "") for d in dims.values()))
    group_tabs = "\n".join(f'<div class="tm-tab" onclick="showGroup(\'{g}\', this)">{g}</div>' for g in groups)
    template = template.replace("{{GROUP_TABS}}", group_tabs)

    # ── 标题 ──
    template = template.replace("{{PROFILE_TITLE}}", f"🧬 你的 24 维交易人格画像 · {profile.get('profile_id','')}")
    template = template.replace("{{OVERALL_SCORE}}", f"{profile['overall_score']}/100")
    template = template.replace("{{ARCHETYPE_NAME}}", f"{archetype.get('type','')} · 置信度{archetype.get('confidence','')}%")
    template = template.replace("{{ARCHETYPE_DESC}}", archetype.get("description", ""))

    # ── 优势/弱项标签 ──
    strong = [d for d in dims.values() if d["score"] > 65]
    weak = [d for d in dims.values() if d["score"] < 40]
    strength_tags = "".join(f'<span class="tm-badge" style="background:#EAF3DE;color:#3B6D11;border-color:#C5E1A5">{d["icon"]} {d["name"]} {d["score"]}</span>' for d in strong[:6]) or "暂无明显优势维度"
    weak_tags = "".join(f'<span class="tm-badge" style="background:#FCEBEB;color:#A32D2D;border-color:#F5C6CB">{d["icon"]} {d["name"]} {d["score"]}</span>' for d in weak[:6]) or "没有明显短板"
    template = template.replace("{{STRENGTH_TAGS}}", strength_tags)
    template = template.replace("{{WEAKNESS_TAGS}}", weak_tags)

    # ── 建议 ──
    suggestions_html = ""
    if drawdown:
        pattern = drawdown.get("drawdown_pattern", {})
        suggestions_html += f'<div class="tm-sug" style="border-color:#ff3b30;background:#FCEBEB">📉 回撤模式: {pattern.get("name","")} — 详见回撤分析面板</div>'
    for rank, s in enumerate(profile.get("growth_suggestions", [])):
        color = "#ff3b30" if rank == 0 else "#ff9500" if rank == 1 else "#1677ff"
        bg = "#FCEBEB" if rank == 0 else "#FFF8EE" if rank == 1 else "#E6F1FB"
        suggestions_html += f'<div class="tm-sug" style="border-color:{color};background:{bg}">{s["priority"]}. {s["action"]}</div>'
    if market:
        ss = market.get("match_result", {}).get("stop_signal", {})
        if ss.get("level") == "red":
            suggestions_html += f'<div class="tm-sug" style="border-color:#ff3b30;background:#FCEBEB">🔴 停手信号: {ss.get("recommended_action","")}</div>'
    template = template.replace("{{SUGGESTIONS}}", suggestions_html or '<div class="tm-sug" style="border-color:#34c759;background:#EAF3DE">暂无特别建议，继续保持</div>')

    # ── 新增：市场仪表盘 ──
    template = template.replace("{{MARKET_DASHBOARD}}", _market_dashboard_html(market))

    # ── 新增：回撤分析 ──
    template = template.replace("{{DRAWDOWN_SECTION}}", _drawdown_section_html(drawdown))

    # ── 新增：大师对标 ──
    template = template.replace("{{MASTER_CARDS}}", _master_cards_html(benchmark))

    # ── 新增：镜子人对比 ──
    template = template.replace("{{MIRROR_COMPARISON}}", _mirror_comparison_html(mirror_comparison))

    # ── 时间戳 ──
    template = template.replace("{{CREATED_AT}}", datetime.now().strftime("%Y-%m-%d %H:%M"))

    if output_path:
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w") as f:
            f.write(template)
        return output_path
    return template


# ── 回测报告生成 ──────────────────────────────────────────

def generate_backtest_report(result, output_path=None):
    """生成回测结果的自包含 HTML 报告"""
    from config import BACKTEST_TEMPLATE_PATH

    template_path = BACKTEST_TEMPLATE_PATH
    if not os.path.exists(template_path):
        return None

    with open(template_path) as f:
        template = f.read()

    d = result if isinstance(result, dict) else result.to_dict()

    # 基本替换
    template = template.replace("{{STRATEGY_NAME}}", d.get("strategy_name", "未知"))
    template = template.replace("{{PERIOD}}", d.get("period", ""))
    template = template.replace("{{INITIAL_CASH}}", f"{d.get('initial_cash', 100000):,.0f}")
    template = template.replace("{{CREATED_AT}}", datetime.now().strftime("%Y-%m-%d %H:%M"))

    # 指标
    total_ret = d.get("total_return", 0)
    annual_ret = d.get("annual_return", 0)
    alpha = d.get("alpha", 0)

    def _ret_class(v):
        return "positive" if v > 0 else "negative" if v < 0 else "neutral"

    template = template.replace("{{TOTAL_RETURN}}", f"{total_ret:+.2f}")
    template = template.replace("{{TOTAL_RETURN_CLASS}}", _ret_class(total_ret))
    template = template.replace("{{ANNUAL_RETURN}}", f"{annual_ret:+.2f}")
    template = template.replace("{{ANNUAL_RETURN_CLASS}}", _ret_class(annual_ret))
    template = template.replace("{{SHARPE_RATIO}}", f"{d.get('sharpe_ratio', 0):.2f}")
    template = template.replace("{{MAX_DRAWDOWN}}", f"{d.get('max_drawdown', 0):.2f}")
    template = template.replace("{{WIN_RATE}}", f"{d.get('win_rate', 0):.1f}")
    template = template.replace("{{PROFIT_FACTOR}}", f"{d.get('profit_factor', 0):.2f}")
    template = template.replace("{{TOTAL_TRADES}}", str(d.get("total_trades", 0)))
    template = template.replace("{{ALPHA}}", f"{alpha:+.2f}")
    template = template.replace("{{ALPHA_CLASS}}", _ret_class(alpha))

    # 净值曲线数据
    equity_curve = d.get("equity_curve", [])
    template = template.replace("{{EQUITY_DATA}}", json.dumps(equity_curve, ensure_ascii=False))
    template = template.replace("{{BENCHMARK_DATA}}", "[]")  # 基准数据暂为空

    # 月度收益热力图
    monthly = d.get("monthly_returns", {})
    heatmap_html = ""
    for month, ret in monthly.items():
        cls = "hm-pos" if ret > 0 else "hm-neg" if ret < 0 else "hm-zero"
        heatmap_html += f'<div class="heatmap-cell {cls}"><div class="month">{month}</div><div class="ret">{ret:+.1f}%</div></div>'
    template = template.replace("{{MONTHLY_HEATMAP}}", heatmap_html)

    # 策略摘要
    strategy = d.get("strategy_name", "")
    summary_html = ""
    entry_rules = d.get("entry", [])
    exit_rules = d.get("exit", [])
    for r in entry_rules:
        summary_html += f'<div class="rule">入场: {r.get("indicator", "")} {r.get("condition", "")}</div>'
    for r in exit_rules:
        summary_html += f'<div class="rule">出场: {r.get("indicator", "")} {r.get("condition", "")}</div>'
    if not summary_html:
        summary_html = '<div class="rule">策略配置信息不可用</div>'
    template = template.replace("{{STRATEGY_SUMMARY}}", summary_html)

    # 交易明细
    trades = d.get("trades", [])
    sell_trades = [t for t in trades if t.get("action") == "sell"]
    rows_html = ""
    for t in sell_trades[-50:]:  # 最多显示 50 笔
        pnl = t.get("pnl", 0)
        pnl_cls = "positive" if pnl > 0 else "negative"
        rows_html += f'''<tr>
  <td>{t.get("date","")}</td>
  <td>{t.get("symbol","")}</td>
  <td class="sell">卖出</td>
  <td>¥{t.get("price",0):.2f}</td>
  <td>{t.get("qty",0)}</td>
  <td class="{pnl_cls}">¥{pnl:+.0f}</td>
  <td>{t.get("hold_days","-")}</td>
</tr>'''
    template = template.replace("{{TRADES_ROWS}}", rows_html)

    if output_path:
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w") as f:
            f.write(template)
        return output_path
    return template


# ── CLI ──────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="可视化报告生成器 v3.0")
    p.add_argument("--profile", required=True)
    p.add_argument("--benchmark")
    p.add_argument("--market")
    p.add_argument("--drawdown")
    p.add_argument("--mirror")
    p.add_argument("--output", required=True)
    args = p.parse_args()

    def _load(path):
        if path and os.path.exists(path):
            with open(path) as f:
                return json.load(f)
        return None

    path = generate_radar_report(
        _load(args.profile), _load(args.benchmark),
        _load(args.market), _load(args.drawdown),
        _load(args.mirror), args.output,
    )
    print(f"报告已生成: {path}")
