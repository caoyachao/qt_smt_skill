"""
数据加载模块
支持面板数据（panel data）格式，如 HS300_Weekly_5Years.csv
"""
import pandas as pd
import numpy as np
from typing import Optional, List, Tuple
from datetime import datetime
import os


class DataLoader:
    """
    面板数据加载器
    适用于：多只股票的数据在一个CSV文件中
    """

    def __init__(self, data_path: str):
        self.data_path = data_path
        self._data = None
        self._codes = None
        self._date_range = None

    def load(self,
             start_date: Optional[str] = None,
             end_date: Optional[str] = None,
             codes: Optional[List[str]] = None) -> pd.DataFrame:
        """
        加载数据

        参数:
            start_date: 开始日期 (YYYY-MM-DD)
            end_date: 结束日期 (YYYY-MM-DD)
            codes: 指定股票代码列表，None则加载所有

        返回:
            pd.DataFrame - 面板数据
        """
        if not os.path.exists(self.data_path):
            raise FileNotFoundError(f"数据文件不存在: {self.data_path}")

        # 读取CSV
        df = pd.read_csv(self.data_path)

        # 标准化列名
        df = self._standardize_columns(df)

        # 日期处理
        df['date'] = pd.to_datetime(df['date'])

        # 过滤日期
        if start_date:
            df = df[df['date'] >= pd.to_datetime(start_date)]
        if end_date:
            df = df[df['date'] <= pd.to_datetime(end_date)]

        # 过滤股票
        if codes:
            df = df[df['code'].isin(codes)]

        # 排序
        df = df.sort_values(['code', 'date']).reset_index(drop=True)

        self._data = df
        self._codes = df['code'].unique().tolist()
        self._date_range = (df['date'].min().strftime('%Y-%m-%d'),
                           df['date'].max().strftime('%Y-%m-%d'))

        return df

    def _standardize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """标准化列名映射"""
        column_mapping = {
            # 时间
            'time': 'date',
            'Time': 'date',
            'TIME': 'date',
            'trade_date': 'date',
            'TradeDate': 'date',

            # 代码
            'thscode': 'code',
            'Thscode': 'code',
            'THSCODE': 'code',
            'ts_code': 'code',
            'stock_code': 'code',
            'StockCode': 'code',

            # 名称
            'stock_name': 'name',
            'StockName': 'name',
            'name': 'name',

            # 价格
            'Open': 'open',
            'OPEN': 'open',
            'High': 'high',
            'HIGH': 'high',
            'Low': 'low',
            'LOW': 'low',
            'Close': 'close',
            'CLOSE': 'close',

            # 成交量
            'Volume': 'volume',
            'VOLUME': 'volume',
            'vol': 'volume',
            'Vol': 'volume',
        }

        df = df.rename(columns=column_mapping)

        # 确保必需列存在
        required = ['date', 'code', 'open', 'high', 'low', 'close', 'volume']
        missing = [col for col in required if col not in df.columns]
        if missing:
            raise ValueError(f"数据缺少必需列: {missing}")

        return df

    def get_codes(self) -> List[str]:
        """获取所有股票代码"""
        if self._codes is None:
            raise RuntimeError("请先调用 load() 加载数据")
        return self._codes

    def get_date_range(self) -> Tuple[str, str]:
        """获取数据日期范围"""
        if self._date_range is None:
            raise RuntimeError("请先调用 load() 加载数据")
        return self._date_range

    def get_single_stock(self, code: str) -> pd.DataFrame:
        """获取单只股票数据"""
        if self._data is None:
            raise RuntimeError("请先调用 load() 加载数据")
        return self._data[self._data['code'] == code].copy()

    def get_panel_data(self, pivot: bool = False) -> pd.DataFrame:
        """
        获取面板数据

        参数:
            pivot: 是否转换为宽格式（以date为索引，code为列）
        """
        if self._data is None:
            raise RuntimeError("请先调用 load() 加载数据")

        if pivot:
            return self._data.pivot_table(
                index='date',
                columns='code',
                values=['open', 'high', 'low', 'close', 'volume']
            )

        return self._data.copy()

    @property
    def data_info(self) -> dict:
        """数据信息摘要"""
        if self._data is None:
            return {"status": "未加载"}

        return {
            "status": "已加载",
            "file": self.data_path,
            "codes_count": len(self._codes),
            "date_range": self._date_range,
            "total_rows": len(self._data),
            "columns": self._data.columns.tolist(),
            "indicators": [col for col in self._data.columns
                          if col not in ['date', 'code', 'name', 'open', 'high', 'low', 'close', 'volume']]
        }


class DataValidator:
    """数据质量检查"""

    @staticmethod
    def validate(df: pd.DataFrame) -> dict:
        """
        验证数据质量

        返回:
            dict - 包含检查结果和建议
        """
        issues = []
        warnings_list = []

        # 检查必需列
        required = ['date', 'code', 'open', 'high', 'low', 'close', 'volume']
        for col in required:
            if col not in df.columns:
                issues.append(f"缺少必需列: {col}")

        if issues:
            return {"valid": False, "issues": issues, "warnings": warnings_list}

        # 检查数据类型
        numeric_cols = ['open', 'high', 'low', 'close', 'volume']
        for col in numeric_cols:
            if not pd.api.types.is_numeric_dtype(df[col]):
                issues.append(f"列 {col} 应为数值类型")

        # 检查价格逻辑
        invalid_price = df[(df['high'] < df['low']) |
                          (df['high'] < df['close']) |
                          (df['high'] < df['open']) |
                          (df['low'] > df['close']) |
                          (df['low'] > df['open'])]
        if len(invalid_price) > 0:
            warnings_list.append(f"发现 {len(invalid_price)} 行价格逻辑异常 (high < low 或 close超出范围)")

        # 检查零成交量
        zero_volume = df[df['volume'] == 0]
        if len(zero_volume) > 0:
            warnings_list.append(f"发现 {len(zero_volume)} 行零成交量数据（可能为停牌）")

        # 检查缺失值
        missing = df.isnull().sum()
        if missing.any():
            warnings_list.append(f"列缺失值统计: {missing[missing > 0].to_dict()}")

        # 检查每只股票的数据连续性
        for code in df['code'].unique()[:5]:  # 只检查前5只
            code_data = df[df['code'] == code]
            date_diff = code_data['date'].diff().dt.days
            gaps = date_diff[date_diff > 7]  # 超过7天的间隔
            if len(gaps) > 0:
                warnings_list.append(f"股票 {code} 存在 {len(gaps)} 个数据断点")

        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "warnings": warnings_list
        }
