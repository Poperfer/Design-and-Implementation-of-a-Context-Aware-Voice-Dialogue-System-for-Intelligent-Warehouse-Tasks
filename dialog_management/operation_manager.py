#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
操作管理器
集成确认机制、撤销操作、离线模式等功能
"""

from dialog_management.confirmation_manager import confirmation_manager
from data_persistence.extended_database_manager import ExtendedDatabaseManager
from data_persistence.database_manager import DatabaseManager
from datetime import datetime
from typing import Dict, Any, Optional


class OperationManager:
    """操作管理器"""
    
    def __init__(self):
        self._db_manager = None
        self._extended_db = None
        self.undo_stack = []  # 撤销栈
        self.max_undo_size = 50  # 最大撤销记录数
    
    @property
    def db_manager(self):
        """延迟初始化数据库管理器"""
        if self._db_manager is None:
            self._db_manager = DatabaseManager()
        return self._db_manager
    
    @property
    def extended_db(self):
        """延迟初始化扩展数据库管理器"""
        if self._extended_db is None:
            self._extended_db = ExtendedDatabaseManager()
        return self._extended_db
        
    def execute_with_undo(self, operation_type: str, operation_func: callable, 
                         undo_func: callable, *args, **kwargs) -> Dict[str, Any]:
        """
        执行支持撤销的操作
        
        Args:
            operation_type: 操作类型
            operation_func: 执行操作的函数
            undo_func: 撤销操作的函数
            *args, **kwargs: 操作函数的参数
            
        Returns:
            操作结果
        """
        try:
            # 执行操作
            result = operation_func(*args, **kwargs)
            
            if result.get('success'):
                # 记录到撤销栈
                undo_record = {
                    'type': operation_type,
                    'timestamp': datetime.now(),
                    'operation_data': {
                        'args': args,
                        'kwargs': kwargs,
                        'result': result
                    },
                    'undo_func': undo_func
                }
                self.undo_stack.append(undo_record)
                
                # 限制撤销栈大小
                if len(self.undo_stack) > self.max_undo_size:
                    self.undo_stack.pop(0)
                
                # 保存到数据库
                self._save_undo_record(undo_record)
            
            return result
            
        except Exception as e:
            return {
                'success': False,
                'message': f'操作执行失败: {str(e)}'
            }
    
    def undo_last_operation(self, user_id: int) -> Dict[str, Any]:
        """
        撤销最后一次操作
        
        Args:
            user_id: 用户ID
            
        Returns:
            撤销结果
        """
        if not self.undo_stack:
            return {
                'success': False,
                'message': '没有可撤销的操作'
            }
        
        # 获取最后一条记录
        undo_record = self.undo_stack.pop()
        
        try:
            # 执行撤销函数
            undo_func = undo_record['undo_func']
            result = undo_func(undo_record['operation_data'])
            
            # 更新数据库中的撤销记录状态
            self._mark_undo_record_as_undone(undo_record)
            
            return {
                'success': True,
                'message': f"成功撤销操作: {undo_record['type']}",
                'undone_operation': undo_record['type']
            }
            
        except Exception as e:
            # 撤销失败，将记录放回栈中
            self.undo_stack.append(undo_record)
            return {
                'success': False,
                'message': f'撤销操作失败: {str(e)}'
            }
    
    def get_undo_history(self, user_id: int, limit: int = 10) -> list:
        """
        获取操作历史（可撤销的）
        
        Args:
            user_id: 用户ID
            limit: 返回记录数限制
            
        Returns:
            操作历史列表
        """
        history = []
        for record in reversed(self.undo_stack[-limit:]):
            history.append({
                'type': record['type'],
                'timestamp': record['timestamp'].isoformat()
            })
        return history
    
    def _save_undo_record(self, undo_record: Dict[str, Any]):
        """保存撤销记录到数据库"""
        try:
            self.extended_db.add_undo_operation(
                operation_type=undo_record['type'],
                operation_data=undo_record['operation_data'],
                created_at=undo_record['timestamp']
            )
        except Exception as e:
            print(f"保存撤销记录失败: {e}")
    
    def _mark_undo_record_as_undone(self, undo_record: Dict[str, Any]):
        """标记撤销记录为已撤销"""
        try:
            # 这里可以实现数据库更新逻辑
            pass
        except Exception as e:
            print(f"标记撤销记录失败: {e}")


# 全局操作管理器实例
operation_manager = OperationManager()
