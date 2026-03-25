"""
参数优化模块
使用Optuna进行智能参数搜索
"""
import optuna
import json
from typing import Dict, List, Callable
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# 禁用Optuna日志
optuna.logging.set_verbosity(optuna.logging.WARNING)


class ParameterOptimizer:
    """参数优化器"""

    def __init__(self, engine_factory: Callable, data_path: str):
        """
        参数:
            engine_factory: 创建引擎的函数 (mode) -> engine
            data_path: 数据路径
        """
        self.engine_factory = engine_factory
        self.data_path = data_path
        self.results = []

    def optimize(self,
                 strategy_class,
                 param_grid: Dict[str, List],
                 metric: str = 'sharpe_ratio',
                 n_trials: int = 50,
                 direction: str = 'maximize') -> Dict:
        """
        参数优化

        参数:
            strategy_class: 策略类（不是实例）
            param_grid: 参数搜索空间 {param_name: [values]}
            metric: 优化目标指标
            n_trials: 尝试次数
            direction: 'maximize' 或 'minimize'

        返回:
            优化结果
        """
        self.results = []
        start_time = datetime.now()

        def objective(trial):
            # 从param_grid构建参数
            params = {}
            for param_name, values in param_grid.items():
                if isinstance(values[0], int):
                    params[param_name] = trial.suggest_categorical(param_name, values)
                elif isinstance(values[0], float):
                    params[param_name] = trial.suggest_float(param_name, min(values), max(values))
                else:
                    params[param_name] = trial.suggest_categorical(param_name, values)

            # 创建策略实例
            strategy = strategy_class(**params)

            # 运行回测（使用dev模式提速）
            engine = self.engine_factory('dev')
            engine.load_data()

            try:
                result = engine.run(strategy)

                if not result.get('success'):
                    return float('-inf') if direction == 'maximize' else float('inf')

                # 记录结果
                trial_result = {
                    'trial': trial.number,
                    'params': params,
                    'metrics': result['summary']
                }
                self.results.append(trial_result)

                # 返回目标值
                value = result['summary'].get(metric, 0)
                return value

            except Exception as e:
                return float('-inf') if direction == 'maximize' else float('inf')

        # 创建study
        study = optuna.create_study(direction=direction)
        study.optimize(objective, n_trials=n_trials, show_progress_bar=False)

        # 整理结果
        elapsed = (datetime.now() - start_time).total_seconds()

        return {
            'success': True,
            'best_params': study.best_params,
            'best_value': round(study.best_value, 4),
            'metric': metric,
            'n_trials': n_trials,
            'optimization_time': round(elapsed, 2),
            'all_trials': sorted(self.results, key=lambda x: x['metrics'].get(metric, 0),
                                reverse=(direction == 'maximize'))[:20]
        }

    def grid_search(self,
                    strategy_class,
                    param_grid: Dict[str, List],
                    metric: str = 'sharpe_ratio') -> Dict:
        """
        网格搜索（全排列，适合参数空间小的情况）

        参数:
            strategy_class: 策略类
            param_grid: 参数空间
            metric: 目标指标
        """
        from itertools import product

        # 生成所有组合
        param_names = list(param_grid.keys())
        param_values = list(param_grid.values())
        combinations = list(product(*param_values))

        results = []
        best_value = float('-inf')
        best_params = None

        for combo in combinations:
            params = dict(zip(param_names, combo))
            strategy = strategy_class(**params)

            engine = self.engine_factory('dev')
            engine.load_data()

            try:
                result = engine.run(strategy)
                if result.get('success'):
                    value = result['summary'].get(metric, 0)
                    results.append({
                        'params': params,
                        metric: value,
                        'return': result['summary'].get('total_return', 0)
                    })

                    if value > best_value:
                        best_value = value
                        best_params = params
            except:
                pass

        return {
            'success': True,
            'method': 'grid_search',
            'total_combinations': len(combinations),
            'best_params': best_params,
            'best_value': round(best_value, 4),
            'metric': metric,
            'all_results': sorted(results, key=lambda x: x[metric], reverse=True)
        }
