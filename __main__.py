"""主入口模块
命令行接口
"""
import sys
import os

# 添加当前目录到路径（确保可以作为模块运行）
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

import argparse
import json
from datetime import datetime
import importlib
import importlib.util
from abc import ABC


def find_strategy_class(module, class_name=None):
    """从模块中找到策略类

    Args:
        module: 模块对象
        class_name: 指定的类名，如果为None则返回第一个找到的
    """
    for name in dir(module):
        if class_name and name != class_name:
            continue
        obj = getattr(module, name)
        if (isinstance(obj, type) and
            name.endswith('Strategy') and
            obj.__bases__[0] is not ABC and  # 不直接继承自ABC
            obj.__module__ == module.__name__):
            return obj
    return None


def load_strategy(strategy_path: str, params: dict):
    """动态加载策略

    支持格式:
    - INLINE:<code> - 内联代码
    - /path/to/file.py - 文件路径
    - examples.strategies - 模块路径（返回第一个策略类）
    - examples.strategies:RSIStrategy - 模块路径+指定类名
    """
    # 处理内联策略
    if strategy_path.startswith('INLINE:'):
        code = strategy_path[7:]
        namespace = {'ABC': ABC}
        exec(code, namespace)
        # 找到策略类
        for name, obj in namespace.items():
            if isinstance(obj, type) and name.endswith('Strategy') and obj.__bases__[0] is not ABC:
                return obj(**params)
        raise ValueError("内联策略中未找到策略类")

    # 解析模块路径和类名
    class_name = None
    if ':' in strategy_path:
        strategy_path, class_name = strategy_path.split(':')

    # 处理文件路径
    if '/' in strategy_path or '\\' in strategy_path:
        # 文件路径
        spec = importlib.util.spec_from_file_location("strategy", strategy_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    else:
        # 模块路径（如 examples.strategies）
        module = importlib.import_module(strategy_path)

    # 找到策略类
    strategy_class = find_strategy_class(module, class_name)

    if strategy_class is None:
        raise ValueError(f"在 {strategy_path} 中未找到策略类")

    return strategy_class(**params)


def cmd_run(args):
    """运行回测"""
    from data.loader import DataLoader
    from core.engine_dev import DevEngine
    from core.engine_prod import ProdEngine
    from utils.output import OutputFormatter, handle_exception

    try:
        # 加载策略
        params = json.loads(args.params) if args.params else {}
        strategy = load_strategy(args.strategy, params)

        # 创建引擎
        if args.mode == 'dev':
            engine = DevEngine(args.data)
            engine.load_data(
                start_date=args.start_date,
                end_date=args.end_date,
                codes=args.stocks.split(',') if args.stocks else None
            )
            result = engine.run(strategy)
        else:
            engine = ProdEngine(args.data)
            engine.load_data(
                start_date=args.start_date,
                end_date=args.end_date,
                codes=args.stocks.split(',') if args.stocks else None
            )

            # 设置配置
            if args.config:
                config = json.loads(args.config)
                engine.set_config(
                    initial_cash=config.get('initial_cash', 1000000),
                    commission=config.get('commission', 0.0005),
                    tax=config.get('tax', 0.0005),
                    slippage=config.get('slippage', 0.001)
                )

            result = engine.run(strategy)

        # 输出结果
        output = OutputFormatter.success(result)

        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(output)
            print(json.dumps({"success": True, "output_path": args.output}))
        else:
            print(output)

    except Exception as e:
        error_output = handle_exception(e, "运行回测时出错")
        print(error_output)
        sys.exit(1)


def cmd_optimize(args):
    """参数优化"""
    from optimization.optimizer import ParameterOptimizer
    from core.engine_dev import DevEngine
    from utils.output import OutputFormatter, handle_exception

    try:
        # 加载策略类
        if '/' in args.strategy or '\\' in args.strategy:
            spec = importlib.util.spec_from_file_location("strategy", args.strategy)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        else:
            module = importlib.import_module(args.strategy)

        strategy_class = find_strategy_class(module)

        if strategy_class is None:
            raise ValueError(f"未找到策略类")

        # 参数空间
        param_grid = json.loads(args.param_grid)

        # 创建优化器
        def engine_factory(mode):
            if mode == 'dev':
                e = DevEngine(args.data)
                e.load_data()
                return e
            return None

        optimizer = ParameterOptimizer(engine_factory, args.data)

        # 执行优化
        if args.method == 'optuna':
            result = optimizer.optimize(
                strategy_class,
                param_grid,
                metric=args.metric,
                n_trials=args.n_trials
            )
        else:
            result = optimizer.grid_search(
                strategy_class,
                param_grid,
                metric=args.metric
            )

        # 输出结果
        output = OutputFormatter.success(result)

        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(output)
            print(json.dumps({"success": True, "output_path": args.output}))
        else:
            print(output)

    except Exception as e:
        error_output = handle_exception(e, "参数优化时出错")
        print(error_output)
        sys.exit(1)


def cmd_info(args):
    """查看数据信息"""
    from data.loader import DataLoader
    from utils.output import OutputFormatter

    try:
        loader = DataLoader(args.data)
        loader.load()
        info = loader.data_info
        print(OutputFormatter.success({"data_info": info}))
    except Exception as e:
        print(OutputFormatter.error("DATA_ERROR", str(e), "请检查数据文件路径"))
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description='A股策略回测引擎')
    subparsers = parser.add_subparsers(dest='command', help='可用命令')

    # run 命令
    run_parser = subparsers.add_parser('run', help='运行回测')
    run_parser.add_argument('--mode', choices=['dev', 'prod'], default='dev',
                           help='运行模式: dev=快速验证, prod=严谨回测')
    run_parser.add_argument('--data', required=True, help='数据文件路径')
    run_parser.add_argument('--strategy', required=True,
                           help='策略路径 (如 examples.strategies:RSIStrategy 或 /path/to/strategy.py:ClassName)')
    run_parser.add_argument('--params', help='策略参数JSON字符串')
    run_parser.add_argument('--config', help='回测配置JSON字符串（仅prod模式）')
    run_parser.add_argument('--start-date', help='开始日期 (YYYY-MM-DD)')
    run_parser.add_argument('--end-date', help='结束日期 (YYYY-MM-DD)')
    run_parser.add_argument('--stocks', help='指定股票代码，逗号分隔')
    run_parser.add_argument('--output', '-o', help='输出文件路径')
    run_parser.set_defaults(func=cmd_run)

    # optimize 命令
    opt_parser = subparsers.add_parser('optimize', help='参数优化')
    opt_parser.add_argument('--data', required=True, help='数据文件路径')
    opt_parser.add_argument('--strategy', required=True, help='策略模块路径')
    opt_parser.add_argument('--param-grid', required=True, help='参数空间JSON')
    opt_parser.add_argument('--metric', default='sharpe_ratio',
                           help='优化目标指标')
    opt_parser.add_argument('--n-trials', type=int, default=50,
                           help='优化尝试次数（optuna模式）')
    opt_parser.add_argument('--method', choices=['optuna', 'grid'], default='optuna',
                           help='优化方法')
    opt_parser.add_argument('--output', '-o', help='输出文件路径')
    opt_parser.set_defaults(func=cmd_optimize)

    # info 命令
    info_parser = subparsers.add_parser('info', help='查看数据信息')
    info_parser.add_argument('--data', required=True, help='数据文件路径')
    info_parser.set_defaults(func=cmd_info)

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == '__main__':
    main()
