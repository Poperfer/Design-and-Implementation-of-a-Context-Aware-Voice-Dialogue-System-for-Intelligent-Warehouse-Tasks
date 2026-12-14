#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
词典服务模块
提供词典数据的加载、缓存和查询功能，供NLU模块使用
"""

import re
from typing import Dict, List, Optional, Set
from data_persistence.database_manager import DatabaseManager
from data_persistence.new_models import DictionaryEntry


class DictionaryService:
    """词典服务类 - 管理词典数据的加载和查询"""
    
    _instance = None
    _initialized = False
    
    def __new__(cls):
        """单例模式"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """初始化词典服务"""
        if DictionaryService._initialized:
            return
        
        self.db_manager = None
        self._cache: Dict[str, List[str]] = {}  # 按类型缓存的词条列表
        self._synonym_map: Dict[str, str] = {}  # 同义词到主词条的映射
        self._word_info: Dict[str, dict] = {}  # 词条详细信息
        self._loaded = False
        
        DictionaryService._initialized = True
    
    def _get_db_manager(self):
        """获取数据库管理器"""
        if self.db_manager is None:
            self.db_manager = DatabaseManager()
        return self.db_manager
    
    def reload(self):
        """重新加载词典数据"""
        self._loaded = False
        self._cache.clear()
        self._synonym_map.clear()
        self._word_info.clear()
        self.load_dictionaries()
    
    def load_dictionaries(self, force_reload: bool = False):
        """
        加载所有词典数据
        Args:
            force_reload: 是否强制重新加载
        """
        if self._loaded and not force_reload:
            return
        
        db_manager = self._get_db_manager()
        session = db_manager.get_session()
        
        try:
            # 查询所有启用的词条
            entries = session.query(DictionaryEntry).filter(
                DictionaryEntry.enabled == True
            ).order_by(DictionaryEntry.priority.asc()).all()
            
            # 按类型分组
            type_entries: Dict[str, List[DictionaryEntry]] = {}
            for entry in entries:
                dict_type = entry.dictionary_type
                if dict_type not in type_entries:
                    type_entries[dict_type] = []
                type_entries[dict_type].append(entry)
            
            # 构建缓存和映射
            for dict_type, type_entry_list in type_entries.items():
                words = []
                for entry in type_entry_list:
                    # 添加主词条
                    words.append(entry.word)
                    
                    # 存储词条信息
                    self._word_info[entry.word] = {
                        'id': entry.id,
                        'word': entry.word,
                        'type': entry.dictionary_type,
                        'synonyms': entry.synonyms,
                        'pinyin': entry.pinyin,
                        'category': entry.category,
                        'description': entry.description,
                        'priority': entry.priority,
                        'enabled': entry.enabled  # 添加 enabled 字段
                    }
                    
                    # 添加同义词映射
                    if entry.synonyms:
                        synonym_list = self._parse_synonyms(entry.synonyms)
                        for synonym in synonym_list:
                            # 同义词映射到主词条
                            self._synonym_map[synonym] = entry.word
                            words.append(synonym)
                
                self._cache[dict_type] = words
            
            self._loaded = True
            print(f"[词典服务] 已加载 {len(entries)} 条词条，{len(self._synonym_map)} 个同义词映射")
            
        except Exception as e:
            print(f"[词典服务] 加载失败：{e}")
            import traceback
            traceback.print_exc()
        finally:
            session.close()
    
    def _parse_synonyms(self, synonyms_str: str) -> List[str]:
        """
        解析同义词字符串
        Args:
            synonyms_str: 同义词字符串，支持逗号、分号、换行符分隔
        Returns:
            同义词列表
        """
        if not synonyms_str:
            return []
        # 支持多种分隔符
        synonyms = [s.strip() for s in re.split(r'[,;\n，；]', synonyms_str) if s.strip()]
        return synonyms
    
    def get_words_by_type(self, dict_type: str) -> List[str]:
        """
        获取指定类型的所有词条（包含同义词）
        Args:
            dict_type: 词典类型 (product, location, unit, action, category)
        Returns:
            词条列表
        """
        if not self._loaded:
            self.load_dictionaries()
        
        return self._cache.get(dict_type, [])
    
    def get_all_words(self) -> List[str]:
        """
        获取所有词条（包含同义词）
        Returns:
            所有词条列表
        """
        if not self._loaded:
            self.load_dictionaries()
        
        all_words = []
        for words in self._cache.values():
            all_words.extend(words)
        return all_words
    
    def get_main_word(self, word: str) -> Optional[str]:
        """
        获取词条的主词条
        Args:
            word: 可能是同义词或主词条
        Returns:
            主词条，如果不是同义词则返回自身
        """
        if not self._loaded:
            self.load_dictionaries()
        
        # 如果是同义词，返回主词条
        if word in self._synonym_map:
            return self._synonym_map[word]
        # 如果是主词条，返回自身
        if word in self._word_info:
            return word
        return None
    
    def replace_synonyms(self, text: str) -> str:
        """
        将文本中的同义词替换为主词条（最长匹配优先）
        
        遍历所有同义词，找到文本中最长的完全匹配项，
        将其替换为对应的主词条。
        
        Args:
            text: 原始文本
            
        Returns:
            替换后的文本
            
        示例:
            输入: "入库30斤牛肉"
            词典: {"公斤": {"synonyms": "斤,kilo"}}
            输出: "入库30公斤牛肉"
        """
        if not self._loaded:
            self.load_dictionaries()
        
        if not self._synonym_map:
            return text
        
        # 收集所有同义词，按长度降序排序（最长匹配优先）
        synonyms_sorted = sorted(
            self._synonym_map.keys(),
            key=len,
            reverse=True
        )
        
        # 记录已处理的位置，避免重复替换
        result = text
        processed_positions = set()
        
        for synonym in synonyms_sorted:
            # 在文本中查找所有该同义词的出现位置
            start = 0
            while True:
                pos = result.find(synonym, start)
                if pos == -1:
                    break
                
                # 检查这个位置是否已被处理
                if pos not in processed_positions:
                    # 获取主词条
                    main_word = self._synonym_map[synonym]
                    
                    # 替换同义词为主词条
                    result = result[:pos] + main_word + result[pos + len(synonym):]
                    
                    # 标记已处理的位置（主词条的每个字符位置）
                    for i in range(pos, pos + len(main_word)):
                        processed_positions.add(i)
                    
                    # 更新起始位置（跳过已替换的部分）
                    start = pos + len(main_word)
                else:
                    # 跳过已处理的位置
                    start = pos + len(synonym)
        
        return result
    
    def get_word_info(self, word: str) -> Optional[dict]:
        """
        获取词条详细信息
        Args:
            word: 词条（主词条或同义词）
        Returns:
            词条信息字典
        """
        if not self._loaded:
            self.load_dictionaries()
        
        # 先尝试直接查找
        if word in self._word_info:
            return self._word_info[word]
        
        # 如果是同义词，查找主词条信息
        if word in self._synonym_map:
            main_word = self._synonym_map[word]
            return self._word_info.get(main_word)
        
        return None
    
    def match_word(self, text: str, dict_types: List[str] = None) -> Optional[str]:
        """
        在文本中匹配词典词条
        Args:
            text: 待匹配的文本
            dict_types: 要搜索的词典类型列表，None表示所有类型
        Returns:
            匹配到的词条（主词条），如果没有匹配则返回None
        """
        if not self._loaded:
            self.load_dictionaries()
        
        if dict_types:
            # 只搜索指定类型
            search_words = []
            for dt in dict_types:
                search_words.extend(self._cache.get(dt, []))
        else:
            # 搜索所有类型
            search_words = self.get_all_words()
        
        # 按优先级排序（优先匹配较长的词）
        search_words.sort(key=lambda x: len(x), reverse=True)
        
        # 尝试匹配
        for word in search_words:
            if word in text:
                # 返回主词条
                return self.get_main_word(word)
        
        return None
    
    def get_synonym_regex(self, dict_type: str) -> str:
        """
        获取指定类型词典的正则表达式模式
        Args:
            dict_type: 词典类型
        Returns:
            正则表达式字符串
        """
        words = self.get_words_by_type(dict_type)
        if not words:
            return ''
        
        # 按长度排序，优先匹配较长的词
        words.sort(key=lambda x: len(x), reverse=True)
        
        # 转义特殊字符
        escaped_words = [re.escape(w) for w in words]
        
        return '|'.join(escaped_words)
    
    def get_synonym_map(self) -> Dict[str, str]:
        """
        获取同义词映射表
        Returns:
            同义词到主词条的映射字典
        """
        if not self._loaded:
            self.load_dictionaries()
        
        return self._synonym_map.copy()
    
    def is_word_enabled(self, word: str) -> bool:
        """
        检查词条是否启用
        Args:
            word: 词条（主词条或同义词）
        Returns:
            是否启用
        """
        if not self._loaded:
            self.load_dictionaries()
        
        # 先尝试直接查找主词条
        if word in self._word_info:
            return self._word_info[word].get('enabled', True)
        
        # 如果是同义词，查找主词条的启用状态
        if word in self._synonym_map:
            main_word = self._synonym_map[word]
            if main_word in self._word_info:
                return self._word_info[main_word].get('enabled', True)
        
        return False
    
    def get_intent_synonym_pattern(self, intent_type: str) -> str:
        """
        获取指定意图类型的同义词正则表达式模式
        
        从词典服务中加载动作类型（action）的词条，
        根据词条的category字段（对应意图类型）构建正则表达式。
        
        Args:
            intent_type: 意图类型 (query, add, delete, update, move)
            
        Returns:
            正则表达式字符串，如 "查询|查找|搜索|查看"
        """
        if not self._loaded:
            self.load_dictionaries()
        
        # 获取动作类型的词条
        action_words = self._cache.get('action', [])
        
        if not action_words:
            # 如果词典中没有数据，返回默认模式
            default_patterns = {
                'query': '查询|查找|查一下|看看|看一下',
                'add': '入库|添加|新增|上架',
                'delete': '出库|下架|删除|移除',
                'update': '更新|修改|变更|调整',
                'move': '移库|调拨|转移|移动',
            }
            return default_patterns.get(intent_type, '')
        
        # 筛选出该意图类型的词条（通过category字段）
        intent_words = []
        for word in action_words:
            word_info = self._word_info.get(word)
            if word_info and word_info.get('category') == intent_type:
                # 检查词条是否启用
                if word_info.get('enabled', True):
                    intent_words.append(word)
        
        # 如果没有找到匹配的词条，返回默认模式
        if not intent_words:
            default_patterns = {
                'query': '查询|查找|查一下|看看|看一下',
                'add': '入库|添加|新增|上架',
                'delete': '出库|下架|删除|移除',
                'update': '更新|修改|变更|调整',
                'move': '移库|调拨|转移|移动',
            }
            return default_patterns.get(intent_type, '')
        
        # 按长度排序，优先匹配较长的词
        intent_words.sort(key=lambda x: len(x), reverse=True)
        
        # 转义特殊字符并构建正则表达式
        escaped_words = [re.escape(w) for w in intent_words]
        
        return '|'.join(escaped_words)


# 全局词典服务实例
dictionary_service = DictionaryService()


def get_dictionary_service() -> DictionaryService:
    """获取全局词典服务实例"""
    return dictionary_service
