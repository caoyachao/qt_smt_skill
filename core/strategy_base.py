"""
策略基类模块
定义策略接口规范
"""
from abc import ABC, abstractmethod
import pandas as pd
import numpy as np
from typing import Dict, List, Optional


class BaseStrategy(ABC):
    """
    策略基类

    所有策略必须继承此类并实现 generate_signals 方法
    """

    def __init__(self, **kwargs):
        """
        初始化策略参数

        子类应在此定义所有可调参数，用于参数优化
        """
        self.params = kwargs
        self.name = self.__class__.__name__

    @abstractmethod
    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        生成交易信号（核心方法）

        参数:
            data: pd.DataFrame - 面板数据
                必须包含: date, code, open, high, low, close, volume
                可能包含: MA5, MA10, RSI14, MACD 等预计算指标

        返回:
            pd.DataFrame - 信号表，必须包含以下列:
                - date: datetime - 信号日期
                - code: str - 股票代码
                - signal: int - 1=买入, -1=卖出, 0=无操作/持仓
                - weight: float - 目标权重（0-1，可选，默认等权）
        """
        pass

    def on_bar(self,
               date: pd.Timestamp,
               code: str,
               price_data: pd.Series,
               position: int,
               cash: float) -> Optional[Dict]:
        """
        【可选】逐Bar精细控制（仅回测模式调用）

        用于实现复杂的入场/出场逻辑、仓位管理、止损止盈等

        参数:
            date: 当前日期
            code: 股票代码
            price_data: 当前bar的价格数据 (open, high, low, close, volume, ...)
            position: 当前持仓股数
            cash: 可用现金

        返回:
            dict 或 None
            {
                'action': 'BUY'/'SELL'/'HOLD',
                'shares': int,  # 买卖股数
                'reason': str   # 交易原因（用于日志）
            }
        """
        return None

    def filter_signals(self, signals: pd.DataFrame, data: pd.DataFrame) -> pd.DataFrame:
        """
        【可选】信号过滤

        用于过滤掉不满足条件的信号（如ST股票、涨跌停无法成交等）

        参数:
            signals: generate_signals 生成的原始信号
            data: 原始数据

        返回:
            过滤后的信号表
        """
        return signals

    def get_param_grid(self) -> Dict[str, List]:
        """
        【可选】返回参数优化空间

        用于参数优化时自动构建搜索空间

        返回:
            dict - {参数名: [候选值列表]}
        """
        return {}

    def __repr__(self):
        params_str = ', '.join([f"{k}={v}" for k, v in self.params.items()])
        return f"{self.name}({params_str})"


class SignalStrategy(BaseStrategy):
    """
    简化版信号策略
    适用于简单的条件触发策略
    """

    def __init__(self, buy_condition: str = None, sell_condition: str = None):
        """
        参数:
            buy_condition: 买入条件表达式（使用data列名）
            sell_condition: 卖出条件表达式（使用data列名）
        """
        super().__init__(
            buy_condition=buy_condition,
            sell_condition=sell_condition
        )
        self.buy_condition = buy_condition
        self.sell_condition = sell_condition

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """基于条件表达式生成信号"""
        signals = []

        for code in data['code'].unique():
            df = data[data['code'] == code].copy()
            df['signal'] = 0

            # 应用条件
            if self.buy_condition:
                buy_mask = df.eval(self.buy_condition)
                df.loc[buy_mask, 'signal'] = 1

            if self.sell_condition:
                sell_mask = df.eval(self.sell_condition)
                df.loc[sell_mask, 'signal'] = -1

            signals.append(df[['date', 'code', 'signal']])

        result = pd.concat(signals)
        result['weight'] = 1.0
        return result
