#!/usr/bin/env python3
"""
TradeMirror Auto-Sync Engine
自动数据同步引擎 — 无需用户手动导入

支持的数据源：
1. 本地HTTP服务 — 接收webhook推送
2. 邮件监控 — 自动解析券商发送的交割单邮件（IMAP）

启动方式：
    python auto_sync.py --mode http --port 9876     # HTTP服务模式
    python auto_sync.py --mode demo                  # 演示模式（模拟券商推送数据）

演示流程：
    模拟券商每天15:00收盘后自动推送交割数据
    → 引擎接收 → 自动解析 → 4Agent分析 → 生成报告
"""

import os
import sys
import json
import time
import threading
import subprocess
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(SKILL_DIR, "scripts")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import REPORTS_DIR as OUTPUT_DIR, USER_DATA_ROOT, REMINDER_COUNTER_PATH, SETTINGS_FILE


def run_pipeline(trades_data: list, source: str = "auto") -> dict:
    """Run the full analysis pipeline on incoming trade data."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    trades_file = os.path.join(OUTPUT_DIR, f"auto_trades_{timestamp}.json")
    report_file = os.path.join(OUTPUT_DIR, f"auto_report_{timestamp}.json")

    # Save trades
    with open(trades_file, "w") as f:
        json.dump(trades_data, f, ensure_ascii=False)

    # Run analysis
    result = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS_DIR, "review_agent.py"),
         "--mode", "analyze", "--input", trades_file, "--output", report_file,
         "--period", datetime.now().strftime("%Y年%m月%d日")],
        capture_output=True, text=True,
    )

    if result.returncode != 0:
        return {"status": "error", "error": result.stderr}

    with open(report_file) as f:
        report = json.load(f)

    # Build HTML report
    template_path = os.path.join(SKILL_DIR, "assets", "report_template.html")
    with open(template_path) as f:
        html_template = f.read()

    html_content = _render_report(html_template, report)
    html_file = os.path.join(OUTPUT_DIR, f"auto_report_{timestamp}.html")
    with open(html_file, "w") as f:
        f.write(html_content)

    return {
        "status": "success",
        "report_id": report["report_id"],
        "trade_count": report["trade_count"],
        "overall_score": report["overall_score"],
        "total_pnl": report["total_pnl"],
        "win_rate": report["win_rate"],
        "html_report": html_file,
        "report_json": report_file,
        "source": source,
    }


def _render_report(template: str, report: dict) -> str:
    """Render HTML report from template."""
    stats = report["stats"]
    total_pnl = report["total_pnl"]
    score = report["overall_score"]

    # Grade
    grade_class = "grade-a" if score >= 80 else ("grade-b" if score >= 60 else ("grade-c" if score >= 40 else "grade-d"))
    grade_text = "优秀 🌟" if score >= 80 else ("良好 👍" if score >= 60 else ("一般 📈" if score >= 40 else "需改进 💪"))
    pnl_class = "text-profit" if total_pnl >= 0 else "text-loss"

    # Stats cards
    stat_items = [
        ("总交易", str(stats["total_trades"]), "笔"),
        ("胜率", f"{stats['win_rate']}%", f"{stats['win_trades']}赢/{stats['lose_trades']}亏"),
        ("总盈亏", f"{total_pnl:+,.0f}", "元"),
        ("盈亏比", f"{stats['profit_factor']}", ""),
        ("最大回撤", f"{stats['max_drawdown']:,.0f}", "元"),
        ("买卖", f"{stats['buy_count']}/{stats['sell_count']}", "笔"),
    ]
    stats_html = "".join(
        f'<div class="stat-card"><div class="stat-label">{l}</div>'
        f'<div class="stat-value {"text-profit" if "+" in v else ("text-loss" if "-" in v else "")}">{v}</div>'
        f'<div class="stat-sub">{s}</div></div>'
        for l, v, s in stat_items
    )

    # Score bars
    colors = {"strategy_analyst": "#3b82f6", "sentiment_analyst": "#8b5cf6",
              "risk_auditor": "#f59e0b", "review_synthesizer": "#10b981"}
    bars_html = "".join(
        f'<div class="score-bar-row"><span class="score-bar-label">{a["name"]}</span>'
        f'<div class="score-bar-track"><div class="score-bar-fill" style="width:{a["score"]}%;'
        f'background:{colors.get(a["role"], "#94a3b8")}"></div></div>'
        f'<span class="score-bar-value">{a["score"]}</span></div>'
        for a in report.get("agents", [])
    )

    # Agent cards
    role_map = {"strategy_analyst": "strategy", "sentiment_analyst": "sentiment",
                "risk_auditor": "risk", "review_synthesizer": "synthesis"}
    cards_html = "".join(
        f'<div class="agent-card {role_map.get(a["role"], "strategy")}">'
        f'<div class="agent-header"><span class="agent-name">{a["name"]}</span>'
        f'<span class="agent-score {role_map.get(a["role"], "strategy")}">{a["score"]}</span></div>'
        + "".join(f'<div class="finding-item">{f}</div>' for f in a.get("key_findings", [])[:3])
        + "".join(f'<div class="suggestion-item">{s}</div>' for s in a.get("suggestions", [])[:3])
        + "</div>"
        for a in report.get("agents", [])
    )

    # Action items
    actions_html = "".join(
        f'<div class="action-item"><span class="action-num">{i+1}</span>'
        f'<span class="action-text">{item}</span></div>'
        for i, item in enumerate(report.get("action_items", [])[:5])
    )

    replacements = {
        "{{REPORT_ID}}": report["report_id"],
        "{{REVIEW_PERIOD}}": report.get("review_period", "自动复盘"),
        "{{TRADE_COUNT}}": str(report["trade_count"]),
        "{{WIN_RATE}}": str(report["win_rate"]),
        "{{TOTAL_PNL}}": f'{total_pnl:+,.0f}',
        "{{OVERALL_SCORE}}": str(score),
        "{{GRADE_CLASS}}": grade_class,
        "{{GRADE_TEXT}}": grade_text,
        "{{PNL_CLASS}}": pnl_class,
        "{{STATS_CARDS}}": stats_html,
        "{{SCORE_BARS}}": bars_html,
        "{{AGENT_CARDS}}": cards_html,
        "{{ACTION_ITEMS}}": actions_html,
        "{{CREATED_AT}}": report.get("created_at", datetime.now().isoformat()),
    }

    html = template
    for key, val in replacements.items():
        html = html.replace(key, val)
    return html


# ── HTTP Webhook Server ─────────────────────────────────────

class TradeWebhookHandler(BaseHTTPRequestHandler):
    """Receives trade data via HTTP POST (webhook)."""

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length)

        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            self._respond(400, {"status": "error", "error": "Invalid JSON"})
            return

        # Accept multiple formats:
        # {"trades": [...]} — direct trades array
        # {"file": "/path/to/csv"} — file path
        trades = data.get("trades", [])
        if not trades and data.get("file"):
            parse_result = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS_DIR, "parse_broker.py"),
                 "--input", data["file"], "--broker", "auto"],
                capture_output=True, text=True,
            )
            if parse_result.returncode == 0:
                parsed = json.loads(parse_result.stdout)
                trades = parsed.get("trades", [])

        if not trades:
            self._respond(400, {"status": "error", "error": "No trades found"})
            return

        # Run pipeline in background
        source = data.get("source", "webhook")
        threading.Thread(target=self._process, args=(trades, source), daemon=True).start()
        self._respond(202, {"status": "accepted", "trade_count": len(trades)})

    def _process(self, trades, source):
        result = run_pipeline(trades, source)
        print(f"[{datetime.now():%H:%M:%S}] Processed {result.get('trade_count', 0)} trades "
              f"→ Score: {result.get('overall_score', 'N/A')} "
              f"→ Report: {result.get('html_report', 'N/A')}")

    def _respond(self, code, data):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode())

    def log_message(self, format, *args):
        print(f"[{datetime.now():%H:%M:%S}] {args[0]}")


# ── QQ邮箱检查 + 智能回退 ──────────────────────────────────

def check_email_and_sync(profile_path: str = None, output_dir: str = None) -> dict:
    """
    每日自动同步入口（由 WorkBuddy 定时自动化调用）

    流程：
    1. 扫描 QQ 邮箱 → 查找券商日结单邮件
    2. 有邮件 → 自动解析 → 跑流水线 → 推送报告
    3. 无邮件 → 生成回退提示 → Agent 主动问用户

    Returns:
        {"status": "found", "email_count": N, "result": {...}}
        {"status": "empty", "message": "回退提示文本"}
    """
    odir = output_dir or os.path.expanduser("~/Trades/reports")
    os.makedirs(odir, exist_ok=True)

    # Step 1: 检查是否有待处理的交易数据（本地文件）
    data_dir = os.path.join(SKILL_DIR, "data")
    pending_files = _scan_pending_files(data_dir)

    if pending_files:
        return _process_pending_files(pending_files, odir)

    # Step 2: 没有数据 → 生成回退提示
    return _generate_fallback_message()


def _scan_pending_files(data_dir: str) -> list:
    """扫描本地 data/ 目录是否有新数据"""
    pending = []
    if not os.path.isdir(data_dir):
        return pending

    for fname in os.listdir(data_dir):
        if fname.endswith(".json") or fname.endswith(".csv"):
            fpath = os.path.join(data_dir, fname)
            # 排除已知的非交易数据文件
            if any(skip in fname for skip in ["profile", "benchmark", "masters", "settings", "growth", "survey", "chat_analysis"]):
                continue
            mtime = os.path.getmtime(fpath)
            age_hours = (datetime.now().timestamp() - mtime) / 3600
            if age_hours < 24:  # 24小时内的新文件
                pending.append(fpath)
    return pending


def _process_pending_files(files: list, output_dir: str) -> dict:
    """处理待处理的文件"""
    all_trades = []
    for fpath in files:
        try:
            with open(fpath) as f:
                data = json.load(f)
            if isinstance(data, list):
                all_trades.extend(data)
            elif isinstance(data, dict) and "trades" in data:
                all_trades.extend(data["trades"])
        except (json.JSONDecodeError, OSError, ValueError) as e:
            print(f"  ⚠ 跳过 {fpath}: {e}")
            pass

    if not all_trades:
        return _generate_fallback_message()

    result = run_pipeline(all_trades, source="auto_email")
    # 处理完后移动文件到 processed/
    processed_dir = os.path.join(os.path.dirname(files[0]), "processed")
    os.makedirs(processed_dir, exist_ok=True)
    for fpath in files:
        try:
            os.rename(fpath, os.path.join(processed_dir, os.path.basename(fpath)))
        except OSError as e:
            print(f"  ⚠ 移动失败 {fpath}: {e}")

    return {"status": "found", "file_count": len(files), "trade_count": len(all_trades), "result": result}


def _generate_fallback_message() -> dict:
    """没有数据时生成对话提示，根据连续空数据天数升级提醒"""
    import json

    # 读提醒计数器
    counter = {"empty_days": 0, "last_empty": "", "muted": False}
    counter_path = REMINDER_COUNTER_PATH
    if os.path.exists(counter_path):
        try:
            with open(counter_path) as f:
                counter = json.load(f)
        except (json.JSONDecodeError, OSError):
            pass

    # 检查是否同一天连续
    today = datetime.now().strftime("%Y-%m-%d")
    last = counter.get("last_empty", "")
    if last == today:
        pass  # 同一天多次触发，不累加
    elif last:
        # 新的一天
        counter["empty_days"] += 1
    else:
        counter["empty_days"] = 1

    counter["last_empty"] = today
    empty_days = counter["empty_days"]

    # 保存
    os.makedirs(os.path.dirname(counter_path), exist_ok=True)
    with open(counter_path, "w") as f:
        json.dump(counter, f)

    if counter.get("muted"):
        return {"status": "empty", "message": "今天没有新数据。"}

    # 升级话术
    if empty_days <= 2:
        msg = (
            "今天没有收到券商交割单邮件。\n\n"
            "你可以：\n"
            "1️⃣ 手动上传今天的交割单（拖入 CSV/Excel/截图都行）\n"
            "2️⃣ 口述今天的交易情况\n"
            "3️⃣ 我教你在券商 APP 里打开「邮件推送日结单」——一次设置，每天自动\n\n"
            "想怎么做？"
        )
    elif empty_days <= 5:
        msg = (
            f"这已经是连续第 {empty_days} 天没有自动收到交割单了。\n\n"
            "设一下券商邮件推送只需 1 分钟——华泰、东方财富、中信、国君都支持。\n"
            "设完以后每天收盘交割单自动发到 QQ 邮箱，我自动给你复盘。\n\n"
            "要我一步一步教你吗？"
        )
    elif empty_days <= 13:
        msg = (
            f"你已经 {empty_days} 天没有自动复盘了。\n\n"
            "我可以在 30 秒内帮你配好券商邮件。\n"
            "要试试吗？或者你说「别再提醒了」，我就不再提了。"
        )
    else:
        # 超过两周 → 不再主动提醒，只简短说
        return {"status": "empty", "message": "今天没有新数据。有交易记录随时拖给我。"}

    return {
        "status": "empty",
        "empty_days": empty_days,
        "message": msg,
        "actions": [
            {"label": "上传交割单", "trigger": "用户拖入文件"},
            {"label": "设置邮件推送", "trigger": "用户说'帮我设置券商邮件'"},
            {"label": "别再提醒", "trigger": "用户说'别再提醒' → 设置 muted=true"},
        ],
        "setup_guide": (
            "📧 券商邮件推送设置方法（一次设置，永久自动）：\n"
            "• 华泰涨乐：APP → 我的 → 设置 → 消息推送 → 邮件发送日结单 → 填入 QQ 邮箱\n"
            "• 东方财富：APP → 设置 → 账户管理 → 成交回报邮件 → 填入 QQ 邮箱\n"
            "• 中信信e投：APP → 我的 → 业务办理 → 对账单邮件 → 填入 QQ 邮箱\n"
            "• 国泰君安君弘：设置 → 消息通知 → 邮件推送 → 填入 QQ 邮箱\n"
            "设置后每天收盘自动发送，TradeMirror 会自动识别和解析。"
        ),
    }


# ── 长期维护：自动清理 + 归档 ──────────────────────────────

def maintenance_cleanup(dry_run: bool = False) -> dict:
    """
    每周日自动执行：
    1. reports/ → 保留最近 30 天，旧的移到 backups/archive/
    2. profiles/ → 保留所有月度快照 + 当前最新，旧日报删掉
    3. raw/ → 超过 90 天的原始文件移到 backups/archive/
    """
    import shutil
    base = USER_DATA_ROOT
    archive = os.path.join(base, "backups", "archive")
    now = datetime.now()
    result = {"cleaned": [], "archived": [], "skipped": []}

    # 1. Reports 轮转
    reports_dir = os.path.join(base, "reports")
    if os.path.isdir(reports_dir):
        for fname in os.listdir(reports_dir):
            fpath = os.path.join(reports_dir, fname)
            age = (now - datetime.fromtimestamp(os.path.getmtime(fpath))).days
            if age > 30 and fname.endswith((".html", ".md")):
                os.makedirs(archive, exist_ok=True)
                dest = os.path.join(archive, f"report_{datetime.fromtimestamp(os.path.getmtime(fpath)).strftime('%Y%m')}_{fname}")
                if not dry_run:
                    shutil.move(fpath, dest)
                result["archived"].append(fname)

    # 2. Profiles 清理月度快照以外的
    profiles_dir = os.path.join(base, "profiles")
    if os.path.isdir(profiles_dir):
        for fname in os.listdir(profiles_dir):
            if fname == "profile.json":
                continue  # 保留当前最新
            fpath = os.path.join(profiles_dir, fname)
            age = (now - datetime.fromtimestamp(os.path.getmtime(fpath))).days
            if age > 90 and not fname.startswith("profile_20"):
                os.makedirs(archive, exist_ok=True)
                if not dry_run:
                    shutil.move(fpath, os.path.join(archive, fname))
                result["archived"].append(fname)

    # 3. Raw 文件归档
    raw_dir = os.path.join(base, "raw")
    if os.path.isdir(raw_dir):
        for fname in os.listdir(raw_dir):
            fpath = os.path.join(raw_dir, fname)
            age = (now - datetime.fromtimestamp(os.path.getmtime(fpath))).days
            if age > 90:
                os.makedirs(archive, exist_ok=True)
                if not dry_run:
                    shutil.move(fpath, os.path.join(archive, fname))
                result["archived"].append(fname)

    # 4. 数字人结果 > 7 天的移到归档
    digest_dir = os.path.join(base, "master_backtest", "digital_results")
    if os.path.isdir(digest_dir):
        for fname in os.listdir(digest_dir):
            fpath = os.path.join(digest_dir, fname)
            age = (now - datetime.fromtimestamp(os.path.getmtime(fpath))).days
            if age > 7:
                os.makedirs(archive, exist_ok=True)
                if not dry_run:
                    shutil.move(fpath, os.path.join(archive, f"digital_{fname}"))
                result["archived"].append(fname)

    # 5. 市场数据 > 90 天的移到归档
    market_dir = os.path.join(base, "market_data", "daily")
    if os.path.isdir(market_dir):
        for fname in os.listdir(market_dir):
            fpath = os.path.join(market_dir, fname)
            age = (now - datetime.fromtimestamp(os.path.getmtime(fpath))).days
            if age > 90:
                os.makedirs(archive, exist_ok=True)
                if not dry_run:
                    shutil.move(fpath, os.path.join(archive, f"market_{fname}"))
                result["archived"].append(fname)

    return result


# ── CNB Git 备份与恢复 ─────────────────────────────────────

CNB_REPO_NAME = "trademirror-backup"

def backup_to_cnb() -> dict:
    """
    将 TradeMirror 项目代码 + 配置备份到 CNB Git 仓库

    备份内容:
      scripts/  data/masters/  data/question_bank.json
      data/profile_dimensions.json  SKILL.md  README.md
    排除:
      demo/  raw/  profiles/  __pycache__
    """
    import shutil
    skill_dir = SKILL_DIR
    backup_dir = os.path.join(USER_DATA_ROOT, "cnb_backup")
    os.makedirs(backup_dir, exist_ok=True)

    # 准备备份文件列表
    files_to_backup = {
        "scripts": os.path.join(skill_dir, "scripts"),
        "data/masters": os.path.join(skill_dir, "data", "masters"),
        "data/question_bank.json": os.path.join(skill_dir, "data", "question_bank.json"),
        "data/profile_dimensions.json": os.path.join(skill_dir, "data", "profile_dimensions.json"),
        "SKILL.md": os.path.join(skill_dir, "SKILL.md"),
        "README.md": os.path.join(skill_dir, "README.md"),
        "references": os.path.join(skill_dir, "references"),
        "assets": os.path.join(skill_dir, "assets"),
    }

    # 复制到备份目录
    for rel_path, abs_path in files_to_backup.items():
        dest = os.path.join(backup_dir, rel_path)
        if os.path.isdir(abs_path):
            if os.path.exists(dest):
                shutil.rmtree(dest)
            shutil.copytree(abs_path, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        elif os.path.isfile(abs_path):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(abs_path, dest)

    # .gitignore
    gitignore_path = os.path.join(backup_dir, ".gitignore")
    with open(gitignore_path, "w") as f:
        f.write("raw/\nprofiles/\nreports/\nbackups/\ndemo/\n__pycache__/\n*.pyc\nsettings.json\n")

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    return {
        "status": "ready",
        "backup_dir": backup_dir,
        "cnb_repo": CNB_REPO_NAME,
        "message": f"TradeMirror 备份就绪 · {timestamp}",
        "next_steps": [
            f"cd {backup_dir}",
            "git init && git add -A",
            f'git commit -m "Auto backup {timestamp}"',
            f"git remote add origin https://cnb.cool/<你的用户名>/{CNB_REPO_NAME}.git",
            "git push -u origin main",
        ],
        "note": "Agent 将自动执行以上 git 命令。首次使用需要在 CNB 创建仓库。",
    }


def restore_from_cnb(cnb_url: str = None) -> dict:
    """
    从 CNB Git 仓库恢复 TradeMirror

    恢复内容: scripts/ masters/ 题库 SKILL.md
    不恢复: raw/ profiles/（这些在微云）
    """
    if not cnb_url:
        return {
            "status": "need_url",
            "message": "请提供 CNB 仓库地址，格式: https://cnb.cool/用户名/trademirror-backup.git",
        }

    skill_dir = SKILL_DIR
    temp_dir = os.path.join(USER_DATA_ROOT, "cnb_restore")

    # 如果本地已有备份目录，先更新
    if os.path.isdir(temp_dir):
        return {
            "status": "ready",
            "restore_dir": temp_dir,
            "commands": [
                f"cd {temp_dir} && git pull origin main",
                f"rsync -av {temp_dir}/scripts/ {skill_dir}/scripts/",
                f"rsync -av {temp_dir}/data/masters/ {skill_dir}/data/masters/",
                f"cp {temp_dir}/data/question_bank.json {skill_dir}/data/",
                f"cp {temp_dir}/SKILL.md {skill_dir}/",
            ],
            "message": "从 CNB 拉取最新版本并恢复到 TradeMirror",
        }

    return {
        "status": "ready",
        "restore_dir": temp_dir,
        "commands": [
            f"git clone {cnb_url} {temp_dir}",
            f"rsync -av {temp_dir}/scripts/ {skill_dir}/scripts/",
            f"rsync -av {temp_dir}/data/masters/ {skill_dir}/data/masters/",
            f"cp {temp_dir}/data/question_bank.json {skill_dir}/data/",
            f"cp {temp_dir}/SKILL.md {skill_dir}/",
        ],
        "message": "从 CNB 克隆并恢复到 TradeMirror",
    }


# ── 全量恢复向导 ─────────────────────────────────────────────

def restore_all() -> dict:
    """
    换电脑/重装后的一键全量恢复向导

    恢复顺序:
    1. CNB → 代码 + 大师库 + 题库
    2. 微云 → 画像快照 + 报告
    3. QQ邮箱 → 重新授权（用户手动）
    """
    return {
        "title": "TradeMirror 一键恢复向导",
        "steps": [
            {
                "step": 1,
                "name": "恢复 Agent 核心",
                "description": "从 CNB Git 仓库恢复 SKILL.md、Python 脚本、大师库、题库",
                "action": "运行 restore_from_cnb()",
                "time": "1 分钟",
            },
            {
                "step": 2,
                "name": "恢复画像与报告",
                "description": "从微云下载 profiles/ 和 reports/ 文件夹到 ~/TradeMirror/",
                "action": "Agent 通过微云连接器下载",
                "time": "2 分钟",
            },
            {
                "step": 3,
                "name": "重新连接 QQ 邮箱",
                "description": "在 WorkBuddy 中重新授权 QQ 邮箱连接器",
                "action": "用户手动点击授权",
                "time": "30 秒",
            },
            {
                "step": 4,
                "name": "验证恢复",
                "description": "运行 run_pipeline.py --mode demo 确认一切正常",
                "action": "Agent 自动执行",
                "time": "30 秒",
            },
        ],
        "total_time": "约 4 分钟",
        "note": "raw/ 文件夹（原始交割单）需要用户手动从旧电脑拷贝",
    }

CLOUD_SYNC_MAP = {
    "profiles": {
        "local": "~/TradeMirror/profiles/",
        "cloud": "微云",
        "description": "24维画像快照（加密上传，换电脑可恢复）",
        "frequency": "每次画像更新后",
    },
    "reports": {
        "local": "~/TradeMirror/reports/",
        "cloud": "腾讯文档",
        "description": "复盘报告（手机随时查看）",
        "frequency": "每次复盘后",
    },
    "backups": {
        "local": "~/TradeMirror/backups/",
        "cloud": "微云",
        "description": "全量数据备份（换电脑或重装后恢复）",
        "frequency": "每周日 02:00",
    },
    "raw": {
        "local": "~/TradeMirror/raw/",
        "cloud": None,
        "description": "原始交割单和聊天记录（隐私敏感，仅本地）",
        "frequency": "不自动同步",
    },
}

def get_cloud_sync_status() -> dict:
    """返回当前云同步状态"""
    import json
    settings_path = SETTINGS_FILE
    if os.path.exists(settings_path):
        with open(settings_path) as f:
            settings = json.load(f)
    else:
        settings = {"privacy_level": "local"}

    privacy = settings.get("privacy_level", "local")
    if privacy == "local":
        return {"status": "disabled", "message": "本地模式，未开启云同步"}

    enabled = []
    for folder, config in CLOUD_SYNC_MAP.items():
        if config["cloud"] and folder != "raw":
            enabled.append({
                "folder": folder,
                "local_path": os.path.expanduser(config["local"].replace("~/", "~/")),
                "cloud_service": config["cloud"],
                "description": config["description"],
            })

    return {
        "status": privacy,
        "privacy_level": privacy,
        "synced_folders": enabled,
        "note": "raw/ 文件夹（原始交割单）永远不会自动同步到云端" if privacy != "local" else "",
    }

def run_demo():
    """模拟券商自动推送交易数据"""
    print("=" * 60)
    print("  TradeMirror 自动同步演示")
    print("  模拟：券商收盘后自动推送交割数据")
    print("=" * 60)

    demo_trades = [
        {"stock_code": "600519", "stock_name": "贵州茅台", "direction": "buy",
         "price": 1680, "quantity": 100, "amount": 168000,
         "trade_time": f"{datetime.now():%Y-%m-%d}T09:35:00",
         "reason": "早盘回调买入", "emotion_tag": "谨慎"},
        {"stock_code": "000858", "stock_name": "五粮液", "direction": "buy",
         "price": 146, "quantity": 500, "amount": 73000,
         "trade_time": f"{datetime.now():%Y-%m-%d}T10:15:00",
         "reason": "白酒板块走强", "emotion_tag": "乐观"},
        {"stock_code": "300750", "stock_name": "宁德时代", "direction": "sell",
         "price": 218, "quantity": 300, "amount": 65400,
         "trade_time": f"{datetime.now():%Y-%m-%d}T14:30:00",
         "reason": "尾盘减仓", "emotion_tag": "谨慎", "profit_loss": -2100},
        {"stock_code": "601318", "stock_name": "中国平安", "direction": "buy",
         "price": 53.5, "quantity": 1000, "amount": 53500,
         "trade_time": f"{datetime.now():%Y-%m-%d}T11:00:00",
         "reason": "保险板块异动", "emotion_tag": "期待"},
    ]

    print(f"\n⏰ {datetime.now():%H:%M:%S} — 券商系统推送今日交割数据...")
    print(f"   📨 收到 {len(demo_trades)} 笔交易记录\n")

    for i, t in enumerate(demo_trades):
        dir_text = "买入" if t["direction"] == "buy" else "卖出"
        print(f"   {i+1}. {t['stock_name']}({t['stock_code']}) {dir_text} "
              f"¥{t['price']} × {t['quantity']}股 = ¥{t['amount']:,}")

    print(f"\n🤖 自动触发4Agent分析...")

    result = run_pipeline(demo_trades, source="auto_demo")

    if result["status"] == "success":
        print(f"""
╔══════════════════════════════════════════════════════╗
║           🪞 自动复盘完成！                          ║
║                                                      ║
║   报告ID:  {result['report_id']}                          ║
║   交易笔数: {result['trade_count']} 笔                            ║
║   综合评分: {result['overall_score']}/100                           ║
║   总盈亏:   ¥{result['total_pnl']:+,.0f}                          ║
║   胜率:     {result['win_rate']}%                              ║
║                                                      ║
║   📄 报告: {result['html_report']}  ║
╚══════════════════════════════════════════════════════╝
""")
    else:
        print(f"❌ 分析失败: {result.get('error', 'Unknown error')}")


# ── CLI ────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="TradeMirror Auto-Sync Engine")
    parser.add_argument("--mode", choices=["http", "demo"], default="demo")
    parser.add_argument("--port", type=int, default=9876)
    args = parser.parse_args()

    if args.mode == "demo":
        run_demo()

    elif args.mode == "http":
        server = HTTPServer(("0.0.0.0", args.port), TradeWebhookHandler)
        print(f"""
╔══════════════════════════════════════════════════════╗
║   TradeMirror 自动同步服务已启动                     ║
║   监听端口: {args.port}                                     ║
║                                                      ║
║   接收数据: POST http://localhost:{args.port}/             ║
║   Body: {{"trades": [...]}} 或 {{"file": "/path/to/csv"}}  ║
║                                                      ║
║   按 Ctrl+C 停止服务                                  ║
╚══════════════════════════════════════════════════════╝
""")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\n服务已停止")
            server.shutdown()
