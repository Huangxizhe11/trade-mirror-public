# Agent 架构模式对比 · TradeMirror 的对齐

## 调研的框架

| 框架 | 范式 | 核心组件 | TradeMirror 对标 |
|---|---|---|---|
| **CrewAI** | 面向组织架构 | Agent, Task, Crew, Process | ⭐ 最接近 |
| **LangChain Agent** | ReAct (推理→行动→观察循环) | Agent + Tools + Memory | 部分对齐 |
| **AutoGPT** | 自主目标分解 | Agent + Memory + Tool | 过于自主 |
| **OpenClaw** | 多平台Bot接入 | Connector + Agent | 场景不同 |

---

## CrewAI 的架构（TradeMirror 应该学习的）

```
CrewAI                           TradeMirror
───────                          ───────────
Crew (团队)                      SKILL.md (Agent 大脑)
  ├── Process (流程引擎)          └── 意图路由 + 自动化规则
  │                              代理 Process 的角色
  │
  ├── Agent (员工)                大师 + 镜子人
  │   ├── Role (职位)             │ category
  │   ├── Goal (目标)             │ philosophy + 交易目标
  │   ├── Backstory (背景)        │ trading_style + quotes
  │   └── Tools (工具)            │ tools 列表
  │
  └── Task (任务)                 master_roundtable()
      ├── Description             market_question()
      └── Expected Output         角色化的决策
```

---

## CrewAI 的三个关键设计（TradeMirror 已做到）

### 1. Agent 定义 = 角色 + 目标 + 背景 + 工具

```python
# CrewAI 方式
Agent(
    role='资深价值投资者',
    goal='找到被低估的优质公司',
    backstory='管理100亿美金30年，从不追热点...',
    tools=[search_tool, finance_tool]
)

# TradeMirror 方式（等价）
master_system_prompt("巴菲特")
→ 角色: 国际价值派
→ 目标: 以合理价格买入优秀公司
→ 背景: 在别人恐惧时贪婪...
→ 工具: WeStock Data, 灵犀金融搜索
```

✅ **TradeMirror 已经达到 CrewAI 的 Agent 定义标准**——JSON 档 = Agent 定义。

### 2. Crew（团队）= Agent 集合 + 流程控制

```python
# CrewAI 方式
Crew(
    agents=[researcher, writer, analyst],
    process=Process.sequential
)

# TradeMirror 方式
master_roundtable(market_style, prices)
→ 27位 Agent 生成任务
→ 顺序问 LLM
→ 汇总
```

✅ **SKILL.md 代理了 CrewAI 的 Process 角色**——定义谁做什么、什么顺序。

### 3. Task（任务）= 描述 + 预期输出

```python
# CrewAI 方式
Task(
    description='分析今日A股，找价值洼地',
    expected_output='列出3只值得关注的股票及理由'
)

# TradeMirror 方式
market_question(market_style, prices)
→ "当前市场退潮。茅台跌11%。你怎么看？"
```

✅ **market_question() = CrewAI 的 Task description**。

---

## 一个 TradeMirror 可以进一步对齐的点

| CrewAI 有 | TradeMirror 现在 | 建议 |
|---|---|---|
| `allow_delegation` | 无 | 大师之间可以互相问——"徐翔你觉得呢？" |
| `Hierarchical Process` | 只有 Sequential | 加一个 Manager Agent 汇总 27 位观点 |
| `Task output → next Task` | 各自独立回答 | 前一个大师的回答影响后一个的上下文 |
| `Memory` | JSON 档案 | ⚠️ 大师没有短期记忆 |

---

## 结论

**TradeMirror 的架构已经是 CrewAI 模式了**——只是没有显式地用 CrewAI 的三个类名。实质相同：

```
CrewAI:  Agent(role, goal, backstory, tools) → Task → Crew → Process
TradeMirror: JSON档案 → master_system_prompt → master_roundtable → SKILL.md路由

本质都是: 角色定义 → 任务分配 → 流程控制 → 工具调用
```

不需要迁移到 CrewAI——TradeMirror 自己已经在用相同的范式。只需要在文档里说清楚这个对齐关系。
