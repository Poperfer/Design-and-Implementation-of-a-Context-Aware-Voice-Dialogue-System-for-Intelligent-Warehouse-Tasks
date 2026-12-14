#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能语音仓库系统 - 后端服务层模块
"""

try:
    from .flask_app import app
    __all__ = ['app']
except ImportError:
    __all__ = []
