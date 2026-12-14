#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
对话日志分析器
提供对话日志的统计分析和可视化功能
"""

from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from collections import defaultdict, Counter
import json
import statistics

from ..data_persistence.extended_database_manager import ExtendedDatabaseManager
class DialogueAnalyzer:
    """对话日志分析器"""
    
    def __init__(self):
        self.db_manager = ExtendedDatabaseManager()
    
    def analyze_dialogue_logs(self, start_time: datetime = None,
                            end_time: datetime = None,
                            user_id: int = None,
                            session_id: str = None) -> Dict[str, Any]:
        """
        分析对话日志
        
        Args:
            start_time: 开始时间
            end_time: 结束时间
            user_id: 用户ID（可选）
            session_id: 会话ID（可选）
            
        Returns:
            分析结果
        """
        session = self.db_manager.get_session()
        try:
            from data_persistence.new_models import DialogueLog
            
            query = session.query(DialogueLog)
            
            if start_time:
                query = query.filter(DialogueLog.created_at >= start_time)
            if end_time:
                query = query.filter(DialogueLog.created_at <= end_time)
            if user_id is not None:
                query = query.filter(DialogueLog.user_id == user_id)
            if session_id:
                query = query.filter(DialogueLog.session_id == session_id)
            
            logs = query.order_by(DialogueLog.created_at.desc()).all()
            
            return self._analyze_logs(logs)
        
        finally:
            session.close()
    
    def _analyze_logs(self, logs: List) -> Dict[str, Any]:
        """分析日志列表"""
        if not logs:
            return {
                'total_count': 0,
                'successful_count': 0,
                'failed_count': 0,
                'intent_distribution': {},
                'failed_intents': {},
                'average_response_time_ms': 0,
                'logs': []
            }
        
        # 基本统计
        total_count = len(logs)
        successful_count = sum(1 for log in logs if log.is_successful)
        failed_count = total_count - successful_count
        
        # 意图分布
        intent_stats = self._analyze_intent_distribution(logs)
        
        # 高频失败意图
        failed_intents = self._analyze_failed_intents(logs)
        
        # 响应时间分析
        response_times = [log.response_time_ms for log in logs if log.response_time_ms]
        avg_response_time = statistics.mean(response_times) if response_times else 0
        
        # 时间分布
        time_distribution = self._analyze_time_distribution(logs)
        
        # 用户分析
        user_analysis = self._analyze_users(logs)
        
        # 错误分析
        error_analysis = self._analyze_errors(logs)
        
        # 性能分析
        performance_analysis = self._analyze_performance(logs)
        
        return {
            'total_count': total_count,
            'successful_count': successful_count,
            'failed_count': failed_count,
            'intent_distribution': intent_stats,
            'failed_intents': failed_intents,
            'average_response_time_ms': avg_response_time,
            'time_distribution': time_distribution,
            'user_analysis': user_analysis,
            'error_analysis': error_analysis,
            'performance_analysis': performance_analysis,
            'logs': [self._log_to_dict(log) for log in logs]
        }
    
    def _analyze_intent_distribution(self, logs: List) -> Dict[str, int]:
        """分析意图分布"""
        intent_counts = defaultdict(int)
        
        for log in logs:
            if log.intent:
                intent_counts[log.intent] += 1
        
        return dict(intent_counts)
    
    def _analyze_failed_intents(self, logs: List) -> Dict[str, Any]:
        """分析失败意图"""
        failed_counts = defaultdict(int)
        failed_details = defaultdict(list)
        
        for log in logs:
            if not log.is_successful and log.intent:
                failed_counts[log.intent] += 1
                failed_details[log.intent].append({
                    'session_id': log.session_id,
                    'user_input': log.user_input,
                    'error_message': log.error_message,
                    'timestamp': log.created_at.isoformat() if log.created_at else None
                })
        
        # 按失败次数排序
        sorted_failures = sorted(failed_counts.items(), key=lambda x: x[1], reverse=True)
        
        return {
            'counts': dict(failed_counts),
            'top_failures': [{'intent': intent, 'count': count} for intent, count in sorted_failures[:10]],
            'details': dict(failed_details)
        }
    
    def _analyze_time_distribution(self, logs: List) -> Dict[str, Any]:
        """分析时间分布"""
        if not logs:
            return {}
        
        # 按小时统计
        hourly_counts = defaultdict(int)
        # 按天统计
        daily_counts = defaultdict(int)
        # 按周统计
        weekly_counts = defaultdict(int)
        
        for log in logs:
            if log.created_at:
                hour = log.created_at.strftime("%Y-%m-%d %H:00")
                day = log.created_at.strftime("%Y-%m-%d")
                week = log.created_at.strftime("%Y-%W")
                
                hourly_counts[hour] += 1
                daily_counts[day] += 1
                weekly_counts[week] += 1
        
        return {
            'hourly': dict(hourly_counts),
            'daily': dict(daily_counts),
            'weekly': dict(weekly_counts)
        }
    
    def _analyze_users(self, logs: List) -> Dict[str, Any]:
        """分析用户数据"""
        user_stats = defaultdict(lambda: {'total': 0, 'successful': 0, 'failed': 0})
        user_intents = defaultdict(lambda: defaultdict(int))
        
        for log in logs:
            if log.user_id:
                user_id = str(log.user_id)
                user_stats[user_id]['total'] += 1
                
                if log.is_successful:
                    user_stats[user_id]['successful'] += 1
                else:
                    user_stats[user_id]['failed'] += 1
                
                if log.intent:
                    user_intents[user_id][log.intent] += 1
        
        # 找出最活跃用户
        sorted_users = sorted(user_stats.items(), key=lambda x: x[1]['total'], reverse=True)
        
        return {
            'total_users': len(user_stats),
            'user_statistics': dict(user_stats),
            'top_users': [{'user_id': uid, 'stats': stats} for uid, stats in sorted_users[:10]],
            'user_intents': {uid: dict(intents) for uid, intents in user_intents.items()}
        }
    
    def _analyze_errors(self, logs: List) -> Dict[str, Any]:
        """分析错误数据"""
        error_counts = defaultdict(int)
        error_details = defaultdict(list)
        
        for log in logs:
            if not log.is_successful and log.error_message:
                # 简化错误消息（取前50个字符）
                error_key = log.error_message[:50]
                error_counts[error_key] += 1
                error_details[error_key].append({
                    'session_id': log.session_id,
                    'user_input': log.user_input,
                    'intent': log.intent,
                    'timestamp': log.created_at.isoformat() if log.created_at else None
                })
        
        # 排序
        sorted_errors = sorted(error_counts.items(), key=lambda x: x[1], reverse=True)
        
        return {
            'total_errors': sum(error_counts.values()),
            'error_counts': dict(error_counts),
            'top_errors': [{'error': error, 'count': count} for error, count in sorted_errors[:20]],
            'error_details': dict(error_details)
        }
    
    def _analyze_performance(self, logs: List) -> Dict[str, Any]:
        """分析性能数据"""
        response_times = [log.response_time_ms for log in logs if log.response_time_ms]
        
        if not response_times:
            return {}
        
        # 响应时间统计
        avg_time = statistics.mean(response_times)
        median_time = statistics.median(response_times)
        min_time = min(response_times)
        max_time = max(response_times)
        
        # 分位数
        sorted_times = sorted(response_times)
        p50 = sorted_times[int(len(sorted_times) * 0.5)]
        p90 = sorted_times[int(len(sorted_times) * 0.9)]
        p95 = sorted_times[int(len(sorted_times) * 0.95)]
        p99 = sorted_times[int(len(sorted_times) * 0.99)]
        
        # 按意图分组
        intent_performance = defaultdict(list)
        for log in logs:
            if log.response_time_ms and log.intent:
                intent_performance[log.intent].append(log.response_time_ms)
        
        intent_stats = {}
        for intent, times in intent_performance.items():
            if times:
                intent_stats[intent] = {
                    'count': len(times),
                    'average': statistics.mean(times),
                    'median': statistics.median(times),
                    'p90': sorted(times)[int(len(times) * 0.9)]
                }
        
        return {
            'response_time_stats': {
                'average': avg_time,
                'median': median_time,
                'min': min_time,
                'max': max_time,
                'p50': p50,
                'p90': p90,
                'p95': p95,
                'p99': p99
            },
            'intent_performance': dict(intent_stats),
            'slow_queries': self._get_slow_queries(logs)
        }
    
    def _get_slow_queries(self, logs: List) -> List[Dict[str, Any]]:
        """获取慢查询（响应时间超过阈值）"""
        threshold = 2000  # 2秒
        slow_queries = []
        
        for log in logs:
            if log.response_time_ms and log.response_time_ms > threshold:
                slow_queries.append({
                    'session_id': log.session_id,
                    'user_input': log.user_input,
                    'intent': log.intent,
                    'response_time_ms': log.response_time_ms,
                    'timestamp': log.created_at.isoformat() if log.created_at else None
                })
        
        # 按响应时间排序
        slow_queries.sort(key=lambda x: x['response_time_ms'], reverse=True)
        
        return slow_queries[:100]  # 只返回前100个
    
    def _log_to_dict(self, log) -> Dict[str, Any]:
        """将日志对象转换为字典"""
        return {
            'id': log.id,
            'session_id': log.session_id,
            'user_id': log.user_id,
            'user_input': log.user_input,
            'intent': log.intent,
            'slots': log.slots or {},
            'state': log.state,
            'confidence': log.confidence,
            'system_response': log.system_response,
            'execution_result': log.execution_result,
            'is_successful': log.is_successful,
            'error_message': log.error_message,
            'response_time_ms': log.response_time_ms,
            'created_at': log.created_at.isoformat() if log.created_at else None
        }
    
    def generate_analytics_report(self, analysis_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        生成分析报告
        
        Args:
            analysis_result: 分析结果
            
        Returns:
            分析报告
        """
        return {
            'report_time': datetime.now().isoformat(),
            'summary': {
                'total_interactions': analysis_result.get('total_count', 0),
                'success_rate': (analysis_result.get('successful_count', 0) / analysis_result.get('total_count', 1) * 100),
                'average_response_time': analysis_result.get('average_response_time_ms', 0),
                'total_users': analysis_result.get('user_analysis', {}).get('total_users', 0)
            },
            'details': analysis_result,
            'recommendations': self._generate_recommendations(analysis_result)
        }
    
    def _generate_recommendations(self, analysis_result: Dict[str, Any]) -> List[str]:
        """生成优化建议"""
        recommendations = []
        
        # 成功率分析
        success_rate = analysis_result.get('successful_count', 0) / analysis_result.get('total_count', 1) * 100
        if success_rate < 80:
            recommendations.append(f"成功率较低（{success_rate:.1f}%），建议优化NLU模型和规则配置")
        
        # 响应时间分析
        avg_response_time = analysis_result.get('average_response_time_ms', 0)
        if avg_response_time > 2000:
            recommendations.append(f"平均响应时间较长（{avg_response_time:.0f}ms），建议优化后端处理逻辑")
        
        # 高频失败意图分析
        failed_intents = analysis_result.get('failed_intents', {})
        if failed_intents.get('top_failures'):
            top_failure = failed_intents['top_failures'][0]
            recommendations.append(f"意图 '{top_failure['intent']}' 失败率较高（{top_failure['count']}次），建议重点优化")
        
        # 慢查询分析
        performance = analysis_result.get('performance_analysis', {})
        slow_queries = performance.get('slow_queries', [])
        if slow_queries:
            recommendations.append(f"发现 {len(slow_queries)} 个慢查询，建议优化数据库查询和算法")
        
        return recommendations
    
    def get_high_frequency_commands(self, logs: List, top_n: int = 10) -> List[Tuple[str, int]]:
        """
        获取高频指令
        
        Args:
            logs: 日志列表
            top_n: 返回前N个
            
        Returns:
            高频指令列表
        """
        command_counts = defaultdict(int)
        
        for log in logs:
            if log.user_input:
                # 简化处理，实际可以更复杂
                command_counts[log.user_input] += 1
        
        # 排序
        sorted_commands = sorted(command_counts.items(), key=lambda x: x[1], reverse=True)
        
        return sorted_commands[:top_n]
    
    def get_command_patterns(self, logs: List) -> List[Dict[str, Any]]:
        """
        获取指令模式
        
        Args:
            logs: 日志列表
            
        Returns:
            指令模式列表
        """
        patterns = []
        
        # 按意图分组
        intent_groups = defaultdict(list)
        for log in logs:
            if log.intent:
                intent_groups[log.intent].append(log.user_input)
        
        for intent, commands in intent_groups.items():
            if commands:
                patterns.append({
                    'intent': intent,
                    'sample_commands': commands[:5],
                    'total_count': len(commands)
                })
        
        return patterns
    
    def export_analytics_report(self, report: Dict[str, Any], filepath: str) -> bool:
        """
        导出分析报告
        
        Args:
            report: 分析报告
            filepath: 文件路径
            
        Returns:
            是否成功
        """
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"导出分析报告失败: {e}")
            return False


# 全局分析器实例
dialogue_analyzer = DialogueAnalyzer()
