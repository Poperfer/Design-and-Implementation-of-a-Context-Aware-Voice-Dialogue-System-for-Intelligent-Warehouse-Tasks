#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能语音仓库系统 - 前端交互层模块

包含：
- 登录窗口
- 仓管端主窗口
- 管理员端主窗口
- 各功能面板
"""

# 导出主要的窗口类
from .login_window import LoginWindow
from .operator_main_window import OperatorMainWindow
from .admin_main_window import AdminMainWindow

# 导出功能面板
try:
    from .user_management_panel import UserManagementPanel
    from .log_management_panel import LogManagementPanel
    from .rule_management_panel import RuleManagementPanel
    from .rule_version_panel import RuleVersionPanel
    from .dictionary_management_panel import DictionaryManagementPanel
    from .system_settings_panel import SystemSettingsPanel
    from .quick_template_panel import QuickTemplatePanel
    from .state_monitor_panel import StateMonitorPanel
    from .undo_panel import UndoPanel
    from .rule_test_panel import RuleTestPanel
    from .dialogue_analytics_panel import DialogueAnalyticsPanel
except ImportError:
    # 如果某些面板不存在，不影响主要功能
    pass

__all__ = [
    'LoginWindow',
    'OperatorMainWindow',
    'AdminMainWindow',
]
