#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
对话日志分析面板
提供对话日志的可视化分析界面
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from datetime import datetime, timedelta
import json
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from ..analytics.dialogue_analyzer import dialogue_analyzer
class DialogueAnalyticsPanel:
    """对话日志分析面板"""
    
    def __init__(self, parent):
        self.parent = parent
        self.setup_ui()
    
    def setup_ui(self):
        """设置UI界面"""
        # 顶部工具栏
        toolbar = ttk.Frame(self.parent)
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        # 时间范围选择
        ttk.Label(toolbar, text="时间范围:").pack(side=tk.LEFT, padx=5)
        self.time_range_var = tk.StringVar(value="今天")
        time_ranges = ["今天", "昨天", "最近7天", "最近30天", "自定义"]
        ttk.Combobox(toolbar, textvariable=self.time_range_var, values=time_ranges, width=12, 
                    state='readonly').pack(side=tk.LEFT, padx=5)
        
        # 自定义时间（当选择自定义时显示）
        self.custom_time_frame = ttk.Frame(toolbar)
        
        # 开始时间
        ttk.Label(self.custom_time_frame, text="开始:").pack(side=tk.LEFT, padx=2)
        self.start_time_var = tk.StringVar(value=(datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"))
        ttk.Entry(self.custom_time_frame, textvariable=self.start_time_var, width=12).pack(side=tk.LEFT, padx=2)
        
        # 结束时间
        ttk.Label(self.custom_time_frame, text="结束:").pack(side=tk.LEFT, padx=2)
        self.end_time_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        ttk.Entry(self.custom_time_frame, textvariable=self.end_time_var, width=12).pack(side=tk.LEFT, padx=2)
        
        ttk.Button(toolbar, text="分析", command=self.run_analysis).pack(side=tk.LEFT, padx=10)
        ttk.Button(toolbar, text="导出报告", command=self.export_report).pack(side=tk.LEFT, padx=5)
        
        # 主框架（标签页）
        self.notebook = ttk.Notebook(self.parent)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 概览页
        self.overview_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.overview_frame, text="分析概览")
        self.setup_overview(self.overview_frame)
        
        # 意图分析页
        self.intent_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.intent_frame, text="意图分析")
        self.setup_intent_analysis(self.intent_frame)
        
        # 性能分析页
        self.performance_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.performance_frame, text="性能分析")
        self.setup_performance_analysis(self.performance_frame)
        
        # 用户分析页
        self.user_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.user_frame, text="用户分析")
        self.setup_user_analysis(self.user_frame)
        
        # 错误分析页
        self.error_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.error_frame, text="错误分析")
        self.setup_error_analysis(self.error_frame)
    
    def setup_overview(self, parent):
        """设置概览页面"""
        # 关键指标
        metrics_frame = ttk.LabelFrame(parent, text="关键指标", padding="10")
        metrics_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.total_interactions_var = tk.StringVar(value="0")
        self.success_rate_var = tk.StringVar(value="0%")
        self.avg_response_var = tk.StringVar(value="0ms")
        self.total_users_var = tk.StringVar(value="0")
        
        row1 = ttk.Frame(metrics_frame)
        row1.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(row1, text="总交互数:", width=15).pack(side=tk.LEFT)
        ttk.Label(row1, textvariable=self.total_interactions_var, font=('Arial', 16, 'bold')).pack(side=tk.LEFT, padx=10)
        
        ttk.Label(row1, text="成功率:", width=15).pack(side=tk.LEFT, padx=(30, 0))
        ttk.Label(row1, textvariable=self.success_rate_var, font=('Arial', 16, 'bold'), foreground="green").pack(side=tk.LEFT, padx=10)
        
        row2 = ttk.Frame(metrics_frame)
        row2.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(row2, text="平均响应:", width=15).pack(side=tk.LEFT)
        ttk.Label(row2, textvariable=self.avg_response_var, font=('Arial', 16, 'bold')).pack(side=tk.LEFT, padx=10)
        
        ttk.Label(row2, text="用户数:", width=15).pack(side=tk.LEFT, padx=(30, 0))
        ttk.Label(row2, textvariable=self.total_users_var, font=('Arial', 16, 'bold')).pack(side=tk.LEFT, padx=10)
        
        # 趋势图区域（简化版，用文本展示）
        trend_frame = ttk.LabelFrame(parent, text="时间趋势", padding="10")
        trend_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.trend_text = scrolledtext.ScrolledText(trend_frame, height=10)
        self.trend_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 建议区域
        rec_frame = ttk.LabelFrame(parent, text="优化建议", padding="10")
        rec_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.rec_text = scrolledtext.ScrolledText(rec_frame, height=6)
        self.rec_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
    
    def setup_intent_analysis(self, parent):
        """设置意图分析页面"""
        # 意图分布
        dist_frame = ttk.LabelFrame(parent, text="意图分布", padding="10")
        dist_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.intent_tree = ttk.Treeview(dist_frame, columns=("意图", "次数", "占比"), show="headings", height=15)
        self.intent_tree.heading("意图", text="意图")
        self.intent_tree.heading("次数", text="次数")
        self.intent_tree.heading("占比", text="占比")
        self.intent_tree.column("意图", width=150)
        self.intent_tree.column("次数", width=80)
        self.intent_tree.column("占比", width=80)
        
        scroll = ttk.Scrollbar(dist_frame, orient=tk.VERTICAL, command=self.intent_tree.yview)
        self.intent_tree.configure(yscrollcommand=scroll.set)
        self.intent_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        # 失败意图
        fail_frame = ttk.LabelFrame(parent, text="高频失败意图", padding="10")
        fail_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.fail_intent_tree = ttk.Treeview(fail_frame, columns=("意图", "失败次数"), show="headings", height=10)
        self.fail_intent_tree.heading("意图", text="意图")
        self.fail_intent_tree.heading("失败次数", text="失败次数")
        self.fail_intent_tree.column("意图", width=150)
        self.fail_intent_tree.column("失败次数", width=100)
        
        scroll2 = ttk.Scrollbar(fail_frame, orient=tk.VERTICAL, command=self.fail_intent_tree.yview)
        self.fail_intent_tree.configure(yscrollcommand=scroll2.set)
        self.fail_intent_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll2.pack(side=tk.RIGHT, fill=tk.Y)
    
    def setup_performance_analysis(self, parent):
        """设置性能分析页面"""
        # 响应时间统计
        stats_frame = ttk.LabelFrame(parent, text="响应时间统计", padding="10")
        stats_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.avg_time_var = tk.StringVar(value="0ms")
        self.median_time_var = tk.StringVar(value="0ms")
        self.p90_time_var = tk.StringVar(value="0ms")
        self.p99_time_var = tk.StringVar(value="0ms")
        
        row = ttk.Frame(stats_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(row, text="平均值:", width=15).pack(side=tk.LEFT)
        ttk.Label(row, textvariable=self.avg_time_var, font=('Arial', 14, 'bold')).pack(side=tk.LEFT, padx=10)
        
        ttk.Label(row, text="中位数:", width=15).pack(side=tk.LEFT, padx=(30, 0))
        ttk.Label(row, textvariable=self.median_time_var, font=('Arial', 14, 'bold')).pack(side=tk.LEFT, padx=10)
        
        row2 = ttk.Frame(stats_frame)
        row2.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(row2, text="90分位:", width=15).pack(side=tk.LEFT)
        ttk.Label(row2, textvariable=self.p90_time_var, font=('Arial', 14, 'bold')).pack(side=tk.LEFT, padx=10)
        
        ttk.Label(row2, text="99分位:", width=15).pack(side=tk.LEFT, padx=(30, 0))
        ttk.Label(row2, textvariable=self.p99_time_var, font=('Arial', 14, 'bold')).pack(side=tk.LEFT, padx=10)
        
        # 慢查询
        slow_frame = ttk.LabelFrame(parent, text="慢查询（>2秒）", padding="10")
        slow_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.slow_query_tree = ttk.Treeview(slow_frame, columns=("指令", "响应时间", "时间"), show="headings", height=10)
        self.slow_query_tree.heading("指令", text="指令")
        self.slow_query_tree.heading("响应时间", text="响应时间")
        self.slow_query_tree.heading("时间", text="时间")
        self.slow_query_tree.column("指令", width=200)
        self.slow_query_tree.column("响应时间", width=100)
        self.slow_query_tree.column("时间", width=150)
        
        scroll = ttk.Scrollbar(slow_frame, orient=tk.VERTICAL, command=self.slow_query_tree.yview)
        self.slow_query_tree.configure(yscrollcommand=scroll.set)
        self.slow_query_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
    
    def setup_user_analysis(self, parent):
        """设置用户分析页面"""
        # 用户统计
        user_frame = ttk.LabelFrame(parent, text="用户统计", padding="10")
        user_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.user_tree = ttk.Treeview(user_frame, columns=("用户", "总交互", "成功", "失败", "成功率"), show="headings", height=15)
        self.user_tree.heading("用户", text="用户")
        self.user_tree.heading("总交互", text="总交互")
        self.user_tree.heading("成功", text="成功")
        self.user_tree.heading("失败", text="失败")
        self.user_tree.heading("成功率", text="成功率")
        self.user_tree.column("用户", width=100)
        self.user_tree.column("总交互", width=80)
        self.user_tree.column("成功", width=80)
        self.user_tree.column("失败", width=80)
        self.user_tree.column("成功率", width=80)
        
        scroll = ttk.Scrollbar(user_frame, orient=tk.VERTICAL, command=self.user_tree.yview)
        self.user_tree.configure(yscrollcommand=scroll.set)
        self.user_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
    
    def setup_error_analysis(self, parent):
        """设置错误分析页面"""
        # 错误统计
        error_frame = ttk.LabelFrame(parent, text="错误统计", padding="10")
        error_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.error_tree = ttk.Treeview(error_frame, columns=("错误", "次数"), show="headings", height=15)
        self.error_tree.heading("错误", text="错误")
        self.error_tree.heading("次数", text="次数")
        self.error_tree.column("错误", width=400)
        self.error_tree.column("次数", width=80)
        
        scroll = ttk.Scrollbar(error_frame, orient=tk.VERTICAL, command=self.error_tree.yview)
        self.error_tree.configure(yscrollcommand=scroll.set)
        self.error_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
    
    def run_analysis(self):
        """运行分析"""
        try:
            # 获取时间范围
            time_range = self.time_range_var.get()
            
            if time_range == "今天":
                start_time = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                end_time = datetime.now()
            elif time_range == "昨天":
                start_time = (datetime.now() - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
                end_time = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            elif time_range == "最近7天":
                start_time = datetime.now() - timedelta(days=7)
                end_time = datetime.now()
            elif time_range == "最近30天":
                start_time = datetime.now() - timedelta(days=30)
                end_time = datetime.now()
            else:  # 自定义
                start_time = datetime.strptime(self.start_time_var.get(), "%Y-%m-%d")
                end_time = datetime.strptime(self.end_time_var.get(), "%Y-%m-%d") + timedelta(days=1)
            
            # 运行分析
            result = dialogue_analyzer.analyze_dialogue_logs(
                start_time=start_time,
                end_time=end_time
            )
            
            # 更新UI
            self.update_overview(result)
            self.update_intent_analysis(result)
            self.update_performance_analysis(result)
            self.update_user_analysis(result)
            self.update_error_analysis(result)
            
            # 保存结果供导出使用
            self.current_result = result
            
            messagebox.showinfo("成功", "分析完成！")
        
        except Exception as e:
            messagebox.showerror("错误", f"分析失败: {e}")
    
    def update_overview(self, result):
        """更新概览"""
        # 关键指标
        self.total_interactions_var.set(str(result.get('total_count', 0)))
        
        success_rate = result.get('successful_count', 0) / result.get('total_count', 1) * 100
        self.success_rate_var.set(f"{success_rate:.1f}%")
        
        self.avg_response_var.set(f"{result.get('average_response_time_ms', 0):.0f}ms")
        self.total_users_var.set(str(result.get('user_analysis', {}).get('total_users', 0)))
        
        # 时间趋势
        self.trend_text.config(state=tk.NORMAL)
        self.trend_text.delete(1.0, tk.END)
        time_dist = result.get('time_distribution', {})
        daily = time_dist.get('daily', {})
        for day, count in sorted(daily.items())[-7:]:  # 最近7天
            self.trend_text.insert(tk.END, f"{day}: {count} 次交互\n")
        self.trend_text.config(state=tk.DISABLED)
        
        # 建议
        self.rec_text.config(state=tk.NORMAL)
        self.rec_text.delete(1.0, tk.END)
        recommendations = result.get('error_analysis', {}).get('recommendations', [])
        for i, rec in enumerate(recommendations[:5], 1):
            self.rec_text.insert(tk.END, f"{i}. {rec}\n")
        self.rec_text.config(state=tk.DISABLED)
    
    def update_intent_analysis(self, result):
        """更新意图分析"""
        # 清空现有数据
        for item in self.intent_tree.get_children():
            self.intent_tree.delete(item)
        
        # 意图分布
        intent_stats = result.get('intent_distribution', {})
        total = sum(intent_stats.values())
        for intent, count in sorted(intent_stats.items(), key=lambda x: x[1], reverse=True):
            percentage = (count / total * 100) if total > 0 else 0
            self.intent_tree.insert("", tk.END, values=(intent, count, f"{percentage:.1f}%"))
        
        # 失败意图
        for item in self.fail_intent_tree.get_children():
            self.fail_intent_tree.delete(item)
        
        failed_intents = result.get('failed_intents', {})
        top_failures = failed_intents.get('top_failures', [])
        for failure in top_failures:
            self.fail_intent_tree.insert("", tk.END, values=(failure['intent'], failure['count']))
    
    def update_performance_analysis(self, result):
        """更新性能分析"""
        performance = result.get('performance_analysis', {})
        
        if 'response_time_stats' in performance:
            stats = performance['response_time_stats']
            self.avg_time_var.set(f"{stats.get('average', 0):.0f}ms")
            self.median_time_var.set(f"{stats.get('median', 0):.0f}ms")
            self.p90_time_var.set(f"{stats.get('p90', 0):.0f}ms")
            self.p99_time_var.set(f"{stats.get('p99', 0):.0f}ms")
        
        # 慢查询
        for item in self.slow_query_tree.get_children():
            self.slow_query_tree.delete(item)
        
        slow_queries = performance.get('slow_queries', [])
        for query in slow_queries[:50]:  # 只显示前50个
            self.slow_query_tree.insert("", tk.END, values=(
                query.get('user_input', '')[:50],
                f"{query.get('response_time_ms', 0):.0f}ms",
                query.get('timestamp', '')[:19]
            ))
    
    def update_user_analysis(self, result):
        """更新用户分析"""
        for item in self.user_tree.get_children():
            self.user_tree.delete(item)
        
        user_analysis = result.get('user_analysis', {})
        user_stats = user_analysis.get('user_statistics', {})
        
        for user_id, stats in sorted(user_stats.items(), key=lambda x: x[1]['total'], reverse=True)[:50]:
            success_rate = stats['successful'] / stats['total'] * 100 if stats['total'] > 0 else 0
            self.user_tree.insert("", tk.END, values=(
                user_id,
                stats['total'],
                stats['successful'],
                stats['failed'],
                f"{success_rate:.1f}%"
            ))
    
    def update_error_analysis(self, result):
        """更新错误分析"""
        for item in self.error_tree.get_children():
            self.error_tree.delete(item)
        
        error_analysis = result.get('error_analysis', {})
        error_counts = error_analysis.get('error_counts', {})
        top_errors = error_analysis.get('top_errors', [])
        
        for error, count in top_errors[:50]:
            self.error_tree.insert("", tk.END, values=(
                error[:100] + "..." if len(error) > 100 else error,
                count
            ))
    
    def export_report(self):
        """导出分析报告"""
        if not hasattr(self, 'current_result'):
            messagebox.showwarning("警告", "请先运行分析")
            return
        
        try:
            from tkinter import filedialog
            filepath = filedialog.asksaveasfilename(
                defaultextension=".json",
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
            )
            
            if not filepath:
                return
            
            # 生成完整报告
            report = dialogue_analyzer.generate_analytics_report(self.current_result)
            
            if dialogue_analyzer.export_analytics_report(report, filepath):
                messagebox.showinfo("成功", f"分析报告已导出到:\n{filepath}")
            else:
                messagebox.showerror("错误", "导出失败")
        
        except Exception as e:
            messagebox.showerror("错误", f"导出失败: {e}")


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    root.title("对话日志分析")
    root.geometry("1400x900")
    
    analytics_panel = DialogueAnalyticsPanel(root)
    
    root.mainloop()
