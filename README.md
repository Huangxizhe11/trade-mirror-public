# TradeMirror — AI 个人交易教练 Agent

> 腾讯云黑客松 · AI 智能体争霸赛 — Agent 赛道提交物

[![CI](https://github.com/trade-mirror/trade-mirror/actions/workflows/ci.yml/badge.svg)](https://github.com/trade-mirror/trade-mirror/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/trade-mirror/trade-mirror)](https://github.com/trade-mirror/trade-mirror/releases/latest)
[![SkillHub](https://img.shields.io/badge/SkillHub-install-blue)](https://www.skillhub.cn/skills/trade-mirror)
[![Python](https://img.shields.io/badge/python-3.8%2B-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

---

## 一句话

**不是帮你赚钱的 AI，是帮你认识自己的 AI。** 24 维画像 × 27 位大师 × 选股 × 策略定制 × 回测验证。

**[产品介绍页](product.html)** · **[使用指南](user_guide.html)** · **[架构文档](ARCHITECTURE.md)**

---

## 快速开始（3 步）

### 安装方式

**方式一：SkillHub 安装（推荐）**
```bash
skillhub install trade-mirror
```

**方式二：手动安装**

前置条件：Python 3.8+ · WorkBuddy 已安装 · `pip install akshare pandas`

**Windows**：找到 `%USERPROFILE%\.workbuddy\skills\`（文件管理器地址栏直接粘贴这个路径），把 trade-mirror 文件夹放进去

**Mac/Linux**：
```bash
unzip trade-mirror-agent.zip -d ~/.workbuddy/skills/
```

**方式三：Docker**
```bash
docker build -t trade-mirror .
docker run -it trade-mirror
```

### 第 2 步：一键跑通验证

```bash
cd ~/.workbuddy/skills/trade-mirror/scripts
python3 run_pipeline.py --mode demo
```

输出：24 维画像 + 市场匹配 + 27 位大师对标 + 回撤分析 + 综合报告

### 第 3 步：在 WorkBuddy 中使用

打开 WorkBuddy，说任意一句：
- "帮我复盘今天的交易"
- "导入交割单"
- "我今天适合交易吗"
- "我跟炒股养家差在哪"

Agent 自动识别意图并调用对应引擎。

### 新增：选股/策略/回测

```bash
# 选股：按大师风格筛选
python3 trade_mirror.py screen --master 巴菲特 --top 20

# 策略：大师克隆
python3 trade_mirror.py strategy clone 炒股养家

# 策略：画像匹配推荐
python3 trade_mirror.py strategy match

# 回测：Demo 快速验证
python3 trade_mirror.py backtest --demo --template turtle

# 回测：真实行情
python3 trade_mirror.py backtest strategy.json --start 2024-01-01
```

---

## 核心功能

| # | 功能 | 一句话 |
|---|---|---|
| 1 | 24 维人格画像 | 从你的交易数据中"长出"你的交易人格 |
| 2 | 多模态数据融合 | 交割单 + 聊天记录 + 问卷 → 知行偏差检测 |
| 3 | 个性化复盘 | "你追高 43 次次日亏率 73%"（不是"大盘跌了 3%"） |
| 4 | 市场风格匹配 | 每日判断 6 种市场风格，告诉你今天是顺风还是逆风 |
| 5 | 停手信号 | "退潮期你的风格胜率仅 18%，建议休息" |
| 6 | 行为回测热力图 | 5 种市场下"你这个人"的历史成绩单 |
| 7 | 27 位大师对标 | 你 vs 炒股养家/巴菲特/徐翔，场景级对比 |
| 8 | 智能问卷 | 169 题库储备，数据已覆盖自动跳过，只问不知道的 |
| 9 | 数据脱敏 | 三级隐私保护，社区蒸馏时只上传行为模式 |
| 10 | 成长追踪 | 月度画像对比 + 大师之路等级 |
| 11 | 选股筛选 | 技术指标 + 基本面 + 大师风格三维筛选 |
| 12 | 策略定制 | 模板改参 / 大师克隆 / 画像匹配 三种模式 |
| 13 | 回测验证 | 真实行情回测，收益/夏普/最大回撤/胜率 |

---

## 发布与部署

### SkillHub 发布

TradeMirror 已上架 [SkillHub](https://www.skillhub.cn/skills/trade-mirror) 技能社区。

```bash
# 安装
skillhub install trade-mirror

# 更新
skillhub update trade-mirror
```

### GitHub Release

每次版本发布自动构建：
- **Release Archive**：`trade-mirror-agent-v{version}.zip`
- **Docker Image**：`ghcr.io/trade-mirror/trade-mirror:{version}`

```bash
# 拉取最新 Docker 镜像
docker pull ghcr.io/trade-mirror/trade-mirror:latest

# 运行 demo
docker run --rm ghcr.io/trade-mirror/trade-mirror:latest

# 持久化运行
docker-compose up -d
```

### CI/CD 流水线

- **CI**（每次 push/PR）：Lint + 多版本 Python 测试 + Demo 流水线验证 + Docker 构建
- **Release**（每次 tag）：自动创建 GitHub Release + 构建 Docker 镜像 + 准备 SkillHub 发布

---

## 文件结构

```
trade-mirror/
  SKILL.md                 ← Agent 大脑（WorkBuddy 读取入口）
  scripts/
    trade_mirror.py        ← CLI 统一入口（交互式 + 命令行）
    run_pipeline.py        ← 一键跑通 5 步流水线
    profile_engine.py      ← 24 维画像引擎（含数据脱敏）
    market_matcher.py      ← 市场风格匹配 + 行为回测 + 停手信号
    master_benchmark.py    ← 27 位大师对标引擎
    drawdown_analyzer.py   ← 回撤行为分析
    survey_engine.py       ← 智能问卷引擎
    data_fetcher.py        ← akshare 行情获取 + 缓存
    stock_screener.py      ← 选股引擎（技术/基本面/大师风格）
    strategy_engine.py     ← 策略引擎（模板/大师克隆/画像匹配）
    backtest_engine.py     ← 回测引擎（事件驱动 + 绩效指标）
    report_gen.py          ← 可视化报告生成器
    parse_broker.py        ← 券商交割单 CSV/Excel 解析
  data/
    profile_dimensions.json ← 24 维度定义
    question_bank.json      ← 169 题完整题库
    strategy_templates.json ← 6 个预设策略模板
    masters/preset/         ← 27 位大师 JSON
  demo/
    demo_trades.json        ← 217 笔模拟数据（开箱验证用）
    demo_chat.json          ← 38 条模拟聊天记录
  assets/
    profile_radar.html      ← 画像报告模板
    backtest_report.html    ← 回测报告模板
  references/
    Agent架构对比研究.md    ← Agent 架构参考
```

---

## 配置定时自动化（让 Agent "自己动"）

在 WorkBuddy 中创建 4 个自动化：

### 1. 每日晨报 + 停手
- 定时：每个工作日 08:30
- 指令：`加载 trade-mirror，运行 morning_briefing.py。先调 multi-search-engine 搜新闻，再调 WeStock Data 看行情，最后结合 24 维画像判断停手信号。`

### 2. 午间快报
- 定时：每个工作日 11:30
- 指令：`加载 trade-mirror，调用 WeStock Data 获取上午涨跌和热点板块，一句话推送。`

### 3. 收盘简报
- 定时：每个工作日 15:00
- 指令：`加载 trade-mirror，调用 WeStock Data 获取全天涨跌、龙虎榜和北向资金，一句话推送。`

### 4. 每日盘后复盘
- 定时：每个工作日 18:00
- 指令：`加载 trade-mirror，检查 QQ 邮箱是否有新券商邮件。如有自动解析并生成复盘报告。`

---

## Agent 自主行为清单（比赛评审重点）

| 行为 | 说明 |
|---|---|
| 自主感知 | 用户拖入文件 → 自动识别类型 → 自动解析 |
| 自主决策 | 每日判断市场风格 → 对比画像 → 决定是否触发停手信号 |
| 自主执行 | 08:30 晨报 / 11:30 午间 / 15:00 收盘 / 18:00 复盘 |
| 主动推送 | 画像报告生成后主动展示，不等人来问 |
| 主动预警 | 异常行为（追涨/不止损）即时提醒 |
| 持续进化 | 每笔交易后自动更新 24 维画像 |

---

## 依赖的腾讯云服务（核心亮点）

| 服务 | 用途 | 自动化 |
|---|---|---|
| QQ 邮箱 | 扫描券商日结单邮件 | 每日自动 |
| 微云 | 画像 + 报告加密备份 | 每周自动 |
| 腾讯文档 | 报告同步，手机查看 | 每次复盘后 |
| 乐享知识库 | 大师库 + 社区排行 | 实时 |
| 腾讯问卷 | 自动创建交易人格测评 | 首次引导 |
| CNB Git | 代码 + 题库备份 | 每周自动 |
| multi-search-engine | 16 引擎全网搜新闻 | 每日晨报 |

---

## 隐私说明

首次启动 Agent 会询问三个选项：
- 🟢 本地模式：数据不出电脑
- 🔵 云端模式：上传前自动脱敏（股票变匿名代号）
- 🟣 社区模式：完全匿名后参与蒸馏

用户随时可切换。raw/ 文件夹（含真实股票代码）永不上传。
