#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能语音仓库系统 - 核心模块包

系统架构：
1. 前端交互层 - 角色分离GUI（仓管端/管理员端）
2. 后端服务层 - Python Flask RESTful API
3. 自然语言处理层 - 规则引擎 + 领域词典的 NLU 模块
4. 对话管理层 - 基于状态机（DSM）的上下文管理
5. 数据层 - MySQL/SQLite 数据库（SQLAlchemy ORM）
6. 权限层 - 角色权限管理器（ROLE_WAREHOUSE_OPERATOR / ROLE_ADMIN）

版本: v2.0 (角色分离版本)
"""

__version__ = "2.0.0"
__author__ = "智能语音仓库系统团队"

# 模块导出（简化导入）
from . import backend_service
from . import config
from . import data_persistence
from . import dialog_management
from . import frontend
from . import natural_language_processing
from . import utils

# 常用类和函数快速访问
try:
    from .frontend.login_window import LoginWindow
    from .frontend.operator_main_window import OperatorMainWindow
    from .frontend.admin_main_window import AdminMainWindow
    from .config.role_manager import RoleManager, require_role, ROLE_WAREHOUSE_OPERATOR, ROLE_ADMIN
    from .config import check_permission  # 从config模块导入便捷函数
    from .data_persistence.extended_database_manager import ExtendedDatabaseManager
except ImportError:
    # 延迟导入，避免循环依赖
    pass
