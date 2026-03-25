"""
RSI超卖策略示例
经典策略：RSI<20超卖买入，RSI>80超买卖出
"""
import sys
import os

# 添加父目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from core.strategy_base import BaseStrategy


class RSIStrategy(BaseStrategy):
    """
    RSI均值回归策略

    参数:
        rsi_period: RSI计算周期
        oversold: 超卖阈值（买入信号）
        overbought: 超买阈值（卖出信号）
        hold_days: 持有天数（简化退出逻辑）
    """

    def __init__(self, rsi_period=14, oversold=20, overbought=80, hold_days=20):
        super().__init__(
            rsi_period=rsi_period,
            oversold=oversold,
            overbought=overbought,
            hold_days=hold_days
        )
        self.rsi_period = rsi_period
        self.oversold = oversold
        self.overbought = overbought
        self.hold_days = hold_days

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        生成交易信号

        买入条件：RSI < oversold（超卖）
        卖出条件：RSI > overbought（超买）或持有达到hold_days
        """
        signals = []

        for code in data['code'].unique():
            df = data[data['code'] == code].copy()
            df = df.sort_values('date')

            # 使用预计算的RSI14或重新计算
            if 'RSI14' in df.columns:
                rsi_col = 'RSI14'
            else:
                # 简化的RSI计算
                delta = df['close'].diff()
                gain = delta.where(delta > 0, 0)
                loss = -delta.where(delta < 0, 0)
                avg_gain = gain.rolling(self.rsi_period).mean()
                avg_loss = loss.rolling(self.rsi_period).mean()
                rs = avg_gain / avg_loss
                df['RSI'] = 100 - (100 / (1 + rs))
                rsi_col = 'RSI'

            # 生成信号
            df['signal'] = 0

            # 超卖买入
            df.loc[df[rsi_col] < self.oversold, 'signal'] = 1

            # 超买卖出
            df.loc[df[rsi_col] > self.overbought, 'signal'] = -1

            signals.append(df[['date', 'code', 'signal', rsi_col]])

        result = pd.concat(signals, ignore_index=True)
        result.columns = ['date', 'code', 'signal', 'rsi_value']

        # 等权重
        result['weight'] = 0.1  # 每只10%仓位

        return result


class MACDStrategy(BaseStrategy):
    """
    MACD趋势跟踪策略

    参数:
        fast: 快线周期
        slow: 慢线周期
        signal: 信号线周期
    """

    def __init__(self, fast=12, slow=26, signal=9):
        super().__init__(fast=fast, slow=slow, signal=signal)
        self.fast = fast
        self.slow = slow
        self.signal = signal

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """MACD金叉买入，死叉卖出"""
        signals = []

        for code in data['code'].unique():
            df = data[data['code'] == code].copy()
            df = df.sort_values('date')

            # 使用预计算指标或重新计算
            if all(col in df.columns for col in ['MACD', 'MACD_Signal']):
                df['macd'] = df['MACD']
                df['signal_line'] = df['MACD_Signal']
            else:
                exp1 = df['close'].ewm(span=self.fast).mean()
                exp2 = df['close'].ewm(span=self.slow).mean()
                df['macd'] = exp1 - exp2
                df['signal_line'] = df['macd'].ewm(span=self.signal).mean()

            df['histogram'] = df['macd'] - df['signal_line']

            # 金叉：MACD上穿信号线
            df['signal'] = 0
            df['prev_histogram'] = df['histogram'].shift(1)

            # 金叉买入
            buy_condition = (df['histogram'] > 0) & (df['prev_histogram'] <= 0)
            df.loc[buy_condition, 'signal'] = 1

            # 死叉卖出
            sell_condition = (df['histogram'] < 0) & (df['prev_histogram'] >= 0)
            df.loc[sell_condition, 'signal'] = -1

            signals.append(df[['date', 'code', 'signal']])

        result = pd.concat(signals, ignore_index=True)
        result['weight'] = 0.1

        return result


class MultiFactorStrategy(BaseStrategy):
    """
    多因子选股策略

    综合RSI、均线位置、波动率打分，选取得分最高的股票

    参数:
        rsi_weight: RSI因子权重
        ma_weight: 均线因子权重
        volatility_penalty: 波动率惩罚系数
        select_top: 选股数量
        rebalance_freq: 调仓频率（周数）
    """

    def __init__(self, rsi_weight=0.4, ma_weight=0.4, volatility_penalty=0.2,
                 select_top=10, rebalance_freq=4):
        super().__init__(
            rsi_weight=rsi_weight,
            ma_weight=ma_weight,
            volatility_penalty=volatility_penalty,
            select_top=select_top,
            rebalance_freq=rebalance_freq
        )
        self.rsi_weight = rsi_weight
        self.ma_weight = ma_weight
        self.volatility_penalty = volatility_penalty
        self.select_top = select_top
        self.rebalance_freq = rebalance_freq

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        横截面选股：每周打分，选取得分最高的N只股票买入
        """
        signals = []
        dates = sorted(data['date'].unique())

        for i, date in enumerate(dates):
            # 按调仓频率执行
            if i % self.rebalance_freq != 0:
                continue

            day_data = data[data['date'] == date].copy()

            if len(day_data) == 0:
                continue

            # 计算因子得分
            scores = pd.DataFrame()
            scores['code'] = day_data['code']
            scores['date'] = date

            # RSI得分（越低越好，超卖）
            if 'RSI14' in day_data.columns:
                scores['rsi_score'] = (30 - day_data['RSI14'].clip(0, 30)) / 30
            else:
                scores['rsi_score'] = 0.5

            # 均线得分（价格低于MA20视为支持）
            if 'MA20' in day_data.columns:
                ma_ratio = day_data['close'] / day_data['MA20']
                scores['ma_score'] = (1.0 - ma_ratio.clip(0.8, 1.0)) / 0.2
            else:
                scores['ma_score'] = 0.5

            # 波动率惩罚（波动率越低越好）
            if 'Volatility' in day_data.columns:
                scores['vol_penalty'] = -day_data['Volatility'] / 100
            else:
                scores['vol_penalty'] = 0

            # 综合得分
            scores['total_score'] = (
                scores['rsi_score'] * self.rsi_weight +
                scores['ma_score'] * self.ma_weight +
                scores['vol_penalty'] * self.volatility_penalty
            )

            # 选取得分最高的股票
            top_stocks = scores.nlargest(self.select_top, 'total_score')

            for _, row in top_stocks.iterrows():
                signals.append({
                    'date': date,
                    'code': row['code'],
                    'signal': 1,
                    'weight': 1.0 / self.select_top,
                    'score': row['total_score']
                })

        if signals:
            result = pd.DataFrame(signals)
        else:
            result = pd.DataFrame(columns=['date', 'code', 'signal', 'weight'])

        return result


# 别名，方便命令行调用
rsi_strategy = RSIStrategy
macd_strategy = MACDStrategy
multi_factor_strategy = MultiFactorStrategy
