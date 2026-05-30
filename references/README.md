# 开源因子库 · 目录

## 📥 下载源码仓库

```bash
cd references/
git clone --depth 1 https://github.com/lvlh2/alpha101.git repos/alpha101
git clone --depth 1 https://github.com/stefan-jansen/alphalens-reloaded.git repos/alphalens-reloaded
git clone --depth 1 https://github.com/stefan-jansen/pyfolio-reloaded.git repos/pyfolio-reloaded
git clone --depth 1 https://github.com/ranaroussi/quantstats.git repos/quantstats
git clone --depth 1 https://github.com/edarchimbaud/awesome-systematic-trading.git repos/awesome-systematic-trading
```

> 下载后 `references/repos/` 约 26MB。笔记已自带，源码可选。

---

## 已收录

| 文件 | 内容 | 因子数 | 用途 |
|---|---|---|---|
| Alpha101交易因子库.md | WorldQuant 101个量化因子 | 101 | 数字人策略增强 |
| Fama-French因子模型.md | 学术五因子 | 5 | 大师风格匹配 |
| 交易因子与回测框架.md | backtrader/vnpy/vectorbt架构 | - | 引擎设计参考 |

## 可直接注入 TradeMirror 的因子

### 数字人策略增强:
```python
# 巴菲特 contrarian 型 → 量价背离因子
Alpha#3:  price_volume_divergence = -correlation(rank(open), rank(volume), 10)
Alpha#34: volatility_reversal = rank(stddev(returns, 20)) * -delta(close, 5)

# 徐翔 momentum 型 → 动量+流动性因子
Alpha#12: volume_price_signal = sign(delta(volume, 1)) * delta(close, 1)
Alpha#38: close_momentum = rank(close) * (close - open) / (high - low + 0.001)

# 索罗斯 reflexivity 型 → 波动率极值
Alpha#1:  panic_peak = ts_argmax(stddev(returns, 20), 5)
```

### 市场风格判断:
```python
# market_matcher 可用:
SMB_factor  → 大小盘风格
HML_factor  → 价值vs成长风格
RMW_factor  → 盈利质量风格
```

## 已下载的开源项目仓库 (5个, 8.1MB)

| 仓库 | 大小 | 用途 |
|---|---|---|
| **alpha101** | 252KB | 1438行，101个WorldQuant因子完整Python实现 |
| **alphalens-reloaded** | 760KB | 因子IC/IR分析、分层回测、换手率 |
| **pyfolio-reloaded** | 852KB | Sharpe/Drawdown/Tearsheet绩效归因 |
| **quantstats** | 4.7MB | HTML策略报告、指标计算、基准对比 |
| **awesome-systematic-trading** | 1.3MB | 中英文量化项目+学术论文索引 |

### 使用示例
```python
# 因子计算 (alpha101)
sys.path.insert(0, "参考资料/开源因子库/repos/alpha101/src")
from alpha101 import Alphas
alphas = Alphas(df); alpha_3 = alphas.alpha_3()

# 绩效分析 (pyfolio)
import pyfolio as pf
pf.create_returns_tear_sheet(returns)

# 策略报告 (quantstats)
import quantstats as qs
qs.reports.html(returns, output='report.html')

# 因子分析 (alphalens)
from alphalens import tears
tears.create_full_tear_sheet(factor_data)
```

## 需 pip install 的（太大无法clone）

- `pip install backtrader` → 100+指标+回测引擎
- `pip install vectorbt` → 向量化回测
- `pip install qlib` → 微软AI量化平台
