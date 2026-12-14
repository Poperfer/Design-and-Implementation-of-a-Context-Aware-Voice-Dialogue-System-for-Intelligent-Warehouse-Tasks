#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
管理员端主窗口
提供后台管理员的管理界面，包含规则管理、用户管理、操作日志、系统设置、版本管理
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from .rule_management_panel import RuleManagementPanel
from .user_management_panel import UserManagementPanel
from .log_management_panel import LogManagementPanel
from .system_settings_panel import SystemSettingsPanel
from .rule_version_panel import RuleVersionPanel
class AdminMainWindow:
    """管理员端主窗口"""
    
    def __init__(self, root, user_info):
        """
        初始化管理员端主窗口
        
        Args:
            root: Tkinter根窗口
            user_info: 用户信息字典
        """
        self.root = root
        self.user_info = user_info
        
        # 窗口配置
        self.root.title(f"智能语音仓库系统 - 管理端 [管理员: {user_info.get('full_name', user_info['username'])}]")
        self.root.geometry("1600x900")
        
        # 设置UI
        self.setup_ui()
        
        print(f"管理员端已启动 - 用户: {user_info['username']}")
    
    def setup_ui(self):
        """设置UI界面"""
        # 顶部状态栏
        self.setup_top_status_bar()
        
        # 主框架
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 标签页
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        
        # 创建各个标签页
        self.setup_rule_management_tab()
        self.setup_user_management_tab()
        self.setup_log_management_tab()
        self.setup_system_settings_tab()
        self.setup_version_management_tab()
    
    def setup_top_status_bar(self):
        """设置顶部状态栏"""
        frame = ttk.Frame(self.root, relief=tk.RAISED, borderwidth=1)
        frame.pack(fill=tk.X, padx=10, pady=(10, 0))
        
        # 用户信息
        ttk.Label(frame, text=f"管理员: {self.user_info.get('full_name', self.user_info['username'])}", 
                 font=('Arial', 10, 'bold')).pack(side=tk.LEFT, padx=10)
        
        # 角色信息
        ttk.Label(frame, text="角色: 管理员", 
                 font=('Arial', 10, 'bold')).pack(side=tk.LEFT, padx=10)
        
        # 退出按钮
        ttk.Button(frame, text="退出系统", command=self.logout).pack(side=tk.RIGHT, padx=10)
    
    def setup_rule_management_tab(self):
        """设置规则管理标签页"""
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="规则管理")
        
        # 创建规则管理面板
        rule_panel = RuleManagementPanel(frame)
        rule_panel.pack(fill=tk.BOTH, expand=True)
    
    def setup_user_management_tab(self):
        """设置用户管理标签页"""
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="用户管理")
        
        # 创建用户管理面板
        user_panel = UserManagementPanel(frame)
        user_panel.pack(fill=tk.BOTH, expand=True)
    
    def setup_log_management_tab(self):
        """设置日志管理标签页"""
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="操作日志")
        
        # 创建日志管理面板
        log_panel = LogManagementPanel(frame)
        log_panel.pack(fill=tk.BOTH, expand=True)
    
    def setup_system_settings_tab(self):
        """设置系统设置标签页"""
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="系统设置")
        
        # 创建系统设置面板
        settings_panel = SystemSettingsPanel(frame)
        settings_panel.pack(fill=tk.BOTH, expand=True)
    
    def setup_version_management_tab(self):
        """设置版本管理标签页"""
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="版本管理")
        
        # 创建版本管理面板
        version_panel = RuleVersionPanel(frame)
        version_panel.pack(fill=tk.BOTH, expand=True)
    
    def logout(self):
        """退出登录"""
        if messagebox.askyesno("确认", "确定要退出系统吗？"):
            self.root.quit()


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    
    # 模拟管理员信息
    user_info = {
        'id': 1,
        'username': 'admin',
        'full_name': '系统管理员',
        'role': 'ROLE_ADMIN'
    }
    
    app = AdminMainWindow(root, user_info)
    root.mainloop()
