#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
日志管理面板
提供操作日志查询、筛选、导出等功能
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from datetime import datetime, timedelta
import json
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from ..data_persistence.extended_database_manager import ExtendedDatabaseManager
class LogManagementPanel:
    """日志管理面板"""
    
    def __init__(self, parent):
        self.parent = parent
        self.db_manager = ExtendedDatabaseManager()
        self.setup_ui()
        self.refresh_log_list()
    
    def setup_ui(self):
        """设置UI界面"""
        # 工具栏
        toolbar = ttk.Frame(self.parent)
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(toolbar, text="刷新", command=self.refresh_log_list).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="导出", command=self.export_logs).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="清空筛选", command=self.clear_filters).pack(side=tk.LEFT, padx=5)
        
        # 筛选条件
        filter_frame = ttk.LabelFrame(self.parent, text="筛选条件", padding="10")
        filter_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 时间范围
        row = ttk.Frame(filter_frame)
        row.pack(fill=tk.X, pady=5)
        
        ttk.Label(row, text="开始时间:").pack(side=tk.LEFT, padx=5)
        self.start_date_var = tk.StringVar(value=(datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d'))
        ttk.Entry(row, textvariable=self.start_date_var, width=12).pack(side=tk.LEFT, padx=5)
        
        ttk.Label(row, text="结束时间:").pack(side=tk.LEFT, padx=(20, 5))
        self.end_date_var = tk.StringVar(value=datetime.now().strftime('%Y-%m-%d'))
        ttk.Entry(row, textvariable=self.end_date_var, width=12).pack(side=tk.LEFT, padx=5)
        
        # 用户筛选
        row = ttk.Frame(filter_frame)
        row.pack(fill=tk.X, pady=5)
        
        ttk.Label(row, text="用户:").pack(side=tk.LEFT, padx=5)
        self.user_var = tk.StringVar(value="全部")
        ttk.Entry(row, textvariable=self.user_var, width=15).pack(side=tk.LEFT, padx=5)
        
        # 操作类型
        ttk.Label(row, text="操作类型:").pack(side=tk.LEFT, padx=(20, 5))
        self.operation_var = tk.StringVar(value="全部")
        operation_combo = ttk.Combobox(row, textvariable=self.operation_var, 
                                       values=["全部", "delete", "add", "query"], width=10)
        operation_combo.pack(side=tk.LEFT, padx=5)
        
        # 查询按钮
        ttk.Button(row, text="查询", command=self.search_logs).pack(side=tk.LEFT, padx=(20, 5))
        
        # 日志列表
        list_frame = ttk.LabelFrame(self.parent, text="操作日志", padding="10")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        columns = ("ID", "时间", "用户", "操作", "结果", "详情")
        self.log_tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=20)
        
        for col in columns:
            self.log_tree.heading(col, text=col)
            if col == "ID":
                self.log_tree.column(col, width=60)
            elif col == "时间":
                self.log_tree.column(col, width=150)
            elif col == "用户":
                self.log_tree.column(col, width=100)
            elif col == "操作":
                self.log_tree.column(col, width=80)
            elif col == "结果":
                self.log_tree.column(col, width=60)
            else:
                self.log_tree.column(col, width=300)
        
        # 滚动条
        scroll_y = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.log_tree.yview)
        scroll_x = ttk.Scrollbar(list_frame, orient=tk.HORIZONTAL, command=self.log_tree.xview)
        
        self.log_tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        
        self.log_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        
        # 双击查看详情
        self.log_tree.bind('<Double-1>', self.on_log_double_click)
    
    def refresh_log_list(self):
        """刷新日志列表"""
        self.search_logs()
    
    def search_logs(self):
        """搜索日志"""
        # 清除现有数据
        for item in self.log_tree.get_children():
            self.log_tree.delete(item)
        
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import DialogueLog, User
            
            # 构建查询
            query = session.query(DialogueLog, User.username).join(User, DialogueLog.user_id == User.id)
            
            # 时间筛选
            start_date = self.start_date_var.get()
            end_date = self.end_date_var.get()
            
            if start_date:
                query = query.filter(DialogueLog.created_at >= f"{start_date} 00:00:00")
            
            if end_date:
                query = query.filter(DialogueLog.created_at <= f"{end_date} 23:59:59")
            
            # 用户筛选
            user_filter = self.user_var.get()
            if user_filter != "全部" and user_filter.strip():
                query = query.filter(User.username.contains(user_filter))
            
            # 操作类型筛选
            operation_filter = self.operation_var.get()
            if operation_filter != "全部":
                query = query.filter(DialogueLog.intent == operation_filter)
            
            # 排序并限制数量
            logs = query.order_by(DialogueLog.created_at.desc()).limit(1000).all()
            
            # 添加数据
            for log, username in logs:
                time_str = log.created_at.strftime("%Y-%m-%d %H:%M:%S") if log.created_at else ''
                operation = self.get_operation_display_name(log.intent)
                result_text = "成功" if log.success else "失败"
                
                self.log_tree.insert("", tk.END, values=(
                    log.id,
                    time_str,
                    username,
                    operation,
                    result_text,
                    log.original_text or ''
                ))
            
            session.close()
            
        except Exception as e:
            messagebox.showerror("错误", f"查询日志失败: {e}")
    
    def get_operation_display_name(self, intent):
        """获取操作显示名称"""
        operation_map = {
            'delete': '出库',
            'add': '入库',
            'query': '查询',
            'batch': '批量操作',
            'undo': '撤销',
            'confirm': '确认'
        }
        return operation_map.get(intent, intent or '未知')
    
    def clear_filters(self):
        """清空筛选条件"""
        self.start_date_var.set((datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d'))
        self.end_date_var.set(datetime.now().strftime('%Y-%m-%d'))
        self.user_var.set("全部")
        self.operation_var.set("全部")
        self.refresh_log_list()
    
    def export_logs(self):
        """导出日志"""
        try:
            # 获取所有日志数据
            logs = []
            for item in self.log_tree.get_children():
                values = self.log_tree.item(item)['values']
                logs.append({
                    'ID': values[0],
                    '时间': values[1],
                    '用户': values[2],
                    '操作': values[3],
                    '结果': values[4],
                    '详情': values[5]
                })
            
            if not logs:
                messagebox.showwarning("警告", "没有数据可导出")
                return
            
            # 导出为JSON
            import json
            from datetime import datetime
            
            filename = f"logs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(logs, f, ensure_ascii=False, indent=2)
            
            messagebox.showinfo("成功", f"日志已导出到 {filename}")
            
        except Exception as e:
            messagebox.showerror("错误", f"导出日志失败: {e}")
    
    def on_log_double_click(self, event):
        """双击日志查看详情"""
        selection = self.log_tree.selection()
        if not selection:
            return
        
        item = self.log_tree.item(selection[0])
        values = item['values']
        
        details = f"""
日志ID: {values[0]}
时间: {values[1]}
用户: {values[2]}
操作: {values[3]}
结果: {values[4]}

详情:
{values[5]}
"""
        
        messagebox.showinfo("日志详情", details.strip())


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    root.title("日志管理")
    root.geometry("1400x900")
    
    app = LogManagementPanel(root)
    root.mainloop()
