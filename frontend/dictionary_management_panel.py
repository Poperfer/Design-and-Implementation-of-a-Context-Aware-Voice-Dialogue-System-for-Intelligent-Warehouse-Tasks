#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
领域词典管理面板
管理商品名、库位、单位等词典数据
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import json
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from ..data_persistence.extended_database_manager import ExtendedDatabaseManager
class DictionaryManagementPanel:
    """词典管理面板"""
    
    def __init__(self, parent):
        self.parent = parent
        self.db_manager = ExtendedDatabaseManager()
        self.current_dictionary_id = None
        self.setup_ui()
        self.refresh_dictionary_list()
    
    def setup_ui(self):
        """设置UI界面"""
        # 主框架（左右分割）
        main_frame = ttk.Frame(self.parent)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 左侧：词典列表
        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        self.setup_dictionary_list(left_frame)
        
        # 右侧：词典详情和条目管理
        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        self.setup_dictionary_editor(right_frame)
        self.setup_item_manager(right_frame)
    
    def setup_dictionary_list(self, parent):
        """设置词典列表"""
        # 工具栏
        toolbar = ttk.Frame(parent)
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(toolbar, text="新建词典", command=self.new_dictionary).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="删除词典", command=self.delete_dictionary).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="刷新列表", command=self.refresh_dictionary_list).pack(side=tk.LEFT, padx=5)
        
        # 类型过滤
        ttk.Label(toolbar, text="类型:").pack(side=tk.LEFT, padx=(20, 5))
        self.filter_type_var = tk.StringVar(value="全部")
        filter_combo = ttk.Combobox(toolbar, textvariable=self.filter_type_var, 
                                   values=["全部", "product", "location", "unit", "category"],
                                   width=15, state='readonly')
        filter_combo.pack(side=tk.LEFT, padx=5)
        filter_combo.bind('<<ComboboxSelected>>', lambda e: self.refresh_dictionary_list())
        
        # 词典列表Treeview
        list_frame = ttk.LabelFrame(parent, text="词典列表", padding="10")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        columns = ("ID", "名称", "类型", "条目数", "启用")
        self.dictionary_tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=15)
        
        for col in columns:
            self.dictionary_tree.heading(col, text=col)
            if col == "ID":
                self.dictionary_tree.column(col, width=50)
            elif col == "名称":
                self.dictionary_tree.column(col, width=150)
            elif col == "类型":
                self.dictionary_tree.column(col, width=80)
            elif col == "条目数":
                self.dictionary_tree.column(col, width=60)
            elif col == "启用":
                self.dictionary_tree.column(col, width=50)
        
        # 滚动条
        scroll = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.dictionary_tree.yview)
        self.dictionary_tree.configure(yscrollcommand=scroll.set)
        
        self.dictionary_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        # 绑定选择事件
        self.dictionary_tree.bind('<<TreeviewSelect>>', self.on_dictionary_select)
    
    def setup_dictionary_editor(self, parent):
        """设置词典编辑器"""
        editor_frame = ttk.LabelFrame(parent, text="词典信息", padding="10")
        editor_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # ID（只读）
        row = ttk.Frame(editor_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="ID:", width=15).pack(side=tk.LEFT)
        self.dict_id_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.dict_id_var, width=10, state='readonly').pack(side=tk.LEFT)
        
        # 名称
        row = ttk.Frame(editor_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="名称:", width=15).pack(side=tk.LEFT)
        self.dict_name_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.dict_name_var, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # 类型
        row = ttk.Frame(editor_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="类型:", width=15).pack(side=tk.LEFT)
        self.dict_type_var = tk.StringVar()
        dict_types = ["product", "location", "unit", "category"]
        ttk.Combobox(row, textvariable=self.dict_type_var, values=dict_types, 
                    width=15, state='readonly').pack(side=tk.LEFT)
        
        # 描述
        row = ttk.Frame(editor_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(row, text="描述:", width=15).pack(side=tk.LEFT)
        self.dict_desc_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.dict_desc_var, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # 自动更新
        row = ttk.Frame(editor_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        self.auto_update_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="自动从数据更新", variable=self.auto_update_var).pack(side=tk.LEFT)
        
        # 启用状态
        row = ttk.Frame(editor_frame)
        row.pack(fill=tk.X, padx=5, pady=5)
        self.enabled_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, text="启用词典", variable=self.enabled_var).pack(side=tk.LEFT)
        
        # 按钮框架
        btn_frame = ttk.Frame(editor_frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=10)
        
        ttk.Button(btn_frame, text="新建词典", command=self.new_dictionary).pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="保存词典", command=self.save_dictionary).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="清空表单", command=self.clear_editor).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="导入数据", command=self.import_data).pack(side=tk.LEFT, padx=10)
    
    def setup_item_manager(self, parent):
        """设置条目管理器"""
        items_frame = ttk.LabelFrame(parent, text="词典条目管理", padding="10")
        items_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 工具栏
        toolbar = ttk.Frame(items_frame)
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(toolbar, text="搜索条目:").pack(side=tk.LEFT)
        self.item_search_var = tk.StringVar()
        search_entry = ttk.Entry(toolbar, textvariable=self.item_search_var, width=30)
        search_entry.pack(side=tk.LEFT, padx=5)
        search_entry.bind('<KeyRelease>', lambda e: self.search_items())
        
        ttk.Button(toolbar, text="添加条目", command=self.add_item).pack(side=tk.LEFT, padx=10)
        ttk.Button(toolbar, text="删除选中", command=self.delete_selected_items).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="清空词典", command=self.clear_dictionary).pack(side=tk.LEFT, padx=5)
        
        # 条目列表
        list_frame = ttk.Frame(items_frame)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.item_listbox = tk.Listbox(list_frame, selectmode=tk.EXTENDED)
        self.item_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        item_scroll = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, 
                                   command=self.item_listbox.yview)
        item_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.item_listbox.configure(yscrollcommand=item_scroll.set)
        
        # 添加条目框架
        add_frame = ttk.Frame(items_frame)
        add_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(add_frame, text="添加条目:").pack(side=tk.LEFT)
        self.new_item_var = tk.StringVar()
        ttk.Entry(add_frame, textvariable=self.new_item_var, width=40).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        ttk.Button(add_frame, text="添加", command=self.add_item_from_input).pack(side=tk.LEFT, padx=5)
    
    def on_dictionary_select(self, event):
        """选择词典时加载详情"""
        selection = self.dictionary_tree.selection()
        if not selection:
            return
        
        item = self.dictionary_tree.item(selection[0])
        values = item['values']
        
        try:
            dictionary_id = values[0]
            self.current_dictionary_id = int(dictionary_id)
            self.load_dictionary(self.current_dictionary_id)
        except Exception as e:
            messagebox.showerror("错误", f"加载词典失败: {e}")
    
    def load_dictionary(self, dictionary_id):
        """加载词典详情"""
        session = self.db_manager.get_session()
        try:
            from data_persistence.new_models import DomainDictionary
            dictionary = session.query(DomainDictionary).filter(
                DomainDictionary.id == dictionary_id
            ).first()
            
            if dictionary:
                self.dict_id_var.set(str(dictionary.id))
                self.dict_name_var.set(dictionary.name)
                self.dict_type_var.set(dictionary.dictionary_type)
                self.dict_desc_var.set(dictionary.description or '')
                self.auto_update_var.set(dictionary.auto_update)
                self.enabled_var.set(dictionary.enabled)
                
                # 加载条目
                self.load_items(dictionary.content or [])
        
        except Exception as e:
            messagebox.showerror("错误", f"加载词典失败: {e}")
        finally:
            session.close()
    
    def load_items(self, items):
        """加载词典条目"""
        self.item_listbox.delete(0, tk.END)
        for item in sorted(items):
            self.item_listbox.insert(tk.END, item)
    
    def refresh_dictionary_list(self):
        """刷新词典列表"""
        # 清空现有数据
        for item in self.dictionary_tree.get_children():
            self.dictionary_tree.delete(item)
        
        try:
            filter_type = self.filter_type_var.get()
            filter_type = None if filter_type == "全部" else filter_type
            
            dictionaries = self.db_manager.get_domain_dictionaries(
                dictionary_type=filter_type
            )
            
            for dictionary in dictionaries:
                self.dictionary_tree.insert("", tk.END, values=(
                    dictionary.id,
                    dictionary.name,
                    dictionary.dictionary_type,
                    len(dictionary.content or []),
                    "是" if dictionary.enabled else "否"
                ))
        
        except Exception as e:
            messagebox.showerror("错误", f"刷新词典列表失败: {e}")
    
    def new_dictionary(self):
        """新建词典"""
        self.clear_editor()
        self.current_dictionary_id = None
        self.item_listbox.delete(0, tk.END)
    
    def clear_editor(self):
        """清空编辑器"""
        self.dict_id_var.set("")
        self.dict_name_var.set("")
        self.dict_type_var.set("")
        self.dict_desc_var.set("")
        self.auto_update_var.set(False)
        self.enabled_var.set(True)
    
    def save_dictionary(self):
        """保存词典"""
        try:
            name = self.dict_name_var.get().strip()
            dict_type = self.dict_type_var.get()
            description = self.dict_desc_var.get().strip()
            auto_update = self.auto_update_var.get()
            enabled = self.enabled_var.get()
            
            if not name:
                messagebox.showwarning("警告", "请输入词典名称")
                return
            
            if not dict_type:
                messagebox.showwarning("警告", "请选择词典类型")
                return
            
            # 获取所有条目
            items = list(self.item_listbox.get(0, tk.END))
            
            if self.current_dictionary_id:
                # 更新现有词典
                session = self.db_manager.get_session()
                try:
                    from data_persistence.new_models import DomainDictionary
                    dictionary = session.query(DomainDictionary).filter(
                        DomainDictionary.id == self.current_dictionary_id
                    ).first()
                    
                    if dictionary:
                        dictionary.name = name
                        dictionary.dictionary_type = dict_type
                        dictionary.description = description
                        dictionary.content = items
                        dictionary.auto_update = auto_update
                        dictionary.enabled = enabled
                        dictionary.version += 1
                        dictionary.updated_at = datetime.now()
                        
                        session.commit()
                        messagebox.showinfo("成功", "词典已更新")
                finally:
                    session.close()
            else:
                # 创建新词典
                dictionary = self.db_manager.create_domain_dictionary(
                    name=name,
                    dictionary_type=dict_type,
                    content=items,
                    description=description,
                    created_by="admin"
                )
                dictionary.auto_update = auto_update
                dictionary.enabled = enabled
                
                # 更新ID
                session = self.db_manager.get_session()
                try:
                    session.add(dictionary)
                    session.commit()
                    self.current_dictionary_id = dictionary.id
                    self.dict_id_var.set(str(dictionary.id))
                finally:
                    session.close()
                
                messagebox.showinfo("成功", "词典已创建")
            
            self.refresh_dictionary_list()
        
        except Exception as e:
            messagebox.showerror("错误", f"保存词典失败: {e}")
    
    def delete_dictionary(self):
        """删除词典"""
        if not self.current_dictionary_id:
            messagebox.showwarning("警告", "请先选择要删除的词典")
            return
        
        if not messagebox.askyesno("确认", "确定要删除这个词典吗？"):
            return
        
        try:
            session = self.db_manager.get_session()
            try:
                from data_persistence.new_models import DomainDictionary
                dictionary = session.query(DomainDictionary).filter(
                    DomainDictionary.id == self.current_dictionary_id
                ).first()
                
                if dictionary:
                    session.delete(dictionary)
                    session.commit()
                    
                    messagebox.showinfo("成功", "词典已删除")
                    self.clear_editor()
                    self.item_listbox.delete(0, tk.END)
                    self.current_dictionary_id = None
                    self.refresh_dictionary_list()
            finally:
                session.close()
        
        except Exception as e:
            messagebox.showerror("错误", f"删除词典失败: {e}")
    
    def add_item_from_input(self):
        """从输入框添加条目"""
        item = self.new_item_var.get().strip()
        if not item:
            return
        
        # 检查是否已存在
        existing_items = list(self.item_listbox.get(0, tk.END))
        if item in existing_items:
            messagebox.showwarning("警告", f"条目 '{item}' 已存在")
            return
        
        # 添加到列表
        self.item_listbox.insert(tk.END, item)
        self.new_item_var.set("")
        
        # 自动排序
        self.sort_items()
    
    def add_item(self):
        """添加条目（多行输入）"""
        # 弹出输入对话框
        dialog = tk.Toplevel(self.parent)
        dialog.title("添加条目")
        dialog.geometry("400x300")
        
        ttk.Label(dialog, text="请输入条目（每行一个）:").pack(padx=5, pady=5)
        
        text_area = scrolledtext.ScrolledText(dialog, height=10)
        text_area.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        def add_items():
            content = text_area.get(1.0, tk.END).strip()
            if not content:
                dialog.destroy()
                return
            
            items = [item.strip() for item in content.split('\n') if item.strip()]
            existing_items = set(self.item_listbox.get(0, tk.END))
            
            added_count = 0
            duplicate_count = 0
            
            for item in items:
                if item in existing_items:
                    duplicate_count += 1
                else:
                    self.item_listbox.insert(tk.END, item)
                    added_count += 1
                    existing_items.add(item)
            
            if added_count > 0:
                self.sort_items()
            
            message = f"添加了 {added_count} 个条目"
            if duplicate_count > 0:
                message += f"\n忽略了 {duplicate_count} 个重复条目"
            
            messagebox.showinfo("结果", message)
            dialog.destroy()
        
        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(btn_frame, text="确定", command=add_items).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text="取消", command=dialog.destroy).pack(side=tk.RIGHT, padx=5)
        
        dialog.transient(self.parent)
        dialog.grab_set()
        self.parent.wait_window(dialog)
    
    def delete_selected_items(self):
        """删除选中的条目"""
        selection = self.item_listbox.curselection()
        if not selection:
            messagebox.showwarning("警告", "请先选择要删除的条目")
            return
        
        # 从后往前删除（避免索引变化）
        for index in reversed(selection):
            self.item_listbox.delete(index)
    
    def clear_dictionary(self):
        """清空词典"""
        if not messagebox.askyesno("确认", "确定要清空所有条目吗？"):
            return
        
        self.item_listbox.delete(0, tk.END)
    
    def sort_items(self):
        """对条目排序"""
        items = list(self.item_listbox.get(0, tk.END))
        items.sort()
        
        self.item_listbox.delete(0, tk.END)
        for item in items:
            self.item_listbox.insert(tk.END, item)
    
    def search_items(self):
        """搜索条目"""
        search_term = self.item_search_var.get().lower()
        
        if not search_term:
            # 显示所有
            all_items = list(self.item_listbox.get(0, tk.END))
            self.load_items(all_items)
            return
        
        # 搜索并显示匹配的
        all_items = list(self.item_listbox.get(0, tk.END))
        matched_items = [item for item in all_items if search_term in item.lower()]
        
        # 临时加载匹配项
        current_items = list(self.item_listbox.get(0, tk.END))
        self.item_listbox.delete(0, tk.END)
        for item in matched_items:
            self.item_listbox.insert(tk.END, item)
        
        # 恢复原始数据（这里简化处理，实际应该保留原始数据）
        # 更好的做法是维护两个列表：原始数据和显示数据
    
    def import_data(self):
        """导入数据"""
        if not self.current_dictionary_id:
            messagebox.showwarning("警告", "请先选择或创建词典")
            return
        
        # 从文件导入
        from tkinter import filedialog
        filepath = filedialog.askopenfilename(
            filetypes=[
                ("Text files", "*.txt"),
                ("JSON files", "*.json"),
                ("All files", "*.*")
            ]
        )
        
        if not filepath:
            return
        
        try:
            items = []
            
            if filepath.endswith('.json'):
                # JSON格式
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        items = data
                    elif isinstance(data, dict) and 'items' in data:
                        items = data['items']
                    else:
                        messagebox.showerror("错误", "JSON格式不正确")
                        return
            else:
                # 文本格式（每行一个）
                with open(filepath, 'r', encoding='utf-8') as f:
                    items = [line.strip() for line in f if line.strip()]
            
            # 添加到列表
            existing_items = set(self.item_listbox.get(0, tk.END))
            added_count = 0
            
            for item in items:
                if isinstance(item, dict):
                    # 如果是字典，提取值
                    item_value = list(item.values())[0] if item else ''
                else:
                    item_value = str(item)
                
                if item_value and item_value not in existing_items:
                    self.item_listbox.insert(tk.END, item_value)
                    existing_items.add(item_value)
                    added_count += 1
            
            if added_count > 0:
                self.sort_items()
            
            messagebox.showinfo("成功", f"导入了 {added_count} 个条目")
        
        except Exception as e:
            messagebox.showerror("错误", f"导入失败: {e}")


# 使用示例
if __name__ == "__main__":
    root = tk.Tk()
    root.title("领域词典管理")
    root.geometry("1200x800")
    
    dict_panel = DictionaryManagementPanel(root)
    
    root.mainloop()
