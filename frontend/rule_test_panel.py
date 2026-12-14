#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
规则测试沙箱面板
提供规则测试的可视化界面
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import json
import time
from datetime import datetime
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from ..testing.rule_test_sandbox import rule_test_sandbox
from ..data_persistence.extended_database_manager import ExtendedDatabaseManager
class RuleTestPanel:
    """规则测试面板"""
    
    def __init__(self, parent):
        self.parent = parent
        self.setup_ui()
    
    def setup_ui(self):
        """设置UI界面"""
        # 主框架（左右分割）
        main_frame = ttk.Frame(self.parent)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 左侧：测试用例管理
        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        self.setup_test_case_manager(left_frame)
        
        # 右侧：测试执行和结果
        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        self.setup_test_execution(right_frame)
    
    def setup_test_case_manager(self, parent):
        """设置测试用例管理区域"""
        # 工具栏
        toolbar = ttk.Frame(parent)
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(toolbar, text="新建用例", command=self.new_test_case).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="保存用例", command=self.save_test_case).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="删除用例", command=self.delete_test_case).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="批量测试", command=self.run_batch_tests).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="导入用例", command=self.import_test_cases).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="导出报告", command=self.export_test_report).pack(side=tk.LEFT, padx=5)
        
        # 用例列表
        list_frame = ttk.LabelFrame(parent, text="测试用例列表", padding="10")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        columns = ("ID", "名称", "规则类型", "规则ID", "状态")
        self.test_case_tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=10)
        
        for col in columns:
            self.test_case_tree.heading(col, text=col)
            self.test_case_tree.column(col, width=80 if col in ["ID", "规则ID"] else 100)
        
        self.test_case_tree.column("名称", width=150)
        
        scroll = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.test_case_tree.yview)
        self.test_case_tree.configure(yscrollcommand=scroll.set)
        
        self.test_case_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.test_case_tree.bind('<<TreeviewSelect>>', self.on_test_case_select)
    
    def setup_test_execution(self, parent):
        """设置测试执行区域"""
        # 基本信息
        basic_frame = ttk.LabelFrame(parent, text="测试用例信息", padding="10")
        basic_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # ID（只读）
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="ID:", width=15).pack(side=tk.LEFT)
        self.case_id_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.case_id_var, width=10, state='readonly').pack(side=tk.LEFT)
        
        # 名称
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="用例名称:", width=15).pack(side=tk.LEFT)
        self.case_name_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.case_name_var, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # 规则类型
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="规则类型:", width=15).pack(side=tk.LEFT)
        self.rule_type_var = tk.StringVar(value="intent")
        types = ["intent", "slot", "state"]
        ttk.Combobox(row, textvariable=self.rule_type_var, values=types, width=15, state='readonly').pack(side=tk.LEFT)
        
        # 规则ID
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="规则ID:", width=15).pack(side=tk.LEFT)
        self.rule_id_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.rule_id_var, width=15).pack(side=tk.LEFT)
        
        # 测试输入
        input_frame = ttk.LabelFrame(parent, text="测试输入", padding="10")
        input_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.test_input_text = scrolledtext.ScrolledText(input_frame, height=4)
        self.test_input_text.pack(fill=tk.X, expand=True, padx=5, pady=5)
        
        # 期望输出
        expected_frame = ttk.LabelFrame(parent, text="期望输出 (JSON格式)", padding="10")
        expected_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.expected_output_text = scrolledtext.ScrolledText(expected_frame, height=6)
        self.expected_output_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.expected_output_text.insert(1.0, '{}')
        
        # 按钮
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill=tk.X, padx=5, pady=10)
        
        ttk.Button(btn_frame, text="运行测试", command=self.run_single_test).pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="生成示例", command=self.generate_sample).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="清空表单", command=self.clear_form).pack(side=tk.LEFT, padx=5)
        
        # 测试结果
        result_frame = ttk.LabelFrame(parent, text="测试结果", padding="10")
        result_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.test_result_text = scrolledtext.ScrolledText(result_frame, height=10)
        self.test_result_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.test_result_text.config(state=tk.DISABLED)
    
    def new_test_case(self):
        """新建测试用例"""
        self.clear_form()
        self.current_test_case = None
    
    def clear_form(self):
        """清空表单"""
        self.case_id_var.set("")
        self.case_name_var.set("")
        self.rule_type_var.set("intent")
        self.rule_id_var.set("")
        self.test_input_text.delete(1.0, tk.END)
        self.expected_output_text.delete(1.0, tk.END)
        self.expected_output_text.insert(1.0, '{}')
        self.test_result_text.config(state=tk.NORMAL)
        self.test_result_text.delete(1.0, tk.END)
        self.test_result_text.config(state=tk.DISABLED)
    
    def generate_sample(self):
        """生成示例测试用例"""
        rule_id = self.rule_id_var.get()
        if not rule_id:
            messagebox.showwarning("警告", "请先输入规则ID")
            return
        
        try:
            rule_id = int(rule_id)
            rule_type = self.rule_type_var.get()
            
            sample_cases = rule_test_sandbox.create_sample_test_cases(rule_id, rule_type)
            
            if sample_cases:
                # 加载第一个示例
                case = sample_cases[0]
                self.case_name_var.set(case.name)
                self.test_input_text.delete(1.0, tk.END)
                self.test_input_text.insert(1.0, case.test_input)
                self.expected_output_text.delete(1.0, tk.END)
                self.expected_output_text.insert(1.0, json.dumps(case.expected_output, ensure_ascii=False, indent=2))
                
                messagebox.showinfo("成功", f"已生成 {len(sample_cases)} 个示例用例")
                self.refresh_test_case_list()
        
        except Exception as e:
            messagebox.showerror("错误", f"生成示例失败: {e}")
    
    def save_test_case(self):
        """保存测试用例"""
        try:
            name = self.case_name_var.get().strip()
            if not name:
                messagebox.showwarning("警告", "请输入用例名称")
                return
            
            rule_id = self.rule_id_var.get()
            if not rule_id:
                messagebox.showwarning("警告", "请输入规则ID")
                return
            
            rule_id = int(rule_id)
            rule_type = self.rule_type_var.get()
            test_input = self.test_input_text.get(1.0, tk.END).strip()
            
            # 解析期望输出
            expected_text = self.expected_output_text.get(1.0, tk.END).strip()
            expected_output = json.loads(expected_text) if expected_text else {}
            
            if hasattr(self, 'current_test_case') and self.current_test_case:
                # 更新现有用例
                # TODO: 实现更新逻辑
                pass
            else:
                # 创建新用例
                test_case = rule_test_sandbox.create_test_case(
                    name=name,
                    rule_type=rule_type,
                    rule_id=rule_id,
                    test_input=test_input,
                    expected_output=expected_output,
                    created_by="admin"
                )
                
                messagebox.showinfo("成功", f"测试用例已创建: {test_case.name}")
                self.refresh_test_case_list()
        
        except json.JSONDecodeError as e:
            messagebox.showerror("错误", f"期望输出JSON格式错误: {e}")
        except Exception as e:
            messagebox.showerror("错误", f"保存失败: {e}")
    
    def delete_test_case(self):
        """删除测试用例"""
        # TODO: 实现删除逻辑
        messagebox.showinfo("提示", "删除功能待实现")
    
    def run_single_test(self):
        """运行单个测试"""
        try:
            # 创建临时测试用例
            rule_id = int(self.rule_id_var.get())
            rule_type = self.rule_type_var.get()
            test_input = self.test_input_text.get(1.0, tk.END).strip()
            
            expected_text = self.expected_output_text.get(1.0, tk.END).strip()
            expected_output = json.loads(expected_text) if expected_text else {}
            
            test_case = rule_test_sandbox.create_test_case(
                name="临时测试",
                rule_type=rule_type,
                rule_id=rule_id,
                test_input=test_input,
                expected_output=expected_output
            )
            
            # 运行测试
            result = rule_test_sandbox.run_single_test(test_case)
            
            # 显示结果
            self.test_result_text.config(state=tk.NORMAL)
            self.test_result_text.delete(1.0, tk.END)
            
            report = f"""
测试用例: {result.name}
规则类型: {result.rule_type}
规则ID: {result.rule_id}
测试输入: {result.test_input}
测试时间: {result.tested_at or 'N/A'}
测试耗时: {result.test_duration_ms:.2f}ms
测试结果: {'✅ 通过' if result.is_passed else '❌ 失败'}
测试详情: {result.test_result}

实际输出:
{json.dumps(result.actual_output, ensure_ascii=False, indent=2)}

期望输出:
{json.dumps(result.expected_output, ensure_ascii=False, indent=2)}
"""
            self.test_result_text.insert(1.0, report)
            self.test_result_text.config(state=tk.DISABLED)
        
        except Exception as e:
            messagebox.showerror("错误", f"测试失败: {e}")
    
    def run_batch_tests(self):
        """批量运行测试"""
        # TODO: 实现批量测试
        messagebox.showinfo("提示", "批量测试功能待实现")
    
    def import_test_cases(self):
        """导入测试用例"""
        # TODO: 实现导入功能
        messagebox.showinfo("提示", "导入功能待实现")
    
    def export_test_report(self):
        """导出测试报告"""
        # TODO: 实现导出功能
        messagebox.showinfo("提示", "导出功能待实现")
    
    def on_test_case_select(self, event):
        """选择测试用例"""
        selection = self.test_case_tree.selection()
        if not selection:
            return
        
        # TODO: 加载选中的用例
        pass
    
    def refresh_test_case_list(self):
        """刷新测试用例列表"""
        # TODO: 从数据库加载用例列表
        pass


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    root.title("规则测试沙箱")
    root.geometry("1400x900")
    
    test_panel = RuleTestPanel(root)
    
    root.mainloop()
