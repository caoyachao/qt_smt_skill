# Backtest Engine Skill

## 元数据

```yaml
name: backtest-engine
description: |
  A股策略开发与回测一体化引擎。支持开发模式（快速验证）和回测模式（严谨验证）。
  输入：策略配置、参数、数据路径
  输出：结构化回测结果（JSON格式），包含收益指标、交易记录、风险分析
  适用场景：多因子选股、择时策略、组合策略的参数优化与绩效评估
version: 1.0.0
author: Claude
```

## 智能体调用指南

### 快速开始

#### 1. 开发模式 - 快速验证策略思路

```bash
python -m backtest_engine run \
  --mode dev \
  --data data/hs300/HS300_Weekly_5Years.csv \
  --strategy examples.strategies:RSIStrategy \
  --params '{"rsi_period": 14, "oversold": 20, "overbought": 80}' \
  --output results/dev_test.json
```

#### 2. 回测模式 - 严谨验证与生成报告

```bash
python -m backtest_engine run \
  --mode prod \
  --data data/hs300/HS300_Weekly_5Years.csv \
  --strategy examples.strategies:RSIStrategy \
  --params '{"rsi_period": 14, "oversold": 20, "overbought": 80}' \
  --output results/prod_backtest.json \
  --config '{"initial_cash": 1000000, "commission": 0.0005, "slippage": 0.001}'
```

#### 3. 参数优化

```bash
python -m backtest_engine optimize \
  --data data/hs300/HS300_Weekly_5Years.csv \
  --strategy examples.strategies:RSIStrategy \
  --param-grid '{"rsi_period": [7, 14, 21], "oversold": [15, 20, 25], "overbought": [75, 80, 85]}' \
  --metric sharpe_ratio \
  --n-trials 50 \
  --output results/optimization.json
```

### 输出格式说明

所有命令返回**结构化JSON**，智能体可直接解析。

#### 开发模式输出

```json
{
  "success": true,
  "mode": "dev",
  "summary": {
    "total_return": 0.256,
    "annual_return": 0.052,
    "sharpe_ratio": 1.23,
    "max_drawdown": -0.156,
    "win_rate": 0.58,
    "trade_count": 45
  },
  "signals": {
    "total_signals": 150,
    "buy_signals": 75,
    "sell_signals": 75,
    "avg_hold_days": 12.5
  },
  "equity_curve": [
    {"date": "2021-01-04", "value": 1000000},
    {"date": "2021-01-11", "value": 1012000}
  ],
  "errors": []
}
```

#### 回测模式输出

```json
{
  "success": true,
  "mode": "prod",
  "config": {
    "initial_cash": 1000000,
    "commission": 0.0005,
    "slippage": 0.001,
    "data_range": "2021-03-12 to 2026-03-06"
  },
  "performance": {
    "returns": {
      "total": 0.256,
      "annual": 0.052,
      "volatility": 0.18,
      "sharpe_ratio": 1.23,
      "sortino_ratio": 1.56,
      "calmar_ratio": 0.33
    },
    "drawdowns": {
      "max": -0.156,
      "avg": -0.045,
      "duration_days": 45
    },
    "trades": {
      "total": 45,
      "win": 26,
      "loss": 19,
      "win_rate": 0.578,
      "profit_factor": 1.85,
      "avg_profit": 0.025,
      "avg_loss": -0.018,
      "expectancy": 0.008
    }
  },
  "monthly_returns": {
    "2021-01": 0.025,
    "2021-02": -0.012
  },
  "trades_detail": [
    {
      "date": "2021-03-15",
      "code": "600519.SH",
      "action": "BUY",
      "price": 2100.5,
      "shares": 100,
      "commission": 105.02,
      "slippage": 210.05
    }
  ],
  "positions_history": [
    {
      "date": "2021-03-15",
      "code": "600519.SH",
      "shares": 100,
      "market_value": 210050
    }
  ],
  "report_path": "results/prod_backtest_report.html"
}
```

#### 参数优化输出

```json
{
  "success": true,
  "best_params": {
    "rsi_period": 14,
    "oversold": 20,
    "overbought": 85
  },
  "best_value": 1.45,
  "metric": "sharpe_ratio",
  "all_trials": [
    {
      "trial": 1,
      "params": {"rsi_period": 7, "oversold": 15, "overbought": 75},
      "sharpe_ratio": 1.12,
      "return": 0.18
    }
  ],
  "optimization_time": 125.5
}
```

#### 错误输出格式

```json
{
  "success": false,
  "error_type": "DATA_ERROR",
  "error_message": "数据文件不存在: data/hs300/HS300_Weekly_5Years.csv",
  "suggestion": "请检查数据文件路径，确保CSV文件存在"
}
```

### 策略编写指南

智能体可以通过以下方式创建新策略：

#### 方法1：使用策略模板文件

创建 `strategies/my_strategy.py`：

```python
from backtest_engine.core.strategy_base import BaseStrategy

class MyStrategy(BaseStrategy):
    """
    策略参数（必须在 __init__ 中定义，用于参数优化）
    """
    def __init__(self, rsi_period=14, oversold=20, overbought=80):
        self.rsi_period = rsi_period
        self.oversold = oversold
        self.overbought = overbought

    def generate_signals(self, data):
        """
        生成交易信号（核心方法）

        参数:
            data: pd.DataFrame - 面板数据，包含所有股票的指标
                索引: (date, code) 或 date + code 列
                必须包含: open, high, low, close, volume
                可能包含: MA5, MA10, RSI14, MACD 等预计算指标

        返回:
            pd.DataFrame - 信号表
                列: date, code, signal(1=买入,-1=卖出,0=持仓), weight(权重)
        """
        signals = []

        for code in data['thscode'].unique():
            stock_data = data[data['thscode'] == code].copy()

            # 策略逻辑
            stock_data['signal'] = 0
            stock_data.loc[stock_data['RSI14'] < self.oversold, 'signal'] = 1
            stock_data.loc[stock_data['RSI14'] > self.overbought, 'signal'] = -1

            signals.append(stock_data[['time', 'thscode', 'signal']])

        signals = pd.concat(signals)
        signals.columns = ['date', 'code', 'signal']
        signals['weight'] = 1.0  # 等权

        return signals
```

然后运行：

```bash
python -m backtest_engine run \
  --mode dev \
  --data data/hs300/HS300_Weekly_5Years.csv \
  --strategy strategies.my_strategy:MyStrategy \
  --params '{"rsi_period": 14, "oversold": 20, "overbought": 80}'
```

#### 方法2：动态策略（无需创建文件）

```bash
python -m backtest_engine run \
  --mode dev \
  --data data/hs300/HS300_Weekly_5Years.csv \
  --strategy 'INLINE:
import pandas as pd
from backtest_engine.core.strategy_base import BaseStrategy

class DynamicStrategy(BaseStrategy):
    def __init__(self, factor="RSI14", threshold=30):
        self.factor = factor
        self.threshold = threshold

    def generate_signals(self, data):
        signals = []
        for code in data["thscode"].unique():
            df = data[data["thscode"] == code].copy()
            df["signal"] = (df[self.factor] < self.threshold).astype(int)
            signals.append(df[["time", "thscode", "signal"]])
        return pd.concat(signals).rename(columns={"time": "date", "thscode": "code", "signal": "signal"}).assign(weight=1.0)
' \
  --params '{"factor": "RSI14", "threshold": 30}'
```

### 数据格式要求

#### 输入数据CSV格式

必须包含以下列：
- `thscode`: 股票代码（如 000001.SZ）
- `time`: 日期（YYYY-MM-DD）
- `open`, `high`, `low`, `close`: 价格（后复权）
- `volume`: 成交量

可选列（预计算指标）：
- `MA5`, `MA10`, `MA20`, `MA30`, `MA60`: 移动平均线
- `RSI6`, `RSI14`: RSI指标
- `MACD`, `MACD_Signal`, `MACD_Hist`: MACD指标
- `KDJ_K`, `KDJ_D`, `KDJ_J`: KDJ指标
- `BB_Upper`, `BB_Middle`, `BB_Lower`: 布林带

### 智能体工作流建议

#### 工作流1：策略开发迭代

```
1. 用户提出策略想法（如"RSI超卖+均线支撑买入"）
2. 智能体创建策略文件 strategies/rsi_ma_strategy.py
3. 智能体运行开发模式快速验证
   → 如果收益<0或夏普<1，调整参数或逻辑
4. 重复步骤3直到指标 acceptable
5. 运行回测模式生成完整报告
6. 向用户展示结果和报告路径
```

#### 工作流2：参数优化

```
1. 用户指定策略和参数范围
2. 智能体运行 optimize 命令
3. 智能体解析 optimization.json 找出最优参数
4. 智能体用最优参数运行完整回测
5. 向用户展示参数优化结果对比
```

### 注意事项

1. **T+1规则**：回测模式自动处理A股T+1限制，当日买入不可卖出
2. **涨跌停**：回测模式会检查价格连续性，模拟无法成交的情况
3. **停牌处理**：数据缺失的股票自动跳过，不参与交易
4. **手续费**：默认佣金 0.05%（卖出时收取），印花税 0.05%（卖出时收取）
5. **滑点**：默认 0.1%，可在配置中调整
6. **数据频率**：支持日线和周线，自动检测

### 常见问题

**Q: 如何只测试特定时间段？**
```bash
--date-range 2023-01-01:2024-12-31
```

**Q: 如何只测试特定股票？**
```bash
--stocks 600519.SH,000858.SZ
```

**Q: 开发模式和回测模式时间差异？**
- 开发模式：通常 5-30 秒
- 回测模式：通常 1-5 分钟（300只股票×5年数据）

**Q: 如何导出交易记录到Excel？**
回测结果中的 `trades_detail` 即为交易记录，可使用外部工具转换或自行扩展导出功能。
