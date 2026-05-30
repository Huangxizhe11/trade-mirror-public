#!/usr/bin/env python3
"""
交易镜 · CLI 统一入口 v3.0
TradeMirror CLI — 交互式菜单 + 命令行模式

Usage:
    python trade_mirror.py              # 交互式菜单
    python trade_mirror.py --demo       # 一键 demo 全链路
    python trade_mirror.py analyze trades.json
    python trade_mirror.py screen --master 巴菲特
    python trade_mirror.py strategy clone 巴菲特
    python trade_mirror.py backtest strategy.json --demo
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
    ASSETS_DIR, USER_DATA_ROOT, DEFAULT_SYMBOLS, C,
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
from report_gen import generate_radar_report, generate_backtest_report
from strategy_engine import (
    generate_strategy, list_templates, describe_strategy,
    save_strategy, load_strategy, match_strategy_for_profile,
)
from backtest_engine import BacktestEngine, run_demo_backtest, _print_result as print_backtest_result
from stock_screener import screen_stocks, FILTER_REGISTRY


# ── ANSI 工具 ──────────────────────────────────────────

def banner():
    """打印应用标题横幅"""
    print(f"""
{C.BOLD}{C.BLUE}╔══════════════════════════════════════════════════╗
║         🪞 交易镜 TradeMirror v3.0              ║
║         AI 交易教练 · 画像 × 选股 × 策略 × 回测  ║
╚══════════════════════════════════════════════════╝{C.RESET}
""")


def dim_bar(score, width=25):
    """生成 ANSI 彩色维度进度条"""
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
    """返回停手信号的彩色文本"""
    if level == "red":
        return f"{C.RED}🔴 停手{C.RESET}"
    elif level == "yellow":
        return f"{C.YELLOW}🟡 谨慎{C.RESET}"
    return f"{C.GREEN}🟢 正常{C.RESET}"


def print_header(title):
    """打印带分隔线的标题"""
    print(f"\n{C.BOLD}{C.BLUE}{'─' * 50}")
    print(f"  {title}")
    print(f"{'─' * 50}{C.RESET}\n")


def print_kv(key, value, indent=2):
    """打印键值对"""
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
        trades = _load_json(trades_path, "Demo 交割单")
        chat = _load_json(chat_path, "Demo 聊天数据")
        if trades is None:
            return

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
    profile = _load_json(profile_path, "画像")
    if profile is None:
        return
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
    profile = _load_json(profile_path, "画像")
    if profile is None:
        return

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


# ── 新增：选股/策略/回测 ──────────────────────────────────

def cmd_screen(master=None, filters=None, profile=False, top=20):
    """选股 + 策略推荐"""
    print_header("📊 选股筛选")
    f_list = None
    if filters:
        f_list = [(f, None) for f in filters]
    p = None
    if profile:
        profile_path = os.path.join(PROFILE_DIR, "profile.json")
        if os.path.exists(profile_path):
            p = _load_json(profile_path, "画像")
            if p is None:
                return
        else:
            print(f"  {C.YELLOW}⚠ 未找到画像，请先运行分析{C.RESET}")
            return

    results = screen_stocks(filters=f_list, master_name=master, profile=p, top_n=top)
    if results:
        print(f"\n  {C.BOLD}📊 选股结果 ({len(results)} 只){C.RESET}\n")
        for i, s in enumerate(results, 1):
            c = C.GREEN if s.get("change_pct", 0) > 0 else C.RED
            filters_str = ", ".join(s.get("match_filters", []))
            print(f"    {i}. {C.BOLD}{s['code']}{C.RESET} {s['name']}: "
                  f"¥{s['price']} {c}{s.get('change_pct', 0):+.2f}%{C.RESET} "
                  f"PE={s.get('pe', '-')} [{filters_str}]")
            reasons = s.get("match_reasons", [])
            if reasons:
                print(f"       └ {'; '.join(reasons)}")
    else:
        print(f"  {C.YELLOW}⚠ 未找到满足条件的股票{C.RESET}")

    # 策略推荐
    print()
    if master:
        strategy = generate_strategy("master_clone", {"master_name": master})
        if strategy:
            print(f"  {C.CYAN}📋 参考策略（{master} 克隆）:{C.RESET}")
            print(f"    策略名: {strategy.get('name', master)}")
            entry = strategy.get("entry_rules", {})
            if entry:
                print(f"    入场: {entry.get('type', '-')} | 止损: {strategy.get('exit_rules', {}).get('stop_loss_pct', '-')}%")
            pos = strategy.get("position_sizing", {})
            if pos:
                print(f"    仓位: 单票 {pos.get('max_position_pct', '-')}% | 最多 {pos.get('max_positions', '-')} 只")
            path = save_strategy(strategy)
            print(f"    保存至: {path}")
    elif p:
        results = match_strategy_for_profile(p)
        if results:
            top = results[0]
            s = top["strategy"]
            print(f"  {C.CYAN}📋 为你推荐的策略:{C.RESET}")
            print(f"    {C.BOLD}{s['name']}{C.RESET} — 匹配度 {C.GREEN}{top['score']}%{C.RESET}")
            print(f"    {top['reason']}")
            entry = s.get("entry_rules", {})
            if entry:
                print(f"    入场: {entry.get('type', '-')} | 止损: {s.get('exit_rules', {}).get('stop_loss_pct', '-')}%")
            pos = s.get("position_sizing", {})
            if pos:
                print(f"    仓位: 单票 {pos.get('max_position_pct', '-')}% | 最多 {pos.get('max_positions', '-')} 只")
            path = save_strategy(s)
            print(f"    保存至: {path}")


def cmd_strategy_list():
    """列出策略模板"""
    templates = list_templates()
    print_header(f"📋 策略模板库 ({len(templates)} 个)")
    for t in templates:
        print(f"  {C.CYAN}{t['key']}{C.RESET} — {t['name']} ({t['difficulty']})")
        print(f"    {t['description']}")
        print(f"    最佳: {t['best_market']} | 最差: {t['worst_market']}")
        print()


def cmd_strategy_template(name):
    """基于模板生成策略"""
    strategy = generate_strategy("template", {"name": name})
    if strategy:
        print_header(f"📋 策略生成 · {name}")
        print(describe_strategy(strategy))
        path = save_strategy(strategy)
        print(f"\n  {C.GREEN}✓{C.RESET} 策略已保存: {path}")


def cmd_strategy_clone(master):
    """大师克隆策略"""
    strategy = generate_strategy("master_clone", {"master_name": master})
    if strategy:
        print_header(f"⚔️ 大师克隆 · {master}")
        print(describe_strategy(strategy))
        path = save_strategy(strategy)
        print(f"\n  {C.GREEN}✓{C.RESET} 策略已保存: {path}")


def cmd_strategy_match():
    """画像匹配推荐"""
    results = match_strategy_for_profile()
    if results:
        print_header(f"🎯 为你推荐的策略 (Top {len(results)})")
        for i, r in enumerate(results, 1):
            s = r["strategy"]
            print(f"  {C.BOLD}#{i}{C.RESET} {s['name']} — 匹配度 {C.GREEN}{r['score']}%{C.RESET}")
            print(f"     {r['reason']}")
            path = save_strategy(s)
            print(f"     保存至: {path}")
            print()


def cmd_backtest(strategy_path=None, template=None, master=None,
                 demo=False, start="2024-01-01", end=None, symbols=None, cash=100000):
    """回测验证"""
    # 确定策略
    strategy = None
    if strategy_path:
        strategy = load_strategy(strategy_path)
    elif template:
        strategy = generate_strategy("template", {"name": template})
    elif master:
        strategy = generate_strategy("master_clone", {"master_name": master})

    if not strategy:
        print(f"  {C.RED}✗ 请指定策略文件、模板或大师{C.RESET}")
        return

    sym_list = symbols.split(",") if symbols else None

    print_header(f"📈 回测 · {strategy.get('name', '未知')}")

    if demo:
        print(f"  {C.CYAN}Demo 模式 · 模拟数据{C.RESET}")
        result = run_demo_backtest(strategy, sym_list)
    else:
        from data_fetcher import fetch_daily, fetch_index
        if not sym_list:
            sym_list = DEFAULT_SYMBOLS
        data = {}
        for sym in sym_list:
            df = fetch_daily(sym, start, end)
            if df is None:
                print(f"  {C.RED}✗ 获取 {sym} 数据失败，无法回测{C.RESET}")
                return
            data[sym] = df
        benchmark = fetch_index("000001", start, end)
        engine = BacktestEngine(strategy, cash, sym_list)
        result = engine.run(data, benchmark)

    print_backtest_result(result)

    # 保存
    os.makedirs(REPORTS_DIR, exist_ok=True)
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    output_path = os.path.join(REPORTS_DIR, f"backtest_{ts}.json")
    with open(output_path, "w") as f:
        json.dump(result.to_dict(), f, ensure_ascii=False, indent=2)
    print(f"  {C.GREEN}✓{C.RESET} 结果已保存: {output_path}")

    # 生成 HTML 报告
    html_path = os.path.join(REPORTS_DIR, f"backtest_{ts}.html")
    generate_backtest_report(result, html_path)
    print(f"  {C.GREEN}✓{C.RESET} HTML 报告: {html_path}")


# ── 交互式菜单 ────────────────────────────────────────

def interactive_menu():
    """交互式菜单主循环"""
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
        print(f"    {C.CYAN}9{C.RESET} · 选股 + 策略推荐")
        print(f"    {C.CYAN}10{C.RESET} · 策略定制")
        print(f"    {C.CYAN}11{C.RESET} · 回测验证")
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
        elif choice == "9":
            print(f"\n    {C.CYAN}a{C.RESET} · 基于我的画像选股")
            print(f"    {C.CYAN}b{C.RESET} · 按大师风格选股")
            sub = input("  选择 (默认 a): ").strip()
            if sub == "b":
                master = input("  大师名称: ").strip()
                if master:
                    cmd_screen(master=master, top=10)
            else:
                cmd_screen(profile=True, top=10)
        elif choice == "10":
            print(f"\n    {C.CYAN}a{C.RESET} · 策略模板列表")
            print(f"    {C.CYAN}b{C.RESET} · 大师克隆")
            print(f"    {C.CYAN}c{C.RESET} · 画像智能匹配")
            sub = input("  选择: ").strip()
            if sub == "a":
                cmd_strategy_list()
            elif sub == "b":
                name = input("  大师名称: ").strip()
                if name:
                    cmd_strategy_clone(name)
            elif sub == "c":
                cmd_strategy_match()
        elif choice == "11":
            print(f"\n    {C.CYAN}a{C.RESET} · Demo 回测 (模板)")
            print(f"    {C.CYAN}b{C.RESET} · 大师克隆回测")
            sub = input("  选择: ").strip()
            if sub == "a":
                tmpl = input("  模板名 (回车默认 turtle): ").strip()
                cmd_backtest(template=tmpl or "turtle", demo=True)
            elif sub == "b":
                name = input("  大师名称: ").strip()
                if name:
                    cmd_backtest(master=name, demo=True)
        elif choice == "0":
            print(f"\n  {C.GREEN}再见！{C.RESET}")
            break
        else:
            print(f"  {C.YELLOW}无效选择{C.RESET}")

        print()


# ── 工具函数 ──────────────────────────────────────────

def _save_json(data, directory, filename):
    """保存数据为 JSON 文件"""
    path = os.path.join(directory, filename)
    with open(path, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


# ── CLI 入口 ──────────────────────────────────────────

def main():
    """CLI 入口点"""
    parser = argparse.ArgumentParser(
        description="交易镜 TradeMirror v3.0 · AI 个人交易教练",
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
  python trade_mirror.py agent start        # 启动自主 Agent
  python trade_mirror.py agent start --demo # Agent + 立即执行全部任务
""",
    )

    parser.add_argument('--version', action='version', version='TradeMirror v3.0')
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

    # screen
    p_screen = sub.add_parser("screen", help="选股筛选")
    p_screen.add_argument("--master", help="按大师风格选股")
    p_screen.add_argument("--filter", action="append", help="筛选器名称")
    p_screen.add_argument("--profile", action="store_true", help="基于画像选股")
    p_screen.add_argument("--top", type=int, default=20, help="返回数量")

    # strategy
    p_strategy = sub.add_parser("strategy", help="策略定制")
    p_strategy_sub = p_strategy.add_subparsers(dest="strategy_cmd")
    p_strategy_sub.add_parser("list", help="列出所有模板")
    p_tmpl = p_strategy_sub.add_parser("template", help="基于模板生成")
    p_tmpl.add_argument("name", help="模板名称")
    p_clone = p_strategy_sub.add_parser("clone", help="大师克隆")
    p_clone.add_argument("master", help="大师名称")
    p_strategy_sub.add_parser("match", help="画像匹配推荐")

    # backtest
    p_bt = sub.add_parser("backtest", help="回测验证")
    p_bt.add_argument("strategy", nargs="?", help="策略 JSON 路径")
    p_bt.add_argument("--demo", action="store_true", help="Demo 模式")
    p_bt.add_argument("--template", help="使用模板")
    p_bt.add_argument("--master", help="大师克隆")
    p_bt.add_argument("--start", default="2024-01-01", help="开始日期")
    p_bt.add_argument("--end", default=None, help="结束日期")
    p_bt.add_argument("--symbols", help="股票代码列表")
    p_bt.add_argument("--cash", type=float, default=100000, help="初始资金")

    # agent
    p_agent = sub.add_parser("agent", help="自主 Agent 模式")
    p_agent.add_argument("agent_cmd", nargs="?", default="start",
                         choices=["start", "run-once", "status"],
                         help="Agent 命令 (默认: start)")
    p_agent.add_argument("--demo", action="store_true", help="Demo 模式：立即执行全部任务")

    # --demo flag
    parser.add_argument("--demo", action="store_true", help="一键 demo 全链路")

    args = parser.parse_args()

    if args.command == "demo":
        cmd_demo()
    elif args.demo and not args.command:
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
    elif args.command == "screen":
        cmd_screen(master=args.master, filters=args.filter, profile=args.profile, top=args.top)
    elif args.command == "strategy":
        if args.strategy_cmd == "list":
            cmd_strategy_list()
        elif args.strategy_cmd == "template":
            cmd_strategy_template(args.name)
        elif args.strategy_cmd == "clone":
            cmd_strategy_clone(args.master)
        elif args.strategy_cmd == "match":
            cmd_strategy_match()
        else:
            cmd_strategy_list()
    elif args.command == "backtest":
        cmd_backtest(
            strategy_path=args.strategy, template=args.template,
            master=args.master, demo=args.demo, start=args.start,
            end=args.end, symbols=args.symbols, cash=args.cash,
        )
    elif args.command == "agent":
        from agent import TradeAgent, print_status
        agent = TradeAgent(demo=args.demo)
        if args.agent_cmd == "status":
            print_status(agent.status())
        elif args.agent_cmd == "run-once":
            agent.run_once()
        else:
            if args.demo:
                agent.run_once()
                print("\n--- 进入定时循环 ---\n")
            agent.start()
    else:
        interactive_menu()


if __name__ == "__main__":
    main()
