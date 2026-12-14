#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
规则版本管理模型
支持规则的版本控制、历史记录和回滚
"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Boolean, Text, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()


class IntentRuleVersion(Base):
    """意图规则版本历史"""
    __tablename__ = 'intent_rule_versions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    rule_id = Column(Integer, ForeignKey('intent_rules.id'), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    name = Column(String(100), nullable=False)
    intent_type = Column(String(50), nullable=False)
    pattern = Column(Text, nullable=False)
    priority = Column(Integer, default=100, nullable=False)
    enabled = Column(Boolean, default=True, nullable=False)
    parameters = Column(JSON, default=dict)
    change_description = Column(String(500))
    created_by = Column(String(100), nullable=False)
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'rule_id': self.rule_id,
            'version_number': self.version_number,
            'name': self.name,
            'intent_type': self.intent_type,
            'pattern': self.pattern,
            'priority': self.priority,
            'enabled': self.enabled,
            'parameters': self.parameters,
            'change_description': self.change_description,
            'created_by': self.created_by,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class SlotRuleVersion(Base):
    """槽位规则版本历史"""
    __tablename__ = 'slot_rule_versions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    rule_id = Column(Integer, ForeignKey('slot_rules.id'), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    name = Column(String(50), nullable=False)
    rule_type = Column(String(50), nullable=False)
    pattern = Column(Text)
    dictionary_id = Column(Integer)
    enabled = Column(Boolean, default=True, nullable=False)
    validation_rules = Column(JSON, default=dict)
    change_description = Column(String(500))
    created_by = Column(String(100), nullable=False)
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'rule_id': self.rule_id,
            'version_number': self.version_number,
            'name': self.name,
            'rule_type': self.rule_type,
            'pattern': self.pattern,
            'dictionary_id': self.dictionary_id,
            'enabled': self.enabled,
            'validation_rules': self.validation_rules,
            'change_description': self.change_description,
            'created_by': self.created_by,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class DialogueStateRuleVersion(Base):
    """对话状态转移规则版本历史"""
    __tablename__ = 'dialogue_state_rule_versions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    rule_id = Column(Integer, ForeignKey('dialogue_state_rules.id'), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    current_state = Column(String(50), nullable=False)
    intent = Column(String(50), nullable=False)
    conditions = Column(JSON, default=dict)
    next_state = Column(String(50), nullable=False)
    action = Column(String(100))
    priority = Column(Integer, default=100, nullable=False)
    enabled = Column(Boolean, default=True, nullable=False)
    change_description = Column(String(500))
    created_by = Column(String(100), nullable=False)
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'rule_id': self.rule_id,
            'version_number': self.version_number,
            'current_state': self.current_state,
            'intent': self.intent,
            'conditions': self.conditions,
            'next_state': self.next_state,
            'action': self.action,
            'priority': self.priority,
            'enabled': self.enabled,
            'change_description': self.change_description,
            'created_by': self.created_by,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class RuleVersionTag(Base):
    """规则版本标签"""
    __tablename__ = 'rule_version_tags'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    tag_name = Column(String(100), nullable=False, unique=True)
    description = Column(String(500))
    created_by = Column(String(100), nullable=False)
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'tag_name': self.tag_name,
            'description': self.description,
            'created_by': self.created_by,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class TaggedRuleVersion(Base):
    """打标签的规则版本"""
    __tablename__ = 'tagged_rule_versions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    rule_type = Column(String(50), nullable=False)  # intent, slot, state
    rule_id = Column(Integer, nullable=False)
    version_id = Column(Integer, nullable=False)
    tag_id = Column(Integer, ForeignKey('rule_version_tags.id'), nullable=False)
    created_at = Column(DateTime, default=datetime.now, nullable=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'rule_type': self.rule_type,
            'rule_id': self.rule_id,
            'version_id': self.version_id,
            'tag_id': self.tag_id,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
