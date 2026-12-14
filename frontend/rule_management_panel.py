#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
规则管理UI面板
提供规则管理的图形界面
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import json
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from ..dialog_management.rule_manager import rule_manager
class RuleManagementPanel:
    """规则管理面板"""
    
    def __init__(self, parent):
        self.parent = parent
        self.current_rule_id = None
        self.current_rule_type = 'intent'
        self.setup_ui()
        self.refresh_rules()
    
    def setup_ui(self):
        """设置UI界面"""
        # 规则类型选择
        type_frame = ttk.Frame(self.parent)
        type_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(type_frame, text="规则类型:").pack(side=tk.LEFT)
        self.rule_type_var = tk.StringVar(value="intent")
        
        rule_types = [
            ("intent", "意图规则"),
            ("slot", "槽位规则"),
            ("state", "状态转移规则")
        ]
        
        for value, text in rule_types:
            ttk.Radiobutton(type_frame, text=text, variable=self.rule_type_var,
                          value=value, command=self.on_rule_type_change).pack(side=tk.LEFT, padx=10)
        
        ttk.Button(type_frame, text="刷新列表", command=self.refresh_rules).pack(side=tk.LEFT, padx=20)
        
        # 主框架（左右分割）
        main_frame = ttk.Frame(self.parent)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 左侧：规则列表
        list_frame = ttk.LabelFrame(main_frame, text="规则列表")
        list_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)
        
        self.setup_rule_list(list_frame)
        
        # 右侧：规则编辑器
        edit_frame = ttk.LabelFrame(main_frame, text="规则编辑器")
        edit_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=5)
        
        self.setup_rule_editor(edit_frame)
    
    def setup_rule_list(self, parent):
        """设置规则列表"""
        # 搜索框
        search_frame = ttk.Frame(parent)
        search_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(search_frame, text="搜索:").pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var, width=30)
        search_entry.pack(side=tk.LEFT, padx=5)
        ttk.Button(search_frame, text="搜索", command=self.search_rules).pack(side=tk.LEFT)
        
        # 规则列表Treeview
        columns = ("ID", "名称", "类型", "优先级", "启用")
        self.rule_tree = ttk.Treeview(parent, columns=columns, show="headings", height=15)
        
        for col in columns:
            self.rule_tree.heading(col, text=col)
            self.rule_tree.column(col, width=80 if col == "ID" else 120)
        
        self.rule_tree.column("名称", width=150)
        
        # 滚动条
        scroll = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.rule_tree.yview)
        self.rule_tree.configure(yscrollcommand=scroll.set)
        
        self.rule_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        # 绑定选择事件
        self.rule_tree.bind('<<TreeviewSelect>>', self.on_rule_select)
        
        # 按钮框架
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(btn_frame, text="新建", command=self.new_rule).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="复制", command=self.copy_rule).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="删除", command=self.delete_rule).pack(side=tk.LEFT, padx=5)
    
    def setup_rule_editor(self, parent):
        """设置规则编辑器"""
        # 基本信息
        basic_frame = ttk.LabelFrame(parent, text="基本信息")
        basic_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # ID（只读）
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=2)
        ttk.Label(row, text="ID:", width=15).pack(side=tk.LEFT)
        self.id_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.id_var, state='readonly', width=10).pack(side=tk.LEFT)
        
        # 名称
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=2)
        ttk.Label(row, text="名称:", width=15).pack(side=tk.LEFT)
        self.name_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.name_var, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # 类型（根据选择的规则类型显示不同字段）
        self.intent_type_var = tk.StringVar(value="delete")
        self.slot_name_var = tk.StringVar()
        self.slot_type_var = tk.StringVar(value="regex")
        
        # 动态字段框架
        self.dynamic_frame = ttk.Frame(basic_frame)
        self.dynamic_frame.pack(fill=tk.X, padx=5, pady=2)
        
        # 优先级
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=2)
        ttk.Label(row, text="优先级:", width=15).pack(side=tk.LEFT)
        self.priority_var = tk.StringVar(value="100")
        ttk.Entry(row, textvariable=self.priority_var, width=10).pack(side=tk.LEFT)
        
        # 启用状态
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=2)
        self.enabled_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, text="启用规则", variable=self.enabled_var).pack(side=tk.LEFT)
        
        # 模式/条件
        pattern_frame = ttk.LabelFrame(parent, text="匹配模式/条件")
        pattern_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.pattern_text = scrolledtext.ScrolledText(pattern_frame, height=8)
        self.pattern_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 参数
        params_frame = ttk.LabelFrame(parent, text="参数 (JSON格式)")
        params_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.params_text = scrolledtext.ScrolledText(params_frame, height=6)
        self.params_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 测试框架
        test_frame = ttk.LabelFrame(parent, text="规则测试")
        test_frame.pack(fill=tk.X, padx=5, pady=5)
        
        row = ttk.Frame(test_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="测试文本:").pack(side=tk.LEFT)
        self.test_text_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.test_text_var, width=50).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(row, text="测试", command=self.test_rule).pack(side=tk.LEFT, padx=5)
        
        self.test_result_var = tk.StringVar(value="测试结果将显示在这里")
        ttk.Label(test_frame, textvariable=self.test_result_var, wraplength=400).pack(padx=5, pady=5)
        
        # 操作按钮
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill=tk.X, padx=5, pady=10)
        
        ttk.Button(btn_frame, text="保存", command=self.save_rule).pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="清空", command=self.clear_editor).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="刷新列表", command=self.refresh_rules).pack(side=tk.RIGHT)
    
    def update_dynamic_fields(self):
        """更新动态字段"""
        # 清除现有字段
        for widget in self.dynamic_frame.winfo_children():
            widget.destroy()
        
        rule_type = self.rule_type_var.get()
        
        if rule_type == "intent":
            # 意图类型
            row = ttk.Frame(self.dynamic_frame)
            row.pack(fill=tk.X)
            ttk.Label(row, text="意图类型:", width=15).pack(side=tk.LEFT)
            intent_types = ["add", "delete", "update", "query", "batch"]
            ttk.Combobox(row, textvariable=self.intent_type_var, 
                        values=intent_types, width=15).pack(side=tk.LEFT)
        
        elif rule_type == "slot":
            # 槽位名称和类型
            row = ttk.Frame(self.dynamic_frame)
            row.pack(fill=tk.X)
            ttk.Label(row, text="槽位名称:", width=15).pack(side=tk.LEFT)
            ttk.Entry(row, textvariable=self.slot_name_var, width=20).pack(side=tk.LEFT)
            
            row = ttk.Frame(self.dynamic_frame)
            row.pack(fill=tk.X, pady=5)
            ttk.Label(row, text="规则类型:", width=15).pack(side=tk.LEFT)
            slot_types = ["regex", "dictionary", "lookup"]
            ttk.Combobox(row, textvariable=self.slot_type_var, 
                        values=slot_types, width=15).pack(side=tk.LEFT)
    
    def on_rule_type_change(self):
        """规则类型改变时更新UI"""
        self.current_rule_type = self.rule_type_var.get()
        self.update_dynamic_fields()
        self.refresh_rules()
    
    def refresh_rules(self):
        """刷新规则列表"""
        # 清空现有数据
        for item in self.rule_tree.get_children():
            self.rule_tree.delete(item)
        
        try:
            rule_type = self.rule_type_var.get()
            
            if rule_type == "intent":
                rules = rule_manager.get_intent_rules()
            elif rule_type == "slot":
                rules = rule_manager.get_slot_rules()
            else:  # state
                rules = rule_manager.get_state_rules()
            
            # 添加到Treeview
            for rule in rules:
                self.rule_tree.insert("", tk.END, values=(
                    rule.get('id', ''),
                    rule.get('name', rule.get('current_state', '')),
                    rule_type,
                    rule.get('priority', ''),
                    "是" if rule.get('enabled') else "否"
                ))
        
        except Exception as e:
            messagebox.showerror("错误", f"刷新规则列表失败: {e}")
    
    def on_rule_select(self, event):
        """选择规则时加载详情"""
        selection = self.rule_tree.selection()
        if not selection:
            return
        
        item = self.rule_tree.item(selection[0])
        values = item['values']
        
        try:
            rule_id = values[0]
            self.current_rule_id = rule_id
            
            rule_type = self.rule_type_var.get()
            
            if rule_type == "intent":
                rule = self.get_intent_rule(rule_id)
            elif rule_type == "slot":
                rule = self.get_slot_rule(rule_id)
            else:
                rule = self.get_state_rule(rule_id)
            
            if rule:
                self.load_rule_to_editor(rule)
        
        except Exception as e:
            messagebox.showerror("错误", f"加载规则失败: {e}")
    
    def get_intent_rule(self, rule_id):
        """获取意图规则详情"""
        session = rule_manager.db_manager.get_session()
        try:
            from data_persistence.new_models import IntentRule
            rule = session.query(IntentRule).filter(IntentRule.id == rule_id).first()
            return rule.to_dict() if rule else None
        finally:
            session.close()
    
    def get_slot_rule(self, rule_id):
        """获取槽位规则详情"""
        session = rule_manager.db_manager.get_session()
        try:
            from data_persistence.new_models import SlotRule
            rule = session.query(SlotRule).filter(SlotRule.id == rule_id).first()
            return rule.to_dict() if rule else None
        finally:
            session.close()
    
    def get_state_rule(self, rule_id):
        """获取状态转移规则详情"""
        session = rule_manager.db_manager.get_session()
        try:
            from data_persistence.new_models import DialogueStateRule
            rule = session.query(DialogueStateRule).filter(DialogueStateRule.id == rule_id).first()
            return rule.to_dict() if rule else None
        finally:
            session.close()
    
    def load_rule_to_editor(self, rule):
        """加载规则到编辑器"""
        self.id_var.set(str(rule.get('id', '')))
        self.name_var.set(rule.get('name', ''))
        self.priority_var.set(str(rule.get('priority', '100')))
        self.enabled_var.set(rule.get('enabled', True))
        
        # 加载模式
        self.pattern_text.delete(1.0, tk.END)
        if 'pattern' in rule and rule['pattern']:
            self.pattern_text.insert(1.0, rule['pattern'])
        elif 'conditions' in rule:
            self.pattern_text.insert(1.0, json.dumps(rule['conditions'], ensure_ascii=False, indent=2))
        
        # 加载参数
        self.params_text.delete(1.0, tk.END)
        if 'parameters' in rule:
            self.params_text.insert(1.0, json.dumps(rule['parameters'], ensure_ascii=False, indent=2))
        elif 'action' in rule and rule['action']:
            self.params_text.insert(1.0, rule['action'])
        
        # 加载类型特定字段
        if self.current_rule_type == "intent":
            self.intent_type_var.set(rule.get('intent_type', ''))
        elif self.current_rule_type == "slot":
            self.slot_name_var.set(rule.get('name', ''))
            self.slot_type_var.set(rule.get('rule_type', 'regex'))
    
    def new_rule(self):
        """新建规则"""
        self.clear_editor()
        self.current_rule_id = None
    
    def clear_editor(self):
        """清空编辑器"""
        self.id_var.set("")
        self.name_var.set("")
        self.priority_var.set("100")
        self.enabled_var.set(True)
        self.pattern_text.delete(1.0, tk.END)
        self.params_text.delete(1.0, tk.END)
        self.test_text_var.set("")
        self.test_result_var.set("测试结果将显示在这里")
    
    def copy_rule(self):
        """复制当前规则"""
        if not self.current_rule_id:
            messagebox.showwarning("警告", "请先选择一个规则")
            return
        
        # 在名称后添加"_copy"
        current_name = self.name_var.get()
        self.name_var.set(current_name + "_copy")
        self.id_var.set("")
        self.current_rule_id = None
    
    def save_rule(self):
        """保存规则"""
        try:
            rule_type = self.rule_type_var.get()
            name = self.name_var.get().strip()
            
            if not name:
                messagebox.showwarning("警告", "请输入规则名称")
                return
            
            priority = int(self.priority_var.get())
            enabled = self.enabled_var.get()
            pattern = self.pattern_text.get(1.0, tk.END).strip()
            
            # 解析参数
            params_text = self.params_text.get(1.0, tk.END).strip()
            parameters = {}
            if params_text:
                parameters = json.loads(params_text)
            
            if rule_type == "intent":
                intent_type = self.intent_type_var.get()
                
                if self.current_rule_id:
                    # 更新
                    result = rule_manager.update_intent_rule(
                        self.current_rule_id,
                        name=name,
                        intent_type=intent_type,
                        pattern=pattern,
                        priority=priority,
                        enabled=enabled,
                        parameters=parameters
                    )
                else:
                    # 新建
                    result = rule_manager.create_intent_rule(
                        name=name,
                        intent_type=intent_type,
                        pattern=pattern,
                        priority=priority,
                        enabled=enabled,
                        parameters=parameters
                    )
            
            elif rule_type == "slot":
                slot_name = self.slot_name_var.get().strip()
                slot_type = self.slot_type_var.get()
                
                if self.current_rule_id:
                    result = rule_manager.update_slot_rule(
                        self.current_rule_id,
                        name=slot_name,
                        rule_type=slot_type,
                        pattern=pattern,
                        enabled=enabled
                    )
                else:
                    result = rule_manager.create_slot_rule(
                        name=slot_name,
                        rule_type=slot_type,
                        pattern=pattern,
                        enabled=enabled
                    )
            
            else:  # state
                # 解析条件
                conditions = json.loads(pattern) if pattern else {}
                action = params_text
                
                if self.current_rule_id:
                    result = rule_manager.update_state_rule(
                        self.current_rule_id,
                        current_state=name,
                        intent=intent_type,
                        next_state=conditions.get('next_state', ''),
                        conditions=conditions,
                        action=action,
                        priority=priority,
                        enabled=enabled
                    )
                else:
                    result = rule_manager.create_state_rule(
                        current_state=name,
                        intent=intent_type,
                        next_state=conditions.get('next_state', ''),
                        conditions=conditions,
                        action=action,
                        priority=priority,
                        enabled=enabled
                    )
            
            if result['success']:
                messagebox.showinfo("成功", result['message'])
                self.refresh_rules()
                
                # 如果是新建，设置当前ID
                if 'rule' in result and not self.current_rule_id:
                    self.current_rule_id = result['rule']['id']
            else:
                messagebox.showerror("错误", result['message'])
        
        except json.JSONDecodeError as e:
            messagebox.showerror("错误", f"JSON格式错误: {e}")
        except Exception as e:
            messagebox.showerror("错误", f"保存失败: {e}")
    
    def delete_rule(self):
        """删除规则"""
        if not self.current_rule_id:
            messagebox.showwarning("警告", "请先选择一个规则")
            return
        
        if not messagebox.askyesno("确认", "确定要删除这个规则吗？"):
            return
        
        try:
            rule_type = self.rule_type_var.get()
            
            if rule_type == "intent":
                result = rule_manager.delete_intent_rule(self.current_rule_id)
            elif rule_type == "slot":
                result = rule_manager.delete_slot_rule(self.current_rule_id)
            else:
                result = rule_manager.delete_state_rule(self.current_rule_id)
            
            if result['success']:
                messagebox.showinfo("成功", result['message'])
                self.clear_editor()
                self.refresh_rules()
            else:
                messagebox.showerror("错误", result['message'])
        
        except Exception as e:
            messagebox.showerror("错误", f"删除失败: {e}")
    
    def test_rule(self):
        """测试规则"""
        if not self.current_rule_id:
            messagebox.showwarning("警告", "请先选择一个规则")
            return
        
        test_text = self.test_text_var.get().strip()
        if not test_text:
            messagebox.showwarning("警告", "请输入测试文本")
            return
        
        try:
            rule_type = self.rule_type_var.get()
            
            if rule_type == "intent":
                result = rule_manager.test_intent_rule(self.current_rule_id, test_text)
            elif rule_type == "slot":
                # 槽位规则测试
                result = {
                    'success': True,
                    'message': '槽位规则测试功能待实现'
                }
            else:
                # 状态规则测试
                result = {
                    'success': True,
                    'message': '状态转移规则测试功能待实现'
                }
            
            self.test_result_var.set(result['message'])
        
        except Exception as e:
            self.test_result_var.set(f"测试失败: {e}")
    
    def search_rules(self):
        """搜索规则"""
        # 简化版搜索，实际可以根据名称过滤
        self.refresh_rules()
