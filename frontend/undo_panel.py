#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
操作撤销面板
提供操作历史查看和撤销功能
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from datetime import datetime, timedelta
import json
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from ..data_persistence.extended_database_manager import ExtendedDatabaseManager
from ..dialog_management.operation_manager import operation_manager
class UndoPanel:
    """撤销操作面板"""
    
    def __init__(self, parent):
        self.parent = parent
        self.db_manager = ExtendedDatabaseManager()
        self.current_user_id = 1  # 默认用户ID
        self.undo_timeout_minutes = 5  # 可撤销时间窗口（分钟）
        self.setup_ui()
        self.refresh_operation_history()
    
    def setup_ui(self):
        """设置UI界面"""
        # 顶部工具栏
        toolbar = ttk.Frame(self.parent)
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(toolbar, text="刷新历史", command=self.refresh_operation_history).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="撤销最后操作", command=self.undo_last_operation).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="清理过期记录", command=self.cleanup_expired_operations).pack(side=tk.LEFT, padx=5)
        
        # 撤销时间窗口设置
        ttk.Label(toolbar, text="撤销窗口(分钟):").pack(side=tk.LEFT, padx=(20, 5))
        self.timeout_var = tk.StringVar(value=str(self.undo_timeout_minutes))
        ttk.Entry(toolbar, textvariable=self.timeout_var, width=5).pack(side=tk.LEFT)
        ttk.Button(toolbar, text="更新", command=self.update_timeout).pack(side=tk.LEFT, padx=5)
        
        # 主框架（左右分割）
        main_frame = ttk.Frame(self.parent)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 左侧：可撤销操作列表
        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        self.setup_undoable_list(left_frame)
        
        # 右侧：操作详情
        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        self.setup_operation_details(right_frame)
    
    def setup_undoable_list(self, parent):
        """设置可撤销操作列表"""
        frame = ttk.LabelFrame(parent, text="可撤销操作（最近5分钟）", padding="10")
        frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 列表
        columns = ("操作ID", "类型", "时间", "状态")
        self.undoable_tree = ttk.Treeview(frame, columns=columns, show="headings", height=15)
        
        for col in columns:
            self.undoable_tree.heading(col, text=col)
            if col == "操作ID":
                self.undoable_tree.column(col, width=80)
            elif col == "类型":
                self.undoable_tree.column(col, width=100)
            elif col == "时间":
                self.undoable_tree.column(col, width=150)
            elif col == "状态":
                self.undoable_tree.column(col, width=80)
        
        scroll = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.undoable_tree.yview)
        self.undoable_tree.configure(yscrollcommand=scroll.set)
        
        self.undoable_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.undoable_tree.bind('<<TreeviewSelect>>', self.on_select_undoable)
        
        # 按钮
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.undo_btn = ttk.Button(btn_frame, text="撤销选中操作", command=self.undo_selected_operation, state=tk.DISABLED)
        self.undo_btn.pack(side=tk.LEFT, padx=5)
        
        ttk.Button(btn_frame, text="刷新列表", command=self.refresh_undoable_list).pack(side=tk.LEFT, padx=5)
    
    def setup_operation_details(self, parent):
        """设置操作详情"""
        # 基本信息
        basic_frame = ttk.LabelFrame(parent, text="操作详情", padding="10")
        basic_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 操作ID
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="操作ID:", width=15).pack(side=tk.LEFT)
        self.op_id_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.op_id_var, state='readonly', width=15).pack(side=tk.LEFT)
        
        # 操作类型
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="操作类型:", width=15).pack(side=tk.LEFT)
        self.op_type_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.op_type_var, state='readonly', width=20).pack(side=tk.LEFT)
        
        # 执行时间
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="执行时间:", width=15).pack(side=tk.LEFT)
        self.op_time_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.op_time_var, state='readonly', width=25).pack(side=tk.LEFT)
        
        # 过期时间
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="过期时间:", width=15).pack(side=tk.LEFT)
        self.expire_time_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.expire_time_var, state='readonly', width=25).pack(side=tk.LEFT)
        
        # 操作数据
        data_frame = ttk.LabelFrame(parent, text="操作数据", padding="10")
        data_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.op_data_text = scrolledtext.ScrolledText(data_frame, height=10)
        self.op_data_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.op_data_text.config(state=tk.DISABLED)
        
        # 执行结果
        result_frame = ttk.LabelFrame(parent, text="执行结果", padding="10")
        result_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.op_result_text = scrolledtext.ScrolledText(result_frame, height=8)
        self.op_result_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.op_result_text.config(state=tk.DISABLED)
        
        # 撤销按钮
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill=tk.X, padx=5, pady=10)
        
        ttk.Button(btn_frame, text="撤销此操作", command=self.undo_detail_operation, state=tk.DISABLED).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="清空详情", command=self.clear_details).pack(side=tk.LEFT, padx=5)
    
    def refresh_operation_history(self):
        """刷新操作历史"""
        # 这里可以刷新历史记录
        self.refresh_undoable_list()
    
    def refresh_undoable_list(self):
        """刷新可撤销操作列表"""
        # 清除现有数据
        for item in self.undoable_tree.get_children():
            self.undoable_tree.delete(item)
        
        try:
            # 获取可撤销操作
            operations = self.db_manager.get_undoable_operations(
                user_id=self.current_user_id,
                limit=50
            )
            
            now = datetime.now()
            
            for operation in operations:
                # 检查是否已过期
                time_remaining = (operation.expires_at - now).total_seconds()
                
                if time_remaining > 0:
                    status = "可撤销"
                else:
                    status = "已过期"
                
                self.undoable_tree.insert("", tk.END, values=(
                    operation.id,
                    operation.operation_type,
                    operation.executed_at.strftime("%Y-%m-%d %H:%M:%S"),
                    status
                ))
        
        except Exception as e:
            messagebox.showerror("错误", f"刷新可撤销操作列表失败: {e}")
    
    def on_select_undoable(self, event):
        """选择可撤销操作"""
        selection = self.undoable_tree.selection()
        if not selection:
            return
        
        item = self.undoable_tree.item(selection[0])
        values = item['values']
        
        try:
            operation_id = values[0]
            
            # 获取操作详情
            session = self.db_manager.get_session()
            from data_persistence.new_models import UndoOperation
            
            operation = session.query(UndoOperation).filter(
                UndoOperation.id == operation_id
            ).first()
            
            if operation:
                self.op_id_var.set(str(operation.id))
                self.op_type_var.set(operation.operation_type)
                self.op_time_var.set(operation.executed_at.strftime("%Y-%m-%d %H:%M:%S"))
                self.expire_time_var.set(operation.expires_at.strftime("%Y-%m-%d %H:%M:%S"))
                
                # 显示操作数据
                self.op_data_text.config(state=tk.NORMAL)
                self.op_data_text.delete(1.0, tk.END)
                self.op_data_text.insert(1.0, json.dumps(operation.operation_data, ensure_ascii=False, indent=2))
                self.op_data_text.config(state=tk.DISABLED)
                
                # 显示执行结果
                self.op_result_text.config(state=tk.NORMAL)
                self.op_result_text.delete(1.0, tk.END)
                self.op_result_text.insert(1.0, json.dumps(operation.operation_result or {}, ensure_ascii=False, indent=2))
                self.op_result_text.config(state=tk.DISABLED)
                
                # 检查是否已过期
                now = datetime.now()
                if operation.expires_at > now:
                    self.undo_btn.config(state=tk.NORMAL)
                else:
                    self.undo_btn.config(state=tk.DISABLED)
        
        except Exception as e:
            messagebox.showerror("错误", f"加载操作详情失败: {e}")
    
    def undo_last_operation(self):
        """撤销最后一个操作"""
        result = operation_manager.undo_last_operation(self.current_user_id)
        
        if result['success']:
            messagebox.showinfo("成功", result['message'])
            self.refresh_undoable_list()
            self.clear_details()
        else:
            messagebox.showerror("错误", result['message'])
    
    def undo_selected_operation(self):
        """撤销选中的操作"""
        selection = self.undoable_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择要撤销的操作")
            return
        
        item = self.undoable_tree.item(selection[0])
        values = item['values']
        operation_id = values[0]
        
        if messagebox.askyesno("确认", f"确定要撤销操作 {operation_id} 吗？"):
            result = operation_manager.undo_operation_by_id(operation_id)
            
            if result.get('success'):
                messagebox.showinfo("成功", result['message'])
                self.refresh_undoable_list()
                self.clear_details()
            else:
                messagebox.showerror("错误", result['message'])
    
    def undo_detail_operation(self):
        """撤销详情面板中的操作"""
        op_id = self.op_id_var.get()
        if not op_id:
            messagebox.showwarning("警告", "没有选中操作")
            return
        
        try:
            operation_id = int(op_id)
            if messagebox.askyesno("确认", f"确定要撤销操作 {operation_id} 吗？"):
                result = operation_manager.undo_operation_by_id(operation_id)
                
                if result.get('success'):
                    messagebox.showinfo("成功", result['message'])
                    self.refresh_undoable_list()
                    self.clear_details()
                else:
                    messagebox.showerror("错误", result['message'])
        except ValueError:
            messagebox.showerror("错误", "无效的操作ID")
    
    def clear_details(self):
        """清空详情"""
        self.op_id_var.set("")
        self.op_type_var.set("")
        self.op_time_var.set("")
        self.expire_time_var.set("")
        
        self.op_data_text.config(state=tk.NORMAL)
        self.op_data_text.delete(1.0, tk.END)
        self.op_data_text.config(state=tk.DISABLED)
        
        self.op_result_text.config(state=tk.NORMAL)
        self.op_result_text.delete(1.0, tk.END)
        self.op_result_text.config(state=tk.DISABLED)
        
        self.undo_btn.config(state=tk.DISABLED)
    
    def update_timeout(self):
        """更新撤销超时时间"""
        try:
            new_timeout = int(self.timeout_var.get())
            if new_timeout <= 0:
                raise ValueError("超时时间必须为正数")
            
            self.undo_timeout_minutes = new_timeout
            messagebox.showinfo("成功", f"撤销时间窗口已更新为 {new_timeout} 分钟")
        
        except ValueError as e:
            messagebox.showerror("错误", f"无效的时间值: {e}")
    
    def cleanup_expired_operations(self):
        """清理过期的撤销记录"""
        try:
            # 清理过期记录
            session = self.db_manager.get_session()
            from data_persistence.new_models import UndoOperation
            
            now = datetime.now()
            expired_count = session.query(UndoOperation).filter(
                UndoOperation.expires_at < now,
                UndoOperation.is_rolled_back == False
            ).count()
            
            if expired_count > 0:
                if messagebox.askyesno("确认", f"发现 {expired_count} 条过期记录，是否清理？"):
                    session.query(UndoOperation).filter(
                        UndoOperation.expires_at < now,
                        UndoOperation.is_rolled_back == False
                    ).delete()
                    session.commit()
                    messagebox.showinfo("成功", f"已清理 {expired_count} 条过期记录")
            else:
                messagebox.showinfo("提示", "没有过期的撤销记录")
        
        except Exception as e:
            messagebox.showerror("错误", f"清理失败: {e}")


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    root.title("操作撤销管理")
    root.geometry("1200x800")
    
    undo_panel = UndoPanel(root)
    
    root.mainloop()
