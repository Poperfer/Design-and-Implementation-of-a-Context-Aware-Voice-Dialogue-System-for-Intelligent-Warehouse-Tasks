#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
规则版本管理UI面板
提供规则版本历史的查看、对比、回滚等功能
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import json
import sys
import os
from datetime import datetime

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from ..config.rule_version_manager import rule_version_manager
from ..dialog_management.rule_manager import rule_manager
class RuleVersionPanel:
    """规则版本管理面板"""
    
    def __init__(self, parent):
        self.parent = parent
        self.current_rule_type = 'intent'
        self.current_rule_id = None
        self.current_version = None
        self.setup_ui()
    
    def setup_ui(self):
        """设置UI界面"""
        # 顶部工具栏
        toolbar = ttk.Frame(self.parent)
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(toolbar, text="规则类型:").pack(side=tk.LEFT)
        self.rule_type_var = tk.StringVar(value="intent")
        rule_types = [
            ("intent", "意图规则"),
            ("slot", "槽位规则"),
            ("state", "状态转移规则")
        ]
        
        for value, text in rule_types:
            ttk.Radiobutton(toolbar, text=text, variable=self.rule_type_var,
                          value=value, command=self.on_rule_type_change).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(toolbar, text="刷新", command=self.refresh_all).pack(side=tk.LEFT, padx=10)
        ttk.Button(toolbar, text="创建标签", command=self.create_tag).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="管理标签", command=self.manage_tags).pack(side=tk.LEFT, padx=5)
        
        # 主框架（左右分割）
        main_frame = ttk.Frame(self.parent)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 左侧：规则选择 + 版本历史
        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        self.setup_rule_selector(left_frame)
        self.setup_version_history(left_frame)
        
        # 右侧：版本详情 + 对比
        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        self.setup_version_details(right_frame)
        self.setup_version_comparison(right_frame)
    
    def setup_rule_selector(self, parent):
        """设置规则选择器"""
        frame = ttk.LabelFrame(parent, text="选择规则", padding="10")
        frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 搜索框
        search_frame = ttk.Frame(frame)
        search_frame.pack(fill=tk.X, pady=(0, 5))
        
        ttk.Label(search_frame, text="搜索:").pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var, width=30)
        search_entry.pack(side=tk.LEFT, padx=5)
        ttk.Button(search_frame, text="搜索", command=self.search_rules).pack(side=tk.LEFT)
        
        # 规则列表
        columns = ("ID", "名称", "描述")
        self.rule_tree = ttk.Treeview(frame, columns=columns, show="headings", height=8)
        
        for col in columns:
            self.rule_tree.heading(col, text=col)
            if col == "ID":
                self.rule_tree.column(col, width=60)
            elif col == "名称":
                self.rule_tree.column(col, width=150)
            else:
                self.rule_tree.column(col, width=200)
        
        scroll = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.rule_tree.yview)
        self.rule_tree.configure(yscrollcommand=scroll.set)
        
        self.rule_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.rule_tree.bind('<<TreeviewSelect>>', self.on_rule_select)
    
    def setup_version_history(self, parent):
        """设置版本历史列表"""
        frame = ttk.LabelFrame(parent, text="版本历史", padding="10")
        frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 版本列表
        columns = ("版本号", "时间", "创建人", "标签", "描述")
        self.version_tree = ttk.Treeview(frame, columns=columns, show="headings", height=12)
        
        for col in columns:
            self.version_tree.heading(col, text=col)
            if col == "版本号":
                self.version_tree.column(col, width=70)
            elif col == "时间":
                self.version_tree.column(col, width=150)
            elif col == "创建人":
                self.version_tree.column(col, width=100)
            elif col == "标签":
                self.version_tree.column(col, width=100)
            else:
                self.version_tree.column(col, width=200)
        
        scroll = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.version_tree.yview)
        self.version_tree.configure(yscrollcommand=scroll.set)
        
        self.version_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.version_tree.bind('<<TreeviewSelect>>', self.on_version_select)
        
        # 按钮
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(btn_frame, text="回滚到此版本", command=self.rollback_version).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="对比版本", command=self.compare_selected_versions).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="添加标签", command=self.tag_version).pack(side=tk.LEFT, padx=5)
    
    def setup_version_details(self, parent):
        """设置版本详情"""
        frame = ttk.LabelFrame(parent, text="版本详情", padding="10")
        frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 版本信息
        info_frame = ttk.Frame(frame)
        info_frame.pack(fill=tk.X, pady=(0, 5))
        
        ttk.Label(info_frame, text="版本号:").grid(row=0, column=0, sticky=tk.W, padx=5, pady=2)
        self.version_number_var = tk.StringVar()
        ttk.Entry(info_frame, textvariable=self.version_number_var, state='readonly', width=10).grid(row=0, column=1, sticky=tk.W, padx=5, pady=2)
        
        ttk.Label(info_frame, text="创建时间:").grid(row=0, column=2, sticky=tk.W, padx=5, pady=2)
        self.version_time_var = tk.StringVar()
        ttk.Entry(info_frame, textvariable=self.version_time_var, state='readonly', width=20).grid(row=0, column=3, sticky=tk.W, padx=5, pady=2)
        
        ttk.Label(info_frame, text="创建人:").grid(row=1, column=0, sticky=tk.W, padx=5, pady=2)
        self.version_creator_var = tk.StringVar()
        ttk.Entry(info_frame, textvariable=self.version_creator_var, state='readonly', width=15).grid(row=1, column=1, sticky=tk.W, padx=5, pady=2)
        
        ttk.Label(info_frame, text="标签:").grid(row=1, column=2, sticky=tk.W, padx=5, pady=2)
        self.version_tags_var = tk.StringVar()
        ttk.Entry(info_frame, textvariable=self.version_tags_var, state='readonly', width=20).grid(row=1, column=3, sticky=tk.W, padx=5, pady=2)
        
        # 规则内容
        self.version_details_text = scrolledtext.ScrolledText(frame, height=15)
        self.version_details_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.version_details_text.config(state=tk.DISABLED)
    
    def setup_version_comparison(self, parent):
        """设置版本对比"""
        frame = ttk.LabelFrame(parent, text="版本对比", padding="10")
        frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 对比控制
        control_frame = ttk.Frame(frame)
        control_frame.pack(fill=tk.X, pady=(0, 5))
        
        ttk.Label(control_frame, text="版本1:").pack(side=tk.LEFT)
        self.compare_v1_var = tk.StringVar()
        ttk.Entry(control_frame, textvariable=self.compare_v1_var, width=10).pack(side=tk.LEFT, padx=5)
        
        ttk.Label(control_frame, text="版本2:").pack(side=tk.LEFT)
        self.compare_v2_var = tk.StringVar()
        ttk.Entry(control_frame, textvariable=self.compare_v2_var, width=10).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(control_frame, text="执行对比", command=self.execute_comparison).pack(side=tk.LEFT, padx=10)
        
        # 对比结果
        self.comparison_text = scrolledtext.ScrolledText(frame, height=12)
        self.comparison_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.comparison_text.config(state=tk.DISABLED)
    
    def on_rule_type_change(self):
        """规则类型改变"""
        self.current_rule_type = self.rule_type_var.get()
        self.refresh_rules()
        self.clear_version_history()
        self.clear_version_details()
    
    def refresh_all(self):
        """刷新所有数据"""
        self.refresh_rules()
        if self.current_rule_id:
            self.refresh_version_history()
    
    def refresh_rules(self):
        """刷新规则列表"""
        # 清除现有数据
        for item in self.rule_tree.get_children():
            self.rule_tree.delete(item)
        
        try:
            if self.current_rule_type == 'intent':
                rules = rule_manager.get_intent_rules()
                for rule in rules:
                    self.rule_tree.insert("", tk.END, values=(
                        rule['id'], rule['intent_name'], rule.get('description', '')
                    ))
            elif self.current_rule_type == 'slot':
                rules = rule_manager.get_slot_rules()
                for rule in rules:
                    self.rule_tree.insert("", tk.END, values=(
                        rule['id'], rule['slot_name'], rule.get('description', '')
                    ))
            elif self.current_rule_type == 'state':
                rules = rule_manager.get_state_rules()
                for rule in rules:
                    self.rule_tree.insert("", tk.END, values=(
                        rule['id'], f"{rule.get('current_state', '')} -> {rule.get('next_state', '')}",
                        rule.get('description', '')
                    ))
        except Exception as e:
            messagebox.showerror("错误", f"刷新规则列表失败: {e}")
    
    def search_rules(self):
        """搜索规则"""
        # 这里可以实现搜索逻辑
        messagebox.showinfo("提示", "搜索功能待实现")
    
    def on_rule_select(self, event):
        """选择规则"""
        selection = self.rule_tree.selection()
        if not selection:
            return
        
        item = self.rule_tree.item(selection[0])
        values = item['values']
        self.current_rule_id = values[0]
        
        self.refresh_version_history()
    
    def refresh_version_history(self):
        """刷新版本历史"""
        if not self.current_rule_id:
            return
        
        # 清除现有数据
        for item in self.version_tree.get_children():
            self.version_tree.delete(item)
        
        try:
            history = rule_version_manager.get_rule_version_history(
                self.current_rule_type, self.current_rule_id
            )
            
            if not history['success']:
                messagebox.showerror("错误", history.get('message', '获取版本历史失败'))
                return
            
            for version in history['versions']:
                created_at = datetime.fromisoformat(version['created_at'].replace('Z', '+00:00'))
                tags = ", ".join(version.get('tags', [])) if version.get('tags') else ""
                
                self.version_tree.insert("", tk.END, values=(
                    version['version_number'],
                    created_at.strftime("%Y-%m-%d %H:%M:%S"),
                    version.get('created_by', ''),
                    tags,
                    version.get('change_description', '')
                ))
        except Exception as e:
            messagebox.showerror("错误", f"刷新版本历史失败: {e}")
    
    def clear_version_history(self):
        """清空版本历史"""
        for item in self.version_tree.get_children():
            self.version_tree.delete(item)
    
    def on_version_select(self, event):
        """选择版本"""
        selection = self.version_tree.selection()
        if not selection:
            return
        
        item = self.version_tree.item(selection[0])
        values = item['values']
        version_number = values[0]
        
        self.show_version_details(version_number)
    
    def show_version_details(self, version_number):
        """显示版本详情"""
        try:
            if self.current_rule_type == 'intent':
                version = rule_version_manager.get_intent_rule_version(
                    self.current_rule_id, version_number
                )
            elif self.current_rule_type == 'slot':
                version = rule_version_manager.get_slot_rule_version(
                    self.current_rule_id, version_number
                )
            else:
                version = rule_version_manager.get_state_rule_version(
                    self.current_rule_id, version_number
                )
            
            if not version:
                messagebox.showerror("错误", "获取版本详情失败")
                return
            
            self.current_version = version
            
            # 更新版本信息
            self.version_number_var.set(str(version.version_number))
            created_at = version.created_at
            if hasattr(created_at, 'strftime'):
                self.version_time_var.set(created_at.strftime("%Y-%m-%d %H:%M:%S"))
            else:
                self.version_time_var.set(str(created_at))
            self.version_creator_var.set(version.created_by)
            
            # 获取标签
            tags = rule_version_manager.get_version_tags(
                self.current_rule_type, self.current_rule_id, version.version_number
            )
            tag_names = [tag['tag_name'] for tag in tags]
            self.version_tags_var.set(", ".join(tag_names) if tag_names else "无")
            
            # 显示规则内容
            rule_data = version.rule_data
            self.version_details_text.config(state=tk.NORMAL)
            self.version_details_text.delete(1.0, tk.END)
            self.version_details_text.insert(1.0, json.dumps(rule_data, ensure_ascii=False, indent=2))
            self.version_details_text.config(state=tk.DISABLED)
            
        except Exception as e:
            messagebox.showerror("错误", f"显示版本详情失败: {e}")
    
    def clear_version_details(self):
        """清空版本详情"""
        self.version_number_var.set("")
        self.version_time_var.set("")
        self.version_creator_var.set("")
        self.version_tags_var.set("")
        self.version_details_text.config(state=tk.NORMAL)
        self.version_details_text.delete(1.0, tk.END)
        self.version_details_text.config(state=tk.DISABLED)
    
    def rollback_version(self):
        """回滚到选中版本"""
        selection = self.version_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择要回滚的版本")
            return
        
        if not self.current_rule_id:
            messagebox.showwarning("警告", "请先选择规则")
            return
        
        item = self.version_tree.item(selection[0])
        values = item['values']
        version_number = values[0]
        
        if messagebox.askyesno("确认", f"确定要回滚到版本 {version_number} 吗？\n\n这将创建一个新版本。"):
            try:
                result = rule_version_manager.rollback_to_version(
                    self.current_rule_type,
                    self.current_rule_id,
                    version_number,
                    rollback_by="admin"
                )
                
                if result['success']:
                    messagebox.showinfo("成功", f"回滚成功：{result['message']}")
                    self.refresh_version_history()
                else:
                    messagebox.showerror("错误", result.get('message', '回滚失败'))
            except Exception as e:
                messagebox.showerror("错误", f"回滚失败: {e}")
    
    def compare_selected_versions(self):
        """对比选中的版本"""
        # 获取选中的版本
        selections = self.version_tree.selection()
        if len(selections) != 2:
            messagebox.showwarning("警告", "请选择两个版本进行对比（按住Ctrl多选）")
            return
        
        versions = []
        for sel in selections:
            item = self.version_tree.item(sel)
            versions.append(item['values'][0])
        
        self.compare_v1_var.set(str(versions[0]))
        self.compare_v2_var.set(str(versions[1]))
        self.execute_comparison()
    
    def execute_comparison(self):
        """执行版本对比"""
        try:
            v1 = int(self.compare_v1_var.get())
            v2 = int(self.compare_v2_var.get())
            
            result = rule_version_manager.compare_versions(
                self.current_rule_type,
                self.current_rule_id,
                v1, v2
            )
            
            if not result['success']:
                messagebox.showerror("错误", result.get('message', '对比失败'))
                return
            
            # 显示对比结果
            self.comparison_text.config(state=tk.NORMAL)
            self.comparison_text.delete(1.0, tk.END)
            
            comparison = result['comparison']
            
            self.comparison_text.insert(tk.END, "=" * 60 + "\n")
            self.comparison_text.insert(tk.END, f"版本对比: {v1} vs {v2}\n")
            self.comparison_text.insert(tk.END, "=" * 60 + "\n\n")
            
            # 显示差异
            if 'differences' in comparison:
                self.comparison_text.insert(tk.END, "【差异摘要】\n")
                for diff in comparison['differences']:
                    self.comparison_text.insert(tk.END, f"  {diff}\n")
                self.comparison_text.insert(tk.END, "\n")
            
            # 显示详细对比
            if 'detailed_comparison' in comparison:
                self.comparison_text.insert(tk.END, "【详细对比】\n")
                detailed = comparison['detailed_comparison']
                
                if 'added' in detailed and detailed['added']:
                    self.comparison_text.insert(tk.END, "\n新增字段:\n")
                    for field, value in detailed['added'].items():
                        self.comparison_text.insert(tk.END, f"  + {field}: {value}\n")
                
                if 'removed' in detailed and detailed['removed']:
                    self.comparison_text.insert(tk.END, "\n删除字段:\n")
                    for field, value in detailed['removed'].items():
                        self.comparison_text.insert(tk.END, f"  - {field}: {value}\n")
                
                if 'modified' in detailed and detailed['modified']:
                    self.comparison_text.insert(tk.END, "\n修改字段:\n")
                    for field, changes in detailed['modified'].items():
                        self.comparison_text.insert(tk.END, f"  ~ {field}:\n")
                        self.comparison_text.insert(tk.END, f"    从: {changes.get('old')}\n")
                        self.comparison_text.insert(tk.END, f"    到: {changes.get('new')}\n")
            
            self.comparison_text.config(state=tk.DISABLED)
            
        except ValueError:
            messagebox.showerror("错误", "请输入有效的版本号")
        except Exception as e:
            messagebox.showerror("错误", f"对比失败: {e}")
    
    def tag_version(self):
        """为选中版本添加标签"""
        selection = self.version_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择要添加标签的版本")
            return
        
        item = self.version_tree.item(selection[0])
        values = item['values']
        version_number = values[0]
        
        # 输入标签名
        tag_name = tk.simpledialog.askstring("添加标签", "请输入标签名称:")
        if not tag_name:
            return
        
        description = tk.simpledialog.askstring("添加标签", "请输入标签描述（可选）:")
        
        try:
            result = rule_version_manager.tag_rule_version(
                self.current_rule_type,
                self.current_rule_id,
                version_number,
                tag_name,
                description or ""
            )
            
            if result['success']:
                messagebox.showinfo("成功", "标签添加成功")
                self.refresh_version_history()
                self.show_version_details(version_number)
            else:
                messagebox.showerror("错误", result.get('message', '添加标签失败'))
        except Exception as e:
            messagebox.showerror("错误", f"添加标签失败: {e}")
    
    def create_tag(self):
        """创建标签"""
        tag_name = tk.simpledialog.askstring("创建标签", "请输入标签名称:")
        if not tag_name:
            return
        
        description = tk.simpledialog.askstring("创建标签", "请输入标签描述（可选）:")
        
        try:
            tag = rule_version_manager.create_version_tag(
                tag_name,
                description or "",
                created_by="admin"
            )
            messagebox.showinfo("成功", f"标签创建成功: {tag.tag_name}")
        except Exception as e:
            messagebox.showerror("错误", f"创建标签失败: {e}")
    
    def manage_tags(self):
        """管理标签"""
        messagebox.showinfo("提示", "标签管理功能待实现")


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    root.title("规则版本管理")
    root.geometry("1400x900")
    
    panel = RuleVersionPanel(root)
    
    root.mainloop()
