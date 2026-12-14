#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能语音仓库系统 - 自然语言处理层模块
"""

try:
    from .nlu_module import NaturalLanguageUnderstanding
    __all__ = ['NaturalLanguageUnderstanding']
except ImportError:
    __all__ = []
