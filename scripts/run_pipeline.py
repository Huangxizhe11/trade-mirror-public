#!/usr/bin/env python3
"""
交易镜 · v24 完整流水线
TradeMirror v24 Pipeline — 24维画像 + 5大视图

一键运行:
    交割单 → 24维画像 → 市场匹配 → 高手对标 → 回撤分析 → 综合报告

Usage:
    python run_pipeline.py --input trades.json --output-dir ./output
    python run_pipeline.py --input trades.json --chat chat_analysis.json --output-dir ./output
    python run_pipeline.py --mode demo
"""

import json
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))
from config import REPORTS_DIR
from profile_engine import calculate_profile, generate_demo_trades, generate_demo_chat
from market_matcher import run_matcher
from drawdown_analyzer import analyze_drawdown
from master_benchmark import match_master, load_all_masters
from survey_engine import analyze_data_coverage, generate_survey_plan
from report_gen import generate_radar_report
from master_backtest import mirror_vs_user


def run_pipeline_v24(trades: list, chat_data: dict = None,
                    output_dir: str = None) -> dict:
    """v24 完整流水线"""
    if output_dir is None:
        output_dir = REPORTS_DIR
    os.makedirs(output_dir, exist_ok=True)

    print("=" * 60)
    print("🧬 交易镜 v24 流水线启动")
    print("=" * 60)

    # Step 1: 24维画像引擎
    print(f"\n📊 Step 1/6: 24维画像分析 ({len(trades)}笔交易)...")
    profile = calculate_profile(trades, chat_data)
    profile_path = os.path.join(output_dir, "profile.json")
    with open(profile_path, "w") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)
    dims = profile["dimensions"]
    print(f"   ✅ 综合评分: {profile['overall_score']}/100")
    print(f"   🏷️  交易风格: {profile['archetype']['type']}")
    print(f"   📡 数据源: {profile['data_sources']}")
    if profile.get("data_sources", {}).get("is_multimodal"):
        print(f"   🔮 多模态融合已激活")
    sources = [k for k, v in profile["data_sources"].items() if v]
    print(f"   📥 数据源: {', '.join(sources)}")

    # Step 2: 市场风格匹配
    print(f"\n📈 Step 2/6: 市场风格匹配 + 行为回测...")
    market_result = run_matcher(profile)
    market_path = os.path.join(output_dir, "market_match.json")
    with open(market_path, "w") as f:
        json.dump(market_result, f, ensure_ascii=False, indent=2)
    match_res = market_result["match_result"]
    heatmap = market_result["backtest_heatmap"]
    ss = match_res["stop_signal"]
    print(f"   📊 当前市场: {match_res['market_style']}")
    print(f"   🎯 匹配度: {match_res['fit_score']}分 | {'顺风' if match_res['is_tailwind'] else '逆风' if match_res['is_headwind'] else '中等'}")
    print(f"   {'🔴' if ss['level']=='red' else '🟡' if ss['level']=='yellow' else '🟢'} 停手信号: {ss['label']}")
    print(f"   📊 最佳市场: {heatmap['best_market']['style_name']} (胜率{heatmap['best_market']['estimated_win_rate']*100:.0f}%)")
    print(f"   📉 最差市场: {heatmap['worst_market']['style_name']} (胜率{heatmap['worst_market']['estimated_win_rate']*100:.0f}%)")

    # Step 3: 高手对标
    print(f"\n⚔️  Step 3/6: 高手对标分析...")
    masters = load_all_masters()
    benchmark = match_master(profile, masters)
    benchmark_path = os.path.join(output_dir, "benchmark.json")
    with open(benchmark_path, "w") as f:
        json.dump(benchmark, f, ensure_ascii=False, indent=2)
    best = benchmark["best_match"]
    print(f"   📚 大师库: {benchmark['master_count']}位大师")
    print(f"   🏆 最匹配: {best['name']} (相似度{best['similarity']}%)")
    print(f"   📋 场景数: {len(benchmark.get('scenarios', []))}个")

    # Step 4: 回撤行为分析
    print(f"\n📉 Step 4/6: 回撤行为分析...")
    drawdown = analyze_drawdown(profile, trades)
    drawdown_path = os.path.join(output_dir, "drawdown.json")
    with open(drawdown_path, "w") as f:
        json.dump(drawdown, f, ensure_ascii=False, indent=2)
    pattern = drawdown["drawdown_pattern"]
    panic = drawdown["panic_threshold"]
    print(f"   🧊 回撤模式: {pattern['icon']} {pattern['name']}")
    print(f"   ⚡ 恐慌阈值: -{panic['threshold_pct']}% ({panic['level_name']})")
    print(f"   ⚠️  警告: {len(drawdown.get('warnings', []))}条")

    # Step 5: 镜子人对比
    print(f"\n🪞 Step 5/6: 镜子人对比分析...")
    mirror_data = mirror_vs_user(profile, trades)
    mirror_path = os.path.join(output_dir, "mirror_comparison.json")
    with open(mirror_path, "w") as f:
        json.dump(mirror_data, f, ensure_ascii=False, indent=2)
    print(f"   🪞 偏差分数: {mirror_data['divergence_score']}%")
    print(f"   📝 {mirror_data['summary']}")

    # Step 6: 问卷覆盖分析
    print(f"\n📋 Step 6/6: 问卷覆盖分析...")
    coverage = analyze_data_coverage(profile)
    coverage_path = os.path.join(output_dir, "questionnaire_coverage.json")
    with open(coverage_path, "w") as f:
        json.dump(coverage, f, ensure_ascii=False, indent=2)
    print(f"   📊 数据覆盖维度: {len(coverage['dimensions_need_survey'])}个缺口")
    print(f"   📝 建议问卷题数: {coverage['survey_question_count_estimate']}题")
    print(f"   ⚖️  问卷权重: {coverage['survey_weight']*100:.0f}%")

    # ── 生成综合报告 ──
    print(f"\n📄 生成综合报告...")
    report = generate_report_v24(profile, market_result, benchmark, drawdown, coverage)
    report_path = os.path.join(output_dir, "report.md")
    with open(report_path, "w") as f:
        f.write(report)

    # ── 生成 HTML 雷达图报告 ──
    html_path = os.path.join(output_dir, "profile_radar.html")
    generate_radar_report(profile, benchmark, market_result, drawdown, mirror_data, html_path)
    print(f"   🎨 HTML 雷达图: {html_path}")

    # 最终总结
    print(f"\n{'='*60}")
    print(f"🎉 交易镜 v24 流水线完成！")
    print(f"{'='*60}")
    print(f"   📁 输出目录: {output_dir}")
    print(f"   🧬 画像: {profile_path}")
    print(f"   📈 市场: {market_path}")
    print(f"   ⚔️  对标: {benchmark_path}")
    print(f"   📉 回撤: {drawdown_path}")
    print(f"   🪞 镜子人: {mirror_path}")
    print(f"   📋 问卷: {coverage_path}")
    print(f"   📄 报告: {report_path}")
    print(f"   🎨 雷达图: {html_path}")
    print(f"{'='*60}")

    return {
        "profile": profile,
        "market_match": market_result,
        "benchmark": benchmark,
        "drawdown": drawdown,
        "coverage": coverage,
        "report_path": report_path,
    }


def generate_report_v24(profile, market, benchmark, drawdown, coverage) -> str:
    """生成 v24 综合报告"""
    dims = profile["dimensions"]
    archetype = profile["archetype"]
    match = market["match_result"]
    heatmap = market["backtest_heatmap"]
    best_m = benchmark["best_match"]
    ss = match["stop_signal"]

    # 分组渲染维度表
    groups = {"交易节奏": [], "行为模式": [], "风险控制": [], "心理特征": [],
              "结果评估": [], "决策模式": [], "自我认知": []}
    for k, v in dims.items():
        g = v.get("group", "其他")
        groups.setdefault(g, []).append(v)

    dims_section = ""
    for group_name, items in groups.items():
        if not items:
            continue
        dims_section += f"\n### {group_name}\n\n| 维度 | 得分 | 评级 |\n|------|------|------|\n"
        for v in items:
            bar = "█" * int(v["score"] / 10) + "░" * (10 - int(v["score"] / 10))
            survey_tag = " [问卷调整]" if v.get("survey_adjusted") else ""
            dims_section += f"| {v['icon']} {v['name']} | {bar} {v['score']}{survey_tag} | {v['level']} |\n"

    # 行为回测热力图
    heatmap_section = "| 市场风格 | 预估胜率 | 评级 | 建议 |\n|------|------|------|------|\n"
    for sk, sv in heatmap["heatmap"].items():
        heatmap_section += f"| {sv['icon']} {sv['style_name']} | {sv['estimated_win_rate']*100:.0f}% | {sv['rating']} | {sv['recommendation']} |\n"

    return f"""# 🧬 交易镜 · 个人交易复盘报告 v24
*TradeMirror v24 · {profile.get('created_at', '')}*

---

## 📊 24维交易人格画像

**综合评分**: {profile['overall_score']}/100  
**交易风格**: {archetype['type']}（置信度 {archetype['confidence']}%）  
**风格解读**: {archetype['description']}  
**数据源**: {', '.join(k for k,v in profile['data_sources'].items() if v)}
{dims_section}

---

## 📈 当前市场匹配

**市场风格**: {match['market_icon']} {match['market_style']}  
**匹配度**: {match['fit_score']}分 | {'🔥 顺风' if match['is_tailwind'] else '⛔ 逆风' if match['is_headwind'] else '⚡ 中等'}  
**历史胜率估计**: {match['historical_win_rate_estimate']*100:.0f}%

### 停手信号: {ss['label']}

{chr(10).join('- ' + t for t in ss['triggers'])}

**建议**: {ss['recommended_action']}

### 行为回测热力图

{heatmap_section}

---

## ⚔️ 高手对标

**最匹配高手**: {best_m['name']}（相似度 {best_m['similarity']}%）  
**流派**: {best_m['master'].get('category', '')}  
{chr(10).join(f'> "{q}"' for q in best_m['master'].get('quotes', [])[:2])}

### 最大差距

{chr(10).join(f'- **{g["dimension_name"]}**: 你{g["your_score"]}分 vs {g["direction"]}(差{abs(g["gap"])}分)' for g in benchmark['dimension_gaps']['largest_gaps'][:3])}

### 场景对比

{chr(10).join(f'''
### {s['scene']}
> {s['comparison']}
''' for s in benchmark.get('scenarios', [])[:3])}

---

## 📉 回撤行为分析

**回撤模式**: {drawdown['drawdown_pattern']['icon']} {drawdown['drawdown_pattern']['name']}  
**恐慌阈值**: -{drawdown['panic_threshold']['threshold_pct']}% ({drawdown['panic_threshold']['level_name']})

{chr(10).join(f'- {adv}' for adv in drawdown.get('advice', [])[:3])}

---

## 📋 画像完整度

- 数据已覆盖: {18 - coverage['survey_question_count_estimate']//2}个维度
- 需问卷补充: {coverage['survey_question_count_estimate']//2}个维度
- 问卷权重: {coverage['survey_weight']*100:.0f}%

---

> *报告由 交易镜 TradeMirror v24 生成 · 仅供学习参考 · 不构成投资建议*
"""


# ── CLI ──────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="交易镜 v24 流水线")
    p.add_argument("--input", help="trades.json")
    p.add_argument("--chat", help="chat_analysis.json (可选)")
    p.add_argument("--output-dir", default="./output")
    p.add_argument("--mode", choices=["demo","run"], default="run")
    args = p.parse_args()

    if args.mode == "demo":
        trades = generate_demo_trades()
        chat = generate_demo_chat()
        result = run_pipeline_v24(trades, chat, args.output_dir)
    else:
        if not args.input:
            print("错误: --input 必填 (或使用 --mode demo)")
            sys.exit(1)
        with open(args.input) as f:
            trades = json.load(f)
        chat = None
        if args.chat and os.path.exists(args.chat):
            with open(args.chat) as f:
                chat = json.load(f)
        result = run_pipeline_v24(trades, chat, args.output_dir)
