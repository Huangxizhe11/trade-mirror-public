#!/usr/bin/env python3
"""
交易镜 · CLI 统一入口 v2.4
TradeMirror CLI — 交互式菜单 + 命令行模式

Usage:
    python trade_mirror.py              # 交互式菜单
    python trade_mirror.py --demo       # 一键 demo 全链路
    python trade_mirror.py analyze trades.json
    python trade_mirror.py report trades.json
"""

import json
import os
import sys
import argparse
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))

from config import (
    PROJECT_ROOT, DATA_DIR, DEMO_DIR, PROFILE_DIR, REPORTS_DIR,
    MASTERS_PRESET_DIR, MASTERS_CUSTOM_DIR, ACCOUNTS_DIR,
    ASSETS_DIR, USER_DATA_ROOT, C,
)
from profile_engine import calculate_profile, generate_demo_trades, generate_demo_chat
from market_matcher import run_matcher
from drawdown_analyzer import analyze_drawdown
from master_benchmark import match_master, load_all_masters
from master_backtest import (
    roundtable_summary, mirror_vs_user, build_mirror_profile,
    master_system_prompt, load_master, persona_prompt,
)
from user_identity import (
    user_dashboard, dashboard_text, generate_tags, assess_maturity,
    check_achievements, growth_curve,
)
from survey_engine import analyze_data_coverage, generate_survey_plan
from report_gen import generate_radar_report


# ── ANSI 工具 ──────────────────────────────────────────

def banner():
    print(f"""
{C.BOLD}{C.BLUE}╔══════════════════════════════════════════════════╗
║         🪞 交易镜 TradeMirror v2.4              ║
║         AI 个人交易教练 · 24 维画像引擎          ║
╚══════════════════════════════════════════════════╝{C.RESET}
""")


def dim_bar(score, width=25):
    """生成 ANSI 彩色维度条"""
    filled = int(width * score / 100)
    if score >= 70:
        color = C.GREEN
    elif score >= 50:
        color = C.BLUE
    elif score >= 35:
        color = C.YELLOW
    else:
        color = C.RED
    bar = f"{color}{'█' * filled}{C.GRAY}{'░' * (width - filled)}{C.RESET}"
    return f"{bar} {color}{score}{C.RESET}"


def stop_light(level):
    if level == "red":
        return f"{C.RED}🔴 停手{C.RESET}"
    elif level == "yellow":
        return f"{C.YELLOW}🟡 谨慎{C.RESET}"
    return f"{C.GREEN}🟢 正常{C.RESET}"


def print_header(title):
    print(f"\n{C.BOLD}{C.BLUE}{'─' * 50}")
    print(f"  {title}")
    print(f"{'─' * 50}{C.RESET}\n")


def print_kv(key, value, indent=2):
    spaces = " " * indent
    print(f"{spaces}{C.GRAY}{key}:{C.RESET} {value}")


# ── 核心功能 ──────────────────────────────────────────

def _load_json(path, label="文件"):
    """安全加载 JSON 文件"""
    try:
        with open(path) as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f"  {C.RED}✗ {label} JSON 格式错误: {e}{C.RESET}")
        return None
    except FileNotFoundError:
        print(f"  {C.RED}✗ {label} 不存在: {path}{C.RESET}")
        return None


def cmd_analyze(trades_path, chat_path=None, output_dir=None):
    """完整分析流程"""
    if output_dir is None:
        output_dir = REPORTS_DIR
    os.makedirs(output_dir, exist_ok=True)

    trades = _load_json(trades_path, "交割单")
    if trades is None:
        return
    chat_data = _load_json(chat_path, "聊天数据") if chat_path else None

    print_header(f"🧬 交易分析 · {len(trades)} 笔交易")

    # 1. 画像
    print(f"  {C.CYAN}[1/6]{C.RESET} 生成 24 维画像...")
    profile = calculate_profile(trades, chat_data)
    _save_json(profile, output_dir, "profile.json")
    print(f"  {C.GREEN}✓{C.RESET} 综合评分: {C.BOLD}{profile['overall_score']}/100{C.RESET}")
    print(f"  {C.GREEN}✓{C.RESET} 交易风格: {profile['archetype']['type']}")

    # 2. 市场匹配
    print(f"\n  {C.CYAN}[2/6]{C.RESET} 市场风格匹配...")
    market = run_matcher(profile)
    _save_json(market, output_dir, "market_match.json")
    m = market["match_result"]
    ss = m["stop_signal"]
    print(f"  {C.GREEN}✓{C.RESET} {m['market_icon']} {m['market_style']} · 匹配度 {m['fit_score']}分")
    print(f"  {C.GREEN}✓{C.RESET} 停手信号: {stop_light(ss['level'])} {ss['label']}")

    # 3. 大师对标
    print(f"\n  {C.CYAN}[3/6]{C.RESET} 高手对标...")
    masters = load_all_masters()
    benchmark = match_master(profile, masters)
    _save_json(benchmark, output_dir, "benchmark.json")
    best = benchmark["best_match"]
    print(f"  {C.GREEN}✓{C.RESET} 最匹配: {C.BOLD}{best['name']}{C.RESET} (相似度 {best['similarity']}%)")

    # 4. 回撤分析
    print(f"\n  {C.CYAN}[4/6]{C.RESET} 回撤行为分析...")
    drawdown = analyze_drawdown(profile, trades)
    _save_json(drawdown, output_dir, "drawdown.json")
    pat = drawdown["drawdown_pattern"]
    panic = drawdown["panic_threshold"]
    print(f"  {C.GREEN}✓{C.RESET} {pat['icon']} {pat['name']} · 恐慌阈值 -{panic['threshold_pct']}%")

    # 5. 镜子人对比
    print(f"\n  {C.CYAN}[5/6]{C.RESET} 镜子人对比...")
    mirror = mirror_vs_user(profile, trades)
    _save_json(mirror, output_dir, "mirror_comparison.json")
    score_c = C.RED if mirror["divergence_score"] > 50 else C.YELLOW if mirror["divergence_score"] > 25 else C.GREEN
    print(f"  {C.GREEN}✓{C.RESET} 偏差分数: {score_c}{mirror['divergence_score']}%{C.RESET}")

    # 6. 问卷覆盖
    print(f"\n  {C.CYAN}[6/6]{C.RESET} 问卷覆盖分析...")
    coverage = analyze_data_coverage(profile)
    _save_json(coverage, output_dir, "questionnaire_coverage.json")
    print(f"  {C.GREEN}✓{C.RESET} 缺口维度: {len(coverage['dimensions_need_survey'])} 个")

    # 生成 HTML 报告
    print(f"\n  {C.CYAN}📄{C.RESET} 生成 HTML 报告...")
    html_path = os.path.join(output_dir, "profile_radar.html")
    generate_radar_report(profile, benchmark, market, drawdown, mirror, html_path)
    print(f"  {C.GREEN}✓{C.RESET} {html_path}")

    # 成就
    ach = check_achievements(profile)
    if ach["unlocked_count"] > 0:
        print(f"\n  {C.YELLOW}🏆 成就解锁: {ach['unlocked_count']}/{ach['total']}{C.RESET}")
        for a in ach["unlocked"][:5]:
            print(f"    {a['icon']} {a['name']} — {a['description']}")

    print(f"\n{C.GREEN}{C.BOLD}  分析完成！{C.RESET}")
    print(f"  输出目录: {output_dir}")
    return profile


def cmd_demo():
    """一键 demo 全链路"""
    print_header("🎮 Demo 模式 · 全链路演示")

    # 加载 demo 数据
    trades_path = os.path.join(DEMO_DIR, "demo_trades.json")
    chat_path = os.path.join(DEMO_DIR, "demo_chat.json")

    if not os.path.exists(trades_path):
        print(f"  {C.YELLOW}⚠ demo 数据不存在，自动生成...{C.RESET}")
        trades = generate_demo_trades()
        chat = generate_demo_chat()
        os.makedirs(DEMO_DIR, exist_ok=True)
        with open(trades_path, "w") as f:
            json.dump(trades, f, ensure_ascii=False, indent=2)
        with open(chat_path, "w") as f:
            json.dump(chat, f, ensure_ascii=False, indent=2)
    else:
        with open(trades_path) as f:
            trades = json.load(f)
        with open(chat_path) as f:
            chat = json.load(f)

    print(f"  📊 交易数据: {len(trades)} 笔")
    print(f"  💬 聊天数据: {'有' if chat else '无'}")

    profile = cmd_analyze(trades_path, chat_path)

    # 额外：大师圆桌会
    print_header("🎤 大师圆桌会")
    rt = roundtable_summary("退潮防御")
    print(rt["summary"])

    # 额外：用户看板
    print_header("📋 个人看板")
    dash = user_dashboard(profile)
    print(dashboard_text(dash))

    # 成长曲线
    growth = growth_curve()
    if growth.get("snapshots"):
        print_header("📈 成长趋势")
        print(f"  数据范围: {growth.get('period', '')}")
        for k, v in growth.get("trends", {}).items():
            print(f"    {k}: {v}")

    print(f"\n{C.GREEN}{C.BOLD}  Demo 完成！{C.RESET}")
    html_path = os.path.join(REPORTS_DIR, 'profile_radar.html')
    import platform as _plat
    sys_name = _plat.system()
    opener = "open" if sys_name == "Darwin" else "xdg-open" if sys_name == "Linux" else "start"
    print(f"  打开 HTML 报告: {opener} {html_path}")


def cmd_identity():
    """用户看板"""
    dash = user_dashboard()
    if "error" in dash:
        print(f"  {C.RED}✗ {dash['error']}{C.RESET}")
        return
    print(dashboard_text(dash))


def cmd_masters():
    """大师列表"""
    masters = load_all_masters()
    items = masters.values() if isinstance(masters, dict) else masters
    count = 0
    print_header(f"📚 大师库 · {len(masters)} 位")
    for m in items:
        try:
            name = m.get("name", "?")
            cat = m.get("category", "")
            dims = m.get("dimensions", {})
            chase = dims.get("追涨倾向", "?")
            hold = dims.get("持仓周期", "?")
            stop = dims.get("止损纪律", "?")
            print(f"  {C.BOLD}{name}{C.RESET} ({cat})  追涨:{chase} 持仓:{hold} 止损:{stop}")
            count += 1
        except (AttributeError, TypeError):
            pass
    print(f"\n  共 {count} 位大师")


def cmd_master_detail(name):
    """查看大师详情"""
    m = load_master(name)
    if not m:
        print(f"  {C.RED}✗ 未找到大师: {name}{C.RESET}")
        return
    print_header(f"⚔️ {m['name']}")
    print(f"  分类: {m.get('category', '')}")
    print(f"  哲学: {m.get('philosophy', '')}")
    print(f"  风格: {m.get('trading_style', '')}")
    dims = m.get("dimensions", {})
    if dims:
        print(f"\n  维度:")
        for k, v in dims.items():
            if isinstance(v, (int, float)):
                print(f"    {k}: {dim_bar(v * 10, 10)}")
    quotes = m.get("quotes", [])
    if quotes:
        print(f"\n  信条:")
        for q in quotes[:3]:
            print(f"    \"{q}\"")


def cmd_roundtable(market_style="退潮防御"):
    """大师圆桌会"""
    print_header(f"🎤 大师圆桌会 · {market_style}")
    rt = roundtable_summary(market_style)
    print(rt["summary"])


def cmd_survey():
    """问卷覆盖分析"""
    profile_path = os.path.join(PROFILE_DIR, "profile.json")
    if not os.path.exists(profile_path):
        print(f"  {C.RED}✗ 请先运行分析 (trade_mirror.py analyze){C.RESET}")
        return
    with open(profile_path) as f:
        profile = json.load(f)
    coverage = analyze_data_coverage(profile)
    print_header("📋 问卷覆盖分析")
    print(f"  缺口维度: {len(coverage['dimensions_need_survey'])} 个")
    print(f"  建议题数: {coverage['survey_question_count_estimate']} 题")
    print(f"  问卷权重: {coverage['survey_weight']*100:.0f}%")
    for d in coverage.get("dimensions_need_survey", [])[:8]:
        print(f"    · {d.get('name', d.get('key', ''))}: 覆盖度 {d.get('coverage', 0):.0%}")


def cmd_report(trades_path, chat_path=None):
    """生成完整报告"""
    cmd_analyze(trades_path, chat_path)


def cmd_growth():
    """成长曲线"""
    growth = growth_curve()
    if not growth.get("snapshots"):
        print(f"  {C.YELLOW}⚠ {growth.get('message', '暂无数据')}{C.RESET}")
        return
    print_header("📈 成长趋势")
    print(f"  数据范围: {growth.get('period', '')}")
    print(f"  总分变化: {growth.get('score_delta', 0):+.1f}")
    for k, v in growth.get("trends", {}).items():
        print(f"    {k}: {v}")
    improving = growth.get("improving", [])
    declining = growth.get("declining", [])
    if improving:
        print(f"\n  {C.GREEN}提升维度:{C.RESET} {', '.join(improving)}")
    if declining:
        print(f"  {C.RED}下降维度:{C.RESET} {', '.join(declining)}")


def cmd_mirror():
    """镜子人对比"""
    profile_path = os.path.join(PROFILE_DIR, "profile.json")
    if not os.path.exists(profile_path):
        print(f"  {C.RED}✗ 请先运行分析{C.RESET}")
        return
    with open(profile_path) as f:
        profile = json.load(f)

    # 优先找真实数据，其次 demo 数据
    trades_path = None
    for candidate in [
        os.path.join(REPORTS_DIR, "..", "raw", "last_trades.json"),
        os.path.join(DEMO_DIR, "demo_trades.json"),
    ]:
        if os.path.exists(candidate):
            trades_path = candidate
            break

    if not trades_path:
        print(f"  {C.YELLOW}⚠ 无交易数据，仅生成镜子人档案{C.RESET}")
        mirror = build_mirror_profile()
        print(f"  {C.GREEN}✓{C.RESET} 镜子人档案已生成")
        return

    trades = _load_json(trades_path, "交易数据")
    if trades is None:
        return

    mirror = mirror_vs_user(profile, trades)
    print_header("🪞 镜子人对比")
    score = mirror["divergence_score"]
    score_c = C.RED if score > 50 else C.YELLOW if score > 25 else C.GREEN
    print(f"  偏差分数: {score_c}{score}%{C.RESET}")
    print(f"  {mirror['summary']}")
    for a in mirror.get("mirror_actions", [])[:8]:
        icon = f"{C.RED}✗{C.RESET}" if a.get("divergence") else f"{C.GREEN}✓{C.RESET}"
        print(f"    {icon} {a['scene']}: 你→{a['you_did']} | 镜子→{a['mirror_would']}")


# ── 交互式菜单 ────────────────────────────────────────

def interactive_menu():
    banner()
    while True:
        print(f"{C.BOLD}  选择功能:{C.RESET}")
        print(f"    {C.CYAN}1{C.RESET} · 完整分析 (导入交割单)")
        print(f"    {C.CYAN}2{C.RESET} · 个人看板")
        print(f"    {C.CYAN}3{C.RESET} · 大师库")
        print(f"    {C.CYAN}4{C.RESET} · 大师圆桌会")
        print(f"    {C.CYAN}5{C.RESET} · 镜子人对比")
        print(f"    {C.CYAN}6{C.RESET} · 成长曲线")
        print(f"    {C.CYAN}7{C.RESET} · 问卷覆盖")
        print(f"    {C.CYAN}8{C.RESET} · Demo 演示")
        print(f"    {C.CYAN}0{C.RESET} · 退出")
        print()

        try:
            choice = input(f"  {C.BOLD}>{C.RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if choice == "1":
            path = input("  交割单路径: ").strip()
            if path and os.path.exists(path):
                chat = input("  聊天数据路径 (回车跳过): ").strip()
                cmd_analyze(path, chat if chat else None)
            else:
                print(f"  {C.RED}✗ 文件不存在{C.RESET}")
        elif choice == "2":
            cmd_identity()
        elif choice == "3":
            cmd_masters()
        elif choice == "4":
            style = input("  市场风格 (回车默认退潮防御): ").strip()
            cmd_roundtable(style or "退潮防御")
        elif choice == "5":
            cmd_mirror()
        elif choice == "6":
            cmd_growth()
        elif choice == "7":
            cmd_survey()
        elif choice == "8":
            cmd_demo()
        elif choice == "0":
            print(f"\n  {C.GREEN}再见！{C.RESET}")
            break
        else:
            print(f"  {C.YELLOW}无效选择{C.RESET}")

        print()


# ── 工具函数 ──────────────────────────────────────────

def _save_json(data, directory, filename):
    path = os.path.join(directory, filename)
    with open(path, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


# ── CLI 入口 ──────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="交易镜 TradeMirror v2.4 · AI 个人交易教练",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python trade_mirror.py                    # 交互式菜单
  python trade_mirror.py --demo             # 一键 demo
  python trade_mirror.py analyze trades.json
  python trade_mirror.py analyze trades.json --chat chat.json
  python trade_mirror.py identity           # 个人看板
  python trade_mirror.py masters            # 大师列表
  python trade_mirror.py roundtable         # 圆桌会
  python trade_mirror.py mirror             # 镜子人
  python trade_mirror.py growth             # 成长曲线
""",
    )

    parser.add_argument('--version', action='version', version='TradeMirror v2.4')
    sub = parser.add_subparsers(dest="command")

    # demo
    sub.add_parser("demo", help="一键 demo 全链路")

    # analyze
    p_analyze = sub.add_parser("analyze", help="完整分析")
    p_analyze.add_argument("trades", help="交割单 JSON 路径")
    p_analyze.add_argument("--chat", help="聊天分析 JSON 路径")
    p_analyze.add_argument("--output", default=None, help="输出目录")

    # identity
    sub.add_parser("identity", help="个人看板")

    # masters
    sub.add_parser("masters", help="大师列表")

    # master detail
    p_master = sub.add_parser("master", help="大师详情")
    p_master.add_argument("name", help="大师名称")

    # roundtable
    p_rt = sub.add_parser("roundtable", help="大师圆桌会")
    p_rt.add_argument("--market", default="退潮防御", help="市场风格")

    # mirror
    sub.add_parser("mirror", help="镜子人对比")

    # growth
    sub.add_parser("growth", help="成长曲线")

    # survey
    sub.add_parser("survey", help="问卷覆盖分析")

    # report
    p_report = sub.add_parser("report", help="生成完整报告")
    p_report.add_argument("trades", help="交割单 JSON 路径")
    p_report.add_argument("--chat", help="聊天分析 JSON 路径")

    # --demo flag
    parser.add_argument("--demo", action="store_true", help="一键 demo 全链路")

    args = parser.parse_args()

    if args.demo or args.command == "demo":
        cmd_demo()
    elif args.command == "analyze":
        cmd_analyze(args.trades, args.chat, args.output)
    elif args.command == "identity":
        cmd_identity()
    elif args.command == "masters":
        cmd_masters()
    elif args.command == "master":
        cmd_master_detail(args.name)
    elif args.command == "roundtable":
        cmd_roundtable(args.market)
    elif args.command == "mirror":
        cmd_mirror()
    elif args.command == "growth":
        cmd_growth()
    elif args.command == "survey":
        cmd_survey()
    elif args.command == "report":
        cmd_report(args.trades, args.chat)
    else:
        interactive_menu()


if __name__ == "__main__":
    main()
