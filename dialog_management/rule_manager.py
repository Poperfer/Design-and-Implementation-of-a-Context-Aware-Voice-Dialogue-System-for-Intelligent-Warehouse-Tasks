#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
规则管理器
提供规则管理功能：意图规则、槽位规则、对话状态转移规则
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data_persistence.extended_database_manager import ExtendedDatabaseManager
from typing import List, Dict, Any, Optional
import re


class RuleManager:
    """规则管理器"""
    
    def __init__(self):
        self._db_manager = None
    
    @property
    def db_manager(self):
        """延迟初始化数据库管理器"""
        if self._db_manager is None:
            self._db_manager = ExtendedDatabaseManager()
        return self._db_manager
    
    # ==================== 意图规则管理 ====================
    
    def create_intent_rule(self, name: str, intent_type: str, pattern: str,
                          priority: int = 100, enabled: bool = True,
                          parameters: Dict[str, Any] = None,
                          created_by: str = None) -> Dict[str, Any]:
        """
        创建意图规则
        
        Args:
            name: 规则名称
            intent_type: 意图类型（add, delete, update, query, batch）
            pattern: 匹配模式（正则表达式）
            priority: 优先级（数值越小优先级越高）
            enabled: 是否启用
            parameters: 参数配置
            created_by: 创建人
            
        Returns:
            结果字典
        """
        try:
            # 验证正则表达式
            re.compile(pattern)
            
            rule = self.db_manager.create_intent_rule(
                name=name,
                intent_type=intent_type,
                pattern=pattern,
                priority=priority,
                enabled=enabled,
                parameters=parameters or {},
                created_by=created_by
            )
            
            return {
                'success': True,
                'message': f'意图规则创建成功: {name}',
                'rule': rule.to_dict()
            }
        except re.error as e:
            return {
                'success': False,
                'message': f'正则表达式格式错误: {e}'
            }
        except Exception as e:
            return {
                'success': False,
                'message': f'意图规则创建失败: {str(e)}'
            }
    
    def update_intent_rule(self, rule_id: int, **kwargs) -> Dict[str, Any]:
        """
        更新意图规则
        
        Args:
            rule_id: 规则ID
            **kwargs: 要更新的字段
            
        Returns:
            结果字典
        """
        try:
            # 如果更新pattern，验证正则表达式
            if 'pattern' in kwargs:
                re.compile(kwargs['pattern'])
            
            session = self.db_manager.get_session()
            from data_persistence.new_models import IntentRule
            
            rule = session.query(IntentRule).filter(IntentRule.id == rule_id).first()
            if not rule:
                return {
                    'success': False,
                    'message': f'意图规则不存在: {rule_id}'
                }
            
            # 更新字段
            for key, value in kwargs.items():
                if hasattr(rule, key):
                    setattr(rule, key, value)
            rule.updated_at = datetime.now()
            
            session.commit()
            
            return {
                'success': True,
                'message': '意图规则更新成功',
                'rule': rule.to_dict()
            }
        except re.error as e:
            return {
                'success': False,
                'message': f'正则表达式格式错误: {e}'
            }
        except Exception as e:
            return {
                'success': False,
                'message': f'意图规则更新失败: {str(e)}'
            }
        finally:
            session.close()
    
    def delete_intent_rule(self, rule_id: int) -> Dict[str, Any]:
        """
        删除意图规则
        
        Args:
            rule_id: 规则ID
            
        Returns:
            结果字典
        """
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import IntentRule
            
            rule = session.query(IntentRule).filter(IntentRule.id == rule_id).first()
            if not rule:
                return {
                    'success': False,
                    'message': f'意图规则不存在: {rule_id}'
                }
            
            session.delete(rule)
            session.commit()
            
            return {
                'success': True,
                'message': '意图规则删除成功'
            }
        except Exception as e:
            return {
                'success': False,
                'message': f'意图规则删除失败: {str(e)}'
            }
        finally:
            session.close()
    
    def get_intent_rules(self, intent_type: str = None, enabled_only: bool = True) -> List[Dict[str, Any]]:
        """
        获取意图规则列表
        
        Args:
            intent_type: 意图类型（可选）
            enabled_only: 只获取启用的规则
            
        Returns:
            规则列表
        """
        try:
            rules = self.db_manager.get_intent_rules(intent_type, enabled_only)
            return [rule.to_dict() for rule in rules]
        except Exception as e:
            return []
    
    def test_intent_rule(self, rule_id: int, test_text: str) -> Dict[str, Any]:
        """
        测试意图规则
        
        Args:
            rule_id: 规则ID
            test_text: 测试文本
            
        Returns:
            测试结果
        """
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import IntentRule
            
            rule = session.query(IntentRule).filter(IntentRule.id == rule_id).first()
            if not rule:
                return {
                    'success': False,
                    'message': f'意图规则不存在: {rule_id}'
                }
            
            # 测试匹配
            pattern = re.compile(rule.pattern)
            match = pattern.search(test_text)
            
            if match:
                return {
                    'success': True,
                    'message': '规则匹配成功',
                    'matched_groups': match.groups(),
                    'rule': rule.to_dict()
                }
            else:
                return {
                    'success': False,
                    'message': '规则不匹配',
                    'rule': rule.to_dict()
                }
        except Exception as e:
            return {
                'success': False,
                'message': f'测试失败: {str(e)}'
            }
        finally:
            session.close()
    
    # ==================== 槽位规则管理 ====================
    
    def create_slot_rule(self, name: str, rule_type: str, 
                        dictionary_id: int = None,
                        pattern: str = None,
                        validation_rules: Dict[str, Any] = None,
                        enabled: bool = True) -> Dict[str, Any]:
        """
        创建槽位规则
        
        Args:
            name: 槽位名称（product_name, quantity, unit等）
            rule_type: 规则类型（regex, dictionary, lookup）
            dictionary_id: 词典ID（当rule_type为dictionary时）
            pattern: 匹配模式（当rule_type为regex时）
            validation_rules: 验证规则
            enabled: 是否启用
            
        Returns:
            结果字典
        """
        try:
            # 验证正则表达式（如果是regex类型）
            if rule_type == 'regex' and pattern:
                re.compile(pattern)
            
            session = self.db_manager.get_session()
            from data_persistence.new_models import SlotRule
            
            rule = SlotRule(
                name=name,
                rule_type=rule_type,
                dictionary_id=dictionary_id,
                pattern=pattern,
                validation_rules=validation_rules or {},
                enabled=enabled
            )
            session.add(rule)
            session.commit()
            
            return {
                'success': True,
                'message': f'槽位规则创建成功: {name}',
                'rule': rule.to_dict()
            }
        except re.error as e:
            return {
                'success': False,
                'message': f'正则表达式格式错误: {e}'
            }
        except Exception as e:
            return {
                'success': False,
                'message': f'槽位规则创建失败: {str(e)}'
            }
        finally:
            session.close()
    
    def update_slot_rule(self, rule_id: int, **kwargs) -> Dict[str, Any]:
        """
        更新槽位规则
        
        Args:
            rule_id: 规则ID
            **kwargs: 要更新的字段
            
        Returns:
            结果字典
        """
        try:
            # 如果更新pattern，验证正则表达式
            if 'pattern' in kwargs and kwargs['pattern']:
                re.compile(kwargs['pattern'])
            
            session = self.db_manager.get_session()
            from data_persistence.new_models import SlotRule
            
            rule = session.query(SlotRule).filter(SlotRule.id == rule_id).first()
            if not rule:
                return {
                    'success': False,
                    'message': f'槽位规则不存在: {rule_id}'
                }
            
            # 更新字段
            for key, value in kwargs.items():
                if hasattr(rule, key):
                    setattr(rule, key, value)
            rule.updated_at = datetime.now()
            
            session.commit()
            
            return {
                'success': True,
                'message': '槽位规则更新成功',
                'rule': rule.to_dict()
            }
        except re.error as e:
            return {
                'success': False,
                'message': f'正则表达式格式错误: {e}'
            }
        except Exception as e:
            return {
                'success': False,
                'message': f'槽位规则更新失败: {str(e)}'
            }
        finally:
            session.close()
    
    def delete_slot_rule(self, rule_id: int) -> Dict[str, Any]:
        """
        删除槽位规则
        
        Args:
            rule_id: 规则ID
            
        Returns:
            结果字典
        """
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import SlotRule
            
            rule = session.query(SlotRule).filter(SlotRule.id == rule_id).first()
            if not rule:
                return {
                    'success': False,
                    'message': f'槽位规则不存在: {rule_id}'
                }
            
            session.delete(rule)
            session.commit()
            
            return {
                'success': True,
                'message': '槽位规则删除成功'
            }
        except Exception as e:
            return {
                'success': False,
                'message': f'槽位规则删除失败: {str(e)}'
            }
        finally:
            session.close()
    
    def get_slot_rules(self, rule_type: str = None, enabled_only: bool = True) -> List[Dict[str, Any]]:
        """
        获取槽位规则列表
        
        Args:
            rule_type: 规则类型（可选）
            enabled_only: 只获取启用的规则
            
        Returns:
            规则列表
        """
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import SlotRule
            
            query = session.query(SlotRule)
            if rule_type:
                query = query.filter(SlotRule.rule_type == rule_type)
            if enabled_only:
                query = query.filter(SlotRule.enabled == True)
            
            rules = query.all()
            return [rule.to_dict() for rule in rules]
        except Exception as e:
            return []
        finally:
            session.close()
    
    # ==================== 对话状态转移规则管理 ====================
    
    def create_state_rule(self, current_state: str, intent: str,
                         next_state: str, conditions: Dict[str, Any] = None,
                         action: str = None, priority: int = 100,
                         enabled: bool = True) -> Dict[str, Any]:
        """
        创建对话状态转移规则
        
        Args:
            current_state: 当前状态
            intent: 识别的意图
            next_state: 下一个状态
            conditions: 转移条件
            action: 执行的动作
            priority: 优先级
            enabled: 是否启用
            
        Returns:
            结果字典
        """
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import DialogueStateRule
            
            rule = DialogueStateRule(
                current_state=current_state,
                intent=intent,
                conditions=conditions or {},
                next_state=next_state,
                action=action,
                priority=priority,
                enabled=enabled
            )
            session.add(rule)
            session.commit()
            
            return {
                'success': True,
                'message': '状态转移规则创建成功',
                'rule': rule.to_dict()
            }
        except Exception as e:
            return {
                'success': False,
                'message': f'状态转移规则创建失败: {str(e)}'
            }
        finally:
            session.close()
    
    def update_state_rule(self, rule_id: int, **kwargs) -> Dict[str, Any]:
        """
        更新对话状态转移规则
        
        Args:
            rule_id: 规则ID
            **kwargs: 要更新的字段
            
        Returns:
            结果字典
        """
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import DialogueStateRule
            
            rule = session.query(DialogueStateRule).filter(DialogueStateRule.id == rule_id).first()
            if not rule:
                return {
                    'success': False,
                    'message': f'状态转移规则不存在: {rule_id}'
                }
            
            # 更新字段
            for key, value in kwargs.items():
                if hasattr(rule, key):
                    setattr(rule, key, value)
            rule.updated_at = datetime.now()
            
            session.commit()
            
            return {
                'success': True,
                'message': '状态转移规则更新成功',
                'rule': rule.to_dict()
            }
        except Exception as e:
            return {
                'success': False,
                'message': f'状态转移规则更新失败: {str(e)}'
            }
        finally:
            session.close()
    
    def delete_state_rule(self, rule_id: int) -> Dict[str, Any]:
        """
        删除对话状态转移规则
        
        Args:
            rule_id: 规则ID
            
        Returns:
            结果字典
        """
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import DialogueStateRule
            
            rule = session.query(DialogueStateRule).filter(DialogueStateRule.id == rule_id).first()
            if not rule:
                return {
                    'success': False,
                    'message': f'状态转移规则不存在: {rule_id}'
                }
            
            session.delete(rule)
            session.commit()
            
            return {
                'success': True,
                'message': '状态转移规则删除成功'
            }
        except Exception as e:
            return {
                'success': False,
                'message': f'状态转移规则删除失败: {str(e)}'
            }
        finally:
            session.close()
    
    def get_state_rules(self, current_state: str = None, 
                       intent: str = None, enabled_only: bool = True) -> List[Dict[str, Any]]:
        """
        获取对话状态转移规则列表
        
        Args:
            current_state: 当前状态（可选）
            intent: 意图（可选）
            enabled_only: 只获取启用的规则
            
        Returns:
            规则列表
        """
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import DialogueStateRule
            
            query = session.query(DialogueStateRule)
            if current_state:
                query = query.filter(DialogueStateRule.current_state == current_state)
            if intent:
                query = query.filter(DialogueStateRule.intent == intent)
            if enabled_only:
                query = query.filter(DialogueStateRule.enabled == True)
            
            query = query.order_by(DialogueStateRule.priority.asc())
            rules = query.all()
            return [rule.to_dict() for rule in rules]
        except Exception as e:
            return []
        finally:
            session.close()
    
    def get_next_state(self, current_state: str, intent: str,
                      context: Dict[str, Any] = None) -> Optional[Dict[str, Any]]:
        """
        根据当前状态和意图获取下一个状态
        
        Args:
            current_state: 当前状态
            intent: 识别的意图
            context: 上下文信息
            
        Returns:
            匹配的状态转移规则或None
        """
        try:
            rules = self.get_state_rules(current_state, intent)
            
            for rule in rules:
                # 检查条件是否满足
                conditions = rule.get('conditions', {})
                if self._check_conditions(conditions, context or {}):
                    return rule
            
            return None
        except Exception as e:
            return None
    
    def _check_conditions(self, conditions: Dict[str, Any], 
                         context: Dict[str, Any]) -> bool:
        """
        检查条件是否满足
        
        Args:
            conditions: 条件配置
            context: 上下文数据
            
        Returns:
            是否满足条件
        """
        try:
            # 简单的条件检查（可以根据需要扩展）
            for key, value in conditions.items():
                if key not in context:
                    return False
                if context[key] != value:
                    return False
            
            return True
        except Exception:
            return False


# 规则管理器单例
rule_manager = RuleManager()
