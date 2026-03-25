#!/usr/bin/env python3
"""
快速测试脚本 - 验证回测引擎是否正常工作
"""
import sys
import os

# 添加当前目录到路径（确保可以从skill目录内运行）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd

# 直接导入本地模块
from data.loader import DataLoader
from core.engine_dev import DevEngine
from core.engine_prod import ProdEngine
from examples.strategies import RSIStrategy

# 获取项目根目录（假设从 QT/.agents/skills/backtest-engine/ 运行）
SKILL_DIR = os.path.dirname(os.path.abspath(__file__))
# 向上三级到 QT 目录
PROJECT_ROOT = os.path.abspath(os.path.join(SKILL_DIR, '../../..'))
DATA_PATH = os.path.join(PROJECT_ROOT, 'data', 'hs300', 'HS300_Weekly_5Years.csv')


def test_data_loader():
    """测试数据加载"""
    print("=" * 60)
    print("测试1: 数据加载器")
    print("=" * 60)

    # 检查数据文件
    if not os.path.exists(DATA_PATH):
        print(f"⚠️ 数据文件不存在: {DATA_PATH}")
        print(f"   项目根目录: {PROJECT_ROOT}")
        print("请确保 data/hs300/HS300_Weekly_5Years.csv 存在")
        return False

    try:
        loader = DataLoader(DATA_PATH)
        df = loader.load()

        print(f"✅ 数据加载成功")
        print(f"   股票数量: {len(loader.get_codes())}")
        print(f"   日期范围: {loader.get_date_range()}")
        print(f"   数据行数: {len(df)}")
        print(f"   可用指标: {loader.data_info['indicators'][:10]}...")
        return True
    except Exception as e:
        print(f"❌ 数据加载失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_dev_engine():
    """测试开发模式"""
    print("\n" + "=" * 60)
    print("测试2: 开发模式回测")
    print("=" * 60)

    if not os.path.exists(DATA_PATH):
        print(f"⚠️ 跳过测试 - 数据文件不存在")
        return False

    try:
        engine = DevEngine(DATA_PATH)
        engine.load_data(codes=None)  # 加载全部

        # 使用RSI策略
        strategy = RSIStrategy(rsi_period=14, oversold=25, overbought=75)

        # 运行回测
        result = engine.run(strategy)

        if result.get('success'):
            summary = result['summary']
            print(f"✅ 回测成功")
            print(f"   总收益: {summary['total_return']:.2%}")
            print(f"   年化收益: {summary['annual_return']:.2%}")
            print(f"   夏普比率: {summary['sharpe_ratio']:.2f}")
            print(f"   最大回撤: {summary['max_drawdown']:.2%}")
            print(f"   信号数量: {result['signals']['total_signals']}")
            return True
        else:
            print(f"❌ 回测失败: {result}")
            return False

    except Exception as e:
        print(f"❌ 回测失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_prod_engine():
    """测试回测模式"""
    print("\n" + "=" * 60)
    print("测试3: 回测模式 (只测2只股票)")
    print("=" * 60)

    if not os.path.exists(DATA_PATH):
        print(f"⚠️ 跳过测试 - 数据文件不存在")
        return False

    try:
        engine = ProdEngine(DATA_PATH)
        engine.load_data(codes=['600519.SH', '000858.SZ'])
        engine.set_config(initial_cash=1000000, commission=0.0005)

        strategy = RSIStrategy(rsi_period=14, oversold=25, overbought=75)

        result = engine.run(strategy)

        if result.get('success'):
            perf = result['performance']
            print(f"✅ 回测成功")
            print(f"   总收益: {perf['returns']['total']:.2%}")
            print(f"   夏普比率: {perf['risk']['sharpe_ratio']:.2f}")
            print(f"   交易次数: {perf['trades']['total']}")
            print(f"   交易明细: {len(result['trades_detail'])} 条记录")
            return True
        else:
            print(f"❌ 回测失败: {result}")
            return False

    except Exception as e:
        print(f"❌ 回测失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    print("\n" + "🔥" * 30)
    print("  回测引擎测试套件")
    print("🔥" * 30 + "\n")

    results = []

    # 运行测试
    results.append(("数据加载", test_data_loader()))
    results.append(("开发模式", test_dev_engine()))
    results.append(("回测模式", test_prod_engine()))

    # 汇总
    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)

    passed = sum(1 for _, r in results if r)
    total = len(results)

    for name, result in results:
        status = "✅ 通过" if result else "❌ 失败"
        print(f"   {name}: {status}")

    print(f"\n总计: {passed}/{total} 项通过")

    if passed == total:
        print("\n🎉 所有测试通过！回测引擎已就绪")
        return 0
    else:
        print(f"\n⚠️ {total - passed} 项测试失败，请检查配置")
        return 1


if __name__ == '__main__':
    sys.exit(main())
