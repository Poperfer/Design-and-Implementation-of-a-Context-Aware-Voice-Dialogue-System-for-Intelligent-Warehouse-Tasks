#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
规则版本管理器
提供规则的版本控制、历史记录、回滚等功能
"""

from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple
import json

try:
    from ..data_persistence.extended_database_manager import ExtendedDatabaseManager
    from ..data_persistence.rule_version_models import (
        IntentRuleVersion, SlotRuleVersion, DialogueStateRuleVersion,
        RuleVersionTag, TaggedRuleVersion
    )
except ImportError:
    from data_persistence.extended_database_manager import ExtendedDatabaseManager
    from data_persistence.rule_version_models import (
        IntentRuleVersion, SlotRuleVersion, DialogueStateRuleVersion,
        RuleVersionTag, TaggedRuleVersion
    )


class RuleVersionManager:
    """规则版本管理器"""
    
    def __init__(self):
        self._db_manager = None
    
    @property
    def db_manager(self):
        """延迟初始化数据库管理器"""
        if self._db_manager is None:
            self._db_manager = ExtendedDatabaseManager()
        return self._db_manager
    
    # ==================== 版本历史记录 ====================
    
    def create_intent_rule_version(self, rule_id: int, change_description: str = "",
                                 created_by: str = "system") -> IntentRuleVersion:
        """
        创建意图规则版本记录
        
        Args:
            rule_id: 规则ID
            change_description: 变更描述
            created_by: 创建人
            
        Returns:
            版本记录
        """
        session = self.db_manager.get_session()
        try:
            from data_persistence.new_models import IntentRule
            
            # 获取当前规则
            rule = session.query(IntentRule).filter(IntentRule.id == rule_id).first()
            if not rule:
                raise ValueError(f"意图规则不存在: {rule_id}")
            
            # 获取下一个版本号
            last_version = session.query(IntentRuleVersion).filter(
                IntentRuleVersion.rule_id == rule_id
            ).order_by(IntentRuleVersion.version_number.desc()).first()
            
            next_version = (last_version.version_number + 1) if last_version else 1
            
            # 创建版本记录
            version = IntentRuleVersion(
                rule_id=rule_id,
                version_number=next_version,
                name=rule.name,
                intent_type=rule.intent_type,
                pattern=rule.pattern,
                priority=rule.priority,
                enabled=rule.enabled,
                parameters=rule.parameters,
                change_description=change_description,
                created_by=created_by
            )
            
            session.add(version)
            session.commit()
            
            return version
        
        finally:
            session.close()
    
    def create_slot_rule_version(self, rule_id: int, change_description: str = "",
                                created_by: str = "system") -> SlotRuleVersion:
        """
        创建槽位规则版本记录
        
        Args:
            rule_id: 规则ID
            change_description: 变更描述
            created_by: 创建人
            
        Returns:
            版本记录
        """
        session = self.db_manager.get_session()
        try:
            from data_persistence.new_models import SlotRule
            
            # 获取当前规则
            rule = session.query(SlotRule).filter(SlotRule.id == rule_id).first()
            if not rule:
                raise ValueError(f"槽位规则不存在: {rule_id}")
            
            # 获取下一个版本号
            last_version = session.query(SlotRuleVersion).filter(
                SlotRuleVersion.rule_id == rule_id
            ).order_by(SlotRuleVersion.version_number.desc()).first()
            
            next_version = (last_version.version_number + 1) if last_version else 1
            
            # 创建版本记录
            version = SlotRuleVersion(
                rule_id=rule_id,
                version_number=next_version,
                name=rule.name,
                rule_type=rule.rule_type,
                pattern=rule.pattern,
                dictionary_id=rule.dictionary_id,
                enabled=rule.enabled,
                validation_rules=rule.validation_rules,
                change_description=change_description,
                created_by=created_by
            )
            
            session.add(version)
            session.commit()
            
            return version
        
        finally:
            session.close()
    
    def create_state_rule_version(self, rule_id: int, change_description: str = "",
                                 created_by: str = "system") -> DialogueStateRuleVersion:
        """
        创建状态转移规则版本记录
        
        Args:
            rule_id: 规则ID
            change_description: 变更描述
            created_by: 创建人
            
        Returns:
            版本记录
        """
        session = self.db_.manager.get_session()
        try:
            from data_persistence.new_models import DialogueStateRule
            
            # 获取当前规则
            rule = session.query(DialogueStateRule).filter(DialogueStateRule.id == rule_id).first()
            if not rule:
                raise ValueError(f"状态转移规则不存在: {rule_id}")
            
            # 获取下一个版本号
            last_version = session.query(DialogueStateRuleVersion).filter(
                DialogueStateRuleVersion.rule_id == rule_id
            ).order_by(DialogueStateRuleVersion.version_number.desc()).first()
            
            next_version = (last_version.version_number + 1) if last_version else 1
            
            # 创建版本记录
            version = DialogueStateRuleVersion(
                rule_id=rule_id,
                version_number=next_version,
                current_state=rule.current_state,
                intent=rule.intent,
                conditions=rule.conditions,
                next_state=rule.next_state,
                action=rule.action,
                priority=rule.priority,
                enabled=rule.enabled,
                change_description=change_description,
                created_by=created_by
            )
            
            session.add(version)
            session.commit()
            
            return version
        
        finally:
            session.close()
    
    # ==================== 版本查询 ====================
    
    def get_rule_versions(self, rule_type: str, rule_id: int,
                         limit: int = 50) -> List[Dict[str, Any]]:
        """
        获取规则的版本历史
        
        Args:
            rule_type: 规则类型（intent/slot/state）
            rule_id: 规则ID
            limit: 最大返回数量
            
        Returns:
            版本列表
        """
        session = self.db_manager.get_session()
        try:
            if rule_type == 'intent':
                versions = session.query(IntentRuleVersion).filter(
                    IntentRuleVersion.rule_id == rule_id
                ).order_by(IntentRuleVersion.version_number.desc()).limit(limit).all()
                return [v.to_dict() for v in versions]
            
            elif rule_type == 'slot':
                versions = session.query(SlotRuleVersion).filter(
                    SlotRuleVersion.rule_id == rule_id
                ).order_by(SlotRuleVersion.version_number.desc()).limit(limit).all()
                return [v.to_dict() for v in versions]
            
            elif rule_type == 'state':
                versions = session.query(DialogueStateRuleVersion).filter(
                    DialogueStateRuleVersion.rule_id == rule_id
                ).order_by(DialogueStateRuleVersion.version_number.desc()).limit(limit).all()
                return [v.to_dict() for v in versions]
            
            else:
                return []
        
        finally:
            session.close()
    
    def get_rule_version(self, rule_type: str, rule_id: int,
                        version_number: int) -> Optional[Dict[str, Any]]:
        """
        获取指定版本的规则
        
        Args:
            rule_type: 规则类型
            rule_id: 规则ID
            version_number: 版本号
            
        Returns:
            版本信息或None
        """
        session = self.db_manager.get_session()
        try:
            if rule_type == 'intent':
                version = session.query(IntentRuleVersion).filter(
                    IntentRuleVersion.rule_id == rule_id,
                    IntentRuleVersion.version_number == version_number
                ).first()
                return version.to_dict() if version else None
            
            elif rule_type == 'slot':
                version = session.query(SlotRuleVersion).filter(
                    SlotRuleVersion.rule_id == rule_id,
                    SlotRuleVersion.version_number == version_number
                ).first()
                return version.to_dict() if version else None
            
            elif rule_type == 'state':
                version = session.query(DialogueStateRuleVersion).filter(
                    DialogueStateRuleVersion.rule_id == rule_id,
                    DialogueStateRuleVersion.version_number == version_number
                ).first()
                return version.to_dict() if version else None
            
            else:
                return None
        
        finally:
            session.close()
    
    # ==================== 版本回滚 ====================
    
    def rollback_to_version(self, rule_type: str, rule_id: int,
                          version_number: int, rollback_by: str = "system") -> Dict[str, Any]:
        """
        回滚到指定版本
        
        Args:
            rule_type: 规则类型
            rule_id: 规则ID
            version_number: 目标版本号
            rollback_by: 回滚操作人
            
        Returns:
            回滚结果
        """
        session = self.db_manager.get_session()
        try:
            # 获取目标版本
            target_version = self.get_rule_version(rule_type, rule_id, version_number)
            if not target_version:
                return {
                    'success': False,
                    'message': f'版本 {version_number} 不存在'
                }
            
            # 更新当前规则
            if rule_type == 'intent':
                from data_persistence.new_models import IntentRule
                rule = session.query(IntentRule).filter(IntentRule.id == rule_id).first()
                if not rule:
                    return {'success': False, 'message': '规则不存在'}
                
                # 回滚数据
                rule.name = target_version['name']
                rule.intent_type = target_version['intent_type']
                rule.pattern = target_version['pattern']
                rule.priority = target_version['priority']
                rule.enabled = target_version['enabled']
                rule.parameters = target_version['parameters']
                rule.updated_at = datetime.now()
                
            elif rule_type == 'slot':
                from data_persistence.new_models import SlotRule
                rule = session.query(SlotRule).filter(SlotRule.id == rule_id).first()
                if not rule:
                    return {'success': False, 'message': '规则不存在'}
                
                rule.name = target_version['name']
                rule.rule_type = target_version['rule_type']
                rule.pattern = target_version['pattern']
                rule.dictionary_id = target_version['dictionary_id']
                rule.enabled = target_version['enabled']
                rule.validation_rules = target_version['validation_rules']
                rule.updated_at = datetime.now()
                
            elif rule_type == 'state':
                from data_persistence.new_models import DialogueStateRule
                rule = session.query(DialogueStateRule).filter(DialogueStateRule.id == rule_id).first()
                if not rule:
                    return {'success': False, 'message': '规则不存在'}
                
                rule.current_state = target_version['current_state']
                rule.intent = target_version['intent']
                rule.conditions = target_version['conditions']
                rule.next_state = target_version['next_state']
                rule.action = target_version['action']
                rule.priority = target_version['priority']
                rule.enabled = target_version['enabled']
                rule.updated_at = datetime.now()
            
            session.commit()
            
            # 记录回滚操作
            self._log_rollback(rule_type, rule_id, version_number, rollback_by)
            
            return {
                'success': True,
                'message': f'成功回滚到版本 {version_number}',
                'rule_id': rule_id,
                'version_number': version_number
            }
        
        finally:
            session.close()
    
    def _log_rollback(self, rule_type: str, rule_id: int,
                     version_number: int, rollback_by: str):
        """记录回滚操作"""
        # 这里可以记录到操作日志或审计日志
        print(f"规则回滚记录: {rule_type}规则 {rule_id} 回滚到版本 {version_number}，操作人: {rollback_by}")
    
    # ==================== 版本对比 ====================
    
    def compare_versions(self, rule_type: str, rule_id: int,
                        version1: int, version2: int) -> Dict[str, Any]:
        """
        对比两个版本
        
        Args:
            rule_type: 规则类型
            rule_id: 规则ID
            version1: 版本1
            version2: 版本2
            
        Returns:
            对比结果
        """
        v1 = self.get_rule_version(rule_type, rule_id, version1)
        v2 = self.get_rule_version(rule_type, rule_id, version2)
        
        if not v1 or not v2:
            return {
                'success': False,
                'message': '版本不存在'
            }
        
        # 对比字段
        differences = []
        
        if rule_type == 'intent':
            fields = ['name', 'intent_type', 'pattern', 'priority', 'enabled', 'parameters']
        elif rule_type == 'slot':
            fields = ['name', 'rule_type', 'pattern', 'dictionary_id', 'enabled', 'validation_rules']
        else:
            fields = ['current_state', 'intent', 'conditions', 'next_state', 'action', 'priority', 'enabled']
        
        for field in fields:
            if field in v1 and field in v2 and v1[field] != v2[field]:
                differences.append({
                    'field': field,
                    'version1': v1[field],
                    'version2': v2[field]
                })
        
        return {
            'success': True,
            'version1': v1,
            'version2': v2,
            'differences': differences
        }
    
    # ==================== 标签管理 ====================
    
    def create_version_tag(self, tag_name: str, description: str = "",
                          created_by: str = "system") -> RuleVersionTag:
        """
        创建版本标签
        
        Args:
            tag_name: 标签名称
            description: 描述
            created_by: 创建人
            
        Returns:
            标签对象
        """
        session = self.db_manager.get_session()
        try:
            tag = RuleVersionTag(
                tag_name=tag_name,
                description=description,
                created_by=created_by
            )
            session.add(tag)
            session.commit()
            return tag
        
        finally:
            session.close()
    
    def tag_rule_version(self, rule_type: str, rule_id: int,
                        version_number: int, tag_name: str,
                        created_by: str = "system") -> Dict[str, Any]:
        """
        为规则版本打标签
        
        Args:
            rule_type: 规则类型
            rule_id: 规则ID
            version_number: 版本号
            tag_name: 标签名称
            created_by: 创建人
            
        Returns:
            结果
        """
        session = self.db_manager.get_session()
        try:
            # 获取标签
            tag = session.query(RuleVersionTag).filter(
                RuleVersionTag.tag_name == tag_name
            ).first()
            
            if not tag:
                return {
                    'success': False,
                    'message': f'标签不存在: {tag_name}'
                }
            
            # 获取版本记录
            version = self.get_rule_version(rule_type, rule_id, version_number)
            if not version:
                return {
                    'success': False,
                    'message': f'版本不存在: {version_number}'
                }
            
            # 创建打标签记录
            tagged = TaggedRuleVersion(
                rule_type=rule_type,
                rule_id=rule_id,
                version_id=version['id'],
                tag_id=tag.id
            )
            session.add(tagged)
            session.commit()
            
            return {
                'success': True,
                'message': f'版本 {version_number} 已打标签 {tag_name}'
            }
        
        finally:
            session.close()
    
    def get_tagged_versions(self, tag_name: str) -> List[Dict[str, Any]]:
        """
        获取打标签的版本
        
        Args:
            tag_name: 标签名称
            
        Returns:
            版本列表
        """
        session = self.db_manager.get_session()
        try:
            tag = session.query(RuleVersionTag).filter(
                RuleVersionTag.tag_name == tag_name
            ).first()
            
            if not tag:
                return []
            
            tagged = session.query(TaggedRuleVersion).filter(
                TaggedRuleVersion.tag_id == tag.id
            ).all()
            
            versions = []
            for tagged_version in tagged:
                version = self.get_rule_version(
                    tagged_version.rule_type,
                    tagged_version.rule_id,
                    tagged_version.version_id
                )
                if version:
                    versions.append(version)
            
            return versions
        
        finally:
            session.close()


# 全局版本管理器实例
rule_version_manager = RuleVersionManager()
