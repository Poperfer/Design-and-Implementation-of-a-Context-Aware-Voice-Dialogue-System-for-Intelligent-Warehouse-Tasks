#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
对话管理模块
基于对话状态机 (DSM) 的上下文管理
"""

from enum import Enum
from typing import Dict, List, Any, Optional
from datetime import datetime


class DialogueStateEnum(Enum):
    """对话状态枚举"""
    IDLE = "IDLE"  # 空闲状态
    ASK = "ASK"  # 追问槽位
    CONFIRM = "CONFIRM"  # 确认操作
    EXECUTE = "EXECUTE"  # 执行命令
    PROMPT = "PROMPT"  # 提示用户
    COMPLETE = "COMPLETE"  # 完成


class DialogueState:
    """对话状态类"""

    def __init__(self):
        self.current_state = DialogueStateEnum.IDLE
        self.current_intent = None  # 当前意图
        self.filled_slots = {}  # 已填充的槽位
        self.recent_entities = []  # 最近提及的实体
        self.dialog_history = []  # 对话历史
        self.max_history_length = 20  # 保留 20 轮对话上下文（增强上下文感知）
        self.task_context = {}  # 任务上下文（用于跨轮次参数继承）
        self.context_entities = {}  # 持久化上下文实体（跨轮次保留）
        self.last_intent_result = None  # 上一次意图执行结果

        # 多轮对话管理增强
        self.dialog_turn_count = 0  # 当前对话轮次计数
        self.max_dialog_turns = 20  # 最大对话轮次限制
        self.dialog_start_time = None  # 对话开始时间
        self.dialog_timeout = 1800  # 对话超时时间（秒），从5分钟延长到30分钟
        self.pending_confirm = False  # 是否有待确认的操作
        self.last_user_input = None  # 上一次用户输入
        self.repeat_count = 0  # 用户重复相同输入的次数

        # 上下文感知增强
        self.context_chain = []  # 操作链条：记录完整的操作历史序列
        self.scene_context = None  # 当前作业场景（入库/出库/盘点/移库）
        self.scene_start_time = None  # 场景开始时间
        self.ambiguity_state = None  # 歧义状态：存储待消解的歧义信息
        self.current_warehouse_id = None  # 当前仓库ID（用于上下文跟踪）
        
        # 用户信息
        self.user_id = None  # 用户ID
        self.user_name = None  # 用户名
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'current_state': self.current_state.value,
            'current_intent': self.current_intent,
            'filled_slots': self.filled_slots,
            'recent_entities': self.recent_entities,
            'dialog_history': self.dialog_history[-self.max_history_length:],
            'task_context': self.task_context,
            'context_entities': self.context_entities,
            'last_intent_result': self.last_intent_result,
            'context_chain': self.context_chain[-10:],  # 最近10条操作链
            'scene_context': self.scene_context,
            'ambiguity_state': self.ambiguity_state,
            'current_warehouse_id': self.current_warehouse_id,
            'user_id': self.user_id,
            'user_name': self.user_name
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DialogueState':
        """从字典加载"""
        state = cls()
        state.current_state = DialogueStateEnum(data.get('current_state', 'IDLE'))
        state.current_intent = data.get('current_intent')
        state.filled_slots = data.get('filled_slots', {})
        state.recent_entities = data.get('recent_entities', [])
        state.dialog_history = data.get('dialog_history', [])
        state.task_context = data.get('task_context', {})
        state.context_entities = data.get('context_entities', {})
        state.last_intent_result = data.get('last_intent_result')
        state.dialog_turn_count = data.get('dialog_turn_count', 0)
        state.dialog_start_time = data.get('dialog_start_time')
        state.context_chain = data.get('context_chain', [])
        state.scene_context = data.get('scene_context')
        state.ambiguity_state = data.get('ambiguity_state')
        state.user_id = data.get('user_id')
        state.user_name = data.get('user_name')
        return state
    
    def is_dialog_expired(self) -> bool:
        """检查对话是否已超时"""
        if not self.dialog_start_time:
            return False
        from datetime import datetime
        elapsed = (datetime.now() - self.dialog_start_time).total_seconds()
        return elapsed > self.dialog_timeout
    
    def increment_turn(self):
        """增加对话轮次"""
        self.dialog_turn_count += 1
        # 修复：如果是第一轮对话，或者对话已超时，重置开始时间
        if self.dialog_turn_count == 1 or not self.dialog_start_time or self.is_dialog_expired():
            from datetime import datetime
            self.dialog_start_time = datetime.now()
    
    def check_repeat_input(self, user_input: str) -> bool:
        """检查用户是否重复输入相同内容"""
        if self.last_user_input == user_input:
            self.repeat_count += 1
            return True
        self.last_user_input = user_input
        self.repeat_count = 0
        return False
    
    def reset_dialog(self):
        """重置对话状态"""
        self.dialog_turn_count = 0
        self.dialog_start_time = None
        self.pending_confirm = False
        self.last_user_input = None
        self.repeat_count = 0


class DialogueStateMachine:
    """对话状态机"""
    
    def __init__(self):
        self.state = DialogueState()
        
        # 各意图所需的槽位
        self.intent_slots = {
            'query': ['product'],  # 查询只需要product，sku和location是查询目标而非条件
            'query_quantity': ['product'],
            'query_location': ['product'],
            'add': ['product', 'quantity'],  # location 设为可选，语音入库时可自动分配
            'delete': ['product', 'sku'],
            'update': ['product'],  # update只需要product，具体更新字段由entities决定
            'move': ['product', 'sku', 'from_location', 'to_location'],
            'inventory': [],  # 盘点不需要必填槽位，可以全盘
            'batch': ['operations'],  # 批量操作需要操作列表
        }
        
        # 可选槽位（如果缺失不会追问）
        self.optional_slots = {
            'add': ['location', 'sku'],  # 入库时货位和SKU可选
            'inventory': ['category', 'product'],  # 盘点时类别和商品可选
            'delete': ['sku'],  # 出库时SKU可选
        }
        
        # 场景定义：不同作业场景的意图分组
        self.scene_definitions = {
            'inbound': {
                'name': '入库场景',
                'intents': ['add', 'update'],  # update用于上架
                'keywords': ['入库', '上架', '存放', '放入', '储存', '进货', '收货'],
                'priority': 1
            },
            'outbound': {
                'name': '出库场景',
                'intents': ['delete', 'update'],  # update用于下架/出库
                'keywords': ['出库', '下架', '取出', '发货', '领料', '取货'],
                'priority': 2
            },
            'inventory': {
                'name': '盘点场景',
                'intents': ['inventory', 'query', 'query_quantity', 'query_location'],
                'keywords': ['盘点', '清点', '统计', '核对', '查库'],
                'priority': 3
            },
            'relocation': {
                'name': '移库场景',
                'intents': ['move'],
                'keywords': ['移库', '移动', '转移', '调拨', '搬运'],
                'priority': 4
            }
        }
        
        # 歧义检测规则
        self.ambiguity_rules = {
            'missing_product': {
                'intents': ['add', 'delete', 'update', 'move'],
                'condition': lambda slots: not slots.get('product'),
                'message': '请指定要操作的商品名称'
            },
            'missing_quantity': {
                'intents': ['add'],
                'condition': lambda slots: not slots.get('quantity'),
                'message': '请说明入库数量'
            },
            'multiple_products': {
                'intents': ['query', 'add', 'delete', 'update'],
                'condition': lambda slots, matches=None: matches and len(matches) > 1,
                'message': '找到多个匹配商品，请明确指定'
            },
            'quantity_exceeds_stock': {
                'intents': ['delete'],
                'condition': lambda slots, stock=None: stock and slots.get('quantity') and int(slots.get('quantity', 0)) > stock,
                'message': '出库数量超过当前库存'
            },
            'ambiguous_location': {
                'intents': ['move'],
                'condition': lambda slots: not slots.get('from_location') or not slots.get('to_location'),
                'message': '请明确原货位和目标货位'
            }
        }
        
        # 状态转移规则
        self.state_transitions = {
            DialogueStateEnum.IDLE: self._handle_idle_state,
            DialogueStateEnum.ASK: self._handle_ask_state,
            DialogueStateEnum.CONFIRM: self._handle_confirm_state,
            DialogueStateEnum.EXECUTE: self._handle_execute_state,
            DialogueStateEnum.PROMPT: self._handle_prompt_state,
            DialogueStateEnum.COMPLETE: self._handle_complete_state,
        }
    
    def process_nlu_result(self, nlu_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        处理 NLU 解析结果
        返回：系统响应
        """
        intent = nlu_result.get('intent')
        entities = nlu_result.get('entities', {})
        confidence = nlu_result.get('confidence', 0)
        original_text = nlu_result.get('original_text', '')
        
        # 多轮对话管理：检查对话是否超时
        if self.state.is_dialog_expired():
            print(f"[多轮对话] 对话已超时，重置状态")
            self.reset()
            return {
                'text': '对话已超时，请重新输入指令。',
                'action': 'timeout',
                'intent': None
            }
        
        # 多轮对话管理：增加轮次计数
        self.state.increment_turn()
        
        # 多轮对话管理：检查轮次限制
        if self.state.dialog_turn_count > self.state.max_dialog_turns:
            print(f"[多轮对话] 超过最大轮次限制({self.state.max_dialog_turns})")
            self.reset()
            return {
                'text': '对话轮次过多，请简化指令后重试。',
                'action': 'too_many_turns',
                'intent': None
            }
        
        # 多轮对话管理：检查重复输入
        if self.state.check_repeat_input(original_text):
            if self.state.repeat_count >= 2:
                print(f"[多轮对话] 检测到重复输入{self.state.repeat_count}次")
                return {
                    'text': '检测到重复输入，如需帮助请说"帮助"。',
                    'action': 'repeat_input',
                    'intent': None
                }
        
        # 将原始文本添加到实体中，用于确认状态识别
        if original_text:
            entities['raw_input'] = original_text
        
        # 记录对话历史
        self._add_to_history('user', original_text)
        
        # 更新当前意图和实体
        if confidence >= 0.6:
            self.state.current_intent = intent
            self._update_entities(entities)
        
        # 根据当前状态进行处理
        current_state = self.state.current_state
        
        # 如果当前状态是 COMPLETE/EXECUTE，且有新的高置信度意图，重置状态
        # 这确保了每次新的请求都能被正确处理
        if current_state in (DialogueStateEnum.COMPLETE, DialogueStateEnum.EXECUTE) and confidence >= 0.6:
            current_state = DialogueStateEnum.IDLE
            self.state.current_state = DialogueStateEnum.IDLE
            # 清空已填充的槽位，避免旧数据污染新操作
            self.state.filled_slots = {}
            # 清空当前意图，让新意图重新设置
            self.state.current_intent = None
        
        handler = self.state_transitions.get(current_state, self._handle_idle_state)
        response = handler(intent, entities, confidence)
        
        # 记录系统响应
        if isinstance(response, str):
            self._add_to_history('system', response)
        elif isinstance(response, dict):
            self._add_to_history('system', response.get('text', ''))
        
        return response
    
    def _handle_idle_state(self, intent: str, entities: Dict, confidence: float) -> Dict[str, Any]:
        """处理空闲状态 - 免确认直通执行，集成场景检测和歧义消解"""
        if confidence < 0.6:
            self.state.current_state = DialogueStateEnum.PROMPT
            return {
                'text': '抱歉，我没有听清楚，请再说一遍。',
                'action': 'reprompt'
            }
        
        # 场景检测：识别当前作业场景
        original_text = entities.get('raw_input', '')
        detected_scene = self.detect_scene(original_text, intent)
        if detected_scene:
            self.update_scene_context(detected_scene)
        
        # 将传入的实体同步到 filled_slots（确保槽位数据正确）
        entity_mapping = {'product_name': 'product'}
        for key, value in entities.items():
            if key != 'raw_input':
                slot_key = entity_mapping.get(key, key)
                self.state.filled_slots[slot_key] = value
        
        # 获取关联上下文
        related_context = self.get_related_context(intent, self.state.filled_slots)
        if related_context:
            print(f"[上下文关联] 发现关联上下文: {related_context}")
        
        # 追踪上下文使用情况
        context_used = {
            'referenceResolved': False,
            'inheritedIntent': None,
            'inheritedProduct': None,
            'inheritedSlots': []
        }
        
        # 检查是否使用了指代消解
        reference_words = ['它', '这个', '那个', '其', '该', '这', '那', '此', '上面', '刚才', '之前', '上次']
        action_references = ['继续', '再来', '也是', '同样的', '再', '还要']
        has_reference = any(word in original_text for word in reference_words)
        has_action_ref = any(word in original_text for word in action_references)
        
        if has_reference or has_action_ref:
            context_used['referenceResolved'] = True
            # 记录继承了什么
            if self.state.context_entities.get('product'):
                context_used['inheritedProduct'] = self.state.context_entities.get('product')
            if self.state.last_intent_result:
                context_used['inheritedIntent'] = self._get_intent_display_name(
                    self.state.last_intent_result.get('intent', '')
                )
        
        # 检查是否需要补充槽位
        required_slots = self.intent_slots.get(intent, [])
        missing_slots = self._check_missing_slots(required_slots, intent)
        
        if missing_slots:
            # 尝试从关联上下文中补充
            for slot in missing_slots[:]:
                inherited_key = f'inherited_{slot}'
                if inherited_key in related_context:
                    self.state.filled_slots[slot] = related_context[inherited_key]
                    missing_slots.remove(slot)
                    context_used['inheritedSlots'].append(slot)
                    print(f"[上下文继承] 从历史操作继承 {slot}: {related_context[inherited_key]}")
            
            if missing_slots:
                # 检测歧义并生成追问
                ambiguity = self.detect_ambiguity(intent, self.state.filled_slots)
                if ambiguity:
                    clarification = self.generate_clarification(ambiguity)
                    return {
                        **clarification,
                        'intent': intent,
                        'slots': self.state.filled_slots.copy(),
                        'missing_slots': missing_slots,
                        'scene': detected_scene,
                        'context_used': context_used if context_used['referenceResolved'] or context_used['inheritedSlots'] else None
                    }
                
                # 没有歧义，进入追问状态
                self.state.current_state = DialogueStateEnum.ASK
                return self._ask_for_slots(missing_slots)
        
        # 槽位完整，免确认直接执行
        self.state.current_state = DialogueStateEnum.EXECUTE
        
        # 判断是否需要确认（高风险操作）
        needs_confirm = self._needs_confirmation(intent, self.state.filled_slots)
        if needs_confirm:
            self.state.current_state = DialogueStateEnum.CONFIRM
            intent_name = self._get_intent_display_name(intent)
            
            # 特殊处理批量操作的确认文本
            if intent == 'batch' and 'operations' in self.state.filled_slots:
                operations = self.state.filled_slots['operations']
                batch_info = self._format_batch_operations_info(operations)
                return {
                    'text': f'⚠️ 即将执行批量{intent_name}：{batch_info}。确认执行吗？',
                    'action': 'confirm',
                    'intent': intent,
                    'slots': self.state.filled_slots.copy(),
                    'scene': detected_scene,
                    'context_used': context_used if context_used['referenceResolved'] or context_used['inheritedSlots'] else None,
                    'high_risk': True,
                    'dialog_state': self.state.current_state.value,
                    'dialog_turn': self.state.dialog_turn_count,
                    'context_chain': self.state.context_chain[-5:] if self.state.context_chain else []
                }
            else:
                slots_info = self._format_slots_info(self.state.filled_slots)
                return {
                    'text': f'⚠️ 即将执行{intent_name}操作：{slots_info}。确认执行吗？',
                    'action': 'confirm',
                    'intent': intent,
                    'slots': self.state.filled_slots.copy(),
                    'scene': detected_scene,
                    'context_used': context_used if context_used['referenceResolved'] or context_used['inheritedSlots'] else None,
                    'high_risk': True,
                    'dialog_state': self.state.current_state.value,
                    'dialog_turn': self.state.dialog_turn_count,
                    'context_chain': self.state.context_chain[-5:] if self.state.context_chain else []
                }
        
        return {
            'text': '正在执行操作...',
            'action': 'execute',
            'intent': intent,
            'slots': self.state.filled_slots.copy(),
            'scene': detected_scene,
            'context_hint': related_context.get('scene_name') if related_context else None,
            'context_used': context_used if context_used['referenceResolved'] or context_used['inheritedSlots'] else None,
            'dialog_state': self.state.current_state.value,
            'dialog_turn': self.state.dialog_turn_count,
            'context_chain': self.state.context_chain[-5:] if self.state.context_chain else []
        }
    
    def _needs_confirmation(self, intent: str, slots: Dict[str, Any]) -> bool:
        """判断操作是否需要确认"""
        # 只有批量操作和大批量单操作需要确认
        # delete和add操作都免确认直通执行，提升语音操作流畅性
        # 如有误操作可通过撤销功能回滚
        
        # 批量操作需要确认
        if intent == 'batch':
            return True
        
        # 大批量操作需要确认（将数量转为整数比较）
        quantity = slots.get('quantity', 0)
        if isinstance(quantity, str):
            try:
                quantity = int(quantity)
            except (ValueError, TypeError):
                quantity = 0
        
        # 数量超过100的操作需要确认
        if quantity >= 100:
            return True
        
        return False
    
    def _handle_ask_state(self, intent: str, entities: Dict, confidence: float) -> Dict[str, Any]:
        """处理追问状态"""
        # 更新实体信息
        self._update_entities(entities)
        
        # 在追问状态下，即使用户输入被识别为 chat 或置信度较低，也可能是有效的槽位填充
        # 例如：系统问"请问是什么商品？"，用户回答"苹果"（可能被识别为 chat）
        original_text = entities.get('raw_input', '')
        
        # 如果当前正在追问 product 槽位，且用户输入包含商品名特征
        if self.state.task_context.get('asking_slot') == 'product':
            # 尝试从上下文中提取商品名
            if self.state.context_entities.get('product'):
                # 从最近上下文中获取商品名
                self.state.filled_slots['product'] = self.state.context_entities.get('product')
                print(f"[追问处理] 从上下文提取商品：{self.state.filled_slots['product']}")
            elif len(original_text) >= 1 and intent in ('chat', 'query'):
                # 短语可能是商品名，直接使用原始文本作为商品名
                self.state.filled_slots['product'] = original_text
                print(f"[追问处理] 使用用户输入作为商品：{original_text}")
        
        # 特殊处理：用户回答货位信息（如"放到A01"、"A01货位"）
        # 这种情况通常是在补充之前入库操作缺失的货位
        if self.state.task_context.get('asking_slot') == 'location' and original_text:
            # 尝试从文本中提取货位信息
            import re
            location_patterns = [
                r'(?:放到|移到|搬到|放在|存到|入到)?\s*([A-Z]?\d+[A-Z]?\d*)\s*(?:货位|位置|库位|仓位)?',
                r'([A-Z]\d{2,3})\s*(?:货位|位置|库位|仓位)?',
                r'(?:货位|位置|库位|仓位)\s*([A-Z]?\d+[A-Z]?\d*)',
            ]
            for pattern in location_patterns:
                match = re.search(pattern, original_text, re.IGNORECASE)
                if match:
                    location = match.group(1).upper()
                    self.state.filled_slots['location'] = location
                    print(f"[追问处理] 从用户输入提取货位：{location}")
                    break
        
        # 检查槽位是否已填满
        required_slots = self.intent_slots.get(self.state.current_intent, [])
        missing_slots = self._check_missing_slots(required_slots, self.state.current_intent)
        
        if missing_slots:
            # 继续追问下一个缺失的槽位
            return self._ask_for_slots(missing_slots)
        else:
            # 所有槽位已收集完整，进入确认状态
            self.state.current_state = DialogueStateEnum.CONFIRM
            intent_name = self._get_intent_display_name(self.state.current_intent)
            
            # 特殊处理批量操作的确认文本
            if self.state.current_intent == 'batch' and 'operations' in self.state.filled_slots:
                operations = self.state.filled_slots['operations']
                batch_info = self._format_batch_operations_info(operations)
                return {
                    'text': f'信息已收集完整：{batch_info}。确认执行批量{intent_name}吗？（请说"确认"或"取消"）',
                    'action': 'confirm',
                    'intent': self.state.current_intent,
                    'slots': self.state.filled_slots.copy()
                }
            else:
                slots_info = self._format_slots_info(self.state.filled_slots)
                return {
                    'text': f'信息已收集完整：{slots_info}。确认执行{intent_name}操作吗？（请说"确认"或"取消"）',
                    'action': 'confirm',
                    'intent': self.state.current_intent,
                    'slots': self.state.filled_slots.copy()
                }
    
    def _format_slots_info(self, slots: Dict[str, Any]) -> str:
        """格式化槽位信息用于显示"""
        slot_names = {
            'product': '商品',
            'sku': 'SKU',
            'quantity': '数量',
            'location': '货位',
            'from_location': '原货位',
            'to_location': '目标货位',
            'category': '类别',
        }
        info_parts = []
        for key, value in slots.items():
            if key != 'raw_input' and value:
                # 特殊处理批量操作的 operations
                if key == 'operations' and isinstance(value, list):
                    continue  # 跳过 operations，由专门函数处理
                name = slot_names.get(key, key)
                info_parts.append(f"{name}: {value}")
        return "，".join(info_parts) if info_parts else "无"
    
    def _format_batch_operations_info(self, operations: List[Dict[str, Any]]) -> str:
        """格式化批量操作信息用于显示"""
        if not operations or not isinstance(operations, list):
            return "无"
        
        parts = []
        for op in operations:
            product = op.get('product', '未知商品')
            quantity = op.get('quantity', 0)
            unit = op.get('unit', '件')
            parts.append(f"{product}{quantity}{unit}")
        
        return "、".join(parts)
    
    def _handle_confirm_state(self, intent: str, entities: Dict, confidence: float) -> Dict[str, Any]:
        """处理确认状态"""
        user_input = entities.get('raw_input', '').lower()
        
        # 检查用户是否确认
        confirm_words = ['确认', '确定', '是的', '对的', '对', '好的', '好', '行', '可以', 'yes', 'ok', '嗯', '嗯嗯']
        cancel_words = ['取消', '不了', '不用', '不要', '否', '不对', 'no', '算了']
        
        if any(word in user_input for word in confirm_words):
            self.state.current_state = DialogueStateEnum.EXECUTE
            return {
                'text': '正在执行操作...',
                'action': 'execute',
                'intent': self.state.current_intent,
                'slots': self.state.filled_slots.copy(),
                'dialog_state': self.state.current_state.value,
                'dialog_turn': self.state.dialog_turn_count,
                'context_chain': self.state.context_chain[-5:] if self.state.context_chain else []
            }
        elif any(word in user_input for word in cancel_words):
            self.state.current_state = DialogueStateEnum.IDLE
            self._clear_state()
            return {
                'text': '操作已取消。',
                'action': 'cancel',
                'dialog_state': self.state.current_state.value,
                'dialog_turn': self.state.dialog_turn_count,
                'context_chain': []
            }
        else:
            return {
                'text': '请明确回复"确认"或"取消"。',
                'action': 'reprompt',
                'dialog_state': self.state.current_state.value,
                'dialog_turn': self.state.dialog_turn_count,
                'context_chain': self.state.context_chain[-5:] if self.state.context_chain else []
            }
    
    def _handle_execute_state(self, intent: str, entities: Dict, confidence: float) -> Dict[str, Any]:
        """处理执行状态"""
        # 执行实际操作（由上层调用者处理）
        self.state.current_state = DialogueStateEnum.COMPLETE
        
        # 记录操作到上下文链条
        self._add_to_context_chain(intent, self.state.filled_slots)
        
        return {
            'text': f'{intent}操作执行完成。',
            'action': 'complete',
            'intent': intent,
            'slots': self.state.filled_slots.copy(),
            'scene': self.state.scene_context
        }
    
    def _handle_prompt_state(self, intent: str, entities: Dict, confidence: float) -> Dict[str, Any]:
        """处理提示状态"""
        self.state.current_state = DialogueStateEnum.IDLE
        return {
            'text': '请问有什么可以帮助您的？您可以查询库存、上架货物、下架货物等。',
            'action': 'prompt'
        }
    
    def _handle_complete_state(self, intent: str, entities: Dict, confidence: float) -> Dict[str, Any]:
        """处理完成状态"""
        # 保存上一次意图执行结果
        self.set_last_intent_result(self.state.current_intent or intent, self.state.filled_slots.copy())

        # 询问是否继续其他操作
        self.state.current_state = DialogueStateEnum.IDLE

        # 保留任务上下文用于后续指代
        if self.state.filled_slots:
            self.state.task_context = self.state.filled_slots.copy()

        self._clear_state()

        return {
            'text': '还有其他需要帮助的吗？',
            'action': 'idle',
            'dialog_state': self.state.current_state.value,
            'dialog_turn': self.state.dialog_turn_count,
            'context_chain': self.state.context_chain[-5:] if self.state.context_chain else []
        }
    
    def _ask_for_slots(self, missing_slots: List[str]) -> Dict[str, Any]:
        """追问缺失的槽位"""
        if not missing_slots:
            return {'text': '', 'action': 'none'}
        
        slot = missing_slots[0]
        questions = {
            'product': '请问是什么商品？',
            'sku': '请问 SKU 编号是多少？',
            'quantity': '请问数量是多少？',
            'location': '请问货位位置在哪里？',
            'from_location': '请问从哪个货位移出？',
            'to_location': '请问移到哪个货位？',
            'category': '请问是什么类别的商品？',
        }
        
        question = questions.get(slot, '请提供更多信息。')
        
        # 记录当前正在追问的槽位
        self.state.task_context['asking_slot'] = slot
        
        return {
            'text': question,
            'action': 'ask',
            'missing_slot': slot,
            'missing_slots': missing_slots
        }
    
    def _get_intent_display_name(self, intent: str) -> str:
        """获取意图的显示名称"""
        intent_names = {
            'query': '查询库存',
            'query_quantity': '查询数量',
            'query_location': '查询货位',
            'add': '入库',
            'delete': '出库',
            'update': '更新库存',
            'move': '移库',
            'inventory': '盘点',
        }
        return intent_names.get(intent, intent)
    
    def _check_missing_slots(self, required_slots: List[str], intent: str = None) -> List[str]:
        """检查缺失的槽位"""
        missing = []
        # 获取当前意图的可选槽位
        optional = self.optional_slots.get(intent, []) if intent else []
        
        for slot in required_slots:
            if slot not in self.state.filled_slots and slot not in optional:
                missing.append(slot)
        return missing
    
    def _update_entities(self, entities: Dict[str, Any]):
        """更新实体信息"""
        # 实体名称映射：将NLU提取的实体名映射到槽位名
        entity_mapping = {
            'product_name': 'product',  # product_name 映射到 product 槽位
        }
        
        # 检测是否是批量操作
        is_batch = entities.get('is_batch', False)

        # 如果是批量操作，清空可能存在的旧槽位，只保留批量操作信息
        if is_batch and 'operations' in entities:
            # 清空 filled_slots 中可能存在的残留数据
            self.state.filled_slots = {
                'base_intent': entities.get('base_intent'),
                'is_batch': entities.get('is_batch', True),
                'operations': entities.get('operations', [])
            }
            # 同时更新持久化上下文实体
            for key, value in self.state.filled_slots.items():
                self.state.context_entities[key] = value

            # 修复：如果是批量操作，更新当前意图为batch
            if self.state.current_intent == 'chat':
                self.state.current_intent = 'batch'
        else:
            # 非批量操作，正常更新槽位
            print(f"[_update_entities] 开始更新: entities={entities}")
            for key, value in entities.items():
                if key != 'raw_input':
                    # 映射实体名到槽位名
                    slot_key = entity_mapping.get(key, key)
                    self.state.filled_slots[slot_key] = value
                    
                    # 重要：如果商品名为空，不要覆盖context_entities中的有效商品名
                    # 这样可以保留指代消解所需的上下文信息
                    if slot_key == 'product' and (not value or value.strip() == ''):
                        print(f"[_update_entities] 跳过空商品名更新，保留上下文商品名: {self.state.context_entities.get('product')}")
                        # 不更新context_entities中的product，保留之前的值
                        continue
                    
                    # 同时更新持久化上下文实体
                    self.state.context_entities[slot_key] = value
                    print(f"[_update_entities] 更新 context_entities[{slot_key}] = {value}")
            
            # 特殊处理：将 unit 也同步保存为 sku，确保出库等操作能获取单位信息
            if 'unit' in entities and 'sku' not in entities:
                self.state.filled_slots['sku'] = entities['unit']
                self.state.context_entities['sku'] = entities['unit']

        # 更新最近提及的实体
        for key, value in entities.items():
            if key != 'raw_input':
                self.state.recent_entities.append({'type': key, 'value': value, 'timestamp': datetime.now().isoformat()})
        
        # 保持实体列表长度（扩展到20条）
        if len(self.state.recent_entities) > 20:
            self.state.recent_entities = self.state.recent_entities[-20:]
    
    def _add_to_history(self, role: str, text: str):
        """添加对话到历史记录"""
        self.state.dialog_history.append({
            'role': role,
            'text': text,
            'timestamp': datetime.now().isoformat()
        })
        
        # 保持历史记录长度（扩展到max_history_length * 2 = 20条）
        if len(self.state.dialog_history) > self.state.max_history_length * 2:
            self.state.dialog_history = self.state.dialog_history[-self.state.max_history_length * 2:]

    def _clear_state(self):
        """清除状态（保留任务上下文和持久化实体）"""
        self.state.current_state = DialogueStateEnum.IDLE
        self.state.current_intent = None
        self.state.filled_slots = {}
        # 不清除recent_entities，保留最近实体供后续引用
        # 不清除context_entities，保留持久化上下文

    def resolve_reference(self, text: str) -> Dict[str, Any]:
        """
        指代消解
        处理“它”、“这个”、“那个”等指代词
        增强版：支持从上下文历史中提取实体，支持更多指代模式
        """
        print(f"[DEBUG resolve_reference] 输入文本: '{text}'")
        print(f"[DEBUG resolve_reference] context_entities: {self.state.context_entities}")
            
        # 指代词列表
        reference_words = ['它', '这个', '那个', '其', '该', '这', '那', '此', '上面', '刚才', '之前', '上次']
        
        # 动作相关指代
        action_references = {
            '继续': 'continue',
            '再来': 'repeat',
            '也是': 'same',
            '同样的': 'same',
            '再': 'repeat',
            '还要': 'continue'
        }
        
        resolved = {}
        
        # 检查是否有指代词
        has_reference = any(word in text for word in reference_words)
        has_action_ref = any(word in text for word in action_references.keys())
        
        if has_reference:
            # 从持久化上下文中获取最近提及的实体
            if self.state.context_entities:
                resolved.update(self.state.context_entities)
            
            # 从任务上下文中获取（排除系统保留字段）
            if self.state.task_context:
                for key, value in self.state.task_context.items():
                    if key not in ['asking_slot', 'last_response']:
                        resolved[key] = value
            
            # 从最近实体列表中获取（按类型分组取最新）
            if self.state.recent_entities:
                entity_types = ['product', 'product_name', 'location', 'sku', 'quantity', 'category']
                for entity_type in entity_types:
                    for entity in reversed(self.state.recent_entities):
                        if entity.get('type') in [entity_type, f'{entity_type}_name']:
                            resolved[entity_type] = entity.get('value')
                            break
        
        if has_action_ref:
            # 从上一次意图执行结果中获取
            if self.state.last_intent_result:
                resolved['last_intent'] = self.state.last_intent_result.get('intent')
                resolved['reference_action'] = action_references.get(
                    next((w for w in action_references.keys() if w in text), None)
                )
                # 继承上次的槽位，但允许覆盖
                last_slots = self.state.last_intent_result.get('slots', {})
                for key, value in last_slots.items():
                    if key not in resolved and key != 'raw_input':
                        resolved[key] = value
        
        # 特殊处理：数量查询指代
        if any(w in text for w in ['它', '这个', '那个']) and any(w in text for w in ['数量', '多少', '几个', '几件']):
            if self.state.context_entities.get('product'):
                resolved['product'] = self.state.context_entities.get('product')
                resolved['query_target'] = 'quantity'
                resolved['intent_hint'] = 'query_quantity'
        
        # 特殊处理：位置查询指代
        if any(w in text for w in ['它', '这个', '那个']) and any(w in text for w in ['位置', '在哪', '货位', '哪里', '什么地方']):
            if self.state.context_entities.get('product'):
                resolved['product'] = self.state.context_entities.get('product')
                resolved['query_target'] = 'location'
                resolved['intent_hint'] = 'query_location'
        
        # 特殊处理："还有呢"、"其他的呢" - 延续上次查询意图
        if any(w in text for w in ['还有', '其他', '剩下的']):
            if self.state.last_intent_result:
                last_intent = self.state.last_intent_result.get('intent')
                if last_intent and last_intent.startswith('query'):
                    resolved['intent_hint'] = last_intent
                    # 保留上次的查询对象
                    last_slots = self.state.last_intent_result.get('slots', {})
                    resolved.update({k: v for k, v in last_slots.items() if k != 'raw_input'})
        
        # 特殊处理："给它再入库"、"给它出库" - 指代词+操作动词组合
        # 当用户说"给它再XX"时，"它"指代上下文中的商品，同时表达操作意图
        if '它' in text and any(op in text for op in ['入库', '出库', '上架', '下架', '添加', '删除']):
            if self.state.context_entities.get('product'):
                resolved['product'] = self.state.context_entities.get('product')
                # 继承其他相关属性
                if self.state.context_entities.get('sku'):
                    resolved['sku'] = self.state.context_entities.get('sku')
                if self.state.context_entities.get('unit'):
                    resolved['unit'] = self.state.context_entities.get('unit')
                if self.state.context_entities.get('location'):
                    resolved['location'] = self.state.context_entities.get('location')
                print(f"[指代消解] 识别'它'指代商品'{resolved['product']}'，并继承相关属性")
        
        # 新增：智能意图推断 - 根据上下文推断用户可能的意图
        resolved = self._infer_intent_from_context(text, resolved)
        
        # 新增：时间上下文处理
        resolved = self._handle_time_context(text, resolved)
        
        return resolved
    
    def _infer_intent_from_context(self, text: str, resolved: Dict[str, Any]) -> Dict[str, Any]:
        """
        根据上下文智能推断用户意图
        
        例如：
        - 刚查询过某商品，用户说"入库" -> 推断为对该商品入库
        - 刚操作过某货位，用户说"查询" -> 推断为查询该货位
        
        重要：推断意图时需要检查该意图类型是否被禁用
        """
        # 如果已经有明确意图，不需要推断
        if resolved.get('intent_hint'):
            return resolved
        
        # 检查意图类型是否被禁用
        try:
            from natural_language_processing.nlu_module import get_rule_engine
            rule_engine = get_rule_engine()
        except Exception as e:
            print(f"[上下文意图推断] 获取规则引擎失败: {e}")
            rule_engine = None
        
        # 简短短语意图推断
        short_phrases = {
            '入库': 'add',
            '出库': 'delete',
            '查询': 'query',
            '盘点': 'count',
            '移库': 'move',
        }
        
        for phrase, intent in short_phrases.items():
            if phrase in text and len(text) <= len(phrase) + 5:  # 短语+少量修饰
                # 检查该意图类型是否被禁用
                if rule_engine and not rule_engine.is_intent_type_enabled(intent):
                    print(f"[上下文意图推断] 意图类型 '{intent}' 已被禁用，跳过从短语'{text}'推断意图")
                    continue
                
                # 检查是否有上下文商品可以关联
                if self.state.context_entities.get('product'):
                    resolved['intent_hint'] = intent
                    resolved['product'] = self.state.context_entities.get('product')
                    # 同时继承上下文中的单位信息（用于出库等需要单位的操作）
                    if self.state.context_entities.get('sku'):
                        resolved['sku'] = self.state.context_entities.get('sku')
                    if self.state.context_entities.get('unit'):
                        resolved['unit'] = self.state.context_entities.get('unit')
                    print(f"[上下文感知] 从短语'{text}'推断意图'{intent}'，上下文商品='{resolved['product']}'（将被NLU实体覆盖）")
                break
        
        return resolved
    
    def _handle_time_context(self, text: str, resolved: Dict[str, Any]) -> Dict[str, Any]:
        """
        处理时间相关的上下文
        
        例如：
        - "昨天入库的" -> 关联到昨天的操作记录
        - "上次的" -> 关联到最近的操作
        """
        time_keywords = {
            '昨天': 'yesterday',
            '今天': 'today',
            '上周': 'last_week',
            '上周的': 'last_week',
            '最近': 'recent',
            '最近的': 'recent',
            '上次': 'last_time',
            '上次的': 'last_time',
        }
        
        for keyword, time_ref in time_keywords.items():
            if keyword in text:
                resolved['time_reference'] = time_ref
                # 如果有上次操作记录，关联时间信息
                if time_ref in ['last_time', 'recent'] and self.state.last_intent_result:
                    last_time = self.state.last_intent_result.get('timestamp')
                    if last_time:
                        resolved['reference_time'] = last_time
                break
        
        return resolved
    
    def merge_with_context(self, entities: Dict[str, Any], text: str) -> Dict[str, Any]:
        """
        将指代消解结果合并到实体中
        
        Args:
            entities: NLU提取的实体
            text: 原始文本
            
        Returns:
            合并后的实体字典
        """
        resolved = self.resolve_reference(text)
        
        # 合并策略：NLU提取的实体优先，指代消解结果补充
        merged = resolved.copy()
        
        # 检查NLU是否提取了新的商品名（product_name 或 product）
        nlu_product = entities.get('product') or entities.get('product_name', '')
        nlu_has_product = bool(nlu_product)
        
        # 检测NLU提取的商品名是否包含指代词（如"给它再"、"这个"、"那个"等）
        reference_indicators = ['给它', '这个', '那个', '该', '此', '上述', '刚才', '之前']
        nlu_product_has_reference = any(indicator in str(nlu_product) for indicator in reference_indicators)
        
        # 调试日志
        print(f"[merge_with_context] NLU实体: {entities}")
        print(f"[merge_with_context] 解析结果: {resolved}")
        print(f"[merge_with_context] NLU有商品名: {nlu_has_product}, 包含指代词: {nlu_product_has_reference}")
        
        # 如果NLU提取的商品名包含指代词，优先使用指代消解的结果
        if nlu_product_has_reference and 'product' in resolved:
            print(f"[merge_with_context] NLU商品名'{nlu_product}'包含指代词，使用指代消解结果'{resolved['product']}'")
            # 保留NLU的其他实体（数量、单位等），但商品名使用指代消解的结果
            entities_copy = entities.copy()
            entities_copy['product'] = resolved['product']
            entities_copy['product_name'] = resolved['product']
            # 移除包含指代词的错误商品名
            if 'product_name' in entities_copy and any(indicator in str(entities_copy['product_name']) for indicator in reference_indicators):
                del entities_copy['product_name']
            entities = entities_copy
            nlu_has_product = False  # 标记为NLU没有有效的独立商品名
        
        # 如果NLU提取了新的商品名（且不包含指代词），清除resolved中的旧商品信息，避免上下文污染
        if nlu_has_product and 'product' in merged:
            # NLU提取了新商品，不使用上下文中的旧商品
            old_product = merged['product']
            del merged['product']
            print(f"[merge_with_context] 删除上下文旧商品名: {old_product}")
            if 'sku' in merged and 'sku' not in entities:
                del merged['sku']
            if 'unit' in merged and 'unit' not in entities:
                del merged['unit']
        
        # 更新合并结果：NLU实体优先
        merged.update(entities)
        
        # 如果NLU没有提取到商品（包括product_name），但指代消解有，则使用指代结果
        if not nlu_has_product and 'product' in resolved:
            merged['product'] = resolved['product']
            print(f"[merge_with_context] 使用指代消解的商品名: {resolved['product']}")
        
        # 重要：如果NLU的商品名为空字符串，不要覆盖merged中的有效商品名
        if 'product_name' in entities and (not entities['product_name'] or entities['product_name'].strip() == ''):
            print(f"[merge_with_context] 移除空的product_name，保留: {merged.get('product')}")
            del merged['product_name']
        if 'product' in entities and (not entities['product'] or entities['product'].strip() == ''):
            print(f"[merge_with_context] 移除空的product，保留: {merged.get('product')}")
            del merged['product']
        
        print(f"[merge_with_context] 合并结果: {merged}")
        return merged

    def get_context_for_llm(self) -> List[Dict[str, str]]:
        """获取对话上下文用于 LLM 输入"""
        return self.state.dialog_history[-self.state.max_history_length:]

    def get_recent_entities(self, entity_type: str = None, limit: int = 5) -> List[Dict[str, Any]]:
        """
        获取最近提及的实体
        
        Args:
            entity_type: 实体类型过滤（如 'product', 'quantity'）
            limit: 返回数量限制
        
        Returns:
            最近提及的实体列表
        """
        if entity_type:
            filtered = [e for e in self.state.recent_entities if e.get('type') == entity_type]
            return filtered[-limit:]
        return self.state.recent_entities[-limit:]

    def get_context_summary(self) -> str:
        """
        获取上下文摘要（用于LLM提示）
        """
        summary_parts = []
        
        # 添加最近提及的商品
        if self.state.context_entities.get('product'):
            summary_parts.append(f"最近提及的商品: {self.state.context_entities.get('product')}")
        
        # 添加最近的操作
        if self.state.last_intent_result:
            intent = self.state.last_intent_result.get('intent')
            slots = self.state.last_intent_result.get('slots', {})
            summary_parts.append(f"最近操作: {intent} {slots}")
        
        # 添加对话历史摘要
        if self.state.dialog_history:
            recent_count = min(3, len(self.state.dialog_history))
            summary_parts.append(f"最近{recent_count}轮对话")
        
        return " | ".join(summary_parts) if summary_parts else "无上下文信息"

    def set_last_intent_result(self, intent: str, slots: Dict[str, Any], result: Any = None):
        """
        设置上一次意图执行结果
        
        Args:
            intent: 意图类型
            slots: 槽位信息
            result: 执行结果
        """
        self.state.last_intent_result = {
            'intent': intent,
            'slots': slots.copy() if slots else {},
            'result': result,
            'timestamp': datetime.now().isoformat()
        }
    
    def reset(self):
        """重置对话状态机"""
        self.state = DialogueState()
    
    def detect_scene(self, text: str, intent: str = None) -> Optional[str]:
        """
        从指令中识别当前作业场景
        
        Args:
            text: 用户输入文本
            intent: 当前识别的意图
            
        Returns:
            场景标识符（inbound/outbound/inventory/relocation）或 None
        """
        # 首先根据意图判断场景
        if intent:
            for scene_id, scene_info in self.scene_definitions.items():
                if intent in scene_info['intents']:
                    return scene_id
        
        # 根据关键词判断场景
        text_lower = text.lower()
        detected_scenes = []
        
        for scene_id, scene_info in self.scene_definitions.items():
            for keyword in scene_info['keywords']:
                if keyword in text_lower:
                    detected_scenes.append((scene_id, scene_info['priority']))
                    break
        
        if detected_scenes:
            # 返回优先级最高的场景
            detected_scenes.sort(key=lambda x: x[1])
            return detected_scenes[0][0]
        
        return None
    
    def update_scene_context(self, scene: str):
        """
        更新场景上下文
        
        Args:
            scene: 场景标识符
        """
        if scene != self.state.scene_context:
            self.state.scene_context = scene
            self.state.scene_start_time = datetime.now()
            print(f"[场景切换] 进入 {self.scene_definitions.get(scene, {}).get('name', scene)}")
    
    def get_related_context(self, intent: str, current_slots: Dict[str, Any]) -> Dict[str, Any]:
        """
        根据当前意图自动关联历史操作上下文
        
        Args:
            intent: 当前意图
            current_slots: 当前已填充的槽位
            
        Returns:
            关联的上下文信息
        """
        related = {}
        
        # 从操作链条中查找相关操作
        if self.state.context_chain:
            for op in reversed(self.state.context_chain[-5:]):  # 最近5条操作
                # 如果意图相关（同一场景）
                op_intent = op.get('intent')
                if self._are_intents_related(intent, op_intent):
                    # 继承相关槽位
                    for key in ['product', 'location', 'sku', 'category']:
                        if key not in current_slots and key in op.get('slots', {}):
                            related[f'inherited_{key}'] = op['slots'][key]
                            related['inherited_from'] = op_intent
        
        # 从场景上下文关联
        if self.state.scene_context:
            scene_info = self.scene_definitions.get(self.state.scene_context, {})
            if intent in scene_info.get('intents', []):
                related['scene'] = self.state.scene_context
                related['scene_name'] = scene_info.get('name')
        
        return related
    
    def _are_intents_related(self, intent1: str, intent2: str) -> bool:
        """判断两个意图是否相关（属于同一场景）"""
        for scene_info in self.scene_definitions.values():
            intents = scene_info.get('intents', [])
            if intent1 in intents and intent2 in intents:
                return True
        return False
    
    def detect_ambiguity(self, intent: str, slots: Dict[str, Any], 
                         product_matches: List[str] = None, 
                         stock_info: Dict[str, Any] = None) -> Optional[Dict[str, Any]]:
        """
        检测指令是否存在歧义
        
        Args:
            intent: 当前意图
            slots: 当前槽位
            product_matches: 商品匹配结果列表
            stock_info: 库存信息
            
        Returns:
            歧义信息字典或 None
        """
        for rule_id, rule in self.ambiguity_rules.items():
            if intent not in rule['intents']:
                continue
            
            try:
                # 根据规则类型调用不同的检测逻辑
                if rule_id == 'multiple_products':
                    if rule['condition'](slots, product_matches):
                        return {
                            'type': rule_id,
                            'message': rule['message'],
                            'options': product_matches,
                            'requires_selection': True
                        }
                elif rule_id == 'quantity_exceeds_stock':
                    stock = stock_info.get('quantity') if stock_info else None
                    if rule['condition'](slots, stock):
                        return {
                            'type': rule_id,
                            'message': f"{rule['message']}，当前库存：{stock}",
                            'current_stock': stock,
                            'requested': slots.get('quantity'),
                            'suggestion': f"最多可出库 {stock} 件"
                        }
                else:
                    if rule['condition'](slots):
                        return {
                            'type': rule_id,
                            'message': rule['message']
                        }
            except Exception as e:
                print(f"[歧义检测] 规则 {rule_id} 执行错误: {e}")
                continue
        
        return None
    
    def generate_clarification(self, ambiguity: Dict[str, Any]) -> Dict[str, Any]:
        """
        根据歧义类型生成追问问题
        
        Args:
            ambiguity: 歧义信息
            
        Returns:
            追问响应字典
        """
        ambiguity_type = ambiguity.get('type')
        message = ambiguity.get('message', '请提供更多信息')
        
        clarifications = {
            'missing_product': {
                'text': f'{message}。例如："牛奶入库"或"查询苹果的库存"。',
                'action': 'clarify_product',
                'examples': ['牛奶入库', '查询苹果库存', '可乐出库']
            },
            'missing_quantity': {
                'text': f'{message}。例如："入库10件"或"放入5箱"。',
                'action': 'clarify_quantity',
                'examples': ['入库10件', '放入5箱', '存放20个']
            },
            'multiple_products': {
                'text': f'{message}：{", ".join(ambiguity.get("options", []))}。请说完整的商品名称。',
                'action': 'clarify_selection',
                'options': ambiguity.get('options', [])
            },
            'quantity_exceeds_stock': {
                'text': f'{message}。{ambiguity.get("suggestion", "")}',
                'action': 'clarify_quantity',
                'max_quantity': ambiguity.get('current_stock')
            },
            'ambiguous_location': {
                'text': f'{message}。例如："从A区1排移到B区2排"。',
                'action': 'clarify_location',
                'examples': ['从A-1-1移到B-2-1', '从货架A移到货架B']
            }
        }
        
        result = clarifications.get(ambiguity_type, {
            'text': message,
            'action': 'clarify'
        })
        
        # 存储歧义状态供后续消解
        self.state.ambiguity_state = ambiguity
        
        return result
    
    def resolve_ambiguity(self, user_input: str) -> Optional[Dict[str, Any]]:
        """
        消解歧义：根据用户输入更新槽位
        
        Args:
            user_input: 用户补充的输入
            
        Returns:
            更新后的槽位或 None
        """
        if not self.state.ambiguity_state:
            return None
        
        ambiguity_type = self.state.ambiguity_state.get('type')
        resolved = {}
        
        if ambiguity_type == 'multiple_products':
            # 用户选择了某个商品
            options = self.state.ambiguity_state.get('options', [])
            for option in options:
                if option in user_input:
                    resolved['product'] = option
                    break
        elif ambiguity_type == 'missing_quantity':
            # 从输入中提取数量
            import re
            quantity_match = re.search(r'(\d+)', user_input)
            if quantity_match:
                resolved['quantity'] = int(quantity_match.group(1))
        elif ambiguity_type == 'missing_product':
            # 用户补充了商品名
            resolved['product'] = user_input.strip()
        
        # 清除歧义状态
        if resolved:
            self.state.ambiguity_state = None
            self.state.filled_slots.update(resolved)
        
        return resolved if resolved else None
    
    def _add_to_context_chain(self, intent: str, slots: Dict[str, Any], result: Any = None):
        """
        添加操作到上下文链条
        
        Args:
            intent: 意图
            slots: 槽位
            result: 执行结果
        """
        chain_entry = {
            'intent': intent,
            'slots': slots.copy() if slots else {},
            'result': result,
            'timestamp': datetime.now().isoformat(),
            'scene': self.state.scene_context
        }
        
        self.state.context_chain.append(chain_entry)
        
        # 保持链条长度
        if len(self.state.context_chain) > 20:
            self.state.context_chain = self.state.context_chain[-20:]
    
    def get_context_chain_summary(self, limit: int = 5) -> str:
        """
        获取操作链条摘要
        
        Args:
            limit: 返回的操作数量
            
        Returns:
            操作链条摘要字符串
        """
        if not self.state.context_chain:
            return "暂无操作记录"
        
        recent = self.state.context_chain[-limit:]
        summaries = []
        
        for entry in recent:
            intent_name = self._get_intent_display_name(entry.get('intent', '未知'))
            slots = entry.get('slots', {})
            product = slots.get('product', '未知商品')
            summaries.append(f"{intent_name}: {product}")
        
        return " → ".join(summaries)


# 测试代码
if __name__ == "__main__":
    dsm = DialogueStateMachine()
    
    # 模拟多轮对话
    test_interactions = [
        {'intent': 'query', 'entities': {'product': '商品'}, 'confidence': 0.9},
        {'intent': 'chat', 'entities': {'raw_input': '它的数量'}, 'confidence': 0.8},
    ]
    
    print("DSM 测试结果:\n")
    for i, interaction in enumerate(test_interactions, 1):
        print(f"第{i}轮交互:")
        response = dsm.process_nlu_result(interaction)
        print(f"响应：{response.get('text', '')}")
        print(f"动作：{response.get('action', '')}")
        print(f"状态：{dsm.state.current_state.value}")
        print("-" * 50)
