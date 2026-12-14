#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
状态监控面板
实时显示对话状态信息
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import json
import time
from datetime import datetime
import threading

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from ..dialog_management.state_monitor import state_monitor
class StateMonitorPanel:
    """状态监控面板"""
    
    def __init__(self, parent):
        self.parent = parent
        self.update_interval = 1000  # 更新间隔（毫秒）
        self.is_monitoring = False
        self.current_session_id = None
        self.setup_ui()
        self.start_monitoring()
    
    def setup_ui(self):
        """设置UI界面"""
        # 会话选择框架
        session_frame = ttk.LabelFrame(self.parent, text="会话管理", padding="10")
        session_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 会话选择
        row = ttk.Frame(session_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(row, text="当前会话:").pack(side=tk.LEFT)
        self.session_var = tk.StringVar(value="选择或输入会话ID")
        self.session_combo = ttk.Combobox(row, textvariable=self.session_var, width=40)
        self.session_combo.pack(side=tk.LEFT, padx=5)
        
        ttk.Button(row, text="刷新会话列表", command=self.refresh_session_list).pack(side=tk.LEFT, padx=5)
        ttk.Button(row, text="新建会话", command=self.create_new_session).pack(side=tk.LEFT, padx=5)
        ttk.Button(row, text="结束会话", command=self.end_session).pack(side=tk.LEFT, padx=5)
        
        # 主框架（左右分割）
        main_frame = ttk.Frame(self.parent)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 左侧：状态概览
        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        self.setup_state_overview(left_frame)
        
        # 右侧：详细信息
        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        self.setup_details(right_frame)
        
        # 控制按钮框架
        control_frame = ttk.Frame(self.parent)
        control_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(control_frame, text="开始监控", command=self.start_monitoring).pack(side=tk.LEFT, padx=5)
        ttk.Button(control_frame, text="停止监控", command=self.stop_monitoring).pack(side=tk.LEFT, padx=5)
        ttk.Button(control_frame, text="导出会话", command=self.export_session).pack(side=tk.LEFT, padx=5)
        ttk.Button(control_frame, text="清理过期会话", command=self.cleanup_sessions).pack(side=tk.LEFT, padx=5)
        
        self.status_label = ttk.Label(control_frame, text="状态: 未监控")
        self.status_label.pack(side=tk.RIGHT, padx=5)
    
    def setup_state_overview(self, parent):
        """设置状态概览面板"""
        # 当前状态
        current_frame = ttk.LabelFrame(parent, text="当前状态", padding="10")
        current_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.current_state_var = tk.StringVar(value="IDLE")
        self.current_intent_var = tk.StringVar(value="-")
        self.turn_count_var = tk.StringVar(value="0")
        self.duration_var = tk.StringVar(value="0s")
        
        ttk.Label(current_frame, text="状态:").grid(row=0, column=0, sticky=tk.W, pady=2)
        ttk.Label(current_frame, textvariable=self.current_state_var, font=('Arial', 12, 'bold')).grid(row=0, column=1, sticky=tk.W, pady=2)
        
        ttk.Label(current_frame, text="意图:").grid(row=1, column=0, sticky=tk.W, pady=2)
        ttk.Label(current_frame, textvariable=self.current_intent_var).grid(row=1, column=1, sticky=tk.W, pady=2)
        
        ttk.Label(current_frame, text="对话轮次:").grid(row=2, column=0, sticky=tk.W, pady=2)
        ttk.Label(current_frame, textvariable=self.turn_count_var).grid(row=2, column=1, sticky=tk.W, pady=2)
        
        ttk.Label(current_frame, text="对话时长:").grid(row=3, column=0, sticky=tk.W, pady=2)
        ttk.Label(current_frame, textvariable=self.duration_var).grid(row=3, column=1, sticky=tk.W, pady=2)
        
        # 状态分布
        dist_frame = ttk.LabelFrame(parent, text="状态分布", padding="10")
        dist_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.state_dist_tree = ttk.Treeview(dist_frame, columns=("状态", "次数"), show="headings", height=8)
        self.state_dist_tree.heading("状态", text="状态")
        self.state_dist_tree.heading("次数", text="次数")
        self.state_dist_tree.column("状态", width=100)
        self.state_dist_tree.column("次数", width=60)
        
        scroll = ttk.Scrollbar(dist_frame, orient=tk.VERTICAL, command=self.state_dist_tree.yview)
        self.state_dist_tree.configure(yscrollcommand=scroll.set)
        
        self.state_dist_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        # 最近状态变化
        history_frame = ttk.LabelFrame(parent, text="最近状态变化", padding="10")
        history_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.history_text = scrolledtext.ScrolledText(history_frame, height=10, wrap=tk.WORD)
        self.history_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.history_text.config(state=tk.DISABLED)
    
    def setup_details(self, parent):
        """设置详细信息面板"""
        # 填充槽位
        slots_frame = ttk.LabelFrame(parent, text="已填充槽位", padding="10")
        slots_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.slots_text = scrolledtext.ScrolledText(slots_frame, height=8, wrap=tk.WORD)
        self.slots_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.slots_text.config(state=tk.DISABLED)
        
        # 任务上下文
        context_frame = ttk.LabelFrame(parent, text="任务上下文", padding="10")
        context_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.context_text = scrolledtext.ScrolledText(context_frame, height=8, wrap=tk.WORD)
        self.context_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.context_text.config(state=tk.DISABLED)
        
        # 最近实体
        entities_frame = ttk.LabelFrame(parent, text="最近实体", padding="10")
        entities_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.entities_text = scrolledtext.ScrolledText(entities_frame, height=6, wrap=tk.WORD)
        self.entities_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.entities_text.config(state=tk.DISABLED)
    
    def start_monitoring(self):
        """开始监控"""
        self.is_monitoring = True
        self.status_label.config(text="状态: 监控中")
        self.update_display()
    
    def stop_monitoring(self):
        """停止监控"""
        self.is_monitoring = False
        self.status_label.config(text="状态: 已停止")
    
    def update_display(self):
        """更新显示"""
        if not self.is_monitoring:
            return
        
        try:
            session_id = self.session_var.get()
            if session_id and session_id != "选择或输入会话ID":
                self.current_session_id = session_id
                self.refresh_display()
        except Exception as e:
            pass
        
        # 定时更新
        self.parent.after(self.update_interval, self.update_display)
    
    def refresh_display(self):
        """刷新显示内容"""
        if not self.current_session_id:
            return
        
        try:
            # 获取会话统计
            stats = state_monitor.get_session_stats(self.current_session_id)
            if stats:
                self.update_state_overview(stats)
            
            # 获取上下文
            context = state_monitor.get_session_context(self.current_session_id)
            if context:
                self.update_details(context)
            
            # 获取状态历史
            history = state_monitor.get_state_history(self.current_session_id, limit=20)
            self.update_history(history)
        
        except Exception as e:
            self.status_label.config(text=f"状态: 错误 - {e}")
    
    def update_state_overview(self, stats):
        """更新状态概览"""
        self.current_state_var.set(stats.get('current_state', 'UNKNOWN'))
        self.current_intent_var.set(stats.get('current_intent', '-'))
        self.turn_count_var.set(str(stats.get('dialog_turn_count', 0)))
        self.duration_var.set(f"{stats.get('duration_seconds', 0)}s")
        
        # 更新状态分布
        for item in self.state_dist_tree.get_children():
            self.state_dist_tree.delete(item)
        
        state_dist = stats.get('state_distribution', {})
        for state, count in state_dist.items():
            self.state_dist_tree.insert("", tk.END, values=(state, count))
    
    def update_details(self, context):
        """更新详细信息"""
        # 更新槽位
        self.slots_text.config(state=tk.NORMAL)
        self.slots_text.delete(1.0, tk.END)
        filled_slots = context.get('filled_slots', {})
        for slot, value in filled_slots.items():
            self.slots_text.insert(tk.END, f"{slot}: {value}\n")
        self.slots_text.config(state=tk.DISABLED)
        
        # 更新任务上下文
        self.context_text.config(state=tk.NORMAL)
        self.context_text.delete(1.0, tk.END)
        task_context = context.get('task_context', {})
        self.context_text.insert(tk.END, json.dumps(task_context, ensure_ascii=False, indent=2))
        self.context_text.config(state=tk.DISABLED)
        
        # 更新最近实体
        self.entities_text.config(state=tk.NORMAL)
        self.entities_text.delete(1.0, tk.END)
        recent_entities = context.get('recent_entities', [])
        for entity in recent_entities:
            self.entities_text.insert(tk.END, f"{entity}\n")
        self.entities_text.config(state=tk.DISABLED)
    
    def update_history(self, history):
        """更新状态历史"""
        self.history_text.config(state=tk.NORMAL)
        self.history_text.delete(1.0, tk.END)
        
        for record in history[-10:]:  # 显示最近10条
            timestamp = record.get('timestamp', '')
            old_state = record.get('old_state', 'UNKNOWN')
            new_state = record.get('new_state', 'UNKNOWN')
            event = record.get('event', '')
            
            self.history_text.insert(tk.END, 
                f"[{timestamp}] {old_state} → {new_state} | {event}\n")
        
        self.history_text.config(state=tk.DISABLED)
    
    def refresh_session_list(self):
        """刷新会话列表"""
        try:
            sessions = state_monitor.get_active_sessions()
            session_ids = [session['session_id'] for session in sessions]
            
            self.session_combo['values'] = session_ids
            
            if session_ids and not self.current_session_id:
                self.session_var.set(session_ids[0])
        except Exception as e:
            messagebox.showerror("错误", f"刷新会话列表失败: {e}")
    
    def create_new_session(self):
        """创建新会话"""
        try:
            import uuid
            session_id = str(uuid.uuid4())
            
            state_monitor.create_session(session_id, user_id=1, user_name="test_user")
            
            self.session_var.set(session_id)
            self.current_session_id = session_id
            self.refresh_session_list()
            
            messagebox.showinfo("成功", f"新会话已创建: {session_id[:8]}...")
        
        except Exception as e:
            messagebox.showerror("错误", f"创建会话失败: {e}")
    
    def end_session(self):
        """结束当前会话"""
        if not self.current_session_id:
            messagebox.showwarning("警告", "请先选择会话")
            return
        
        try:
            result = state_monitor.end_session(self.current_session_id, reason="user_ended")
            
            if result:
                messagebox.showinfo("成功", "会话已结束")
                self.refresh_session_list()
                self.clear_display()
            else:
                messagebox.showerror("错误", "结束会话失败")
        
        except Exception as e:
            messagebox.showerror("错误", f"结束会话失败: {e}")
    
    def clear_display(self):
        """清空显示"""
        self.current_state_var.set("IDLE")
        self.current_intent_var.set("-")
        self.turn_count_var.set("0")
        self.duration_var.set("0s")
        
        for item in self.state_dist_tree.get_children():
            self.state_dist_tree.delete(item)
        
        self.history_text.config(state=tk.NORMAL)
        self.history_text.delete(1.0, tk.END)
        self.history_text.config(state=tk.DISABLED)
        
        self.slots_text.config(state=tk.NORMAL)
        self.slots_text.delete(1.0, tk.END)
        self.slots_text.config(state=tk.DISABLED)
        
        self.context_text.config(state=tk.NORMAL)
        self.context_text.delete(1.0, tk.END)
        self.context_text.config(state=tk.DISABLED)
        
        self.entities_text.config(state=tk.NORMAL)
        self.entities_text.delete(1.0, tk.END)
        self.entities_text.config(state=tk.DISABLED)
    
    def export_session(self):
        """导出会话数据"""
        if not self.current_session_id:
            messagebox.showwarning("警告", "请先选择会话")
            return
        
        try:
            from tkinter import filedialog
            filepath = filedialog.asksaveasfilename(
                defaultextension=".json",
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
            )
            
            if filepath:
                result = state_monitor.export_session_data(self.current_session_id, filepath)
                messagebox.showinfo("结果", result['message'])
        
        except Exception as e:
            messagebox.showerror("错误", f"导出失败: {e}")
    
    def cleanup_sessions(self):
        """清理过期会话"""
        try:
            count = state_monitor.cleanup_expired_sessions(max_idle_minutes=30)
            messagebox.showinfo("完成", f"清理了 {count} 个过期会话")
            self.refresh_session_list()
        
        except Exception as e:
            messagebox.showerror("错误", f"清理失败: {e}")


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    root.title("对话状态监控")
    root.geometry("1200x800")
    
    monitor = StateMonitorPanel(root)
    
    root.mainloop()
