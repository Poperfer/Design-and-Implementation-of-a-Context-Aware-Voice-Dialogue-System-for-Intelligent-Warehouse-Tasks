#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
登录窗口
支持角色选择（仓管/管理员）和登录验证
"""

import tkinter as tk
from tkinter import ttk, messagebox
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

try:
    from ..config.role_manager import role_manager, ROLE_WAREHOUSE_OPERATOR, ROLE_ADMIN
    from .operator_main_window import OperatorMainWindow
    from .admin_main_window import AdminMainWindow
except ImportError:
    from config.role_manager import role_manager, ROLE_WAREHOUSE_OPERATOR, ROLE_ADMIN
    from frontend.operator_main_window import OperatorMainWindow
    from frontend.admin_main_window import AdminMainWindow


class LoginWindow:
    """登录窗口"""
    
    def __init__(self, root):
        """
        初始化登录窗口
        
        Args:
            root: Tkinter根窗口
        """
        self.root = root
        self.root.title("智能语音仓库系统 - 登录")
        self.root.geometry("500x400")
        self.root.resizable(False, False)
        
        # 设置UI
        self.setup_ui()
    
    def setup_ui(self):
        """设置UI界面"""
        # 主框架
        main_frame = ttk.Frame(self.root, padding="30")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # 标题
        title_label = ttk.Label(main_frame, text="智能语音仓库系统", 
                               font=('Arial', 16, 'bold'))
        title_label.pack(pady=(0, 30))
        
        subtitle_label = ttk.Label(main_frame, text="请登录您的账户", 
                                  font=('Arial', 10))
        subtitle_label.pack(pady=(0, 30))
        
        # 登录表单
        form_frame = ttk.Frame(main_frame)
        form_frame.pack(fill=tk.X)
        
        # 用户名
        ttk.Label(form_frame, text="用户名:").grid(row=0, column=0, sticky=tk.W, pady=10)
        self.username_var = tk.StringVar()
        username_entry = ttk.Entry(form_frame, textvariable=self.username_var, width=30)
        username_entry.grid(row=0, column=1, sticky=tk.EW, pady=10, padx=(10, 0))
        
        # 密码
        ttk.Label(form_frame, text="密码:").grid(row=1, column=0, sticky=tk.W, pady=10)
        self.password_var = tk.StringVar()
        password_entry = ttk.Entry(form_frame, textvariable=self.password_var, 
                                  show="*", width=30)
        password_entry.grid(row=1, column=1, sticky=tk.EW, pady=10, padx=(10, 0))
        
        # 角色选择
        ttk.Label(form_frame, text="角色:").grid(row=2, column=0, sticky=tk.W, pady=10)
        
        role_frame = ttk.Frame(form_frame)
        role_frame.grid(row=2, column=1, sticky=tk.W, pady=10, padx=(10, 0))
        
        self.role_var = tk.StringVar(value=ROLE_WAREHOUSE_OPERATOR)
        
        ttk.Radiobutton(role_frame, text="仓管用户", variable=self.role_var, 
                       value=ROLE_WAREHOUSE_OPERATOR).pack(side=tk.LEFT, padx=(0, 20))
        ttk.Radiobutton(role_frame, text="管理员", variable=self.role_var, 
                       value=ROLE_ADMIN).pack(side=tk.LEFT)
        
        # 配置表单列
        form_frame.columnconfigure(1, weight=1)
        
        # 按钮
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=30)
        
        ttk.Button(btn_frame, text="登录", command=self.login, 
                  style='Accent.TButton').pack(side=tk.LEFT, padx=10)
        
        ttk.Button(btn_frame, text="退出", command=self.root.quit).pack(side=tk.LEFT, padx=10)
        
        # 底部信息
        bottom_frame = ttk.Frame(main_frame)
        bottom_frame.pack(side=tk.BOTTOM, fill=tk.X)
        
        ttk.Label(bottom_frame, text="© 2025 智能语音仓库系统", 
                 font=('Arial', 8)).pack(side=tk.BOTTOM, pady=10)
        ttk.Label(bottom_frame, text="v2.0", font=('Arial', 8)).pack(side=tk.BOTTOM)
        
        # 设置焦点
        username_entry.focus()
        
        # 回车键登录
        self.root.bind('<Return>', lambda e: self.login())
    
    def login(self):
        """登录验证"""
        username = self.username_var.get().strip()
        password = self.password_var.get()
        role = self.role_var.get()
        
        # 验证输入
        if not username:
            messagebox.showwarning("警告", "请输入用户名")
            return
        
        if not password:
            messagebox.showwarning("警告", "请输入密码")
            return
        
        # 验证用户
        user_info = role_manager.validate_user_login(username, password)
        
        if not user_info:
            messagebox.showerror("错误", "用户名或密码错误")
            return
        
        # 验证角色匹配
        if user_info.get('role') != role:
            messagebox.showerror("错误", f"用户角色不匹配。该用户不是{self.get_role_display_name(role)}")
            return
        
        # 登录成功
        self.open_main_window(user_info)
    
    def get_role_display_name(self, role):
        """获取角色显示名称"""
        if role == ROLE_WAREHOUSE_OPERATOR:
            return "仓管用户"
        elif role == ROLE_ADMIN:
            return "管理员"
        else:
            return role
    
    def open_main_window(self, user_info):
        """打开主窗口"""
        self.root.withdraw()  # 隐藏登录窗口
        
        role = user_info.get('role')
        
        if role == ROLE_WAREHOUSE_OPERATOR:
            # 打开仓管端
            self.open_operator_window(user_info)
        elif role == ROLE_ADMIN:
            # 打开管理员端
            self.open_admin_window(user_info)
        else:
            messagebox.showerror("错误", f"未知角色: {role}")
            self.root.deiconify()
    
    def open_operator_window(self, user_info):
        """打开仓管端窗口"""
        operator_root = tk.Tk()
        
        try:
            app = OperatorMainWindow(operator_root, user_info)
            operator_root.mainloop()
        except Exception as e:
            messagebox.showerror("错误", f"启动仓管端失败: {e}")
        finally:
            self.root.destroy()
    
    def open_admin_window(self, user_info):
        """打开管理员端窗口"""
        admin_root = tk.Tk()
        
        try:
            app = AdminMainWindow(admin_root, user_info)
            admin_root.mainloop()
        except Exception as e:
            messagebox.showerror("错误", f"启动管理员端失败: {e}")
        finally:
            self.root.destroy()


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    app = LoginWindow(root)
    root.mainloop()
