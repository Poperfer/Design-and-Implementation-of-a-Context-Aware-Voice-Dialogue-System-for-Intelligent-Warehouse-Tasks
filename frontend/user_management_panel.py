#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
用户管理面板
提供用户创建、编辑、删除、权限管理等功能
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import json
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

try:
    from ..config.role_manager import role_manager, ROLE_WAREHOUSE_OPERATOR, ROLE_ADMIN, PERMISSIONS_TEMPLATE
    from ..data_persistence.extended_database_manager import ExtendedDatabaseManager
except ImportError:
    from config.role_manager import role_manager, ROLE_WAREHOUSE_OPERATOR, ROLE_ADMIN, PERMISSIONS_TEMPLATE
    from data_persistence.extended_database_manager import ExtendedDatabaseManager


class UserManagementPanel:
    """用户管理面板"""
    
    def __init__(self, parent):
        self.parent = parent
        self.db_manager = ExtendedDatabaseManager()
        self.current_user_id = None
        self.setup_ui()
        self.refresh_user_list()
    
    def setup_ui(self):
        """设置UI界面"""
        # 工具栏
        toolbar = ttk.Frame(self.parent)
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(toolbar, text="添加用户", command=self.add_user).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="刷新", command=self.refresh_user_list).pack(side=tk.LEFT, padx=5)
        
        # 搜索框
        ttk.Label(toolbar, text="搜索:").pack(side=tk.LEFT, padx=(20, 5))
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=20)
        search_entry.pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="搜索", command=self.search_users).pack(side=tk.LEFT, padx=5)
        
        # 主框架（左右分割）
        main_frame = ttk.Frame(self.parent)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 左侧：用户列表
        list_frame = ttk.LabelFrame(main_frame, text="用户列表", padding="10")
        list_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        self.setup_user_list(list_frame)
        
        # 右侧：用户详情
        detail_frame = ttk.LabelFrame(main_frame, text="用户详情", padding="10")
        detail_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        self.setup_user_details(detail_frame)
    
    def setup_user_list(self, parent):
        """设置用户列表"""
        # 列表
        columns = ("ID", "用户名", "姓名", "角色", "状态")
        self.user_tree = ttk.Treeview(parent, columns=columns, show="headings", height=15)
        
        for col in columns:
            self.user_tree.heading(col, text=col)
            if col == "ID":
                self.user_tree.column(col, width=50)
            elif col in ["用户名", "姓名"]:
                self.user_tree.column(col, width=100)
            elif col == "角色":
                self.user_tree.column(col, width=80)
            elif col == "状态":
                self.user_tree.column(col, width=60)
        
        scroll = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.user_tree.yview)
        self.user_tree.configure(yscrollcommand=scroll.set)
        
        self.user_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.user_tree.bind('<<TreeviewSelect>>', self.on_user_select)
    
    def setup_user_details(self, parent):
        """设置用户详情"""
        # 基本信息
        basic_frame = ttk.LabelFrame(parent, text="基本信息", padding="10")
        basic_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 用户名
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="用户名:", width=15).pack(side=tk.LEFT)
        self.username_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.username_var, width=25).pack(side=tk.LEFT)
        
        # 姓名
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="姓名:", width=15).pack(side=tk.LEFT)
        self.full_name_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.full_name_var, width=25).pack(side=tk.LEFT)
        
        # 角色
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="角色:", width=15).pack(side=tk.LEFT)
        
        self.role_var = tk.StringVar(value=ROLE_WAREHOUSE_OPERATOR)
        role_frame = ttk.Frame(row)
        role_frame.pack(side=tk.LEFT)
        
        ttk.Radiobutton(role_frame, text="仓管用户", variable=self.role_var, 
                       value=ROLE_WAREHOUSE_OPERATOR).pack(side=tk.LEFT, padx=(0, 20))
        ttk.Radiobutton(role_frame, text="管理员", variable=self.role_var, 
                       value=ROLE_ADMIN).pack(side=tk.LEFT)
        
        # 仓库
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="仓库:", width=15).pack(side=tk.LEFT)
        self.warehouse_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.warehouse_var, width=25).pack(side=tk.LEFT)
        
        # 状态
        row = ttk.Frame(basic_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="状态:", width=15).pack(side=tk.LEFT)
        
        self.status_var = tk.StringVar(value="active")
        status_frame = ttk.Frame(row)
        status_frame.pack(side=tk.LEFT)
        
        ttk.Radiobutton(status_frame, text="启用", variable=self.status_var, 
                       value="active").pack(side=tk.LEFT, padx=(0, 20))
        ttk.Radiobutton(status_frame, text="禁用", variable=self.status_var, 
                       value="inactive").pack(side=tk.LEFT)
        
        # 权限配置
        perm_frame = ttk.LabelFrame(parent, text="权限配置", padding="10")
        perm_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.perm_text = scrolledtext.ScrolledText(perm_frame, height=8)
        self.perm_text.pack(fill=tk.BOTH, expand=True)
        
        # 按钮
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill=tk.X, padx=5, pady=10)
        
        ttk.Button(btn_frame, text="保存", command=self.save_user).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="删除", command=self.delete_user).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="重置密码", command=self.reset_password).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="清空", command=self.clear_details).pack(side=tk.LEFT, padx=5)
    
    def refresh_user_list(self):
        """刷新用户列表"""
        # 清除现有数据
        for item in self.user_tree.get_children():
            self.user_tree.delete(item)
        
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import User
            
            users = session.query(User).all()
            
            for user in users:
                status_text = "启用" if user.is_active else "禁用"
                role_text = "仓管" if user.role == ROLE_WAREHOUSE_OPERATOR else "管理员"
                
                self.user_tree.insert("", tk.END, values=(
                    user.id,
                    user.username,
                    user.full_name or '',
                    role_text,
                    status_text
                ))
            
            session.close()
            
        except Exception as e:
            messagebox.showerror("错误", f"刷新用户列表失败: {e}")
    
    def search_users(self):
        """搜索用户"""
        keyword = self.search_var.get().strip()
        if not keyword:
            self.refresh_user_list()
            return
        
        # 清除现有数据
        for item in self.user_tree.get_children():
            self.user_tree.delete(item)
        
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import User
            
            # 搜索用户名或姓名
            users = session.query(User).filter(
                (User.username.contains(keyword)) | (User.full_name.contains(keyword))
            ).all()
            
            for user in users:
                status_text = "启用" if user.is_active else "禁用"
                role_text = "仓管" if user.role == ROLE_WAREHOUSE_OPERATOR else "管理员"
                
                self.user_tree.insert("", tk.END, values=(
                    user.id,
                    user.username,
                    user.full_name or '',
                    role_text,
                    status_text
                ))
            
            session.close()
            
        except Exception as e:
            messagebox.showerror("错误", f"搜索用户失败: {e}")
    
    def on_user_select(self, event):
        """选择用户"""
        selection = self.user_tree.selection()
        if not selection:
            return
        
        item = self.user_tree.item(selection[0])
        values = item['values']
        user_id = values[0]
        
        self.load_user_details(user_id)
    
    def load_user_details(self, user_id):
        """加载用户详情"""
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import User
            
            user = session.query(User).filter_by(id=user_id).first()
            
            if user:
                self.current_user_id = user.id
                self.username_var.set(user.username)
                self.full_name_var.set(user.full_name or '')
                self.role_var.set(user.role)
                self.warehouse_var.set(str(user.warehouse_id or ''))
                self.status_var.set('active' if user.is_active else 'inactive')
                
                # 显示权限
                permissions = user.permissions or {}
                self.perm_text.config(state=tk.NORMAL)
                self.perm_text.delete(1.0, tk.END)
                self.perm_text.insert(tk.END, json.dumps(permissions, ensure_ascii=False, indent=2))
                self.perm_text.config(state=tk.DISABLED)
            
            session.close()
            
        except Exception as e:
            messagebox.showerror("错误", f"加载用户详情失败: {e}")
    
    def add_user(self):
        """添加用户"""
        # 清空表单
        self.clear_details()
        self.current_user_id = None
        
        # 设置默认权限
        default_perms = PERMISSIONS_TEMPLATE.get(ROLE_WAREHOUSE_OPERATOR, {})
        self.perm_text.config(state=tk.NORMAL)
        self.perm_text.delete(1.0, tk.END)
        self.perm_text.insert(tk.END, json.dumps(default_perms, ensure_ascii=False, indent=2))
        self.perm_text.config(state=tk.DISABLED)
        
        messagebox.showinfo("提示", "请填写新用户信息，然后点击保存")
    
    def save_user(self):
        """保存用户"""
        try:
            username = self.username_var.get().strip()
            full_name = self.full_name_var.get().strip()
            role = self.role_var.get()
            warehouse_id = int(self.warehouse_var.get()) if self.warehouse_var.get().strip() else None
            is_active = self.status_var.get() == 'active'
            
            # 验证输入
            if not username:
                messagebox.showwarning("警告", "用户名不能为空")
                return
            
            # 解析权限
            try:
                self.perm_text.config(state=tk.NORMAL)
                perm_json = self.perm_text.get(1.0, tk.END)
                permissions = json.loads(perm_json)
                self.perm_text.config(state=tk.DISABLED)
            except json.JSONDecodeError:
                messagebox.showerror("错误", "权限配置格式错误")
                return
            
            # 如果是新建用户，需要密码
            if not self.current_user_id:
                # 弹出密码输入对话框
                password = self.ask_password()
                if not password:
                    return
                
                # 创建用户
                result = role_manager.create_user(
                    username=username,
                    password=password,
                    full_name=full_name,
                    role=role,
                    warehouse_id=warehouse_id,
                    permissions=permissions
                )
                
                if result.get('success'):
                    messagebox.showinfo("成功", "用户创建成功")
                    self.refresh_user_list()
                    self.clear_details()
                else:
                    messagebox.showerror("错误", result.get('message', '创建用户失败'))
            else:
                # 更新用户
                session = self.db_manager.get_session()
                from data_persistence.new_models import User
                
                user = session.query(User).filter_by(id=self.current_user_id).first()
                
                if user:
                    user.username = username
                    user.full_name = full_name
                    user.role = role
                    user.warehouse_id = warehouse_id
                    user.is_active = is_active
                    user.permissions = permissions
                    
                    session.commit()
                    messagebox.showinfo("成功", "用户更新成功")
                    self.refresh_user_list()
                
                session.close()
            
        except Exception as e:
            messagebox.showerror("错误", f"保存用户失败: {e}")
    
    def delete_user(self):
        """删除用户"""
        if not self.current_user_id:
            messagebox.showwarning("警告", "请先选择要删除的用户")
            return
        
        if self.current_user_id == 1:  # 假设1是超级管理员
            messagebox.showwarning("警告", "不能删除超级管理员")
            return
        
        if messagebox.askyesno("确认", "确定要删除该用户吗？"):
            try:
                session = self.db_manager.get_session()
                from data_persistence.new_models import User
                
                user = session.query(User).filter_by(id=self.current_user_id).first()
                
                if user:
                    session.delete(user)
                    session.commit()
                    messagebox.showinfo("成功", "用户删除成功")
                    self.refresh_user_list()
                    self.clear_details()
                
                session.close()
                
            except Exception as e:
                messagebox.showerror("错误", f"删除用户失败: {e}")
    
    def reset_password(self):
        """重置密码"""
        if not self.current_user_id:
            messagebox.showwarning("警告", "请先选择要重置密码的用户")
            return
        
        new_password = self.ask_password("重置密码")
        if not new_password:
            return
        
        try:
            session = self.db_manager.get_session()
            from data_persistence.new_models import User
            
            user = session.query(User).filter_by(id=self.current_user_id).first()
            
            if user:
                user.set_password(new_password)
                session.commit()
                messagebox.showinfo("成功", "密码重置成功")
            
            session.close()
            
        except Exception as e:
            messagebox.showerror("错误", f"重置密码失败: {e}")
    
    def clear_details(self):
        """清空详情"""
        self.current_user_id = None
        self.username_var.set("")
        self.full_name_var.set("")
        self.role_var.set(ROLE_WAREHOUSE_OPERATOR)
        self.warehouse_var.set("")
        self.status_var.set("active")
        
        self.perm_text.config(state=tk.NORMAL)
        self.perm_text.delete(1.0, tk.END)
        self.perm_text.config(state=tk.DISABLED)
    
    def ask_password(self, title="设置密码"):
        """弹出密码输入对话框"""
        password = None
        
        def submit():
            nonlocal password
            pwd = password_entry.get()
            confirm = confirm_entry.get()
            
            if not pwd:
                messagebox.showwarning("警告", "密码不能为空")
                return
            
            if pwd != confirm:
                messagebox.showwarning("警告", "两次输入的密码不一致")
                return
            
            password = pwd
            dialog.destroy()
        
        dialog = tk.Toplevel(self.parent)
        dialog.title(title)
        dialog.geometry("400x250")
        
        ttk.Label(dialog, text="新密码:").pack(pady=(20, 5))
        password_entry = ttk.Entry(dialog, show="*", width=30)
        password_entry.pack(pady=5)
        
        ttk.Label(dialog, text="确认密码:").pack(pady=(20, 5))
        confirm_entry = ttk.Entry(dialog, show="*", width=30)
        confirm_entry.pack(pady=5)
        
        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(pady=20)
        
        ttk.Button(btn_frame, text="确定", command=submit).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="取消", command=dialog.destroy).pack(side=tk.LEFT, padx=5)
        
        password_entry.focus()
        
        dialog.wait_window()
        return password


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    root.title("用户管理")
    root.geometry("1200x800")
    
    app = UserManagementPanel(root)
    root.mainloop()
