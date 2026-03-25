"""
低波动质量策略 (Low Volatility Quality Strategy)

核心思想：
1. 选择历史波动率低的股票（低风险）
2. 结合趋势质量因子（高收益潜力）
3. 动态仓位管理（风险控制）

选股逻辑：
- 波动率过滤：剔除波动率最高的股票
- 趋势质量：价格位于均线上方，均线多头排列
- 动量因子：近期有正向动量但不过热
- 买入时机：回调至支撑位时买入
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
from core.strategy_base import BaseStrategy


class LowVolatilityQualityStrategy(BaseStrategy):
    """
    低波动质量策略

    参数:
        max_volatility: 最大允许波动率（过滤高波动股票）
        lookback_period: 波动率计算回看周期（周）
        ma_short: 短期均线周期
        ma_long: 长期均线周期
        select_top: 选股数量
        rebalance_freq: 调仓频率（周）
        trend_strength: 趋势强度阈值
        stop_loss: 止损比例
    """

    def __init__(self,
                 max_volatility=30.0,      # 年化波动率30%以下
                 lookback_period=12,        # 12周（约3个月）
                 ma_short=10,               # 10周均线
                 ma_long=30,                # 30周均线
                 select_top=15,             # 选15只
                 rebalance_freq=4,          # 4周调仓一次（月频）
                 trend_strength=0.05,       # 趋势强度5%
                 stop_loss=0.08):           # 8%止损
        super().__init__(
            max_volatility=max_volatility,
            lookback_period=lookback_period,
            ma_short=ma_short,
            ma_long=ma_long,
            select_top=select_top,
            rebalance_freq=rebalance_freq,
            trend_strength=trend_strength,
            stop_loss=stop_loss
        )
        self.max_volatility = max_volatility
        self.lookback_period = lookback_period
        self.ma_short = ma_short
        self.ma_long = ma_long
        self.select_top = select_top
        self.rebalance_freq = rebalance_freq
        self.trend_strength = trend_strength
        self.stop_loss = stop_loss

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        横截面选股信号生成
        """
        signals = []
        dates = sorted(data['date'].unique())

        # 需要足够的数据计算波动率
        min_periods = max(self.lookback_period, self.ma_long) + 5

        for i, date in enumerate(dates):
            # 按调仓频率执行，但第一周需要预热数据
            if i < min_periods:
                continue
            if (i - min_periods) % self.rebalance_freq != 0:
                continue

            # 获取当前日期及历史数据
            hist_data = data[data['date'] <= date].copy()
            day_data = data[data['date'] == date].copy()

            if len(day_data) == 0:
                continue

            # 计算每只股票的得分
            scores = []

            for code in day_data['code'].unique():
                stock_hist = hist_data[hist_data['code'] == code].copy()
                stock_curr = day_data[day_data['code'] == code].iloc[0]

                if len(stock_hist) < self.lookback_period:
                    continue

                score = self._calculate_score(stock_hist, stock_curr, date)
                if score is not None:
                    scores.append(score)

            if not scores:
                continue

            # 转换为DataFrame并排序
            scores_df = pd.DataFrame(scores)

            # 波动率过滤
            scores_df = scores_df[scores_df['volatility'] <= self.max_volatility]

            if len(scores_df) == 0:
                continue

            # 按综合得分排序，选取top N
            scores_df = scores_df.nlargest(self.select_top, 'total_score')

            # 生成买入信号
            for _, row in scores_df.iterrows():
                signals.append({
                    'date': date,
                    'code': row['code'],
                    'signal': 1,
                    'weight': 1.0 / self.select_top,
                    'score': row['total_score'],
                    'volatility': row['volatility'],
                    'trend_score': row['trend_score']
                })

        if signals:
            result = pd.DataFrame(signals)
        else:
            result = pd.DataFrame(columns=['date', 'code', 'signal', 'weight'])

        return result

    def _calculate_score(self, hist_data, curr_data, date) -> dict:
        """
        计算单只股票的综合得分

        返回: dict or None（不符合条件的返回None）
        """
        # 确保数据按时间排序
        hist_data = hist_data.sort_values('date')

        # 1. 停牌检查：如果价格长时间不变，视为停牌
        recent_prices = hist_data['close'].tail(5)
        if len(recent_prices) >= 3 and (recent_prices == recent_prices.iloc[0]).all():
            return None  # 停牌股票，不参与选股

        # 2. 波动率计算（年化）
        recent = hist_data.tail(self.lookback_period)
        if len(recent) < self.lookback_period // 2:
            return None

        weekly_returns = recent['close'].pct_change().dropna()
        if len(weekly_returns) < 3:
            return None

        # 如果大部分收益率为0，说明停牌
        zero_returns = (weekly_returns == 0).sum()
        if zero_returns / len(weekly_returns) > 0.5:
            return None

        # 年化波动率 = 周波动率 * sqrt(52)
        volatility = weekly_returns.std() * np.sqrt(52) * 100

        # 波动率过高直接剔除
        if volatility > self.max_volatility:
            return None

        # 2. 趋势质量得分
        trend_score = 0.0

        # 均线位置得分
        close = curr_data['close']
        ma10 = curr_data.get('MA10', close)  # 使用预计算或默认值
        ma30 = curr_data.get('MA30', close)

        # 价格相对短期均线位置（回调买入逻辑）
        if 'MA10' in curr_data and close < ma10:
            # 价格略低于MA10，视为回调机会
            ma_discount = (ma10 - close) / ma10
            if 0 < ma_discount < 0.05:  # 回调5%以内
                trend_score += 0.3 * (1 - ma_discount / 0.05)

        # 长期趋势得分（价格在MA30上方）
        if close > ma30 * 0.98:  # 允许2%的容错
            trend_score += 0.3

        # 均线多头排列
        if ma10 > ma30 * 0.95:  # 短期均线在长期均线上方或接近
            trend_score += 0.2

        # 3. 动量得分（近期表现）
        momentum_score = 0.0
        if len(hist_data) >= 5:
            # 5周收益
            ret_5w = (close - hist_data['close'].iloc[-5]) / hist_data['close'].iloc[-5]
            # 温和正动量得分最高，避免追高和抄底
            if 0 < ret_5w < 0.15:  # 5周涨0-15%
                momentum_score = 0.2 * (ret_5w / 0.15)
            elif -0.05 < ret_5w <= 0:  # 小幅下跌，可能有反弹机会
                momentum_score = 0.1

        # 4. 波动率得分（越低越好）
        vol_score = max(0, 1 - volatility / self.max_volatility) * 0.3

        # 综合得分
        total_score = trend_score + momentum_score + vol_score

        return {
            'code': curr_data['code'],
            'date': date,
            'total_score': total_score,
            'volatility': volatility,
            'trend_score': trend_score,
            'momentum_score': momentum_score,
            'vol_score': vol_score
        }

    def on_bar(self, date, code, price_data, position, cash):
        """
        逐Bar止损检查
        """
        if position > 0 and 'cost_basis' in price_data:
            current_price = price_data['close']
            cost_basis = price_data.get('cost_basis', current_price)
            loss_pct = (current_price - cost_basis) / cost_basis

            if loss_pct < -self.stop_loss:
                return {
                    'action': 'SELL',
                    'shares': position,
                    'reason': f'Stop loss triggered: {loss_pct:.2%}'
                }

        return None


class LowVolatilityMomentumStrategy(BaseStrategy):
    """
    低波动动量策略（备选方案）

    基于"低风险异常"（Low Risk Anomaly）理论：
    低波动股票长期来看往往能提供更高风险调整后收益

    选股逻辑：
    1. 计算波动率调整后动量（Momentum/Volatility）
    2. 选择比值最高的股票
    3. 调仓日卖出不在新选股列表中的股票
    """

    def __init__(self,
                 lookback_weeks=12,         # 动量回看周期
                 volatility_weeks=12,       # 波动率计算周期
                 select_top=10,             # 持仓数量
                 rebalance_freq=4,          # 调仓频率
                 max_volatility=25.0):      # 最大波动率限制
        super().__init__(
            lookback_weeks=lookback_weeks,
            volatility_weeks=volatility_weeks,
            select_top=select_top,
            rebalance_freq=rebalance_freq,
            max_volatility=max_volatility
        )
        self.lookback_weeks = lookback_weeks
        self.volatility_weeks = volatility_weeks
        self.select_top = select_top
        self.rebalance_freq = rebalance_freq
        self.max_volatility = max_volatility
        self._prev_selection = set()  # 记录上期持仓

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        选择波动率调整后动量最高的股票
        调仓日卖出不在新选股列表中的股票
        """
        signals = []
        dates = sorted(data['date'].unique())

        min_periods = max(self.lookback_weeks, self.volatility_weeks) + 5

        for i, date in enumerate(dates):
            if i < min_periods:
                continue
            if (i - min_periods) % self.rebalance_freq != 0:
                continue

            hist_data = data[data['date'] <= date].copy()
            day_data = data[data['date'] == date].copy()

            scores = []

            for code in day_data['code'].unique():
                stock_hist = hist_data[hist_data['code'] == code].copy()

                if len(stock_hist) < self.lookback_weeks:
                    continue

                stock_hist = stock_hist.sort_values('date')
                recent = stock_hist.tail(self.volatility_weeks)

                # 停牌检查：价格长时间不变
                recent_prices = recent['close'].tail(5)
                if len(recent_prices) >= 3 and (recent_prices == recent_prices.iloc[0]).all():
                    continue

                # 检查收益率是否为0（停牌）
                returns = recent['close'].pct_change().dropna()
                if len(returns) > 1 and (returns == 0).sum() / len(returns) > 0.5:
                    continue

                # 计算动量
                momentum = (recent['close'].iloc[-1] - recent['close'].iloc[0]) / recent['close'].iloc[0]

                # 计算波动率
                returns = recent['close'].pct_change().dropna()
                volatility = returns.std() * np.sqrt(52) if len(returns) > 1 else 1.0

                # 波动率过滤
                if volatility * 100 > self.max_volatility:
                    continue

                # 波动率调整后动量（夏普比率的简化版）
                risk_adj_momentum = momentum / (volatility + 0.001)  # 加小值避免除零

                scores.append({
                    'code': code,
                    'date': date,
                    'momentum': momentum,
                    'volatility': volatility,
                    'risk_adj_momentum': risk_adj_momentum
                })

            if not scores:
                continue

            scores_df = pd.DataFrame(scores)
            top_stocks = scores_df.nlargest(self.select_top, 'risk_adj_momentum')
            current_selection = set(top_stocks['code'].tolist())

            # 卖出信号：上期持有但本期不持有的股票
            sell_codes = self._prev_selection - current_selection
            for code in sell_codes:
                signals.append({
                    'date': date,
                    'code': code,
                    'signal': -1,  # 卖出
                    'weight': 0,
                    'reason': 'rebalance_sell'
                })

            # 买入信号：本期选中的股票
            for _, row in top_stocks.iterrows():
                signals.append({
                    'date': date,
                    'code': row['code'],
                    'signal': 1,  # 买入
                    'weight': 1.0 / self.select_top,
                    'score': row['risk_adj_momentum'],
                    'reason': 'rebalance_buy'
                })

            # 更新上期持仓记录
            self._prev_selection = current_selection

        return pd.DataFrame(signals) if signals else pd.DataFrame(columns=['date', 'code', 'signal', 'weight'])


# 导出别名
low_vol_quality = LowVolatilityQualityStrategy
low_vol_momentum = LowVolatilityMomentumStrategy
