"""
回测模式引擎
特点：严谨、详细、模拟真实交易环境
支持：A股T+1、涨跌停、滑点、手续费、详细记录
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass, field
from collections import defaultdict
import warnings
warnings.filterwarnings('ignore')


@dataclass
class Trade:
    """交易记录"""
    date: datetime
    code: str
    action: str  # BUY/SELL
    price: float
    shares: int
    amount: float
    commission: float
    tax: float
    slippage: float
    reason: str = ""


@dataclass
class Position:
    """持仓记录"""
    code: str
    shares: int = 0
    avg_cost: float = 0.0
    market_value: float = 0.0
    buy_date: Optional[datetime] = None  # T+1记录


class ProdEngine:
    """
    生产模式回测引擎
    完整模拟A股交易环境
    """

    def __init__(self, data_path: str):
        self.data_path = data_path
        self.data = None

        # 账户状态
        self.initial_cash = 1000000
        self.cash = self.initial_cash
        self.positions: Dict[str, Position] = {}
        self.trades: List[Trade] = []
        self.equity_curve: List[Dict] = []

        # 配置
        self.commission_rate = 0.0005  # 佣金万5
        self.tax_rate = 0.0005  # 印花税千0.5（卖出）
        self.slippage_rate = 0.001  # 滑点千1
        self.min_commission = 5  # 最低佣金5元

        # T+1记录
        self._bought_today: set = set()  # 今日买入的股票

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

    def set_config(self,
                   initial_cash: float = 1000000,
                   commission: float = 0.0005,
                   tax: float = 0.0005,
                   slippage: float = 0.001):
        """设置回测参数"""
        self.initial_cash = initial_cash
        self.cash = initial_cash
        self.commission_rate = commission
        self.tax_rate = tax
        self.slippage_rate = slippage
        return self

    def run(self, strategy) -> Dict:
        """
        运行完整回测

        参数:
            strategy: 策略实例

        返回:
            详细的回测结果
        """
        if self.data is None:
            raise RuntimeError("请先调用 load_data() 加载数据")

        # 生成信号
        signals = strategy.generate_signals(self.data)

        # 按日期遍历
        dates = sorted(self.data['date'].unique())

        for i, date in enumerate(dates):
            # 重置今日买入记录
            self._bought_today = set()

            # 当日数据
            day_data = self.data[self.data['date'] == date]
            day_signals = signals[signals['date'] == date]

            # 更新持仓市值
            self._update_positions(day_data)

            # 执行交易信号
            for _, signal in day_signals.iterrows():
                if signal['signal'] == 1:
                    self._buy(date, signal, day_data)
                elif signal['signal'] == -1:
                    self._sell(date, signal, day_data)

            # 记录权益
            total_value = self.cash + sum(p.market_value for p in self.positions.values())
            self.equity_curve.append({
                'date': date,
                'cash': self.cash,
                'market_value': total_value - self.cash,
                'total_value': total_value,
                'positions': len(self.positions)
            })

        # 计算绩效
        result = self._calculate_performance()
        result['config'] = {
            'initial_cash': self.initial_cash,
            'commission': self.commission_rate,
            'tax': self.tax_rate,
            'slippage': self.slippage_rate,
            'data_range': (dates[0].strftime('%Y-%m-%d'), dates[-1].strftime('%Y-%m-%d'))
        }
        result['success'] = True
        result['mode'] = 'prod'
        result['strategy'] = strategy.name

        return result

    def _update_positions(self, day_data: pd.DataFrame):
        """更新持仓市值"""
        for code, pos in self.positions.items():
            stock_data = day_data[day_data['code'] == code]
            if not stock_data.empty:
                close_price = stock_data['close'].iloc[0]
                pos.market_value = pos.shares * close_price

    def _buy(self, date: datetime, signal: pd.Series, day_data: pd.DataFrame):
        """买入操作"""
        code = signal['code']

        # 获取价格
        stock_data = day_data[day_data['code'] == code]
        if stock_data.empty:
            return

        price = stock_data['close'].iloc[0]

        # 涨跌停检查（简化：当日涨跌幅超过9.5%认为无法成交）
        if 'Price_Change' in stock_data.columns:
            change = stock_data['Price_Change'].iloc[0]
            if change > 9.5:  # 涨停无法买入
                return

        # 计算可买股数（100股整数倍）
        weight = signal.get('weight', 0.1)
        target_value = (self.cash + sum(p.market_value for p in self.positions.values())) * weight
        available_cash = min(self.cash, target_value)

        # 考虑手续费和滑点
        cost_per_share = price * (1 + self.slippage_rate)
        max_shares = int((available_cash / cost_per_share) / 100) * 100

        if max_shares < 100:
            return

        # 计算交易成本
        amount = max_shares * price
        commission = max(amount * self.commission_rate, self.min_commission)
        slippage = amount * self.slippage_rate
        total_cost = amount + commission + slippage

        if total_cost > self.cash:
            return

        # 执行交易
        self.cash -= total_cost

        if code in self.positions:
            # 加仓
            pos = self.positions[code]
            total_shares = pos.shares + max_shares
            pos.avg_cost = (pos.avg_cost * pos.shares + price * max_shares) / total_shares
            pos.shares = total_shares
            pos.market_value = total_shares * price
        else:
            # 新建仓
            self.positions[code] = Position(
                code=code,
                shares=max_shares,
                avg_cost=price,
                market_value=max_shares * price,
                buy_date=date
            )

        self.trades.append(Trade(
            date=date,
            code=code,
            action='BUY',
            price=price,
            shares=max_shares,
            amount=amount,
            commission=commission,
            tax=0,
            slippage=slippage,
            reason='SIGNAL'
        ))

        self._bought_today.add(code)

    def _sell(self, date: datetime, signal: pd.Series, day_data: pd.DataFrame):
        """卖出操作"""
        code = signal['code']

        # 检查持仓
        if code not in self.positions:
            return

        pos = self.positions[code]

        # T+1检查：今日买入的不能卖
        if code in self._bought_today:
            return

        # 获取价格
        stock_data = day_data[day_data['code'] == code]
        if stock_data.empty:
            return

        price = stock_data['close'].iloc[0]

        # 涨跌停检查
        if 'Price_Change' in stock_data.columns:
            change = stock_data['Price_Change'].iloc[0]
            if change < -9.5:  # 跌停无法卖出
                return

        # 执行卖出（清仓）
        shares = pos.shares
        amount = shares * price
        commission = max(amount * self.commission_rate, self.min_commission)
        tax = amount * self.tax_rate
        slippage = amount * self.slippage_rate
        net_proceeds = amount - commission - tax - slippage

        self.cash += net_proceeds
        del self.positions[code]

        self.trades.append(Trade(
            date=date,
            code=code,
            action='SELL',
            price=price,
            shares=shares,
            amount=amount,
            commission=commission,
            tax=tax,
            slippage=slippage,
            reason='SIGNAL'
        ))

    def _calculate_performance(self) -> Dict:
        """计算绩效指标"""
        if not self.equity_curve:
            return {}

        equity_df = pd.DataFrame(self.equity_curve)
        equity_df['date'] = pd.to_datetime(equity_df['date'])
        equity_df = equity_df.sort_values('date')

        # 收益率计算
        equity_df['return'] = equity_df['total_value'].pct_change()
        equity_df['cum_return'] = (equity_df['total_value'] / self.initial_cash) - 1

        total_return = equity_df['cum_return'].iloc[-1]
        n_days = len(equity_df)
        years = n_days / 252
        annual_return = (1 + total_return) ** (1/years) - 1 if years > 0 else 0

        # 风险指标
        returns = equity_df['return'].dropna()
        volatility = returns.std() * np.sqrt(252)
        sharpe = annual_return / volatility if volatility > 0 else 0

        # 下行波动率（Sortino）
        downside_returns = returns[returns < 0]
        downside_vol = downside_returns.std() * np.sqrt(252) if len(downside_returns) > 0 else 0.0001
        sortino = annual_return / downside_vol if downside_vol > 0 else 0

        # 最大回撤
        cummax = equity_df['total_value'].cummax()
        drawdown = (equity_df['total_value'] - cummax) / cummax
        max_drawdown = drawdown.min()

        # 回撤持续时间
        is_drawdown = drawdown < 0
        drawdown_periods = []
        current_start = None
        for i, in_dd in enumerate(is_drawdown):
            if in_dd and current_start is None:
                current_start = i
            elif not in_dd and current_start is not None:
                drawdown_periods.append(i - current_start)
                current_start = None
        avg_drawdown_days = np.mean(drawdown_periods) if drawdown_periods else 0

        # Calmar比率
        calmar = annual_return / abs(max_drawdown) if max_drawdown != 0 else 0

        # 交易统计
        trades_df = pd.DataFrame([
            {
                'date': t.date,
                'code': t.code,
                'action': t.action,
                'price': t.price,
                'shares': t.shares,
                'amount': t.amount,
                'cost': t.commission + t.tax + t.slippage
            }
            for t in self.trades
        ])

        if len(trades_df) > 0:
            # 配对买卖计算盈亏
            trades_by_code = trades_df.groupby('code')
            trade_profits = []

            for code, group in trades_by_code:
                buys = group[group['action'] == 'BUY']
                sells = group[group['action'] == 'SELL']

                if len(buys) > 0 and len(sells) > 0:
                    avg_buy = (buys['price'] * buys['shares']).sum() / buys['shares'].sum()
                    avg_sell = (sells['price'] * sells['shares']).sum() / sells['shares'].sum()
                    profit = (avg_sell - avg_buy) / avg_buy
                    trade_profits.append(profit)

            if trade_profits:
                win_rate = len([p for p in trade_profits if p > 0]) / len(trade_profits)
                avg_profit = np.mean([p for p in trade_profits if p > 0]) if any(p > 0 for p in trade_profits) else 0
                avg_loss = np.mean([p for p in trade_profits if p < 0]) if any(p < 0 for p in trade_profits) else 0
                profit_factor = abs(sum(p for p in trade_profits if p > 0) / sum(p for p in trade_profits if p < 0)) if any(p < 0 for p in trade_profits) else float('inf')
            else:
                win_rate = avg_profit = avg_loss = profit_factor = 0

            trade_stats = {
                'total': len(self.trades),
                'win_rate': round(win_rate, 4),
                'avg_profit': round(avg_profit, 4),
                'avg_loss': round(avg_loss, 4),
                'profit_factor': round(profit_factor, 4)
            }
        else:
            trade_stats = {'total': 0}

        # 月度收益
        equity_df['year_month'] = equity_df['date'].dt.to_period('M')
        monthly_returns = equity_df.groupby('year_month').apply(
            lambda x: (x['total_value'].iloc[-1] / x['total_value'].iloc[0]) - 1
        ).to_dict()
        monthly_returns = {str(k): round(v, 4) for k, v in monthly_returns.items()}

        return {
            'performance': {
                'returns': {
                    'total': round(total_return, 4),
                    'annual': round(annual_return, 4),
                    'volatility': round(volatility, 4)
                },
                'risk': {
                    'sharpe_ratio': round(sharpe, 4),
                    'sortino_ratio': round(sortino, 4),
                    'calmar_ratio': round(calmar, 4),
                    'max_drawdown': round(max_drawdown, 4),
                    'avg_drawdown_days': round(avg_drawdown_days, 1)
                },
                'trades': trade_stats
            },
            'equity_curve': equity_df[['date', 'total_value', 'cum_return']].to_dict('records'),
            'monthly_returns': monthly_returns,
            'trades_detail': [
                {
                    'date': t.date.strftime('%Y-%m-%d'),
                    'code': t.code,
                    'action': t.action,
                    'price': round(t.price, 2),
                    'shares': t.shares,
                    'amount': round(t.amount, 2),
                    'commission': round(t.commission, 2),
                    'tax': round(t.tax, 2),
                    'slippage': round(t.slippage, 2)
                }
                for t in self.trades
            ],
            'positions_history': equity_df[['date', 'positions']].to_dict('records')
        }
