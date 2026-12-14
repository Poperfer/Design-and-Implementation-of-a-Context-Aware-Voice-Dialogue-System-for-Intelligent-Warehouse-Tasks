#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
千帆大模型 API 调用模块
基于百度千帆平台的 ERNIE-Bot 模型
"""

import requests
import json
from typing import Dict, Any, List, Optional


class QianfanLLM:
    """千帆大模型调用类"""
    
    def __init__(self, api_key: str, model: str = "ERNIE-Bot-turbo"):
        """
        初始化千帆大模型
        :param api_key: 千帆 API Key
        :param model: 模型名称，默认 ERNIE-Bot-turbo
        """
        self.api_key = api_key
        self.model = model
        self.base_url = "https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/chat"
        self.access_token = None
    
    def get_access_token(self) -> str:
        """
        获取访问令牌
        :return: access_token
        """
        if self.access_token:
            return self.access_token
            
        url = "https://aip.baidubce.com/oauth/2.0/token"
        params = {
            "grant_type": "client_credentials",
            "client_id": self.api_key.split("/")[1] if "/" in self.api_key else self.api_key,
            "client_secret": self.api_key.split("/")[-1] if "/" in self.api_key else self.api_key
        }
        
        try:
            response = requests.post(url, params=params)
            result = response.json()
            
            if "access_token" in result:
                self.access_token = result["access_token"]
                return self.access_token
            else:
                print(f"获取 access_token 失败：{result}")
                return ""
        except Exception as e:
            print(f"获取 access_token 异常：{e}")
            return ""
    
    def chat(self, messages: List[Dict[str, str]], temperature: float = 0.7, 
             top_p: float = 0.9, max_tokens: int = 2048) -> Optional[str]:
        """
        聊天对话
        :param messages: 消息列表，格式：[{"role": "user", "content": "你好"}, ...]
        :param temperature: 温度参数，控制随机性
        :param top_p: 核采样参数
        :param max_tokens: 最大生成 token 数
        :return: AI 回复的文本
        """
        access_token = self.get_access_token()
        if not access_token:
            return None
        
        url = f"{self.base_url}/{self.model}"
        params = {"access_token": access_token}
        
        payload = {
            "messages": messages,
            "temperature": temperature,
            "top_p": top_p,
            "max_output_tokens": max_tokens
        }
        
        headers = {
            'Content-Type': 'application/json'
        }
        
        try:
            response = requests.post(url, params=params, json=payload, headers=headers)
            result = response.json()
            
            # 检查是否成功
            if "result" in result:
                return result["result"]
            elif "error_code" in result:
                print(f"API 调用失败：{result.get('error_msg', '')}")
                return None
            else:
                print(f"未知响应：{result}")
                return None
                
        except Exception as e:
            print(f"调用千帆 API 异常：{e}")
            return None
    
    def chat_with_context(self, user_message: str, context: List[Dict[str, str]] = None) -> str:
        """
        带上下文的聊天
        :param user_message: 用户消息
        :param context: 历史对话上下文
        :return: AI 回复
        """
        messages = []
        
        # 添加系统提示
        messages.append({
            "role": "system",
            "content": "你是一个专业的智能仓储管理系统助手，专门帮助用户处理仓储作业相关的查询和操作。请提供专业、准确、简洁的回答。"
        })
        
        # 添加历史上下文（如果有）
        if context:
            messages.extend(context[-5:])  # 最多保留最近 5 轮对话
        
        # 添加当前用户消息
        messages.append({
            "role": "user",
            "content": user_message
        })
        
        # 调用 API
        response = self.chat(messages)
        
        if response:
            return response
        else:
            return "抱歉，我现在无法回答这个问题，请稍后再试。"
    
    def generate_sql(self, intent: str, entities: Dict[str, Any]) -> Optional[str]:
        """
        根据意图和实体生成 SQL 查询
        :param intent: 用户意图
        :param entities: 实体信息
        :return: SQL 语句
        """
        prompt = f"""你是一个数据库专家，请根据以下信息生成 MySQL 查询语句：

意图：{intent}
实体：{json.dumps(entities, ensure_ascii=False)}

数据库表结构：
- products 表：id(主键), sku(商品编码), name(商品名称), category(类别), description(描述)
- inventory 表：id(主键), product_id(商品 ID), location(货位), quantity(数量), batch_number(批次号)

要求：
1. 只生成 SELECT 查询语句
2. 确保 SQL 语法正确
3. 只返回 SQL 语句本身，不要其他说明

SQL 语句："""
        
        messages = [{"role": "user", "content": prompt}]
        sql = self.chat(messages, temperature=0.1)  # 低温度保证稳定性
        
        if sql:
            # 清理可能的 Markdown 标记
            sql = sql.replace("```sql", "").replace("```", "").strip()
            return sql
        return None


# 测试代码
if __name__ == "__main__":
    # 测试示例
    api_key = "bce-v3/ALTAK-s0m50q4SEudc0SMKqMHfh/82a7ebcb41f08b1c4585f600e963d3a6f742df41"
    llm = QianfanLLM(api_key)
    
    print("测试千帆大模型 API:")
    print("-" * 60)
    
    # 测试简单对话
    response = llm.chat_with_context("你好，介绍一下你自己")
    print(f"用户：你好，介绍一下你自己")
    print(f"AI: {response}")
    print()
    
    # 测试仓储相关问题
    response = llm.chat_with_context("如何查询库存？")
    print(f"用户：如何查询库存？")
    print(f"AI: {response}")
    print()
