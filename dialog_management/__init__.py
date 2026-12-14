#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能语音仓库系统 - 对话管理层模块
"""

from .dialogue_state_machine import DialogueStateMachine
from .confirmation_manager import ConfirmationManager
from .operation_manager import OperationManager
from .rule_manager import RuleManager
from .state_monitor import DialogueStateMonitor as StateMonitor

# 创建全局实例
dialogue_state_machine = DialogueStateMachine()
confirmation_manager = ConfirmationManager()
operation_manager = OperationManager()
rule_manager = RuleManager()
state_monitor = StateMonitor()

__all__ = [
    'DialogueStateMachine',
    'ConfirmationManager',
    'OperationManager',
    'RuleManager',
    'DialogueStateMonitor',
    'StateMonitor',
    'dialogue_state_machine',
    'confirmation_manager',
    'operation_manager',
    'rule_manager',
    'state_monitor',
]
