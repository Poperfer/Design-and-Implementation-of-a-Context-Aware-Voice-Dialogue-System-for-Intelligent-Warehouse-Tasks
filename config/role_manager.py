#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
角色权限管理器
管理用户角色和权限验证
"""

from functools import wraps
from flask import request, jsonify, g
from typing import Dict, List, Optional, Callable
from data_persistence.database_manager import DatabaseManager
from data_persistence.extended_database_manager import ExtendedDatabaseManager

# 角色定义
ROLE_WAREHOUSE_OPERATOR = 'ROLE_WAREHOUSE_OPERATOR'  # 仓管用户
ROLE_ADMIN = 'ROLE_ADMIN'  # 后台管理员

# 权限模板
PERMISSIONS_TEMPLATE = {
    ROLE_WAREHOUSE_OPERATOR: {
        'voice_operation': True,      # 语音操作
        'outbound': True,             # 出库
        'inbound': True,              # 入库
        'inventory_query': True,      # 库存查询
        'personal_center': True,      # 个人中心
        'operation_undo': True,       # 操作撤销
        'view_own_logs': True,        # 查看自己的日志
        'dashboard_view': True,       # 查看数据看板
    },
    ROLE_ADMIN: {
        'voice_operation': True,
        'outbound': True,
        'inbound': True,
        'inventory_query': True,
        'personal_center': True,
        'operation_undo': True,
        'view_own_logs': True,
        'view_all_logs': True,        # 查看所有日志
        'dashboard_view': True,
        'user_management': True,      # 用户管理
        'rule_management': True,      # 规则管理
        'system_settings': True,      # 系统设置
        'data_export': True,          # 数据导出
    }
}


class RoleManager:
    """角色权限管理器"""
    
    def __init__(self):
        self._db_manager = None
        self._extended_db = None
        self.permissions_cache = {}  # 用户权限缓存
    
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
    
    def get_user_role(self, username: str) -> Optional[str]:
        """
        获取用户角色
        
        Args:
            username: 用户名
            
        Returns:
            角色名称或None
        """
        user = self.db_manager.get_user_by_username(username)
        if user:
            return user.get('role')
        return None
    
    def get_user_permissions(self, role: str) -> Dict[str, bool]:
        """
        获取角色权限
        
        Args:
            role: 角色名称
            
        Returns:
            权限字典
        """
        return PERMISSIONS_TEMPLATE.get(role, {})
    
    def check_permission(self, role: str, permission: str) -> bool:
        """
        检查角色是否有特定权限
        
        Args:
            role: 角色名称
            permission: 权限名称
            
        Returns:
            是否有权限
        """
        permissions = self.get_user_permissions(role)
        return permissions.get(permission, False)
    
    def has_permission(self, username: str, permission: str) -> bool:
        """
        检查用户是否有特定权限
        
        Args:
            username: 用户名
            permission: 权限名称
            
        Returns:
            是否有权限
        """
        role = self.get_user_role(username)
        if not role:
            return False
        return self.check_permission(role, permission)


# 全局角色管理器实例
role_manager = RoleManager()


def require_role(*allowed_roles):
    """
    装饰器：要求特定角色才能访问
    
    Args:
        *allowed_roles: 允许的角色列表
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # 从session或请求头获取用户信息
            from flask import session
            user_info = session.get('user_info')
            
            if not user_info:
                return jsonify({
                    'success': False,
                    'message': '未登录或登录已过期'
                }), 401
            
            user_role = user_info.get('role')
            
            # 检查角色是否在允许列表中
            if user_role not in allowed_roles:
                return jsonify({
                    'success': False,
                    'message': '权限不足'
                }), 403
            
            # 将用户信息存储到g对象，方便后续使用
            g.user_info = user_info
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def check_permission(permission: str):
    """
    检查当前用户是否有特定权限
    
    Args:
        permission: 权限名称
        
    Returns:
        是否有权限
    """
    from flask import session
    user_info = session.get('user_info')
    
    if not user_info:
        return False
    
    role = user_info.get('role')
    return role_manager.check_permission(role, permission)


def require_permission(*permissions):
    """
    装饰器：要求特定权限才能访问
    
    Args:
        *permissions: 所需权限列表
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            from flask import session, jsonify
            user_info = session.get('user_info')
            
            if not user_info:
                return jsonify({
                    'success': False,
                    'message': '未登录或登录已过期'
                }), 401
            
            role = user_info.get('role')
            
            # 检查所有要求的权限
            for permission in permissions:
                if not role_manager.check_permission(role, permission):
                    return jsonify({
                        'success': False,
                        'message': f'权限不足：缺少 {permission} 权限'
                    }), 403
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator
