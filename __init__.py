# Backtest Engine Skill
# A股策略开发与回测一体化引擎

from .data.loader import DataLoader
from .core.strategy_base import BaseStrategy, SignalStrategy
from .core.engine_dev import DevEngine
from .core.engine_prod import ProdEngine
from .optimization.optimizer import ParameterOptimizer
from .utils.output import OutputFormatter

__version__ = '1.0.0'
__all__ = [
    'DataLoader',
    'BaseStrategy',
    'SignalStrategy',
    'DevEngine',
    'ProdEngine',
    'ParameterOptimizer',
    'OutputFormatter',
]
