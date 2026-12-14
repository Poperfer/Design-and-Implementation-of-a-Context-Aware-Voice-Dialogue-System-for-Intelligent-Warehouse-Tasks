#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
系统设置管理面板
管理语音识别引擎、响应时间等系统配置
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import json
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from ..config.system_settings_manager import settings_manager
class SystemSettingsPanel:
    """系统设置管理面板"""
    
    def __init__(self, parent):
        self.parent = parent
        self.setup_ui()
        self.load_settings()
    
    def setup_ui(self):
        """设置UI界面"""
        # 创建Notebook分页
        self.notebook = ttk.Notebook(self.parent)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 语音识别设置页
        self.speech_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.speech_frame, text="语音识别与合成")
        self.setup_speech_settings(self.speech_frame)
        
        # 性能设置页
        self.performance_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.performance_frame, text="性能设置")
        self.setup_performance_settings(self.performance_frame)
        
        # 对话设置页
        self.dialogue_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.dialogue_frame, text="对话设置")
        self.setup_dialogue_settings(self.dialogue_frame)
        
        # UI设置页
        self.ui_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.ui_frame, text="界面设置")
        self.setup_ui_settings(self.ui_frame)
        
        # 安全设置页
        self.security_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.security_frame, text="安全设置")
        self.setup_security_settings(self.security_frame)
        
        # 高级设置页
        self.advanced_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.advanced_frame, text="高级设置")
        self.setup_advanced_settings(self.advanced_frame)
        
        # 按钮框架
        btn_frame = ttk.Frame(self.parent)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(btn_frame, text="保存所有设置", command=self.save_all_settings).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="重置为默认", command=self.reset_to_defaults).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="加载设置", command=self.load_settings).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="导出配置", command=self.export_config).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="导入配置", command=self.import_config).pack(side=tk.LEFT, padx=5)
        
        self.status_label = ttk.Label(btn_frame, text="就绪")
        self.status_label.pack(side=tk.RIGHT, padx=5)
    
    def setup_speech_settings(self, parent):
        """设置语音识别与合成配置"""
        # 语音识别引擎
        frame = ttk.LabelFrame(parent, text="语音识别引擎", padding="10")
        frame.pack(fill=tk.X, padx=5, pady=5)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="引擎类型:", width=20).pack(side=tk.LEFT)
        self.speech_engine_var = tk.StringVar(value="baidu")
        engines = ["baidu", "xunfei", "tencent", "azure"]
        ttk.Combobox(row, textvariable=self.speech_engine_var, values=engines, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="API Key:", width=20).pack(side=tk.LEFT)
        self.speech_api_key_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.speech_api_key_var, width=40, show='*').pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="API Secret:", width=20).pack(side=tk.LEFT)
        self.speech_api_secret_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.speech_api_secret_var, width=40, show='*').pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="采样率(Hz):", width=20).pack(side=tk.LEFT)
        self.sample_rate_var = tk.StringVar(value="16000")
        sample_rates = ["8000", "16000", "44100"]
        ttk.Combobox(row, textvariable=self.sample_rate_var, values=sample_rates, width=15).pack(side=tk.LEFT)
        
        # 语音合成引擎
        frame = ttk.LabelFrame(parent, text="语音合成引擎", padding="10")
        frame.pack(fill=tk.X, padx=5, pady=5)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="引擎类型:", width=20).pack(side=tk.LEFT)
        self.tts_engine_var = tk.StringVar(value="baidu")
        engines = ["baidu", "xunfei", "tencent", "azure"]
        ttk.Combobox(row, textvariable=self.tts_engine_var, values=engines, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="API Key:", width=20).pack(side=tk.LEFT)
        self.tts_api_key_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.tts_api_key_var, width=40, show='*').pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="API Secret:", width=20).pack(side=tk.LEFT)
        self.tts_api_secret_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.tts_api_secret_var, width=40, show='*').pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="音量(0-100):", width=20).pack(side=tk.LEFT)
        self.tts_volume_var = tk.StringVar(value="80")
        volume_scale = ttk.Scale(row, from_=0, to=100, orient=tk.HORIZONTAL, 
                                 variable=self.tts_volume_var, command=self.update_volume_label)
        volume_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.volume_label = ttk.Label(row, text="80", width=5)
        self.volume_label.pack(side=tk.LEFT, padx=5)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="语速(0-9):", width=20).pack(side=tk.LEFT)
        self.tts_speed_var = tk.StringVar(value="5")
        speed_scale = ttk.Scale(row, from_=0, to=9, orient=tk.HORIZONTAL,
                                variable=self.tts_speed_var, command=self.update_speed_label)
        speed_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.speed_label = ttk.Label(row, text="5", width=5)
        self.speed_label.pack(side=tk.LEFT, padx=5)
    
    def update_volume_label(self, value):
        """更新音量标签"""
        self.volume_label.config(text=str(int(float(value))))
    
    def update_speed_label(self, value):
        """更新语速标签"""
        self.speed_label.config(text=str(int(float(value))))
    
    def setup_performance_settings(self, parent):
        """设置性能配置"""
        frame = ttk.LabelFrame(parent, text="超时设置", padding="10")
        frame.pack(fill=tk.X, padx=5, pady=5)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="响应超时(ms):", width=20).pack(side=tk.LEFT)
        self.response_timeout_var = tk.StringVar(value="5000")
        ttk.Entry(row, textvariable=self.response_timeout_var, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="NLU超时(ms):", width=20).pack(side=tk.LEFT)
        self.nlu_timeout_var = tk.StringVar(value="2000")
        ttk.Entry(row, textvariable=self.nlu_timeout_var, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="ASR超时(ms):", width=20).pack(side=tk.LEFT)
        self.asr_timeout_var = tk.StringVar(value="5000")
        ttk.Entry(row, textvariable=self.asr_timeout_var, width=15).pack(side=tk.LEFT)
        
        # 数据库设置
        db_frame = ttk.LabelFrame(parent, text="数据库设置", padding="10")
        db_frame.pack(fill=tk.X, padx=5, pady=5)
        
        row = ttk.Frame(db_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="连接超时(秒):", width=20).pack(side=tk.LEFT)
        self.db_timeout_var = tk.StringVar(value="30")
        ttk.Entry(row, textvariable=self.db_timeout_var, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(db_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="最大连接数:", width=20).pack(side=tk.LEFT)
        self.db_max_conn_var = tk.StringVar(value="100")
        ttk.Entry(row, textvariable=self.db_max_conn_var, width=15).pack(side=tk.LEFT)
    
    def setup_dialogue_settings(self, parent):
        """设置对话配置"""
        frame = ttk.LabelFrame(parent, text="对话参数", padding="10")
        frame.pack(fill=tk.X, padx=5, pady=5)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="最大对话轮次:", width=20).pack(side=tk.LEFT)
        self.max_turns_var = tk.StringVar(value="20")
        ttk.Entry(row, textvariable=self.max_turns_var, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="对话超时(秒):", width=20).pack(side=tk.LEFT)
        self.dialog_timeout_var = tk.StringVar(value="1800")
        ttk.Entry(row, textvariable=self.dialog_timeout_var, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        self.context_awareness_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, text="启用上下文感知", variable=self.context_awareness_var).pack(side=tk.LEFT)
    
    def setup_ui_settings(self, parent):
        """设置UI配置"""
        frame = ttk.LabelFrame(parent, text="界面设置", padding="10")
        frame.pack(fill=tk.X, padx=5, pady=5)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="UI主题:", width=20).pack(side=tk.LEFT)
        self.ui_theme_var = tk.StringVar(value="default")
        themes = ["default", "dark", "light"]
        ttk.Combobox(row, textvariable=self.ui_theme_var, values=themes, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="自动刷新间隔(ms):", width=20).pack(side=tk.LEFT)
        self.refresh_interval_var = tk.StringVar(value="1000")
        ttk.Entry(row, textvariable=self.refresh_interval_var, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        self.show_logs_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, text="显示系统日志", variable=self.show_logs_var).pack(side=tk.LEFT)
    
    def setup_security_settings(self, parent):
        """设置安全配置"""
        frame = ttk.LabelFrame(parent, text="安全设置", padding="10")
        frame.pack(fill=tk.X, padx=5, pady=5)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="密码最小长度:", width=20).pack(side=tk.LEFT)
        self.pwd_min_length_var = tk.StringVar(value="6")
        ttk.Entry(row, textvariable=self.pwd_min_length_var, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="密码过期天数:", width=20).pack(side=tk.LEFT)
        self.pwd_expire_days_var = tk.StringVar(value="90")
        ttk.Entry(row, textvariable=self.pwd_expire_days_var, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="最大登录尝试:", width=20).pack(side=tk.LEFT)
        self.max_login_attempts_var = tk.StringVar(value="5")
        ttk.Entry(row, textvariable=self.max_login_attempts_var, width=15).pack(side=tk.LEFT)
    
    def setup_advanced_settings(self, parent):
        """设置高级配置"""
        # Redis设置
        redis_frame = ttk.LabelFrame(parent, text="Redis设置", padding="10")
        redis_frame.pack(fill=tk.X, padx=5, pady=5)
        
        row = ttk.Frame(redis_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="主机:", width=15).pack(side=tk.LEFT)
        self.redis_host_var = tk.StringVar(value="localhost")
        ttk.Entry(row, textvariable=self.redis_host_var, width=30).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        row = ttk.Frame(redis_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="端口:", width=15).pack(side=tk.LEFT)
        self.redis_port_var = tk.StringVar(value="6379")
        ttk.Entry(row, textvariable=self.redis_port_var, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(redis_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="数据库:", width=15).pack(side=tk.LEFT)
        self.redis_db_var = tk.StringVar(value="0")
        ttk.Entry(row, textvariable=self.redis_db_var, width=15).pack(side=tk.LEFT)
        
        row = ttk.Frame(redis_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="密码:", width=15).pack(side=tk.LEFT)
        self.redis_pwd_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.redis_pwd_var, width=30, show='*').pack(side=tk.LEFT, fill=tk.X, expand=True)
    
    def load_settings(self):
        """加载所有设置"""
        try:
            # 语音识别设置
            self.speech_engine_var.set(settings_manager.get_setting('speech_recognition_engine', 'baidu'))
            self.speech_api_key_var.set(settings_manager.get_setting('speech_api_key', ''))
            self.speech_api_secret_var.set(settings_manager.get_setting('speech_api_secret', ''))
            self.sample_rate_var.set(str(settings_manager.get_setting('speech_sample_rate', 16000)))
            
            # 语音合成设置
            self.tts_engine_var.set(settings_manager.get_setting('tts_engine', 'baidu'))
            self.tts_api_key_var.set(settings_manager.get_setting('tts_api_key', ''))
            self.tts_api_secret_var.set(settings_manager.get_setting('tts_api_secret', ''))
            self.tts_volume_var.set(str(settings_manager.get_setting('tts_volume', 80)))
            self.volume_label.config(text=str(settings_manager.get_setting('tts_volume', 80)))
            self.tts_speed_var.set(str(settings_manager.get_setting('tts_speed', 5)))
            self.speed_label.config(text=str(settings_manager.get_setting('tts_speed', 5)))
            
            # 性能设置
            self.response_timeout_var.set(str(settings_manager.get_setting('response_timeout_ms', 5000)))
            self.nlu_timeout_var.set(str(settings_manager.get_setting('nlu_timeout_ms', 2000)))
            self.asr_timeout_var.set(str(settings_manager.get_setting('asr_timeout_ms', 5000)))
            self.db_timeout_var.set(str(settings_manager.get_setting('db_connection_timeout', 30)))
            self.db_max_conn_var.set(str(settings_manager.get_setting('db_max_connections', 100)))
            
            # 对话设置
            self.max_turns_var.set(str(settings_manager.get_setting('max_dialog_turns', 20)))
            self.dialog_timeout_var.set(str(settings_manager.get_setting('dialog_timeout_seconds', 1800)))
            self.context_awareness_var.set(bool(settings_manager.get_setting('enable_context_awareness', True)))
            
            # UI设置
            self.ui_theme_var.set(settings_manager.get_setting('ui_theme', 'default'))
            self.refresh_interval_var.set(str(settings_manager.get_setting('auto_refresh_interval', 1000)))
            self.show_logs_var.set(bool(settings_manager.get_setting('show_system_logs', True)))
            
            # 安全设置
            self.pwd_min_length_var.set(str(settings_manager.get_setting('password_min_length', 6)))
            self.pwd_expire_days_var.set(str(settings_manager.get_setting('require_password_change_days', 90)))
            self.max_login_attempts_var.set(str(settings_manager.get_setting('max_login_attempts', 5)))
            
            # Redis设置
            self.redis_host_var.set(settings_manager.get_setting('redis_host', 'localhost'))
            self.redis_port_var.set(str(settings_manager.get_setting('redis_port', 6379)))
            self.redis_db_var.set(str(settings_manager.get_setting('redis_db', 0)))
            self.redis_pwd_var.set(settings_manager.get_setting('redis_password', ''))
            
            self.status_label.config(text="设置已加载")
        
        except Exception as e:
            messagebox.showerror("错误", f"加载设置失败: {e}")
    
    def save_all_settings(self):
        """保存所有设置"""
        try:
            # 语音识别设置
            settings_manager.set_setting(
                key='speech_recognition_engine',
                value=self.speech_engine_var.get(),
                setting_type='string',
                category='speech',
                description='语音识别引擎: baidu, xunfei, tencent, azure'
            )
            
            settings_manager.set_setting(
                key='speech_api_key',
                value=self.speech_api_key_var.get(),
                setting_type='string',
                category='speech',
                description='语音识别API密钥'
            )
            
            settings_manager.set_setting(
                key='speech_api_secret',
                value=self.speech_api_secret_var.get(),
                setting_type='string',
                category='speech',
                description='语音识别API密钥'
            )
            
            settings_manager.set_setting(
                key='speech_sample_rate',
                value=self.sample_rate_var.get(),
                setting_type='int',
                category='speech',
                description='语音识别采样率(Hz)'
            )
            
            # 语音合成设置
            settings_manager.set_setting(
                key='tts_engine',
                value=self.tts_engine_var.get(),
                setting_type='string',
                category='speech',
                description='语音合成引擎: baidu, xunfei, tencent, azure'
            )
            
            settings_manager.set_setting(
                key='tts_api_key',
                value=self.tts_api_key_var.get(),
                setting_type='string',
                category='speech',
                description='语音合成API密钥'
            )
            
            settings_manager.set_setting(
                key='tts_api_secret',
                value=self.tts_api_secret_var.get(),
                setting_type='string',
                category='speech',
                description='语音合成API密钥'
            )
            
            settings_manager.set_setting(
                key='tts_volume',
                value=self.tts_volume_var.get(),
                setting_type='int',
                category='speech',
                description='语音合成音量(0-100)'
            )
            
            settings_manager.set_setting(
                key='tts_speed',
                value=self.tts_speed_var.get(),
                setting_type='int',
                category='speech',
                description='语音合成语速(0-9)'
            )
            
            # 性能设置
            settings_manager.set_setting(
                key='response_timeout_ms',
                value=self.response_timeout_var.get(),
                setting_type='int',
                category='performance',
                description='响应超时时间（毫秒）'
            )
            
            settings_manager.set_setting(
                key='nlu_timeout_ms',
                value=self.nlu_timeout_var.get(),
                setting_type='int',
                category='performance',
                description='NLU处理超时时间（毫秒）'
            )
            
            settings_manager.set_setting(
                key='asr_timeout_ms',
                value=self.asr_timeout_var.get(),
                setting_type='int',
                category='performance',
                description='语音识别超时时间（毫秒）'
            )
            
            settings_manager.set_setting(
                key='db_connection_timeout',
                value=self.db_timeout_var.get(),
                setting_type='int',
                category='database',
                description='数据库连接超时（秒）'
            )
            
            settings_manager.set_setting(
                key='db_max_connections',
                value=self.db_max_conn_var.get(),
                setting_type='int',
                category='database',
                description='数据库最大连接数'
            )
            
            # 对话设置
            settings_manager.set_setting(
                key='max_dialog_turns',
                value=self.max_turns_var.get(),
                setting_type='int',
                category='dialogue',
                description='最大对话轮次'
            )
            
            settings_manager.set_setting(
                key='dialog_timeout_seconds',
                value=self.dialog_timeout_var.get(),
                setting_type='int',
                category='dialogue',
                description='对话超时时间（秒）'
            )
            
            settings_manager.set_setting(
                key='enable_context_awareness',
                value=str(self.context_awareness_var.get()).lower(),
                setting_type='bool',
                category='dialogue',
                description='是否启用上下文感知'
            )
            
            # UI设置
            settings_manager.set_setting(
                key='ui_theme',
                value=self.ui_theme_var.get(),
                setting_type='string',
                category='ui',
                description='UI主题: default, dark, light'
            )
            
            settings_manager.set_setting(
                key='auto_refresh_interval',
                value=self.refresh_interval_var.get(),
                setting_type='int',
                category='ui',
                description='自动刷新间隔（毫秒）'
            )
            
            settings_manager.set_setting(
                key='show_system_logs',
                value=str(self.show_logs_var.get()).lower(),
                setting_type='bool',
                category='ui',
                description='是否显示系统日志'
            )
            
            # 安全设置
            settings_manager.set_setting(
                key='password_min_length',
                value=self.pwd_min_length_var.get(),
                setting_type='int',
                category='security',
                description='密码最小长度'
            )
            
            settings_manager.set_setting(
                key='require_password_change_days',
                value=self.pwd_expire_days_var.get(),
                setting_type='int',
                category='security',
                description='密码过期天数'
            )
            
            settings_manager.set_setting(
                key='max_login_attempts',
                value=self.max_login_attempts_var.get(),
                setting_type='int',
                category='security',
                description='最大登录尝试次数'
            )
            
            # Redis设置
            settings_manager.set_setting(
                key='redis_host',
                value=self.redis_host_var.get(),
                setting_type='string',
                category='cache',
                description='Redis服务器地址'
            )
            
            settings_manager.set_setting(
                key='redis_port',
                value=self.redis_port_var.get(),
                setting_type='int',
                category='cache',
                description='Redis端口'
            )
            
            settings_manager.set_setting(
                key='redis_db',
                value=self.redis_db_var.get(),
                setting_type='int',
                category='cache',
                description='Redis数据库'
            )
            
            settings_manager.set_setting(
                key='redis_password',
                value=self.redis_pwd_var.get(),
                setting_type='string',
                category='cache',
                description='Redis密码'
            )
            
            self.status_label.config(text="所有设置已保存")
            messagebox.showinfo("成功", "所有设置已保存")
        
        except Exception as e:
            messagebox.showerror("错误", f"保存设置失败: {e}")
    
    def reset_to_defaults(self):
        """重置为默认设置"""
        if not messagebox.askyesno("确认", "确定要将所有设置重置为默认值吗？"):
            return
        
        try:
            # 定义需要重置的设置
            keys_to_reset = [
                'speech_recognition_engine', 'speech_sample_rate', 'tts_engine', 
                'tts_volume', 'tts_speed', 'response_timeout_ms', 'nlu_timeout_ms',
                'asr_timeout_ms', 'max_dialog_turns', 'dialog_timeout_seconds',
                'enable_context_awareness', 'ui_theme', 'auto_refresh_interval',
                'show_system_logs', 'password_min_length', 'require_password_change_days',
                'max_login_attempts', 'db_connection_timeout', 'db_max_connections',
                'redis_host', 'redis_port', 'redis_db'
            ]
            
            for key in keys_to_reset:
                settings_manager.reset_to_default(key)
            
            settings_manager.clear_cache()
            self.load_settings()
            
            self.status_label.config(text="已重置为默认设置")
            messagebox.showinfo("成功", "设置已重置为默认值")
        
        except Exception as e:
            messagebox.showerror("错误", f"重置失败: {e}")
    
    def export_config(self):
        """导出配置"""
        try:
            from tkinter import filedialog
            filepath = filedialog.asksaveasfilename(
                defaultextension=".json",
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
            )
            
            if not filepath:
                return
            
            # 获取所有设置
            config = {
                'speech': settings_manager.get_speech_settings(),
                'performance': settings_manager.get_performance_settings(),
                'dialogue': settings_manager.get_dialogue_settings(),
                'ui': settings_manager.get_ui_settings(),
                'security': settings_manager.get_security_settings(),
                'database': settings_manager.get_database_settings(),
                'cache': settings_manager.get_cache_settings(),
                'export_time': datetime.now().isoformat()
            }
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            
            self.status_label.config(text=f"配置已导出到: {filepath}")
            messagebox.showinfo("成功", f"配置已导出到:\n{filepath}")
        
        except Exception as e:
            messagebox.showerror("错误", f"导出失败: {e}")
    
    def import_config(self):
        """导入配置"""
        try:
            from tkinter import filedialog
            filepath = filedialog.askopenfilename(
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
            )
            
            if not filepath:
                return
            
            with open(filepath, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            # 导入设置（这里简化处理，实际应该更健壮）
            for category, settings in config.items():
                if isinstance(settings, dict):
                    for key, value in settings.items():
                        if isinstance(value, dict) and 'value' in value:
                            # 新的格式
                            settings_manager.set_setting(
                                key=key,
                                value=value['value'],
                                setting_type=value.get('type', 'string'),
                                category=value.get('category', category),
                                description=value.get('description', '')
                            )
                        else:
                            # 简单格式
                            setting_info = settings_manager.get_setting_info(key)
                            if setting_info:
                                settings_manager.set_setting(
                                    key=key,
                                    value=value,
                                    setting_type=setting_info['type'],
                                    category=setting_info['category'],
                                    description=setting_info['description']
                                )
            
            settings_manager.clear_cache()
            self.load_settings()
            
            self.status_label.config(text=f"配置已从 {filepath} 导入")
            messagebox.showinfo("成功", f"配置已从:\n{filepath}\n导入")
        
        except Exception as e:
            messagebox.showerror("错误", f"导入失败: {e}")


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    root.title("系统设置管理")
    root.geometry("1000x700")
    
    settings_panel = SystemSettingsPanel(root)
    
    root.mainloop()
