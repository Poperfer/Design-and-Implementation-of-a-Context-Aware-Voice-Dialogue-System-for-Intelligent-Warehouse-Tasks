#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
快捷指令模板管理面板
提供快捷指令的创建、管理和一键执行功能
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import json
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from ..data_persistence.extended_database_manager import ExtendedDatabaseManager
from ..backend_service.flask_app import execute_intent
class QuickTemplatePanel:
    """快捷指令模板管理面板"""
    
    def __init__(self, parent):
        self.parent = parent
        self.db_manager = ExtendedDatabaseManager()
        self.current_user_id = 1  # 默认用户ID，实际应该从登录信息获取
        self.setup_ui()
        self.refresh_template_list()
    
    def setup_ui(self):
        """设置UI界面"""
        # 主框架（左右分割）
        main_frame = ttk.Frame(self.parent)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 左侧：模板列表和一键执行
        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        self.setup_template_list(left_frame)
        self.setup_quick_execute(left_frame)
        
        # 右侧：模板编辑器
        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        self.setup_template_editor(right_frame)
    
    def setup_template_list(self, parent):
        """设置模板列表"""
        # 工具栏
        toolbar = ttk.Frame(parent)
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(toolbar, text="刷新列表", command=self.refresh_template_list).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="新建模板", command=self.new_template).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="删除模板", command=self.delete_template).pack(side=tk.LEFT, padx=5)
        
        # 过滤器
        filter_frame = ttk.Frame(toolbar)
        filter_frame.pack(side=tk.LEFT, padx=(20, 5))
        ttk.Label(filter_frame, text="过滤:").pack(side=tk.LEFT)
        self.filter_var = tk.StringVar(value="全部")
        filters = ["全部", "出库", "入库", "查询", "通用"]
        ttk.Combobox(filter_frame, textvariable=self.filter_var, values=filters, width=10, 
                    state='readonly').pack(side=tk.LEFT, padx=5)
        self.filter_var.trace('w', lambda *args: self.refresh_template_list())
        
        # 模板列表（卡片式展示）
        list_frame = ttk.LabelFrame(parent, text="快捷指令模板", padding="10")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 创建画布和滚动条，用于卡片式布局
        canvas = tk.Canvas(list_frame)
        scroll = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=canvas.yview)
        self.template_container = ttk.Frame(canvas)
        
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        canvas_frame = canvas.create_window((0, 0), window=self.template_container, anchor=tk.NW)
        
        # 绑定滚动事件
        def configure_scroll(event):
            canvas.configure(scrollregion=canvas.bbox("all"))
        
        self.template_container.bind("<Configure>", configure_scroll)
        
        # 绑定鼠标滚轮
        def on_mousewheel(event):
            canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        
        canvas.bind("<MouseWheel>", on_mousewheel)
    
    def setup_quick_execute(self, parent):
        """设置快速执行区域"""
        execute_frame = ttk.LabelFrame(parent, text="快速执行", padding="10")
        execute_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 参数输入
        param_frame = ttk.Frame(execute_frame)
        param_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(param_frame, text="参数 (JSON格式):").pack(anchor=tk.W)
        self.param_text = scrolledtext.ScrolledText(param_frame, height=4)
        self.param_text.pack(fill=tk.X, expand=True, pady=5)
        self.param_text.insert(1.0, "{}")
        
        # 执行按钮
        btn_frame = ttk.Frame(execute_frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.execute_btn = ttk.Button(btn_frame, text="执行选中模板", command=self.execute_template, state=tk.DISABLED)
        self.execute_btn.pack(side=tk.LEFT, padx=5)
        
        ttk.Button(btn_frame, text="清空参数", command=self.clear_params).pack(side=tk.LEFT, padx=5)
        
        # 执行结果显示
        result_frame = ttk.LabelFrame(execute_frame, text="执行结果", padding="5")
        result_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.result_text = scrolledtext.ScrolledText(result_frame, height=6)
        self.result_text.pack(fill=tk.BOTH, expand=True)
        self.result_text.config(state=tk.DISABLED)
    
    def setup_template_editor(self, parent):
        """设置模板编辑器"""
        # 基本信息
        basic_frame = ttk.LabelFrame(parent, text="模板基本信息", padding="10")
        basic_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # ID（只读）
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="ID:", width=15).pack(side=tk.LEFT)
        self.template_id_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.template_id_var, width=10, state='readonly').pack(side=tk.LEFT)
        
        # 名称
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="模板名称:", width=15).pack(side=tk.LEFT)
        self.template_name_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.template_name_var, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # 类型
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="指令类型:", width=15).pack(side=tk.LEFT)
        self.command_type_var = tk.StringVar(value="出库")
        types = ["出库", "入库", "查询", "更新", "通用"]
        ttk.Combobox(row, textvariable=self.command_type_var, values=types, width=15).pack(side=tk.LEFT)
        
        # 描述
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="描述:", width=15).pack(side=tk.LEFT)
        self.description_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.description_var, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # 是否为全局模板
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        self.is_global_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="全局模板（所有用户可见）", variable=self.is_global_var).pack(side=tk.LEFT)
        
        # 指令文本
        cmd_frame = ttk.LabelFrame(parent, text="指令文本（支持参数替换）", padding="10")
        cmd_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.command_text = scrolledtext.ScrolledText(cmd_frame, height=6)
        self.command_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.command_text.insert(1.0, "请输入指令文本，支持 {参数名} 替换")
        
        # 参数定义
        param_def_frame = ttk.LabelFrame(parent, text="参数定义 (JSON格式)", padding="10")
        param_def_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.param_def_text = scrolledtext.ScrolledText(param_def_frame, height=4)
        self.param_def_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.param_def_text.insert(1.0, '{"参数名": {"type": "string", "default": "默认值", "description": "参数描述"}}')
        
        # 按钮
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill=tk.X, padx=5, pady=10)
        
        ttk.Button(btn_frame, text="保存模板", command=self.save_template).pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="清空表单", command=self.clear_editor).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="测试指令", command=self.test_command).pack(side=tk.LEFT, padx=5)
    
    def refresh_template_list(self):
        """刷新模板列表"""
        # 清除现有模板
        for widget in self.template_container.winfo_children():
            widget.destroy()
        
        try:
            # 获取模板列表
            filter_type = self.filter_var.get()
            if filter_type == "全部":
                filter_type = None
            
            templates = self.db_manager.get_quick_templates(
                user_id=self.current_user_id,
                command_type=filter_type
            )
            
            # 创建模板卡片
            for template in templates:
                self.create_template_card(template)
        
        except Exception as e:
            messagebox.showerror("错误", f"刷新模板列表失败: {e}")
    
    def create_template_card(self, template):
        """创建模板卡片"""
        card = ttk.Frame(self.template_container, relief=tk.RAISED, borderwidth=2)
        card.pack(fill=tk.X, padx=5, pady=5)
        
        # 标题栏
        title_frame = ttk.Frame(card)
        title_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(title_frame, text=template.name, font=('Arial', 12, 'bold')).pack(side=tk.LEFT)
        
        if template.is_global:
            ttk.Label(title_frame, text="[全局]", foreground="blue").pack(side=tk.LEFT, padx=5)
        
        usage_label = ttk.Label(title_frame, text=f"使用: {template.usage_count}")
        usage_label.pack(side=tk.RIGHT)
        
        # 内容
        content_frame = ttk.Frame(card)
        content_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 指令类型
        ttk.Label(content_frame, text=f"类型: {template.command_type}", 
                 foreground="gray").pack(anchor=tk.W)
        
        # 指令文本（预览）
        cmd_preview = template.command_text[:50] + "..." if len(template.command_text) > 50 else template.command_text
        ttk.Label(content_frame, text=f"指令: {cmd_preview}", 
                 foreground="gray").pack(anchor=tk.W)
        
        # 描述
        if template.description:
            desc_preview = template.description[:60] + "..." if len(template.description) > 60 else template.description
            ttk.Label(content_frame, text=f"描述: {desc_preview}", 
                     foreground="gray").pack(anchor=tk.W)
        
        # 按钮
        btn_frame = ttk.Frame(card)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)
        
        select_btn = ttk.Button(btn_frame, text="选择", 
                               command=lambda t=template: self.select_template(t))
        select_btn.pack(side=tk.LEFT, padx=2)
        
        execute_btn = ttk.Button(btn_frame, text="一键执行",
                                command=lambda t=template: self.quick_execute_template(t))
        execute_btn.pack(side=tk.LEFT, padx=2)
        
        # 绑定双击事件
        card.bind('<Double-Button-1>', lambda e, t=template: self.select_template(t))
    
    def select_template(self, template):
        """选择模板"""
        self.current_template = template
        self.current_template_id = template.id
        
        # 加载到编辑器
        self.template_id_var.set(str(template.id))
        self.template_name_var.set(template.name)
        self.command_type_var.set(template.command_type)
        self.description_var.set(template.description or '')
        self.is_global_var.set(template.is_global)
        
        self.command_text.delete(1.0, tk.END)
        self.command_text.insert(1.0, template.command_text)
        
        self.param_def_text.delete(1.0, tk.END)
        params = template.parameters or {}
        self.param_def_text.insert(1.0, json.dumps(params, ensure_ascii=False, indent=2))
        
        # 启用执行按钮
        self.execute_btn.config(state=tk.NORMAL)
    
    def quick_execute_template(self, template):
        """快速执行模板（使用默认参数）"""
        try:
            # 获取参数定义
            params = template.parameters or {}
            
            # 使用默认值构建参数
            execute_params = {}
            for param_name, param_def in params.items():
                if 'default' in param_def:
                    execute_params[param_name] = param_def['default']
            
            # 替换参数
            command = template.command_text
            for param_name, value in execute_params.items():
                placeholder = f"{{{param_name}}}"
                command = command.replace(placeholder, str(value))
            
            # 识别意图并执行
            from natural_language_processing.nlu_module import nlu
            result = nlu.parse(command)
            
            if result.get('intent'):
                exec_result = execute_intent(
                    result['intent'],
                    result.get('slots', {}),
                    username=f"user_{self.current_user_id}",
                    role="warehouse_admin",
                    warehouse_id=1,
                    original_text=command
                )
                
                messagebox.showinfo("执行结果", 
                    f"指令: {command}\n\n结果: {exec_result.get('message', '执行完成')}")
            else:
                messagebox.showwarning("警告", "无法识别指令意图")
        
        except Exception as e:
            messagebox.showerror("错误", f"执行失败: {e}")
    
    def execute_template(self):
        """执行选中的模板（使用用户输入的参数）"""
        if not hasattr(self, 'current_template'):
            messagebox.showwarning("警告", "请先选择模板")
            return
        
        try:
            template = self.current_template
            
            # 获取用户输入的参数
            param_text = self.param_text.get(1.0, tk.END).strip()
            if not param_text or param_text == "{}":
                # 使用默认参数
                params = template.parameters or {}
                execute_params = {}
                for param_name, param_def in params.items():
                    if 'default' in param_def:
                        execute_params[param_name] = param_def['default']
            else:
                # 解析用户输入的参数
                execute_params = json.loads(param_text)
            
            # 替换参数
            command = template.command_text
            for param_name, value in execute_params.items():
                placeholder = f"{{{param_name}}}"
                command = command.replace(placeholder, str(value))
            
            # 显示实际执行的指令
            self.result_text.config(state=tk.NORMAL)
            self.result_text.delete(1.0, tk.END)
            self.result_text.insert(1.0, f"执行指令: {command}\n\n")
            
            # 识别意图并执行
            from natural_language_processing.nlu_module import nlu
            result = nlu.parse(command)
            
            if result.get('intent'):
                exec_result = execute_intent(
                    result['intent'],
                    result.get('slots', {}),
                    username=f"user_{self.current_user_id}",
                    role="warehouse_admin",
                    warehouse_id=1,
                    original_text=command
                )
                
                self.result_text.insert(tk.END, f"执行结果:\n{json.dumps(exec_result, ensure_ascii=False, indent=2)}")
            else:
                self.result_text.insert(tk.END, "错误: 无法识别指令意图")
            
            self.result_text.config(state=tk.DISABLED)
        
        except json.JSONDecodeError as e:
            messagebox.showerror("错误", f"参数JSON格式错误: {e}")
        except Exception as e:
            messagebox.showerror("错误", f"执行失败: {e}")
    
    def new_template(self):
        """新建模板"""
        self.clear_editor()
        self.current_template_id = None
        self.execute_btn.config(state=tk.DISABLED)
    
    def clear_editor(self):
        """清空编辑器"""
        self.template_id_var.set("")
        self.template_name_var.set("")
        self.command_type_var.set("出库")
        self.description_var.set("")
        self.is_global_var.set(False)
        self.command_text.delete(1.0, tk.END)
        self.command_text.insert(1.0, "请输入指令文本，支持 {参数名} 替换")
        self.param_def_text.delete(1.0, tk.END)
        self.param_def_text.insert(1.0, '{"参数名": {"type": "string", "default": "默认值", "description": "参数描述"}}')
        self.param_text.delete(1.0, tk.END)
        self.param_text.insert(1.0, "{}")
        self.result_text.config(state=tk.NORMAL)
        self.result_text.delete(1.0, tk.END)
        self.result_text.config(state=tk.DISABLED)
    
    def clear_params(self):
        """清空参数"""
        self.param_text.delete(1.0, tk.END)
        self.param_text.insert(1.0, "{}")
    
    def save_template(self):
        """保存模板"""
        try:
            name = self.template_name_var.get().strip()
            if not name:
                messagebox.showwarning("警告", "请输入模板名称")
                return
            
            command_text = self.command_text.get(1.0, tk.END).strip()
            if not command_text or command_text == "请输入指令文本，支持 {参数名} 替换":
                messagebox.showwarning("警告", "请输入指令文本")
                return
            
            # 解析参数定义
            param_def_text = self.param_def_text.get(1.0, tk.END).strip()
            parameters = {}
            if param_def_text and param_def_text != '{"参数名": {"type": "string", "default": "默认值", "description": "参数描述"}}':
                parameters = json.loads(param_def_text)
            
            if self.current_template_id:
                # 更新现有模板
                session = self.db_manager.get_session()
                try:
                    from data_persistence.new_models import QuickCommandTemplate
                    template = session.query(QuickCommandTemplate).filter(
                        QuickCommandTemplate.id == self.current_template_id
                    ).first()
                    
                    if template:
                        template.name = name
                        template.command_text = command_text
                        template.command_type = self.command_type_var.get()
                        template.description = self.description_var.get()
                        template.parameters = parameters
                        template.is_global = self.is_global_var.get()
                        template.updated_at = datetime.now()
                        
                        session.commit()
                        messagebox.showinfo("成功", "模板已更新")
                finally:
                    session.close()
            else:
                # 创建新模板
                template = self.db_manager.create_quick_template(
                    name=name,
                    command_text=command_text,
                    command_type=self.command_type_var.get(),
                    user_id=self.current_user_id,
                    parameters=parameters,
                    description=self.description_var.get(),
                    is_global=self.is_global_var.get()
                )
                self.current_template_id = template.id
                self.template_id_var.set(str(template.id))
                messagebox.showinfo("成功", "模板已创建")
            
            self.refresh_template_list()
        
        except json.JSONDecodeError as e:
            messagebox.showerror("错误", f"参数定义JSON格式错误: {e}")
        except Exception as e:
            messagebox.showerror("错误", f"保存失败: {e}")
    
    def delete_template(self):
        """删除模板"""
        if not self.current_template_id:
            messagebox.showwarning("警告", "请先选择要删除的模板")
            return
        
        if not messagebox.askyesno("确认", "确定要删除这个模板吗？"):
            return
        
        try:
            session = self.db_manager.get_session()
            try:
                from data_persistence.new_models import QuickCommandTemplate
                template = session.query(QuickCommandTemplate).filter(
                    QuickCommandTemplate.id == self.current_template_id
                ).first()
                
                if template:
                    session.delete(template)
                    session.commit()
                    
                    messagebox.showinfo("成功", "模板已删除")
                    self.clear_editor()
                    self.current_template_id = None
                    self.refresh_template_list()
            finally:
                session.close()
        
        except Exception as e:
            messagebox.showerror("错误", f"删除失败: {e}")
    
    def test_command(self):
        """测试指令（不实际执行）"""
        try:
            from natural_language_processing.nlu_module import nlu
            
            command_text = self.command_text.get(1.0, tk.END).strip()
            if not command_text:
                messagebox.showwarning("警告", "请输入指令文本")
                return
            
            # 替换参数（使用示例值）
            param_def_text = self.param_def_text.get(1.0, tk.END).strip()
            if param_def_text and param_def_text != '{"参数名": {"type": "string", "default": "默认值", "description": "参数描述"}}':
                params = json.loads(param_def_text)
                for param_name, param_def in params.items():
                    example_value = param_def.get('default', f'【{param_name}】')
                    placeholder = f"{{{param_name}}}"
                    command_text = command_text.replace(placeholder, str(example_value))
            
            # 解析指令
            result = nlu.parse(command_text)
            
            self.result_text.config(state=tk.NORMAL)
            self.result_text.delete(1.0, tk.END)
            self.result_text.insert(1.0, f"指令: {command_text}\n\n")
            self.result_text.insert(tk.END, f"识别结果:\n{json.dumps(result, ensure_ascii=False, indent=2)}")
            self.result_text.config(state=tk.DISABLED)
        
        except Exception as e:
            messagebox.showerror("错误", f"测试失败: {e}")


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    root.title("快捷指令模板管理")
    root.geometry("1400x800")
    
    template_panel = QuickTemplatePanel(root)
    
    root.mainloop()
