#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
工具模块 - 包含各种辅助功能
"""

import re
import json
from typing import Dict, List, Any


class SQLGenerator:
    """SQL语句生成器"""
    
    def __init__(self):
        pass
    
    def generate_select_sql(self, table: str, conditions: Dict[str, Any] = None, 
                          fields: List[str] = None) -> tuple:
        """生成SELECT语句"""
        if fields:
            field_str = ", ".join(fields)
        else:
            field_str = "*"
        
        sql = f"SELECT {field_str} FROM {table}"
        params = []
        
        if conditions:
            where_clauses = []
            for key, value in conditions.items():
                where_clauses.append(f"{key} = %s")
                params.append(value)
            
            if where_clauses:
                sql += " WHERE " + " AND ".join(where_clauses)
        
        return sql, tuple(params)
    
    def generate_insert_sql(self, table: str, data: Dict[str, Any]) -> tuple:
        """生成INSERT语句"""
        if not data:
            raise ValueError("插入数据不能为空")
        
        fields = list(data.keys())
        placeholders = ["%s"] * len(fields)
        
        sql = f"INSERT INTO {table} ({', '.join(fields)}) VALUES ({', '.join(placeholders)})"
        params = tuple(data[field] for field in fields)
        
        return sql, params
    
    def generate_update_sql(self, table: str, data: Dict[str, Any], 
                           conditions: Dict[str, Any]) -> tuple:
        """生成UPDATE语句"""
        if not data:
            raise ValueError("更新数据不能为空")
        
        if not conditions:
            raise ValueError("更新条件不能为空")
        
        set_clauses = []
        params = []
        
        for key, value in data.items():
            set_clauses.append(f"{key} = %s")
            params.append(value)
        
        set_str = ", ".join(set_clauses)
        sql = f"UPDATE {table} SET {set_str}"
        
        where_clauses = []
        for key, value in conditions.items():
            where_clauses.append(f"{key} = %s")
            params.append(value)
        
        if where_clauses:
            sql += " WHERE " + " AND ".join(where_clauses)
        
        return sql, tuple(params)


class TextProcessor:
    """文本处理器"""
    
    @staticmethod
    def extract_entities(text: str) -> Dict[str, Any]:
        """从文本中提取实体信息"""
        entities = {}
        
        # 提取数字
        numbers = re.findall(r'\d+', text)
        if numbers:
            entities['numbers'] = [int(n) for n in numbers]
        
        # 提取日期（简单匹配）
        dates = re.findall(r'\d{4}-\d{1,2}-\d{1,2}', text)
        if dates:
            entities['dates'] = dates
        
        # 提取货物名称关键词
        item_keywords = ['货物', '商品', '产品', '物品', '库存']
        found_items = []
        for keyword in item_keywords:
            if keyword in text:
                found_items.append(keyword)
        
        if found_items:
            entities['items'] = found_items
        
        return entities
    
    @staticmethod
    def normalize_text(text: str) -> str:
        """标准化文本"""
        # 去除多余空格
        text = re.sub(r'\s+', ' ', text.strip())
        
        # 统一标点符号
        text = text.replace('，', ',').replace('。', '.').replace('！', '!').replace('？', '?')
        
        return text


class PerformanceMonitor:
    """性能监控器"""
    
    def __init__(self):
        self.metrics = {
            'asr_accuracy': [],
            'nlu_accuracy': [],
            'response_time': []
        }
    
    def record_asr_accuracy(self, accuracy: float):
        """记录语音识别准确率"""
        self.metrics['asr_accuracy'].append(accuracy)
    
    def record_nlu_accuracy(self, accuracy: float):
        """记录语义理解准确率"""
        self.metrics['nlu_accuracy'].append(accuracy)
    
    def record_response_time(self, time_ms: float):
        """记录响应时间"""
        self.metrics['response_time'].append(time_ms)
    
    def get_average_metrics(self) -> Dict[str, float]:
        """获取平均性能指标"""
        averages = {}
        
        for metric, values in self.metrics.items():
            if values:
                averages[metric] = sum(values) / len(values)
            else:
                averages[metric] = 0.0
        
        return averages
    
    def check_performance_requirements(self, min_asr_accuracy: float, 
                                     min_nlu_accuracy: float) -> Dict[str, bool]:
        """检查是否满足性能要求"""
        averages = self.get_average_metrics()
        
        return {
            'asr_meets_requirement': averages['asr_accuracy'] >= min_asr_accuracy,
            'nlu_meets_requirement': averages['nlu_accuracy'] >= min_nlu_accuracy
        }


# 测试代码
if __name__ == "__main__":
    # 测试SQL生成器
    sql_gen = SQLGenerator()
    
    # 测试SELECT语句生成
    select_sql, select_params = sql_gen.generate_select_sql(
        "inventory", 
        {"category": "电子产品", "status": "in_stock"},
        ["id", "name", "quantity"]
    )
    print("SELECT SQL:", select_sql)
    print("SELECT Params:", select_params)
    
    # 测试INSERT语句生成
    insert_sql, insert_params = sql_gen.generate_insert_sql(
        "inventory",
        {"name": "笔记本电脑", "category": "电子产品", "quantity": 10}
    )
    print("INSERT SQL:", insert_sql)
    print("INSERT Params:", insert_params)
    
    # 测试文本处理器
    text_proc = TextProcessor()
    
    test_text = "查询 2023-12-01 的电子产品库存，大约有 100 件货物"
    entities = text_proc.extract_entities(test_text)
    print("提取的实体:", entities)
    
    normalized = text_proc.normalize_text(test_text)
    print("标准化文本:", normalized)