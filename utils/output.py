"""
结构化输出模块
确保所有输出都是智能体可解析的JSON格式
"""
import json
import sys
from typing import Dict, Any
from datetime import datetime, date
import numpy as np
import pandas as pd


class NumpyEncoder(json.JSONEncoder):
    """处理numpy类型的JSON编码器"""
    def default(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, (datetime, date)):
            return obj.strftime('%Y-%m-%d')
        if isinstance(obj, pd.Timestamp):
            return obj.strftime('%Y-%m-%d')
        return super().default(obj)


def convert_timestamp_keys(obj):
    """递归转换字典中的Timestamp键为字符串"""
    if isinstance(obj, dict):
        return {
            k.strftime('%Y-%m-%d') if isinstance(k, (pd.Timestamp, datetime)) else k: convert_timestamp_keys(v)
            for k, v in obj.items()
        }
    elif isinstance(obj, list):
        return [convert_timestamp_keys(item) for item in obj]
    elif isinstance(obj, tuple):
        return tuple(convert_timestamp_keys(item) for item in obj)
    return obj


class OutputFormatter:
    """输出格式化器"""

    @staticmethod
    def success(data: Dict) -> str:
        """成功输出"""
        output = {
            "success": True,
            "timestamp": datetime.now().isoformat(),
            **data
        }
        # 预处理转换Timestamp键
        output = convert_timestamp_keys(output)
        return json.dumps(output, cls=NumpyEncoder, ensure_ascii=False, indent=2)

    @staticmethod
    def error(error_type: str, message: str, suggestion: str = "") -> str:
        """错误输出"""
        output = {
            "success": False,
            "error_type": error_type,
            "error_message": message,
            "suggestion": suggestion,
            "timestamp": datetime.now().isoformat()
        }
        return json.dumps(output, cls=NumpyEncoder, ensure_ascii=False, indent=2)

    @staticmethod
    def write_to_file(data: Dict, filepath: str):
        """写入文件"""
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, cls=NumpyEncoder, ensure_ascii=False, indent=2)


# 常见错误类型
ERROR_TYPES = {
    "DATA_ERROR": "数据错误",
    "STRATEGY_ERROR": "策略错误",
    "CONFIG_ERROR": "配置错误",
    "RUNTIME_ERROR": "运行时错误",
    "VALIDATION_ERROR": "验证错误"
}


def handle_exception(e: Exception, context: str = "") -> str:
    """统一异常处理"""
    error_type = "RUNTIME_ERROR"
    suggestion = ""

    if isinstance(e, FileNotFoundError):
        error_type = "DATA_ERROR"
        suggestion = "请检查数据文件路径是否正确"
    elif isinstance(e, ValueError):
        error_type = "VALIDATION_ERROR"
        suggestion = "请检查输入参数格式"
    elif isinstance(e, ImportError):
        error_type = "CONFIG_ERROR"
        suggestion = "请检查策略模块路径是否正确"
    elif "T+1" in str(e) or "commission" in str(e).lower():
        error_type = "STRATEGY_ERROR"
        suggestion = "请检查策略逻辑是否正确实现"

    message = f"{context}: {str(e)}" if context else str(e)

    return OutputFormatter.error(error_type, message, suggestion)
