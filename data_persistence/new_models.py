#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
新功能模块的数据库模型
包含：规则管理、领域词典、快捷指令、操作日志增强等
"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Boolean, Text, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
# 复用 database_manager 中的 Base，避免外键约束问题
from .database_manager import Base


class ConfirmationRule(Base):
    """操作确认规则表"""
    __tablename__ = 'confirmation_rules'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    operation_type = Column(String(50), nullable=False, index=True)  # 操作类型：出库、删除、修改等
    enabled = Column(Boolean, default=True, nullable=False)  # 是否启用二次确认
    message_template = Column(String(500), nullable=False)  # 确认消息模板
    timeout_seconds = Column(Integer, default=30, nullable=False)  # 确认超时时间
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'operation_type': self.operation_type,
            'enabled': self.enabled,
            'message_template': self.message_template,
            'timeout_seconds': self.timeout_seconds,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


class IntentRule(Base):
    """意图规则表"""
    __tablename__ = 'intent_rules'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True)  # 规则名称
    intent_type = Column(String(50), nullable=False, index=True)  # 意图类型：add, delete, update, query, batch
    pattern = Column(Text, nullable=False)  # 匹配模式（正则表达式）
    priority = Column(Integer, default=100, nullable=False)  # 优先级，数值越小优先级越高
    enabled = Column(Boolean, default=True, nullable=False)  # 是否启用
    parameters = Column(JSON, default=dict)  # 参数配置
    version = Column(Integer, default=1, nullable=False)  # 版本号
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)
    created_by = Column(String(100), nullable=False)  # 创建人
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'intent_type': self.intent_type,
            'pattern': self.pattern,
            'priority': self.priority,
            'enabled': self.enabled,
            'parameters': self.parameters,
            'version': self.version,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'created_by': self.created_by
        }


class SlotRule(Base):
    """槽位（实体）规则表"""
    __tablename__ = 'slot_rules'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), nullable=False, index=True)  # 槽位名称：product_name, quantity, unit等
    rule_type = Column(String(50), nullable=False)  # 规则类型：regex, dictionary, lookup
    pattern = Column(Text)  # 匹配模式（正则表达式或字典内容）
    dictionary_id = Column(Integer, ForeignKey('domain_dictionaries.id'))  # 关联的字典ID
    enabled = Column(Boolean, default=True, nullable=False)
    validation_rules = Column(JSON, default=dict)  # 验证规则
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)
    
    # 关联关系
    dictionary = relationship("DomainDictionary", back_populates="slot_rules")
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'rule_type': self.rule_type,
            'pattern': self.pattern,
            'dictionary_id': self.dictionary_id,
            'enabled': self.enabled,
            'validation_rules': self.validation_rules,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


class DialogueStateRule(Base):
    """对话状态转移规则表"""
    __tablename__ = 'dialogue_state_rules'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    current_state = Column(String(50), nullable=False, index=True)  # 当前状态
    intent = Column(String(50), nullable=False, index=True)  # 识别的意图
    conditions = Column(JSON, default=dict)  # 转移条件
    next_state = Column(String(50), nullable=False)  # 下一个状态
    action = Column(String(100))  # 执行的动作
    priority = Column(Integer, default=100, nullable=False)
    enabled = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'current_state': self.current_state,
            'intent': self.intent,
            'conditions': self.conditions,
            'next_state': self.next_state,
            'action': self.action,
            'priority': self.priority,
            'enabled': self.enabled,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


class DomainDictionary(Base):
    """领域词典表"""
    __tablename__ = 'domain_dictionaries'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True)  # 词典名称：商品名、库位、单位等
    dictionary_type = Column(String(50), nullable=False, index=True)  # 类型：product, location, unit, category
    content = Column(JSON, default=list)  # 词典内容列表
    description = Column(String(500))
    enabled = Column(Boolean, default=True, nullable=False)
    auto_update = Column(Boolean, default=False, nullable=False)  # 是否自动从数据更新
    version = Column(Integer, default=1, nullable=False)
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)
    created_by = Column(String(100), nullable=False)
    
    # 关联关系
    slot_rules = relationship("SlotRule", back_populates="dictionary")
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'dictionary_type': self.dictionary_type,
            'content': self.content,
            'description': self.description,
            'enabled': self.enabled,
            'auto_update': self.auto_update,
            'version': self.version,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'created_by': self.created_by
        }


class QuickCommandTemplate(Base):
    """快捷指令模板表"""
    __tablename__ = 'quick_command_templates'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)  # 模板名称
    description = Column(String(500))
    command_text = Column(Text, nullable=False)  # 指令文本
    command_type = Column(String(50), nullable=False)  # 指令类型：出库、入库、查询等
    parameters = Column(JSON, default=dict)  # 参数
    is_global = Column(Boolean, default=False, nullable=False)  # 是否全局模板
    user_id = Column(Integer, ForeignKey('users.id'))  # 创建人
    usage_count = Column(Integer, default=0, nullable=False)  # 使用次数
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)
    
    # 关联关系
    # user = relationship("User", back_populates="quick_templates")
    # 注：暂不定义关系，避免循环依赖
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'command_text': self.command_text,
            'command_type': self.command_type,
            'parameters': self.parameters,
            'is_global': self.is_global,
            'user_id': self.user_id,
            'usage_count': self.usage_count,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


class UndoOperation(Base):
    """可撤销操作记录表"""
    __tablename__ = 'undo_operations'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    operation_type = Column(String(50), nullable=False, index=True)  # 操作类型
    operation_data = Column(JSON, nullable=False)  # 操作数据（用于回滚）
    operation_result = Column(JSON)  # 操作结果
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)  # 操作人
    status = Column(String(20), default='pending', nullable=False)  # 状态：pending, synced, failed
    expires_at = Column(DateTime, nullable=False)  # 过期时间
    executed_at = Column(DateTime, default=datetime.now, nullable=False)
    is_rolled_back = Column(Boolean, default=False, nullable=False)  # 是否已回滚
    
    # 关联关系
    # user = relationship("User", back_populates="undo_operations")
    # 注：暂不定义关系，避免循环依赖
    
    def to_dict(self):
        return {
            'id': self.id,
            'operation_type': self.operation_type,
            'operation_data': self.operation_data,
            'operation_result': self.operation_result,
            'user_id': self.user_id,
            'status': self.status,
            'expires_at': self.expires_at.isoformat() if self.expires_at else None,
            'executed_at': self.executed_at.isoformat() if self.executed_at else None,
            'is_rolled_back': self.is_rolled_back
        }


class OfflineCommand(Base):
    """离线指令缓存表"""
    __tablename__ = 'offline_commands'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    command_text = Column(Text, nullable=False)  # 指令文本
    intent = Column(String(50), nullable=False)  # 识别的意图
    slots = Column(JSON, default=dict)  # 提取的槽位
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)  # 用户ID
    session_id = Column(String(100), nullable=False)  # 会话ID
    status = Column(String(20), default='pending', nullable=False)  # 状态：pending, synced, failed
    error_message = Column(String(500))  # 错误信息
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    synced_at = Column(DateTime)  # 同步时间
    
    # 关联关系
    # user = relationship("User", back_populates="offline_commands")
    # 注：暂不定义关系，避免循环依赖
    
    def to_dict(self):
        return {
            'id': self.id,
            'command_text': self.command_text,
            'intent': self.intent,
            'slots': self.slots,
            'user_id': self.user_id,
            'session_id': self.session_id,
            'status': self.status,
            'error_message': self.error_message,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'synced_at': self.synced_at.isoformat() if self.synced_at else None
        }


class RuleTestCase(Base):
    """规则测试用例表"""
    __tablename__ = 'rule_test_cases'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)  # 测试用例名称
    rule_type = Column(String(50), nullable=False)  # 规则类型：intent, slot, state
    rule_id = Column(Integer, nullable=False)  # 规则ID
    test_input = Column(Text, nullable=False)  # 测试输入
    expected_output = Column(JSON, nullable=False)  # 期望输出
    actual_output = Column(JSON)  # 实际输出
    is_passed = Column(Boolean)  # 是否通过
    test_result = Column(String(500))  # 测试结果详情
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    tested_at = Column(DateTime)  # 测试时间
    created_by = Column(String(100), nullable=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'rule_type': self.rule_type,
            'rule_id': self.rule_id,
            'test_input': self.test_input,
            'expected_output': self.expected_output,
            'actual_output': self.actual_output,
            'is_passed': self.is_passed,
            'test_result': self.test_result,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'tested_at': self.tested_at.isoformat() if self.tested_at else None,
            'created_by': self.created_by
        }


class DialogueLog(Base):
    """对话日志增强表"""
    __tablename__ = 'dialogue_logs'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(100), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    user_input = Column(Text, nullable=False)  # 用户输入
    intent = Column(String(50))  # 识别的意图
    slots = Column(JSON, default=dict)  # 提取的槽位
    state = Column(String(50))  # 对话状态
    confidence = Column(Float)  # 识别置信度
    system_response = Column(Text)  # 系统回复
    execution_result = Column(JSON)  # 执行结果
    is_successful = Column(Boolean)  # 是否成功
    error_message = Column(String(500))  # 错误信息
    response_time_ms = Column(Integer)  # 响应时间（毫秒）
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    
    # 关联关系
    # user = relationship("User", back_populates="dialogue_logs")
    # 注：暂不定义关系，避免循环依赖
    
    def to_dict(self):
        return {
            'id': self.id,
            'session_id': self.session_id,
            'user_id': self.user_id,
            'user_input': self.user_input,
            'intent': self.intent,
            'slots': self.slots,
            'state': self.state,
            'confidence': self.confidence,
            'system_response': self.system_response,
            'execution_result': self.execution_result,
            'is_successful': self.is_successful,
            'error_message': self.error_message,
            'response_time_ms': self.response_time_ms,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class SystemSetting(Base):
    """系统设置表"""
    __tablename__ = 'system_settings'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    setting_key = Column(String(100), nullable=False, unique=True)  # 设置键名
    setting_value = Column(Text, nullable=False)  # 设置值
    setting_type = Column(String(20), default='string', nullable=False)  # 类型：string, int, float, json, bool
    description = Column(String(500))
    category = Column(String(50), nullable=False)  # 分类：speech, nlu, ui, security等
    is_system = Column(Boolean, default=False, nullable=False)  # 是否是系统级设置
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'setting_key': self.setting_key,
            'setting_value': self.setting_value,
            'setting_type': self.setting_type,
            'description': self.description,
            'category': self.category,
            'is_system': self.is_system,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


class DictionaryEntry(Base):
    """词典条目表 - 存储具体的词典词条，支持同义词"""
    __tablename__ = 'dictionary_entries'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    word = Column(String(100), nullable=False, index=True)  # 主词条
    dictionary_type = Column(String(50), nullable=False, index=True)  # 词典类型：product, location, unit, action, category
    synonyms = Column(Text)  # 同义词列表，用逗号或换行分隔
    pinyin = Column(String(200))  # 拼音缩写
    category = Column(String(100))  # 分类标签
    description = Column(String(500))  # 描述说明
    enabled = Column(Boolean, default=True, nullable=False)  # 是否启用
    priority = Column(Integer, default=100, nullable=False)  # 匹配优先级
    extra_data = Column(JSON, default=dict)  # 扩展元数据
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)
    created_by = Column(String(100))  # 创建人
    
    def to_dict(self):
        """转换为字典格式"""
        synonyms_list = []
        if self.synonyms:
            # 支持逗号、分号、换行符分隔
            import re
            synonyms_list = [s.strip() for s in re.split(r'[,;\n，；]', self.synonyms) if s.strip()]
        
        return {
            'id': self.id,
            'word': self.word,
            'dictionary_type': self.dictionary_type,
            'synonyms': self.synonyms,
            'synonyms_list': synonyms_list,
            'pinyin': self.pinyin,
            'category': self.category,
            'description': self.description,
            'enabled': self.enabled,
            'priority': self.priority,
            'extra_data': self.extra_data,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'created_by': self.created_by
        }
    
    def get_all_words(self):
        """获取主词条和所有同义词"""
        words = [self.word]
        if self.synonyms:
            import re
            synonyms = [s.strip() for s in re.split(r'[,;\n，；]', self.synonyms) if s.strip()]
            words.extend(synonyms)
        return words


class AdminOperationLog(Base):
    """管理员操作日志表 - 专门记录管理端操作"""
    __tablename__ = 'admin_operation_logs'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    operation_type = Column(String(50), nullable=False, index=True, comment='操作类型')
    operation_category = Column(String(50), nullable=False, comment='操作类别：user_management, rule_management, dictionary_management, system_settings, data_management')
    operation_detail = Column(Text, comment='操作详情')
    target_id = Column(String(100), comment='操作目标ID')
    target_name = Column(String(200), comment='操作目标名称')
    executed_by = Column(String(100), nullable=False, index=True, comment='执行人用户名')
    executed_by_id = Column(Integer, comment='执行人ID')
    ip_address = Column(String(50), comment='IP地址')
    user_agent = Column(String(500), comment='用户代理')
    result_status = Column(String(20), default='success', comment='执行结果状态: success/failed')
    result_message = Column(String(500), comment='执行结果消息')
    before_data = Column(JSON, comment='操作前数据（用于审计）')
    after_data = Column(JSON, comment='操作后数据（用于审计）')
    created_at = Column(DateTime, default=datetime.now, nullable=False, index=True)
    
    def to_dict(self):
        """转换为字典格式"""
        return {
            'id': self.id,
            'operation_type': self.operation_type,
            'operation_category': self.operation_category,
            'operation_detail': self.operation_detail,
            'target_id': self.target_id,
            'target_name': self.target_name,
            'executed_by': self.executed_by,
            'executed_by_id': self.executed_by_id,
            'ip_address': self.ip_address,
            'result_status': self.result_status,
            'result_message': self.result_message,
            'before_data': self.before_data,
            'after_data': self.after_data,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
