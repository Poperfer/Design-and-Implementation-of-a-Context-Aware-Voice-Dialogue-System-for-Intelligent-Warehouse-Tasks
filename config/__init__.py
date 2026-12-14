#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能语音仓库系统 - 配置管理模块

包含：
- 系统设置
- 角色权限管理
- 规则版本管理
"""

# 导出主要的配置类和函数
from .settings import Settings
from .role_manager import (
    RoleManager,
    require_role,
    require_permission,
    role_manager as _role_manager,
    ROLE_WAREHOUSE_OPERATOR,
    ROLE_ADMIN
)
from .system_settings_manager import SystemSettingsManager
from .rule_version_manager import RuleVersionManager
from .rule_manager import RuleManager, rule_manager as _rule_manager

# 创建全局实例
settings = Settings()
role_manager = _role_manager
system_settings_manager = SystemSettingsManager()
rule_version_manager = RuleVersionManager()
rule_manager = _rule_manager

# 创建便捷函数
def check_permission(user_info: dict, permission_code: str) -> bool:
    """
    检查用户权限的便捷函数

    Args:
        user_info: 用户信息字典
        permission_code: 权限代码

    Returns:
        是否有权限
    """
    return role_manager.check_permission(user_info, permission_code)

__all__ = [
    'Settings',
    'RoleManager',
    'require_role',
    'require_permission',
    'check_permission',
    'ROLE_WAREHOUSE_OPERATOR',
    'ROLE_ADMIN',
    'SystemSettingsManager',
    'RuleVersionManager',
    'settings',
    'role_manager',
    'system_settings_manager',
    'rule_version_manager',
]
