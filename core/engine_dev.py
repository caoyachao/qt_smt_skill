"""
开发模式回测引擎
特点：快速、简化、适合策略迭代验证
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
from typing import Dict, List, Optional
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')


class DevEngine:
    """
    开发模式回测引擎

    使用向量化计算，追求速度，牺牲部分精确性
    适合：快速验证策略思路、参数调优、因子测试
    """

    def __init__(self, data_path: str):
        self.data_path = data_path
        self.data = None
        self.signals = None

    def load_data(self,
                  start_date: Optional[str] = None,
                  end_date: Optional[str] = None,
                  codes: Optional[List[str]] = None):
        """加载数据"""
        from data.loader import DataLoader

        loader = DataLoader(self.data_path)
        self.data = loader.load(start_date=start_date,
                                end_date=end_date,
                                codes=codes)
        return self

    def run(self,
            strategy,
            initial_cash: float = 1000000,
            position_size: float = 0.1) -> Dict:
        """
        运行快速回测

        参数:
            strategy: 策略实例
            initial_cash: 初始资金
            position_size: 每只股票的仓位比例

        返回:
            结构化回测结果
        """
        if self.data is None:
            raise RuntimeError("请先调用 load_data() 加载数据")

        # 生成信号
        signals = strategy.generate_signals(self.data)
        self.signals = signals

        # 向量化计算收益
        result = self._calculate_returns(signals, initial_cash, position_size)

        # 添加信号统计
        result['signals'] = {
            'total_signals': len(signals[signals['signal'] != 0]),
            'buy_signals': len(signals[signals['signal'] == 1]),
            'sell_signals': len(signals[signals['signal'] == -1]),
        }

        result['success'] = True
        result['mode'] = 'dev'
        result['strategy'] = strategy.name
        result['params'] = strategy.params

        return result

    def _calculate_returns(self, signals: pd.DataFrame,
                          initial_cash: float,
                          position_size: float) -> Dict:
        """向量化计算收益"""
        # 合并信号和价格数据
        data = self.data.merge(
            signals[['date', 'code', 'signal']],
            on=['date', 'code'],
            how='left'
        )
        data['signal'] = data['signal'].fillna(0)

        # 计算每只股票的日收益率
        data['return'] = data.groupby('code')['close'].pct_change()

        # 持仓状态（简化：信号当天买入，次日生效）
        data['position'] = data.groupby('code')['signal'].shift(1).fillna(0)

        # 计算组合收益
        # 假设同时持有多个股票，等权配置
        daily_returns = []

        for date in data['date'].unique():
            day_data = data[data['date'] == date]
            holds = day_data[day_data['position'] == 1]

            if len(holds) > 0:
                # 等权持有
                avg_return = holds['return'].mean()
                daily_returns.append({
                    'date': date,
                    'return': avg_return,
                    'hold_count': len(holds)
                })
            else:
                daily_returns.append({
                    'date': date,
                    'return': 0,
                    'hold_count': 0
                })

        returns_df = pd.DataFrame(daily_returns)
        returns_df = returns_df.sort_values('date')

        # 计算累计收益
        returns_df['cum_return'] = (1 + returns_df['return']).cumprod() - 1
        returns_df['portfolio_value'] = initial_cash * (1 + returns_df['cum_return'])

        # 计算指标
        total_return = returns_df['cum_return'].iloc[-1]
        n_days = len(returns_df)
        annual_return = (1 + total_return) ** (252 / n_days) - 1
        volatility = returns_df['return'].std() * np.sqrt(252)
        sharpe = annual_return / volatility if volatility > 0 else 0

        # 最大回撤
        cummax = returns_df['portfolio_value'].cummax()
        drawdown = (returns_df['portfolio_value'] - cummax) / cummax
        max_drawdown = drawdown.min()

        # 胜率
        positive_days = len(returns_df[returns_df['return'] > 0])
        win_rate = positive_days / len(returns_df[returns_df['return'] != 0]) if len(returns_df) > 0 else 0

        return {
            'summary': {
                'total_return': round(total_return, 4),
                'annual_return': round(annual_return, 4),
                'volatility': round(volatility, 4),
                'sharpe_ratio': round(sharpe, 4),
                'max_drawdown': round(max_drawdown, 4),
                'win_rate': round(win_rate, 4),
                'trade_days': n_days,
                'final_value': round(returns_df['portfolio_value'].iloc[-1], 2)
            },
            'equity_curve': returns_df[['date', 'portfolio_value']].to_dict('records'),
            'daily_returns': returns_df[['date', 'return']].to_dict('records'),
            'holdings_distribution': returns_df.groupby('date')['hold_count'].mean().to_dict()
        }

    def quick_test(self,
                   strategy,
                   stocks: Optional[List[str]] = None,
                   period: Optional[str] = None) -> Dict:
        """
        极简测试 - 只测部分数据

        参数:
            stocks: 指定测试股票，默认前5只
            period: 日期范围，格式 "YYYY-MM-DD:YYYY-MM-DD"
        """
        if stocks is None and self.data is not None:
            stocks = self.data['code'].unique()[:5].tolist()

        start_date, end_date = None, None
        if period:
            start_date, end_date = period.split(':')

        self.load_data(start_date=start_date, end_date=end_date, codes=stocks)
        return self.run(strategy)
