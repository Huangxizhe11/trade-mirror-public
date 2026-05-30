#!/usr/bin/env python3
"""
TradeMirror · 自主 Agent 入口 v1
内置 scheduler，不依赖外部平台，自主执行定时任务。

与 trade_mirror.py (Skill CLI) 互补：
  - trade_mirror.py: 命令-响应模式，用户触发
  - agent.py: 自主循环模式，定时触发 + 文件监控

Usage:
    python3 agent.py start          # 启动 Agent（后台循环）
    python3 agent.py start --demo   # 启动 + 立即跑一次全部任务
    python3 agent.py run-once       # 执行一次全部任务后退出
    python3 agent.py status         # 查看 Agent 状态
"""

import json
import os
import sys
import time
import signal
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import schedule
except ImportError:
    print("错误: 缺少 schedule 库。请运行: pip install schedule")
    sys.exit(1)

from config import (
    USER_DATA_ROOT, PROFILE_DIR, RAW_DIR, REPORTS_DIR,
    RELATIVITY_DIR, IDENTITY_FILE, SETTINGS_FILE, DATA_DIR,
    DEMO_DIR,
)

# ── 常量 ─────────────────────────────────────────────────────

AGENT_LOG_PATH = os.path.join(USER_DATA_ROOT, "agent_log.jsonl")
LATEST_PUSH_PATH = os.path.join(USER_DATA_ROOT, "latest_push.txt")
AGENT_PID_PATH = os.path.join(USER_DATA_ROOT, "agent.pid")
PROCESSED_DIR = os.path.join(RAW_DIR, "processed")

# 扫描目录（新交割单可能出现的位置）
WATCH_DIRS = [RAW_DIR, os.path.join(DATA_DIR, "inbox")]

# ── 日志配置 ──────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [Agent] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("TradeMirrorAgent")


# ── 推送工具 ──────────────────────────────────────────────────

def _push(task_name: str, content: str, data: Dict = None):
    """记录推送：控制台 + JSONL 日志 + latest_push.txt"""
    ts = datetime.now().isoformat()
    entry = {
        "timestamp": ts,
        "task": task_name,
        "content": content,
        "data": data or {},
    }

    # 控制台
    print(f"\n{'='*60}")
    print(f"[{ts}] {task_name}")
    print(f"{'='*60}")
    print(content)
    print()

    # JSONL 日志
    try:
        with open(AGENT_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception as e:
        log.warning(f"写入 agent_log 失败: {e}")

    # latest push
    try:
        with open(LATEST_PUSH_PATH, "w", encoding="utf-8") as f:
            f.write(f"[{ts}] {task_name}\n{content}\n")
    except Exception:
        pass


# ── TradeAgent ────────────────────────────────────────────────

class TradeAgent:
    """自主交易教练 Agent"""

    def __init__(self, demo: bool = False):
        self.demo = demo
        self.running = False
        self.profile = None
        self.trades = None
        self._last_scan_mtimes = {}  # 文件路径 → 最后修改时间
        self._task_log = []  # 任务执行记录

        self._load_data()

    def _load_data(self):
        """加载用户画像和交易数据"""
        # 加载 profile（优先 profiles/ 目录，回退到 reports/ 目录）
        profile_path = os.path.join(PROFILE_DIR, "profile.json")
        if not os.path.exists(profile_path):
            profile_path = os.path.join(REPORTS_DIR, "profile.json")
        if os.path.exists(profile_path):
            with open(profile_path, encoding="utf-8") as f:
                self.profile = json.load(f)
            log.info(f"画像已加载: {self.profile.get('archetype', {}).get('type', '未知')}")
        else:
            log.warning("画像不存在，部分任务将跳过。请先运行: python3 trade_mirror.py demo")

        # 加载最近交易数据（优先 raw/，回退到 demo/）
        trades_path = os.path.join(RAW_DIR, "trades.json")
        if not os.path.exists(trades_path):
            trades_path = os.path.join(DEMO_DIR, "demo_trades.json")
        if os.path.exists(trades_path):
            with open(trades_path, encoding="utf-8") as f:
                data = json.load(f)
                self.trades = data if isinstance(data, list) else data.get("trades", [])
            log.info(f"交易数据已加载: {len(self.trades)} 笔 ({os.path.basename(trades_path)})")

    def _log_task(self, task_name: str, success: bool, detail: str = ""):
        """记录任务执行"""
        self._task_log.append({
            "task": task_name,
            "time": datetime.now().isoformat(),
            "success": success,
            "detail": detail[:200],
        })

    # ── 任务 1: 晨报 + 停手信号 ──

    def task_morning_briefing(self):
        """每工作日 08:30 — 晨报 + 停手信号"""
        if not self.profile:
            _push("晨报", "画像未生成，跳过晨报。请先导入交易数据。")
            return

        try:
            from morning_briefing import generate_morning_briefing
            briefing = generate_morning_briefing(self.profile)

            lines = [f"{briefing.get('greeting', '')}"]
            for section in briefing.get("sections", []):
                lines.append(f"\n{section.get('title', '')}")
                content = section.get("content", "")
                if isinstance(content, list):
                    lines.extend(str(item) for item in content)
                elif isinstance(content, str) and content:
                    lines.append(content)
                if section.get("needs_data"):
                    lines.append("  [需要外部数据源]")
                advice = section.get("advice", "")
                if advice:
                    lines.append(f"  建议: {advice}")

            push_text = briefing.get("push_text", "")
            if push_text:
                lines.append(f"\n推送摘要: {push_text}")

            _push("晨报", "\n".join(lines), {"briefing": briefing})
            self._log_task("晨报", True, push_text)
        except Exception as e:
            log.error(f"晨报生成失败: {e}")
            self._log_task("晨报", False, str(e))

    # ── 任务 2: 盘中快报 ──

    def task_midday_flash(self):
        """每工作日 11:30 — 盘中快报"""
        if not self.profile:
            return

        try:
            from market_matcher import run_matcher
            match = run_matcher(self.profile)
            market = match.get("current_market", {})
            mr = match.get("match_result", {})

            style = market.get("style", {}).get("name", "未知")
            fit = mr.get("fit_score", 0)
            is_headwind = mr.get("is_headwind", False)

            line = f"市场风格: {style} | 匹配度: {fit}/100"
            if is_headwind:
                line += " ⚠️ 逆风局，谨慎操作"

            _push("盘中快报", line, {"match": match})
            self._log_task("盘中快报", True, line)
        except Exception as e:
            log.error(f"盘中快报失败: {e}")
            self._log_task("盘中快报", False, str(e))

    # ── 任务 3: 收盘简报 ──

    def task_close_brief(self):
        """每工作日 15:00 — 收盘简报"""
        if not self.profile:
            return

        try:
            from market_matcher import run_matcher
            match = run_matcher(self.profile)
            mr = match.get("match_result", {})
            stop = mr.get("stop_signal", {})

            lines = [f"收盘 | 市场风格: {match.get('current_market', {}).get('style', {}).get('name', '未知')}"]

            if stop and stop.get("active"):
                lines.append(f"⚠️ 停手信号: {stop.get('reason', '市场风格与你的画像不匹配')}")

            suggestion = mr.get("suggestion", "")
            if suggestion:
                lines.append(f"建议: {suggestion}")

            _push("收盘简报", "\n".join(lines), {"match": match})
            self._log_task("收盘简报", True)
        except Exception as e:
            log.error(f"收盘简报失败: {e}")
            self._log_task("收盘简报", False, str(e))

    # ── 任务 4: 盘后复盘 ──

    def task_evening_review(self):
        """每工作日 18:00 — 完整复盘"""
        if not self.trades:
            _push("盘后复盘", "无交易数据，跳过复盘。")
            return

        try:
            from run_pipeline import run_pipeline_v24
            result = run_pipeline_v24(self.trades, output_dir=REPORTS_DIR)

            profile = result.get("profile", {})
            match = result.get("market_match", {})
            benchmark = result.get("benchmark", {})

            archetype = profile.get("archetype", {}).get("type", "未知")
            score = profile.get("overall_score", 0)
            best = benchmark.get("best_match", {})
            master_name = best.get("name", "未知") if best else "未知"

            lines = [
                f"画像: {archetype} | 综合分: {score:.1f}/100",
                f"最像大师: {master_name}",
                f"报告: {result.get('report_path', '未生成')}",
            ]

            # 七维评级
            try:
                from performance_relativity import calculate_relativity_v2, generate_push
                rel = calculate_relativity_v2(
                    self.trades[-10:] if len(self.trades) > 10 else self.trades,
                    profile,
                    master_results=benchmark,
                )
                lines.append(f"\n{generate_push(rel)}")
            except Exception:
                pass

            _push("盘后复盘", "\n".join(lines), {
                "archetype": archetype,
                "score": score,
                "master": master_name,
            })
            self._log_task("盘后复盘", True, f"{archetype} {score:.1f}分")
        except Exception as e:
            log.error(f"盘后复盘失败: {e}")
            self._log_task("盘后复盘", False, str(e))

    # ── 任务 5: 文件监控 ──

    def task_watch_files(self):
        """每 5 分钟 — 监控新交割单文件"""
        new_files = self._scan_new_files()
        if not new_files:
            return

        log.info(f"发现 {len(new_files)} 个新文件")

        for fpath in new_files:
            try:
                self._process_new_file(fpath)
            except Exception as e:
                log.error(f"处理文件失败 {fpath}: {e}")

    def _scan_new_files(self) -> List[str]:
        """扫描新增/修改的交易文件"""
        new_files = []
        for watch_dir in WATCH_DIRS:
            if not os.path.isdir(watch_dir):
                continue
            for fn in os.listdir(watch_dir):
                if not (fn.endswith(".json") or fn.endswith(".csv")):
                    continue
                fpath = os.path.join(watch_dir, fn)
                if fn == "trades.json":
                    continue  # 跳过主交易文件
                try:
                    mtime = os.path.getmtime(fpath)
                    if fpath not in self._last_scan_mtimes or mtime > self._last_scan_mtimes[fpath]:
                        self._last_scan_mtimes[fpath] = mtime
                        if fpath not in new_files:
                            new_files.append(fpath)
                except OSError:
                    pass
        return new_files

    def _process_new_file(self, fpath: str):
        """处理新发现的交易文件"""
        log.info(f"处理新文件: {fpath}")

        with open(fpath, encoding="utf-8") as f:
            data = json.load(f)

        trades = data if isinstance(data, list) else data.get("trades", [])
        if not trades:
            log.warning(f"文件无交易数据: {fpath}")
            return

        # 运行复盘
        from review_agent import run_full_review
        review = run_full_review(trades)

        lines = [
            f"新交割单: {os.path.basename(fpath)} ({len(trades)} 笔)",
            f"盈亏: {review.get('total_pnl', 0):+.0f}",
            f"胜率: {review.get('win_rate', 0):.1f}%",
            f"综合分: {review.get('overall_score', 0):.1f}/100",
        ]

        action_items = review.get("action_items", [])
        if action_items:
            lines.append("行动项:")
            for item in action_items[:3]:
                lines.append(f"  · {item}")

        _push("新交割单处理", "\n".join(lines), {"review": review})
        self._log_task("文件监控", True, os.path.basename(fpath))

        # 移动到 processed 目录
        os.makedirs(PROCESSED_DIR, exist_ok=True)
        dest = os.path.join(PROCESSED_DIR, os.path.basename(fpath))
        try:
            os.rename(fpath, dest)
            log.info(f"已移动到: {dest}")
        except OSError:
            pass

    # ── 任务 6: 月度成长报告 ──

    def task_monthly_growth(self):
        """每月 1 日 09:00 — 成长趋势"""
        if not self.profile:
            return

        try:
            from user_identity import growth_curve
            growth = growth_curve()

            snapshots = growth.get("snapshots", [])
            if len(snapshots) < 2:
                _push("月度报告", "数据不足，至少需要 2 个月度快照。")
                return

            lines = [
                f"成长报告 ({growth.get('period', '')})",
                f"总分变化: {growth.get('score_delta', 0):+.1f}",
            ]

            improving = growth.get("improving", [])
            declining = growth.get("declining", [])
            if improving:
                lines.append(f"提升: {', '.join(improving)}")
            if declining:
                lines.append(f"退步: {', '.join(declining)}")

            _push("月度报告", "\n".join(lines), {"growth": growth})
            self._log_task("月度报告", True)
        except Exception as e:
            log.error(f"月度报告失败: {e}")
            self._log_task("月度报告", False, str(e))

    # ── 任务 7: 周维护 ──

    def task_weekly_maintenance(self):
        """周日 02:00 — 清理 + 维护"""
        try:
            from auto_sync import maintenance_cleanup
            result = maintenance_cleanup()

            lines = [f"周维护完成"]
            if isinstance(result, dict):
                for k, v in result.items():
                    lines.append(f"  {k}: {v}")

            _push("周维护", "\n".join(lines))
            self._log_task("周维护", True)
        except Exception as e:
            log.error(f"周维护失败: {e}")
            self._log_task("周维护", False, str(e))

    # ── 任务 8: 大师模拟 ──

    def task_master_simulation(self):
        """周日 02:00 — 大师数字人模拟更新"""
        try:
            from user_identity import assess_maturity
            maturity = assess_maturity(self.profile)

            lines = [
                f"段位: {maturity.get('emoji', '')} {maturity.get('name', '')} (Lv{maturity.get('level', 1)})",
                f"通过: {maturity.get('passed_count', 0)}/4 阶段",
                f"建议: {maturity.get('advice', '')}",
            ]

            _push("段位评估", "\n".join(lines), {"maturity": maturity})
            self._log_task("大师模拟", True)
        except Exception as e:
            log.error(f"大师模拟失败: {e}")
            self._log_task("大师模拟", False, str(e))

    # ── 调度注册 ──

    def _register_tasks(self):
        """注册所有定时任务"""

        # 工作日判断辅助
        def is_weekday():
            return datetime.now().weekday() < 5  # 0=周一, 4=周五

        # 任务 1: 晨报 08:30
        schedule.every().day.at("08:30").do(
            lambda: self.task_morning_briefing() if is_weekday() else None
        ).tag("morning", "weekday")

        # 任务 2: 盘中快报 11:30
        schedule.every().day.at("11:30").do(
            lambda: self.task_midday_flash() if is_weekday() else None
        ).tag("midday", "weekday")

        # 任务 3: 收盘简报 15:00
        schedule.every().day.at("15:00").do(
            lambda: self.task_close_brief() if is_weekday() else None
        ).tag("close", "weekday")

        # 任务 4: 盘后复盘 18:00
        schedule.every().day.at("18:00").do(
            lambda: self.task_evening_review() if is_weekday() else None
        ).tag("evening", "weekday")

        # 任务 5: 文件监控 每 5 分钟
        schedule.every(5).minutes.do(self.task_watch_files).tag("filewatch")

        # 任务 6: 月度报告 每天 09:00（内部判断是否月初）
        schedule.every().day.at("09:00").do(
            lambda: self.task_monthly_growth() if datetime.now().day == 1 else None
        ).tag("monthly")

        # 任务 7: 周维护 周日 02:00
        schedule.every().sunday.at("02:00").do(self.task_weekly_maintenance).tag("maintenance")

        # 任务 8: 大师模拟 周日 02:30
        schedule.every().sunday.at("02:30").do(self.task_master_simulation).tag("masters")

        log.info("已注册 8 个定时任务")

    # ── 主循环 ──

    def start(self):
        """启动 Agent 主循环"""
        self.running = True
        self._register_tasks()
        self._write_pid()

        _push("Agent启动", f"TradeMirror Agent 已启动 | PID: {os.getpid()}")

        # 信号处理
        def handle_stop(signum, frame):
            log.info("收到停止信号")
            self.stop()

        signal.signal(signal.SIGINT, handle_stop)
        signal.signal(signal.SIGTERM, handle_stop)

        try:
            while self.running:
                schedule.run_pending()
                time.sleep(30)
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

    def run_once(self):
        """执行一次全部任务后退出"""
        _push("单次执行", "开始执行全部任务...")

        tasks = [
            ("晨报", self.task_morning_briefing),
            ("盘中快报", self.task_midday_flash),
            ("收盘简报", self.task_close_brief),
            ("盘后复盘", self.task_evening_review),
            ("文件监控", self.task_watch_files),
            ("月度报告", self.task_monthly_growth),
            ("段位评估", self.task_master_simulation),
        ]

        for name, fn in tasks:
            try:
                log.info(f"执行: {name}")
                fn()
            except Exception as e:
                log.error(f"任务 {name} 异常: {e}")

        # 输出执行摘要
        success = sum(1 for t in self._task_log if t["success"])
        total = len(self._task_log)
        _push("执行完成", f"共 {total} 个任务，成功 {success} 个，失败 {total - success} 个")

    def stop(self):
        """停止 Agent"""
        self.running = False
        schedule.clear()
        self._remove_pid()
        _push("Agent停止", "TradeMirror Agent 已停止")
        log.info("Agent 已停止")

    def status(self) -> Dict:
        """获取 Agent 状态"""
        pid_exists = os.path.exists(AGENT_PID_PATH)
        pid = None
        if pid_exists:
            with open(AGENT_PID_PATH) as f:
                pid = f.read().strip()

        # 读取最近日志
        recent_logs = []
        if os.path.exists(AGENT_LOG_PATH):
            with open(AGENT_LOG_PATH, encoding="utf-8") as f:
                lines = f.readlines()
                for line in lines[-10:]:
                    try:
                        recent_logs.append(json.loads(line.strip()))
                    except json.JSONDecodeError:
                        pass

        return {
            "pid_file": pid_exists,
            "pid": pid,
            "profile_loaded": self.profile is not None,
            "trades_loaded": self.trades is not None,
            "trade_count": len(self.trades) if self.trades else 0,
            "archetype": self.profile.get("archetype", {}).get("type", "未知") if self.profile else "无",
            "log_entries": len(recent_logs),
            "recent_logs": recent_logs[-5:],
            "next_jobs": [str(job) for job in schedule.get_jobs()],
        }

    def _write_pid(self):
        with open(AGENT_PID_PATH, "w") as f:
            f.write(str(os.getpid()))

    def _remove_pid(self):
        try:
            os.remove(AGENT_PID_PATH)
        except OSError:
            pass


# ── CLI ──────────────────────────────────────────────────────

def print_status(status: Dict):
    """格式化打印 Agent 状态"""
    print("\n" + "=" * 50)
    print("  TradeMirror Agent 状态")
    print("=" * 50)
    print(f"  PID 文件: {'存在' if status['pid_file'] else '不存在'}")
    if status.get("pid"):
        print(f"  PID: {status['pid']}")
    print(f"  画像: {status['archetype']}")
    print(f"  交易数据: {status['trade_count']} 笔")
    print(f"  日志条目: {status['log_entries']}")
    print(f"  定时任务: {len(status['next_jobs'])} 个")

    if status.get("recent_logs"):
        print("\n  最近活动:")
        for entry in status["recent_logs"]:
            ts = entry.get("timestamp", "")[:19]
            task = entry.get("task", "")
            content = entry.get("content", "")[:60]
            print(f"    [{ts}] {task}: {content}")

    print()


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="TradeMirror 自主 Agent v3.0",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python3 agent.py start          启动 Agent（后台循环）
  python3 agent.py start --demo   启动 + 立即跑一次全部任务
  python3 agent.py run-once       执行一次全部任务后退出
  python3 agent.py status         查看 Agent 状态
        """,
    )
    parser.add_argument("command", choices=["start", "run-once", "status"],
                        help="Agent 命令")
    parser.add_argument("--demo", action="store_true",
                        help="Demo 模式：启动后立即执行全部任务")

    args = parser.parse_args()

    agent = TradeAgent(demo=args.demo)

    if args.command == "status":
        print_status(agent.status())
    elif args.command == "run-once":
        agent.run_once()
    elif args.command == "start":
        if args.demo:
            log.info("Demo 模式：先执行一次全部任务，再进入定时循环")
            agent.run_once()
            print("\n--- 进入定时循环 ---\n")
        agent.start()


if __name__ == "__main__":
    main()
