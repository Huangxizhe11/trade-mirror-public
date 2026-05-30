# TradeMirror 架构与扩展开发指南

## 五层架构

```
┌─────────────────────────────────────────────┐
│  应用层     SKILL.md (意图路由+自动化)        │  ← 用户交互入口
│             user_guide.html, report_gen      │
├─────────────────────────────────────────────┤
│  功能层     profile_engine   market_matcher  │  ← 业务逻辑
│  (逻辑)     master_backtest  user_identity   │     从数据层读数据
│             performance_relativity            │     算完写回数据层
│             drawdown_analyzer                 │
│             survey_engine  morning_briefing   │
├─────────────────────────────────────────────┤
│  处理层     parse_broker      auto_sync      │  ← 数据加工
│  (管道)     master_benchmark  master_coach   │     原始→结构化
│             master_manager                   │     写入数据层
├─────────────────────────────────────────────┤
│  档案层     大师档案          镜子人档案      │  ← 人格描述
│  (人格)     data/masters/     用户画像        │     从数据层推导
│             24维定义          段位/标签       │     纯描述，不含逻辑
├─────────────────────────────────────────────┤
│  数据层     交割单    交易日志   每日计划     │  ← 一切数据之源
│  (存储)     市场价格   基本面     新闻        │     功能层只读这里
│             大师账户持仓   评级记录           │     处理层只写这里
│             题库   因子库   参考笔记          │
└─────────────────────────────────────────────┘
```

**核心原则**：数据层是唯一真相源。所有功能从数据层读，所有结果写回数据层。档案层是数据层的"描述视图"——不存新数据，只从数据层推导人格标签。

---

## 层详解

### 数据层 — 一切功能的土壤

| 数据类 | 位置 | 谁写 | 谁读 |
|---|---|---|---|
| 原始交割单 | `~/TradeMirror/raw/` | parse_broker / 用户导入 | profile_engine |
| 交易日志(BS理由) | `~/TradeMirror/raw/trade_journal.json` | Agent 对话 | profile_engine / user_identity |
| 每日计划 | `~/TradeMirror/raw/daily_plan.json` | Agent 晨报 | performance_relativity |
| 市场价格 | `~/TradeMirror/market_data/` | WeStock Skill | 全部功能层 |
| 大师账户持仓 | `~/TradeMirror/master_backtest/accounts/` | master_backtest | 数字人/评级 |
| 七维评级记录 | `~/TradeMirror/master_backtest/relativity/` | performance_relativity | user_identity |
| 大师库(静态) | `data/masters/preset/` | 开发者/蒸馏 | 全部功能层 |
| 大师库(动态) | `data/masters/custom/` | trade-master-builder | 全部功能层 |
| 题库 | `data/question_bank.json` | 开发者 | survey_engine |
| 24维定义 | `data/profile_dimensions.json` | 开发者 | profile_engine |
| 用户设置 | `~/TradeMirror/settings.json` | Agent 对话 | 全部功能层 |

### 档案层 — 从数据推导的人格描述

不存新数据。纯粹从数据层的原始数据推导出人格标签：

```
数据层                        →   档案层
交割单 + 交易日志             →   24维画像 (profile.json)
24维画像                      →   行为标签 ("追高型短线交易者")
24维画像 + 评级记录           →   段位 (⭐大师/🔵新手)
24维画像                      →   镜子人档案 (custom/镜子人.json)
大师 JSON                     →   大师系统提示词 (master_system_prompt)
```

档案层是"只读视图"——底层数据变了，档案自动跟着变。

### 处理层 — 数据加工管道

输入原始数据 → 输出结构化数据到数据层：

| 引擎 | 输入 | 输出 |
|---|---|---|
| parse_broker | 券商 CSV/Excel | `raw/trades.json` |
| auto_sync | QQ邮箱 / 本地文件 | `raw/trades.json` |
| master_benchmark | 24维画像 + 大师库 | 匹配结果 |
| master_coach | 大师档案 | Agent 切换人格 |

### 功能层 — 业务逻辑

从数据层读 → 计算 → 写回数据层 → 可选推送给用户：

| 引擎 | 读 | 写 |
|---|---|---|
| profile_engine | 交割单 + 交易日志 | 24维画像 |
| market_matcher | 市场价格 + 画像 | 市场风格 + 停手信号 |
| master_backtest | 大师库 + 市场价格 | 数字人模拟结果 + 账户 |
| user_identity | 画像 + 评级记录 | 段位 + 标签 + 成长曲线 |
| performance_relativity | 交割单 + 大师账户 + 大盘 | 七维评级 |
| drawdown_analyzer | 画像 | 回撤诊断 |
| survey_engine | 画像 + 题库 | 问卷计划 |
| morning_briefing | 市场价格 + 画像 + 新闻 | 晨报 |

### 应用层 — 用户交互

不碰数据逻辑，只管两件事：
1. **路由**：用户说什么 → 调哪个功能层
2. **推送**：什么时间 → 自动跑什么

```
用户说 "帮我复盘"
  → SKILL.md 路由 → run_pipeline.py
    → 功能层: profile_engine + market_matcher + performance_relativity
    → 处理层: auto_sync
    → 数据层: 全部读/写自动完成
    → 应用层: 推送结果

08:30 自动触发
  → morning_briefing.py
    → 处理层: master_benchmark (大师圆桌会)
    → 数据层: WeStock拉行情 → market_data/
    → 应用层: 推送晨报
```

---

## 扩展指南

### 加一个新功能（30秒）

1. **确定它属于哪一层**
   - 算东西 → 功能层
   - 加工数据 → 处理层
   - 描述人格 → 档案层
   - 存数据 → 数据层

2. **在该层的 `scripts/` 下写 `.py`**
   ```python
   # scripts/my_feature.py
   def run(data_from_layer_below):
       result = do_something(data_from_layer_below)
       # 写回数据层
       return result
   ```

3. **SKILL.md 加一行路由**
   ```markdown
   | "我的新功能" | `my_feature.run(data)` | 功能描述 |
   ```

4. **完成。不碰其他层。**

### 加一个新大师

只动数据层：
```bash
# 写 JSON → data/masters/preset/新大师.json
# 重建索引 → python3 scripts/master_backtest.py --rebuild-index
# 档案层自动识别 → 数字人系统自动加入
```

### 加一个新数据源

只动处理层：
```python
# scripts/my_parser.py
def parse(source):
    return structured_data
    # 写入 ~/TradeMirror/raw/
```

---

## 跨层规则

| 规则 | 说明 |
|---|---|
| 上层可读下层 | 功能层读数据层 ✅ |
| 下层不读上层 | 数据层不读功能层 ❌ |
| 同层不耦合 | 功能层之间不互相依赖 ✅ |
| 档案层纯推导 | 档案层不存新数据 ✅ |
| 数据层是唯一源 | 所有持久化数据在数据层 ✅ |
| 路径不硬编码 | 全部用 `os.path.expanduser` ✅ |

---

## 架构对齐：CrewAI 模式

TradeMirror 的架构与业界领先的 Multi-Agent 框架 **CrewAI** 实质等价：

| CrewAI 组件 | TradeMirror 实现 |
|---|---|
| Agent(role, goal, backstory, tools) | master_system_prompt() 从 JSON 生成 |
| Task(description, expected_output) | market_question() 生成市场问题 |
| Crew(agents, process) | master_roundtable() 组装团队 |
| Process.sequential | SKILL.md 定义执行顺序 |
| allow_delegation | 大师教练模式（"让巴菲特教我"） |
| Memory | 24维画像 + 大师账户持久化 |

TradeMirror 不需要依赖 CrewAI 框架——已经在用自己的引擎实现了相同的范式。