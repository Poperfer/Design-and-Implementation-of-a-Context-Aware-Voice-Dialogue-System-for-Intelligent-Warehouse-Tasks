#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
用户在线状态跟踪服务
实时跟踪用户的在线状态、活跃时间和当前活动
"""

from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
import threading
import json


class OnlineStatusService:
    """用户在线状态跟踪服务"""
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        
        # 在线用户状态字典 {user_id: OnlineUserStatus}
        self._online_users: Dict[int, Dict[str, Any]] = {}
        # 数据操作锁
        self._data_lock = threading.Lock()
        # 超时设置（秒）
        self._timeout_seconds = 300  # 5分钟无活动视为离线
        # 心跳超时（秒）- 设置为120秒，允许丢失1-2个心跳包（前端每30秒发送一次）
        self._heartbeat_timeout = 120  # 120秒无心跳视为离线
    
    def user_login(self, user_id: int, username: str, full_name: str, 
                   role: str, session_id: str = None, 
                   warehouse_id: int = None, warehouse_name: str = None,
                   ip_address: str = None) -> bool:
        """
        用户登录，记录在线状态
        
        Args:
            user_id: 用户ID
            username: 用户名
            full_name: 用户姓名
            role: 用户角色
            session_id: 会话ID
            warehouse_id: 所属仓库ID
            warehouse_name: 仓库名称
            ip_address: IP地址
            
        Returns:
            是否成功
        """
        with self._data_lock:
            now = datetime.now()
            self._online_users[user_id] = {
                'user_id': user_id,
                'username': username,
                'full_name': full_name or username,
                'role': role,
                'session_id': session_id,
                'warehouse_id': warehouse_id,
                'warehouse_name': warehouse_name,
                'ip_address': ip_address,
                'login_time': now,
                'last_active_time': now,
                'last_heartbeat': now,
                'current_intent': None,
                'current_state': 'IDLE',
                'current_activity': '已登录',
                'dialog_turn_count': 0,
                'operations_count': 0,
                'last_operation': None
            }
            return True
    
    def user_logout(self, user_id: int) -> bool:
        """
        用户登出，移除在线状态
        
        Args:
            user_id: 用户ID
            
        Returns:
            是否成功
        """
        with self._data_lock:
            if user_id in self._online_users:
                del self._online_users[user_id]
                return True
            return False
    
    def heartbeat(self, user_id: int, activity: str = None) -> bool:
        """
        用户心跳，更新活跃时间
        
        Args:
            user_id: 用户ID
            activity: 当前活动描述
            
        Returns:
            是否成功
        """
        with self._data_lock:
            if user_id in self._online_users:
                now = datetime.now()
                self._online_users[user_id]['last_heartbeat'] = now
                self._online_users[user_id]['last_active_time'] = now
                if activity:
                    self._online_users[user_id]['current_activity'] = activity
                return True
            return False
    
    def update_user_context(self, user_id: int, intent: str = None, 
                           state: str = None, activity: str = None,
                           dialog_turn: int = None) -> bool:
        """
        更新用户上下文状态
        
        Args:
            user_id: 用户ID
            intent: 当前意图
            state: 对话状态
            activity: 当前活动
            dialog_turn: 对话轮次
            
        Returns:
            是否成功
        """
        with self._data_lock:
            if user_id in self._online_users:
                user = self._online_users[user_id]
                now = datetime.now()
                user['last_active_time'] = now
                user['last_heartbeat'] = now
                
                if intent is not None:
                    user['current_intent'] = intent
                if state is not None:
                    user['current_state'] = state
                if activity is not None:
                    user['current_activity'] = activity
                if dialog_turn is not None:
                    user['dialog_turn_count'] = dialog_turn
                    
                return True
            return False
    
    def record_operation(self, user_id: int, operation_type: str, 
                        operation_detail: str = None, success: bool = True) -> bool:
        """
        记录用户操作
        
        Args:
            user_id: 用户ID
            operation_type: 操作类型
            operation_detail: 操作详情
            success: 是否成功
            
        Returns:
            是否成功
        """
        with self._data_lock:
            if user_id in self._online_users:
                user = self._online_users[user_id]
                user['operations_count'] = user.get('operations_count', 0) + 1
                user['last_operation'] = {
                    'type': operation_type,
                    'detail': operation_detail,
                    'success': success,
                    'time': datetime.now().isoformat()
                }
                user['last_active_time'] = datetime.now()
                return True
            return False
    
    def is_online(self, user_id: int) -> bool:
        """
        检查用户是否在线
        
        Args:
            user_id: 用户ID
            
        Returns:
            是否在线
        """
        with self._data_lock:
            if user_id not in self._online_users:
                return False
            
            user = self._online_users[user_id]
            now = datetime.now()
            
            # 检查心跳超时
            last_heartbeat = user.get('last_heartbeat', user.get('login_time'))
            if last_heartbeat:
                elapsed = (now - last_heartbeat).total_seconds()
                if elapsed > self._heartbeat_timeout:
                    # 心跳超时，移除用户
                    del self._online_users[user_id]
                    return False
            
            return True
    
    def get_online_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        """
        获取单个在线用户信息
        
        Args:
            user_id: 用户ID
            
        Returns:
            用户信息字典或None
        """
        with self._data_lock:
            if user_id in self._online_users:
                return self._online_users[user_id].copy()
            return None
    
    def get_all_online_users(self) -> List[Dict[str, Any]]:
        """
        获取所有在线用户列表
        
        Returns:
            在线用户列表
        """
        with self._data_lock:
            self._cleanup_timeout_users()
            return [user.copy() for user in self._online_users.values()]
    
    def get_online_users_by_role(self, role: str) -> List[Dict[str, Any]]:
        """
        按角色获取在线用户
        
        Args:
            role: 角色名称
            
        Returns:
            在线用户列表
        """
        with self._data_lock:
            self._cleanup_timeout_users()
            return [user.copy() for user in self._online_users.values() 
                   if user.get('role') == role]
    
    def get_online_operators(self) -> List[Dict[str, Any]]:
        """
        获取在线的仓管员列表
        
        Returns:
            在线仓管员列表
        """
        with self._data_lock:
            self._cleanup_timeout_users()
            operators = []
            for user in self._online_users.values():
                role = user.get('role', '')
                if role in ('ROLE_OPERATOR', 'ROLE_WAREHOUSE_OPERATOR', 'operator', 'warehouse_operator'):
                    operators.append(user.copy())
            return operators
    
    def get_online_admins(self) -> List[Dict[str, Any]]:
        """
        获取在线的管理员列表
        
        Returns:
            在线管理员列表
        """
        with self._data_lock:
            self._cleanup_timeout_users()
            admins = []
            for user in self._online_users.values():
                role = user.get('role', '')
                if role in ('ROLE_ADMIN', 'admin'):
                    admins.append(user.copy())
            return admins
    
    def get_online_count(self) -> int:
        """
        获取在线用户数量
        
        Returns:
            在线用户数量
        """
        with self._data_lock:
            self._cleanup_timeout_users()
            return len(self._online_users)
    
    def get_online_status_summary(self) -> Dict[str, Any]:
        """
        获取在线状态汇总
        
        Returns:
            汇总信息
        """
        with self._data_lock:
            self._cleanup_timeout_users()
            
            total = len(self._online_users)
            operators = 0
            admins = 0
            others = 0
            
            for user in self._online_users.values():
                role = user.get('role', '')
                if role in ('ROLE_ADMIN', 'admin'):
                    admins += 1
                elif role in ('ROLE_OPERATOR', 'ROLE_WAREHOUSE_OPERATOR', 'operator', 'warehouse_operator'):
                    operators += 1
                else:
                    others += 1
            
            return {
                'total': total,
                'operators': operators,
                'admins': admins,
                'others': others,
                'users': [self._format_user_for_display(u) for u in self._online_users.values()]
            }
    
    def _cleanup_timeout_users(self):
        """清理超时的用户（内部方法，需要在外部锁内调用）"""
        now = datetime.now()
        timeout_users = []
        
        for user_id, user in self._online_users.items():
            last_active = user.get('last_active_time', user.get('login_time'))
            if last_active:
                elapsed = (now - last_active).total_seconds()
                if elapsed > self._timeout_seconds:
                    timeout_users.append(user_id)
        
        for user_id in timeout_users:
            del self._online_users[user_id]
    
    def _format_user_for_display(self, user: Dict[str, Any]) -> Dict[str, Any]:
        """
        格式化用户信息用于显示
        
        Args:
            user: 用户信息
            
        Returns:
            格式化后的用户信息
        """
        now = datetime.now()
        login_time = user.get('login_time')
        online_duration = 0
        if login_time:
            online_duration = int((now - login_time).total_seconds())
        
        last_active = user.get('last_active_time')
        idle_time = 0
        if last_active:
            idle_time = int((now - last_active).total_seconds())
        
        # 角色显示名称
        role = user.get('role', '')
        role_display = '未知'
        if role in ('ROLE_ADMIN', 'admin'):
            role_display = '管理员'
        elif role in ('ROLE_OPERATOR', 'ROLE_WAREHOUSE_OPERATOR', 'operator', 'warehouse_operator'):
            role_display = '仓管员'
        
        return {
            'user_id': user.get('user_id'),
            'username': user.get('username'),
            'full_name': user.get('full_name'),
            'role': role,
            'role_display': role_display,
            'warehouse_id': user.get('warehouse_id'),
            'warehouse_name': user.get('warehouse_name'),
            'current_intent': user.get('current_intent'),
            'current_state': user.get('current_state'),
            'current_activity': user.get('current_activity'),
            'online_duration': online_duration,
            'online_duration_display': self._format_duration(online_duration),
            'idle_time': idle_time,
            'idle_time_display': self._format_duration(idle_time),
            'dialog_turn_count': user.get('dialog_turn_count', 0),
            'operations_count': user.get('operations_count', 0),
            'login_time': login_time.isoformat() if login_time else None,
            'last_active_time': last_active.isoformat() if last_active else None
        }
    
    def _format_duration(self, seconds: int) -> str:
        """
        格式化时长显示
        
        Args:
            seconds: 秒数
            
        Returns:
            格式化的时长字符串
        """
        if seconds < 60:
            return f"{seconds}秒"
        elif seconds < 3600:
            minutes = seconds // 60
            return f"{minutes}分钟"
        else:
            hours = seconds // 3600
            minutes = (seconds % 3600) // 60
            return f"{hours}小时{minutes}分钟"
    
    def get_user_activity_history(self, user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
        """
        获取用户活动历史（简化版本，实际可以结合操作日志）
        
        Args:
            user_id: 用户ID
            limit: 最大记录数
            
        Returns:
            活动历史列表
        """
        # 这里可以结合数据库中的操作日志
        # 目前返回基本信息
        with self._data_lock:
            if user_id in self._online_users:
                user = self._online_users[user_id]
                last_op = user.get('last_operation')
                if last_op:
                    return [last_op]
            return []


# 全局单例实例
online_status_service = OnlineStatusService()
