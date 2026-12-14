#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
对话状态监控器
实时监控和记录对话状态变化
"""

try:
    from .dialogue_state_machine import DialogueState, DialogueStateEnum
    from ..data_persistence.extended_database_manager import ExtendedDatabaseManager
except ImportError:
    from dialog_management.dialogue_state_machine import DialogueState, DialogueStateEnum
    from data_persistence.extended_database_manager import ExtendedDatabaseManager
from datetime import datetime
from typing import Dict, Any, List, Optional
import json
import threading


class DialogueStateMonitor:
    """对话状态监控器"""
    
    def __init__(self):
        self._db_manager = None
        self.active_sessions = {}  # session_id -> DialogueState
        self.state_history = {}  # session_id -> 状态历史
        self.lock = threading.Lock()
        self.max_history_per_session = 100
    
    @property
    def db_manager(self):
        """延迟初始化数据库管理器"""
        if self._db_manager is None:
            self._db_manager = ExtendedDatabaseManager()
        return self._db_manager
    
    def create_session(self, session_id: str, user_id: int = None, 
                      user_name: str = None) -> DialogueState:
        """
        创建新的对话会话
        
        Args:
            session_id: 会话ID
            user_id: 用户ID
            user_name: 用户名
            
        Returns:
            对话状态对象
        """
        with self.lock:
            # 创建新的对话状态
            state = DialogueState()
            state.dialog_start_time = datetime.now()
            state.current_warehouse_id = 1  # 默认仓库
            
            # 保存用户信息到状态对象
            state.user_id = user_id
            state.user_name = user_name
            
            # 保存会话
            self.active_sessions[session_id] = state
            
            # 初始化历史记录
            self.state_history[session_id] = []
            
            # 记录初始状态
            self._record_state_change(
                session_id=session_id,
                old_state=None,
                new_state=state.current_state.value,
                event="session_created",
                context={
                    'user_id': user_id,
                    'user_name': user_name,
                    'timestamp': datetime.now().isoformat()
                }
            )
            
            return state
    
    def get_session_state(self, session_id: str) -> Optional[DialogueState]:
        """
        获取会话的当前状态
        
        Args:
            session_id: 会话ID
            
        Returns:
            对话状态对象或None
        """
        with self.lock:
            return self.active_sessions.get(session_id)
    
    def update_session_state(self, session_id: str, 
                           new_state: DialogueStateEnum,
                           event: str = "state_update",
                           context: Dict[str, Any] = None) -> bool:
        """
        更新会话状态
        
        Args:
            session_id: 会话ID
            new_state: 新状态
            event: 触发事件
            context: 上下文信息
            
        Returns:
            是否成功
        """
        with self.lock:
            if session_id not in self.active_sessions:
                return False
            
            state = self.active_sessions[session_id]
            old_state = state.current_state
            
            # 更新状态
            state.current_state = new_state
            
            # 记录状态变化
            self._record_state_change(
                session_id=session_id,
                old_state=old_state.value,
                new_state=new_state.value,
                event=event,
                context=context or {}
            )
            
            # 检查是否需要保存到数据库
            if event in ['intent_recognized', 'operation_executed', 'error_occurred']:
                self._save_state_snapshot(session_id)
            
            return True
    
    def update_session_data(self, session_id: str, 
                          data: Dict[str, Any]) -> bool:
        """
        更新会话数据
        
        Args:
            session_id: 会话ID
            data: 要更新的数据字典
            
        Returns:
            是否成功
        """
        with self.lock:
            if session_id not in self.active_sessions:
                return False
            
            state = self.active_sessions[session_id]
            
            # 更新各个字段
            if 'current_intent' in data:
                state.current_intent = data['current_intent']
            
            if 'filled_slots' in data:
                state.filled_slots.update(data['filled_slots'])
            
            if 'recent_entities' in data:
                state.recent_entities = data['recent_entities']
            
            if 'task_context' in data:
                state.task_context.update(data['task_context'])
            
            if 'scene_context' in data:
                state.scene_context = data['scene_context']
            
            if 'ambiguity_state' in data:
                state.ambiguity_state = data['ambiguity_state']
            
            if 'pending_confirm' in data:
                state.pending_confirm = data['pending_confirm']
            
            # 记录状态快照
            self._record_state_change(
                session_id=session_id,
                old_state=state.current_state.value,
                new_state=state.current_state.value,
                event="data_update",
                context=data
            )
            
            return True
    
    def add_dialogue_turn(self, session_id: str, 
                         user_input: str,
                         system_response: str,
                         intent: str = None,
                         confidence: float = None) -> bool:
        """
        添加对话轮次
        
        Args:
            session_id: 会话ID
            user_input: 用户输入
            system_response: 系统回复
            intent: 识别的意图
            confidence: 置信度
            
        Returns:
            是否成功
        """
        with self.lock:
            if session_id not in self.active_sessions:
                return False
            
            state = self.active_sessions[session_id]
            
            # 添加对话历史
            turn = {
                'timestamp': datetime.now().isoformat(),
                'user_input': user_input,
                'system_response': system_response,
                'intent': intent,
                'confidence': confidence,
                'state': state.current_state.value,
                'filled_slots': state.filled_slots.copy()
            }
            
            state.dialog_history.append(turn)
            state.dialog_turn_count += 1
            state.last_user_input = user_input
            
            # 限制历史长度
            if len(state.dialog_history) > state.max_history_length:
                state.dialog_history.pop(0)
            
            # 记录对话轮次
            self._record_state_change(
                session_id=session_id,
                old_state=state.current_state.value,
                new_state=state.current_state.value,
                event="dialogue_turn",
                context=turn
            )
            
            return True
    
    def get_session_stats(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        获取会话统计信息
        
        Args:
            session_id: 会话ID
            
        Returns:
            统计信息字典
        """
        with self.lock:
            if session_id not in self.active_sessions:
                return None
            
            state = self.active_sessions[session_id]
            history = self.state_history.get(session_id, [])
            
            # 计算状态分布
            state_distribution = {}
            for record in history:
                state_name = record['new_state']
                state_distribution[state_name] = state_distribution.get(state_name, 0) + 1
            
            # 获取对话时长
            duration = 0
            if state.dialog_start_time:
                duration = (datetime.now() - state.dialog_start_time).total_seconds()
            
            return {
                'session_id': session_id,
                'username': state.user_name,
                'user_name': state.user_name,
                'user_id': state.user_id,
                'current_state': state.current_state.value,
                'current_intent': state.current_intent,
                'dialog_turn_count': state.dialog_turn_count,
                'duration_seconds': int(duration),
                'state_distribution': state_distribution,
                'filled_slots_count': len(state.filled_slots),
                'has_pending_confirm': state.pending_confirm,
                'scene_context': state.scene_context,
                'ambiguity_state': state.ambiguity_state is not None
            }
    
    def get_active_sessions(self) -> List[Dict[str, Any]]:
        """
        获取所有活跃的会话
        
        Returns:
            会话列表
        """
        with self.lock:
            sessions = []
            for session_id, state in self.active_sessions.items():
                stats = self.get_session_stats(session_id)
                if stats:
                    sessions.append(stats)
            return sessions
    
    def end_session(self, session_id: str, 
                   reason: str = "user_ended") -> bool:
        """
        结束会话
        
        Args:
            session_id: 会话ID
            reason: 结束原因
            
        Returns:
            是否成功
        """
        with self.lock:
            if session_id not in self.active_sessions:
                return False
            
            # 记录结束状态
            self._record_state_change(
                session_id=session_id,
                old_state=self.active_sessions[session_id].current_state.value,
                new_state="ENDED",
                event="session_ended",
                context={'reason': reason}
            )
            
            # 保存最终快照
            self._save_state_snapshot(session_id)
            
            # 从活跃会话中移除
            if session_id in self.active_sessions:
                del self.active_sessions[session_id]
            
            return True
    
    def _record_state_change(self, session_id: str, 
                           old_state: str, 
                           new_state: str,
                           event: str,
                           context: Dict[str, Any]):
        """
        记录状态变化
        
        Args:
            session_id: 会话ID
            old_state: 旧状态
            new_state: 新状态
            event: 触发事件
            context: 上下文
        """
        if session_id not in self.state_history:
            self.state_history[session_id] = []
        
        record = {
            'timestamp': datetime.now().isoformat(),
            'old_state': old_state,
            'new_state': new_state,
            'event': event,
            'context': context
        }
        
        self.state_history[session_id].append(record)
        
        # 限制历史长度
        if len(self.state_history[session_id]) > self.max_history_per_session:
            self.state_history[session_id].pop(0)
    
    def _save_state_snapshot(self, session_id: str):
        """
        保存状态快照到数据库
        
        Args:
            session_id: 会话ID
        """
        try:
            if session_id not in self.active_sessions:
                return
            
            state = self.active_sessions[session_id]
            
            # 保存对话日志
            self.db_manager.create_dialogue_log(
                session_id=session_id,
                user_id=1,  # 需要从状态中获取实际用户ID
                user_input=state.last_user_input or "",
                intent=state.current_intent,
                slots=state.filled_slots,
                state=state.current_state.value,
                system_response="状态快照",
                is_successful=True,
                response_time_ms=0
            )
        
        except Exception as e:
            print(f"保存状态快照失败: {e}")
    
    def get_state_history(self, session_id: str, 
                         limit: int = 50) -> List[Dict[str, Any]]:
        """
        获取状态历史
        
        Args:
            session_id: 会话ID
            limit: 最大记录数
            
        Returns:
            状态历史列表
        """
        with self.lock:
            if session_id not in self.state_history:
                return []
            
            history = self.state_history[session_id]
            return history[-limit:] if limit > 0 else history
    
    def get_recent_transitions(self, session_id: str, 
                              state: str = None,
                              limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取最近的状态转移
        
        Args:
            session_id: 会话ID
            state: 特定状态（可选）
            limit: 最大记录数
            
        Returns:
            状态转移列表
        """
        history = self.get_state_history(session_id)
        
        if state:
            # 过滤特定状态
            transitions = [record for record in history 
                          if record['new_state'] == state or record['old_state'] == state]
        else:
            transitions = history
        
        return transitions[-limit:] if limit > 0 else transitions
    
    def get_current_filled_slots(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        获取当前填充的槽位
        
        Args:
            session_id: 会话ID
            
        Returns:
            槽位字典或None
        """
        with self.lock:
            if session_id not in self.active_sessions:
                return None
            
            return self.active_sessions[session_id].filled_slots.copy()
    
    def get_session_context(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        获取完整的会话上下文
        
        Args:
            session_id: 会话ID
            
        Returns:
            上下文字典
        """
        with self.lock:
            if session_id not in self.active_sessions:
                return None
            
            state = self.active_sessions[session_id]
            
            return {
                'session_id': session_id,
                'current_state': state.current_state.value,
                'current_intent': state.current_intent,
                'filled_slots': state.filled_slots.copy(),
                'recent_entities': state.recent_entities.copy(),
                'task_context': state.task_context.copy(),
                'scene_context': state.scene_context,
                'dialog_turn_count': state.dialog_turn_count,
                'pending_confirm': state.pending_confirm,
                'context_chain': state.context_chain[-10:],  # 最近10条操作链
                'dialog_history': state.dialog_history[-5:],  # 最近5轮对话
                'last_user_input': state.last_user_input,
                'ambiguity_state': state.ambiguity_state
            }
    
    def export_session_data(self, session_id: str, 
                          filepath: str) -> Dict[str, Any]:
        """
        导出会话数据
        
        Args:
            session_id: 会话ID
            filepath: 导出文件路径
            
        Returns:
            结果字典
        """
        try:
            context = self.get_session_context(session_id)
            history = self.get_state_history(session_id)
            stats = self.get_session_stats(session_id)
            
            if not context:
                return {
                    'success': False,
                    'message': '会话不存在或已结束'
                }
            
            # 构建导出数据
            export_data = {
                'session_info': {
                    'session_id': session_id,
                    'export_time': datetime.now().isoformat(),
                    'stats': stats
                },
                'context': context,
                'state_history': history,
                'dialog_history': context.get('dialog_history', [])
            }
            
            # 保存到文件
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, ensure_ascii=False, indent=2)
            
            return {
                'success': True,
                'message': f'会话数据已导出到: {filepath}'
            }
        
        except Exception as e:
            return {
                'success': False,
                'message': f'导出失败: {str(e)}'
            }
    
    def cleanup_expired_sessions(self, max_idle_minutes: int = 30) -> int:
        """
        清理过期的会话
        
        Args:
            max_idle_minutes: 最大空闲时间（分钟）
            
        Returns:
            清理的会话数量
        """
        with self.lock:
            expired_sessions = []
            current_time = datetime.now()
            
            for session_id, state in self.active_sessions.items():
                if state.is_dialog_expired():
                    expired_sessions.append(session_id)
                elif state.dialog_start_time:
                    # 检查空闲时间
                    idle_time = (current_time - state.dialog_start_time).total_seconds() / 60
                    if idle_time > max_idle_minutes:
                        expired_sessions.append(session_id)
            
            # 结束过期会话
            for session_id in expired_sessions:
                self.end_session(session_id, reason="timeout")
            
            return len(expired_sessions)


# 状态监控器单例
state_monitor = DialogueStateMonitor()
