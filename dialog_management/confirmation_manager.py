#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
操作确认管理器
负责关键操作的二次确认，防止误操作
"""

from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Callable
import threading
import uuid
from data_persistence.database_manager import DatabaseManager


class ConfirmationManager:
    """操作确认管理器"""
    
    def __init__(self):
        self._db_manager = None
        self.pending_confirmations = {}  # session_id -> confirmation_data
        self.lock = threading.Lock()
    
    @property
    def db_manager(self):
        """延迟初始化数据库管理器"""
        if self._db_manager is None:
            self._db_manager = DatabaseManager()
        return self._db_manager
        
    def require_confirmation(self, operation_type: str, operation_data: Dict[str, Any], 
                           session_id: str, user_id: int) -> Dict[str, Any]:
        """
        请求二次确认
        
        Args:
            operation_type: 操作类型（出库、删除等）
            operation_data: 操作数据
            session_id: 会话ID
            user_id: 用户ID
            
        Returns:
            确认请求结果
        """
        confirmation_id = str(uuid.uuid4())
        
        confirmation_data = {
            'id': confirmation_id,
            'type': operation_type,
            'data': operation_data,
            'user_id': user_id,
            'session_id': session_id,
            'created_at': datetime.now(),
            'expires_at': datetime.now() + timedelta(minutes=5),  # 5分钟过期
            'status': 'pending'  # pending, confirmed, cancelled, expired
        }
        
        with self.lock:
            # 清理过期确认
            self._clean_expired_confirmations()
            self.pending_confirmations[confirmation_id] = confirmation_data
        
        # 根据操作类型生成确认提示
        prompt = self._generate_confirmation_prompt(operation_type, operation_data)
        
        return {
            'success': True,
            'requires_confirmation': True,
            'confirmation_id': confirmation_id,
            'prompt': prompt,
            'operation_type': operation_type,
            'operation_data': operation_data
        }
    
    def confirm_operation(self, confirmation_id: str, user_id: int, 
                         confirmed: bool = True) -> Dict[str, Any]:
        """
        确认或取消操作
        
        Args:
            confirmation_id: 确认ID
            user_id: 用户ID
            confirmed: 是否确认
            
        Returns:
            确认结果
        """
        with self.lock:
            if confirmation_id not in self.pending_confirmations:
                return {
                    'success': False,
                    'message': '确认请求不存在或已过期'
                }
            
            confirmation = self.pending_confirmations[confirmation_id]
            
            # 检查用户权限
            if confirmation['user_id'] != user_id:
                return {
                    'success': False,
                    'message': '无权操作此确认请求'
                }
            
            # 检查是否过期
            if datetime.now() > confirmation['expires_at']:
                confirmation['status'] = 'expired'
                del self.pending_confirmations[confirmation_id]
                return {
                    'success': False,
                    'message': '确认请求已过期'
                }
            
            if confirmed:
                confirmation['status'] = 'confirmed'
                result = {
                    'success': True,
                    'confirmed': True,
                    'operation_type': confirmation['type'],
                    'operation_data': confirmation['data']
                }
            else:
                confirmation['status'] = 'cancelled'
                result = {
                    'success': True,
                    'confirmed': False,
                    'message': '操作已取消'
                }
            
            # 从待确认列表中移除
            del self.pending_confirmations[confirmation_id]
            
            return result
    
    def _generate_confirmation_prompt(self, operation_type: str, 
                                     operation_data: Dict[str, Any]) -> str:
        """生成确认提示文本"""
        prompts = {
            'outbound': lambda d: f"确认出库 {d.get('product', '未知商品')} {d.get('quantity', 0)} {d.get('unit', '件')}？",
            'delete': lambda d: f"确认删除商品 {d.get('product', '未知商品')}？此操作不可撤销！",
            'update': lambda d: f"确认更新 {d.get('product', '未知商品')} 的信息？",
            'move': lambda d: f"确认将 {d.get('product', '未知商品')} 从 {d.get('from_location', '原位置')} 移动到 {d.get('to_location', '新位置')}？",
            'batch_outbound': lambda d: f"确认批量出库 {len(d.get('items', []))} 个商品？",
            'default': lambda d: f"确认执行 {operation_type} 操作？"
        }
        
        prompt_func = prompts.get(operation_type, prompts['default'])
        return prompt_func(operation_data)
    
    def _clean_expired_confirmations(self):
        """清理过期的确认请求"""
        now = datetime.now()
        expired_ids = [
            cid for cid, data in self.pending_confirmations.items()
            if now > data['expires_at']
        ]
        for cid in expired_ids:
            self.pending_confirmations[cid]['status'] = 'expired'
            del self.pending_confirmations[cid]
    
    def get_pending_confirmation(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        获取会话的待确认操作
        
        Args:
            session_id: 会话ID
            
        Returns:
            待确认操作或None
        """
        with self.lock:
            self._clean_expired_confirmations()
            for cid, data in self.pending_confirmations.items():
                if data['session_id'] == session_id and data['status'] == 'pending':
                    return data
            return None


# 全局确认管理器实例
confirmation_manager = ConfirmationManager()
