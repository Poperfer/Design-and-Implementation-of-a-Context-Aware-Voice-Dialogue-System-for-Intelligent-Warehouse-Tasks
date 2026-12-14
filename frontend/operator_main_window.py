#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
仓管端主窗口
提供仓管用户的操作界面，包含语音输入、对话历史、数据看板、库存预警等功能
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import json
import sys
import os
from datetime import datetime, timedelta
import threading
import time

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from ..dialog_management.dialogue_state_machine import DialogueStateEnum
from ..data_persistence.extended_database_manager import ExtendedDatabaseManager
from ..dialog_management.state_monitor import state_monitor
from ..dialog_management.operation_manager import operation_manager
from ..dialog_management.confirmation_manager import confirmation_manager
class OperatorMainWindow:
    """仓管端主窗口"""
    
    def __init__(self, root, user_info):
        """
        初始化仓管端主窗口
        
        Args:
            root: Tkinter根窗口
            user_info: 用户信息字典
        """
        self.root = root
        self.user_info = user_info
        self.db_manager = ExtendedDatabaseManager()
        
        # 窗口配置
        self.root.title(f"智能语音仓库系统 - 仓管端 [用户: {user_info.get('full_name', user_info['username'])}]")
        self.root.geometry("1400x900")
        
        # 初始化变量
        self.is_listening = False
        self.current_session_id = f"session_{user_info['id']}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        self.last_update_time = datetime.now()
        
        # 设置UI
        self.setup_ui()
        
        # 启动后台线程
        self.start_background_threads()
        
        # 初始化数据
        self.refresh_dashboard()
        self.refresh_dialogue_history()
        
        print(f"仓管端已启动 - 用户: {user_info['username']}, 会话: {self.current_session_id}")
    
    def setup_ui(self):
        """设置UI界面"""
        # 顶部状态栏
        self.setup_top_status_bar()
        
        # 主框架（左右分割）
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 左侧操作区
        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        
        self.setup_voice_input(left_frame)
        self.setup_dialogue_history(left_frame)
        self.setup_operation_confirmation(left_frame)
        
        # 右侧数据区
        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        self.setup_dashboard(right_frame)
        self.setup_inventory_alerts(right_frame)
        self.setup_context_status(right_frame)
        
        # 底部状态栏
        self.setup_bottom_status_bar()
    
    def setup_top_status_bar(self):
        """设置顶部状态栏"""
        frame = ttk.Frame(self.root, relief=tk.RAISED, borderwidth=1)
        frame.pack(fill=tk.X, padx=10, pady=(10, 0))
        
        # 用户信息
        ttk.Label(frame, text=f"用户: {self.user_info.get('full_name', self.user_info['username'])}", 
                 font=('Arial', 10, 'bold')).pack(side=tk.LEFT, padx=10)
        
        # 角色信息
        role_text = "仓管" if self.user_info.get('role') == 'ROLE_WAREHOUSE_OPERATOR' else self.user_info.get('role')
        ttk.Label(frame, text=f"角色: {role_text}", 
                 font=('Arial', 10, 'bold')).pack(side=tk.LEFT, padx=10)
        
        # 当前时间
        self.current_time_var = tk.StringVar(value=datetime.now().strftime("%H:%M:%S"))
        ttk.Label(frame, textvariable=self.current_time_var, 
                 font=('Arial', 10)).pack(side=tk.LEFT, padx=10)
        
        # 网络状态
        self.network_status_var = tk.StringVar(value="在线")
        self.network_status_label = ttk.Label(frame, textvariable=self.network_status_var, 
                                            font=('Arial', 10))
        self.network_status_label.pack(side=tk.LEFT, padx=10)
        
        # 刷新按钮
        ttk.Button(frame, text="刷新数据", command=self.refresh_all).pack(side=tk.RIGHT, padx=10)
    
    def setup_voice_input(self, parent):
        """设置语音输入区"""
        frame = ttk.LabelFrame(parent, text="语音输入", padding="10")
        frame.pack(fill=tk.X, pady=(0, 10))
        
        # 识别结果显示
        self.recognized_text_var = tk.StringVar(value="请点击麦克风开始说话...")
        self.recognized_text_label = ttk.Label(frame, textvariable=self.recognized_text_var, 
                                              wraplength=250, font=('Arial', 10))
        self.recognized_text_label.pack(fill=tk.X, pady=(0, 10))
        
        # 按钮区域
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X)
        
        self.listen_btn = ttk.Button(btn_frame, text="🎤 点击说话", 
                                    command=self.toggle_voice_listening)
        self.listen_btn.pack(side=tk.LEFT, padx=5)
        
        ttk.Button(btn_frame, text="文本输入", command=self.open_text_input).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="清空", command=self.clear_recognized_text).pack(side=tk.LEFT, padx=5)
    
    def setup_dialogue_history(self, parent):
        """设置对话历史"""
        frame = ttk.LabelFrame(parent, text="对话历史", padding="10")
        frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        
        # 对话历史列表
        columns = ("时间", "操作", "详情")
        self.history_tree = ttk.Treeview(frame, columns=columns, show="headings", height=10)
        
        for col in columns:
            self.history_tree.heading(col, text=col)
            if col == "时间":
                self.history_tree.column(col, width=80)
            elif col == "操作":
                self.history_tree.column(col, width=60)
            else:
                self.history_tree.column(col, width=200)
        
        scroll = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=scroll.set)
        
        self.history_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
    
    def setup_operation_confirmation(self, parent):
        """设置操作确认区"""
        frame = ttk.LabelFrame(parent, text="操作确认", padding="10")
        frame.pack(fill=tk.X, pady=(0, 10))
        
        self.confirmation_text_var = tk.StringVar(value="暂无待确认操作")
        self.confirmation_label = ttk.Label(frame, textvariable=self.confirmation_text_var, 
                                           wraplength=250)
        self.confirmation_label.pack(fill=tk.X, pady=(0, 10))
        
        # 确认按钮
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X)
        
        self.confirm_btn = ttk.Button(btn_frame, text="✓ 确认", 
                                    command=self.confirm_operation,
                                    state=tk.DISABLED)
        self.confirm_btn.pack(side=tk.LEFT, padx=5)
        
        self.cancel_btn = ttk.Button(btn_frame, text="✗ 取消", 
                                    command=self.cancel_operation,
                                    state=tk.DISABLED)
        self.cancel_btn.pack(side=tk.LEFT, padx=5)
    
    def setup_dashboard(self, parent):
        """设置数据看板"""
        frame = ttk.LabelFrame(parent, text="数据看板", padding="10")
        frame.pack(fill=tk.X, pady=(0, 10))
        
        # 今日出库
        row1 = ttk.Frame(frame)
        row1.pack(fill=tk.X, pady=5)
        ttk.Label(row1, text="今日出库:", font=('Arial', 10, 'bold')).pack(side=tk.LEFT)
        self.today_outbound_var = tk.StringVar(value="0 件")
        ttk.Label(row1, textvariable=self.today_outbound_var, font=('Arial', 12, 'bold'), 
                 foreground='#e74c3c').pack(side=tk.LEFT, padx=10)
        
        # 今日入库
        row2 = ttk.Frame(frame)
        row2.pack(fill=tk.X, pady=5)
        ttk.Label(row2, text="今日入库:", font=('Arial', 10, 'bold')).pack(side=tk.LEFT)
        self.today_inbound_var = tk.StringVar(value="0 件")
        ttk.Label(row2, textvariable=self.today_inbound_var, font=('Arial', 12, 'bold'), 
                 foreground='#27ae60').pack(side=tk.LEFT, padx=10)
        
        # 当前库存总量
        row3 = ttk.Frame(frame)
        row3.pack(fill=tk.X, pady=5)
        ttk.Label(row3, text="当前库存:", font=('Arial', 10, 'bold')).pack(side=tk.LEFT)
        self.total_inventory_var = tk.StringVar(value="0 件")
        ttk.Label(row3, textvariable=self.total_inventory_var, font=('Arial', 12, 'bold'), 
                 foreground='#3498db').pack(side=tk.LEFT, padx=10)
        
        # 预警商品数
        row4 = ttk.Frame(frame)
        row4.pack(fill=tk.X, pady=5)
        ttk.Label(row4, text="预警商品:", font=('Arial', 10, 'bold')).pack(side=tk.LEFT)
        self.alert_products_var = tk.StringVar(value="0 个")
        ttk.Label(row4, textvariable=self.alert_products_var, font=('Arial', 12, 'bold'), 
                 foreground='#f39c12').pack(side=tk.LEFT, padx=10)
    
    def setup_inventory_alerts(self, parent):
        """设置库存预警"""
        frame = ttk.LabelFrame(parent, text="库存预警", padding="10")
        frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        
        # 预警列表
        columns = ("商品", "预警类型", "详情")
        self.alert_tree = ttk.Treeview(frame, columns=columns, show="headings", height=6)
        
        for col in columns:
            self.history_tree.heading(col, text=col)
        
        for col in columns:
            self.alert_tree.heading(col, text=col)
            if col == "商品":
                self.alert_tree.column(col, width=80)
            elif col == "预警类型":
                self.alert_tree.column(col, width=100)
            else:
                self.alert_tree.column(col, width=150)
        
        scroll = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.alert_tree.yview)
        self.alert_tree.configure(yscrollcommand=scroll.set)
        
        self.alert_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
    
    def setup_context_status(self, parent):
        """设置上下文状态"""
        frame = ttk.LabelFrame(parent, text="上下文状态", padding="10")
        frame.pack(fill=tk.BOTH, expand=True)
        
        # 状态信息
        self.context_text = scrolledtext.ScrolledText(frame, height=8, wrap=tk.WORD)
        self.context_text.pack(fill=tk.BOTH, expand=True)
        self.context_text.config(state=tk.NORMAL)
        self.context_text.insert(tk.END, "会话已初始化...\n")
        self.context_text.config(state=tk.DISABLED)
    
    def setup_bottom_status_bar(self):
        """设置底部状态栏"""
        frame = ttk.Frame(self.root, relief=tk.SUNKEN, borderwidth=1)
        frame.pack(fill=tk.X, padx=10, pady=(0, 10))
        
        # 系统状态
        self.system_status_var = tk.StringVar(value="就绪")
        ttk.Label(frame, text="状态:", font=('Arial', 9)).pack(side=tk.LEFT, padx=5)
        ttk.Label(frame, textvariable=self.system_status_var, font=('Arial', 9, 'bold')).pack(side=tk.LEFT, padx=5)
        
        # 最后更新时间
        self.last_update_var = tk.StringVar(value=f"最后更新: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        ttk.Label(frame, textvariable=self.last_update_var, font=('Arial', 9)).pack(side=tk.RIGHT, padx=10)
        
        # 版本信息
        ttk.Label(frame, text="v2.0", font=('Arial', 9)).pack(side=tk.RIGHT, padx=10)
    
    def toggle_voice_listening(self):
        """切换语音识别状态"""
        if self.is_listening:
            self.stop_voice_listening()
        else:
            self.start_voice_listening()
    
    def start_voice_listening(self):
        """开始语音识别"""
        self.is_listening = True
        self.listen_btn.config(text="🔴 停止")
        self.recognized_text_var.set("正在聆听，请说话...")
        self.system_status_var.set("聆听中...")
        
        # 模拟语音识别（实际项目中应调用真实API）
        def simulate_recognition():
            import time
            time.sleep(2)
            if self.is_listening:
                self.recognized_text_var.set("出库牛肉5件")
                self.system_status_var.set("识别完成")
                self.stop_voice_listening()
                self.execute_voice_command("出库牛肉5件")
        
        threading.Thread(target=simulate_recognition, daemon=True).start()
    
    def stop_voice_listening(self):
        """停止语音识别"""
        self.is_listening = False
        self.listen_btn.config(text="🎤 点击说话")
        if self.system_status_var.get() == "聆听中...":
            self.system_status_var.set("就绪")
    
    def execute_voice_command(self, command_text):
        """执行语音命令"""
        try:
            self.system_status_var.set("处理中...")
            
            # 调用NLU解析（简化版本）
            from natural_language_processing.nlu_module import nlu
            
            result = nlu.parse(command_text)
            intent = result.get('intent')
            slots = result.get('slots', {})
            
            # 执行相应操作
            if intent == 'delete':
                # 出库操作
                self.execute_outbound(slots)
            elif intent == 'add':
                # 入库操作
                self.execute_inbound(slots)
            elif intent == 'query':
                # 查询操作
                self.execute_query(slots)
            else:
                self.system_status_var.set("未知指令")
                messagebox.showwarning("提示", f"无法识别的指令: {command_text}")
            
        except Exception as e:
            self.system_status_var.set("错误")
            messagebox.showerror("错误", f"执行指令失败: {e}")
        
        finally:
            self.refresh_all()
    
    def execute_outbound(self, slots):
        """执行出库操作"""
        try:
            from backend_service.flask_app import execute_delete
            
            result = execute_delete(
                slots=slots,
                operator=self.user_info['username'],
                role=self.user_info['role'],
                warehouse_id=self.user_info.get('warehouse_id')
            )
            
            if result.get('success'):
                self.system_status_var.set("出库成功")
                # 添加到历史
                self.add_to_history("出库", f"{slots.get('product_name', '')} {slots.get('quantity', '')}{slots.get('unit', '')}")
                # 创建撤销记录
                self.create_undo_record('delete', slots, result)
                messagebox.showinfo("成功", result.get('message', '出库成功'))
            else:
                self.system_status_var.set("出库失败")
                messagebox.showwarning("提示", result.get('message', '出库失败'))
            
        except Exception as e:
            self.system_status_var.set("错误")
            messagebox.showerror("错误", f"出库失败: {e}")
    
    def execute_inbound(self, slots):
        """执行入库操作"""
        try:
            from backend_service.flask_app import execute_add
            
            result = execute_add(
                slots=slots,
                operator=self.user_info['username'],
                role=self.user_info['role'],
                warehouse_id=self.user_info.get('warehouse_id')
            )
            
            if result.get('success'):
                self.system_status_var.set("入库成功")
                # 添加到历史
                self.add_to_history("入库", f"{slots.get('product_name', '')} {slots.get('quantity', '')}{slots.get('unit', '')}")
                # 创建撤销记录
                self.create_undo_record('add', slots, result)
                messagebox.showinfo("成功", result.get('message', '入库成功'))
            else:
                self.system_status_var.set("入库失败")
                messagebox.showwarning("提示", result.get('message', '入库失败'))
            
        except Exception as e:
            self.system_status_var.set("错误")
            messagebox.showerror("错误", f"入库失败: {e}")
    
    def execute_query(self, slots):
        """执行查询操作"""
        try:
            # 查询库存
            product_name = slots.get('product_name')
            if product_name:
                result = self.db_manager.get_product_inventory(product_name)
                message = f"{product_name} 库存查询完成"
                if result:
                    total_quantity = sum(item.get('quantity', 0) for item in result)
                    message += f"，总库存: {total_quantity} 件"
                messagebox.showinfo("查询结果", message)
                self.add_to_history("查询", product_name)
                self.system_status_var.set("查询完成")
            else:
                messagebox.showwarning("提示", "未指定查询的商品")
            
        except Exception as e:
            messagebox.showerror("错误", f"查询失败: {e}")
    
    def add_to_history(self, operation, details):
        """添加到对话历史"""
        current_time = datetime.now().strftime("%H:%M")
        self.history_tree.insert("", 0, values=(current_time, operation, details))
        
        # 限制历史记录数量
        children = self.history_tree.get_children()
        if len(children) > 50:
            self.history_tree.delete(children[-1])
    
    def create_undo_record(self, operation_type, slots, result):
        """创建可撤销操作记录"""
        try:
            operation_data = {
                'slots': slots,
                'operator': self.user_info['username'],
                'role': self.user_info['role'],
                'warehouse_id': self.user_info.get('warehouse_id')
            }
            
            self.db_manager.create_undo_operation(
                operation_type=operation_type,
                operation_data=operation_data,
                operation_result=result,
                user_id=self.user_info['id']
            )
        except Exception as e:
            print(f"创建撤销记录失败: {e}")
    
    def open_text_input(self):
        """打开文本输入窗口"""
        def submit_text():
            text = text_entry.get()
            if text.strip():
                self.recognized_text_var.set(text)
                self.execute_voice_command(text)
                dialog.destroy()
        
        dialog = tk.Toplevel(self.root)
        dialog.title("文本输入")
        dialog.geometry("400x200")
        
        ttk.Label(dialog, text="请输入指令:").pack(pady=10)
        
        text_entry = ttk.Entry(dialog, width=40)
        text_entry.pack(pady=10)
        text_entry.focus()
        
        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(pady=10)
        
        ttk.Button(btn_frame, text="确定", command=submit_text).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="取消", command=dialog.destroy).pack(side=tk.LEFT, padx=5)
        
        # 回车键提交
        text_entry.bind('<Return>', lambda e: submit_text())
    
    def clear_recognized_text(self):
        """清空识别文本"""
        self.recognized_text_var.set("请点击麦克风开始说话...")
        self.system_status_var.set("就绪")
    
    def refresh_dashboard(self):
        """刷新数据看板"""
        try:
            today = datetime.now().date()
            
            # 获取今日出库数量
            outbound_count = self.db_manager.get_today_outbound_count(
                user_id=self.user_info['id'],
                warehouse_id=self.user_info.get('warehouse_id'),
                date=today
            )
            self.today_outbound_var.set(f"{outbound_count} 件")
            
            # 获取今日入库数量
            inbound_count = self.db_manager.get_today_inbound_count(
                user_id=self.user_info['id'],
                warehouse_id=self.user_info.get('warehouse_id'),
                date=today
            )
            self.today_inbound_var.set(f"{inbound_count} 件")
            
            # 获取当前库存总量
            total_inventory = self.db_manager.get_total_inventory(
                warehouse_id=self.user_info.get('warehouse_id')
            )
            self.total_inventory_var.set(f"{total_inventory} 件")
            
            # 获取预警商品数量
            alerts = self.db_manager.get_inventory_alerts(
                warehouse_id=self.user_info.get('warehouse_id')
            )
            alert_count = len(alerts.get('low_stock', [])) + len(alerts.get('expiring_soon', []))
            self.alert_products_var.set(f"{alert_count} 个")
            
            # 更新预警列表
            for item in self.alert_tree.get_children():
                self.alert_tree.delete(item)
            
            for alert in alerts.get('low_stock', []):
                self.alert_tree.insert("", tk.END, values=(
                    alert.get('name'),
                    '库存不足',
                    f"当前: {alert.get('total_quantity')}件，阈值: {alert.get('threshold')}件"
                ))
            
            for alert in alerts.get('expiring_soon', []):
                self.alert_tree.insert("", tk.END, values=(
                    alert.get('name'),
                    '即将过期',
                    f"{alert.get('days_until_expiry')}天后过期"
                ))
            
        except Exception as e:
            print(f"刷新数据看板失败: {e}")
    
    def refresh_dialogue_history(self):
        """刷新对话历史"""
        try:
            # 获取最近的对话记录
            session = self.db_manager.get_session()
            from data_persistence.new_models import DialogueLog
            
            logs = session.query(DialogueLog).filter_by(
                user_id=self.user_info['id']
            ).order_by(DialogueLog.created_at.desc()).limit(20).all()
            
            # 清空现有记录
            for item in self.history_tree.get_children():
                self.history_tree.delete(item)
            
            # 添加记录
            for log in logs:
                operation = log.intent or '未知'
                details = log.original_text or ''
                time_str = log.created_at.strftime("%H:%M") if log.created_at else ''
                
                self.history_tree.insert("", tk.END, values=(time_str, operation, details))
            
            session.close()
            
        except Exception as e:
            print(f"刷新对话历史失败: {e}")
    
    def refresh_all(self):
        """刷新所有数据"""
        self.refresh_dashboard()
        self.refresh_dialogue_history()
        self.last_update_time = datetime.now()
        self.last_update_var.set(f"最后更新: {self.last_update_time.strftime('%Y-%m-%d %H:%M:%S')}")
        self.system_status_var.set("就绪")
    
    def start_background_threads(self):
        """启动后台线程"""
        # 时间更新线程
        def update_time():
            while True:
                self.current_time_var.set(datetime.now().strftime("%H:%M:%S"))
                time.sleep(1)
        
        threading.Thread(target=update_time, daemon=True).start()
        
        # 数据刷新线程
        def auto_refresh():
            while True:
                time.sleep(30)  # 每30秒刷新一次
                try:
                    self.refresh_all()
                except Exception as e:
                    print(f"自动刷新失败: {e}")
        
        threading.Thread(target=auto_refresh, daemon=True).start()
    
    def confirm_operation(self):
        """确认操作"""
        messagebox.showinfo("确认", "操作已确认")
        self.confirmation_text_var.set("暂无待确认操作")
        self.confirm_btn.config(state=tk.DISABLED)
        self.cancel_btn.config(state=tk.DISABLED)
    
    def cancel_operation(self):
        """取消操作"""
        messagebox.showinfo("取消", "操作已取消")
        self.confirmation_text_var.set("暂无待确认操作")
        self.confirm_btn.config(state=tk.DISABLED)
        self.cancel_btn.config(state=tk.DISABLED)


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    
    # 模拟用户信息
    user_info = {
        'id': 1,
        'username': 'warehouse01',
        'full_name': '张三',
        'role': 'ROLE_WAREHOUSE_OPERATOR',
        'warehouse_id': 1
    }
    
    app = OperatorMainWindow(root, user_info)
    root.mainloop()
