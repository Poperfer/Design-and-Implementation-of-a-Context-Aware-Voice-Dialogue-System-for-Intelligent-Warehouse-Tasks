#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
结构化日志系统
提供JSON格式的结构化日志记录，支持请求追踪、性能监控、错误记录
"""

import json
import logging
import os
import sys
import threading
import time
import uuid
from datetime import datetime
from typing import Dict, List, Any, Optional
from functools import wraps
from contextlib import contextmanager


class StructuredLogFormatter(logging.Formatter):
    """结构化日志格式化器"""
    
    def format(self, record):
        """格式化日志记录为JSON"""
        log_data = {
            'timestamp': datetime.now().isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }
        
        # 添加额外字段
        if hasattr(record, 'extra_data'):
            log_data['data'] = record.extra_data
        
        # 添加异常信息
        if record.exc_info:
            log_data['exception'] = {
                'type': record.exc_info[0].__name__,
                'message': str(record.exc_info[1]),
                'traceback': self.formatException(record.exc_info)
            }
        
        return json.dumps(log_data, ensure_ascii=False)


class StructuredLogger:
    """结构化日志记录器"""
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls, *args, **kwargs):
        """单例模式"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, 
                 name: str = "warehouse_voice_system",
                 log_dir: str = None,
                 level: int = logging.INFO,
                 console_output: bool = True):
        """
        初始化结构化日志记录器
        
        Args:
            name: 日志记录器名称
            log_dir: 日志文件目录
            level: 日志级别
            console_output: 是否输出到控制台
        """
        if hasattr(self, '_initialized') and self._initialized:
            return
        
        self.name = name
        self.log_dir = log_dir or os.path.join(os.path.dirname(__file__), '..', 'logs')
        os.makedirs(self.log_dir, exist_ok=True)
        
        # 创建日志记录器
        self.logger = logging.getLogger(name)
        self.logger.setLevel(level)
        self.logger.handlers = []  # 清除已有处理器
        
        # 文件处理器 - JSON格式
        log_file = os.path.join(self.log_dir, f'{name}.json.log')
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setFormatter(StructuredLogFormatter())
        self.logger.addHandler(file_handler)
        
        # 控制台处理器
        if console_output:
            console_handler = logging.StreamHandler(sys.stdout)
            console_format = logging.Formatter(
                '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s'
            )
            console_handler.setFormatter(console_format)
            self.logger.addHandler(console_handler)
        
        # 请求追踪存储
        self.request_context = threading.local()
        
        # 性能指标存储
        self.metrics = {
            'requests': [],
            'nlu_operations': [],
            'db_operations': [],
            'errors': []
        }
        
        self._initialized = True
    
    def _get_request_id(self) -> str:
        """获取当前请求ID"""
        return getattr(self.request_context, 'request_id', 'no-request-id')
    
    def _get_user_id(self) -> str:
        """获取当前用户ID"""
        return getattr(self.request_context, 'user_id', 'anonymous')
    
    def set_context(self, request_id: str = None, user_id: str = None):
        """设置当前请求上下文"""
        if request_id:
            self.request_context.request_id = request_id
        if user_id:
            self.request_context.user_id = user_id
    
    def clear_context(self):
        """清除当前请求上下文"""
        self.request_context.request_id = None
        self.request_context.user_id = None
    
    def _log(self, level: int, message: str, **kwargs):
        """内部日志方法"""
        extra_data = {
            'request_id': self._get_request_id(),
            'user_id': self._get_user_id(),
            **kwargs
        }
        
        record = self.logger.makeRecord(
            self.name, level, '', 0, message, (), None
        )
        record.extra_data = extra_data
        self.logger.handle(record)
    
    def debug(self, message: str, **kwargs):
        """调试日志"""
        self._log(logging.DEBUG, message, **kwargs)
    
    def info(self, message: str, **kwargs):
        """信息日志"""
        self._log(logging.INFO, message, **kwargs)
    
    def warning(self, message: str, **kwargs):
        """警告日志"""
        self._log(logging.WARNING, message, **kwargs)
    
    def error(self, message: str, **kwargs):
        """错误日志"""
        self._log(logging.ERROR, message, **kwargs)
        self.metrics['errors'].append({
            'timestamp': datetime.now().isoformat(),
            'message': message,
            'data': kwargs
        })
    
    def critical(self, message: str, **kwargs):
        """严重错误日志"""
        self._log(logging.CRITICAL, message, **kwargs)
    
    # ==================== 业务专用日志方法 ====================
    
    def log_request(self, 
                   endpoint: str, 
                   method: str, 
                   params: Dict = None, 
                   user: str = None,
                   request_id: str = None):
        """
        记录HTTP请求
        
        Args:
            endpoint: API端点
            method: HTTP方法
            params: 请求参数
            user: 用户标识
            request_id: 请求ID
        """
        request_id = request_id or str(uuid.uuid4())[:8]
        self.set_context(request_id=request_id, user_id=user)
        
        self.info(
            f"API请求: {method} {endpoint}",
            type='api_request',
            endpoint=endpoint,
            method=method,
            params=params or {},
            user=user
        )
        
        self.metrics['requests'].append({
            'timestamp': datetime.now().isoformat(),
            'request_id': request_id,
            'endpoint': endpoint,
            'method': method
        })
        
        return request_id
    
    def log_response(self,
                    endpoint: str,
                    status_code: int,
                    response_time: float,
                    success: bool = True):
        """
        记录HTTP响应
        
        Args:
            endpoint: API端点
            status_code: 状态码
            response_time: 响应时间（秒）
            success: 是否成功
        """
        self.info(
            f"API响应: {endpoint} [{status_code}] ({response_time*1000:.2f}ms)",
            type='api_response',
            endpoint=endpoint,
            status_code=status_code,
            response_time_ms=round(response_time * 1000, 2),
            success=success
        )
    
    def log_nlu(self,
               text: str,
               intent: str,
               confidence: float,
               entities: Dict = None,
               processing_time: float = None):
        """
        记录NLU处理
        
        Args:
            text: 输入文本
            intent: 识别的意图
            confidence: 置信度
            entities: 提取的实体
            processing_time: 处理时间（秒）
        """
        self.info(
            f"NLU处理: '{text}' -> {intent} ({confidence:.2f})",
            type='nlu_operation',
            input_text=text,
            intent=intent,
            confidence=round(confidence, 4),
            entities=entities or {},
            processing_time_ms=round(processing_time * 1000, 2) if processing_time else None
        )
        
        self.metrics['nlu_operations'].append({
            'timestamp': datetime.now().isoformat(),
            'text': text,
            'intent': intent,
            'confidence': confidence,
            'processing_time': processing_time
        })
    
    def log_dialogue(self,
                    intent: str,
                    slots: Dict,
                    state: str,
                    action: str,
                    response_text: str = None):
        """
        记录对话处理
        
        Args:
            intent: 意图
            slots: 槽位
            state: 当前状态
            action: 执行动作
            response_text: 响应文本
        """
        self.info(
            f"对话处理: {intent} @ {state} -> {action}",
            type='dialogue_operation',
            intent=intent,
            slots=slots,
            state=state,
            action=action,
            response_text=response_text
        )
    
    def log_db_operation(self,
                        operation: str,
                        table: str,
                        record_id: Any = None,
                        duration: float = None,
                        success: bool = True,
                        error: str = None):
        """
        记录数据库操作
        
        Args:
            operation: 操作类型（INSERT/UPDATE/DELETE/SELECT）
            table: 表名
            record_id: 记录ID
            duration: 执行时间（秒）
            success: 是否成功
            error: 错误信息
        """
        level = logging.INFO if success else logging.ERROR
        self._log(
            level,
            f"数据库操作: {operation} on {table}" + (f" (ID: {record_id})" if record_id else ""),
            type='db_operation',
            operation=operation,
            table=table,
            record_id=str(record_id) if record_id else None,
            duration_ms=round(duration * 1000, 2) if duration else None,
            success=success,
            error=error
        )
        
        self.metrics['db_operations'].append({
            'timestamp': datetime.now().isoformat(),
            'operation': operation,
            'table': table,
            'success': success,
            'duration': duration
        })
    
    def log_performance(self,
                       operation: str,
                       duration: float,
                       success: bool = True,
                       details: Dict = None):
        """
        记录性能指标
        
        Args:
            operation: 操作名称
            duration: 执行时间（秒）
            success: 是否成功
            details: 额外详情
        """
        self.info(
            f"性能记录: {operation} ({duration*1000:.2f}ms)",
            type='performance',
            operation=operation,
            duration_ms=round(duration * 1000, 2),
            success=success,
            details=details or {}
        )
    
    def log_inventory_operation(self,
                               operation: str,
                               product: str,
                               quantity: int = None,
                               location: str = None,
                               user: str = None,
                               success: bool = True):
        """
        记录库存操作
        
        Args:
            operation: 操作类型（入库/出库/盘点/调拨）
            product: 商品名称
            quantity: 数量
            location: 货位
            user: 操作用户
            success: 是否成功
        """
        level = logging.INFO if success else logging.WARNING
        self._log(
            level,
            f"库存操作: {operation} - {product}" + (f" x{quantity}" if quantity else ""),
            type='inventory_operation',
            operation=operation,
            product=product,
            quantity=quantity,
            location=location,
            user=user,
            success=success
        )
    
    def log_error_with_context(self,
                               error: Exception,
                               context: Dict = None):
        """
        记录带上下文的错误
        
        Args:
            error: 异常对象
            context: 上下文信息
        """
        self.error(
            f"异常: {type(error).__name__}: {str(error)}",
            type='exception',
            exception_type=type(error).__name__,
            exception_message=str(error),
            context=context or {}
        )
    
    # ==================== 装饰器和上下文管理器 ====================
    
    def log_function(self, func_name: str = None):
        """
        函数调用日志装饰器
        
        Args:
            func_name: 函数名称（默认使用实际函数名）
        """
        def decorator(func):
            @wraps(func)
            def wrapper(*args, **kwargs):
                name = func_name or func.__name__
                start_time = time.time()
                
                self.debug(f"函数调用开始: {name}", args_count=len(args), kwargs_keys=list(kwargs.keys()))
                
                try:
                    result = func(*args, **kwargs)
                    duration = time.time() - start_time
                    self.debug(f"函数调用完成: {name}", duration_ms=round(duration*1000, 2))
                    return result
                except Exception as e:
                    duration = time.time() - start_time
                    self.log_error_with_context(e, {
                        'function': name,
                        'duration_ms': round(duration*1000, 2)
                    })
                    raise
            
            return wrapper
        return decorator
    
    @contextmanager
    def log_operation(self, operation_name: str, **kwargs):
        """
        操作日志上下文管理器
        
        Args:
            operation_name: 操作名称
            **kwargs: 额外参数
        
        Usage:
            with logger.log_operation("NLU处理", text="查询库存"):
                # 执行操作
                pass
        """
        start_time = time.time()
        self.debug(f"操作开始: {operation_name}", **kwargs)
        
        try:
            yield
            duration = time.time() - start_time
            self.info(f"操作完成: {operation_name}", 
                     duration_ms=round(duration*1000, 2), 
                     success=True,
                     **kwargs)
        except Exception as e:
            duration = time.time() - start_time
            self.error(f"操作失败: {operation_name}",
                      duration_ms=round(duration*1000, 2),
                      success=False,
                      error=str(e),
                      **kwargs)
            raise
    
    # ==================== 报告和统计方法 ====================
    
    def get_metrics_summary(self) -> Dict[str, Any]:
        """获取指标统计摘要"""
        requests = self.metrics['requests']
        nlu_ops = self.metrics['nlu_operations']
        db_ops = self.metrics['db_operations']
        errors = self.metrics['errors']
        
        return {
            'requests': {
                'total': len(requests),
                'endpoints': self._count_by_field(requests, 'endpoint')
            },
            'nlu_operations': {
                'total': len(nlu_ops),
                'avg_confidence': self._avg_field(nlu_ops, 'confidence'),
                'intents': self._count_by_field(nlu_ops, 'intent')
            },
            'db_operations': {
                'total': len(db_ops),
                'success_rate': self._success_rate(db_ops),
                'operations': self._count_by_field(db_ops, 'operation')
            },
            'errors': {
                'total': len(errors),
                'recent': errors[-10:]  # 最近10个错误
            }
        }
    
    def _count_by_field(self, items: List[Dict], field: str) -> Dict[str, int]:
        """按字段统计"""
        counts = {}
        for item in items:
            key = item.get(field, 'unknown')
            counts[key] = counts.get(key, 0) + 1
        return counts
    
    def _avg_field(self, items: List[Dict], field: str) -> float:
        """计算字段平均值"""
        values = [item.get(field) for item in items if item.get(field) is not None]
        return sum(values) / len(values) if values else 0
    
    def _success_rate(self, items: List[Dict]) -> float:
        """计算成功率"""
        if not items:
            return 0
        success_count = sum(1 for item in items if item.get('success', True))
        return success_count / len(items) * 100
    
    def export_logs(self, 
                   output_file: str = None,
                   start_time: datetime = None,
                   end_time: datetime = None) -> str:
        """
        导出日志
        
        Args:
            output_file: 输出文件路径
            start_time: 开始时间
            end_time: 结束时间
        
        Returns:
            导出文件路径
        """
        output_file = output_file or os.path.join(
            self.log_dir, 
            f'log_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
        )
        
        export_data = {
            'export_time': datetime.now().isoformat(),
            'time_range': {
                'start': start_time.isoformat() if start_time else None,
                'end': end_time.isoformat() if end_time else None
            },
            'metrics_summary': self.get_metrics_summary()
        }
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2)
        
        self.info(f"日志已导出: {output_file}")
        return output_file
    
    def clear_old_metrics(self, max_items: int = 1000):
        """清理旧指标数据"""
        for key in self.metrics:
            if len(self.metrics[key]) > max_items:
                self.metrics[key] = self.metrics[key][-max_items:]
        
        self.debug(f"清理旧指标数据，保留最近{max_items}条")


# 创建全局日志记录器实例
logger = StructuredLogger()


def get_logger() -> StructuredLogger:
    """获取全局日志记录器"""
    return logger


# 便捷函数
def log_request(endpoint: str, method: str, **kwargs) -> str:
    """记录请求"""
    return logger.log_request(endpoint, method, **kwargs)


def log_response(endpoint: str, status_code: int, response_time: float, **kwargs):
    """记录响应"""
    logger.log_response(endpoint, status_code, response_time, **kwargs)


def log_nlu(text: str, intent: str, confidence: float, **kwargs):
    """记录NLU处理"""
    logger.log_nlu(text, intent, confidence, **kwargs)


def log_error(error: Exception, context: Dict = None):
    """记录错误"""
    logger.log_error_with_context(error, context)


# 测试代码
if __name__ == "__main__":
    print("=" * 60)
    print("结构化日志系统测试")
    print("=" * 60)
    
    # 测试基本日志功能
    logger = StructuredLogger("test_logger", console_output=True)
    
    # 设置上下文
    logger.set_context(request_id="req-12345", user_id="admin")
    
    # 测试各级别日志
    logger.debug("这是调试日志")
    logger.info("这是信息日志")
    logger.warning("这是警告日志")
    logger.error("这是错误日志")
    
    # 测试业务日志
    print("\n业务日志测试:")
    logger.log_request("/api/nlu", "POST", {"text": "查询库存"})
    logger.log_response("/api/nlu", 200, 0.125)
    logger.log_nlu("查询牛奶库存", "query", 0.95, {"product": "牛奶"}, 0.05)
    logger.log_db_operation("SELECT", "inventory", duration=0.02)
    logger.log_inventory_operation("入库", "牛奶", 100, "A01", "admin")
    
    # 测试装饰器
    print("\n装饰器测试:")
    @logger.log_function("测试函数")
    def test_function(x, y):
        return x + y
    
    result = test_function(1, 2)
    print(f"函数结果: {result}")
    
    # 测试上下文管理器
    print("\n上下文管理器测试:")
    with logger.log_operation("测试操作", param="value"):
        time.sleep(0.1)
    
    # 获取指标摘要
    print("\n指标摘要:")
    summary = logger.get_metrics_summary()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    
    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)
