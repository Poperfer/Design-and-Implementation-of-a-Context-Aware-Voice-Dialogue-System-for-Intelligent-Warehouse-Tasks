#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
系统配置文件
面向智能仓储作业的上下文感知语音对话系统
"""

import os


class Settings:
    """系统配置类"""
    
    def __init__(self):
        # 音频设置
        self.sample_rate = 16000  # 采样率
        self.channels = 1  # 声道数
        self.chunk_size = 1024  # 音频块大小
        
        # 降噪设置
        self.noise_reduction_enabled = True
        self.noise_threshold = 0.01
        
        # 数据库设置
        self.db_host = "localhost"
        self.db_port = 3306
        self.db_user = "root"
        self.db_password = "123456"
        self.db_name = "warehouse_db"
        self.db_url = f"mysql+mysqlconnector://{self.db_user}:{self.db_password}@{self.db_host}:{self.db_port}/{self.db_name}"
        
        # Flask 服务设置
        self.flask_host = "127.0.0.1"  # 仅本地访问，提高安全性
        self.flask_port = 8000  # 修改为 8000 端口，避免与其他项目冲突
        self.flask_debug = False  # 禁用调试模式，避免 debugger 断点
        
        # 百度 AI 服务设置
        self.baidu_app_id = os.getenv("BAIDU_APP_ID", "********")
        self.baidu_api_key = os.getenv("BAIDU_API_KEY", "**********")
        self.baidu_secret_key = os.getenv("BAIDU_SECRET_KEY", "**********")
        
        # 千帆大模型 API 设置
        self.qianfan_api_key = "**************************************************************"
        self.qianfan_model = "****************"  # 千帆大模型型号
        
        # NLU 设置
        self.nlu_confidence_threshold = 0.6  # NLU 置信度阈值
        self.max_context_length = 5  # 最大上下文轮数
        
        # 日志设置
        self.log_level = "INFO"
        self.log_file = "./logs/system.log"


# 全局配置实例
settings = Settings()