#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
扩展数据库管理器
包含新功能模块的数据库操作方法
"""

try:
    from .new_models import (
        ConfirmationRule, IntentRule, SlotRule, DialogueStateRule, 
        DomainDictionary, DictionaryEntry, QuickCommandTemplate, UndoOperation, OfflineCommand,
        RuleTestCase, DialogueLog, SystemSetting, AdminOperationLog
    )
    from .database_manager import DatabaseManager, sanitize_input, validate_id
except ImportError:
    from data_persistence.new_models import (
        ConfirmationRule, IntentRule, SlotRule, DialogueStateRule, 
        DomainDictionary, DictionaryEntry, QuickCommandTemplate, UndoOperation, OfflineCommand,
        RuleTestCase, DialogueLog, SystemSetting, AdminOperationLog
    )
    from data_persistence.database_manager import DatabaseManager, sanitize_input, validate_id
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta


class ExtendedDatabaseManager(DatabaseManager):
    """扩展数据库管理器，支持新功能
    
    继承自 DatabaseManager，共享同一个数据库连接池。
    由于父类已实现单例模式，子类无需额外处理。
    """
    
    def __init__(self):
        # 直接调用父类初始化，父类的单例机制会确保只初始化一次
        super().__init__()
    
    # ==================== 确认规则相关 ====================
    
    def get_confirmation_rule(self, operation_type: str) -> Optional[ConfirmationRule]:
        """获取操作确认规则"""
        session = self.get_session()
        try:
            rule = session.query(ConfirmationRule).filter(
                ConfirmationRule.operation_type == operation_type
            ).first()
            return rule
        finally:
            session.close()
    
    def create_confirmation_rule(self, operation_type: str, enabled: bool = True,
                                message_template: str = None, timeout_seconds: int = 30) -> ConfirmationRule:
        """创建确认规则"""
        session = self.get_session()
        try:
            rule = ConfirmationRule(
                operation_type=operation_type,
                enabled=enabled,
                message_template=message_template or f'请确认是否执行{operation_type}操作？',
                timeout_seconds=timeout_seconds
            )
            session.add(rule)
            session.commit()
            return rule
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    def update_confirmation_rule(self, operation_type: str, **kwargs) -> bool:
        """更新确认规则"""
        session = self.get_session()
        try:
            rule = session.query(ConfirmationRule).filter(
                ConfirmationRule.operation_type == operation_type
            ).first()
            if not rule:
                return False
            
            for key, value in kwargs.items():
                if hasattr(rule, key):
                    setattr(rule, key, value)
            rule.updated_at = datetime.now()
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            return False
        finally:
            session.close()
    
    def get_all_confirmation_rules(self) -> List[ConfirmationRule]:
        """获取所有确认规则"""
        session = self.get_session()
        try:
            rules = session.query(ConfirmationRule).all()
            return rules
        finally:
            session.close()
    
    # ==================== 意图规则相关 ====================
    
    def create_intent_rule(self, name: str, intent_type: str, pattern: str,
                          priority: int = 100, enabled: bool = True,
                          parameters: Dict[str, Any] = None, created_by: str = None) -> IntentRule:
        """创建意图规则"""
        session = self.get_session()
        try:
            rule = IntentRule(
                name=name,
                intent_type=intent_type,
                pattern=pattern,
                priority=priority,
                enabled=enabled,
                parameters=parameters or {},
                created_by=created_by or 'system'
            )
            session.add(rule)
            session.commit()
            return rule
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    def get_intent_rules(self, intent_type: str = None, enabled_only: bool = True) -> List[IntentRule]:
        """获取意图规则"""
        session = self.get_session()
        try:
            query = session.query(IntentRule)
            if intent_type:
                query = query.filter(IntentRule.intent_type == intent_type)
            if enabled_only:
                query = query.filter(IntentRule.enabled == True)
            query = query.order_by(IntentRule.priority.asc())
            return query.all()
        finally:
            session.close()
    
    # ==================== 领域词典相关 ====================
    
    def create_domain_dictionary(self, name: str, dictionary_type: str,
                                content: list, description: str = None,
                                created_by: str = None) -> DomainDictionary:
        """创建领域词典"""
        session = self.get_session()
        try:
            dictionary = DomainDictionary(
                name=name,
                dictionary_type=dictionary_type,
                content=content,
                description=description,
                created_by=created_by or 'system'
            )
            session.add(dictionary)
            session.commit()
            return dictionary
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    def get_domain_dictionaries(self, dictionary_type: str = None, 
                               enabled_only: bool = True) -> List[DomainDictionary]:
        """获取领域词典"""
        session = self.get_session()
        try:
            query = session.query(DomainDictionary)
            if dictionary_type:
                query = query.filter(DomainDictionary.dictionary_type == dictionary_type)
            if enabled_only:
                query = query.filter(DomainDictionary.enabled == True)
            return query.all()
        finally:
            session.close()
    
    def add_dictionary_item(self, dictionary_id: int, item: str) -> bool:
        """添加词典项"""
        session = self.get_session()
        try:
            dictionary = session.query(DomainDictionary).filter(
                DomainDictionary.id == dictionary_id
            ).first()
            if not dictionary:
                return False
            
            if item not in dictionary.content:
                dictionary.content.append(item)
                dictionary.version += 1
                dictionary.updated_at = datetime.now()
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            return False
        finally:
            session.close()
    
    # ==================== 词典条目相关（DictionaryEntry）====================
    
    def create_dictionary_entry(self, word: str, dictionary_type: str,
                                synonyms: str = None, pinyin: str = None,
                                category: str = None, description: str = None,
                                priority: int = 100, enabled: bool = True,
                                created_by: str = None) -> DictionaryEntry:
        """
        创建词典条目（支持同义词）
        
        Args:
            word: 主词条
            dictionary_type: 词典类型 (product, location, unit, action, category)
            synonyms: 同义词列表，用逗号、分号或换行分隔
            pinyin: 拼音缩写
            category: 分类标签（如：query, add, delete, update, move）
            description: 描述说明
            priority: 匹配优先级
            enabled: 是否启用
            created_by: 创建人
            
        Returns:
            DictionaryEntry: 创建的词典条目
        """
        session = self.get_session()
        try:
            entry = DictionaryEntry(
                word=word,
                dictionary_type=dictionary_type,
                synonyms=synonyms,
                pinyin=pinyin,
                category=category,
                description=description,
                priority=priority,
                enabled=enabled,
                created_by=created_by or 'system'
            )
            session.add(entry)
            session.commit()
            return entry
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    def get_dictionary_entries(self, dictionary_type: str = None,
                               enabled_only: bool = True,
                               category: str = None) -> List[DictionaryEntry]:
        """
        获取词典条目列表
        
        Args:
            dictionary_type: 词典类型筛选
            enabled_only: 是否只返回启用的条目
            category: 分类标签筛选
            
        Returns:
            List[DictionaryEntry]: 词典条目列表
        """
        session = self.get_session()
        try:
            query = session.query(DictionaryEntry)
            if dictionary_type:
                query = query.filter(DictionaryEntry.dictionary_type == dictionary_type)
            if enabled_only:
                query = query.filter(DictionaryEntry.enabled == True)
            if category:
                query = query.filter(DictionaryEntry.category == category)
            query = query.order_by(DictionaryEntry.priority.asc())
            return query.all()
        finally:
            session.close()
    
    def get_dictionary_entry_by_id(self, entry_id: int) -> Optional[DictionaryEntry]:
        """根据ID获取词典条目"""
        session = self.get_session()
        try:
            return session.query(DictionaryEntry).filter(
                DictionaryEntry.id == entry_id
            ).first()
        finally:
            session.close()
    
    def update_dictionary_entry(self, entry_id: int, **kwargs) -> bool:
        """
        更新词典条目
        
        Args:
            entry_id: 条目ID
            **kwargs: 要更新的字段
            
        Returns:
            bool: 是否更新成功
        """
        session = self.get_session()
        try:
            entry = session.query(DictionaryEntry).filter(
                DictionaryEntry.id == entry_id
            ).first()
            if not entry:
                return False
            
            for key, value in kwargs.items():
                if hasattr(entry, key):
                    setattr(entry, key, value)
            entry.updated_at = datetime.now()
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            return False
        finally:
            session.close()
    
    def delete_dictionary_entry(self, entry_id: int) -> bool:
        """删除词典条目"""
        session = self.get_session()
        try:
            entry = session.query(DictionaryEntry).filter(
                DictionaryEntry.id == entry_id
            ).first()
            if not entry:
                return False
            
            session.delete(entry)
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            return False
        finally:
            session.close()
    
    def toggle_dictionary_entry_status(self, entry_id: int) -> bool:
        """切换词典条目启用状态"""
        session = self.get_session()
        try:
            entry = session.query(DictionaryEntry).filter(
                DictionaryEntry.id == entry_id
            ).first()
            if not entry:
                return False
            
            entry.enabled = not entry.enabled
            entry.updated_at = datetime.now()
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            return False
        finally:
            session.close()
    
    def search_dictionary_entries(self, keyword: str, 
                                  dictionary_type: str = None) -> List[DictionaryEntry]:
        """
        搜索词典条目
        
        Args:
            keyword: 搜索关键词
            dictionary_type: 词典类型筛选
            
        Returns:
            List[DictionaryEntry]: 匹配的词典条目列表
        """
        session = self.get_session()
        try:
            query = session.query(DictionaryEntry)
            if dictionary_type:
                query = query.filter(DictionaryEntry.dictionary_type == dictionary_type)
            
            # 在主词条和同义词中搜索
            from sqlalchemy import or_
            query = query.filter(or_(
                DictionaryEntry.word.contains(keyword),
                DictionaryEntry.synonyms.contains(keyword)
            ))
            return query.all()
        finally:
            session.close()
    
    # ==================== 快捷指令模板相关 ====================
    
    def create_quick_template(self, name: str, command_text: str,
                             command_type: str, user_id: int,
                             parameters: Dict[str, Any] = None,
                             description: str = None,
                             is_global: bool = False) -> QuickCommandTemplate:
        """创建快捷指令模板"""
        session = self.get_session()
        try:
            template = QuickCommandTemplate(
                name=name,
                command_text=command_text,
                command_type=command_type,
                user_id=user_id,
                parameters=parameters or {},
                description=description,
                is_global=is_global
            )
            session.add(template)
            session.commit()
            return template
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    def get_quick_templates(self, user_id: int = None, 
                           command_type: str = None) -> List[QuickCommandTemplate]:
        """获取快捷指令模板"""
        session = self.get_session()
        try:
            query = session.query(QuickCommandTemplate)
            if user_id is not None:
                query = query.filter(
                    (QuickCommandTemplate.user_id == user_id) |
                    (QuickCommandTemplate.is_global == True)
                )
            if command_type:
                query = query.filter(QuickCommandTemplate.command_type == command_type)
            query = query.order_by(QuickCommandTemplate.usage_count.desc())
            return query.all()
        finally:
            session.close()
    
    # ==================== 撤销操作相关 ====================
    
    def create_undo_operation(self, operation_type: str, operation_data: Dict[str, Any],
                            operation_result: Dict[str, Any], user_id: int,
                            timeout_seconds: int = 300) -> UndoOperation:
        """创建可撤销操作记录"""
        session = self.get_session()
        try:
            undo_op = UndoOperation(
                operation_type=operation_type,
                operation_data=operation_data,
                operation_result=operation_result,
                user_id=user_id,
                expires_at=datetime.now() + timedelta(seconds=timeout_seconds)
            )
            session.add(undo_op)
            session.commit()
            return undo_op
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    def get_undoable_operations(self, user_id: int, limit: int = 10) -> List[UndoOperation]:
        """获取可撤销的操作列表"""
        session = self.get_session()
        try:
            now = datetime.now()
            operations = session.query(UndoOperation).filter(
                UndoOperation.user_id == user_id,
                UndoOperation.is_rolled_back == False,
                UndoOperation.expires_at > now
            ).order_by(UndoOperation.executed_at.desc()).limit(limit).all()
            return operations
        finally:
            session.close()
    
    def get_undo_operation_by_id(self, operation_id: int, user_id: int) -> Optional[UndoOperation]:
        """根据操作 ID 获取可撤销记录（仅允许本人回滚）"""
        session = self.get_session()
        try:
            now = datetime.now()
            return session.query(UndoOperation).filter(
                UndoOperation.id == operation_id,
                UndoOperation.user_id == user_id,
                UndoOperation.is_rolled_back == False,
                UndoOperation.expires_at > now
            ).first()
        finally:
            session.close()

    def mark_operation_rolled_back(self, operation_id: int) -> bool:
        """标记操作已回滚"""
        session = self.get_session()
        try:
            operation = session.query(UndoOperation).filter(
                UndoOperation.id == operation_id
            ).first()
            if operation:
                operation.is_rolled_back = True
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            return False
        finally:
            session.close()
    
    # ==================== 离线指令相关 ====================
    
    def create_offline_command(self, command_text: str, intent: str,
                             slots: Dict[str, Any], user_id: int,
                             session_id: str) -> OfflineCommand:
        """创建离线指令记录"""
        session = self.get_session()
        try:
            cmd = OfflineCommand(
                command_text=command_text,
                intent=intent,
                slots=slots,
                user_id=user_id,
                session_id=session_id
            )
            session.add(cmd)
            session.commit()
            return cmd
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    def get_pending_offline_commands(self, user_id: int = None) -> List[OfflineCommand]:
        """获取待同步的离线指令"""
        session = self.get_session()
        try:
            query = session.query(OfflineCommand).filter(
                OfflineCommand.status == 'pending'
            )
            if user_id is not None:
                query = query.filter(OfflineCommand.user_id == user_id)
            query = query.order_by(OfflineCommand.created_at.asc())
            return query.all()
        finally:
            session.close()
    
    def update_offline_command_status(self, command_id: int, status: str,
                                    error_message: str = None) -> bool:
        """更新离线指令状态"""
        session = self.get_session()
        try:
            cmd = session.query(OfflineCommand).filter(
                OfflineCommand.id == command_id
            ).first()
            if cmd:
                cmd.status = status
                cmd.error_message = error_message
                if status == 'synced':
                    cmd.synced_at = datetime.now()
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            return False
        finally:
            session.close()
    
    # ==================== 系统设置相关 ====================
    
    def get_system_setting(self, key: str) -> Optional[SystemSetting]:
        """获取系统设置"""
        session = self.get_session()
        try:
            setting = session.query(SystemSetting).filter(
                SystemSetting.setting_key == key
            ).first()
            return setting
        finally:
            session.close()
    
    def set_system_setting(self, key: str, value: str, setting_type: str = 'string',
                         category: str = 'general', description: str = None) -> SystemSetting:
        """设置系统配置"""
        session = self.get_session()
        try:
            setting = session.query(SystemSetting).filter(
                SystemSetting.setting_key == key
            ).first()
            
            if setting:
                setting.setting_value = value
                setting.setting_type = setting_type
                setting.category = category
                if description:
                    setting.description = description
                setting.updated_at = datetime.now()
            else:
                setting = SystemSetting(
                    setting_key=key,
                    setting_value=value,
                    setting_type=setting_type,
                    category=category,
                    description=description
                )
                session.add(setting)
            
            session.commit()
            return setting
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    def get_system_settings_by_category(self, category: str) -> List[SystemSetting]:
        """按分类获取系统设置"""
        session = self.get_session()
        try:
            settings = session.query(SystemSetting).filter(
                SystemSetting.category == category
            ).all()
            return settings
        finally:
            session.close()
    
    # ==================== 对话日志相关 ====================
    
    def create_dialogue_log(self, session_id: str, user_id: int,
                          user_input: str, intent: str = None,
                          slots: Dict[str, Any] = None, state: str = None,
                          confidence: float = None, system_response: str = None,
                          execution_result: Dict[str, Any] = None,
                          is_successful: bool = None, error_message: str = None,
                          response_time_ms: int = None) -> DialogueLog:
        """创建对话日志"""
        session = self.get_session()
        try:
            log = DialogueLog(
                session_id=session_id,
                user_id=user_id,
                user_input=user_input,
                intent=intent,
                slots=slots or {},
                state=state,
                confidence=confidence,
                system_response=system_response,
                execution_result=execution_result,
                is_successful=is_successful,
                error_message=error_message,
                response_time_ms=response_time_ms
            )
            session.add(log)
            session.commit()
            return log
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    def analyze_dialogue_logs(self, start_time: datetime = None,
                            end_time: datetime = None,
                            user_id: int = None) -> Dict[str, Any]:
        """分析对话日志"""
        session = self.get_session()
        try:
            query = session.query(DialogueLog)
            
            if start_time:
                query = query.filter(DialogueLog.created_at >= start_time)
            if end_time:
                query = query.filter(DialogueLog.created_at <= end_time)
            if user_id is not None:
                query = query.filter(DialogueLog.user_id == user_id)
            
            logs = query.all()
            
            # 统计分析
            total_count = len(logs)
            successful_count = sum(1 for log in logs if log.is_successful)
            failed_count = total_count - successful_count
            
            # 意图统计
            intent_stats = {}
            for log in logs:
                if log.intent:
                    intent_stats[log.intent] = intent_stats.get(log.intent, 0) + 1
            
            # 高频失败意图
            failed_intents = {}
            for log in logs:
                if not log.is_successful and log.intent:
                    failed_intents[log.intent] = failed_intents.get(log.intent, 0) + 1
            
            # 平均响应时间
            avg_response_time = None
            response_times = [log.response_time_ms for log in logs if log.response_time_ms]
            if response_times:
                avg_response_time = sum(response_times) // len(response_times)
            
            return {
                'total_count': total_count,
                'successful_count': successful_count,
                'failed_count': failed_count,
                'intent_distribution': intent_stats,
                'failed_intents': failed_intents,
                'average_response_time_ms': avg_response_time,
                'logs': [log.to_dict() for log in logs]
            }
        finally:
            session.close()
    
    # ==================== 用户管理相关（个人中心） ====================
    
    def get_user_profile(self, username: str) -> Optional[Dict[str, Any]]:
        """
        获取用户个人信息
        
        Args:
            username: 用户名
            
        Returns:
            用户信息字典（不包含密码）
        """
        session = self.get_session()
        try:
            from data_persistence.database_manager import User
            user = session.query(User).filter(User.username == username).first()
            if not user:
                return None
            
            # 返回不包含密码的信息
            profile = user.to_dict()
            # 添加仓库信息
            if user.last_warehouse_id:
                warehouse = self.get_warehouse_by_id(user.last_warehouse_id)
                if warehouse:
                    profile['last_warehouse_name'] = warehouse.get('name')
            
            return profile
        finally:
            session.close()
    
    def update_user_profile(self, username: str, **kwargs) -> bool:
        """
        更新用户个人信息（不包括密码）
        
        Args:
            username: 用户名
            **kwargs: 要更新的字段（low_stock_threshold, expiry_threshold_days, notes等）
            
        Returns:
            是否成功
        """
        session = self.get_session()
        try:
            from data_persistence.database_manager import User
            user = session.query(User).filter(User.username == username).first()
            if not user:
                return False
            
            # 允许更新的字段
            allowed_fields = ['low_stock_threshold', 'expiry_threshold_days', 'notes', 'last_warehouse_id']
            
            updated = False
            for field, value in kwargs.items():
                if field in allowed_fields and hasattr(user, field):
                    setattr(user, field, value)
                    updated = True
            
            if updated:
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            return False
        finally:
            session.close()
    
    def change_user_password(self, username: str, old_password: str, new_password: str) -> Dict[str, Any]:
        """
        修改用户密码
        
        Args:
            username: 用户名
            old_password: 旧密码
            new_password: 新密码
            
        Returns:
            结果字典
        """
        session = self.get_session()
        try:
            from data_persistence.database_manager import User
            from werkzeug.security import generate_password_hash, check_password_hash
            
            user = session.query(User).filter(User.username == username).first()
            if not user:
                return {
                    'success': False,
                    'message': '用户不存在'
                }
            
            # 验证旧密码
            if not check_password_hash(user.password_hash, old_password):
                return {
                    'success': False,
                    'message': '旧密码不正确'
                }
            
            # 验证新密码强度
            if len(new_password) < 6:
                return {
                    'success': False,
                    'message': '新密码长度不能少于6位'
                }
            
            # 更新密码
            user.password_hash = generate_password_hash(new_password)
            session.commit()
            
            return {
                'success': True,
                'message': '密码修改成功'
            }
        except Exception as e:
            session.rollback()
            return {
                'success': False,
                'message': f'密码修改失败：{str(e)}'
            }
        finally:
            session.close()
    
    def reset_user_password(self, username: str, new_password: str, 
                          reset_by: str = 'system') -> Dict[str, Any]:
        """
        重置用户密码（管理员操作）
        
        Args:
            username: 用户名
            new_password: 新密码
            reset_by: 重置操作人
            
        Returns:
            结果字典
        """
        session = self.get_session()
        try:
            from data_persistence.database_manager import User
            from werkzeug.security import generate_password_hash
            
            user = session.query(User).filter(User.username == username).first()
            if not user:
                return {
                    'success': False,
                    'message': '用户不存在'
                }
            
            # 验证新密码强度
            if len(new_password) < 6:
                return {
                    'success': False,
                    'message': '新密码长度不能少于6位'
                }
            
            # 更新密码
            user.password_hash = generate_password_hash(new_password)
            session.commit()
            
            # 记录操作日志（可选）
            print(f"密码重置：用户 {username} 的密码被 {reset_by} 重置")
            
            return {
                'success': True,
                'message': '密码重置成功'
            }
        except Exception as e:
            session.rollback()
            return {
                'success': False,
                'message': f'密码重置失败：{str(e)}'
            }
        finally:
            session.close()
    
    def get_user_warehouse_info(self, username: str) -> Dict[str, Any]:
        """
        获取用户的仓库信息
        
        Args:
            username: 用户名
            
        Returns:
            仓库信息
        """
        user = self.get_user_by_username(username)
        if not user:
            return {'success': False, 'message': '用户不存在'}
        
        last_warehouse_id = user.get('last_warehouse_id')
        warehouses = self.get_warehouses_by_user(user['id'])
        
        return {
            'success': True,
            'last_warehouse_id': last_warehouse_id,
            'warehouses': warehouses,
            'warehouse_count': len(warehouses)
        }

    # ==================== 管理员操作日志 ====================
    def add_admin_operation_log(self, operation_type: str, operation_category: str,
                                 executed_by: str, executed_by_id: int = None,
                                 operation_detail: str = None, target_id: str = None,
                                 target_name: str = None, result_status: str = 'success',
                                 result_message: str = None, before_data: dict = None,
                                 after_data: dict = None, ip_address: str = None,
                                 user_agent: str = None) -> AdminOperationLog:
        """添加管理员操作日志
        
        Args:
            operation_type: 操作类型（如 user_add, rule_create 等）
            operation_category: 操作类别（user_management, rule_management 等）
            executed_by: 执行人用户名
            executed_by_id: 执行人ID
            operation_detail: 操作详情描述
            target_id: 操作目标ID
            target_name: 操作目标名称
            result_status: 执行结果状态（success/failed）
            result_message: 执行结果消息
            before_data: 操作前数据（用于审计）
            after_data: 操作后数据（用于审计）
            ip_address: IP地址
            user_agent: 用户代理
            
        Returns:
            创建的 AdminOperationLog 对象
        """
        session = self.get_session()
        try:
            log = AdminOperationLog(
                operation_type=operation_type,
                operation_category=operation_category,
                executed_by=executed_by,
                executed_by_id=executed_by_id,
                operation_detail=operation_detail,
                target_id=target_id,
                target_name=target_name,
                result_status=result_status,
                result_message=result_message,
                before_data=before_data,
                after_data=after_data,
                ip_address=ip_address,
                user_agent=user_agent
            )
            session.add(log)
            session.commit()
            session.refresh(log)
            return log
        except Exception as e:
            session.rollback()
            print(f"[管理员操作日志] 记录失败：{e}")
            raise
        finally:
            session.close()
    
    def query_admin_operation_logs(self, operation_category: str = None,
                                    operation_type: str = None, executed_by: str = None,
                                    result_status: str = None, start_date: datetime = None,
                                    end_date: datetime = None, page: int = 1,
                                    page_size: int = 20) -> Dict[str, Any]:
        """查询管理员操作日志（带筛选功能）
        
        Args:
            operation_category: 操作类别筛选
            operation_type: 操作类型筛选
            executed_by: 执行人筛选
            result_status: 结果状态筛选（success/failed）
            start_date: 开始时间
            end_date: 结束时间
            page: 页码
            page_size: 每页数量
            
        Returns:
            包含 logs, total, page, page_size 的字典
        """
        session = self.get_session()
        try:
            query = session.query(AdminOperationLog)
            
            # 应用筛选条件
            if operation_category:
                query = query.filter(AdminOperationLog.operation_category == operation_category)
            if operation_type:
                query = query.filter(AdminOperationLog.operation_type == operation_type)
            if executed_by:
                query = query.filter(AdminOperationLog.executed_by == executed_by)
            if result_status:
                query = query.filter(AdminOperationLog.result_status == result_status)
            if start_date:
                query = query.filter(AdminOperationLog.created_at >= start_date)
            if end_date:
                query = query.filter(AdminOperationLog.created_at <= end_date)
            
            # 获取总数
            total = query.count()
            
            # 按时间倒序排序并分页
            logs = query.order_by(AdminOperationLog.created_at.desc()) \
                        .offset((page - 1) * page_size) \
                        .limit(page_size) \
                        .all()
            
            return {
                'logs': [log.to_dict() for log in logs],
                'total': total,
                'page': page,
                'page_size': page_size,
                'total_pages': (total + page_size - 1) // page_size
            }
        finally:
            session.close()
    
    def get_admin_operation_log_categories(self) -> List[str]:
        """获取所有操作类别列表"""
        session = self.get_session()
        try:
            categories = session.query(AdminOperationLog.operation_category) \
                               .distinct() \
                               .all()
            return [c[0] for c in categories if c[0]]
        finally:
            session.close()
    
    def get_admin_operation_log_types(self, category: str = None) -> List[str]:
        """获取操作类型列表
        
        Args:
            category: 操作类别筛选
        """
        session = self.get_session()
        try:
            query = session.query(AdminOperationLog.operation_type).distinct()
            if category:
                query = query.filter(AdminOperationLog.operation_category == category)
            types = query.all()
            return [t[0] for t in types if t[0]]
        finally:
            session.close()
    
    def get_admin_operation_log_operators(self) -> List[str]:
        """获取所有操作人列表"""
        session = self.get_session()
        try:
            operators = session.query(AdminOperationLog.executed_by) \
                              .distinct() \
                              .order_by(AdminOperationLog.executed_by) \
                              .all()
            return [o[0] for o in operators if o[0]]
        finally:
            session.close()
