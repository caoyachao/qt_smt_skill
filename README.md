# Backtest Engine - A股策略回测引擎

## 简介

专为智能体设计的A股策略开发与回测一体化引擎，支持：

- **双模式运行**：开发模式（快速验证）+ 回测模式（严谨验证）
- **面板数据支持**：直接处理HS300/ZZ500格式的多股票数据
- **A股规则模拟**：T+1、涨跌停、手续费、滑点
- **参数优化**：基于Optuna的智能参数搜索
- **结构化输出**：JSON格式，智能体可直接解析

## 快速开始

### 安装依赖

```bash
pip install pandas numpy optuna
```

### 1. 查看数据信息

```bash
python -m backtest_engine info --data ../../data/hs300/HS300_Weekly_5Years.csv
```

### 2. 运行快速回测（开发模式）

```bash
python -m backtest_engine run \
  --mode dev \
  --data ../../data/hs300/HS300_Weekly_5Years.csv \
  --strategy examples.strategies:RSIStrategy \
  --params '{"rsi_period": 14, "oversold": 25, "overbought": 75}'
```

### 3. 运行严谨回测（回测模式）

```bash
python -m backtest_engine run \
  --mode prod \
  --data ../../data/hs300/HS300_Weekly_5Years.csv \
  --strategy examples.strategies:RSIStrategy \
  --params '{"rsi_period": 14, "oversold": 25, "overbought": 75}' \
  --config '{"initial_cash": 1000000, "commission": 0.0005, "slippage": 0.001}' \
  --output results/backtest.json
```

### 4. 参数优化

```bash
python -m backtest_engine optimize \
  --data ../../data/hs300/HS300_Weekly_5Years.csv \
  --strategy examples.strategies:RSIStrategy \
  --param-grid '{"oversold": [15, 20, 25, 30], "overbought": [70, 75, 80, 85]}' \
  --metric sharpe_ratio \
  --n-trials 30
```

## 目录结构

```
backtest-engine/
├── SKILL.md                 # 智能体调用指南（必读）
├── __init__.py             # 包入口
├── __main__.py             # 命令行入口
├── requirements.txt        # 依赖
├── test_engine.py         # 测试脚本
├── data/                   # 数据模块
│   └── loader.py          # 面板数据加载
├── core/                   # 核心引擎
│   ├── strategy_base.py   # 策略基类
│   ├── engine_dev.py      # 开发模式
│   ├── engine_prod.py     # 回测模式
│   └── ...
├── examples/              # 示例策略
│   └── __init__.py        # RSI、MACD、多因子策略
├── optimization/          # 参数优化
│   └── optimizer.py
└── utils/                 # 工具
    └── output.py          # 结构化输出
```

## 编写自定义策略

创建 `my_strategy.py`：

```python
import pandas as pd
from backtest_engine import BaseStrategy

class MyStrategy(BaseStrategy):
    def __init__(self, threshold=30):
        super().__init__(threshold=threshold)
        self.threshold = threshold

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        signals = []

        for code in data['code'].unique():
            df = data[data['code'] == code].copy()
            df['signal'] = (df['RSI14'] < self.threshold).astype(int)
            signals.append(df[['date', 'code', 'signal']])

        result = pd.concat(signals)
        result['weight'] = 0.1  # 10%仓位
        return result
```

运行：

```bash
python -m backtest_engine run \
  --mode dev \
  --data ../../data/hs300/HS300_Weekly_5Years.csv \
  --strategy my_strategy \
  --params '{"threshold": 25}'
```

## 测试

```bash
python test_engine.py
```

## 输出格式

所有命令输出结构化JSON，示例：

```json
{
  "success": true,
  "mode": "dev",
  "summary": {
    "total_return": 0.256,
    "annual_return": 0.052,
    "sharpe_ratio": 1.23,
    "max_drawdown": -0.156
  },
  "signals": {
    "total_signals": 150,
    "buy_signals": 75,
    "sell_signals": 75
  },
  "equity_curve": [...]
}
```

详见 `SKILL.md` 了解完整输出格式。

## 智能体工作流

1. **策略开发**：用户描述策略 → 智能体创建策略文件 → 快速验证
2. **参数调优**：智能体运行optimize → 找出最优参数 → 完整回测
3. **结果分析**：智能体解析JSON输出 → 向用户展示关键指标

## 特性

- ✅ 面板数据原生支持
- ✅ T+1交易规则
- ✅ 涨跌停模拟
- ✅ 手续费、滑点、印花税
- ✅ 向量化计算（开发模式）
- ✅ 事件驱动执行（回测模式）
- ✅ 贝叶斯参数优化
- ✅ 结构化JSON输出
- ✅ 完整的交易记录

## License

MIT
