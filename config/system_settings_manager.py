#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
系统设置管理器
管理语音识别引擎、响应时间等系统配置
"""

from data_persistence.extended_database_manager import ExtendedDatabaseManager
from typing import Dict, Any, Optional, List
from datetime import datetime
import json


class SystemSettingsManager:
    """系统设置管理器"""
    
    def __init__(self):
        self._db_manager = None
        self._cache = {}  # 设置缓存
        self._defaults_loaded = False
    
    @property
    def db_manager(self):
        """延迟初始化数据库管理器"""
        if self._db_manager is None:
            self._db_manager = ExtendedDatabaseManager()
            if not self._defaults_loaded:
                self._load_default_settings()
                self._defaults_loaded = True
        return self._db_manager
    
    def _load_default_settings(self):
        """加载默认设置"""
        default_settings = {
            # 语音识别设置
            'speech_recognition_engine': {
                'value': 'baidu',
                'type': 'string',
                'category': 'speech',
                'description': '语音识别引擎: baidu, xunfei, tencent, azure'
            },
            'speech_api_key': {
                'value': '',
                'type': 'string',
                'category': 'speech',
                'description': '语音识别API密钥'
            },
            'speech_api_secret': {
                'value': '',
                'type': 'string',
                'category': 'speech',
                'description': '语音识别API密钥'
            },
            'speech_sample_rate': {
                'value': '16000',
                'type': 'int',
                'category': 'speech',
                'description': '语音识别采样率(Hz)'
            },
            
            # 语音合成设置
            'tts_engine': {
                'value': 'baidu',
                'type': 'string',
                'category': 'speech',
                'description': '语音合成引擎: baidu, xunfei, tencent, azure'
            },
            'tts_api_key': {
                'value': '',
                'type': 'string',
                'category': 'speech',
                'description': '语音合成API密钥'
            },
            'tts_api_secret': {
                'value': '',
                'type': 'string',
                'category': 'speech',
                'description': '语音合成API密钥'
            },
            'tts_volume': {
                'value': '80',
                'type': 'int',
                'category': 'speech',
                'description': '语音合成音量(0-100)'
            },
            'tts_speed': {
                'value': '5',
                'type': 'int',
                'category': 'speech',
                'description': '语音合成语速(0-9)'
            },
            
            # 响应时间设置
            'response_timeout_ms': {
                'value': '5000',
                'type': 'int',
                'category': 'performance',
                'description': '响应超时时间（毫秒）'
            },
            'nlu_timeout_ms': {
                'value': '2000',
                'type': 'int',
                'category': 'performance',
                'description': 'NLU处理超时时间（毫秒）'
            },
            'asr_timeout_ms': {
                'value': '5000',
                'type': 'int',
                'category': 'performance',
                'description': '语音识别超时时间（毫秒）'
            },
            
            # 对话设置
            'max_dialog_turns': {
                'value': '20',
                'type': 'int',
                'category': 'dialogue',
                'description': '最大对话轮次'
            },
            'dialog_timeout_seconds': {
                'value': '1800',
                'type': 'int',
                'category': 'dialogue',
                'description': '对话超时时间（秒）'
            },
            'enable_context_awareness': {
                'value': 'true',
                'type': 'bool',
                'category': 'dialogue',
                'description': '是否启用上下文感知'
            },
            
            # UI设置
            'ui_theme': {
                'value': 'default',
                'type': 'string',
                'category': 'ui',
                'description': 'UI主题: default, dark, light'
            },
            'auto_refresh_interval': {
                'value': '1000',
                'type': 'int',
                'category': 'ui',
                'description': '自动刷新间隔（毫秒）'
            },
            'show_system_logs': {
                'value': 'true',
                'type': 'bool',
                'category': 'ui',
                'description': '是否显示系统日志'
            },
            
            # 安全设置
            'password_min_length': {
                'value': '6',
                'type': 'int',
                'category': 'security',
                'description': '密码最小长度'
            },
            'require_password_change_days': {
                'value': '90',
                'type': 'int',
                'category': 'security',
                'description': '密码过期天数（0表示永不过期）'
            },
            'max_login_attempts': {
                'value': '5',
                'type': 'int',
                'category': 'security',
                'description': '最大登录尝试次数'
            },
            
            # 数据库设置
            'db_connection_timeout': {
                'value': '30',
                'type': 'int',
                'category': 'database',
                'description': '数据库连接超时（秒）'
            },
            'db_max_connections': {
                'value': '100',
                'type': 'int',
                'category': 'database',
                'description': '数据库最大连接数'
            },
            
            # Redis设置
            'redis_host': {
                'value': 'localhost',
                'type': 'string',
                'category': 'cache',
                'description': 'Redis服务器地址'
            },
            'redis_port': {
                'value': '6379',
                'type': 'int',
                'category': 'cache',
                'description': 'Redis端口'
            },
            'redis_db': {
                'value': '0',
                'type': 'int',
                'category': 'cache',
                'description': 'Redis数据库'
            },
            'redis_password': {
                'value': '',
                'type': 'string',
                'category': 'cache',
                'description': 'Redis密码'
            }
        }
        
        # 保存默认设置（如果不存在）
        for key, config in default_settings.items():
            if not self.get_setting(key):
                self.set_setting(
                    key=key,
                    value=config['value'],
                    setting_type=config['type'],
                    category=config['category'],
                    description=config['description']
                )
    
    def get_setting(self, key: str, default_value: Any = None) -> Optional[Any]:
        """
        获取系统设置
        
        Args:
            key: 设置键名
            default_value: 默认值
            
        Returns:
            设置值或None
        """
        # 先检查缓存
        if key in self._cache:
            return self._cache[key]
        
        try:
            setting = self.db_manager.get_system_setting(key)
            if setting:
                # 根据类型转换值
                value = self._convert_value(setting.setting_value, setting.setting_type)
                self._cache[key] = value
                return value
            
            return default_value
        
        except Exception as e:
            print(f"获取设置失败: {e}")
            return default_value
    
    def set_setting(self, key: str, value: Any, 
                   setting_type: str = 'string',
                   category: str = 'general',
                   description: str = None) -> bool:
        """
        设置系统配置
        
        Args:
            key: 设置键名
            value: 设置值
            setting_type: 值类型（string, int, float, bool, json）
            category: 分类
            description: 描述
            
        Returns:
            是否成功
        """
        try:
            # 转换为字符串存储
            if setting_type == 'json':
                str_value = json.dumps(value, ensure_ascii=False)
            elif setting_type == 'bool':
                str_value = 'true' if value else 'false'
            else:
                str_value = str(value)
            
            # 保存到数据库
            setting = self.db_manager.set_system_setting(
                key=key,
                value=str_value,
                setting_type=setting_type,
                category=category,
                description=description
            )
            
            if setting:
                # 更新缓存
                self._cache[key] = value
                return True
            
            return False
        
        except Exception as e:
            print(f"设置失败: {e}")
            return False
    
    def get_settings_by_category(self, category: str) -> Dict[str, Any]:
        """
        按分类获取设置
        
        Args:
            category: 分类名称
            
        Returns:
            设置字典
        """
        try:
            settings = self.db_manager.get_system_settings_by_category(category)
            result = {}
            
            for setting in settings:
                value = self._convert_value(setting.setting_value, setting.setting_type)
                result[setting.setting_key] = {
                    'value': value,
                    'type': setting.setting_type,
                    'description': setting.description,
                    'category': setting.category
                }
                # 更新缓存
                self._cache[setting.setting_key] = value
            
            return result
        
        except Exception as e:
            print(f"获取分类设置失败: {e}")
            return {}
    
    def get_speech_settings(self) -> Dict[str, Any]:
        """获取语音识别相关设置"""
        return self.get_settings_by_category('speech')
    
    def get_performance_settings(self) -> Dict[str, Any]:
        """获取性能相关设置"""
        return self.get_settings_by_category('performance')
    
    def get_dialogue_settings(self) -> Dict[str, Any]:
        """获取对话相关设置"""
        return self.get_settings_by_category('dialogue')
    
    def get_ui_settings(self) -> Dict[str, Any]:
        """获取UI相关设置"""
        return self.get_settings_by_category('ui')
    
    def get_security_settings(self) -> Dict[str, Any]:
        """获取安全相关设置"""
        return self.get_settings_by_category('security')
    
    def get_database_settings(self) -> Dict[str, Any]:
        """获取数据库相关设置"""
        return self.get_settings_by_category('database')
    
    def get_cache_settings(self) -> Dict[str, Any]:
        """获取缓存相关设置"""
        return self.get_settings_by_category('cache')
    
    def _convert_value(self, value_str: str, value_type: str) -> Any:
        """
        将字符串转换为对应类型的值
        
        Args:
            value_str: 字符串值
            value_type: 类型名称
            
        Returns:
            转换后的值
        """
        try:
            if value_type == 'int':
                return int(value_str)
            elif value_type == 'float':
                return float(value_str)
            elif value_type == 'bool':
                return value_str.lower() in ('true', '1', 'yes', 'on')
            elif value_type == 'json':
                return json.loads(value_str)
            else:
                return value_str
        
        except Exception as e:
            print(f"值转换失败: {e}")
            return value_str
    
    def clear_cache(self):
        """清空设置缓存"""
        self._cache.clear()
    
    def get_setting_info(self, key: str) -> Optional[Dict[str, Any]]:
        """
        获取设置的详细信息
        
        Args:
            key: 设置键名
            
        Returns:
            设置信息字典或None
        """
        try:
            setting = self.db_manager.get_system_setting(key)
            if setting:
                return {
                    'key': setting.setting_key,
                    'value': self._convert_value(setting.setting_value, setting.setting_type),
                    'type': setting.setting_type,
                    'description': setting.description,
                    'category': setting.category,
                    'is_system': setting.is_system,
                    'created_at': setting.created_at.isoformat() if setting.created_at else None,
                    'updated_at': setting.updated_at.isoformat() if setting.updated_at else None
                }
            return None
        
        except Exception as e:
            print(f"获取设置信息失败: {e}")
            return None
    
    def reset_to_default(self, key: str) -> bool:
        """
        重置设置为默认值
        
        Args:
            key: 设置键名
            
        Returns:
            是否成功
        """
        default_settings = {
            'speech_recognition_engine': 'baidu',
            'speech_sample_rate': '16000',
            'tts_engine': 'baidu',
            'tts_volume': '80',
            'tts_speed': '5',
            'response_timeout_ms': '5000',
            'nlu_timeout_ms': '2000',
            'asr_timeout_ms': '5000',
            'max_dialog_turns': '20',
            'dialog_timeout_seconds': '1800',
            'enable_context_awareness': 'true',
            'ui_theme': 'default',
            'auto_refresh_interval': '1000',
            'show_system_logs': 'true',
            'password_min_length': '6',
            'require_password_change_days': '90',
            'max_login_attempts': '5',
            'db_connection_timeout': '30',
            'db_max_connections': '100',
            'redis_host': 'localhost',
            'redis_port': '6379',
            'redis_db': '0',
            'redis_password': ''
        }
        
        if key in default_settings:
            setting_info = self.get_setting_info(key)
            if setting_info:
                return self.set_setting(
                    key=key,
                    value=default_settings[key],
                    setting_type=setting_info['type'],
                    category=setting_info['category'],
                    description=setting_info['description']
                )
        
        return False


# 系统设置管理器单例
settings_manager = SystemSettingsManager()
