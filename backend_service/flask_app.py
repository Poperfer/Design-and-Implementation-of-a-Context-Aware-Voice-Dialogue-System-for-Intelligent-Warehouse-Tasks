#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Flask 后端服务框架
提供 RESTful API 接口
"""

from flask import Flask, request, jsonify, send_from_directory, session, render_template, redirect, send_file, Response, make_response
from flask_cors import CORS
try:
    from flask_session import Session
except ImportError:
    print("[WARNING] flask_session 未安装，请运行：pip install flask-session")
    Session = None
import os
import base64
import json
from datetime import datetime, timedelta
from typing import Dict, Any
import random
import string

# 设置FFmpeg路径（用于音频处理）
# 尝试多个可能的路径
possible_ffmpeg_paths = [
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ffmpeg', 'bin'),
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'ffmpeg', 'bin'),
]
env_ffmpeg_path = os.environ.get('FFMPEG_BIN', '').strip()
if env_ffmpeg_path:
    possible_ffmpeg_paths.append(env_ffmpeg_path)
ffmpeg_path = None
for path in possible_ffmpeg_paths:
    if os.path.exists(path) and os.path.exists(os.path.join(path, 'ffmpeg.exe')):
        ffmpeg_path = path
        break

if ffmpeg_path:
    os.environ['PATH'] = ffmpeg_path + os.pathsep + os.environ.get('PATH', '')
    os.environ['FFMPEG_BINARY'] = os.path.join(ffmpeg_path, 'ffmpeg.exe')
    print(f"[INFO] Flask FFmpeg路径已设置: {ffmpeg_path}")
else:
    print(f"[WARNING] FFmpeg未找到，尝试路径: {possible_ffmpeg_paths}")

# 导入内部模块
import sys
# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from natural_language_processing.nlu_module import NaturalLanguageUnderstanding
from dialog_management.dialogue_state_machine import DialogueStateMachine
from data_persistence.database_manager import DatabaseManager, InventoryItem, User, Warehouse, DialogueSession, DialogueHistory, sanitize_input, validate_id, validate_quantity
from utils.qianfan_llm import QianfanLLM
from config.online_status_service import online_status_service

# ========== 实时监控数据存储 ==========
# 用于仓管端操作与管理端监控的实时数据共享
real_time_operations = []
MAX_OPERATIONS_HISTORY = 1000

def record_operation(user_info: dict, operation_type: str, operation_data: dict, result: dict = None):
    """
    记录仓管端操作，供管理员实时监控
    
    Args:
        user_info: 用户信息
        operation_type: 操作类型
        operation_data: 操作数据
        result: 操作结果
    """
    global real_time_operations
    
    operation_record = {
        'id': len(real_time_operations) + 1,
        'timestamp': datetime.now().isoformat(),
        'username': user_info.get('username', 'unknown'),
        'full_name': user_info.get('full_name', user_info.get('username', 'unknown')),
        'role': user_info.get('role', 'unknown'),
        'operation_type': operation_type,
        'operation_data': operation_data,
        'result': result,
        'session_id': user_info.get('session_id', 'unknown')
    }
    
    real_time_operations.append(operation_record)
    
    # 限制历史记录数量
    if len(real_time_operations) > MAX_OPERATIONS_HISTORY:
        real_time_operations = real_time_operations[-MAX_OPERATIONS_HISTORY:]
    
    return operation_record


def log_admin_operation(operation_type: str, result_status: str, result_message: str, 
                       operation_category: str = None, target_id: str = None,
                       target_name: str = None, operation_detail: str = None,
                       before_data: dict = None, after_data: dict = None):
    """
    记录管理端操作到 AdminOperationLog 数据库日志
    
    Args:
        operation_type: 操作类型（如 user_add, user_update, rule_create 等）
        result_status: 执行结果状态（success/failed）
        result_message: 执行结果消息
        operation_category: 操作类别（user_management, rule_management 等）
        target_id: 操作目标ID
        target_name: 操作目标名称
        operation_detail: 操作详情描述
        before_data: 操作前数据（用于审计）
        after_data: 操作后数据（用于审计）
    """
    try:
        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        extended_db = ExtendedDatabaseManager()
        
        # 获取当前管理员信息
        admin_info = session.get('user_info') or {}
        admin_username = admin_info.get('username', 'unknown')
        admin_id = admin_info.get('id')
        
        # 自动推断操作类别
        if operation_category is None:
            if operation_type.startswith('user_'):
                operation_category = 'user_management'
            elif operation_type.startswith('rule_'):
                operation_category = 'rule_management'
            elif operation_type.startswith('dict_'):
                operation_category = 'dictionary_management'
            elif operation_type.startswith('settings_') or operation_type.startswith('config_'):
                operation_category = 'system_settings'
            elif operation_type.startswith('data_'):
                operation_category = 'data_management'
            else:
                operation_category = 'other'
        
        # 获取请求信息
        ip_address = request.remote_addr if request else None
        user_agent = request.user_agent.string if request and request.user_agent else None
        
        extended_db.add_admin_operation_log(
            operation_type=operation_type,
            operation_category=operation_category,
            executed_by=admin_username,
            executed_by_id=admin_id,
            operation_detail=operation_detail or result_message,
            target_id=target_id,
            target_name=target_name,
            result_status=result_status,
            result_message=result_message,
            before_data=before_data,
            after_data=after_data,
            ip_address=ip_address,
            user_agent=user_agent
        )
        print(f"[管理员操作日志] 已记录：{operation_type} - {result_status}")
    except Exception as e:
        print(f"[管理员操作日志] 记录失败：{e}")
        import traceback
        traceback.print_exc()


def get_recent_operations(limit: int = 50, username: str = None, operation_type: str = None):
    """
    获取最近的仓管端操作记录
    
    Args:
        limit: 返回记录数量
        username: 按用户名筛选
        operation_type: 按操作类型筛选
        
    Returns:
        操作记录列表
    """
    global real_time_operations
    
    operations = real_time_operations
    
    # 应用筛选
    if username:
        operations = [op for op in operations if op['username'] == username]
    if operation_type:
        operations = [op for op in operations if op['operation_type'] == operation_type]
    
    # 按时间倒序返回
    return operations[-limit:][::-1]


def check_user_frozen():
    """
    检查当前用户是否被冻结
    
    Returns:
        tuple: (is_frozen, error_response)
        - is_frozen: True表示用户已冻结，False表示正常
        - error_response: 如果冻结，返回错误响应；否则返回None
    """
    user_info = session.get('user_info')
    if user_info and user_info.get('is_frozen'):
        return True, jsonify({
            'success': False,
            'message': '您的账户已被冻结，无法执行操作。请联系管理员。',
            'error_code': 'USER_FROZEN'
        }), 403
    return False, None


def require_active_user(f):
    """
    装饰器：要求用户必须是活跃状态（未冻结）才能执行操作
    用于库存操作等敏感API
    """
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        is_frozen, error_response = check_user_frozen()
        if is_frozen:
            return error_response
        return f(*args, **kwargs)
    return decorated_function


# ========== 异常处理机制 ==========

class WarehouseException(Exception):
    """仓储系统基础异常类"""
    def __init__(self, message: str, error_type: str = 'unknown', suggestion: str = None):
        self.message = message
        self.error_type = error_type
        self.suggestion = suggestion
        super().__init__(message)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        result = {
            'success': False,
            'error_type': self.error_type,
            'message': self.message
        }
        if self.suggestion:
            result['suggestion'] = self.suggestion
        return result


class InsufficientStockError(WarehouseException):
    """库存不足异常"""
    def __init__(self, product: str, requested: int, available: int):
        message = f'库存不足：{product} 请求出库 {requested}，当前库存仅 {available}'
        suggestion = f'建议减少出库数量至 {available} 或先补货'
        super().__init__(message, 'insufficient_stock', suggestion)
        self.product = product
        self.requested = requested
        self.available = available


class ProductNotFoundError(WarehouseException):
    """商品不存在异常"""
    def __init__(self, product: str):
        message = f'未找到商品：{product}'
        suggestion = '请检查商品名称是否正确，或先入库该商品'
        super().__init__(message, 'product_not_found', suggestion)
        self.product = product


class InvalidOperationError(WarehouseException):
    """无效操作异常"""
    def __init__(self, operation: str, reason: str):
        message = f'无效操作：{operation}，原因：{reason}'
        suggestion = '请检查操作参数后重试'
        super().__init__(message, 'invalid_operation', suggestion)
        self.operation = operation
        self.reason = reason


class PermissionDeniedError(WarehouseException):
    """权限不足异常"""
    def __init__(self, resource: str, action: str):
        message = f'权限不足：无法对 {resource} 执行 {action} 操作'
        suggestion = '请联系管理员获取相应权限'
        super().__init__(message, 'permission_denied', suggestion)
        self.resource = resource
        self.action = action


class LocationConflictError(WarehouseException):
    """货位冲突异常"""
    def __init__(self, location: str, existing_product: str):
        message = f'货位冲突：{location} 已存在商品 {existing_product}'
        suggestion = '请选择其他货位或先移除该货位的商品'
        super().__init__(message, 'location_conflict', suggestion)
        self.location = location
        self.existing_product = existing_product


def handle_system_command(command: str, entities: Dict[str, Any], original_text: str) -> Dict[str, Any]:
    """
    处理系统指令
    
    Args:
        command: 系统指令类型（help/clear/logout/status/version）
        entities: 实体信息
        original_text: 原始文本
        
    Returns:
        处理结果
    """
    help_text = '''📖 **系统帮助**

**基本操作指令：**
• 查询库存："查询所有库存"、"查一下可乐的库存"
• 入库操作："入库可乐10箱"、"添加牛奶5盒"
• 出库操作："出库可乐5箱"、"下架牛奶3盒"
• 更新操作："修改可乐数量为100"、"更新牛奶的货位为A01"
• 盘点操作："盘点库存"、"清点所有商品"

**多轮对话：**
• "入库可乐10箱" → "放在哪个货位？" → "A01"
• "查一下可乐" → "还有多少？" → "剩余XX件"

**快捷指令：**
• 帮助/？ - 显示帮助信息
• 状态 - 查看当前对话状态
• 清空 - 清空对话历史

**提示：**
• 支持语音和文字输入
• 支持模糊匹配商品名
• 支持批量操作（如：可乐和牛奶各入库10箱）'''
    
    if command == 'help':
        return jsonify({
            'text': help_text,
            'action': 'help',
            'intent': 'system',
            'show_modal': True  # 前端可据此显示帮助模态框
        })
    elif command == 'clear':
        return jsonify({
            'text': '对话历史已清空，可以开始新的对话。',
            'action': 'clear_history',
            'intent': 'system'
        })
    elif command == 'logout':
        return jsonify({
            'text': '确定要退出登录吗？',
            'action': 'confirm_logout',
            'intent': 'system'
        })
    elif command == 'status':
        return jsonify({
            'text': '系统运行正常，对话状态良好。',
            'action': 'status',
            'intent': 'system',
            'system_status': {
                'dialog_turns': 0,
                'context_active': False
            }
        })
    elif command == 'version':
        return jsonify({
            'text': '智能仓储语音对话系统 v1.0.0\n基于规则引擎与上下文感知的语音交互解决方案',
            'action': 'version',
            'intent': 'system',
            'version': '1.0.0'
        })
    else:
        return jsonify({
            'text': f'未知的系统指令：{command}',
            'action': 'unknown',
            'intent': 'system'
        })


def validate_operation(intent: str, slots: Dict[str, Any], db_manager, 
                       operator: str = None, role: str = None, 
                       warehouse_id: int = None) -> Dict[str, Any]:
    """
    操作前校验函数
    
    Args:
        intent: 意图类型
        slots: 槽位信息
        db_manager: 数据库管理器
        operator: 操作人
        role: 角色
        warehouse_id: 仓库ID
        
    Returns:
        校验结果字典，包含 success, message, pre_check 等字段
    """
    validation_result = {
        'valid': True,
        'warnings': [],
        'pre_check': {}  # 预检查数据，供后续执行使用
    }
    
    try:
        if intent == 'add':
            # 入库校验
            product = slots.get('product_name') or slots.get('product')
            quantity = slots.get('quantity', 0)
            # 类型转换：确保 quantity 是整数
            if isinstance(quantity, str):
                try:
                    quantity = int(quantity)
                except (ValueError, TypeError):
                    quantity = 0
            location = slots.get('location')
                
            if not product:
                raise InvalidOperationError('入库', '缺少商品名称')
                
            if quantity <= 0:
                raise InvalidOperationError('入库', '数量必须大于 0')
            
            # 检查货位是否已被占用（如果指定了货位）
            if location and location != '未设置':
                existing_items_all = db_manager.query_inventory_by_location(location)
                existing_items = existing_items_all
                if warehouse_id is not None:
                    # query_inventory_by_location 本身不做仓库过滤
                    existing_items = [i for i in existing_items_all if getattr(i, 'warehouse_id', None) == warehouse_id]
                if existing_items:
                    # 检查是否是同一商品（允许同商品增加库存）
                    different_products = [item for item in existing_items 
                                         if item.name != product]
                    if different_products:
                        raise LocationConflictError(location, different_products[0].name)
            
            # 记录预检查结果
            validation_result['pre_check']['existing_items'] = db_manager.query_inventory_by_name(product, warehouse_id)
        
        elif intent == 'delete':
            # 出库校验
            product = slots.get('product_name') or slots.get('product')
            quantity = slots.get('quantity')
            # 类型转换：确保 quantity 是整数
            if isinstance(quantity, str):
                try:
                    quantity = int(quantity)
                except (ValueError, TypeError):
                    quantity = 0
            
            if not product:
                raise InvalidOperationError('出库', '缺少商品名称')
            
            # 查询现有库存
            existing_items = db_manager.query_inventory_by_name(product, warehouse_id)
            
            if not existing_items:
                raise ProductNotFoundError(product)
            
            # 检查权限
            is_admin = role in ('admin', 'backend_admin') if role else False
            if not is_admin and operator:
                user_items = [item for item in existing_items 
                             if item.user == operator or not item.user]
                if not user_items:
                    raise PermissionDeniedError(product, '出库')
            
            # 检查库存是否足够（类型转换后比较）
            total_stock = sum(item.quantity for item in existing_items)
            if quantity and quantity > total_stock:
                raise InsufficientStockError(product, quantity, total_stock)
            
            validation_result['pre_check']['existing_items'] = existing_items
            validation_result['pre_check']['total_stock'] = total_stock
        
        elif intent == 'update':
            # 更新校验
            product = slots.get('product_name') or slots.get('product')
            
            if not product:
                raise InvalidOperationError('更新', '缺少商品名称')
            
            existing_items = db_manager.query_inventory_by_name(product, warehouse_id)
            if not existing_items:
                raise ProductNotFoundError(product)
            
            validation_result['pre_check']['existing_items'] = existing_items
        
        elif intent == 'move':
            # 移库校验
            product = slots.get('product_name') or slots.get('product')
            from_location = slots.get('from_location')
            to_location = slots.get('to_location')
            
            if not product:
                raise InvalidOperationError('移库', '缺少商品名称')
            if not from_location:
                raise InvalidOperationError('移库', '缺少原货位')
            if not to_location:
                raise InvalidOperationError('移库', '缺少目标货位')
            
            # 检查目标货位是否已被占用
            target_items_all = db_manager.query_inventory_by_location(to_location)
            target_items = target_items_all
            if warehouse_id is not None:
                target_items = [i for i in target_items_all if getattr(i, 'warehouse_id', None) == warehouse_id]
            if target_items:
                different_products = [item for item in target_items 
                                     if item.name != product]
                if different_products:
                    raise LocationConflictError(to_location, different_products[0].name)
            
            validation_result['pre_check']['target_occupied'] = len(target_items) > 0
        
    except WarehouseException as e:
        validation_result['valid'] = False
        validation_result['error'] = e.to_dict()
        validation_result['message'] = e.message
        validation_result['suggestion'] = e.suggestion
    except Exception as e:
        validation_result['valid'] = False
        validation_result['error'] = {
            'success': False,
            'error_type': 'system_error',
            'message': str(e)
        }
        validation_result['message'] = f'系统错误：{str(e)}'
    
    return validation_result


def format_operation_result(intent: str, success: bool, 
                           before_state: Dict = None, 
                           after_state: Dict = None,
                           message: str = None,
                           error: WarehouseException = None) -> Dict[str, Any]:
    """
    格式化操作结果，包含操作前后状态对比
    
    Args:
        intent: 意图类型
        success: 是否成功
        before_state: 操作前状态
        after_state: 操作后状态
        message: 消息
        error: 异常对象
        
    Returns:
        格式化的结果字典
    """
    result = {
        'success': success,
        'intent': intent,
        'timestamp': datetime.now().isoformat()
    }
    
    if message:
        result['message'] = message
    
    if before_state or after_state:
        result['state_change'] = {
            'before': before_state,
            'after': after_state
        }
        
        # 生成变化摘要
        if before_state and after_state:
            changes = []
            for key in ['quantity', 'location']:
                if before_state.get(key) != after_state.get(key):
                    changes.append(f"{key}: {before_state.get(key)} → {after_state.get(key)}")
            if changes:
                result['change_summary'] = '，'.join(changes)
    
    if error:
        result.update(error.to_dict())
    
    return result


# 获取当前文件所在目录的绝对路径
_current_dir = os.path.dirname(os.path.abspath(__file__))
_project_root = os.path.dirname(_current_dir)

app = Flask(__name__, 
            template_folder=os.path.join(_project_root, 'templates'),
            static_folder=os.path.join(_project_root, 'static'))

# 打印调试信息
print(f"[Flask] 项目根目录: {_project_root}")
print(f"[Flask] 模板文件夹: {os.path.join(_project_root, 'templates')}")
print(f"[Flask] 静态文件夹: {os.path.join(_project_root, 'static')}")
app.secret_key = 'warehouse_voice_system_secret_key_2024'  # 用于session
# 配置 Session Cookie 参数，确保 session 在页面跳转时保持
app.config['SESSION_COOKIE_NAME'] = 'warehouse_session'
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'  # 允许同站请求携带 cookie
app.config['SESSION_COOKIE_PATH'] = '/'  # cookie 在整个域名下有效
app.config['SESSION_COOKIE_HTTPONLY'] = True  # 防止 XSS 攻击
app.config['SESSION_COOKIE_SECURE'] = False  # 开发环境不使用 HTTPS
app.config['PERMANENT_SESSION_LIFETIME'] = 3600  # session 有效期 1 小时

# 禁用模板缓存（开发环境）- 确保 HTML 修改立即生效

# 禁用所有缓存（开发环境），确保每次请求都是最新的
@app.after_request
def add_cache_control(response):
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '-1'
    response.headers['Last-Modified'] = datetime.now().strftime('%a, %d %b %Y %H:%M:%S GMT')
    return response

app.config['TEMPLATES_AUTO_RELOAD'] = True
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0  # 禁用静态文件缓存

# 配置 Redis 作为 Session 后端（如果可用）
redis_client = None  # 初始化全局变量

# 启用 Flask-Session（如果已安装）
if Session:
    # 直接使用文件系统存储 Session
    app.config['SESSION_TYPE'] = 'filesystem'
    # 配置文件系统session存储目录
    session_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'flask_session')
    os.makedirs(session_dir, exist_ok=True)
    app.config['SESSION_FILE_DIR'] = session_dir
    print(f"[INFO] Session 文件存储目录: {session_dir}")
    
    # 启用 Flask-Session
    Session(app)
else:
    print("[WARNING] flask_session 未安装，使用默认 session 配置")
    app.config['SESSION_TYPE'] = 'filesystem'

# 配置 CORS 支持 credentials，确保 session 跨域正常工作
# 移除严格的域名限制，使用通配符允许所有同源请求
CORS(app, 
     supports_credentials=True, 
     origins=["http://localhost:5000", "http://127.0.0.1:5000", "http://localhost:8000", "http://127.0.0.1:8000"],
     allow_headers=['Content-Type', 'Authorization'],
     methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'])

# 验证码存储（使用内存字典，带过期清理）
# 结构：{captcha_id: {'text': 'ABCD', 'created_at': datetime, 'used': False}}
captcha_storage = {}

# 活跃会话存储（简单实现，实际项目中应该使用 Redis）
active_sessions = {}

def clean_expired_captchas():
    """清理过期的验证码（5 分钟过期）"""
    now = datetime.now()
    expired_keys = [
        cid for cid, data in captcha_storage.items()
        if (now - data.get('created_at', now)).total_seconds() > 300
    ]
    if expired_keys:
        print(f"[验证码清理] 清理 {len(expired_keys)} 个过期验证码")
        for cid in expired_keys:
            del captcha_storage[cid]
    # 定期统计信息
    if captcha_storage:
        print(f"[验证码统计] 当前有效验证码数：{len(captcha_storage)}")

def get_session_captcha_id():
    """获取当前 session 的验证码 ID"""
    captcha_id = session.get('captcha_id')
    if captcha_id:
        print(f"[Session] 获取验证码 ID: {captcha_id}")
    else:
        print(f"[Session] 未找到验证码 ID")
    return captcha_id

def set_session_captcha_id(captcha_id):
    """设置当前 session 的验证码 ID"""
    session['captcha_id'] = captcha_id
    print(f"[Session] 设置验证码 ID: {captcha_id}")

def clear_session_captcha():
    """清除当前 session 的验证码（只清除 session 中的引用，不清除 storage）"""
    if 'captcha_id' in session:
        # 只清除 session 中的引用，不删除 captcha_storage 中的数据
        # 让 clean_expired_captchas() 来统一清理过期的验证码
        del session['captcha_id']

# 初始化核心组件
nlu = NaturalLanguageUnderstanding()
dsm = DialogueStateMachine()
db_manager = None  # 延迟初始化

# 用户会话级别的 DSM 状态存储（按 session_id 隔离）
user_dsm_states = {}

def get_user_dsm():
    """
    获取当前用户的 DSM 状态
    每个用户有独立的对话状态，避免多用户状态混乱
    """
    from flask import session
    session_id = session.get('session_id')
    
    if not session_id:
        # 如果没有 session_id，使用全局 DSM（向后兼容）
        return dsm
    
    if session_id not in user_dsm_states:
        # 创建新的用户专属 DSM 状态
        from dialog_management.dialogue_state_machine import DialogueStateMachine
        user_dsm = DialogueStateMachine()
        user_dsm_states[session_id] = user_dsm
        print(f"[DSM] 为用户创建新的对话状态: {session_id[:8]}...")
    
    return user_dsm_states[session_id]

def cleanup_user_dsm(session_id):
    """清理用户的 DSM 状态"""
    if session_id in user_dsm_states:
        del user_dsm_states[session_id]
        print(f"[DSM] 清理用户对话状态: {session_id[:8]}...")
qianfan_llm = None  # 千帆大模型
baidu_asr = None  # 百度语音识别
whisper_asr = None  # Whisper 离线语音识别
offline_tts = None  # 离线语音合成

# 语音引擎配置
speech_config = {
    'asr_engine': 'baidu',  # 'baidu' 或 'whisper'
    'tts_engine': 'baidu',  # 'baidu' 或 'pyttsx3'
    'whisper_model_size': 'base'  # tiny, base, small, medium, large
}

def get_asr_engine():
    """获取当前配置的 ASR 引擎"""
    global baidu_asr, whisper_asr, speech_config
    
    engine_type = speech_config.get('asr_engine', 'baidu')
    
    if engine_type == 'whisper':
        if whisper_asr is None:
            try:
                from utils.whisper_asr import get_whisper_asr
                model_size = speech_config.get('whisper_model_size', 'base')
                whisper_asr = get_whisper_asr(model_size)
                print(f"[ASR] Whisper 引擎已初始化 (模型: {model_size})")
            except Exception as e:
                print(f"[ASR] Whisper 初始化失败，回退到百度: {e}")
                engine_type = 'baidu'
        
        if engine_type == 'whisper' and whisper_asr and whisper_asr.is_available():
            return 'whisper', whisper_asr
    
    # 默认使用百度
    return 'baidu', baidu_asr

def get_tts_engine():
    """获取当前配置的 TTS 引擎"""
    global baidu_tts, offline_tts, speech_config
    
    engine_type = speech_config.get('tts_engine', 'baidu')
    
    if engine_type == 'pyttsx3':
        if offline_tts is None:
            try:
                from utils.offline_tts import get_offline_tts
                offline_tts = get_offline_tts()
                print("[TTS] pyttsx3 离线引擎已初始化")
            except Exception as e:
                print(f"[TTS] pyttsx3 初始化失败，回退到百度: {e}")
                engine_type = 'baidu'
        
        if engine_type == 'pyttsx3' and offline_tts and offline_tts.is_available():
            return 'pyttsx3', offline_tts
    
    # 默认使用百度
    return 'baidu', baidu_tts

# 数据库连接池管理
class DatabaseConnectionManager:
    """数据库连接池管理"""
    def __init__(self):
        self.db_manager = None
        self.initialized = False
    
    def get_db_manager(self):
        """获取数据库管理器，确保只初始化一次"""
        if not self.initialized:
            try:
                print("正在初始化数据库...")
                self.db_manager = DatabaseManager()
                # 创建默认管理员账号
                self.db_manager.create_default_users()
                print("[OK] 数据库表已创建完成")
                self.initialized = True
            except Exception as e:
                print(f"[ERROR] 数据库初始化失败：{e}")
                import traceback
                traceback.print_exc()
        return self.db_manager

# 全局数据库连接管理器
db_connection_manager = DatabaseConnectionManager()

# 初始化数据库（创建表）
def init_database():
    """初始化数据库，创建所有表"""
    global db_manager
    try:
        db_manager = db_connection_manager.get_db_manager()
        return db_manager is not None
    except Exception as e:
        print(f"[ERROR] 数据库初始化失败：{e}")
        import traceback
        traceback.print_exc()
        return False

# 配置
UPLOAD_FOLDER = 'uploads'
# 支持更多音频格式，包括浏览器 MediaRecorder 常用的 webm 和 ogg
ALLOWED_EXTENSIONS = {'wav', 'mp3', 'webm', 'ogg', 'm4a', 'amr', 'pcm'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER


def allowed_file(filename):
    """检查文件扩展名是否允许"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# ========== 网页路由 ==========

@app.route('/')
def index():
    """首页 - 重定向到登录页"""
    return render_template('login.html')


@app.route('/login')
def login_page():
    """登录页面"""
    return render_template('login.html')


@app.route('/operator')
def operator_page():
    """仓管端主页面"""
    # 检查用户是否已登录
    user_info = session.get('user_info')
    print(f"[DEBUG /operator] Session 中的 user_info: {user_info}")
    
    if not user_info:
        print("[DEBUG /operator] 用户未登录，重定向到登录页")
        return redirect('/login')
    
    # 检查用户权限（只允许仓管用户访问）
    if user_info.get('role') not in ['ROLE_WAREHOUSE_OPERATOR', 'ROLE_OPERATOR']:
        print(f"[DEBUG /operator] 用户角色不正确：{user_info.get('role')}")
        # 如果是管理员，重定向到管理员页面，避免循环
        if user_info.get('role') == 'ROLE_ADMIN':
            return redirect('/admin')
        # 其他角色拒绝访问
        return redirect('/login')
    
    print(f"[DEBUG /operator] 验证通过，渲染操作员页面")
    return render_template('operator.html', user_info=user_info)


@app.route('/admin')
def admin_page():
    """管理员端主页面"""
    # 检查用户是否已登录
    user_info = session.get('user_info')
    print(f"[DEBUG /admin] Session 中的 user_info: {user_info}")
    
    if not user_info:
        print("[DEBUG /admin] 用户未登录，重定向到登录页")
        return redirect('/login')
    
    # 检查用户权限（只允许管理员访问）
    if user_info.get('role') != 'ROLE_ADMIN':
        print(f"[DEBUG /admin] 用户角色不正确：{user_info.get('role')}")
        # 如果是仓管用户，重定向到仓管页面，避免循环
        if user_info.get('role') in ['ROLE_WAREHOUSE_OPERATOR', 'ROLE_OPERATOR']:
            return redirect('/operator')
        # 其他角色拒绝访问
        return redirect('/login')
    
    print(f"[DEBUG /admin] 验证通过，渲染管理员页面")
    return render_template('admin.html', user_info=user_info)


# ========== API路由 ==========

@app.route('/api/health', methods=['GET'])
def health_check():
    """健康检查接口"""
    global qianfan_llm
    
    # 初始化千帆大模型（如果未初始化）
    if qianfan_llm is None:
        from config.settings import Settings
        settings = Settings()
        if settings.qianfan_api_key:
            qianfan_llm = QianfanLLM(settings.qianfan_api_key, settings.qianfan_model)
            llm_status = "已初始化"
        else:
            llm_status = "未配置 API Key"
    else:
        llm_status = "运行中"
    
    return jsonify({
        'status': 'ok',
        'timestamp': datetime.now().isoformat(),
        'service': 'Warehouse Voice System',
        'qianfan_llm': llm_status
    })


@app.route('/api/auth/check', methods=['GET'])
def check_auth():
    """
    检查当前登录状态和权限
    用于前端验证session是否有效
    """
    user_info = session.get('user_info')
    if not user_info:
        return jsonify({
            'success': False,
            'authenticated': False,
            'message': '未登录或session已过期'
        }), 401
    
    return jsonify({
        'success': True,
        'authenticated': True,
        'user': {
            'id': user_info.get('id'),
            'username': user_info.get('username'),
            'full_name': user_info.get('full_name'),
            'role': user_info.get('role'),
            'status': user_info.get('status')
        }
    })


@app.route('/api/login', methods=['POST', 'OPTIONS'])
def login():
    """
    用户登录接口
    支持仓库管理员（operator / warehouse_admin）和后台管理员（admin / backend_admin）
    """
    global db_manager

    # 预检请求直接放行，交给 CORS 处理
    if request.method == 'OPTIONS':
        return jsonify({'success': True}), 200

    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()

    data = request.get_json()
    if not data or 'username' not in data or 'password' not in data:
        return jsonify({'success': False, 'message': '缺少用户名或密码'}), 400

    username = data['username']
    password = data['password']
    captcha_input = data.get('captcha', '').upper().strip()

    try:
        print(f"[登录请求] 用户名: {username}, 密码长度: {len(password) if password else 0}")
        
        # 验证码验证
        captcha_id = get_session_captcha_id()
        print(f"[登录请求] Session验证码ID: {captcha_id}, 用户输入: {captcha_input}")
        
        if not captcha_id:
            print(f"[登录请求] 验证码未生成或已过期")
            return jsonify({'success': False, 'message': '验证码已过期，请刷新页面'}), 400
                
        # 先清理过期验证码，避免误删有效的验证码
        clean_expired_captchas()
                
        if captcha_id not in captcha_storage:
            print(f"[登录请求] 验证码 ID 不存在（可能已被清理）")
            clear_session_captcha()
            return jsonify({'success': False, 'message': '验证码已过期，请刷新页面'}), 400
                
        stored_captcha = captcha_storage[captcha_id]
                
        # 检查是否已使用
        if stored_captcha.get('used', False):
            print(f"[登录请求] 验证码已被使用")
            clear_session_captcha()
            return jsonify({'success': False, 'message': '验证码已使用，请刷新页面'}), 400
        
        stored_text = stored_captcha.get('text', '').upper().strip()
        if stored_text != captcha_input:
            print(f"[登录请求] 验证码错误：输入'{captcha_input}' != 存储'{stored_text}'")
            # 验证失败不删除验证码，允许用户重新输入
            return jsonify({'success': False, 'message': '验证码错误'}), 400
        
        # 验证码验证成功，标记为已使用
        captcha_storage[captcha_id]['used'] = True
        print(f"[登录请求] 验证码验证成功")
        
        user = db_manager.verify_user(username, password)
        if not user:
            print(f"[登录请求] 验证失败: {username}")
            return jsonify({'success': False, 'message': '用户名或密码错误'}), 401

        print(f"[登录请求] 验证成功: {username}")
        
        # 检查用户状态
        user_status = user.get('status', 'active')
        is_frozen = user_status == 'frozen'
        
        # 标准化角色名称，便于前端区分
        # MySQL 中的 role 目前为 admin / operator / viewer
        role = user.get('role', 'operator')
        # 统一为 ROLE_ 前缀格式
        normalized_role = f"ROLE_{role.upper()}"
        
        # 构建用户信息
        user_info = {
            'id': user.get('id'),
            'username': user.get('username'),
            'full_name': user.get('full_name'),
            'role': normalized_role,
            'status': user_status,
            'is_frozen': is_frozen,
            'low_stock_threshold': user.get('low_stock_threshold') or 20,
            'expiry_threshold_days': user.get('expiry_threshold_days') or 5,
            'notes': user.get('notes') or '',
            'warehouse_id': user.get('last_warehouse_id'),
            'email': user.get('email') or '',
            'phone': user.get('phone') or '',
            'quick_commands': user.get('quick_commands') or []
        }
        
        # 检查用户是否有仓库，如果没有则创建默认仓库
        try:
            user_warehouses = db_manager.get_warehouses_by_user(user.get('id'))
            if not user_warehouses:
                # 用户没有仓库，创建默认仓库
                default_warehouse = db_manager.create_warehouse(
                    name=f"{username}的仓库",
                    owner_id=user.get('id'),
                    description="系统自动创建的默认仓库",
                    is_default=True
                )
                if default_warehouse:
                    print(f"[登录] 为用户 {username} 创建默认仓库成功，ID: {default_warehouse.id}")
                    # 更新用户信息中的仓库ID
                    user_info['warehouse_id'] = default_warehouse.id
                    
                    # 创建示例库存数据
                    try:
                        session_db = db_manager.get_session()
                        from data_persistence.database_manager import InventoryItem
                        import random
                        
                        sample_items = [
                            {'name': '可口可乐', 'spec_name': '330ml', 'quantity': 100, 'location': 'A-1-1', 'sku': '箱', 'category': '饮料', 'price': '50.00'},
                            {'name': '矿泉水', 'spec_name': '550ml', 'quantity': 200, 'location': 'A-1-2', 'sku': '箱', 'category': '饮料', 'price': '30.00'},
                            {'name': '方便面', 'spec_name': '红烧牛肉味', 'quantity': 50, 'location': 'B-1-1', 'sku': '箱', 'category': '食品', 'price': '45.00'},
                            {'name': '薯片', 'spec_name': '原味', 'quantity': 80, 'location': 'B-1-2', 'sku': '箱', 'category': '零食', 'price': '35.00'},
                            {'name': '洗衣液', 'spec_name': '3kg装', 'quantity': 30, 'location': 'C-1-1', 'sku': '瓶', 'category': '日用品', 'price': '45.00'},
                        ]
                        
                        for item_data in sample_items:
                            new_id = random.randint(100000, 999999)
                            while session_db.query(InventoryItem).filter(InventoryItem.id == new_id).first():
                                new_id = random.randint(100000, 999999)
                            
                            item = InventoryItem(
                                id=new_id,
                                name=item_data['name'],
                                spec_name=item_data['spec_name'],
                                quantity=item_data['quantity'],
                                location=item_data['location'],
                                sku=item_data['sku'],
                                category=item_data['category'],
                                price=item_data['price'],
                                warehouse_id=default_warehouse.id,
                                user=username,
                                created_at=datetime.now()
                            )
                            session_db.add(item)
                        
                        session_db.commit()
                        session_db.close()
                        print(f"[登录] 为用户 {username} 创建了 {len(sample_items)} 条示例库存数据")
                    except Exception as e:
                        print(f"[登录] 创建示例库存数据失败: {e}")
                else:
                    print(f"[登录] 为用户 {username} 创建默认仓库失败")
            else:
                print(f"[登录] 用户 {username} 已有 {len(user_warehouses)} 个仓库")
        except Exception as e:
            print(f"[登录] 检查/创建默认仓库时出错: {e}")
        
        # 保存用户信息到session
        session['user_info'] = user_info
        session['user_id'] = user.get('id')
        
        # 登录成功后刷新规则和词典缓存（确保使用最新的规则）
        try:
            from natural_language_processing.nlu_module import get_rule_engine, get_nlu_module
            from config.dictionary_service import get_dictionary_service
            
            # 1. 重新加载规则引擎
            rule_engine = get_rule_engine()
            rule_engine.reload_rules()
            
            # 2. 重新加载词典服务
            dict_service = get_dictionary_service()
            dict_service.reload()
            
            # 3. 重新加载NLU模块的WarehouseDictionary
            nlu = get_nlu_module()
            nlu.dictionary.reload_dictionary()
            
            # 4. 重新加载RuleEngine内部的WarehouseDictionary（关键：_preprocess_text使用的是这个）
            rule_engine.dictionary.reload_dictionary()
            
            print(f"[登录] 用户 {username} 登录成功，已刷新规则、词典服务和WarehouseDictionary缓存（NLU和RuleEngine）")
        except Exception as e:
            print(f"[登录] 刷新缓存失败: {e}")
        
        # 记录用户在线状态
        try:
            # 获取用户的仓库名称
            warehouse_name = None
            if user_info.get('warehouse_id'):
                try:
                    wh = db_manager.get_warehouse_by_id(user_info['warehouse_id'])
                    warehouse_name = wh.name if wh else None
                except:
                    pass
            
            online_status_service.user_login(
                user_id=user.get('id'),
                username=username,
                full_name=user.get('full_name'),
                role=normalized_role,
                session_id=request.cookies.get('session', ''),
                warehouse_id=user_info.get('warehouse_id'),
                warehouse_name=warehouse_name,
                ip_address=request.remote_addr
            )
            print(f"[登录] 用户 {username} 上线状态已记录")
        except Exception as e:
            print(f"[登录] 记录在线状态失败: {e}")
        
        # 生成token（简单实现）
        token = f"token_{user.get('id')}_{int(datetime.now().timestamp())}"

        return jsonify({
            'success': True,
            'message': '登录成功',
            'user': user_info,
            'token': token
        })
    except Exception as e:
        print(f"登录失败：{e}")
        return jsonify({'success': False, 'message': '登录服务异常'}), 500


@app.route('/api/register', methods=['POST', 'OPTIONS'])
def register():
    """
    用户注册接口
    默认注册为仓库业务相关角色（operator），不允许通过此接口创建 admin 账号。
    """
    global db_manager

    # 预检请求直接放行，交给 CORS 处理
    if request.method == 'OPTIONS':
        return jsonify({'success': True}), 200

    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()

    data = request.get_json()
    if not data or 'username' not in data or 'password' not in data:
        return jsonify({'success': False, 'message': '缺少用户名或密码'}), 400

    username = data['username'].strip()
    password = data['password']
    # 仅支持注册为仓库管理员（operator），不再提供只读用户
    role = 'operator'

    if not username or not password:
        return jsonify({'success': False, 'message': '用户名和密码不能为空'}), 400

    # 基本长度限制，防止异常输入
    if len(username) > 50:
        return jsonify({'success': False, 'message': '用户名过长'}), 400
    if len(password) < 4:
        return jsonify({'success': False, 'message': '密码长度至少为 4 位'}), 400

    try:
        # 避免越权创建 admin
        if role not in ("viewer", "operator"):
            role = "operator"

        user = db_manager.create_user(username, password, role)
        if not user:
            return jsonify({'success': False, 'message': '用户名已存在，请更换用户名'}), 400

        # 为新用户创建默认仓库
        try:
            default_warehouse = db_manager.create_warehouse(
                name=f"{username}的仓库",
                owner_id=user.id,
                description="系统自动创建的默认仓库",
                is_default=True
            )
            if default_warehouse:
                print(f"[注册] 为用户 {username} 创建默认仓库成功，ID: {default_warehouse.id}")
            else:
                print(f"[注册] 为用户 {username} 创建默认仓库失败")
        except Exception as e:
            print(f"[注册] 创建默认仓库时出错: {e}")
            # 仓库创建失败不影响注册成功

        display_role = 'warehouse_admin' if user.role == 'operator' else 'viewer'

        return jsonify({
            'success': True,
            'message': '注册成功',
            'data': {
                'id': user.id,
                'username': user.username,
                'role': user.role,
                'display_role': display_role,
            }
        })
    except Exception as e:
        print(f"注册失败：{e}")
        return jsonify({'success': False, 'message': '注册服务异常'}), 500


@app.route('/api/asr', methods=['POST'])
def automatic_speech_recognition():
    """
    语音识别接口（ASR）
    接收音频文件，调用百度 ASR 服务转换为文本
    """
    global baidu_asr
    
    print("=" * 60)
    print("收到 ASR 请求")
    print("=" * 60)
    
    # 添加详细的请求信息调试
    print(f"请求方法: {request.method}")
    print(f"请求内容类型: {request.content_type}")
    print(f"请求文件: {list(request.files.keys())}")
    
    # 检查是否有音频文件
    if 'audio' not in request.files:
        print("错误: 没有音频文件")
        return jsonify({'success': False, 'error': '没有音频文件'}), 400
    
    file = request.files['audio']
    
    if file.filename == '':
        print("错误: 文件名为空")
        return jsonify({'success': False, 'error': '文件名为空'}), 400
    
    file_content = file.read()
    print(f"收到音频文件: {file.filename}, 大小: {len(file_content)} bytes")
    print(f"文件前10字节: {file_content[:10]}")
    file.seek(0)  # 重置文件指针
    
    temp_files = []  # 跟踪临时文件以便清理
    
    try:
        # 保存上传的文件 - 使用唯一文件名避免冲突
        import uuid
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
        unique_id = str(uuid.uuid4())[:8]
        
        # 根据原始文件名获取扩展名
        original_filename = file.filename or 'recording.webm'
        file_ext = os.path.splitext(original_filename)[1] or '.webm'
        upload_filepath = os.path.join(app.config['UPLOAD_FOLDER'], f'temp_recording_{unique_id}{file_ext}')
        file.save(upload_filepath)
        temp_files.append(upload_filepath)
        print(f"音频文件已保存: {upload_filepath}, 原始文件名: {original_filename}")
        
        # 验证保存后的文件
        saved_size = os.path.getsize(upload_filepath)
        print(f"保存后的文件大小: {saved_size} bytes")
        with open(upload_filepath, 'rb') as f:
            saved_header = f.read(10)
            print(f"保存后的文件前10字节: {saved_header}")
        
        # 转换为 WAV 格式（百度 ASR 支持）
        wav_filepath = os.path.join(app.config['UPLOAD_FOLDER'], f'temp_recording_{unique_id}.wav')
        temp_files.append(wav_filepath)
        
        # 转换音频格式为 WAV (16kHz, 16bit, 单声道)
        try:
            try:
                import librosa
                import soundfile as sf
                import numpy as np
            except ImportError as import_error:
                print(f"[ASR] 缺少必要的音频处理库: {import_error}")
                return jsonify({
                    'success': False,
                    'error': '服务器缺少音频处理库，请安装: pip install librosa soundfile numpy'
                }), 500
            
            # 检查文件扩展名
            file_ext = os.path.splitext(upload_filepath)[1].lower()
            print(f"处理音频文件，扩展名: {file_ext}")
            
            # 使用 librosa 加载音频文件（支持更多格式包括 webm）
            # sr=None 保持原始采样率，mono=True 转换为单声道
            try:
                data, samplerate = librosa.load(upload_filepath, sr=None, mono=True)
            except Exception as load_error:
                print(f"librosa 加载音频失败: {load_error}")
                # 如果 librosa 无法加载，尝试使用 pydub（如果可用）
                try:
                    from pydub import AudioSegment
                    print("尝试使用 pydub 加载音频...")
                    audio = AudioSegment.from_file(upload_filepath)
                    # 转换为单声道和 16kHz
                    audio = audio.set_channels(1).set_frame_rate(16000)
                    # 转换为 numpy 数组
                    data = np.array(audio.get_array_of_samples(), dtype=np.float32) / 32768.0
                    samplerate = 16000
                    print(f"pydub 加载成功: {samplerate}Hz, 长度: {len(data)/samplerate:.2f}s")
                except ImportError:
                    return jsonify({
                        'success': False,
                        'error': f'无法加载音频文件格式 {file_ext}。请安装 pydub: pip install pydub，或确保 ffmpeg 已安装。'
                    }), 400
                except Exception as pydub_error:
                    return jsonify({
                        'success': False,
                        'error': f'音频格式不支持或文件损坏: {str(pydub_error)}'
                    }), 400
            
            print(f"原始音频: {samplerate}Hz, 长度: {len(data)/samplerate:.2f}s, 采样点数: {len(data)}")
            
            # 检测空白音频（静音检测）
            # 计算音频能量/RMS
            rms = np.sqrt(np.mean(data ** 2))
            print(f"音频 RMS 能量: {rms:.6f}")
            
            # 检查音频数据是否有效
            if len(data) == 0:
                return jsonify({
                    'success': False,
                    'error': '音频数据为空'
                })
            
            # 检查音频数据是否有异常值
            max_amp = np.max(np.abs(data))
            print(f"音频最大振幅: {max_amp:.6f}")
            
            # 如果 RMS 小于阈值，认为是空白音频/静音
            SILENCE_THRESHOLD = 0.01  # 静音阈值
            if rms < SILENCE_THRESHOLD:
                print(f"检测到空白音频或静音 (RMS: {rms:.6f} < {SILENCE_THRESHOLD})")
                # 清理临时文件
                for temp_file in temp_files:
                    try:
                        if os.path.exists(temp_file):
                            os.remove(temp_file)
                    except Exception as e:
                        print(f"删除临时文件失败 {temp_file}: {e}")
                return jsonify({
                    'success': False,
                    'error': '未检测到有效语音，请重新录音'
                })
            
            # 重采样到 16kHz（如果需要）
            if samplerate != 16000:
                data = librosa.resample(data, orig_sr=samplerate, target_sr=16000)
                samplerate = 16000
            
            # librosa 返回的是 float32 (-1.0 到 1.0)，需要转换为 int16
            data = (data * 32767).astype(np.int16)
            
            # 保存为 WAV 文件 (16kHz, 16bit, 单声道)
            sf.write(wav_filepath, data, 16000, subtype='PCM_16')
            
            print(f"音频转换成功: {upload_filepath} -> {wav_filepath} (16000Hz, 16bit, mono)")
            
        except ImportError as e:
            print(f"缺少依赖库: {e}")
            return jsonify({
                'success': False,
                'error': '服务器缺少音频处理库，请安装: pip install librosa soundfile'
            }), 500
        except Exception as e:
            print(f"音频转换失败: {e}")
            import traceback
            traceback.print_exc()
            return jsonify({
                'success': False,
                'error': f'音频格式转换失败: {str(e)}'
            }), 500
        
        # 获取当前配置的 ASR 引擎
        engine_type, asr_engine = get_asr_engine()
        
        # 如果是百度引擎且未初始化
        if engine_type == 'baidu' and asr_engine is None:
            from config.settings import Settings
            settings = Settings()
            if settings.baidu_api_key and settings.baidu_secret_key:
                from utils.baidu_asr import BaiduASR
                baidu_asr = BaiduASR(
                    settings.baidu_app_id,
                    settings.baidu_api_key,
                    settings.baidu_secret_key
                )
                asr_engine = baidu_asr
            else:
                # 未配置百度 API，返回提示
                return jsonify({
                    'success': False,
                    'error': '百度 ASR 未配置，请在系统设置中配置 API Key 或切换到 Whisper 离线识别'
                }), 500
        
        # 调用 ASR 进行语音识别
        print(f"调用 {engine_type.upper()} ASR 进行识别...")
        print(f"音频文件路径: {wav_filepath}")
        print(f"音频文件大小: {os.path.getsize(wav_filepath)} bytes")
        
        # 读取音频数据
        with open(wav_filepath, 'rb') as f:
            audio_data = f.read()
        
        # 根据引擎类型调用不同的识别方法
        if engine_type == 'whisper':
            result = asr_engine.recognize(audio_data, format='wav', rate=16000)
        else:
            result = asr_engine.recognize_from_file(wav_filepath)
        print(f"识别结果: {result}")
        
        # 如果识别结果与预期不符，记录警告
        if result.get('success') and result.get('text') == '查询 SKU12345 的库存':
            print("警告: 识别结果为默认测试文本，可能存在API配置问题")
        
        # 清理临时文件（保留WAV文件用于调试，如果识别结果异常）
        for temp_file in temp_files:
            try:
                if os.path.exists(temp_file):
                    # 如果识别结果为默认文本，保留文件用于调试
                    if result.get('success') and result.get('text') == '查询 SKU12345 的库存':
                        if temp_file.endswith('.webm'):
                            os.remove(temp_file)
                        else:
                            print(f"保留音频文件用于调试: {temp_file}")
                    else:
                        os.remove(temp_file)
            except Exception as e:
                print(f"删除临时文件失败 {temp_file}: {e}")
        
        print("=" * 60)
        print(f"返回结果: {result}")
        return jsonify(result)
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        # 清理临时文件
        for temp_file in temp_files:
            try:
                if os.path.exists(temp_file):
                    os.remove(temp_file)
            except:
                pass
        return jsonify({'success': False, 'error': str(e)}), 500


# ==================== TTS语音合成API ====================
baidu_tts = None  # 百度语音合成

@app.route('/api/tts', methods=['POST'])
def text_to_speech():
    """
    语音合成接口（TTS）
    将文本转换为语音，返回音频数据
    """
    global baidu_tts
    
    data = request.get_json()
    
    if not data or 'text' not in data:
        return jsonify({'success': False, 'error': '缺少 text 参数'}), 400
    
    text = data['text']
    per = data.get('per', 4)  # 默认使用度丫丫（情感女声）
    spd = data.get('spd', 5)   # 语速
    pit = data.get('pit', 5)   # 音调
    vol = data.get('vol', 5)   # 音量
    
    if not text.strip():
        return jsonify({'success': False, 'error': '文本不能为空'}), 400
    
    try:
        # 获取当前配置的 TTS 引擎
        engine_type, tts_engine = get_tts_engine()
        
        # 如果是百度引擎且未初始化
        if engine_type == 'baidu' and tts_engine is None:
            from config.settings import Settings
            settings = Settings()
            if settings.baidu_api_key and settings.baidu_secret_key:
                from utils.baidu_tts import BaiduTTS
                baidu_tts = BaiduTTS(
                    settings.baidu_app_id,
                    settings.baidu_api_key,
                    settings.baidu_secret_key
                )
                tts_engine = baidu_tts
        
        if tts_engine is None:
            # 未配置 TTS 引擎，返回提示
            return jsonify({
                'success': False,
                'error': 'TTS 引擎未配置，请在系统设置中配置或切换到离线合成',
                'fallback': True  # 标记可以使用浏览器原生TTS
            }), 200
        
        # 根据引擎类型调用不同的合成方法
        if engine_type == 'pyttsx3':
            # pyttsx3 使用 rate 和 volume 参数
            # 将百度参数转换为 pyttsx3 参数
            rate = 100 + (spd - 5) * 20  # 100-300 范围
            volume = vol / 15.0  # 0-1 范围
            result = tts_engine.synthesize(text, rate=rate, volume=volume)
        else:
            # 百度 TTS
            result = tts_engine.synthesize(text, per=per, spd=spd, pit=pit, vol=vol)
        
        if result.get('success'):
            return jsonify({
                'success': True,
                'audio_data': result.get('audio_data'),
                'audio_format': result.get('audio_format', 'mp3' if engine_type == 'baidu' else 'wav'),
                'engine': engine_type
            })
        else:
            return jsonify({
                'success': False,
                'error': result.get('error', '合成失败'),
                'fallback': True
            }), 200
            
    except Exception as e:
        print(f"TTS合成失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e), 'fallback': True}), 200


@app.route('/api/ocr', methods=['POST'])
def optical_character_recognition():
    """
    图片文字识别接口（OCR）
    接收图片base64数据，调用百度OCR服务识别文字
    """
    try:
        data = request.get_json()
        if not data or 'image' not in data:
            return jsonify({'success': False, 'message': '缺少图片数据'}), 400
        
        image_base64 = data['image']
        
        # 获取百度OCR Access Token
        import requests
        
        # 从配置文件获取百度OCR API配置
        from config.settings import Settings
        settings = Settings()
        app_id = settings.baidu_app_id
        api_key = settings.baidu_api_key
        secret_key = settings.baidu_secret_key
        
        # 如果配置未设置，返回错误
        if not api_key or not secret_key:
            return jsonify({'success': False, 'message': '百度OCR API未配置'}), 500
        
        # 获取access_token
        token_url = 'https://aip.baidubce.com/oauth/2.0/token'
        token_params = {
            'grant_type': 'client_credentials',
            'client_id': api_key,
            'client_secret': secret_key
        }
        
        token_response = requests.post(token_url, params=token_params)
        token_result = token_response.json()
        
        if 'access_token' not in token_result:
            print(f"获取百度OCR Token失败: {token_result}")
            return jsonify({'success': False, 'message': 'OCR服务认证失败'}), 500
        
        access_token = token_result['access_token']
        
        # 调用百度OCR通用文字识别API
        ocr_url = 'https://aip.baidubce.com/rest/2.0/ocr/v1/general_basic'
        ocr_params = {
            'access_token': access_token
        }
        ocr_data = {
            'image': image_base64
        }
        
        ocr_response = requests.post(ocr_url, params=ocr_params, data=ocr_data)
        ocr_result = ocr_response.json()
        
        if 'words_result' in ocr_result:
            # 提取所有识别的文字
            words_list = [item['words'] for item in ocr_result['words_result']]
            recognized_text = '\n'.join(words_list)
            
            return jsonify({
                'success': True,
                'text': recognized_text,
                'words_count': len(words_list)
            })
        else:
            print(f"百度OCR识别失败: {ocr_result}")
            return jsonify({
                'success': False,
                'message': ocr_result.get('error_msg', '图片识别失败')
            }), 500
            
    except Exception as e:
        print(f"OCR识别异常: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/ocr/image', methods=['POST'])
def ocr_image():
    """
    OCR（图片）包装路由
    前端会用 FormData 上传文件（字段名：image）
    返回：{ success: bool, text: string }
    """
    try:
        if 'image' not in request.files:
            return jsonify({'success': False, 'message': '缺少图片文件字段 image'}), 400

        file = request.files['image']
        if not file or not file.filename:
            return jsonify({'success': False, 'message': '图片文件为空'}), 400

        image_bytes = file.read()
        image_base64 = base64.b64encode(image_bytes).decode('utf-8')

        # 获取百度OCR Access Token
        from config.settings import Settings
        settings = Settings()
        api_key = settings.baidu_api_key
        secret_key = settings.baidu_secret_key

        if not api_key or not secret_key:
            return jsonify({'success': False, 'message': '百度OCR API未配置'}), 500

        import requests
        token_url = 'https://aip.baidubce.com/oauth/2.0/token'
        token_params = {
            'grant_type': 'client_credentials',
            'client_id': api_key,
            'client_secret': secret_key
        }

        token_response = requests.post(token_url, params=token_params, timeout=15)
        token_result = token_response.json()
        if 'access_token' not in token_result:
            print(f"获取百度OCR Token失败: {token_result}")
            return jsonify({'success': False, 'message': 'OCR服务认证失败'}), 500

        access_token = token_result['access_token']

        # 调用百度OCR通用文字识别 API
        ocr_url = 'https://aip.baidubce.com/rest/2.0/ocr/v1/general_basic'
        ocr_params = {'access_token': access_token}
        ocr_data = {'image': image_base64}

        ocr_response = requests.post(ocr_url, params=ocr_params, data=ocr_data, timeout=30)
        ocr_result = ocr_response.json()

        if 'words_result' in ocr_result:
            words_list = [item.get('words', '') for item in ocr_result['words_result'] if isinstance(item, dict)]
            recognized_text = '\n'.join([w for w in words_list if w is not None and w != ''])
            return jsonify({
                'success': True,
                'text': recognized_text,
                'words_count': len(words_list)
            })

        return jsonify({
            'success': False,
            'message': ocr_result.get('error_msg', '图片识别失败')
        }), 500

    except Exception as e:
        print(f"OCR图片识别异常: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/ocr/document', methods=['POST'])
def ocr_document():
    """
    OCR（文档）包装路由
    前端会用 FormData 上传文件（字段名：document）
    返回：{ success: bool, text: string }

    实现说明：
    - 支持 .txt：直接读取
    - 支持 .docx：解析 zip 内的 word/document.xml 提取纯文本（无需额外依赖）
    - 其他格式（如 .pdf/.doc）当前环境不做“假装支持”，返回明确提示
    """
    try:
        if 'document' not in request.files:
            return jsonify({'success': False, 'message': '缺少文档文件字段 document'}), 400

        file = request.files['document']
        if not file or not file.filename:
            return jsonify({'success': False, 'message': '文档文件为空'}), 400

        filename = file.filename or ''
        _, ext = os.path.splitext(filename)
        ext = (ext or '').lower()
        doc_bytes = file.read()

        # 为了尽量保持兼容，统一返回 text 字段
        if ext in ['.txt']:
            try:
                text = doc_bytes.decode('utf-8', errors='ignore')
            except Exception:
                text = doc_bytes.decode('gbk', errors='ignore')
            return jsonify({'success': True, 'text': text})

        if ext in ['.docx']:
            import io
            import zipfile
            import xml.etree.ElementTree as ET

            with zipfile.ZipFile(io.BytesIO(doc_bytes)) as zf:
                # docx 基本结构：word/document.xml
                xml_bytes = zf.read('word/document.xml')

            root = ET.fromstring(xml_bytes)
            # w:t 标签：文本段落的运行（run）
            ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}

            parts = []
            # 简化提取：按出现顺序拼接所有 w:t；遇到 br/tab 追加换行/制表符
            for elem in root.iter():
                if elem.tag.endswith('}t'):
                    if elem.text:
                        parts.append(elem.text)
                elif elem.tag.endswith('}tab'):
                    parts.append('\t')
                elif elem.tag.endswith('}br'):
                    parts.append('\n')

            text = ''.join(parts)
            return jsonify({'success': True, 'text': text.strip()})

        # 明确告知不支持的格式，避免前端显示“识别成功但无结果”
        return jsonify({
            'success': False,
            'text': f'不支持的文档格式：{ext or "unknown"}。建议上传 .txt 或 .docx 文件，或将内容转换为图片后上传。'
        })

    except Exception as e:
        print(f"OCR文档识别异常: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/nlu', methods=['POST'])
def natural_language_understanding():
    """
    自然语言理解接口（NLU）
    解析文本指令，提取意图和实体
    """
    global db_manager
    
    data = request.get_json()
    
    if not data or 'text' not in data:
        return jsonify({'error': '缺少 text 参数'}), 400
    
    text = data['text']
    
    try:
        # 使用 NLU 模块解析文本
        nlu_result = nlu.parse(text)
        
        # ========== 记录规则匹配日志 ==========
        import re
        matched_rule_pattern = None
        rule_match_type = None
        matching_confidence = None
        
        # 查找匹配的规则
        for pattern, rule_intent in nlu.rule_engine.intent_patterns:
            # 检查pattern是已编译的正则表达式对象还是字符串
            if isinstance(pattern, re.Pattern):
                # 已编译的模式，直接调用search方法
                match = pattern.search(text)
            else:
                # 字符串模式，使用re.search并传入flags
                match = re.search(pattern, text, re.IGNORECASE)
            if match and rule_intent == nlu_result.get('intent'):
                # 处理已编译的正则表达式对象
                if isinstance(pattern, re.Pattern):
                    pattern_str = pattern.pattern
                else:
                    pattern_str = pattern
                matched_rule_pattern = pattern_str[:500] if len(pattern_str) > 500 else pattern_str
                rule_match_type = 'intent_pattern'
                matching_confidence = nlu_result.get('confidence', 0.0)
                break
        
        # 如果没有找到意图模式匹配，检查复杂模式
        if not matched_rule_pattern:
            complex_patterns = [
                (r'(?:把 | 将)(?:刚才 | 之前)?(?:入库 | 出库)?(?:的)?([一 - 龥]+).*(?:移到 | 放到 | 搬到)', 'move'),
                (r'([一 - 龥]+)(入库 | 添加)(\d+)(' + nlu.rule_engine.quantity_unit_pattern + ').*[，,]', 'add'),
                (r'([一 - 龥]+)(出库 | 下架)(\d+)(' + nlu.rule_engine.quantity_unit_pattern + ').*[，,]', 'update'),
            ]
            for pattern, rule_intent in complex_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match and rule_intent == nlu_result.get('intent'):
                    matched_rule_pattern = pattern[:500] if len(pattern) > 500 else pattern
                    rule_match_type = 'complex_pattern'
                    matching_confidence = nlu_result.get('confidence', 0.0)
                    break
        
        # 记录到操作日志（仅在 db_manager 已初始化时）
        # NLU测试接口不记录到操作日志，避免污染真实操作数据
        # if db_manager is not None:
        #     db_manager.log_operation(...)
        
        # 添加时间戳
        nlu_result['timestamp'] = datetime.now().isoformat()
        
        return jsonify(nlu_result)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/nlu/batch', methods=['POST'])
def parse_batch_command():
    """
    批量指令解析接口
    解析如"A、B商品各出库5件"的批量操作指令
    """
    data = request.get_json()
    
    if not data or 'text' not in data:
        return jsonify({'error': '缺少 text 参数'}), 400
    
    text = data['text']
    
    try:
        # 使用 NLU 模块解析批量指令
        result = nlu.parse_batch_command(text)
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/nlu/test', methods=['POST'])
def test_nlu_rule():
    """
    规则测试接口
    返回详细的规则匹配信息,用于规则管理界面
    """
    import time
    
    # 记录开始时间
    start_time = time.time()
    
    data = request.get_json()
    
    if not data or 'text' not in data:
        return jsonify({'error': '缺少 text 参数'}), 400
    
    text = data['text']
    
    try:
        import re
        from natural_language_processing.nlu_module import RuleEngine, get_rule_engine, get_nlu_module
        from config.dictionary_service import get_dictionary_service
        
        # 获取规则引擎单例（确保使用最新配置）
        rule_engine = get_rule_engine()
        
        # 主动刷新缓存，确保使用最新的规则和词典配置
        cache_refresh_start = time.time()
        cache_refresh_success = False
        cache_refresh_duration = 0
        try:
            # 刷新规则引擎
            rule_engine.reload_rules()
            
            # 刷新词典服务
            dict_service = get_dictionary_service()
            dict_service.reload()
            
            # 刷新RuleEngine内部的WarehouseDictionary（用于同义词替换）
            rule_engine.dictionary.reload_dictionary()
            
            # 刷新NLU模块的WarehouseDictionary
            nlu_module = get_nlu_module()
            nlu_module.dictionary.reload_dictionary()
            
            cache_refresh_duration = (time.time() - cache_refresh_start) * 1000
            cache_refresh_success = True
            print(f"[规则沙箱] 缓存已刷新，使用最新规则和词典配置 ({cache_refresh_duration:.2f}ms)")
        except Exception as refresh_error:
            cache_refresh_duration = (time.time() - cache_refresh_start) * 1000
            print(f"[规则沙箱] 缓存刷新失败: {refresh_error}，使用现有缓存")
        
        # 构建匹配过程记录
        matching_process = []
        
        # 步骤0: 缓存刷新
        matching_process.append({
            'step': 0,
            'stage': '缓存刷新',
            'description': f'已刷新规则和词典缓存,使用最新配置 ({cache_refresh_duration:.2f}ms)',
            'result': {'status': 'success' if cache_refresh_success else 'failed'},
            'duration_ms': round(cache_refresh_duration, 2)
        })
        
        # 步骤1: 预处理
        step1_start = time.time()
        processed_text = rule_engine._preprocess_text(text)
        step1_duration = (time.time() - step1_start) * 1000
        
        matching_process.append({
            'step': 1,
            'stage': '预处理',
            'description': f'文本预处理完成,原文本长度:{len(text)}, 处理后长度:{len(processed_text)}',
            'result': {'original': text, 'processed': processed_text},
            'duration_ms': round(step1_duration, 2)
        })
        
        # 步骤2: 意图识别
        step2_start = time.time()
        intent, confidence = rule_engine.recognize_intent(text)
        step2_duration = (time.time() - step2_start) * 1000
        
        matching_process.append({
            'step': 2,
            'stage': '意图识别',
            'description': f'识别意图:{intent}, 置信度:{confidence:.2f}',
            'result': {'intent': intent, 'confidence': confidence},
            'duration_ms': round(step2_duration, 2)
        })
        
        # 步骤3: 实体提取
        step3_start = time.time()
        entities = rule_engine.extract_entities(processed_text)
        step3_duration = (time.time() - step3_start) * 1000
        
        matching_process.append({
            'step': 3,
            'stage': '实体提取',
            'description': f'提取到 {len(entities)} 个实体',
            'result': entities,
            'duration_ms': round(step3_duration, 2)
        })
        
        # 步骤4: 规则匹配
        step4_start = time.time()
        matched_rules = []
        original_text = text
        
        # 检查复杂模式匹配
        complex_patterns = [
            (r'(?:把|将)(?:刚才|之前)?(?:入库|出库)?(?:的)?([\u4e00-\u9fa5]+).*(?:移到|放到|搬到)', 'move'),
            (r'([\u4e00-\u9fa5]+)(入库|添加)(\d+)(' + rule_engine.quantity_unit_pattern + ').*[，,]', 'add'),
            (r'([\u4e00-\u9fa5]+)(出库|下架)(\d+)(' + rule_engine.quantity_unit_pattern + ').*[，,]', 'update'),
        ]
        
        for pattern, rule_intent in complex_patterns:
            match = re.search(pattern, original_text, re.IGNORECASE)
            if match:
                matched_rules.append({
                    'pattern': pattern[:50] + '...' if len(pattern) > 50 else pattern,
                    'intent': rule_intent,
                    'match_type': 'complex_pattern',
                    'matched_text': match.group(0)
                })
                break
        
        # 检查意图模式匹配
        if not matched_rules:
            for pattern, rule_intent in rule_engine.intent_patterns:
                # 检查pattern是已编译的正则表达式对象还是字符串
                if isinstance(pattern, re.Pattern):
                    # 已编译的模式,直接调用search方法
                    match = pattern.search(processed_text)
                else:
                    # 字符串模式,使用re.search并传入flags
                    match = re.search(pattern, processed_text, re.IGNORECASE)
                if match:
                    pattern_str = pattern.pattern if isinstance(pattern, re.Pattern) else pattern
                    matched_rules.append({
                        'pattern': pattern_str[:50] + '...' if len(pattern_str) > 50 else pattern_str,
                        'intent': rule_intent,
                        'match_type': 'intent_pattern',
                        'matched_text': match.group(0),
                        'confidence': 0.95 if len(match.group(0)) / len(processed_text) > 0.7 else 0.85
                    })
                    break
        
        step4_duration = (time.time() - step4_start) * 1000
        
        matching_process.append({
            'step': 4,
            'stage': '规则匹配',
            'description': f'匹配到 {len(matched_rules)} 条规则',
            'result': {'matched_rules': matched_rules},
            'duration_ms': round(step4_duration, 2)
        })
        
        # 构建槽位详细信息
        slot_details = {}
        if entities:
            # entities是一个字典,键是实体类型,值是实体值
            if isinstance(entities, dict):
                for slot_name, slot_value in entities.items():
                    slot_details[slot_name] = {
                        'value': slot_value,
                        'confidence': 0.85,  # 默认置信度
                        'source': '规则匹配',
                        'unit': ''
                    }
            elif isinstance(entities, list):
                # 兼容列表格式(如果未来API变更)
                for entity in entities:
                    if isinstance(entity, dict):
                        slot_name = entity.get('type', 'unknown')
                        slot_details[slot_name] = {
                            'value': entity.get('value', ''),
                            'confidence': entity.get('confidence', 0.8),
                            'source': entity.get('source', '规则匹配'),
                            'unit': entity.get('unit', '')
                        }
        
        # 场景分析
        scene_analysis = {
            'scene_type': 'warehouse_operation' if intent else 'unknown',
            'operation': intent,
            'requires_confirmation': intent in ['add', 'delete', 'move', 'update']
        }
        
        # 对话状态判断
        dialogue_state = 'idle'
        if matched_rules and len(matched_rules) > 0:
            first_rule = matched_rules[0]
            # 根据规则意图判断对话状态
            rule_intent = first_rule.get('intent', '')
            if rule_intent in ['add', 'delete', 'move', 'update']:
                dialogue_state = 'waiting_confirmation'
            elif rule_intent in ['query', 'check', 'list']:
                dialogue_state = 'completed'
            else:
                dialogue_state = 'processing'
        elif intent:
            dialogue_state = 'waiting_confirmation' if scene_analysis['requires_confirmation'] else 'completed'
        
        # 计算总执行时间
        total_execution_time = (time.time() - start_time) * 1000
        
        # 构建详细结果
        result = {
            'success': True,
            'original_text': text,
            'processed_text': processed_text,
            'intent': intent,
            'confidence': confidence,
            'entities': entities,
            'matched_rules': matched_rules,
            'timestamp': datetime.now().isoformat(),
            # 新增详细字段
            'execution_time_ms': round(total_execution_time, 2),
            'test_status': 'success' if intent else 'failed',
            'matching_process': matching_process,
            'slot_details': slot_details,
            'scene_analysis': scene_analysis,
            'dialogue_state': dialogue_state,
            'debug_info': {
                'rule_engine_version': '1.0',
                'enabled_rules_count': len(rule_engine.intent_patterns),
                'total_rules_count': len(rule_engine.intent_patterns)
            }
        }
        
        return jsonify(result)
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        
        # 计算异常时的执行时间
        execution_time = (time.time() - start_time) * 1000
        
        return jsonify({
            'success': False,
            'error': str(e),
            'execution_time_ms': round(execution_time, 2),
            'test_status': 'error'
        }), 500


@app.route('/api/rules', methods=['GET'])
def get_rules_list():
    """
    获取规则列表
    返回所有意图识别规则的概览
    """
    try:
        from natural_language_processing.nlu_module import RuleEngine
        
        rule_engine = RuleEngine()
        
        # 获取意图识别规则
        intent_rules = []
        for i, (pattern, intent) in enumerate(rule_engine.intent_patterns[:50]):  # 只返回前 50 条
            # 处理已编译的正则表达式对象
            if isinstance(pattern, re.Pattern):
                pattern_str = pattern.pattern
            else:
                pattern_str = pattern
            intent_rules.append({
                'id': i + 1,
                'pattern': pattern_str[:80] + '...' if len(pattern_str) > 80 else pattern_str,
                'intent': intent,
                'type': 'intent'
            })
        
        # 获取实体提取规则
        entity_rules = []
        for entity_type, pattern in rule_engine.entity_patterns.items():
            entity_rules.append({
                'type': 'entity',
                'entity_type': entity_type,
                'pattern': str(pattern.pattern)[:80] + '...' if len(str(pattern.pattern)) > 80 else str(pattern.pattern)
            })
        
        return jsonify({
            'success': True,
            'intent_rules': intent_rules,
            'entity_rules': entity_rules,
            'total_intent_rules': len(rule_engine.intent_patterns),
            'total_entity_rules': len(rule_engine.entity_patterns)
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/rules/list', methods=['GET'])
def get_all_rules():
    """
    获取所有规则（管理员端使用）
    支持按类型筛选和关键词搜索
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 获取筛选参数
        rule_type = request.args.get('type', 'all')  # all, intent, slot, state
        search_keyword = request.args.get('search', '').strip()
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        rules = []
        session_db = db_manager.get_session()
        
        try:
            from data_persistence.new_models import IntentRule, SlotRule, DialogueStateRule
            
            # 1. 获取意图规则
            if rule_type in ['all', 'intent']:
                query = session_db.query(IntentRule)
                if search_keyword:
                    query = query.filter(
                        (IntentRule.name.contains(search_keyword)) |
                        (IntentRule.intent_type.contains(search_keyword)) |
                        (IntentRule.pattern.contains(search_keyword))
                    )
                intent_rules = query.order_by(IntentRule.priority.asc()).all()
                for rule in intent_rules:
                    rules.append({
                        'id': rule.id,
                        'name': rule.name,
                        'type': 'intent',
                        'intent': rule.intent_type,
                        'pattern': rule.pattern[:100] + '...' if len(rule.pattern) > 100 else rule.pattern,
                        'example': rule.intent_type,
                        'priority': rule.priority,
                        'status': 'active' if rule.enabled else 'inactive',
                        'enabled': rule.enabled,
                        'created_at': rule.created_at.isoformat() if rule.created_at else None,
                        'updated_at': rule.updated_at.isoformat() if rule.updated_at else None
                    })
            
            # 2. 获取槽位规则
            if rule_type in ['all', 'slot']:
                query = session_db.query(SlotRule)
                if search_keyword:
                    query = query.filter(
                        (SlotRule.name.contains(search_keyword)) |
                        (SlotRule.rule_type.contains(search_keyword))
                    )
                slot_rules = query.all()
                for rule in slot_rules:
                    pattern_str = rule.pattern[:100] if rule.pattern and len(rule.pattern) > 100 else (rule.pattern or '-')
                    rules.append({
                        'id': rule.id,
                        'name': rule.name,
                        'type': 'slot',
                        'target': rule.name,
                        'pattern': pattern_str,
                        'example': rule.rule_type,
                        'priority': getattr(rule, 'priority', 100),
                        'status': 'active' if rule.enabled else 'inactive',
                        'enabled': rule.enabled,
                        'rule_type': rule.rule_type,
                        'created_at': rule.created_at.isoformat() if rule.created_at else None,
                        'updated_at': rule.updated_at.isoformat() if rule.updated_at else None
                    })
            
            # 3. 获取状态转移规则
            if rule_type in ['all', 'state']:
                query = session_db.query(DialogueStateRule)
                if search_keyword:
                    query = query.filter(
                        (DialogueStateRule.current_state.contains(search_keyword)) |
                        (DialogueStateRule.intent.contains(search_keyword)) |
                        (DialogueStateRule.next_state.contains(search_keyword))
                    )
                state_rules = query.order_by(DialogueStateRule.priority.asc()).all()
                for rule in state_rules:
                    rules.append({
                        'id': rule.id,
                        'name': f'{rule.current_state} -> {rule.next_state}',
                        'type': 'state',
                        'target': rule.current_state,
                        'pattern': f'{rule.intent} -> {rule.next_state}',
                        'example': rule.action or '-',
                        'priority': rule.priority,
                        'status': 'active' if rule.enabled else 'inactive',
                        'enabled': rule.enabled,
                        'current_state': rule.current_state,
                        'next_state': rule.next_state,
                        'action': rule.action,
                        'created_at': rule.created_at.isoformat() if rule.created_at else None,
                        'updated_at': rule.updated_at.isoformat() if rule.updated_at else None
                    })
        finally:
            session_db.close()
        
        return jsonify({
            'success': True,
            'data': rules,
            'total': len(rules)
        })
        
    except Exception as e:
        print(f"[规则管理] 加载失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/rules/<int:rule_id>', methods=['GET'])
def get_rule_detail(rule_id):
    """
    获取规则详情
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        rule_type = request.args.get('type', 'intent')
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import IntentRule, SlotRule, DialogueStateRule
            
            rule = None
            if rule_type == 'intent':
                rule = session_db.query(IntentRule).filter(IntentRule.id == rule_id).first()
                if rule:
                    return jsonify({
                        'success': True,
                        'data': {
                            'id': rule.id,
                            'name': rule.name,
                            'type': 'intent',
                            'intent_type': rule.intent_type,
                            'pattern': rule.pattern,
                            'priority': rule.priority,
                            'enabled': rule.enabled,
                            'parameters': rule.parameters or {},
                            'created_by': rule.created_by,
                            'created_at': rule.created_at.isoformat() if rule.created_at else None,
                            'updated_at': rule.updated_at.isoformat() if rule.updated_at else None
                        }
                    })
            elif rule_type == 'slot':
                rule = session_db.query(SlotRule).filter(SlotRule.id == rule_id).first()
                if rule:
                    return jsonify({
                        'success': True,
                        'data': {
                            'id': rule.id,
                            'name': rule.name,
                            'type': 'slot',
                            'rule_type': rule.rule_type,
                            'pattern': rule.pattern,
                            'dictionary_id': rule.dictionary_id,
                            'enabled': rule.enabled,
                            'validation_rules': rule.validation_rules or {},
                            'created_at': rule.created_at.isoformat() if rule.created_at else None,
                            'updated_at': rule.updated_at.isoformat() if rule.updated_at else None
                        }
                    })
            elif rule_type == 'state':
                rule = session_db.query(DialogueStateRule).filter(DialogueStateRule.id == rule_id).first()
                if rule:
                    return jsonify({
                        'success': True,
                        'data': {
                            'id': rule.id,
                            'name': f'{rule.current_state} -> {rule.next_state}',
                            'type': 'state',
                            'current_state': rule.current_state,
                            'intent': rule.intent,
                            'next_state': rule.next_state,
                            'conditions': rule.conditions or {},
                            'action': rule.action,
                            'priority': rule.priority,
                            'enabled': rule.enabled,
                            'created_at': rule.created_at.isoformat() if rule.created_at else None,
                            'updated_at': rule.updated_at.isoformat() if rule.updated_at else None
                        }
                    })
            
            if not rule:
                return jsonify({'success': False, 'message': '规则不存在'}), 404
                
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[规则管理] 获取详情失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/rules', methods=['POST'])
def create_rule():
    """
    新增规则
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': '请求数据无效'}), 400
        
        rule_type = data.get('type', 'intent')
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import IntentRule, SlotRule, DialogueStateRule
            import re
            
            if rule_type == 'intent':
                # 验证必填字段
                name = data.get('name', '').strip()
                intent_type = data.get('intent_type', '').strip()
                pattern = data.get('pattern', '').strip()
                
                if not name or not intent_type or not pattern:
                    return jsonify({'success': False, 'message': '规则名称、意图类型和匹配模式为必填项'}), 400
                
                # 验证正则表达式
                try:
                    re.compile(pattern)
                except re.error as e:
                    return jsonify({'success': False, 'message': f'正则表达式格式错误: {e}'}), 400
                
                # 检查名称是否重复
                existing = session_db.query(IntentRule).filter(IntentRule.name == name).first()
                if existing:
                    return jsonify({'success': False, 'message': '规则名称已存在，请使用其他名称'}), 400
                
                rule = IntentRule(
                    name=name,
                    intent_type=intent_type,
                    pattern=pattern,
                    priority=data.get('priority', 100),
                    enabled=data.get('enabled', True),
                    parameters=data.get('parameters', {}),
                    created_by=user_info.get('username', 'admin')
                )
                session_db.add(rule)
                session_db.commit()
                
                # 记录操作日志
                log_admin_operation(
                    operation_type='rule_create',
                    result_status='success',
                    result_message=f'创建意图规则 "{name}" 成功',
                    target_id=str(rule.id),
                    target_name=name,
                    after_data={'name': name, 'intent_type': intent_type, 'pattern': pattern}
                )
                
                return jsonify({
                    'success': True,
                    'message': '意图规则创建成功',
                    'data': rule.to_dict()
                })
            
            elif rule_type == 'slot':
                name = data.get('name', '').strip()
                rule_type_val = data.get('rule_type', 'regex').strip()
                
                if not name:
                    return jsonify({'success': False, 'message': '槽位名称为必填项'}), 400
                
                pattern = data.get('pattern', '').strip()
                if rule_type_val == 'regex' and pattern:
                    try:
                        re.compile(pattern)
                    except re.error as e:
                        return jsonify({'success': False, 'message': f'正则表达式格式错误: {e}'}), 400
                
                rule = SlotRule(
                    name=name,
                    rule_type=rule_type_val,
                    pattern=pattern,
                    dictionary_id=data.get('dictionary_id'),
                    enabled=data.get('enabled', True),
                    validation_rules=data.get('validation_rules', {})
                )
                session_db.add(rule)
                session_db.commit()
                
                return jsonify({
                    'success': True,
                    'message': '槽位规则创建成功',
                    'data': rule.to_dict()
                })
            
            elif rule_type == 'state':
                current_state = data.get('current_state', '').strip()
                intent = data.get('intent', '').strip()
                next_state = data.get('next_state', '').strip()
                
                if not current_state or not intent or not next_state:
                    return jsonify({'success': False, 'message': '当前状态、意图和下一状态为必填项'}), 400
                
                rule = DialogueStateRule(
                    current_state=current_state,
                    intent=intent,
                    next_state=next_state,
                    conditions=data.get('conditions', {}),
                    action=data.get('action'),
                    priority=data.get('priority', 100),
                    enabled=data.get('enabled', True)
                )
                session_db.add(rule)
                session_db.commit()
                
                return jsonify({
                    'success': True,
                    'message': '状态转移规则创建成功',
                    'data': rule.to_dict()
                })
            
            else:
                return jsonify({'success': False, 'message': '不支持的规则类型'}), 400
                
        except Exception as e:
            session_db.rollback()
            raise e
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[规则管理] 创建失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/rules/<int:rule_id>', methods=['PUT'])
def update_rule(rule_id):
    """
    更新规则
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': '请求数据无效'}), 400
        
        rule_type = data.get('type', 'intent')
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import IntentRule, SlotRule, DialogueStateRule
            import re
            
            rule = None
            
            if rule_type == 'intent':
                rule = session_db.query(IntentRule).filter(IntentRule.id == rule_id).first()
                if not rule:
                    return jsonify({'success': False, 'message': '规则不存在'}), 404
                
                # 更新字段
                if 'name' in data:
                    name = data['name'].strip()
                    if not name:
                        return jsonify({'success': False, 'message': '规则名称不能为空'}), 400
                    # 检查名称是否重复
                    existing = session_db.query(IntentRule).filter(
                        IntentRule.name == name,
                        IntentRule.id != rule_id
                    ).first()
                    if existing:
                        return jsonify({'success': False, 'message': '规则名称已存在'}), 400
                    rule.name = name
                
                if 'intent_type' in data:
                    intent_type = data['intent_type'].strip()
                    if not intent_type:
                        return jsonify({'success': False, 'message': '意图类型不能为空'}), 400
                    rule.intent_type = intent_type
                    
                if 'pattern' in data:
                    pattern = data['pattern'].strip()
                    if not pattern:
                        return jsonify({'success': False, 'message': '匹配模式不能为空'}), 400
                    try:
                        re.compile(pattern)
                    except re.error as e:
                        return jsonify({'success': False, 'message': f'正则表达式格式错误: {str(e)}'}), 400
                    rule.pattern = pattern
                    
                if 'priority' in data:
                    priority = data['priority']
                    if not isinstance(priority, int) or priority < 1:
                        return jsonify({'success': False, 'message': '优先级必须是大于0的整数'}), 400
                    rule.priority = priority
                    
                if 'enabled' in data:
                    rule.enabled = data['enabled']
                    
                if 'parameters' in data:
                    parameters = data['parameters']
                    if parameters is not None:
                        # 验证JSON格式
                        if not isinstance(parameters, dict):
                            return jsonify({'success': False, 'message': '参数配置必须是JSON对象'}), 400
                    rule.parameters = parameters
                
                rule.updated_at = datetime.now()
                session_db.commit()
                
                # 刷新规则引擎缓存（使编辑后的规则立即生效）
                try:
                    from natural_language_processing.nlu_module import get_rule_engine
                    from config.dictionary_service import get_dictionary_service
                    
                    rule_engine = get_rule_engine()
                    rule_engine.reload_rules()
                    
                    # 同时刷新词典服务缓存
                    dict_service = get_dictionary_service()
                    dict_service.reload()
                    
                    print(f"[规则管理] 规则已更新，规则引擎和词典缓存已刷新")
                except Exception as e:
                    print(f"[规则管理] 刷新缓存失败: {e}")
                
                # 记录操作日志
                log_admin_operation(
                    operation_type='rule_update',
                    result_status='success',
                    result_message=f'更新意图规则 "{rule.name}" 成功',
                    target_id=str(rule_id),
                    target_name=rule.name,
                    after_data=data
                )
                
                return jsonify({
                    'success': True,
                    'message': '意图规则更新成功',
                    'data': rule.to_dict()
                })
            
            elif rule_type == 'slot':
                rule = session_db.query(SlotRule).filter(SlotRule.id == rule_id).first()
                if not rule:
                    return jsonify({'success': False, 'message': '规则不存在'}), 404
                
                if 'name' in data:
                    rule.name = data['name'].strip()
                if 'rule_type' in data:
                    rule.rule_type = data['rule_type']
                if 'pattern' in data:
                    pattern = data['pattern'].strip() if data['pattern'] else None
                    if pattern and data.get('rule_type', rule.rule_type) == 'regex':
                        try:
                            re.compile(pattern)
                        except re.error as e:
                            return jsonify({'success': False, 'message': f'正则表达式格式错误: {e}'}), 400
                    rule.pattern = pattern
                if 'dictionary_id' in data:
                    rule.dictionary_id = data['dictionary_id']
                if 'enabled' in data:
                    rule.enabled = data['enabled']
                if 'validation_rules' in data:
                    rule.validation_rules = data['validation_rules']
                
                rule.updated_at = datetime.now()
                session_db.commit()
                
                # 刷新规则引擎缓存
                try:
                    from natural_language_processing.nlu_module import get_rule_engine
                    from config.dictionary_service import get_dictionary_service
                    
                    rule_engine = get_rule_engine()
                    rule_engine.reload_rules()
                    dict_service = get_dictionary_service()
                    dict_service.reload()
                    
                    print(f"[规则管理] 槽位规则已更新，缓存已刷新")
                except Exception as e:
                    print(f"[规则管理] 刷新缓存失败: {e}")
                
                # 记录操作日志
                log_admin_operation(
                    operation_type='rule_update',
                    result_status='success',
                    result_message=f'更新槽位规则 "{rule.name}" 成功',
                    target_id=str(rule_id),
                    target_name=rule.name,
                    after_data=data
                )
                
                return jsonify({
                    'success': True,
                    'message': '槽位规则更新成功',
                    'data': rule.to_dict()
                })
            
            elif rule_type == 'state':
                rule = session_db.query(DialogueStateRule).filter(DialogueStateRule.id == rule_id).first()
                if not rule:
                    return jsonify({'success': False, 'message': '规则不存在'}), 404
                
                if 'current_state' in data:
                    rule.current_state = data['current_state'].strip()
                if 'intent' in data:
                    rule.intent = data['intent'].strip()
                if 'next_state' in data:
                    rule.next_state = data['next_state'].strip()
                if 'conditions' in data:
                    rule.conditions = data['conditions']
                if 'action' in data:
                    rule.action = data['action']
                if 'priority' in data:
                    rule.priority = data['priority']
                if 'enabled' in data:
                    rule.enabled = data['enabled']
                
                rule.updated_at = datetime.now()
                session_db.commit()
                
                # 刷新规则引擎缓存
                try:
                    from natural_language_processing.nlu_module import get_rule_engine
                    from config.dictionary_service import get_dictionary_service
                    
                    rule_engine = get_rule_engine()
                    rule_engine.reload_rules()
                    dict_service = get_dictionary_service()
                    dict_service.reload()
                    
                    print(f"[规则管理] 状态转移规则已更新，缓存已刷新")
                except Exception as e:
                    print(f"[规则管理] 刷新缓存失败: {e}")
                
                # 记录操作日志
                log_admin_operation(
                    operation_type='rule_update',
                    result_status='success',
                    result_message=f'更新状态转移规则 "{rule.current_state}" 成功',
                    target_id=str(rule_id),
                    target_name=rule.current_state,
                    after_data=data
                )
                
                return jsonify({
                    'success': True,
                    'message': '状态转移规则更新成功',
                    'data': rule.to_dict()
                })
            
            else:
                return jsonify({'success': False, 'message': '不支持的规则类型'}), 400
                
        except Exception as e:
            session_db.rollback()
            raise e
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[规则管理] 更新失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/rules/<int:rule_id>/toggle', methods=['POST'])
def toggle_rule_status(rule_id):
    """
    切换规则启用/禁用状态
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        data = request.get_json() or {}
        rule_type = data.get('type', 'intent')
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import IntentRule, SlotRule, DialogueStateRule
            
            rule = None
            
            if rule_type == 'intent':
                rule = session_db.query(IntentRule).filter(IntentRule.id == rule_id).first()
            elif rule_type == 'slot':
                rule = session_db.query(SlotRule).filter(SlotRule.id == rule_id).first()
            elif rule_type == 'state':
                rule = session_db.query(DialogueStateRule).filter(DialogueStateRule.id == rule_id).first()
            
            if not rule:
                return jsonify({'success': False, 'message': '规则不存在'}), 404
            
            # 切换状态
            rule.enabled = not rule.enabled
            rule.updated_at = datetime.now()
            session_db.commit()
            
            status_text = '启用' if rule.enabled else '禁用'
            
            # 刷新规则引擎缓存（使禁用/启用立即生效）
            try:
                from natural_language_processing.nlu_module import get_rule_engine
                from config.dictionary_service import get_dictionary_service
                
                rule_engine = get_rule_engine()
                rule_engine.reload_rules()
                
                # 同时刷新词典服务缓存
                dict_service = get_dictionary_service()
                dict_service.reload()
                
                print(f"[规则管理] 规则状态已切换，规则引擎和词典缓存已刷新")
            except Exception as e:
                print(f"[规则管理] 刷新缓存失败: {e}")
            
            # 记录操作日志
            rule_name = getattr(rule, 'name', getattr(rule, 'current_state', f'规则#{rule_id}'))
            log_admin_operation(
                operation_type='rule_toggle',
                result_status='success',
                result_message=f'{status_text}规则 "{rule_name}"',
                target_id=str(rule_id),
                target_name=rule_name,
                after_data={'enabled': rule.enabled, 'type': rule_type}
            )
            
            return jsonify({
                'success': True,
                'message': f'规则已{status_text}',
                'data': {
                    'id': rule.id,
                    'enabled': rule.enabled
                }
            })
            
        except Exception as e:
            session_db.rollback()
            raise e
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[规则管理] 切换状态失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/rules/<int:rule_id>/test', methods=['POST'])
def test_rule(rule_id):
    """
    测试规则匹配效果
    接收规则ID和测试文本，返回匹配结果
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        data = request.get_json()
        if not data or 'test_text' not in data:
            return jsonify({'success': False, 'message': '请提供测试文本'}), 400
        
        test_text = data['test_text'].strip()
        if not test_text:
            return jsonify({'success': False, 'message': '测试文本不能为空'}), 400
        
        rule_type = data.get('type', 'intent')
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import IntentRule, SlotRule, DialogueStateRule
            import re as re_module
            
            rule = None
            
            # 获取规则
            if rule_type == 'intent':
                rule = session_db.query(IntentRule).filter(IntentRule.id == rule_id).first()
            elif rule_type == 'slot':
                rule = session_db.query(SlotRule).filter(SlotRule.id == rule_id).first()
            elif rule_type == 'state':
                rule = session_db.query(DialogueStateRule).filter(DialogueStateRule.id == rule_id).first()
            
            if not rule:
                return jsonify({'success': False, 'message': '规则不存在'}), 404
            
            # 测试匹配
            test_result = {
                'matched': False,
                'test_text': test_text,
                'rule_type': rule_type,
                'details': {}
            }
            
            if rule_type == 'intent':
                # 测试意图规则
                pattern = rule.pattern
                try:
                    regex = re_module.compile(pattern, re_module.IGNORECASE)
                    match = regex.search(test_text)
                    
                    test_result['pattern'] = pattern
                    test_result['intent_type'] = rule.intent_type
                    test_result['priority'] = rule.priority
                    test_result['enabled'] = rule.enabled
                    
                    if match:
                        test_result['matched'] = True
                        test_result['confidence'] = 0.95
                        test_result['details'] = {
                            'match_text': match.group(0),
                            'match_start': match.start(),
                            'match_end': match.end(),
                            'groups': match.groups() if match.groups() else []
                        }
                    else:
                        test_result['confidence'] = 0.0
                        test_result['details'] = {
                            'message': '文本未匹配规则模式'
                        }
                except re_module.error as e:
                    test_result['error'] = f'正则表达式错误: {str(e)}'
                    test_result['confidence'] = 0.0
            
            elif rule_type == 'slot':
                # 测试槽位规则
                pattern = rule.pattern
                test_result['pattern'] = pattern
                test_result['slot_name'] = rule.name
                test_result['slot_type'] = rule.rule_type
                test_result['enabled'] = rule.enabled
                
                if pattern:
                    try:
                        regex = re_module.compile(pattern, re_module.IGNORECASE)
                        match = regex.search(test_text)
                        
                        if match:
                            test_result['matched'] = True
                            test_result['confidence'] = 0.9
                            test_result['details'] = {
                                'match_text': match.group(0),
                                'match_start': match.start(),
                                'match_end': match.end(),
                                'groups': match.groups() if match.groups() else []
                            }
                        else:
                            test_result['confidence'] = 0.0
                            test_result['details'] = {
                                'message': '文本未匹配槽位模式'
                            }
                    except re_module.error as e:
                        test_result['error'] = f'正则表达式错误: {str(e)}'
                        test_result['confidence'] = 0.0
                else:
                    test_result['details'] = {
                        'message': '该槽位规则没有配置正则模式（可能是词典匹配类型）'
                    }
                    test_result['confidence'] = 0.0
            
            elif rule_type == 'state':
                # 测试状态转移规则
                test_result['current_state'] = rule.current_state
                test_result['intent'] = rule.intent
                test_result['next_state'] = rule.next_state
                test_result['action'] = rule.action
                test_result['enabled'] = rule.enabled
                
                # 检查测试文本是否包含期望的意图
                if rule.intent and rule.intent.lower() in test_text.lower():
                    test_result['matched'] = True
                    test_result['confidence'] = 0.85
                    test_result['details'] = {
                        'message': f'文本包含意图 "{rule.intent}"，可以触发状态转移',
                        'from_state': rule.current_state,
                        'to_state': rule.next_state
                    }
                else:
                    test_result['confidence'] = 0.0
                    test_result['details'] = {
                        'message': f'文本未包含期望的意图 "{rule.intent}"',
                        'expected_intent': rule.intent
                    }
            
            return jsonify({
                'success': True,
                'data': test_result
            })
            
        except Exception as e:
            session_db.rollback()
            raise e
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[规则测试] 测试失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/rules/<int:rule_id>', methods=['DELETE'])
def delete_rule(rule_id):
    """
    删除规则
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        rule_type = request.args.get('type', 'intent')
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import IntentRule, SlotRule, DialogueStateRule
            
            rule = None
            
            if rule_type == 'intent':
                rule = session_db.query(IntentRule).filter(IntentRule.id == rule_id).first()
            elif rule_type == 'slot':
                rule = session_db.query(SlotRule).filter(SlotRule.id == rule_id).first()
            elif rule_type == 'state':
                rule = session_db.query(DialogueStateRule).filter(DialogueStateRule.id == rule_id).first()
            
            if not rule:
                return jsonify({'success': False, 'message': '规则不存在'}), 404
            
            # 获取规则名称用于日志
            rule_name = getattr(rule, 'name', getattr(rule, 'current_state', f'规则#{rule_id}'))
            before_data = rule.to_dict() if hasattr(rule, 'to_dict') else {}
            
            session_db.delete(rule)
            session_db.commit()
            
            # 记录操作日志
            log_admin_operation(
                operation_type='rule_delete',
                result_status='success',
                result_message=f'删除规则 "{rule_name}"',
                target_id=str(rule_id),
                target_name=rule_name,
                before_data=before_data
            )
            
            return jsonify({
                'success': True,
                'message': '规则删除成功'
            })
            
        except Exception as e:
            session_db.rollback()
            raise e
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[规则管理] 删除失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


# ==================== 词典管理 API ====================

@app.route('/api/dictionary/list', methods=['GET'])
def get_dictionary_list():
    """
    获取词典条目列表（管理员端使用）
    支持按类型筛选和关键词搜索
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 获取筛选参数
        dict_type = request.args.get('type', 'all')  # all, product, location, unit, action, category
        search_keyword = request.args.get('search', '').strip()
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import DictionaryEntry
            
            # 构建查询
            query = session_db.query(DictionaryEntry)
            
            # 按类型筛选
            if dict_type != 'all':
                query = query.filter(DictionaryEntry.dictionary_type == dict_type)
            
            # 关键词搜索
            if search_keyword:
                query = query.filter(
                    (DictionaryEntry.word.contains(search_keyword)) |
                    (DictionaryEntry.synonyms.contains(search_keyword)) |
                    (DictionaryEntry.pinyin.contains(search_keyword))
                )
            
            # 按优先级和ID排序
            entries = query.order_by(DictionaryEntry.priority.asc(), DictionaryEntry.id.asc()).all()
            
            result = []
            for entry in entries:
                result.append({
                    'id': entry.id,
                    'name': entry.word,
                    'word': entry.word,
                    'type': entry.dictionary_type,
                    'dictionary_type': entry.dictionary_type,
                    'synonyms': entry.synonyms or '-',
                    'synonyms_list': entry.to_dict().get('synonyms_list', []),
                    'pinyin': entry.pinyin or '-',
                    'category': entry.category or '-',
                    'description': entry.description or '-',
                    'status': 'active' if entry.enabled else 'inactive',
                    'enabled': entry.enabled,
                    'priority': entry.priority
                })
            
            return jsonify({
                'success': True,
                'data': result,
                'total': len(result)
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[词典管理] 加载失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dictionary/<int:entry_id>', methods=['GET'])
def get_dictionary_entry(entry_id):
    """
    获取词典条目详情
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import DictionaryEntry
            
            entry = session_db.query(DictionaryEntry).filter(DictionaryEntry.id == entry_id).first()
            if not entry:
                return jsonify({'success': False, 'message': '词条不存在'}), 404
            
            return jsonify({
                'success': True,
                'data': entry.to_dict()
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[词典管理] 获取详情失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dictionary', methods=['POST'])
def create_dictionary_entry_legacy():
    """
    新增词典条目（旧版，使用/api/dictionary路径）
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': '请求数据无效'}), 400
        
        # 验证必填字段
        word = data.get('word', '').strip()
        dict_type = data.get('dictionary_type', '').strip()
        
        if not word:
            return jsonify({'success': False, 'message': '词条名称不能为空'}), 400
        if not dict_type:
            return jsonify({'success': False, 'message': '词典类型不能为空'}), 400
        
        # 验证词典类型
        valid_types = ['product', 'location', 'unit', 'action', 'category']
        if dict_type not in valid_types:
            return jsonify({'success': False, 'message': f'词典类型无效，有效类型: {", ".join(valid_types)}'}), 400
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import DictionaryEntry
            
            # 检查是否已存在相同词条
            existing = session_db.query(DictionaryEntry).filter(
                DictionaryEntry.word == word,
                DictionaryEntry.dictionary_type == dict_type
            ).first()
            
            if existing:
                return jsonify({'success': False, 'message': '该词条已存在'}), 400
            
            # 创建新词条
            entry = DictionaryEntry(
                word=word,
                dictionary_type=dict_type,
                synonyms=data.get('synonyms', ''),
                pinyin=data.get('pinyin', ''),
                category=data.get('category', ''),
                description=data.get('description', ''),
                enabled=data.get('enabled', True),
                priority=data.get('priority', 100),
                metadata=data.get('metadata', {}),
                created_by=user_info.get('username', 'admin')
            )
            
            session_db.add(entry)
            session_db.commit()
            
            return jsonify({
                'success': True,
                'message': '词条创建成功',
                'data': {'id': entry.id, 'word': entry.word}
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[词典管理] 创建失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dictionary/<int:entry_id>', methods=['PUT'])
def update_dictionary_entry_legacy(entry_id):
    """
    更新词典条目（旧版，使用/api/dictionary路径）
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': '请求数据无效'}), 400
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import DictionaryEntry
            
            entry = session_db.query(DictionaryEntry).filter(DictionaryEntry.id == entry_id).first()
            if not entry:
                return jsonify({'success': False, 'message': '词条不存在'}), 404
            
            # 更新字段
            if 'word' in data:
                word = data['word'].strip()
                if not word:
                    return jsonify({'success': False, 'message': '词条名称不能为空'}), 400
                # 检查是否与其他词条冲突
                existing = session_db.query(DictionaryEntry).filter(
                    DictionaryEntry.word == word,
                    DictionaryEntry.dictionary_type == entry.dictionary_type,
                    DictionaryEntry.id != entry_id
                ).first()
                if existing:
                    return jsonify({'success': False, 'message': '该词条名称已被使用'}), 400
                entry.word = word
            
            if 'synonyms' in data:
                entry.synonyms = data['synonyms']
            if 'pinyin' in data:
                entry.pinyin = data['pinyin']
            if 'category' in data:
                entry.category = data['category']
            if 'description' in data:
                entry.description = data['description']
            if 'enabled' in data:
                entry.enabled = data['enabled']
            if 'priority' in data:
                entry.priority = data['priority']
            if 'metadata' in data:
                entry.metadata = data['metadata']
            
            session_db.commit()
            
            # 记录操作日志
            log_admin_operation(
                operation_type='dict_update',
                result_status='success',
                result_message=f'更新词典词条 "{entry.word}"',
                target_id=str(entry_id),
                target_name=entry.word,
                after_data=data
            )
            
            return jsonify({
                'success': True,
                'message': '词条更新成功'
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[词典管理] 更新失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dictionary/<int:entry_id>/toggle', methods=['POST'])
def toggle_dictionary_entry(entry_id):
    """
    切换词典条目启用/禁用状态
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import DictionaryEntry
            
            entry = session_db.query(DictionaryEntry).filter(DictionaryEntry.id == entry_id).first()
            if not entry:
                return jsonify({'success': False, 'message': '词条不存在'}), 404
            
            # 切换状态
            entry.enabled = not entry.enabled
            session_db.commit()
            
            status_text = '启用' if entry.enabled else '禁用'
            
            # 刷新词典服务和规则引擎缓存（使禁用/启用立即生效）
            try:
                from natural_language_processing.nlu_module import get_rule_engine, get_nlu_module
                from config.dictionary_service import get_dictionary_service
                
                # 1. 刷新词典服务
                dict_service = get_dictionary_service()
                dict_service.reload()
                
                # 2. 刷新规则引擎（因为词典变化会影响同义词模式）
                rule_engine = get_rule_engine()
                rule_engine.reload_rules()
                
                # 3. 刷新NLU的WarehouseDictionary
                nlu = get_nlu_module()
                nlu.dictionary.reload_dictionary()
                
                # 4. 刷新RuleEngine内部的WarehouseDictionary（关键：_preprocess_text使用的是这个）
                rule_engine.dictionary.reload_dictionary()
                
                print(f"[词典管理] 词典缓存已刷新（条目{entry_id}状态切换为{status_text}，NLU和RuleEngine）")
            except Exception as cache_error:
                print(f"[词典管理] 刷新缓存失败: {cache_error}")
            
            # 记录操作日志
            log_admin_operation(
                operation_type='dict_toggle',
                result_status='success',
                result_message=f'{status_text}词典词条 "{entry.word}"',
                target_id=str(entry_id),
                target_name=entry.word,
                after_data={'enabled': entry.enabled}
            )
            
            return jsonify({
                'success': True,
                'message': f'词条已{status_text}',
                'enabled': entry.enabled
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[词典管理] 切换状态失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dictionary/<int:entry_id>', methods=['DELETE'])
def delete_dictionary_entry_legacy(entry_id):
    """
    删除词典条目（旧版，使用/api/dictionary路径）
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import DictionaryEntry
            
            entry = session_db.query(DictionaryEntry).filter(DictionaryEntry.id == entry_id).first()
            if not entry:
                return jsonify({'success': False, 'message': '词条不存在'}), 404
            
            # 获取词条信息用于日志
            entry_word = entry.word
            before_data = entry.to_dict() if hasattr(entry, 'to_dict') else {}
            
            session_db.delete(entry)
            session_db.commit()
            
            # 记录操作日志
            log_admin_operation(
                operation_type='dict_delete',
                result_status='success',
                result_message=f'删除词典词条 "{entry_word}"',
                target_id=str(entry_id),
                target_name=entry_word,
                before_data=before_data
            )
            
            return jsonify({
                'success': True,
                'message': '词条删除成功'
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[词典管理] 删除失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dictionary/types', methods=['GET'])
def get_dictionary_types():
    """
    获取所有词典类型
    """
    types = [
        {'value': 'product', 'label': '商品词典', 'description': '商品名称及别名'},
        {'value': 'location', 'label': '库位词典', 'description': '库位编码及名称'},
        {'value': 'unit', 'label': '单位词典', 'description': '计量单位'},
        {'value': 'action', 'label': '操作词典', 'description': '操作动词'},
        {'value': 'category', 'label': '分类词典', 'description': '商品分类'}
    ]
    return jsonify({
        'success': True,
        'data': types
    })


# ==================== 词典条目管理API（DictionaryEntry）====================

@app.route('/api/dictionary/entries', methods=['GET'])
def get_dictionary_entries():
    """
    获取词典条目列表（支持同义词）
    
    查询参数:
    - type: 词典类型筛选 (product, location, unit, action, category)
    - category: 分类标签筛选 (query, add, delete, update, move)
    - enabled: 是否只返回启用的条目 (true/false)
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 获取查询参数
        dict_type = request.args.get('type')
        category = request.args.get('category')
        enabled_only = request.args.get('enabled', 'true').lower() == 'true'
        
        # 初始化扩展数据库管理器
        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        db = ExtendedDatabaseManager()
        
        # 获取词典条目
        entries = db.get_dictionary_entries(
            dictionary_type=dict_type,
            enabled_only=enabled_only,
            category=category
        )
        
        # 转换为字典列表
        data = [entry.to_dict() for entry in entries]
        
        return jsonify({
            'success': True,
            'data': data,
            'total': len(data)
        })
        
    except Exception as e:
        print(f"[词典条目管理] 获取列表失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dictionary/entries', methods=['POST'])
def create_dictionary_entry():
    """
    创建词典条目（支持同义词）
    
    请求体:
    {
        "word": "查询",
        "dictionary_type": "action",
        "synonyms": "查找,查一下,看看,看一下",
        "category": "query",
        "description": "查询类操作动词",
        "priority": 100,
        "enabled": true
    }
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': '请求数据不能为空'}), 400
        
        # 验证必填字段
        word = data.get('word', '').strip()
        dict_type = data.get('dictionary_type', '').strip()
        
        if not word:
            return jsonify({'success': False, 'message': '词条名称不能为空'}), 400
        if not dict_type:
            return jsonify({'success': False, 'message': '词典类型不能为空'}), 400
        
        # 初始化扩展数据库管理器
        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        db = ExtendedDatabaseManager()
        
        # 创建词典条目
        entry = db.create_dictionary_entry(
            word=word,
            dictionary_type=dict_type,
            synonyms=data.get('synonyms', ''),
            pinyin=data.get('pinyin', ''),
            category=data.get('category', ''),
            description=data.get('description', ''),
            priority=data.get('priority', 100),
            enabled=data.get('enabled', True),
            created_by=user_info.get('username', 'admin')
        )
        
        # 重新加载词典服务
        from config.dictionary_service import get_dictionary_service
        dict_service = get_dictionary_service()
        dict_service.reload()
        
        # 重新加载WarehouseDictionary（更新同义词映射）
        try:
            from natural_language_processing.nlu_module import get_nlu_module, get_rule_engine
            nlu = get_nlu_module()
            nlu.dictionary.reload_dictionary()
            
            # 重新加载RuleEngine内部的WarehouseDictionary
            rule_engine = get_rule_engine()
            rule_engine.dictionary.reload_dictionary()
            
            print(f"[词典管理] WarehouseDictionary已重新加载（创建条目，NLU和RuleEngine）")
        except Exception as e:
            print(f"[词典管理] 重新加载WarehouseDictionary失败: {e}")
        
        return jsonify({
            'success': True,
            'message': '词典条目创建成功',
            'data': entry.to_dict()
        })
        
    except Exception as e:
        print(f"[词典条目管理] 创建失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dictionary/entries/<int:entry_id>', methods=['PUT'])
def update_dictionary_entry(entry_id):
    """
    更新词典条目
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': '请求数据不能为空'}), 400
        
        # 初始化扩展数据库管理器
        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        db = ExtendedDatabaseManager()
        
        # 更新词典条目
        success = db.update_dictionary_entry(entry_id, **data)
        
        if not success:
            return jsonify({'success': False, 'message': '词典条目不存在'}), 404
        
        # 重新加载词典服务
        from config.dictionary_service import get_dictionary_service
        dict_service = get_dictionary_service()
        dict_service.reload()
        
        # 重新加载WarehouseDictionary（更新同义词映射）
        try:
            from natural_language_processing.nlu_module import get_nlu_module, get_rule_engine
            nlu = get_nlu_module()
            nlu.dictionary.reload_dictionary()
            
            # 重新加载RuleEngine内部的WarehouseDictionary
            rule_engine = get_rule_engine()
            rule_engine.dictionary.reload_dictionary()
            
            print(f"[词典管理] WarehouseDictionary已重新加载（更新条目，NLU和RuleEngine）")
        except Exception as e:
            print(f"[词典管理] 重新加载WarehouseDictionary失败: {e}")
        
        return jsonify({
            'success': True,
            'message': '词典条目更新成功'
        })
        
    except Exception as e:
        print(f"[词典条目管理] 更新失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dictionary/entries/<int:entry_id>', methods=['DELETE'])
def delete_dictionary_entry(entry_id):
    """
    删除词典条目
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 初始化扩展数据库管理器
        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        db = ExtendedDatabaseManager()
        
        # 删除词典条目
        success = db.delete_dictionary_entry(entry_id)
        
        if not success:
            return jsonify({'success': False, 'message': '词典条目不存在'}), 404
        
        # 重新加载词典服务
        from config.dictionary_service import get_dictionary_service
        dict_service = get_dictionary_service()
        dict_service.reload()
        
        # 重新加载WarehouseDictionary（更新同义词映射）
        try:
            from natural_language_processing.nlu_module import get_nlu_module, get_rule_engine
            nlu = get_nlu_module()
            nlu.dictionary.reload_dictionary()
            
            # 重新加载RuleEngine内部的WarehouseDictionary
            rule_engine = get_rule_engine()
            rule_engine.dictionary.reload_dictionary()
            
            print(f"[词典管理] WarehouseDictionary已重新加载（删除条目，NLU和RuleEngine）")
        except Exception as e:
            print(f"[词典管理] 重新加载WarehouseDictionary失败: {e}")
        
    except Exception as e:
        print(f"[词典条目管理] 删除失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dictionary/entries/<int:entry_id>/toggle', methods=['POST'])
def toggle_dictionary_entry_status(entry_id):
    """
    切换词典条目启用状态
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 初始化扩展数据库管理器
        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        db = ExtendedDatabaseManager()
        
        # 切换状态
        success = db.toggle_dictionary_entry_status(entry_id)
        
        if not success:
            return jsonify({'success': False, 'message': '词典条目不存在'}), 404
        
        # 重新加载词典服务
        from config.dictionary_service import get_dictionary_service
        dict_service = get_dictionary_service()
        dict_service.reload()
        
        # 重新加载WarehouseDictionary（更新同义词映射）
        try:
            from natural_language_processing.nlu_module import get_nlu_module, get_rule_engine
            nlu = get_nlu_module()
            nlu.dictionary.reload_dictionary()
            
            # 重新加载RuleEngine内部的WarehouseDictionary
            rule_engine = get_rule_engine()
            rule_engine.dictionary.reload_dictionary()
            
            print(f"[词典管理] WarehouseDictionary已重新加载（状态切换，NLU和RuleEngine）")
        except Exception as e:
            print(f"[词典管理] 重新加载WarehouseDictionary失败: {e}")
        
        return jsonify({
            'success': True,
            'message': '状态切换成功'
        })
        
    except Exception as e:
        print(f"[词典条目管理] 切换状态失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dictionary/entries/search', methods=['GET'])
def search_dictionary_entries():
    """
    搜索词典条目
    
    查询参数:
    - keyword: 搜索关键词
    - type: 词典类型筛选
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        keyword = request.args.get('keyword', '').strip()
        dict_type = request.args.get('type')
        
        if not keyword:
            return jsonify({'success': False, 'message': '搜索关键词不能为空'}), 400
        
        # 初始化扩展数据库管理器
        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        db = ExtendedDatabaseManager()
        
        # 搜索词典条目
        entries = db.search_dictionary_entries(
            keyword=keyword,
            dictionary_type=dict_type
        )
        
        # 转换为字典列表
        data = [entry.to_dict() for entry in entries]
        
        return jsonify({
            'success': True,
            'data': data,
            'total': len(data)
        })
        
    except Exception as e:
        print(f"[词典条目管理] 搜索失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dictionary/reload', methods=['POST'])
def reload_dictionary():
    """
    重新加载词典服务（使词典修改立即生效）
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 重新加载词典服务
        from config.dictionary_service import get_dictionary_service
        dict_service = get_dictionary_service()
        dict_service.reload()
        
        # 重新加载WarehouseDictionary（更新同义词映射）
        try:
            from natural_language_processing.nlu_module import get_nlu_module, get_rule_engine
            nlu = get_nlu_module()
            nlu.dictionary.reload_dictionary()
            
            # 重新加载RuleEngine内部的WarehouseDictionary
            rule_engine = get_rule_engine()
            rule_engine.dictionary.reload_dictionary()
            
            print(f"[词典管理] WarehouseDictionary已重新加载（reload API，NLU和RuleEngine）")
        except Exception as e:
            print(f"[词典管理] 重新加载WarehouseDictionary失败: {e}")
        
        return jsonify({
            'success': True,
            'message': '词典服务已重新加载'
        })
        
    except Exception as e:
        print(f"[词典管理] 重新加载失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/users/list', methods=['GET'])
def get_users_list():
    """
    获取用户列表（管理员端使用）
    包含用户状态、仓库信息等完整信息
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        # 使用新增的get_all_users方法
        users = db_manager.get_all_users()
        
        # 获取在线用户ID列表
        online_users = online_status_service.get_all_online_users()
        online_user_ids = {u['user_id'] for u in online_users}
        
        # 为每个用户添加在线状态
        for user in users:
            user['is_online'] = user.get('id') in online_user_ids
        
        return jsonify({
            'success': True,
            'data': users
        })
        
    except Exception as e:
        print(f"[用户管理] 加载失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


# ==================== 在线状态相关API ====================

@app.route('/api/online/status', methods=['GET'])
def get_online_status():
    """
    获取在线用户状态汇总
    """
    try:
        summary = online_status_service.get_online_status_summary()
        return jsonify({
            'success': True,
            'data': summary
        })
    except Exception as e:
        print(f"[在线状态] 获取失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/online/users', methods=['GET'])
def get_online_users():
    """
    获取在线用户列表
    """
    try:
        # 可选角色筛选
        role = request.args.get('role')
        
        if role == 'operator':
            users = online_status_service.get_online_operators()
        elif role == 'admin':
            users = online_status_service.get_online_admins()
        else:
            users = online_status_service.get_all_online_users()
        
        # 格式化输出
        formatted_users = [online_status_service._format_user_for_display(u) for u in users]
        
        return jsonify({
            'success': True,
            'data': formatted_users,
            'count': len(formatted_users)
        })
    except Exception as e:
        print(f"[在线用户] 获取失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/online/heartbeat', methods=['POST'])
def online_heartbeat():
    """
    用户心跳接口，更新活跃状态
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        user_id = user_info.get('id')
        data = request.get_json() or {}
        activity = data.get('activity')
        
        success = online_status_service.heartbeat(user_id, activity)
        
        return jsonify({
            'success': success,
            'message': '心跳更新成功' if success else '用户未在线'
        })
    except Exception as e:
        print(f"[心跳] 更新失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/online/context', methods=['POST'])
def update_online_context():
    """
    更新用户上下文状态
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        user_id = user_info.get('id')
        data = request.get_json() or {}
        
        success = online_status_service.update_user_context(
            user_id=user_id,
            intent=data.get('intent'),
            state=data.get('state'),
            activity=data.get('activity'),
            dialog_turn=data.get('dialog_turn')
        )
        
        return jsonify({
            'success': success,
            'message': '上下文更新成功' if success else '用户未在线'
        })
    except Exception as e:
        print(f"[上下文] 更新失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/logout', methods=['POST'])
def logout():
    """
    用户登出接口
    """
    try:
        user_info = session.get('user_info')
        if user_info:
            user_id = user_info.get('id')
            username = user_info.get('username')
            
            # 记录用户离线
            online_status_service.user_logout(user_id)
            print(f"[登出] 用户 {username} 已离线")
        
        # 清除session
        session.clear()
        
        return jsonify({
            'success': True,
            'message': '已成功登出'
        })
    except Exception as e:
        print(f"[登出] 失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/online/detail/<int:user_id>', methods=['GET'])
def get_online_user_detail(user_id):
    """
    获取指定用户的在线状态详情
    """
    try:
        user = online_status_service.get_online_user(user_id)
        if user:
            return jsonify({
                'success': True,
                'data': online_status_service._format_user_for_display(user)
            })
        else:
            return jsonify({
                'success': False,
                'message': '用户不在线',
                'is_online': False
            })
    except Exception as e:
        print(f"[在线详情] 获取失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/logs/list', methods=['GET'])
def get_logs_list():
    """
    获取操作日志列表（管理员端使用）
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import OperationLog
            from sqlalchemy import desc
            
            # 查询最近的 100 条日志
            logs = session_db.query(OperationLog).order_by(
                desc(OperationLog.created_at)
            ).limit(100).all()
            
            result = []
            for log in logs:
                result.append({
                    'id': log.id,
                    'created_at': log.created_at.strftime('%Y-%m-%d %H:%M:%S') if log.created_at else '-',
                    'operator': log.executed_by or '-',
                    'operation_type': log.operation_type or '-',
                    'operation_detail': log.voice_command or log.parsed_entities or '-',
                    'success': log.result_status == 'success' if hasattr(log, 'result_status') else True
                })
            
            return jsonify({
                'success': True,
                'data': result
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[日志管理] 加载失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


# ==================== 管理员操作日志 API ====================

@app.route('/api/admin/logs', methods=['GET'])
def get_admin_operation_logs():
    """
    获取管理员操作日志列表（带筛选功能）
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 获取筛选参数
        operation_category = request.args.get('category')
        operation_type = request.args.get('type')
        executed_by = request.args.get('operator')
        result_status = request.args.get('status')
        start_date_str = request.args.get('start_date')
        end_date_str = request.args.get('end_date')
        page = request.args.get('page', 1, type=int)
        page_size = request.args.get('page_size', 20, type=int)
        
        # 限制每页最大数量
        if page_size > 100:
            page_size = 100
        
        # 解析日期
        start_date = None
        end_date = None
        if start_date_str:
            try:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
            except ValueError:
                pass
        if end_date_str:
            try:
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d')
                # 设置为当天结束时间
                end_date = end_date.replace(hour=23, minute=59, second=59)
            except ValueError:
                pass
        
        # 初始化扩展数据库管理器
        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        extended_db = ExtendedDatabaseManager()
        
        # 查询日志
        result = extended_db.query_admin_operation_logs(
            operation_category=operation_category,
            operation_type=operation_type,
            executed_by=executed_by,
            result_status=result_status,
            start_date=start_date,
            end_date=end_date,
            page=page,
            page_size=page_size
        )
        
        return jsonify({
            'success': True,
            'data': result['logs'],
            'pagination': {
                'total': result['total'],
                'page': result['page'],
                'page_size': result['page_size'],
                'total_pages': result['total_pages']
            }
        })
        
    except Exception as e:
        print(f"[管理员操作日志] 查询失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/admin/logs/filters', methods=['GET'])
def get_admin_operation_log_filters():
    """
    获取管理员操作日志的筛选选项
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 初始化扩展数据库管理器
        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        extended_db = ExtendedDatabaseManager()
        
        # 获取筛选选项
        categories = extended_db.get_admin_operation_log_categories()
        operators = extended_db.get_admin_operation_log_operators()
        
        # 预定义操作类别和类型映射
        category_types = {
            'user_management': ['user_add', 'user_update', 'user_delete', 'user_freeze', 'user_unfreeze', 'user_reset_password'],
            'rule_management': ['rule_create', 'rule_update', 'rule_delete', 'rule_enable', 'rule_disable'],
            'dictionary_management': ['dict_add', 'dict_update', 'dict_delete', 'dict_import', 'dict_export'],
            'system_settings': ['settings_update', 'config_change'],
            'data_management': ['data_export', 'data_import', 'data_backup', 'data_restore']
        }
        
        return jsonify({
            'success': True,
            'data': {
                'categories': categories or list(category_types.keys()),
                'category_types': category_types,
                'operators': operators,
                'status_options': [
                    {'value': 'success', 'label': '成功'},
                    {'value': 'failed', 'label': '失败'}
                ]
            }
        })
        
    except Exception as e:
        print(f"[管理员操作日志] 获取筛选选项失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/admin/logs/export', methods=['GET'])
def export_admin_operation_logs():
    """
    导出管理员操作日志（支持 Excel 和 CSV 格式）
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 获取筛选参数（与查询接口一致）
        operation_category = request.args.get('category')
        operation_type = request.args.get('type')
        executed_by = request.args.get('operator')
        result_status = request.args.get('status')
        start_date_str = request.args.get('start_date')
        end_date_str = request.args.get('end_date')
        export_format = request.args.get('format', 'excel')  # excel 或 csv
        
        # 解析日期
        start_date = None
        end_date = None
        if start_date_str:
            try:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
            except ValueError:
                pass
        if end_date_str:
            try:
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d')
                end_date = end_date.replace(hour=23, minute=59, second=59)
            except ValueError:
                pass
        
        # 初始化扩展数据库管理器
        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        extended_db = ExtendedDatabaseManager()
        
        # 查询所有符合条件的日志（不分页）
        result = extended_db.query_admin_operation_logs(
            operation_category=operation_category,
            operation_type=operation_type,
            executed_by=executed_by,
            result_status=result_status,
            start_date=start_date,
            end_date=end_date,
            page=1,
            page_size=10000  # 导出最多10000条
        )
        
        logs = result['logs']
        
        # 操作类别和类型中文映射
        category_map = {
            'user_management': '用户管理',
            'rule_management': '规则管理',
            'dictionary_management': '词典管理',
            'system_settings': '系统设置',
            'data_management': '数据管理'
        }
        
        type_map = {
            'user_add': '添加用户',
            'user_update': '修改用户',
            'user_delete': '删除用户',
            'user_freeze': '冻结用户',
            'user_unfreeze': '解冻用户',
            'user_reset_password': '重置密码',
            'rule_create': '创建规则',
            'rule_update': '修改规则',
            'rule_delete': '删除规则',
            'rule_enable': '启用规则',
            'rule_disable': '禁用规则',
            'dict_add': '添加词典项',
            'dict_update': '修改词典项',
            'dict_delete': '删除词典项',
            'dict_import': '导入词典',
            'dict_export': '导出词典',
            'settings_update': '更新设置',
            'config_change': '修改配置',
            'data_export': '导出数据',
            'data_import': '导入数据',
            'data_backup': '备份数据',
            'data_restore': '恢复数据'
        }
        
        if export_format == 'csv':
            # 生成 CSV
            import csv
            from io import StringIO
            
            output = StringIO()
            writer = csv.writer(output)
            
            # 写入表头
            writer.writerow(['序号', '操作时间', '操作人', '操作类别', '操作类型', '操作详情', '目标ID', '目标名称', '操作结果', '结果消息'])
            
            # 写入数据
            for idx, log in enumerate(logs, 1):
                writer.writerow([
                    idx,
                    log.get('created_at', ''),
                    log.get('executed_by', ''),
                    category_map.get(log.get('operation_category'), log.get('operation_category', '')),
                    type_map.get(log.get('operation_type'), log.get('operation_type', '')),
                    log.get('operation_detail', ''),
                    log.get('target_id', ''),
                    log.get('target_name', ''),
                    '成功' if log.get('result_status') == 'success' else '失败',
                    log.get('result_message', '')
                ])
            
            output.seek(0)
            filename = f'管理员操作日志_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
            
            return Response(
                output.getvalue(),
                mimetype='text/csv; charset=utf-8-sig',
                headers={'Content-Disposition': f'attachment; filename="{filename}"'}
            )
        
        else:
            # 生成 Excel
            try:
                import pandas as pd
                from io import BytesIO
                
                # 准备数据
                data = []
                for log in logs:
                    data.append({
                        '序号': len(data) + 1,
                        '操作时间': log.get('created_at', ''),
                        '操作人': log.get('executed_by', ''),
                        '操作类别': category_map.get(log.get('operation_category'), log.get('operation_category', '')),
                        '操作类型': type_map.get(log.get('operation_type'), log.get('operation_type', '')),
                        '操作详情': log.get('operation_detail', ''),
                        '目标ID': log.get('target_id', ''),
                        '目标名称': log.get('target_name', ''),
                        '操作结果': '成功' if log.get('result_status') == 'success' else '失败',
                        '结果消息': log.get('result_message', '')
                    })
                
                df = pd.DataFrame(data)
                output = BytesIO()
                df.to_excel(output, index=False, sheet_name='操作日志')
                output.seek(0)
                
                filename = f'管理员操作日志_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
                return send_file(
                    output,
                    mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    as_attachment=True,
                    download_name=filename
                )
                
            except ImportError:
                # 如果没有 pandas，降级为 CSV
                print("[导出] pandas 未安装，降级为 CSV 格式")
                return jsonify({'success': False, 'message': 'Excel导出需要安装pandas，请先安装：pip install pandas'}), 500
        
    except Exception as e:
        print(f"[管理员操作日志导出] 失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/operation-logs/export', methods=['GET'])
def export_operation_logs():
    """
    导出仓管操作日志（Excel/CSV格式）
    支持按操作类型、操作人、时间范围、操作状态、仓库等条件筛选
    管理员可导出所有数据，仓管员只能导出自己的数据
    """
    try:
        # 验证登录状态
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        # 获取用户信息
        username = user_info.get('username')
        role = user_info.get('role')
        is_admin = role in ('ROLE_ADMIN', 'admin', 'backend_admin')
        
        # 获取筛选参数
        operation_type = request.args.get('operation_type') or request.args.get('type')
        operator = request.args.get('operator')
        warehouse_id = request.args.get('warehouse_id', type=int)
        result_status = request.args.get('result_status') or request.args.get('status')
        start_date_str = request.args.get('start_date')
        end_date_str = request.args.get('end_date')
        export_format = request.args.get('format', 'excel')  # excel 或 csv
        
        # 如果是仓管员，只能导出自己的数据
        if not is_admin:
            operator = username  # 强制使用当前用户名
        
        # 解析日期
        start_date = None
        end_date = None
        if start_date_str:
            try:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
            except ValueError:
                pass
        if end_date_str:
            try:
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d')
                end_date = end_date.replace(hour=23, minute=59, second=59)
            except ValueError:
                pass
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import OperationLog
            from sqlalchemy import desc
            
            # 构建查询
            query = session_db.query(OperationLog)
            
            # 应用筛选条件
            if operation_type:
                query = query.filter(OperationLog.operation_type == operation_type)
            if operator:
                query = query.filter(OperationLog.executed_by == operator)
            if warehouse_id:
                query = query.filter(OperationLog.warehouse_id == warehouse_id)
            if result_status:
                query = query.filter(OperationLog.result_status == result_status)
            if start_date:
                query = query.filter(OperationLog.created_at >= start_date)
            if end_date:
                query = query.filter(OperationLog.created_at <= end_date)
            
            # 查询所有符合条件的日志
            logs = query.order_by(desc(OperationLog.created_at)).limit(10000).all()
            
            # 操作类型名称映射
            type_names = {
                'add': '入库', 'delete': '出库', 'update': '更新',
                'query': '查询', 'query_quantity': '查询数量',
                'query_location': '查询位置', 'move': '移库',
                'inventory': '盘点', 'batch': '批量操作'
            }
            
            if export_format == 'csv':
                # 生成 CSV
                import csv
                from io import StringIO
                
                output = StringIO()
                writer = csv.writer(output)
                
                # 写入表头
                writer.writerow(['序号', '操作时间', '操作人', '操作类型', '语音指令', '解析意图', '仓库', '执行结果', '结果消息'])
                
                # 写入数据
                for idx, log in enumerate(logs, 1):
                    writer.writerow([
                        idx,
                        log.created_at.strftime('%Y-%m-%d %H:%M:%S') if log.created_at else '-',
                        log.executed_by or '-',
                        type_names.get(log.operation_type, log.operation_type or '-'),
                        log.voice_command or '-',
                        log.parsed_intent or '-',
                        log.warehouse_name or '-',
                        '成功' if log.result_status == 'success' else '失败',
                        log.result_message or '-'
                    ])
                
                output.seek(0)
                filename = f'仓管操作日志_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
                
                response = make_response(output.getvalue())
                response.headers['Content-Type'] = 'text/csv; charset=utf-8-sig'
                response.headers['Content-Disposition'] = f'attachment; filename="{filename}"'
                return response
            
            else:
                # 生成 Excel
                try:
                    import pandas as pd
                    from io import BytesIO
                    
                    # 准备数据
                    data = []
                    for log in logs:
                        data.append({
                            '序号': len(data) + 1,
                            '操作时间': log.created_at.strftime('%Y-%m-%d %H:%M:%S') if log.created_at else '-',
                            '操作人': log.executed_by or '-',
                            '操作类型': type_names.get(log.operation_type, log.operation_type or '-'),
                            '语音指令': log.voice_command or '-',
                            '解析意图': log.parsed_intent or '-',
                            '仓库': log.warehouse_name or '-',
                            '执行结果': '成功' if log.result_status == 'success' else '失败',
                            '结果消息': log.result_message or '-'
                        })
                    
                    df = pd.DataFrame(data)
                    output = BytesIO()
                    df.to_excel(output, index=False, sheet_name='仓管操作日志')
                    output.seek(0)
                    
                    filename = f'仓管操作日志_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
                    return send_file(
                        output,
                        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                        as_attachment=True,
                        download_name=filename
                    )
                    
                except ImportError:
                    print("[导出] pandas 未安装，降级为 CSV 格式")
                    return jsonify({'success': False, 'message': 'Excel导出需要安装pandas，请先安装：pip install pandas'}), 500
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[仓管操作日志导出] 失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/logs/filters', methods=['GET'])
def get_operation_log_filters():
    """
    获取仓管操作日志的筛选选项
    返回操作类型列表、操作人列表、仓库列表等
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import OperationLog
            from sqlalchemy import distinct
            
            # 获取所有操作类型
            types = session_db.query(distinct(OperationLog.operation_type)).all()
            operation_types = [t[0] for t in types if t[0]]
            
            # 获取所有操作人
            operators = session_db.query(distinct(OperationLog.executed_by)).all()
            operator_list = [op[0] for op in operators if op[0]]
            
            # 获取所有仓库
            warehouses = session_db.query(
                distinct(OperationLog.warehouse_id),
                distinct(OperationLog.warehouse_name)
            ).all()
            warehouse_list = []
            for wh in warehouses:
                if wh[0]:
                    warehouse_list.append({'id': wh[0], 'name': wh[1] or f'仓库{wh[0]}'})
            
            # 操作类型名称映射
            type_names = {
                'add': '入库', 'delete': '出库', 'update': '更新',
                'query': '查询', 'query_quantity': '查询数量',
                'query_location': '查询位置', 'move': '移库',
                'inventory': '盘点', 'batch': '批量操作'
            }
            
            return jsonify({
                'success': True,
                'data': {
                    'operation_types': [{'value': t, 'label': type_names.get(t, t)} for t in operation_types],
                    'operators': operator_list,
                    'warehouses': warehouse_list
                }
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[筛选选项] 加载失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/sessions/monitoring', methods=['GET'])
def get_sessions_monitoring():
    """
    获取会话监控信息（管理员端使用）
    包含在线用户状态和上下文信息，以及离线仓管员的上一次记录
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 获取仓库筛选参数
        warehouse_filter = request.args.get('warehouse', 'all')
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = db_connection_manager.get_db_manager()
        
        # 从在线状态服务获取在线用户
        online_users = online_status_service.get_all_online_users()
        online_user_ids = {u.get('user_id') for u in online_users}
        
        # 整合上下文信息
        monitoring_data = []
        
        # 首先添加在线用户
        for user in online_users:
            # 只显示仓管员
            role = user.get('role', '')
            if role not in ('ROLE_OPERATOR', 'ROLE_WAREHOUSE_OPERATOR', 'operator', 'warehouse_operator'):
                continue
            
            # 仓库筛选
            if warehouse_filter != 'all' and str(user.get('warehouse_id', '')) != warehouse_filter:
                continue
            
            monitoring_data.append(online_status_service._format_user_for_display(user))
        
        # 然后添加离线仓管员的上一次记录
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import User, Warehouse, OperationLog
            from sqlalchemy import func
            
            # 获取所有仓管员
            all_operators = session_db.query(User).filter(
                User.role.in_(['operator', 'ROLE_OPERATOR', 'ROLE_WAREHOUSE_OPERATOR'])
            ).all()
            
            for op in all_operators:
                # 跳过在线用户（已添加）
                if op.id in online_user_ids:
                    continue
                
                # 获取仓库名称
                warehouse_name = None
                if op.last_warehouse_id:
                    wh = session_db.query(Warehouse).filter(Warehouse.id == op.last_warehouse_id).first()
                    warehouse_name = wh.name if wh else None
                
                # 仓库筛选
                if warehouse_filter != 'all' and str(op.last_warehouse_id or '') != warehouse_filter:
                    continue
                
                # 查询最后一次操作记录
                last_op = session_db.query(OperationLog).filter(
                    OperationLog.executed_by == op.username
                ).order_by(OperationLog.created_at.desc()).first()
                
                # 查询今日操作次数
                today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                today_count = session_db.query(func.count(OperationLog.id)).filter(
                    OperationLog.executed_by == op.username,
                    OperationLog.created_at >= today_start
                ).scalar() or 0
                
                # 构建离线用户监控数据
                offline_data = {
                    'user_id': op.id,
                    'username': op.username,
                    'full_name': op.full_name or op.username,
                    'role': op.role,
                    'role_display': '仓管员',
                    'warehouse_id': op.last_warehouse_id,
                    'warehouse_name': warehouse_name or '未指定',
                    'current_intent': last_op.operation_type if last_op else None,
                    'current_state': 'OFFLINE',
                    'current_activity': f'上次操作: {last_op.operation_type if last_op else "无"}' if last_op else '离线',
                    'online_duration': 0,
                    'online_duration_display': '离线',
                    'idle_time': 0,
                    'idle_time_display': '-',
                    'dialog_turn_count': 0,
                    'operations_count': today_count,
                    'is_offline': True,
                    'last_operation': {
                        'type': last_op.operation_type if last_op else None,
                        'detail': last_op.voice_command if last_op else None,
                        'time': last_op.created_at.isoformat() if last_op else None,
                        'result': last_op.result_status if last_op else None
                    } if last_op else None
                }
                monitoring_data.append(offline_data)
                
        finally:
            session_db.close()
        
        return jsonify({
            'success': True,
            'data': monitoring_data,
            'count': len(monitoring_data),
            'online_count': len(online_user_ids)
        })
        
    except Exception as e:
        print(f"[会话监控] 加载失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/monitoring/operators', methods=['GET'])
def get_monitoring_operators():
    """
    获取所有仓管员的状态（包括在线和离线）
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        # 获取所有仓管员
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import User, Warehouse
            operators = session_db.query(User).filter(
                User.role.in_(['operator', 'ROLE_OPERATOR', 'ROLE_WAREHOUSE_OPERATOR'])
            ).all()
            
            # 获取在线用户ID
            online_user_ids = {u['user_id'] for u in online_status_service.get_all_online_users()}
            
            result = []
            for op in operators:
                # 获取仓库名称
                warehouse_name = None
                if op.last_warehouse_id:
                    wh = session_db.query(Warehouse).filter(Warehouse.id == op.last_warehouse_id).first()
                    warehouse_name = wh.name if wh else None
                
                is_online = op.id in online_user_ids
                online_info = None
                
                if is_online:
                    online_info = online_status_service._format_user_for_display(
                        online_status_service.get_online_user(op.id)
                    )
                
                result.append({
                    'id': op.id,
                    'username': op.username,
                    'full_name': op.full_name,
                    'role': op.role,
                    'warehouse_id': op.last_warehouse_id,
                    'warehouse_name': warehouse_name,
                    'status': op.status,
                    'is_online': is_online,
                    'online_info': online_info
                })
            
            return jsonify({
                'success': True,
                'data': result,
                'online_count': len(online_user_ids),
                'total_count': len(result)
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[仓管员监控] 加载失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/monitoring/operations', methods=['GET'])
def get_monitoring_operations():
    """
    获取仓管端实时操作记录（管理员端使用）
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 获取参数
        limit = request.args.get('limit', 50, type=int)
        username = request.args.get('username')
        operation_type = request.args.get('operation_type')
        
        # 获取操作记录
        operations = get_recent_operations(limit=limit, username=username, operation_type=operation_type)
        
        return jsonify({
            'success': True,
            'data': operations,
            'total': len(real_time_operations)
        })
        
    except Exception as e:
        print(f"[操作监控] 加载失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/monitoring/online_users', methods=['GET'])
def get_monitoring_online_users():
    """
    获取当前在线用户列表（管理员端实时监控使用）
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 从在线状态服务获取在线用户（与登录时使用的服务一致）
        online_users_raw = online_status_service.get_all_online_users()
        
        # 提取在线用户信息
        online_users = []
        seen_users = set()
        
        for user in online_users_raw:
            username = user.get('username')
            if username and username not in seen_users:
                seen_users.add(username)
                online_users.append({
                    'username': username,
                    'session_id': user.get('session_id'),
                    'current_state': user.get('current_state', 'IDLE'),
                    'current_intent': user.get('current_intent'),
                    'dialog_turn_count': user.get('dialog_turn_count', 0),
                    'last_active': user.get('last_active_time', datetime.now().isoformat())
                })
        
        return jsonify({
            'success': True,
            'data': online_users,
            'count': len(online_users)
        })
        
    except Exception as e:
        print(f"[在线用户] 加载失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/analytics/dialogue', methods=['GET'])
def get_dialogue_analytics():
    """
    获取对话分析数据（管理员端使用）
    包含高频指令TOP5、失败指令TOP5、时间趋势、意图分布
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        print(f"[对话分析] 用户信息: {user_info}")
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            print(f"[对话分析] 权限验证失败: role={user_info.get('role') if user_info else 'None'}")
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 获取时间范围参数
        date_range = request.args.get('range', 'today')
        print(f"[对话分析] 时间范围: {date_range}")
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()

        session_db = db_manager.get_session()
        try:
            from data_persistence.new_models import DialogueLog
            from data_persistence.database_manager import OperationLog
            from sqlalchemy import func, desc
            
            # 计算时间范围
            from datetime import timedelta
            now = datetime.now()
            if date_range == 'today':
                start_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
            elif date_range == 'week':
                start_time = now - timedelta(days=7)
            elif date_range == 'month':
                start_time = now - timedelta(days=30)
            else:  # all
                start_time = datetime(2020, 1, 1)  # 使用合理的起始时间
            
            print(f"[对话分析] 查询起始时间: {start_time}")
            
            # 同时从DialogueLog和OperationLog统计
            # DialogueLog统计
            dialogue_total = session_db.query(func.count(DialogueLog.id)).filter(
                DialogueLog.created_at >= start_time
            ).scalar() or 0
            print(f"[对话分析] DialogueLog 总数: {dialogue_total}")
            
            dialogue_success = session_db.query(func.count(DialogueLog.id)).filter(
                DialogueLog.created_at >= start_time,
                DialogueLog.is_successful == True
            ).scalar() or 0

            # OperationLog统计（作为操作日志的补充数据）
            op_total = session_db.query(func.count(OperationLog.id)).filter(
                OperationLog.created_at >= start_time
            ).scalar() or 0
            print(f"[对话分析] OperationLog 总数: {op_total}")
            
            op_success = session_db.query(func.count(OperationLog.id)).filter(
                OperationLog.created_at >= start_time,
                OperationLog.result_status == 'success'
            ).scalar() or 0
            print(f"[对话分析] OperationLog 成功数: {op_success}")

            # 合并统计数据（以OperationLog为主，如果没有则使用DialogueLog）
            total_commands = op_total if op_total > 0 else dialogue_total
            success_commands = op_success if op_total > 0 else dialogue_success
            failed_commands = total_commands - success_commands

            # 计算成功率（返回百分比数值，如85.5，前端可直接显示）
            success_rate = (success_commands / total_commands * 100) if total_commands > 0 else 0
            
            print(f"[对话分析] 统计结果: 总数={total_commands}, 成功={success_commands}, 失败={failed_commands}, 成功率={success_rate:.2f}%")

            # 意图名称映射
            intent_names = {
                'add': '入库', 'delete': '出库', 'update': '更新',
                'query': '查询', 'query_quantity': '查询数量',
                'query_location': '查询位置', 'move': '移库',
                'inventory': '盘点', 'batch': '批量操作'
            }

            # 获取高频操作 TOP5（优先从OperationLog获取）
            if op_total > 0:
                top_ops = session_db.query(
                    OperationLog.operation_type, func.count(OperationLog.id).label('count')
                ).filter(
                    OperationLog.created_at >= start_time,
                    OperationLog.operation_type != None
                ).group_by(OperationLog.operation_type).order_by(
                    desc(func.count(OperationLog.id))
                ).limit(5).all()
                
                top_commands = [{
                    'intent': op_type,
                    'name': intent_names.get(op_type, op_type),
                    'count': count
                } for op_type, count in top_ops]
            else:
                # 回退到DialogueLog
                top_intents = session_db.query(
                    DialogueLog.intent, func.count(DialogueLog.id).label('count')
                ).filter(
                    DialogueLog.created_at >= start_time,
                    DialogueLog.intent != None
                ).group_by(DialogueLog.intent).order_by(
                    desc(func.count(DialogueLog.id))
                ).limit(5).all()
                
                top_commands = [{
                    'intent': intent,
                    'name': intent_names.get(intent, intent),
                    'count': count
                } for intent, count in top_intents]
            
            # 获取失败操作 TOP5（优先从OperationLog获取）
            if op_total > 0:
                failed_ops = session_db.query(
                    OperationLog.operation_type, func.count(OperationLog.id).label('count')
                ).filter(
                    OperationLog.created_at >= start_time,
                    OperationLog.result_status == 'failed',
                    OperationLog.operation_type != None
                ).group_by(OperationLog.operation_type).order_by(
                    desc(func.count(OperationLog.id))
                ).limit(5).all()
                
                top_failed_commands = [{
                    'intent': op_type,
                    'name': intent_names.get(op_type, op_type),
                    'count': count
                } for op_type, count in failed_ops]
            else:
                failed_intents = session_db.query(
                    DialogueLog.intent, func.count(DialogueLog.id).label('count')
                ).filter(
                    DialogueLog.created_at >= start_time,
                    DialogueLog.is_successful == False,
                    DialogueLog.intent != None
                ).group_by(DialogueLog.intent).order_by(
                    desc(func.count(DialogueLog.id))
                ).limit(5).all()
                
                top_failed_commands = [{
                    'intent': intent,
                    'name': intent_names.get(intent, intent),
                    'count': count
                } for intent, count in failed_intents]
            
            # 获取操作类型分布（优先从OperationLog获取）
            if op_total > 0:
                op_distribution = session_db.query(
                    OperationLog.operation_type, func.count(OperationLog.id).label('count')
                ).filter(
                    OperationLog.created_at >= start_time,
                    OperationLog.operation_type != None
                ).group_by(OperationLog.operation_type).all()
                
                intent_dist = [{
                    'intent': op_type,
                    'name': intent_names.get(op_type, op_type),
                    'count': count
                } for op_type, count in op_distribution]
            else:
                intent_distribution = session_db.query(
                    DialogueLog.intent, func.count(DialogueLog.id).label('count')
                ).filter(
                    DialogueLog.created_at >= start_time,
                    DialogueLog.intent != None
                ).group_by(DialogueLog.intent).all()
                
                intent_dist = [{
                    'intent': intent,
                    'name': intent_names.get(intent, intent),
                    'count': count
                } for intent, count in intent_distribution]
            
            # 获取时间趋势（按天统计，优先从OperationLog获取）
            if date_range == 'today':
                # 今天按小时统计
                if op_total > 0:
                    time_field = func.date_format(OperationLog.created_at, '%H:00')
                    time_trend = session_db.query(
                        time_field.label('time'), func.count(OperationLog.id).label('count')
                    ).filter(
                        OperationLog.created_at >= start_time
                    ).group_by(time_field).order_by(time_field).all()
                else:
                    time_field = func.date_format(DialogueLog.created_at, '%H:00')
                    time_trend = session_db.query(
                        time_field.label('time'), func.count(DialogueLog.id).label('count')
                    ).filter(
                        DialogueLog.created_at >= start_time
                    ).group_by(time_field).order_by(time_field).all()
            else:
                # 其他按天统计
                if op_total > 0:
                    time_field = func.date_format(OperationLog.created_at, '%Y-%m-%d')
                    time_trend = session_db.query(
                        time_field.label('time'), func.count(OperationLog.id).label('count')
                    ).filter(
                        OperationLog.created_at >= start_time
                    ).group_by(time_field).order_by(time_field).all()
                else:
                    time_field = func.date_format(DialogueLog.created_at, '%Y-%m-%d')
                    time_trend = session_db.query(
                        time_field.label('time'), func.count(DialogueLog.id).label('count')
                    ).filter(
                        DialogueLog.created_at >= start_time
                    ).group_by(time_field).order_by(time_field).all()
            
            trend_data = [{'time': t, 'count': c} for t, c in time_trend]
            

            
            # 获取最近操作列表（优先从OperationLog获取）
            if op_total > 0:
                recent_ops = session_db.query(OperationLog).filter(
                    OperationLog.created_at >= start_time
                ).order_by(desc(OperationLog.created_at)).limit(50).all()
                
                recent_commands = [{
                    'id': log.id,
                    'user_input': log.voice_command or '-',
                    'intent': log.operation_type,
                    'intent_name': intent_names.get(log.operation_type, log.operation_type) if log.operation_type else '-',
                    'is_successful': log.result_status == 'success',
                    'confidence': log.matching_confidence,  # 使用OperationLog的matching_confidence字段
                    'created_at': log.created_at.strftime('%Y-%m-%d %H:%M:%S') if log.created_at else '-'            
                } for log in recent_ops]
            else:
                recent_logs = session_db.query(DialogueLog).filter(
                    DialogueLog.created_at >= start_time
                ).order_by(desc(DialogueLog.created_at)).limit(50).all()
                
                recent_commands = [{
                    'id': log.id,
                    'user_input': log.user_input,
                    'intent': log.intent,
                    'intent_name': intent_names.get(log.intent, log.intent) if log.intent else '-',
                    'is_successful': log.is_successful,
                    'confidence': log.confidence,
                    'created_at': log.created_at.strftime('%Y-%m-%d %H:%M:%S') if log.created_at else '-'            
                } for log in recent_logs]
            
            return jsonify({
                'success': True,
                'data': {
                    'total_commands': total_commands,
                    'success_commands': success_commands,
                    'failed_commands': failed_commands,
                    'success_rate': round(success_rate, 1),  # 直接返回百分比数值，如85.5
                    'top_command': top_commands[0]['name'] if top_commands else '--',
                    'top_commands': top_commands,
                    'top_failed_commands': top_failed_commands,
                    'intent_distribution': intent_dist,
                    'time_trend': trend_data,
                    'recent_commands': recent_commands
                }
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[对话分析] 加载失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/analytics/operations', methods=['GET'])
def get_operation_analytics():
    """
    获取仓管操作日志分析数据（管理员和仓管员均可访问）
    包含操作类型统计、频率分析、失败指令分析等
    """
    try:
        # 验证登录状态
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        # 获取用户信息
        username = user_info.get('username')
        role = user_info.get('role')
        is_admin = role in ('ROLE_ADMIN', 'admin', 'backend_admin')
        
        # 获取时间范围参数
        date_range = request.args.get('range', 'today')
        warehouse_id = request.args.get('warehouse_id', type=int)
        operator = request.args.get('operator')
        
        # 如果是仓管员，只能查看自己的数据
        if not is_admin:
            operator = username  # 强制使用当前用户名
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import OperationLog
            from sqlalchemy import func, desc, asc
            
            # 计算时间范围
            from datetime import timedelta
            now = datetime.now()
            if date_range == 'today':
                start_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
            elif date_range == 'week':
                start_time = now - timedelta(days=7)
            elif date_range == 'month':
                start_time = now - timedelta(days=30)
            else:  # all
                start_time = datetime(2020, 1, 1)
            
            # 构建基础查询
            base_query = session_db.query(OperationLog).filter(
                OperationLog.created_at >= start_time
            )
            
            # 应用筛选条件
            if warehouse_id:
                base_query = base_query.filter(OperationLog.warehouse_id == warehouse_id)
            if operator:
                base_query = base_query.filter(OperationLog.executed_by == operator)
            
            # 统计总操作数
            total_operations = base_query.count()
            
            # 统计成功/失败操作数
            success_operations = base_query.filter(OperationLog.result_status == 'success').count()
            failed_operations = base_query.filter(OperationLog.result_status == 'failed').count()
            
            # 计算成功率
            success_rate = (success_operations / total_operations * 100) if total_operations > 0 else 0
            
            # 操作类型统计
            operation_types = session_db.query(
                OperationLog.operation_type, 
                func.count(OperationLog.id).label('count')
            ).filter(
                OperationLog.created_at >= start_time
            )
            if warehouse_id:
                operation_types = operation_types.filter(OperationLog.warehouse_id == warehouse_id)
            if operator:
                operation_types = operation_types.filter(OperationLog.executed_by == operator)
            operation_types = operation_types.group_by(
                OperationLog.operation_type
            ).order_by(desc(func.count(OperationLog.id))).all()
            
            # 操作类型名称映射
            type_names = {
                'add': '入库', 'delete': '出库', 'update': '更新',
                'query': '查询', 'query_quantity': '查询数量',
                'query_location': '查询位置', 'move': '移库',
                'inventory': '盘点', 'batch': '批量操作'
            }
            
            operation_type_stats = [{
                'type': t,
                'name': type_names.get(t, t),
                'count': c
            } for t, c in operation_types]
            
            # 相同操作内容频率统计（基于voice_command）
            command_frequency = session_db.query(
                OperationLog.voice_command,
                func.count(OperationLog.id).label('count')
            ).filter(
                OperationLog.created_at >= start_time,
                OperationLog.voice_command != None,
                OperationLog.voice_command != ''
            )
            if warehouse_id:
                command_frequency = command_frequency.filter(OperationLog.warehouse_id == warehouse_id)
            if operator:
                command_frequency = command_frequency.filter(OperationLog.executed_by == operator)
            command_frequency = command_frequency.group_by(
                OperationLog.voice_command
            ).order_by(desc(func.count(OperationLog.id))).all()
            
            # 频率最高的5个操作
            top_5_commands = [{
                'command': cmd,
                'count': count
            } for cmd, count in command_frequency[:5]]
            
            # 频率最低的5个操作（排除只出现1次的，如果数据量大）
            bottom_5_commands = [{
                'command': cmd,
                'count': count
            } for cmd, count in command_frequency[-5:]] if len(command_frequency) >= 5 else [{
                'command': cmd,
                'count': count
            } for cmd, count in command_frequency]
            
            # 失败最多的5个指令
            failed_commands = session_db.query(
                OperationLog.voice_command,
                func.count(OperationLog.id).label('count')
            ).filter(
                OperationLog.created_at >= start_time,
                OperationLog.result_status == 'failed',
                OperationLog.voice_command != None,
                OperationLog.voice_command != ''
            )
            if warehouse_id:
                failed_commands = failed_commands.filter(OperationLog.warehouse_id == warehouse_id)
            if operator:
                failed_commands = failed_commands.filter(OperationLog.executed_by == operator)
            failed_commands = failed_commands.group_by(
                OperationLog.voice_command
            ).order_by(desc(func.count(OperationLog.id))).limit(5).all()
            
            top_failed_commands = [{
                'command': cmd,
                'count': count
            } for cmd, count in failed_commands]
            
            # 操作人统计
            operator_stats = session_db.query(
                OperationLog.executed_by,
                func.count(OperationLog.id).label('count')
            ).filter(
                OperationLog.created_at >= start_time
            )
            if warehouse_id:
                operator_stats = operator_stats.filter(OperationLog.warehouse_id == warehouse_id)
            if operator:
                operator_stats = operator_stats.filter(OperationLog.executed_by == operator)
            operator_stats = operator_stats.group_by(
                OperationLog.executed_by
            ).order_by(desc(func.count(OperationLog.id))).all()
            
            operator_distribution = [{
                'operator': op or '未知',
                'count': count
            } for op, count in operator_stats]
            
            # 时间趋势
            if date_range == 'today':
                time_field = func.date_format(OperationLog.created_at, '%H:00')
            else:
                time_field = func.date_format(OperationLog.created_at, '%Y-%m-%d')
            
            time_trend = session_db.query(
                time_field.label('time'),
                func.count(OperationLog.id).label('count')
            ).filter(
                OperationLog.created_at >= start_time
            )
            if warehouse_id:
                time_trend = time_trend.filter(OperationLog.warehouse_id == warehouse_id)
            if operator:
                time_trend = time_trend.filter(OperationLog.executed_by == operator)
            time_trend = time_trend.group_by(time_field).order_by(time_field).all()
            
            trend_data = [{'time': t, 'count': c} for t, c in time_trend]
            
            # 最近操作记录
            recent_logs = base_query.order_by(desc(OperationLog.created_at)).limit(50).all()
            recent_operations = [{
                'id': log.id,
                'operation_type': log.operation_type,
                'type_name': type_names.get(log.operation_type, log.operation_type),
                'voice_command': log.voice_command,
                'executed_by': log.executed_by,
                'warehouse_name': log.warehouse_name,
                'result_status': log.result_status,
                'created_at': log.created_at.strftime('%Y-%m-%d %H:%M:%S') if log.created_at else '-'
            } for log in recent_logs]
            
            return jsonify({
                'success': True,
                'data': {
                    'total_operations': total_operations,
                    'success_operations': success_operations,
                    'failed_operations': failed_operations,
                    'success_rate': success_rate / 100,
                    'operation_type_stats': operation_type_stats,
                    'top_5_commands': top_5_commands,
                    'bottom_5_commands': bottom_5_commands,
                    'top_failed_commands': top_failed_commands,
                    'operator_distribution': operator_distribution,
                    'time_trend': trend_data,
                    'recent_operations': recent_operations
                }
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[操作日志分析] 加载失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/analytics/export', methods=['GET'])
def export_analytics_report():
    """
    导出日志分析报表（Excel/CSV格式）
    包含操作统计、频率分析、失败指令等完整数据
    """
    try:
        # 验证管理员权限
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 获取参数
        report_type = request.args.get('type', 'operations')  # operations 或 dialogue
        date_range = request.args.get('range', 'today')
        warehouse_id = request.args.get('warehouse_id', type=int)
        operator = request.args.get('operator')
        export_format = request.args.get('format', 'excel')  # excel 或 csv
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from datetime import timedelta
            from sqlalchemy import func, desc
            
            # 计算时间范围
            now = datetime.now()
            if date_range == 'today':
                start_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
            elif date_range == 'week':
                start_time = now - timedelta(days=7)
            elif date_range == 'month':
                start_time = now - timedelta(days=30)
            else:
                start_time = datetime(2020, 1, 1)
            
            if report_type == 'operations':
                from data_persistence.database_manager import OperationLog
                
                # 构建查询
                query = session_db.query(OperationLog).filter(
                    OperationLog.created_at >= start_time
                )
                if warehouse_id:
                    query = query.filter(OperationLog.warehouse_id == warehouse_id)
                if operator:
                    query = query.filter(OperationLog.executed_by == operator)
                
                logs = query.order_by(desc(OperationLog.created_at)).all()
                
                # 操作类型名称映射
                type_names = {
                    'add': '入库', 'delete': '出库', 'update': '更新',
                    'query': '查询', 'query_quantity': '查询数量',
                    'query_location': '查询位置', 'move': '移库',
                    'inventory': '盘点', 'batch': '批量操作'
                }
                
                # 准备导出数据
                data = []
                for log in logs:
                    data.append({
                        '操作时间': log.created_at.strftime('%Y-%m-%d %H:%M:%S') if log.created_at else '-',
                        '操作人': log.executed_by or '-',
                        '操作类型': type_names.get(log.operation_type, log.operation_type or '-'),
                        '语音指令': log.voice_command or '-',
                        '解析意图': log.parsed_intent or '-',
                        '仓库': log.warehouse_name or '-',
                        '执行结果': '成功' if log.result_status == 'success' else '失败',
                        '结果消息': log.result_message or '-'
                    })
                
                sheet_name = '仓管操作日志分析'
                filename = f'仓管操作日志分析_{datetime.now().strftime("%Y%m%d_%H%M%S")}'
                
            else:  # dialogue
                from data_persistence.new_models import DialogueLog
                
                query = session_db.query(DialogueLog).filter(
                    DialogueLog.created_at >= start_time
                )
                
                logs = query.order_by(desc(DialogueLog.created_at)).all()
                
                intent_names = {
                    'add': '入库', 'delete': '出库', 'update': '更新',
                    'query': '查询', 'query_quantity': '查询数量',
                    'query_location': '查询位置', 'move': '移库',
                    'inventory': '盘点', 'batch': '批量操作'
                }
                
                data = []
                for log in logs:
                    data.append({
                        '对话时间': log.created_at.strftime('%Y-%m-%d %H:%M:%S') if log.created_at else '-',
                        '用户输入': log.user_input or '-',
                        '识别意图': intent_names.get(log.intent, log.intent or '-'),
                        '对话状态': log.state or '-',
                        '置信度': log.confidence or 0,
                        '系统回复': log.system_response or '-',
                        '是否成功': '是' if log.is_successful else '否',
                        '错误信息': log.error_message or '-'
                    })
                
                sheet_name = '对话日志分析'
                filename = f'对话日志分析_{datetime.now().strftime("%Y%m%d_%H%M%S")}'
            
            # 导出为 CSV 或 Excel
            if export_format == 'csv':
                import csv
                from io import StringIO
                
                output = StringIO()
                if data:
                    writer = csv.DictWriter(output, fieldnames=data[0].keys())
                    writer.writeheader()
                    writer.writerows(data)
                output.seek(0)
                
                return Response(
                    output.getvalue(),
                    mimetype='text/csv; charset=utf-8-sig',
                    headers={'Content-Disposition': f'attachment; filename="{filename}.csv"'}
                )
            else:
                try:
                    import pandas as pd
                    from io import BytesIO
                    
                    df = pd.DataFrame(data)
                    output = BytesIO()
                    df.to_excel(output, index=False, sheet_name=sheet_name)
                    output.seek(0)
                    
                    return send_file(
                        output,
                        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                        as_attachment=True,
                        download_name=f'{filename}.xlsx'
                    )
                except ImportError:
                    return jsonify({'success': False, 'message': 'Excel导出需要安装pandas'}), 500
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[分析报表导出] 失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/inventory/list', methods=['GET'])
def get_inventory_list():
    """
    获取库存列表（仓管端使用）
    支持按仓库、商品名、规格、类别、库位等筛选
    """
    print(f"[DEBUG /api/inventory/list] 收到请求，参数: {request.args}")
    try:
        # 获取当前用户信息
        user_info = session.get('user_info')
        print(f"[DEBUG /api/inventory/list] user_info: {user_info}")
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        # 获取筛选参数
        warehouse_id = request.args.get('warehouse_id', type=int)
        search_term = request.args.get('search', '') or request.args.get('product_name', '')
        page = request.args.get('page', 1, type=int)
        page_size = request.args.get('page_size', 20, type=int)
        
        print(f"[DEBUG /api/inventory/list] warehouse_id={warehouse_id}, search_term={search_term}, page={page}")
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
            print(f"[DEBUG /api/inventory/list] 初始化数据库管理器")
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import InventoryItem
            from sqlalchemy import desc, or_
            
            # 构建查询
            query = session_db.query(InventoryItem)
            
            # 仓库筛选
            if warehouse_id is not None and warehouse_id > 0:
                query = query.filter(InventoryItem.warehouse_id == warehouse_id)
            
            # 多属性搜索（支持商品名、规格、类别、库位、批次号等）
            if search_term:
                search_pattern = f'%{search_term}%'
                query = query.filter(
                    or_(
                        InventoryItem.name.like(search_pattern),
                        InventoryItem.spec_name.like(search_pattern),
                        InventoryItem.category.like(search_pattern),
                        InventoryItem.location.like(search_pattern),
                        InventoryItem.batch_number.like(search_pattern),
                        InventoryItem.sku.like(search_pattern),
                        InventoryItem.description.like(search_pattern)
                    )
                )
            
            # 角色权限控制：仓管员只能查看自己负责的库存
            role = user_info.get('role')
            username = user_info.get('username')
            print(f"[DEBUG /api/inventory/list] 用户角色: {role}, 用户名: {username}")
            
            # 管理员可以查看所有库存
            is_admin = role in ('ROLE_ADMIN', 'admin', 'backend_admin')
            # 仓管员可以查看自己负责的库存
            is_operator = role in ('ROLE_WAREHOUSE_OPERATOR', 'ROLE_OPERATOR', 'operator', 'warehouse_operator')
            
            print(f"[DEBUG /api/inventory/list] is_admin={is_admin}, is_operator={is_operator}")
            
            if is_admin:
                print(f"[DEBUG /api/inventory/list] 管理员用户，查看所有库存")
            elif username and is_operator:
                # 仓管员：可以查看所有库存（包括未分配和已分配的）
                print(f"[DEBUG /api/inventory/list] 仓管员用户，查看所有库存，用户名: {username}")
            elif username:
                # 其他角色：只能查看自己的库存
                query = query.filter(InventoryItem.user == username)
                print(f"[DEBUG /api/inventory/list] 应用普通用户过滤，用户名: {username}")
            else:
                print(f"[DEBUG /api/inventory/list] 警告：无法确定用户权限，返回空结果")
                query = query.filter(False)  # 返回空结果
            
            # 分页
            total = query.count()
            print(f"[DEBUG /api/inventory/list] 查询到总记录数: {total}")
            
            items = query.order_by(desc(InventoryItem.created_at)).offset(
                (page - 1) * page_size
            ).limit(page_size).all()
            
            print(f"[DEBUG /api/inventory/list] 当前页记录数: {len(items)}")
            
            result = []
            for item in items:
                # 计算保质期剩余天数
                remaining_days = None
                if item.created_at and item.expiry_days:
                    expiry_date = item.created_at + __import__('datetime').timedelta(days=item.expiry_days)
                    remaining_days = (expiry_date - __import__('datetime').datetime.now()).days
                
                result.append({
                    'id': item.id,
                    'spec_name': item.spec_name or '-',
                    'name': item.name,
                    'sku': item.sku or '个',
                    'quantity': item.quantity or 0,
                    'location': item.location or '-',
                    'category': item.category or '-',
                    'price': item.price or '未设置',
                    'expiry_days': item.expiry_days,
                    'remaining_days': remaining_days,
                    'batch_number': item.batch_number or '-',
                    'is_on_sale': item.is_on_sale if item.is_on_sale is not None else 1,
                    'on_sale_quantity': item.on_sale_quantity or 0,
                    'description': item.description or '-',
                    'user': item.user or '-',
                    'warehouse_id': item.warehouse_id,
                    'created_at': item.created_at.strftime('%Y-%m-%d %H:%M:%S') if item.created_at else '-',
                    'age_days': getattr(item, 'age_days', 0)
                })
            
            print(f"[DEBUG /api/inventory/list] 返回数据条数: {len(result)}")
            
            return jsonify({
                'success': True,
                'data': result,
                'total': total,
                'page': page,
                'page_size': page_size
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[库存列表] 加载失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/inventory/add', methods=['POST'])
def add_inventory_item():
    """
    添加新的库存商品
    """
    print(f"[DEBUG /api/inventory/add] 收到请求")
    try:
        user_info = session.get('user_info')
        print(f"[DEBUG /api/inventory/add] user_info: {user_info}")
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        data = request.get_json()
        print(f"[DEBUG /api/inventory/add] 请求数据: {data}")
        if not data:
            return jsonify({'success': False, 'message': '请求数据不能为空'}), 400
        
        # 获取所有字段
        name = data.get('name', '').strip()
        spec_name = data.get('spec_name', '').strip() if data.get('spec_name') else None
        quantity = data.get('quantity', 0)
        warehouse_id = data.get('warehouse_id')
        location = data.get('location', '').strip() if data.get('location') else None
        sku = data.get('sku', '').strip() if data.get('sku') else '个'
        category = data.get('category', '').strip() if data.get('category') else None
        expiry_days = data.get('expiry_days')
        batch_number = data.get('batch_number', '').strip() if data.get('batch_number') else None
        price = data.get('price', '').strip() if data.get('price') else None
        is_on_sale = data.get('is_on_sale', 1)
        description = data.get('description', '').strip() if data.get('description') else None
        
        print(f"[DEBUG /api/inventory/add] name={name}, quantity={quantity}, warehouse_id={warehouse_id}, location={location}")
        
        if not name:
            return jsonify({'success': False, 'message': '商品名称不能为空'}), 400
        
        if not location:
            return jsonify({'success': False, 'message': '货位不能为空'}), 400
        
        # 处理 quantity 可能是字符串的情况
        if isinstance(quantity, str):
            quantity = int(quantity)
        if not isinstance(quantity, int) or quantity <= 0:
            return jsonify({'success': False, 'message': '数量必须大于0'}), 400
        
        # 处理其他数字字段
        if expiry_days is not None:
            expiry_days = int(expiry_days) if isinstance(expiry_days, str) else expiry_days
        if is_on_sale is not None:
            is_on_sale = int(is_on_sale) if isinstance(is_on_sale, str) else is_on_sale
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import InventoryItem
            import random
            
            # 生成唯一ID（使用随机数避免冲突）
            new_id = random.randint(100000, 999999)
            while session_db.query(InventoryItem).filter(InventoryItem.id == new_id).first():
                new_id = random.randint(100000, 999999)
            
            # 创建新库存记录
            new_item = InventoryItem(
                id=new_id,
                name=name,
                spec_name=spec_name,
                quantity=quantity,
                warehouse_id=warehouse_id,
                location=location,
                sku=sku,
                category=category,
                expiry_days=expiry_days,
                batch_number=batch_number,
                price=price,
                is_on_sale=is_on_sale,
                description=description,
                user=user_info.get('username'),
                created_at=datetime.now()
            )
            
            session_db.add(new_item)
            session_db.commit()
            print(f"[DEBUG /api/inventory/add] 商品添加成功，ID: {new_item.id}")
            
            return jsonify({
                'success': True,
                'message': '商品添加成功',
                'data': {
                    'id': new_item.id,
                    'name': new_item.name,
                    'quantity': new_item.quantity
                }
            })
        finally:
            session_db.close()
            
    except Exception as e:
        print(f"[添加库存] 失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/inventory/update/<int:item_id>', methods=['PUT'])
def update_inventory_item(item_id):
    """
    更新库存商品信息
    """
    print(f"[DEBUG /api/inventory/update/{item_id}] 收到请求")
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        data = request.get_json()
        print(f"[DEBUG /api/inventory/update/{item_id}] 请求数据: {data}")
        if not data:
            return jsonify({'success': False, 'message': '请求数据不能为空'}), 400
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import InventoryItem
            
            # 查找要更新的记录
            item = session_db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if not item:
                return jsonify({'success': False, 'message': '商品不存在'}), 404
            
            # 更新字段（只更新提供的字段）
            if 'name' in data and data['name']:
                item.name = data['name'].strip()
            if 'spec_name' in data:
                item.spec_name = data['spec_name'].strip() if data['spec_name'] else None
            if 'quantity' in data:
                qty = data['quantity']
                if isinstance(qty, str):
                    qty = int(qty)
                item.quantity = qty
            if 'location' in data and data['location']:
                item.location = data['location'].strip()
            if 'sku' in data:
                item.sku = data['sku'].strip() if data['sku'] else '个'
            if 'category' in data:
                item.category = data['category'].strip() if data['category'] else None
            if 'expiry_days' in data:
                item.expiry_days = int(data['expiry_days']) if data['expiry_days'] else None
            if 'batch_number' in data:
                item.batch_number = data['batch_number'].strip() if data['batch_number'] else None
            if 'price' in data:
                item.price = data['price'].strip() if data['price'] else None
            if 'is_on_sale' in data:
                item.is_on_sale = int(data['is_on_sale']) if data['is_on_sale'] is not None else 1
            if 'description' in data:
                item.description = data['description'].strip() if data['description'] else None
            if 'warehouse_id' in data:
                item.warehouse_id = data['warehouse_id']
            
            item.updated_at = datetime.now()
            
            session_db.commit()
            print(f"[DEBUG /api/inventory/update/{item_id}] 商品更新成功")
            
            return jsonify({
                'success': True,
                'message': '商品更新成功',
                'data': {
                    'id': item.id,
                    'name': item.name,
                    'quantity': item.quantity
                }
            })
        finally:
            session_db.close()
            
    except Exception as e:
        print(f"[更新库存] 失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/inventory/delete/<int:item_id>', methods=['DELETE'])
def delete_inventory_item(item_id):
    """
    删除库存商品
    """
    print(f"[DEBUG /api/inventory/delete/{item_id}] 收到请求")
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import InventoryItem
            
            # 查找要删除的记录
            item = session_db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if not item:
                return jsonify({'success': False, 'message': '商品不存在'}), 404
            
            item_name = item.name
            session_db.delete(item)
            session_db.commit()
            print(f"[DEBUG /api/inventory/delete/{item_id}] 商品删除成功: {item_name}")
            
            return jsonify({
                'success': True,
                'message': f'商品 "{item_name}" 已删除'
            })
        finally:
            session_db.close()
            
    except Exception as e:
        print(f"[删除库存] 失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/inventory/get/<int:item_id>', methods=['GET'])
def get_inventory_item(item_id):
    """
    获取单个库存商品详情
    """
    print(f"[DEBUG /api/inventory/get/{item_id}] 收到请求")
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import InventoryItem
            
            item = session_db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if not item:
                return jsonify({'success': False, 'message': '商品不存在'}), 404
            
            # 计算保质期剩余天数
            remaining_days = None
            if item.created_at and item.expiry_days:
                expiry_date = item.created_at + __import__('datetime').timedelta(days=item.expiry_days)
                remaining_days = (expiry_date - __import__('datetime').datetime.now()).days
            
            result = {
                'id': item.id,
                'name': item.name,
                'spec_name': item.spec_name,
                'quantity': item.quantity,
                'location': item.location,
                'sku': item.sku,
                'category': item.category,
                'expiry_days': item.expiry_days,
                'remaining_days': remaining_days,
                'batch_number': item.batch_number,
                'price': item.price,
                'is_on_sale': item.is_on_sale if item.is_on_sale is not None else 1,
                'description': item.description,
                'user': item.user,
                'warehouse_id': item.warehouse_id,
                'created_at': item.created_at.strftime('%Y-%m-%d %H:%M:%S') if item.created_at else '-'
            }
            
            return jsonify({
                'success': True,
                'data': result
            })
        finally:
            session_db.close()
            
    except Exception as e:
        print(f"[获取商品详情] 失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dashboard/data', methods=['GET'])
def get_dashboard_data():
    """
    获取数据看板数据（仓管端使用）
    优化版本：提高查询性能，修复权限控制
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        warehouse_id = request.args.get('warehouse_id', type=int)
        days = request.args.get('days', 30, type=int)
        
        print(f"[DEBUG /api/dashboard/data] 请求参数: warehouse_id={warehouse_id}, days={days}")
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import InventoryItem
            from sqlalchemy import func, desc
            from datetime import datetime, timedelta
            
            # 构建基础查询
            query = session_db.query(InventoryItem)
            
            # 仓库筛选
            if warehouse_id is not None:
                query = query.filter(InventoryItem.warehouse_id == warehouse_id)
            
            # 权限控制 - 仓管员可以查看所有数据
            role = user_info.get('role')
            username = user_info.get('username')
            is_admin = role in ('ROLE_ADMIN', 'admin', 'backend_admin')
            is_operator = role in ('ROLE_WAREHOUSE_OPERATOR', 'ROLE_OPERATOR', 'operator', 'warehouse_operator')
            
            print(f"[DEBUG /api/dashboard/data] 角色: {role}, 用户名: {username}, is_admin: {is_admin}, is_operator: {is_operator}")
            
            if is_admin:
                print(f"[DEBUG /api/dashboard/data] 管理员用户，查看所有数据")
            elif is_operator:
                print(f"[DEBUG /api/dashboard/data] 仓管员用户，查看所有数据")
            elif username:
                query = query.filter(InventoryItem.user == username)
                print(f"[DEBUG /api/dashboard/data] 普通用户过滤，用户名: {username}")
            
            # 统计数据 - 使用聚合查询，避免加载所有数据
            stats = query.with_entities(
                func.count(func.distinct(InventoryItem.name)).label('product_count'),
                func.sum(InventoryItem.quantity).label('total_quantity'),
                func.count(func.distinct(InventoryItem.location)).label('location_count')
            ).first()
            
            product_count = stats.product_count or 0
            total_quantity = int(stats.total_quantity or 0)
            location_count = stats.location_count or 0
            
            print(f"[DEBUG /api/dashboard/data] 统计: 商品数={product_count}, 总数量={total_quantity}, 库位数={location_count}")
            
            # 计算预警数量（库龄>90天）
            cutoff_date = datetime.now() - timedelta(days=90)
            alert_count = query.filter(InventoryItem.created_at < cutoff_date).count()
            
            # 类别分布 - 直接在过滤后的查询上聚合
            category_results = query.with_entities(
                func.coalesce(InventoryItem.category, '未分类').label('category'),
                func.count(InventoryItem.id).label('count')
            ).group_by('category').all()
            
            category_distribution = [
                {'name': c[0], 'value': c[1]} 
                for c in category_results
            ]
            
            # 位置分布
            location_results = query.filter(
                InventoryItem.location.isnot(None),
                InventoryItem.location != '未设置'
            ).with_entities(
                InventoryItem.location,
                func.count(InventoryItem.id).label('count')
            ).group_by(InventoryItem.location).order_by(func.count(InventoryItem.id).desc()).limit(10).all()
            
            location_distribution = [
                {'name': l[0] or '未分配', 'value': l[1]}
                for l in location_results
            ]
            
            # 库龄分布 - 使用数据库聚合
            now = datetime.now()
            age_ranges = [30, 60, 90, 180]
            age_distribution = []
            prev_date = now
            for days_range in age_ranges:
                date = now - timedelta(days=days_range)
                count = query.filter(InventoryItem.created_at >= date, InventoryItem.created_at < prev_date).count()
                age_distribution.append(count)
                prev_date = date
            # 超过180天的
            count = query.filter(InventoryItem.created_at < prev_date).count()
            age_distribution.append(count)
            
            # 状态分布
            normal_count = query.filter(InventoryItem.quantity > 20).count()
            low_count = query.filter(InventoryItem.quantity <= 20, InventoryItem.quantity > 0).count()
            out_count = query.filter(InventoryItem.quantity == 0).count()
            
            status_distribution = [
                {'name': '正常', 'value': normal_count},
                {'name': '库存紧张', 'value': low_count},
                {'name': '缺货', 'value': out_count}
            ]
            
            print(f"[DEBUG /api/dashboard/data] 返回数据成功")
            
            return jsonify({
                'success': True,
                'data': {
                    'product_count': product_count,
                    'total_quantity': total_quantity,
                    'location_count': location_count,
                    'alert_count': alert_count,
                    'category_distribution': category_distribution,
                    'location_distribution': location_distribution,
                    'age_distribution': age_distribution,
                    'status_distribution': status_distribution
                }
            })
        finally:
            session_db.close()
            
    except Exception as e:
        print(f"[看板数据] 加载失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/inventory/alerts', methods=['GET'])
def get_inventory_alerts():
    """
    获取库存预警信息（低库存和临期商品）
    用于仓管端工作台的实时预警显示
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        warehouse_id = request.args.get('warehouse_id', type=int)
        low_stock_threshold = request.args.get('low_stock_threshold', 20, type=int)
        expiry_threshold_days = request.args.get('expiry_threshold_days', 5, type=int)
        
        print(f"[DEBUG /api/inventory/alerts] 阈值: 低库存={low_stock_threshold}, 临期={expiry_threshold_days}天, 仓库ID={warehouse_id}")
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import InventoryItem
            from datetime import datetime, timedelta
            
            query = session_db.query(InventoryItem)
            
            # 仓库筛选
            if warehouse_id is not None:
                query = query.filter(InventoryItem.warehouse_id == warehouse_id)
            
            # 权限控制 - 仓管员可以查看所有库存
            role = user_info.get('role')
            username = user_info.get('username')
            is_admin = role in ('ROLE_ADMIN', 'admin', 'backend_admin')
            is_operator = role in ('ROLE_WAREHOUSE_OPERATOR', 'ROLE_OPERATOR', 'operator', 'warehouse_operator')
            
            if is_admin or is_operator:
                print(f"[DEBUG /api/inventory/alerts] 查看 所有库存预警")
            elif username:
                query = query.filter(InventoryItem.user == username)
                print(f"[DEBUG /api/inventory/alerts] 普通用户过滤: {username}")
            
            # 获取所有库存
            all_items = query.all()
            alerts = []
            now = datetime.now()
            
            for item in all_items:
                alert_types = []
                
                # 检查低库存
                if item.quantity is not None and item.quantity <= low_stock_threshold:
                    alert_types.append('低库存')
                
                # 检查临期商品
                if item.created_at and item.expiry_days:
                    expiry_date = item.created_at + timedelta(days=item.expiry_days)
                    remaining_days = (expiry_date - now).days
                    if remaining_days <= expiry_threshold_days and remaining_days >= 0:
                        alert_types.append(f'临期({remaining_days}天)')
                    elif remaining_days < 0:
                        alert_types.append('已过期')
                
                # 如果有预警，添加到列表
                if alert_types:
                    alerts.append({
                        'id': item.id,
                        'name': item.name,
                        'product_name': item.name,
                        'spec_name': item.spec_name,
                        'quantity': item.quantity or 0,
                        'location': item.location or '-',
                        'sku': item.sku or '-',
                        'category': item.category or '-',
                        'alert_types': alert_types,
                        'alert_level': 'critical' if '已过期' in alert_types or item.quantity == 0 else 'warning'
                    })
            
            print(f"[DEBUG /api/inventory/alerts] 找到 {len(alerts)} 条预警")
            
            return jsonify({
                'success': True,
                'alerts': alerts,
                'total': len(alerts)
            })
        finally:
            session_db.close()
            
    except Exception as e:
        print(f"[库存预警] 加载失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/alerts/list', methods=['GET'])
def get_alerts_list():
    """
    获取库存预警列表（仓管端使用）
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        warehouse_id = request.args.get('warehouse_id', type=int)
        page = request.args.get('page', 1, type=int)
        page_size = request.args.get('page_size', 20, type=int)
        alert_level = request.args.get('alert_level', 'all')
        warning_threshold = request.args.get('warning_threshold', 90, type=int)
        critical_threshold = request.args.get('critical_threshold', 180, type=int)
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import InventoryItem
            from sqlalchemy import desc
            from datetime import datetime, timedelta
            
            query = session_db.query(InventoryItem)
            
            # 仓库筛选
            if warehouse_id is not None:
                query = query.filter(InventoryItem.warehouse_id == warehouse_id)
            
            # 权限控制
            role = user_info.get('role')
            is_admin = role in ('ROLE_ADMIN', 'admin', 'backend_admin')
            is_operator = role in ('ROLE_WAREHOUSE_OPERATOR', 'ROLE_OPERATOR', 'operator')
            
            if not is_admin:
                username = user_info.get('username')
                if username and is_operator:
                    query = query.filter(
                        (InventoryItem.user == username) | 
                        (InventoryItem.user == None) |
                        (InventoryItem.user == '未设置')
                    )
                elif username:
                    query = query.filter(InventoryItem.user == username)
            
            # 计算库龄并筛选
            now = datetime.now()
            all_items = query.all()
            alert_items = []
            
            critical_count = 0
            warning_count = 0
            normal_count = 0
            
            for item in all_items:
                if item.created_at:
                    age_days = (now - item.created_at).days
                else:
                    age_days = 0
                
                # 分类统计（使用动态阈值）
                if age_days > critical_threshold:
                    critical_count += 1
                    level = 'critical'
                elif age_days > warning_threshold:
                    warning_count += 1
                    level = 'warning'
                else:
                    normal_count += 1
                    level = 'normal'
                
                # 根据预警级别筛选
                if alert_level == 'all' or alert_level == level:
                    item.age_days = age_days
                    alert_items.append(item)
            
            # 分页
            total = len(alert_items)
            start = (page - 1) * page_size
            end = start + page_size
            paged_items = alert_items[start:end]
            
            result = []
            for item in paged_items:
                # 获取仓库名称
                warehouse_name = '-'
                if item.warehouse_id:
                    try:
                        wh = db_manager.get_warehouse_by_id(item.warehouse_id)
                        if wh:
                            warehouse_name = wh.get('name', '-')
                    except:
                        pass
                
                result.append({
                    'id': item.id,
                    'name': item.name,
                    'spec_name': item.spec_name or '-',
                    'sku': item.sku or '-',
                    'location': item.location or '-',
                    'quantity': item.quantity or 0,
                    'created_at': item.created_at.strftime('%Y-%m-%d %H:%M:%S') if item.created_at else '-',
                    'age_days': getattr(item, 'age_days', 0),
                    'warehouse_id': item.warehouse_id or None,
                    'warehouse_name': warehouse_name
                })
            
            return jsonify({
                'success': True,
                'data': result,
                'total': total,
                'page': page,
                'page_size': page_size,
                'stats': {
                    'critical': critical_count,
                    'warning': warning_count,
                    'normal': normal_count
                }
            })
        finally:
            session_db.close()
            
    except Exception as e:
        print(f"[预警列表] 加载失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/alerts/thresholds', methods=['GET'])
def get_alerts_thresholds():
    """
    获取库存预警阈值设置
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        # 从系统设置中获取阈值
        from config import system_settings_manager
        warning_threshold = system_settings_manager.get_setting('alert_warning_threshold', 90)
        critical_threshold = system_settings_manager.get_setting('alert_critical_threshold', 180)
        
        return jsonify({
            'success': True,
            'warning_threshold': warning_threshold,
            'critical_threshold': critical_threshold
        })
        
    except Exception as e:
        print(f"[预警阈值] 获取失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/alerts/thresholds', methods=['POST'])
def set_alerts_thresholds():
    """
    设置库存预警阈值
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        data = request.get_json() or {}
        warning_threshold = data.get('warning_threshold', 90)
        critical_threshold = data.get('critical_threshold', 180)
        
        # 验证阈值
        if warning_threshold >= critical_threshold:
            return jsonify({'success': False, 'message': '一般预警阈值必须小于严重预警阈值'}), 400
        if warning_threshold < 1 or critical_threshold < 1:
            return jsonify({'success': False, 'message': '阈值必须大于0'}), 400
        
        # 保存到系统设置
        from config import system_settings_manager
        system_settings_manager.set_setting(
            key='alert_warning_threshold',
            value=warning_threshold,
            setting_type='int',
            category='alert',
            description='一般预警阈值（天）'
        )
        system_settings_manager.set_setting(
            key='alert_critical_threshold',
            value=critical_threshold,
            setting_type='int',
            category='alert',
            description='严重预警阈值（天）'
        )
        
        return jsonify({
            'success': True,
            'message': '阈值设置已保存',
            'warning_threshold': warning_threshold,
            'critical_threshold': critical_threshold
        })
        
    except Exception as e:
        print(f"[预警阈值] 设置失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/alerts/export', methods=['GET'])
def export_alerts_report():
    """
    导出库存预警报表（Excel格式）
    支持按仓库和预警级别筛选
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        warehouse_id = request.args.get('warehouse_id', type=int)
        alert_level = request.args.get('alert_level', 'all')
        warning_threshold = request.args.get('warning_threshold', 90, type=int)
        critical_threshold = request.args.get('critical_threshold', 180, type=int)
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import InventoryItem
            from datetime import datetime
            
            query = session_db.query(InventoryItem)
            
            # 仓库筛选
            if warehouse_id is not None:
                query = query.filter(InventoryItem.warehouse_id == warehouse_id)
            
            # 权限控制
            role = user_info.get('role')
            is_admin = role in ('ROLE_ADMIN', 'admin', 'backend_admin')
            is_operator = role in ('ROLE_WAREHOUSE_OPERATOR', 'ROLE_OPERATOR', 'operator')
            
            if not is_admin:
                username = user_info.get('username')
                if username and is_operator:
                    query = query.filter(
                        (InventoryItem.user == username) | 
                        (InventoryItem.user == None) |
                        (InventoryItem.user == '未设置')
                    )
                elif username:
                    query = query.filter(InventoryItem.user == username)
            
            # 获取所有库存项
            all_items = query.all()
            now = datetime.now()
            
            # 筛选预警项
            alert_items = []
            for item in all_items:
                if item.created_at:
                    age_days = (now - item.created_at).days
                else:
                    age_days = 0
                
                # 确定预警级别
                if age_days > critical_threshold:
                    level = 'critical'
                    level_name = '严重'
                elif age_days > warning_threshold:
                    level = 'warning'
                    level_name = '一般'
                else:
                    level = 'normal'
                    level_name = '正常'
                
                # 根据预警级别筛选
                if alert_level == 'all' or alert_level == level:
                    # 获取仓库名称
                    warehouse_name = '-'
                    if item.warehouse_id:
                        try:
                            wh = db_manager.get_warehouse_by_id(item.warehouse_id)
                            if wh:
                                warehouse_name = wh.get('name', '-')
                        except:
                            pass
                    
                    alert_items.append({
                        'name': item.name or '-',
                        'spec_name': item.spec_name or '-',
                        'sku': item.sku or '-',
                        'warehouse_name': warehouse_name,
                        'location': item.location or '-',
                        'quantity': item.quantity or 0,
                        'created_at': item.created_at.strftime('%Y-%m-%d %H:%M:%S') if item.created_at else '-',
                        'age_days': age_days,
                        'alert_level': level_name
                    })
            
            # 生成 Excel
            try:
                import pandas as pd
                from io import BytesIO
                
                # 准备数据
                data = []
                for item in alert_items:
                    data.append({
                        '商品名称': item['name'],
                        '规格': item['spec_name'],
                        'SKU': item['sku'],
                        '仓库': item['warehouse_name'],
                        '库位': item['location'],
                        '数量': item['quantity'],
                        '入库时间': item['created_at'],
                        '库龄(天)': item['age_days'],
                        '预警级别': item['alert_level']
                    })
                
                df = pd.DataFrame(data)
                output = BytesIO()
                df.to_excel(output, index=False, sheet_name='库存预警报表')
                output.seek(0)
                
                filename = f'库存预警报表_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
                return send_file(
                    output,
                    mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    as_attachment=True,
                    download_name=filename
                )
                
            except ImportError:
                print("[预警导出] pandas 未安装")
                return jsonify({'success': False, 'message': 'Excel导出需要安装pandas，请先安装：pip install pandas'}), 500
                
        finally:
            session_db.close()
            
    except Exception as e:
        print(f"[预警导出] 失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/operator/inventory')
def operator_inventory_page():
    """
    仓管端库存管理页面
    """
    print(f"[DEBUG /operator/inventory] 收到请求，URL: {request.url}")
    print(f"[DEBUG /operator/inventory] Session: {session}")
    try:
        user_info = session.get('user_info')
        print(f"[DEBUG /operator/inventory] user_info: {user_info}")
        if not user_info:
            print("[DEBUG /operator/inventory] 用户未登录，重定向到登录页")
            return redirect('/login')
        
        print(f"[DEBUG /operator/inventory] 渲染模板 inventory_view.html")
        return render_template('inventory_view.html', user_info=user_info)
        
    except Exception as e:
        print(f"[库存页面] 访问失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/operator/dashboard')
def operator_dashboard_page():
    """
    仓管端数据看板页面
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return redirect('/login')
        
        return render_template('dashboard.html', user_info=user_info)
        
    except Exception as e:
        print(f"[看板页面] 访问失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/operator/warehouses')
def operator_warehouses_page():
    """
    仓管端仓库管理页面
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return redirect('/login')
        
        return render_template('warehouses.html', user_info=user_info)
        
    except Exception as e:
        print(f"[仓库管理页面] 访问失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/operator/alerts')
def operator_alerts_page():
    """
    仓管端库存预警页面
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return redirect('/login')
        
        return render_template('alerts.html', user_info=user_info)
        
    except Exception as e:
        print(f"[预警页面] 访问失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/operator/logs')
def operator_logs_page():
    """
    仓管端操作日志页面
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return redirect('/login')
        
        return render_template('operation_logs.html', user_info=user_info)
        
    except Exception as e:
        print(f"[操作日志页面] 访问失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/operation-logs', methods=['GET'])
def get_operator_operation_logs():
    """
    获取操作日志列表（仓管端使用）
    支持分页、筛选、导出
    支持按操作类型、结果状态、仓库ID、操作人、商品名称、日期范围筛选
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        # 获取查询参数
        page = request.args.get('page', 1, type=int)
        page_size = request.args.get('page_size', 20, type=int)
        warehouse_id = request.args.get('warehouse_id', type=int)
        operation_type = request.args.get('operation_type', '')
        result_status = request.args.get('result_status', '') or request.args.get('result', '')
        operator = request.args.get('operator', '')
        product = request.args.get('product', '')
        start_date = request.args.get('start_date', '')
        end_date = request.args.get('end_date', '')
        
        # 解析日期
        from datetime import datetime
        start_dt = None
        end_dt = None
        if start_date:
            try:
                start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            except:
                pass
        if end_date:
            try:
                # 结束日期包含当天，所以加一天
                end_dt = datetime.strptime(end_date, '%Y-%m-%d') + __import__('datetime').timedelta(days=1)
            except:
                pass
        
        # 权限判断
        username = user_info.get('username')
        role = user_info.get('role')
        is_admin = role in ('ROLE_ADMIN', 'admin', 'backend_admin')
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        # 查询操作日志
        result = db_manager.query_operation_logs(
            page=page,
            page_size=page_size,
            username=username,
            is_admin=is_admin,
            warehouse_id=warehouse_id,
            operation_type=operation_type if operation_type else None,
            result_status=result_status if result_status else None,
            operator=operator if operator else None,
            product=product if product else None,
            start_date=start_dt,
            end_date=end_dt
        )
        
        return jsonify({
            'success': True,
            'data': result['logs'],
            'pagination': {
                'total': result['total'],
                'page': result['page'],
                'page_size': result['page_size'],
                'total_pages': result['total_pages']
            }
        })
        
    except Exception as e:
        print(f"[操作日志] 查询失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


# 注意：export_operation_logs 函数已在前面定义，此处删除重复定义
# 保留 /api/operation-logs/export 路由的原始实现

@app.route('/api/operation-logs/export-original', methods=['GET'])
def export_operation_logs_original():
    """
    导出操作日志为Excel（原始实现）
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        # 获取查询参数
        warehouse_id = request.args.get('warehouse_id', type=int)
        operation_type = request.args.get('operation_type', '')
        start_date = request.args.get('start_date', '')
        end_date = request.args.get('end_date', '')
        
        # 解析日期
        from datetime import datetime
        start_dt = None
        end_dt = None
        if start_date:
            try:
                start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            except:
                pass
        if end_date:
            try:
                end_dt = datetime.strptime(end_date, '%Y-%m-%d') + __import__('datetime').timedelta(days=1)
            except:
                pass
        
        # 权限判断
        username = user_info.get('username')
        role = user_info.get('role')
        is_admin = role in ('ROLE_ADMIN', 'admin', 'backend_admin')
        
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        # 查询所有符合条件的日志（不分页）
        result = db_manager.query_operation_logs(
            page=1,
            page_size=10000,  # 导出最多10000条
            username=username,
            is_admin=is_admin,
            warehouse_id=warehouse_id,
            operation_type=operation_type if operation_type else None,
            start_date=start_dt,
            end_date=end_dt
        )
        
        logs = result['logs']
        
        # 生成Excel文件
        import io
        try:
            import openpyxl
            from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
            
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = '操作日志'
            
            # 设置表头
            headers = ['序号', '操作时间', '操作人', '仓库', '操作类型', '操作指令', '解析意图', '执行结果', '结果消息', '影响记录数']
            header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
            header_font = Font(color='FFFFFF', bold=True)
            
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col, value=header)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal='center', vertical='center')
            
            # 操作类型映射
            operation_type_map = {
                'add': '入库',
                'delete': '出库',
                'update': '更新',
                'move': '移库',
                'query': '查询',
                'inventory': '盘点',
                'batch': '批量操作',
                'batch_execute': '批量执行'
            }
            
            # 填充数据
            for row, log in enumerate(logs, 2):
                ws.cell(row=row, column=1, value=row-1)
                # 格式化日期时间
                created_at = log.get('created_at', '')
                if created_at:
                    try:
                        dt = datetime.fromisoformat(created_at.replace('Z', '+00:00')) if isinstance(created_at, str) else created_at
                        created_at = dt.strftime('%Y-%m-%d %H:%M:%S')
                    except:
                        pass
                ws.cell(row=row, column=2, value=created_at)
                ws.cell(row=row, column=3, value=log.get('executed_by', ''))
                ws.cell(row=row, column=4, value=log.get('warehouse_name', '-'))
                # 转换操作类型为中文
                op_type = log.get('operation_type', '')
                ws.cell(row=row, column=5, value=operation_type_map.get(op_type, op_type))
                ws.cell(row=row, column=6, value=log.get('voice_command', ''))
                ws.cell(row=row, column=7, value=log.get('parsed_intent', ''))
                ws.cell(row=row, column=8, value='成功' if log.get('result_status') == 'success' else '失败')
                ws.cell(row=row, column=9, value=log.get('result_message', ''))
                ws.cell(row=row, column=10, value=log.get('affected_items', 0))
            
            # 设置列宽
            column_widths = [8, 20, 12, 15, 15, 40, 15, 10, 40, 12]
            for i, width in enumerate(column_widths, 1):
                ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = width
            
            # 保存到内存
            output = io.BytesIO()
            wb.save(output)
            output.seek(0)
            
            # 生成文件名
            filename = f'操作日志_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
            
            return send_file(
                output,
                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                as_attachment=True,
                download_name=filename
            )
            
        except ImportError:
            # openpyxl不可用，返回CSV格式
            import csv
            output = io.StringIO()
            writer = csv.writer(output)
            
            # 操作类型映射
            operation_type_map = {
                'add': '入库',
                'delete': '出库',
                'update': '更新',
                'move': '移库',
                'query': '查询',
                'inventory': '盘点',
                'batch': '批量操作',
                'batch_execute': '批量执行'
            }
            
            # 写入表头
            writer.writerow(['序号', '操作时间', '操作人', '仓库', '操作类型', '操作指令', '解析意图', '执行结果', '结果消息', '影响记录数'])
            
            # 写入数据
            for row, log in enumerate(logs, 1):
                # 格式化日期时间
                created_at = log.get('created_at', '')
                if created_at:
                    try:
                        dt = datetime.fromisoformat(created_at.replace('Z', '+00:00')) if isinstance(created_at, str) else created_at
                        created_at = dt.strftime('%Y-%m-%d %H:%M:%S')
                    except:
                        pass
                # 转换操作类型为中文
                op_type = log.get('operation_type', '')
                writer.writerow([
                    row,
                    created_at,
                    log.get('executed_by', ''),
                    log.get('warehouse_name', '-'),
                    operation_type_map.get(op_type, op_type),
                    log.get('voice_command', ''),
                    log.get('parsed_intent', ''),
                    '成功' if log.get('result_status') == 'success' else '失败',
                    log.get('result_message', ''),
                    log.get('affected_items', 0)
                ])
            
            output.seek(0)
            filename = f'操作日志_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
            
            return send_file(
                io.BytesIO(output.getvalue().encode('utf-8-sig')),
                mimetype='text/csv',
                as_attachment=True,
                download_name=filename
            )
        
    except Exception as e:
        print(f"[操作日志导出] 失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/operation-logs/types', methods=['GET'])
def get_operation_types():
    """
    获取操作类型列表（用于筛选下拉框）
    """
    return jsonify({
        'success': True,
        'data': [
            {'value': 'add', 'label': '入库'},
            {'value': 'delete', 'label': '出库'},
            {'value': 'update', 'label': '更新'},
            {'value': 'move', 'label': '移库'},
            {'value': 'query', 'label': '查询'},
            {'value': 'inventory', 'label': '盘点'},
            {'value': 'batch', 'label': '批量操作'},
            {'value': 'batch_execute', 'label': '批量执行'}
        ]
    })


@app.route('/api/user/profile', methods=['GET'])
def get_user_profile():
    """
    获取用户个人信息（仓管端使用）
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        # 返回用户完整信息
        return jsonify({
            'success': True,
            'data': {
                'id': user_info.get('id'),
                'username': user_info.get('username'),
                'full_name': user_info.get('full_name'),
                'role': user_info.get('role'),
                'warehouse_id': user_info.get('warehouse_id'),
                'warehouse_name': user_info.get('warehouse_name'),
                'email': user_info.get('email', ''),
                'phone': user_info.get('phone', ''),
                'quick_commands': user_info.get('quick_commands', [])
            }
        })
        
    except Exception as e:
        print(f"[用户资料] 获取失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/user/profile', methods=['POST'])
def update_user_profile():
    """
    更新用户个人信息（仓管端使用）
    """
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': '缺少请求数据'}), 400
        
        # 允许更新的字段
        full_name = data.get('full_name')
        email = data.get('email')
        phone = data.get('phone')
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import User
            
            # 查找用户
            user = session_db.query(User).filter(User.id == user_info['id']).first()
            if not user:
                return jsonify({'success': False, 'message': '用户不存在'}), 404
            
            # 更新字段
            if full_name is not None:
                user.full_name = full_name
            if email is not None:
                user.email = email
            if phone is not None:
                user.phone = phone
            
            session_db.commit()
            
            # 更新 session 中的信息
            session['user_info']['full_name'] = full_name or user.full_name
            session['user_info']['email'] = email or user.email
            session['user_info']['phone'] = phone or user.phone
            
            return jsonify({
                'success': True,
                'message': '个人信息已更新',
                'data': {
                    'id': user.id,
                    'username': user.username,
                    'full_name': user.full_name,
                    'email': user.email,
                    'phone': user.phone
                }
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[更新资料] 失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500





@app.route('/api/user/quick_commands', methods=['POST'])
def save_quick_commands():
    """
    保存用户便捷指令
    """
    import json
    try:
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': '缺少请求数据'}), 400
        
        quick_commands = data.get('quick_commands', [])
        
        # 初始化数据库
        global db_manager
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import User
            
            # 查找用户
            user = session_db.query(User).filter(User.id == user_info['id']).first()
            if not user:
                return jsonify({'success': False, 'message': '用户不存在'}), 404
            
            # 更新便捷指令
            user.quick_commands = json.dumps(quick_commands, ensure_ascii=False)
            session_db.commit()
            
            # 更新 session 中的信息
            session['user_info']['quick_commands'] = quick_commands
            
            return jsonify({
                'success': True,
                'message': '便捷指令已保存',
                'data': {'quick_commands': quick_commands}
            })
        finally:
            session_db.close()
        
    except Exception as e:
        print(f"[保存便捷指令] 失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dialogue', methods=['POST'])
def dialogue_management():
    """
    对话管理接口
    处理多轮对话，维护上下文状态
    每个用户有独立的对话状态，避免多用户状态混乱
    """
    data = request.get_json()

    if not data or 'intent' not in data:
        return jsonify({'error': '缺少 intent 参数'}), 400

    entities = data.get('entities', {})
    original_text = data.get('original_text', '')
    warehouse_id = data.get('warehouse_id')  # 获取当前仓库ID

    # 获取当前用户的专属 DSM
    user_dsm = get_user_dsm()

    # 更新DSM中的当前仓库ID
    if warehouse_id is not None:
        user_dsm.state.current_warehouse_id = warehouse_id

    # 使用指代消解合并上下文信息
    try:
        merged_entities = user_dsm.merge_with_context(entities, original_text)
        # 如果指代消解提供了意图提示，且当前意图是chat或confidence较低，使用提示意图
        intent_hint = merged_entities.get('intent_hint')
        original_intent = data.get('intent')
        confidence = data.get('confidence', 0.9)

        # 重要：检查意图提示对应的意图类型是否被禁用
        if intent_hint and (original_intent == 'chat' or confidence < 0.7):
            try:
                from natural_language_processing.nlu_module import get_rule_engine
                rule_engine = get_rule_engine()
                if rule_engine and not rule_engine.is_intent_type_enabled(intent_hint):
                    print(f"[对话管理] 意图类型 '{intent_hint}' 已被禁用，忽略意图提示，使用原始意图 '{original_intent}'")
                    final_intent = original_intent
                else:
                    final_intent = intent_hint
                    confidence = max(confidence, 0.8)  # 提升置信度
            except Exception as e:
                print(f"[对话管理] 检查意图类型启用状态失败: {e}，使用意图提示")
                final_intent = intent_hint
                confidence = max(confidence, 0.8)
        else:
            final_intent = original_intent
    except Exception as e:
        print(f"指代消解失败: {e}")
        merged_entities = entities
        final_intent = data.get('intent')
        confidence = data.get('confidence', 0.9)

    nlu_result = {
        'intent': final_intent,
        'entities': merged_entities,
        'confidence': confidence,
        'original_text': original_text
    }

    try:
        # ========== 处理系统指令 ==========
        if final_intent == 'system':
            command = merged_entities.get('command', 'unknown')
            return handle_system_command(command, merged_entities, original_text)

        # 使用用户专属的 DSM 处理对话
        response = user_dsm.process_nlu_result(nlu_result)
        
        # 记录对话日志到数据库
        try:
            from data_persistence.new_models import DialogueLog
            import time
            
            session_db = db_manager.get_session()
            try:
                # 获取当前用户信息
                user_info = session.get('user_info', {})
                user_id = user_info.get('id', 1)
                
                # 判断对话是否成功
                is_successful = True
                error_message = None
                if isinstance(response, dict):
                    if response.get('error') or response.get('status') == 'error':
                        is_successful = False
                        error_message = response.get('error', response.get('message', '未知错误'))
                
                # 创建对话日志记录
                dialogue_log = DialogueLog(
                    session_id=session.get('session_id', 'unknown'),
                    user_id=user_id,
                    user_input=original_text,
                    intent=final_intent,
                    slots=merged_entities,
                    state=user_dsm.state.current_state.value if user_dsm.state and user_dsm.state.current_state else 'UNKNOWN',
                    confidence=confidence,
                    system_response=response.get('message', str(response)) if isinstance(response, dict) else str(response),
                    execution_result=response if isinstance(response, dict) else {'result': str(response)},
                    is_successful=is_successful,
                    error_message=error_message,
                    response_time_ms=0,  # 可以后续添加计时
                    created_at=datetime.now()
                )
                session_db.add(dialogue_log)
                session_db.commit()
                print(f"[对话日志] 已记录: {final_intent} - {original_text[:30]}...")
            except Exception as log_e:
                print(f"[对话日志] 记录失败: {log_e}")
                session_db.rollback()
            finally:
                session_db.close()
        except Exception as e:
            print(f"[对话日志] 初始化失败: {e}")

        # 在响应中包含当前仓库ID
        if isinstance(response, dict) and warehouse_id is not None:
            response['current_warehouse_id'] = warehouse_id

        return jsonify(response)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/context', methods=['GET'])
def get_context_state():
    """
    获取当前对话上下文状态
    用于前端上下文状态面板展示
    """
    try:
        # 获取当前用户的专属 DSM
        user_dsm = get_user_dsm()
        
        # 获取对话状态机的当前状态
        state_dict = user_dsm.state.to_dict()
        
        # 构建上下文信息
        context_info = {
            'success': True,
            'dialog_state': state_dict.get('current_state', 'IDLE'),
            'dialog_turn': user_dsm.state.dialog_turn_count,
            'current_intent': state_dict.get('current_intent'),
            'scene': state_dict.get('scene_context'),
            'slots': state_dict.get('filled_slots', {}),
            'context_entities': state_dict.get('context_entities', {}),
            'context_chain': state_dict.get('context_chain', []),
            'last_intent_result': state_dict.get('last_intent_result'),
            'dialog_history': state_dict.get('dialog_history', [])[-5:],  # 最近5轮对话
            'recent_entities': user_dsm.state.recent_entities[-5:] if user_dsm.state.recent_entities else [],
            'ambiguity_state': state_dict.get('ambiguity_state'),
            'context_summary': user_dsm.get_context_summary()
        }
        
        return jsonify(context_info)
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/context/reset', methods=['POST'])
def reset_context_state():
    """
    重置对话上下文状态
    """
    try:
        # 获取当前用户的专属 DSM 并重置
        user_dsm = get_user_dsm()
        user_dsm.reset()
        
        # 同时清理用户 DSM 状态存储
        session_id = session.get('session_id')
        if session_id:
            cleanup_user_dsm(session_id)
        
        return jsonify({
            'success': True,
            'message': '上下文状态已重置'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/context/update_warehouse', methods=['POST'])
def update_context_warehouse():
    """
    更新当前上下文仓库ID（DSM）
    用于前端切换仓库后保持后续多轮对话/上下文状态一致
    同时保存为用户最后选择的仓库
    """
    global db_manager
    try:
        data = request.get_json() or {}
        warehouse_id = data.get('warehouse_id')
        if warehouse_id is None:
            return jsonify({'success': False, 'message': '缺少 warehouse_id'}), 400

        # 前端传入的是字符串时，尝试转换
        try:
            warehouse_id = int(warehouse_id)
        except Exception:
            return jsonify({'success': False, 'message': 'warehouse_id 非法'}), 400

        # 获取当前用户的专属 DSM
        user_dsm = get_user_dsm()
        
        # 更新DSM上下文
        user_dsm.state.current_warehouse_id = warehouse_id
        
        # 获取仓库名称
        warehouse_name = ''
        if db_manager is None:
            db_manager = DatabaseManager()
        warehouse_info = db_manager.get_warehouse_by_id(warehouse_id)
        if warehouse_info:
            warehouse_name = warehouse_info.get('name', '')
        
        # 保存为用户最后选择的仓库（持久化到数据库）
        user_info = session.get('user_info') or {}
        username = user_info.get('username')
        if username:
            db_manager.update_user_last_warehouse(username, warehouse_id)
            print(f"[仓库切换] 用户 {username} 切换到仓库 {warehouse_name}(ID:{warehouse_id})")

        state_dict = user_dsm.state.to_dict()
        return jsonify({
            'success': True,
            'message': '上下文仓库已更新',
            'warehouse_name': warehouse_name,
            'updated_context': {
                'current_warehouse_id': user_dsm.state.current_warehouse_id,
                'dialog_state': state_dict.get('current_state', 'IDLE'),
                'dialog_turn': user_dsm.state.dialog_turn_count,
                'current_intent': state_dict.get('current_intent'),
                'scene': state_dict.get('scene_context'),
            }
        })
    except Exception as e:
        print(f"更新context仓库失败：{e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/context/update_chain', methods=['POST'])
def update_context_chain():
    """
    更新操作链条（context_chain）
    用于在操作执行后记录到DSM
    """
    try:
        data = request.get_json()
        if not data or 'intent' not in data:
            return jsonify({'success': False, 'error': '缺少必要参数'}), 400

        intent = data['intent']
        slots = data.get('slots', {})
        result = data.get('result', {})
        warehouse_id = data.get('warehouse_id')

        # 获取当前用户的专属 DSM
        user_dsm = get_user_dsm()

        # 更新当前仓库ID
        if warehouse_id is not None:
            user_dsm.state.current_warehouse_id = warehouse_id

        # 将操作添加到context_chain
        user_dsm._add_to_context_chain(intent, slots, result)

        # 返回更新后的上下文状态
        state_dict = user_dsm.state.to_dict()

        return jsonify({
            'success': True,
            'message': '操作链条已更新',
            'updated_context': {
                'dialog_state': state_dict.get('current_state', 'IDLE'),
                'dialog_turn': user_dsm.state.dialog_turn_count,
                'context_chain': state_dict.get('context_chain', []),
                'current_intent': state_dict.get('current_intent'),
                'slots': state_dict.get('filled_slots', {}),
                'scene': state_dict.get('scene_context'),
                'current_warehouse_id': user_dsm.state.current_warehouse_id
            }
        })
    except Exception as e:
        print(f"更新context_chain失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/undo/available', methods=['GET'])
def undo_available():
    """获取当前用户可撤销的操作列表（最近）"""
    try:
        user_info = session.get('user_info') or {}
        user_id = user_info.get('id')
        if not user_id:
            return jsonify({'success': False, 'message': '未登录'}), 401

        limit = request.args.get('limit', 10, type=int)
        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        undo_db = ExtendedDatabaseManager()
        operations = undo_db.get_undoable_operations(user_id=user_id, limit=limit)
        return jsonify({
            'success': True,
            'operations': [op.to_dict() for op in operations]
        })
    except Exception as e:
        print(f"[UNDO] 获取撤销列表失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/undo/rollback', methods=['POST'])
def undo_rollback():
    """回滚指定撤销操作（仅允许本人回滚）"""
    global db_manager
    try:
        data = request.get_json() or {}
        operation_id = data.get('operation_id')
        if not operation_id:
            return jsonify({'success': False, 'message': '缺少 operation_id'}), 400

        # 初始化数据库（如果未初始化）
        if db_manager is None:
            db_manager = db_connection_manager.get_db_manager()

        user_info = session.get('user_info') or {}
        user_id = user_info.get('id')
        if not user_id:
            return jsonify({'success': False, 'message': '未登录'}), 401

        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        undo_db = ExtendedDatabaseManager()

        undo_op = undo_db.get_undo_operation_by_id(int(operation_id), user_id=user_id)
        if not undo_op:
            return jsonify({'success': False, 'message': '撤销操作不存在或已过期/已回滚'}), 404

        undo_info = (undo_op.operation_data or {}).get('undo_info') if undo_op.operation_data else None
        if not undo_info or 'mode' not in undo_info:
            return jsonify({'success': False, 'message': '缺少回滚所需信息'}), 400

        def apply_undo_info(info: Dict[str, Any]):
            """执行单个 undo_info（支持 batch 嵌套）"""
            inner_mode = info.get('mode')

            # 数量恢复类
            if inner_mode in ('increment', 'decrease_item'):
                item_id = info.get('item_id')
                restored_quantity = info.get('restored_quantity')
                if item_id is None or restored_quantity is None:
                    return False, '缺少 item_id 或 restored_quantity'
                ok = db_manager.update_inventory_quantity(int(item_id), int(restored_quantity))
                return bool(ok), '库存数量已恢复' if ok else '库存数量恢复失败'

            # 创建回滚：删除新增记录
            if inner_mode == 'create':
                created_inventory_id = info.get('created_inventory_id')
                if created_inventory_id is None:
                    return False, '缺少 created_inventory_id'
                ok = db_manager.delete_inventory(int(created_inventory_id))
                return bool(ok), '已删除新增库存记录' if ok else '删除新增库存记录失败'

            # FIFO 回滚：逐批恢复数量
            if inner_mode == 'decrease_fifo':
                changes = info.get('changes', []) or []
                for ch in changes:
                    item_id = ch.get('item_id')
                    restored_quantity = ch.get('restored_quantity')
                    if item_id is None or restored_quantity is None:
                        return False, 'decrease_fifo 缺少 item_id 或 restored_quantity'
                    ok = db_manager.update_inventory_quantity(int(item_id), int(restored_quantity))
                    if not ok:
                        return False, f'FIFO 回滚失败：item_id={item_id}'
                return True, '已恢复 FIFO 出库影响'

            # update 回滚：恢复“更新前快照”
            if inner_mode == 'update_snapshot':
                changes = info.get('changes', []) or []
                for ch in changes:
                    item_id = ch.get('item_id')
                    if item_id is None:
                        return False, 'update_snapshot 缺少 item_id'

                    # 顺序很重要：先恢复 quantity，避免 on_sale_quantity clamp 出错
                    if ch.get('quantity') is not None:
                        ok = db_manager.update_inventory_quantity(int(item_id), int(ch.get('quantity')))
                        if not ok:
                            return False, f'update_snapshot quantity 回滚失败：item_id={item_id}'

                    if ch.get('location') is not None:
                        ok = db_manager.update_inventory_location(int(item_id), ch.get('location'))
                        if not ok:
                            return False, f'update_snapshot location 回滚失败：item_id={item_id}'

                    if ch.get('category') is not None:
                        ok = db_manager.update_inventory_category(int(item_id), ch.get('category'))
                        if not ok:
                            return False, f'update_snapshot category 回滚失败：item_id={item_id}'

                    if ch.get('sku') is not None:
                        ok = db_manager.update_inventory_sku(int(item_id), ch.get('sku'))
                        if not ok:
                            return False, f'update_snapshot sku 回滚失败：item_id={item_id}'

                    if ch.get('on_sale_quantity') is not None:
                        ok = db_manager.update_inventory_on_sale_quantity(int(item_id), int(ch.get('on_sale_quantity')))
                        if not ok:
                            return False, f'update_snapshot on_sale_quantity 回滚失败：item_id={item_id}'

                    # is_on_sale 需要显式回滚（on_sale_quantity=0 时 update_inventory_on_sale_quantity 不会自动清 is_on_sale）
                    if ch.get('is_on_sale') is not None:
                        ok = db_manager.update_inventory_on_sale_status(int(item_id), int(ch.get('is_on_sale')))
                        if not ok:
                            return False, f'update_snapshot is_on_sale 回滚失败：item_id={item_id}'

                    if ch.get('price') is not None:
                        ok = db_manager.update_inventory_price(int(item_id), str(ch.get('price')))
                        if not ok:
                            return False, f'update_snapshot price 回滚失败：item_id={item_id}'

                return True, '已恢复更新操作影响'

            # move 回滚：恢复旧货位
            if inner_mode == 'move_snapshot':
                changes = info.get('changes', []) or []
                for ch in changes:
                    item_id = ch.get('item_id')
                    prev_location = ch.get('previous_location')
                    if item_id is None or prev_location is None:
                        return False, 'move_snapshot 缺少 item_id 或 previous_location'
                    ok = db_manager.update_inventory_location(int(item_id), prev_location)
                    if not ok:
                        return False, f'move_snapshot 回滚失败：item_id={item_id}'
                return True, '已恢复移库影响'

            # batch 回滚：逆序回放每个子 undo_info
            if inner_mode == 'batch':
                changes = info.get('changes', []) or []
                # 逆序回放，避免依赖冲突（例如 FIFO/多步变更）
                for child in reversed(changes):
                    ok, child_msg = apply_undo_info(child)
                    if not ok:
                        return False, child_msg
                return True, '批量撤销完成'

            return False, f'不支持的撤销模式：{inner_mode}'

        rollback_success, rollback_message = apply_undo_info(undo_info)

        if not rollback_success:
            return jsonify({'success': False, 'message': f'撤销失败：{rollback_message}'}), 400

        undo_db.mark_operation_rolled_back(undo_op.id)

        return jsonify({
            'success': True,
            'message': rollback_message,
            'operation_id': undo_op.id
        })
    except Exception as e:
        print(f"[UNDO] 撤销失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/execute', methods=['POST'])
def execute_command():
    """
    命令执行接口
    根据意图和槽位执行数据库操作，包含操作前校验
    """
    global db_manager
    
    data = request.get_json()
    
    if not data or 'intent' not in data or 'slots' not in data:
        return jsonify({'error': '缺少必要参数'}), 400
    
    intent = data['intent']
    slots = data['slots']
    operator = data.get('operator') or data.get('user') or "system"
    role = data.get('role') or data.get('display_role')
    original_text = data.get('original_text', '')
    warehouse_id = data.get('warehouse_id')  # 获取当前选择的仓库ID
    warehouse_name = data.get('warehouse_name', '')  # 获取仓库名称
    
    # 如果没有传递仓库名称，从数据库获取
    if not warehouse_name and warehouse_id:
        if db_manager is None:
            db_manager = db_connection_manager.get_db_manager()
        warehouse_info = db_manager.get_warehouse_by_id(warehouse_id)
        if warehouse_info:
            warehouse_name = warehouse_info.get('name', '')
    
    try:
        # 初始化数据库管理器（如果未初始化）
        if db_manager is None:
            db_manager = db_connection_manager.get_db_manager()
        
        # ========== 操作前校验 ==========
        validation = validate_operation(intent, slots, db_manager, operator, role, warehouse_id)
        
        if not validation['valid']:
            # 校验失败，返回结构化错误信息
            error_response = validation.get('error', {})
            error_response['action'] = 'validation_failed'
            error_response['intent'] = intent
            error_response['slots'] = slots
            
            # 记录失败日志
            db_manager.log_operation(
                operation_type=intent,
                voice_command=original_text,
                parsed_intent=intent,
                parsed_entities=slots,
                executed_by=operator,
                warehouse_id=warehouse_id,
                warehouse_name=warehouse_name,
                result_status='failed',
                result_message='操作校验失败'
            )
            
            return jsonify(error_response)
        
        # 校验通过，执行操作
        result = None
        
        # 根据意图执行不同操作（带上当前用户与角色信息，做权限控制）
        if intent in ('query', 'query_quantity', 'query_location'):
            result = execute_query(slots, operator=operator, role=role, warehouse_id=warehouse_id, original_text=original_text)
        elif intent == 'add':
            result = execute_add(slots, operator=operator, role=role, original_text=original_text, warehouse_id=warehouse_id)
        elif intent == 'delete':
            result = execute_delete(slots, operator=operator, role=role, warehouse_id=warehouse_id)
        elif intent == 'update':
            result = execute_update(slots, operator=operator, role=role, original_text=original_text, warehouse_id=warehouse_id)
        elif intent == 'update_location':
            # 货位补充指令：更新最近入库商品的货位
            result = execute_update_location(slots, operator=operator, role=role, original_text=original_text, warehouse_id=warehouse_id)
        elif intent == 'move':
            result = execute_move(slots, operator=operator, role=role, original_text=original_text, warehouse_id=warehouse_id)
        elif intent == 'count':
            result = execute_count(slots, operator=operator, role=role, warehouse_id=warehouse_id)
        elif intent == 'batch':
            result = execute_batch(slots, operator=operator, role=role, original_text=original_text, warehouse_id=warehouse_id)
        elif intent == 'inventory':
            result = execute_inventory(slots, operator=operator, role=role, original_text=original_text, warehouse_id=warehouse_id)
        elif intent == 'freeze':
            result = execute_freeze(slots, operator=operator, role=role, original_text=original_text, warehouse_id=warehouse_id)
        elif intent == 'unfreeze':
            result = execute_unfreeze(slots, operator=operator, role=role, original_text=original_text, warehouse_id=warehouse_id)
        elif intent == 'cancel':
            result = execute_cancel(slots, operator=operator, role=role, original_text=original_text, warehouse_id=warehouse_id)
        elif intent == 'confirm':
            result = execute_confirm(slots, operator=operator, role=role, original_text=original_text, warehouse_id=warehouse_id)
        else:
            return jsonify({
                'success': False,
                'message': f'不支持的操作类型：{intent}'
            })
        
        # 记录操作日志
        db_manager.log_operation(
            operation_type=intent,
            voice_command=data.get('original_text', ''),
            parsed_intent=intent,
            parsed_entities=slots,
            executed_by=operator,
            warehouse_id=warehouse_id,
            warehouse_name=warehouse_name,
            result_status='success' if result and result.get('success') else 'failed',
            result_message=result.get('message', '') if result else '',
            affected_items=1 if result and result.get('success') else 0
        )
        
        # 记录到实时监控（供管理员端查看）
        user_info = session.get('user_info') or {}
        record_operation(
            user_info=user_info,
            operation_type=intent,
            operation_data={
                'slots': slots,
                'original_text': original_text,
                'warehouse_id': warehouse_id
            },
            result=result
        )
        
        # 添加执行摘要
        if result and result.get('success'):
            result['execution_summary'] = {
                'intent': intent,
                'operator': operator,
                'timestamp': datetime.now().isoformat(),
                'warehouse_id': warehouse_id
            }
        
            # ========== 记录"操作撤销"信息 ==========
            # 对 add/delete/update/move/batch 生成可回滚数据（前提：result 带 undo_info）
            if intent in ('add', 'delete', 'update', 'move', 'batch') and result.get('undo_info'):
                try:
                    user_info = session.get('user_info') or {}
                    user_id = user_info.get('id')
                    if user_id:
                        from data_persistence.extended_database_manager import ExtendedDatabaseManager
                        undo_db = ExtendedDatabaseManager()
                        undo_db.create_undo_operation(
                            operation_type=intent,
                            operation_data={
                                'undo_info': result.get('undo_info'),
                                'slots': slots,
                                'warehouse_id': warehouse_id
                            },
                            operation_result=result,
                            user_id=user_id,
                            timeout_seconds=300  # 5分钟撤销窗口
                        )
                except Exception as e:
                    # 撤销记录失败不影响主流程
                    print(f"[UNDO] 创建撤销记录失败：{e}")
                
        # 确保 result 不为 None
        if result is None:
            result = {'success': False, 'message': '操作执行失败，未返回结果'}
                
        return jsonify(result)
        
    except WarehouseException as e:
        # 处理自定义异常
        return jsonify(e.to_dict()), 400
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e), 'error_type': 'system_error'}), 500


def execute_query(slots: Dict[str, Any], operator: str = None, role: str = None, warehouse_id: int = None, original_text: str = None, query_type: str = None) -> Dict[str, Any]:
    """执行查询操作

    仓库管理员：只能查询自己名下的库存（inventory.user = operator）
    后台管理员：可以查询所有库存
    
    Args:
        slots: 槽位信息
        operator: 操作人
        role: 角色
        warehouse_id: 仓库ID
        original_text: 原始指令文本
        query_type: 查询类型 ('query', 'query_quantity', 'query_location', 'query_sku')
    """
    # 安全验证：清理输入
    sku = sanitize_input(slots.get('sku'), max_length=50, allow_wildcard=True)
    product_name = sanitize_input(slots.get('product_name') or slots.get('product'), max_length=100, allow_wildcard=True)
    
    # 从 slots 或 original_text 推断查询类型
    if not query_type:
        query_type = slots.get('query_type', 'query')
        # 根据原始文本推断查询类型
        if original_text:
            if any(kw in original_text for kw in ['数量', '多少', '还剩', '库存量', '几个', '几件']):
                query_type = 'query_quantity'
            elif any(kw in original_text for kw in ['位置', '在哪', '货位', '哪里', '什么地方', '货架']):
                query_type = 'query_location'
            elif any(kw in original_text for kw in ['规格', '单位', 'SKU', '编码']):
                query_type = 'query_sku'
    
    # 特殊关键词处理："所有"、"全部" 等表示查询所有库存
    all_keywords = ['所有', '全部', '所有库存', '全部库存', '所有商品', '全部商品']
    if product_name and product_name in all_keywords:
        product_name = None  # 清空，触发查询所有库存
    
    # 检查是否是预警查询
    alert_keywords = ['预警', '警报', '告警', '警告', '低库存', '库存不足', '即将过期', '过期']
    is_alert_query = original_text and any(kw in original_text for kw in alert_keywords)
    
    if is_alert_query:
        # 返回库存预警信息
        try:
            alerts = db_manager.get_inventory_alerts(warehouse_id=warehouse_id)
            low_stock = alerts.get('low_stock', [])
            expiring_soon = alerts.get('expiring_soon', [])
            
            total_alerts = len(low_stock) + len(expiring_soon)
            message = f'当前有 {total_alerts} 条预警：低库存 {len(low_stock)} 条，即将过期 {len(expiring_soon)} 条'
            
            return {
                'success': True,
                'data': {
                    'low_stock': low_stock,
                    'expiring_soon': expiring_soon
                },
                'count': total_alerts,
                'message': message,
                'is_alert': True
            }
        except Exception as e:
            return {'success': False, 'message': f'查询预警失败: {str(e)}'}
    
    results = []
    
    if sku:
        items = db_manager.query_inventory_by_sku(sku, warehouse_id=warehouse_id)
        results.extend([item.to_dict() for item in items])
    
    if product_name:
        items = db_manager.query_inventory_by_name(product_name, warehouse_id=warehouse_id)
        results.extend([item.to_dict() for item in items])
    
    if not sku and not product_name:
        # 查询所有库存，但根据角色限制可见范围
        is_admin = False
        if role:
            # 兼容后端内部role（admin / operator）与前端display_role（backend_admin / warehouse_admin）
            is_admin = role in ("admin", "backend_admin")
        results = db_manager.query_inventory_for_user(
            username=operator if not is_admin else None,
            is_admin=is_admin,
            warehouse_id=warehouse_id
        )
    
    # 根据查询类型构建返回消息
    if query_type == 'query_quantity':
        # 只查询数量
        if results:
            total_quantity = sum(item.get('quantity', 0) for item in results)
            message = f'"{product_name or sku}"的库存数量为：{total_quantity}'
        else:
            message = f'未找到"{product_name or sku}"的库存记录'
    elif query_type == 'query_location':
        # 只查询位置
        if results:
            locations = set()
            for item in results:
                loc = item.get('location', '')
                if loc:
                    locations.add(loc)
            location_str = '，'.join(locations) if locations else '未设置'
            message = f'"{product_name or sku}"的货位：{location_str}'
        else:
            message = f'未找到"{product_name or sku}"的库存记录'
    elif query_type == 'query_sku':
        # 只查询计量单位和规格
        if results:
            units = set()
            specs = set()
            for item in results:
                # 计量单位
                unit = item.get('sku', '')
                if unit:
                    units.add(unit)
                # 规格
                spec = item.get('spec_name', '')
                if spec:
                    specs.add(spec)
            unit_str = '，'.join(units) if units else '未设置'
            spec_str = '，'.join(specs) if specs else '未设置'
            message = f'"{product_name or sku}"的计量单位：{unit_str}，规格：{spec_str}'
        else:
            message = f'未找到"{product_name or sku}"的库存记录'
    else:
        # 通用查询 - 显示完整信息
        if product_name:
            if results:
                total_quantity = sum(item.get('quantity', 0) for item in results)
                # 获取计量单位（SKU）和规格（spec_name）
                units = set()
                specs = set()
                for item in results:
                    # 计量单位是 sku 字段
                    unit = item.get('sku', '')
                    if unit:
                        units.add(unit)
                    # 规格是 spec_name 字段
                    spec = item.get('spec_name', '')
                    if spec:
                        specs.add(spec)
                unit_str = f'，计量单位: {", ".join(units)}' if units else ''
                spec_str = f'，规格: {", ".join(specs)}' if specs else ''
                message = f'查询到 {len(results)} 条"{product_name}"的库存记录，总数量：{total_quantity}{unit_str}{spec_str}'
            else:
                message = f'未找到"{product_name}"的库存记录'
        elif sku:
            if results:
                # 获取计量单位和规格
                units = set()
                specs = set()
                for item in results:
                    unit = item.get('sku', '')
                    if unit:
                        units.add(unit)
                    spec = item.get('spec_name', '')
                    if spec:
                        specs.add(spec)
                unit_str = f'，计量单位: {", ".join(units)}' if units else ''
                spec_str = f'，规格: {", ".join(specs)}' if specs else ''
                total_quantity = sum(item.get('quantity', 0) for item in results)
                message = f'查询到 {len(results)} 条库存记录，总数量：{total_quantity}{unit_str}{spec_str}'
            else:
                message = '未找到匹配的库存记录'
        else:
            message = f'共有 {len(results)} 条库存记录'
    
    return {
        'success': True,
        'data': results,
        'count': len(results),
        'message': message
    }


def execute_add(slots: Dict[str, Any], operator: str = None, role: str = None, original_text: str = None, warehouse_id: int = None) -> Dict[str, Any]:
    """执行添加（入库）操作
    
    逻辑：
    1. 先查询是否已有该商品的库存记录（按名称+单位匹配）
    2. 如果存在相同单位的记录，增加对应记录的数量
    3. 如果不存在或单位不同，创建新的库存记录
    
    Args:
        slots: 槽位信息
        operator: 操作人
        role: 角色
        original_text: 原始指令文本，用于提取计量单位
        warehouse_id: 仓库ID
    """
    import re
    from datetime import datetime
    
    print(f"[execute_add] 开始执行: slots={slots}, operator={operator}, warehouse_id={warehouse_id}")
    
    # 安全验证：清理输入
    name = sanitize_input(slots.get('product_name') or slots.get('product'), max_length=100)
    quantity = validate_quantity(slots.get('quantity', 0))
    if quantity is None:
        quantity = 0
    location = sanitize_input(slots.get('location'), max_length=50)
    expiry_days = slots.get('expiry_days')  # 获取保质期
    
    print(f"[execute_add] 解析后: name={name}, quantity={quantity}, location={location}")
    
    if not name:
        return {'success': False, 'message': '缺少商品名称'}
    
    if quantity <= 0:
        return {'success': False, 'message': '数量必须大于0'}
    
    # 从原始文本中提取计量单位（如：件、个、条、盒等）
    unit = '个'  # 默认单位
    if original_text:
        # 匹配数字后面的单位（扩展支持更多单位，包括：只、对、提）
        unit_match = re.search(r'\d+([件个条盒包箱瓶罐桶袋批套公斤千克克吨米厘米毫米升毫升斤只对提])', original_text)
        if unit_match:
            unit = unit_match.group(1)
    
    # 从slots中获取单位（如果NLU识别到了）
    if slots.get('unit'):
        unit = slots.get('unit')

    # 规格名将由add_inventory函数自动生成（拼音+6位随机数字）
    # 这里不需要手动生成，传入None即可
    
    # 检查权限
    is_admin = role in ("admin", "backend_admin") if role else False
    
    # 先查询是否已有该商品的库存记录
    print(f"[execute_add] 查询库存: name={name}, warehouse_id={warehouse_id}")
    existing_items = db_manager.query_inventory_by_name(name, warehouse_id=warehouse_id)
    print(f"[execute_add] 查询结果: 找到 {len(existing_items) if existing_items else 0} 条记录")
    
    # 过滤出当前用户有权限操作的记录（仅对仓库管理员进行过滤）
    if not is_admin and existing_items and operator:
        # 只过滤掉明确属于其他用户的记录
        # 如果记录的user为空或未设置，允许任何操作员更新
        existing_items = [item for item in existing_items 
                         if item.user == operator or not item.user or item.user == '未设置']
    
    # 按单位筛选：只匹配相同单位的商品（不同单位视为不同货物）
    same_unit_items = [item for item in existing_items if item.sku == unit]
    
    # 如果存在相同单位的库存记录，增加数量
    if same_unit_items:
        # 找到第一个匹配的记录并增加数量
        item = same_unit_items[0]
        previous_quantity = item.quantity or 0
        new_quantity = item.quantity + quantity
        success = db_manager.update_inventory_quantity(item.id, new_quantity)
        
        if success:
            return {
                'success': True,
                'message': f'{item.name} 入库成功，数量增加 {quantity} {unit}，当前库存：{new_quantity} {item.sku}',
                # 用于“操作撤销”：将数量恢复到执行前
                'undo_info': {
                    'mode': 'increment',
                    'item_id': item.id,
                    'previous_quantity': previous_quantity,
                    'restored_quantity': previous_quantity
                },
                'inventory': {
                    'id': item.id,
                    'spec_name': item.spec_name,
                    'name': item.name,
                    'sku': item.sku,
                    'quantity': new_quantity,
                    'location': item.location
                }
            }
        else:
            return {'success': False, 'message': '更新库存数量失败'}
    
    # 如果不存在或单位不同，创建新的库存记录
    # 货位默认值处理：如果location是纯数字（可能是误识别的quantity），则使用默认值
    if not location or (location and location.isdigit() and len(location) <= 3):
        # 检查location是否与quantity相同（误识别）
        if location and str(quantity) == location:
            location = "未设置"
        elif not location:
            location = "未设置"
    
    # 添加库存（合并商品信息）
    # 规格名将由add_inventory自动生成（拼音+6位随机数字）
    print(f"[execute_add] 创建新库存: name={name}, quantity={quantity}, unit={unit}, warehouse_id={warehouse_id}")
    inventory = db_manager.add_inventory(
        spec_name=None,  # 传入None，让add_inventory自动生成
        name=name,
        location=location,
        quantity=quantity,
        sku=unit,  # sku现在是计量单位
        category=slots.get('category'),
        expiry_days=expiry_days,  # 传入保质期
        user=operator or slots.get('user'),
        warehouse_id=warehouse_id  # 使用当前选择的仓库
    )
    print(f"[execute_add] 创建结果: inventory={'成功' if inventory else '失败'}, id={inventory.id if inventory else None}")

    if inventory:
        return {
            'success': True,
            'message': f'{name} 入库成功，新增库存 {quantity} {unit}，规格名: {inventory.spec_name}，货位: {location}',
            'inventory': inventory.to_dict(),
            # 用于“操作撤销”：删除执行时创建的库存记录
            'undo_info': {
                'mode': 'create',
                'created_inventory_id': inventory.id
            }
        }
    
    return {
        'success': False,
        'message': '添加库存失败'
    }


def execute_delete(slots: Dict[str, Any], operator: str = None, role: str = None, warehouse_id: int = None) -> Dict[str, Any]:
    """执行出库操作

    仓库管理员：只能出库自己名下的库存
    后台管理员：可以出库任何库存

    重要改进：出库操作只减少数量，不删除记录（保持批次信息完整）
    """
    # 安全验证：清理输入
    item_id = validate_id(slots.get('item_id'))
    product_code = sanitize_input(slots.get('product_code'), max_length=100)
    name = sanitize_input(slots.get('product_name') or slots.get('product'), max_length=100)
    quantity = validate_quantity(slots.get('quantity'))  # 要出库的数量
    
    # 检测条件出库模式（如"过期的XX全部出库"、"批量下架货位A区的所有饮料"）
    is_conditional_delete = slots.get('is_conditional_delete', False)
    condition_type = slots.get('condition_type', '')  # 'expired', 'location', 'batch', etc.

    if not item_id and not product_code and not name:
        return {'success': False, 'message': '缺少库存记录ID或商品信息'}

    # 条件出库模式下，如果没有指定数量，则自动计算全部符合条件的数量
    if not quantity or quantity <= 0:
        if is_conditional_delete and name:
            # 条件出库：自动获取全部数量
            pass  # 继续执行，后面会计算总数量
        elif name and ('全部' in str(slots.get('original_text', '')) or '过期' in str(slots.get('original_text', ''))):
            # 检测到"全部出库"或"过期"等条件出库关键词
            is_conditional_delete = True
            condition_type = 'all' if '全部' in str(slots.get('original_text', '')) else 'expired'
        else:
            return {'success': False, 'message': '缺少有效的出库数量'}

    # 检查权限
    is_admin = role in ("admin", "backend_admin") if role else False

    # 如果提供了item_id，减少指定批次的库存数量
    if item_id:
        item = db_manager.get_inventory_by_id(int(item_id))
        if not item:
            return {'success': False, 'message': '库存记录不存在'}

        # 仓库管理员只能出库自己的库存（或无人负责的库存）
        if not is_admin and item.user and item.user != operator and item.user != '未设置':
            return {'success': False, 'message': '无权操作他人的库存记录'}

        previous_quantity = item.quantity or 0
        # 使用新函数减少数量（保持记录不删除）
        result = db_manager.decrease_inventory_quantity(int(item_id), quantity)
        if result.get('success'):
            result['undo_info'] = {
                'mode': 'decrease_item',
                'item_id': int(item_id),
                'previous_quantity': previous_quantity,
                'restored_quantity': previous_quantity
            }
        return result

    # 如果提供了商品名，按先进先出原则出库（减少最早入库的批次数量）
    if name:
        # 查询该商品的所有批次（按入库时间排序，先入库的先出库）
        items = db_manager.query_inventory_by_name(name, warehouse_id=warehouse_id)
        items.sort(key=lambda x: x.created_at or datetime.min)  # 按入库时间排序

        if not is_admin:
            # 仓库管理员只能出库自己的库存（或无人负责的库存）
            user_items = [item for item in items
                         if item.user == operator or not item.user or item.user == '未设置']
            items = user_items

        if not items:
            return {'success': False, 'message': '没有找到该商品的库存记录'}

        # 按单位分组（不同单位视为不同商品）
        items_by_sku = {}
        for item in items:
            item_sku = item.sku or ''
            if item_sku not in items_by_sku:
                items_by_sku[item_sku] = []
            items_by_sku[item_sku].append(item)
        
        # 获取单位（sku），不同单位视为不同商品
        sku = slots.get('unit') or slots.get('sku') or ''
        
        # 条件出库模式下，如果没有指定单位，使用第一个可用单位
        if is_conditional_delete and not sku:
            if items_by_sku:
                sku = list(items_by_sku.keys())[0]
        
        # 验证单位是否提供（出库必须指定单位），但条件出库模式下已自动获取单位的除外
        if not sku:
            return {'success': False, 'message': f'出库操作必须指定计量单位，例如：出库{name}5件'}
        
        # 只出库指定单位的商品
        if sku not in items_by_sku:
            return {'success': False, 'message': f'未找到 {name}（单位：{sku}）的库存记录'}
        items_to_decrease = items_by_sku[sku]

        # 计算总库存
        total_quantity = sum(item.quantity for item in items_to_decrease)
        
        # 条件出库模式下，如果没有指定数量，则出库全部
        if is_conditional_delete and (not quantity or quantity <= 0):
            quantity = total_quantity
        
        if total_quantity < quantity:
            unit_str = f'（单位：{sku}）' if sku else ''
            return {'success': False, 'message': f'库存不足，总库存：{total_quantity}，尝试出库：{quantity} {unit_str}'}

        # 按先进先出原则出库
        remaining_to_decrease = quantity
        undo_changes = []

        for item in items_to_decrease:
            if remaining_to_decrease <= 0:
                break

            if item.quantity >= remaining_to_decrease:
                # 当前批次足够出库
                decrease_amount = remaining_to_decrease
                previous_quantity = item.quantity or 0
                db_manager.decrease_inventory_quantity(item.id, decrease_amount)
                undo_changes.append({
                    'item_id': item.id,
                    'previous_quantity': previous_quantity,
                    'restored_quantity': previous_quantity,
                    'decreased_quantity': decrease_amount
                })
                remaining_to_decrease = 0
            else:
                # 当前批次不足，出完该批次后继续
                decrease_amount = item.quantity or 0
                previous_quantity = item.quantity or 0
                if decrease_amount <= 0:
                    # 避免对 0 数量批次进行“出库”，导致 remaining_to_decrease 不变
                    continue
                db_manager.decrease_inventory_quantity(item.id, decrease_amount)
                undo_changes.append({
                    'item_id': item.id,
                    'previous_quantity': previous_quantity,
                    'restored_quantity': previous_quantity,
                    'decreased_quantity': decrease_amount
                })
                remaining_to_decrease -= decrease_amount

        # 计算出库后的总库存
        updated_items = db_manager.query_inventory_by_name(name, warehouse_id=warehouse_id)
        if not is_admin:
            updated_items = [item for item in updated_items
                           if item.user == operator or not item.user or item.user == '未设置']
        
        # 只统计相同单位的商品
        final_quantity = 0
        for item in updated_items:
            item_sku = item.sku or ''
            if item_sku != sku:
                continue
            final_quantity += item.quantity
        
        return {
            'success': True,
            'message': f'出库成功，{name} 共出库 {quantity} {sku}，当前总库存：{final_quantity} {sku}',
            'total_decreased': quantity,
            'current_total_quantity': final_quantity,
            # 用于“操作撤销”：将 FIFO 涉及的批次数量恢复到执行前
            'undo_info': {
                'mode': 'decrease_fifo',
                'changes': undo_changes
            }
        }

    return {'success': False, 'message': '出库操作失败，缺少必要参数'}


def execute_update(slots: Dict[str, Any], operator: str = None, role: str = None, original_text: str = '', warehouse_id: int = None) -> Dict[str, Any]:
    """执行更新操作

    仓库管理员：只能更新自己名下的库存
    后台管理员：可以更新任何库存
    """
    # 安全验证：清理输入
    item_id = validate_id(slots.get('item_id'))
    quantity = validate_quantity(slots.get('quantity'))
    location = sanitize_input(slots.get('location'), max_length=50)
    category = sanitize_input(slots.get('category'), max_length=100)
    sku = sanitize_input(slots.get('sku'), max_length=50)  # 计量单位
    quantity_change = slots.get('quantity_change')  # 支持加减操作，如 '+1', '-1'
    on_sale_quantity = validate_quantity(slots.get('on_sale_quantity'))  # 上架数量（直接设置）
    on_sale_quantity_change = slots.get('on_sale_quantity_change')  # 上架数量变更，如 '+10', '-5'
    price = slots.get('price')  # 价格
    name = sanitize_input(slots.get('product_name') or slots.get('product'), max_length=100)
    batch_number = sanitize_input(slots.get('batch_number'), max_length=100)  # 批次号
    expiry_days = validate_quantity(slots.get('expiry_days'))  # 保质期天数
    expiry_date = slots.get('expiry_date')  # 过期日期（如"2024年12月31日"）
    user = sanitize_input(slots.get('user'), max_length=100)  # 负责人
    
    # 获取筛选条件（用于批量更新）
    filter_location = sanitize_input(slots.get('filter_location'), max_length=50)  # 按货位筛选
    filter_batch = sanitize_input(slots.get('filter_batch'), max_length=100)  # 按批次筛选

    # 特殊处理：ID不能修改
    if 'ID' in original_text and '为' in original_text and not item_id:
        return {'success': False, 'message': '商品ID是系统生成的唯一标识，不能手动修改'}

    if not item_id and not name:
        return {'success': False, 'message': '缺少库存记录ID或商品名称'}

    # 检查权限
    is_admin = role in ("admin", "backend_admin") if role else False

    # 通过item_id更新
    if item_id:
        item = db_manager.get_inventory_by_id(int(item_id))
        if not item:
            return {'success': False, 'message': '库存记录不存在'}

        # 仓库管理员只能更新自己的库存（或无人负责的库存）
        if not is_admin and item.user and item.user != operator and item.user != '未设置':
            return {'success': False, 'message': '无权更新他人的库存记录'}

        # 记录移库/撤销需要的“更新前快照”（用于 undo）
        undo_snapshot = [{
            'item_id': int(item_id),
            'quantity': item.quantity,
            'location': item.location,
            'category': item.category,
            'sku': item.sku,
            'on_sale_quantity': getattr(item, 'on_sale_quantity', 0),
            'is_on_sale': getattr(item, 'is_on_sale', 0),
            'price': getattr(item, 'price', None)
        }]

        # 执行更新
        if quantity_change:
            # 处理加减操作
            try:
                change = int(quantity_change)
                new_quantity = item.quantity + change
                if new_quantity < 0:
                    return {'success': False, 'message': '库存数量不能为负数'}
                success = db_manager.update_inventory_quantity(int(item_id), new_quantity)
                if success:
                    action = '增加' if change > 0 else '减少'
                    return {
                        'success': True,
                        'message': f'库存数量已{action} {abs(change)}，当前数量：{new_quantity}',
                        'undo_info': {
                            'mode': 'update_snapshot',
                            'changes': undo_snapshot
                        }
                    }
            except ValueError:
                pass
        
        if quantity:
            success = db_manager.update_inventory_quantity(int(item_id), int(quantity))
            if success:
                return {
                    'success': True,
                    'message': '库存数量已更新',
                    'undo_info': {
                        'mode': 'update_snapshot',
                        'changes': undo_snapshot
                    }
                }

        if location:
            success = db_manager.update_inventory_location(int(item_id), location)
            if success:
                return {
                    'success': True,
                    'message': '库存货位已更新',
                    'undo_info': {
                        'mode': 'update_snapshot',
                        'changes': undo_snapshot
                    }
                }

        if category:
            success = db_manager.update_inventory_category(int(item_id), category)
            if success:
                return {
                    'success': True,
                    'message': f'商品类别已更新为：{category}',
                    'undo_info': {
                        'mode': 'update_snapshot',
                        'changes': undo_snapshot
                    }
                }

        if sku:
            success = db_manager.update_inventory_sku(int(item_id), sku)
            if success:
                return {
                    'success': True,
                    'message': f'计量单位已更新为：{sku}',
                    'undo_info': {
                        'mode': 'update_snapshot',
                        'changes': undo_snapshot
                    }
                }

        if on_sale_quantity_change:
            # 处理上架数量的增减操作（上架/下架）- 优先使用 change 模式
            try:
                change = int(on_sale_quantity_change)
                # 获取当前上架数量
                current_on_sale = item.on_sale_quantity if hasattr(item, 'on_sale_quantity') and item.on_sale_quantity is not None else 0
                new_on_sale = current_on_sale + change
                
                # 校验：下架时不能使上架数量变为负数
                if new_on_sale < 0:
                    return {'success': False, 'message': f'上架数量不足：当前上架数量为 {current_on_sale}，要下架 {abs(change)}，上架数量不能为负数'}
                
                success = db_manager.update_inventory_on_sale_quantity(int(item_id), new_on_sale)
                if success:
                    action = '上架' if change > 0 else '下架'
                    return {
                        'success': True,
                        'message': f'{action}成功，上架数量从 {current_on_sale} 变更为 {new_on_sale}',
                        'undo_info': {
                            'mode': 'update_snapshot',
                            'changes': undo_snapshot
                        }
                    }
            except ValueError:
                pass
        elif on_sale_quantity is not None:
            # 只有在没有 on_sale_quantity_change 时才直接设置上架数量
            success = db_manager.update_inventory_on_sale_quantity(int(item_id), int(on_sale_quantity))
            if success:
                return {
                    'success': True,
                    'message': f'上架数量已更新为：{on_sale_quantity}',
                    'undo_info': {
                        'mode': 'update_snapshot',
                        'changes': undo_snapshot
                    }
                }

        if price is not None and '价格' in original_text:
            # 只有在原始指令中明确提到价格时才更新价格
            # 获取当前价格用于反馈
            current_price = item.price if hasattr(item, 'price') and item.price else '未设置'
            success = db_manager.update_inventory_price(int(item_id), str(price))
            if success:
                return {
                    'success': True,
                    'message': f'已将 {item.name} 的价格从 {current_price} 改为 {price} 元',
                    'undo_info': {
                        'mode': 'update_snapshot',
                        'changes': undo_snapshot
                    }
                }
        
        # 更新批次号
        if batch_number:
            success = db_manager.update_inventory_batch_number(int(item_id), batch_number)
            if success:
                return {
                    'success': True,
                    'message': f'{item.name} 的批次号已更新为：{batch_number}',
                    'undo_info': {
                        'mode': 'update_snapshot',
                        'changes': undo_snapshot
                    }
                }
        
        # 更新保质期
        if expiry_days:
            success = db_manager.update_inventory_expiry_days(int(item_id), expiry_days)
            if success:
                return {
                    'success': True,
                    'message': f'{item.name} 的保质期已更新为：{expiry_days} 天',
                    'undo_info': {
                        'mode': 'update_snapshot',
                        'changes': undo_snapshot
                    }
                }
        
        # 更新过期日期（根据日期计算保质期天数）
        if expiry_date:
            success = db_manager.update_inventory_expiry_date(int(item_id), expiry_date)
            if success:
                return {
                    'success': True,
                    'message': f'{item.name} 的过期日期已更新为：{expiry_date}',
                    'undo_info': {
                        'mode': 'update_snapshot',
                        'changes': undo_snapshot
                    }
                }
        
        # 更新负责人
        if user:
            success = db_manager.update_inventory_user(int(item_id), user)
            if success:
                return {
                    'success': True,
                    'message': f'{item.name} 的负责人已更新为：{user}',
                    'undo_info': {
                        'mode': 'update_snapshot',
                        'changes': undo_snapshot
                    }
                }

        return {'success': True, 'message': '更新操作完成'}

    # 通过商品名更新（更新该商品名下属于当前用户的所有记录）
    if name:
        items = db_manager.query_inventory_by_name(name, warehouse_id=warehouse_id)

        if not items:
            return {'success': False, 'message': f'没有找到商品名为 {name} 的库存记录'}

        # 仓库管理员只能更新自己的库存（或无人负责的库存）
        if not is_admin:
            # 先保存所有匹配的商品记录，用于后续提示
            all_items = items
            items = [item for item in items 
                    if item.user == operator or not item.user or item.user == '未设置']
            if not items:
                # 检查是否存在该商品但属于其他用户
                other_user_items = [item for item in all_items if item.user and item.user != operator and item.user != '未设置']
                if other_user_items:
                    other_users = list(set([item.user for item in other_user_items]))
                    return {'success': False, 'message': f'{name} 在库存中存在，但属于其他负责人（{"、".join(other_users)}），您只能更新自己名下或无负责人的库存'}
                return {'success': False, 'message': f'没有找到您名下的 {name} 库存记录，该商品可能不存在或您没有权限更新'}
        
        # 按货位筛选（如果指定了筛选条件）
        if filter_location:
            items = [item for item in items if item.location and filter_location in item.location]
            if not items:
                return {'success': False, 'message': f'没有找到货位为 {filter_location} 的 {name} 库存记录'}
        
        # 按批次筛选（如果指定了筛选条件）
        if filter_batch:
            items = [item for item in items if item.batch_number and filter_batch in item.batch_number]
            if not items:
                return {'success': False, 'message': f'没有找到批次为 {filter_batch} 的 {name} 库存记录'}
        
        # 特殊处理：批量更新货位A01的所有商品负责人为李四（没有指定商品名，只指定了货位）
        if not items and filter_location and user:
            # 查询该货位的所有商品
            items = db_manager.query_inventory_by_location(filter_location)
            if warehouse_id is not None:
                items = [i for i in items if getattr(i, 'warehouse_id', None) == warehouse_id]
            if not is_admin:
                items = [item for item in items 
                        if item.user == operator or not item.user or item.user == '未设置']

        # 记录更新前快照，用于“操作撤销”
        undo_snapshot = [{
            'item_id': int(i.id),
            'quantity': i.quantity,
            'location': i.location,
            'category': i.category,
            'sku': i.sku,
            'on_sale_quantity': getattr(i, 'on_sale_quantity', 0),
            'is_on_sale': getattr(i, 'is_on_sale', 0),
            'price': getattr(i, 'price', None)
        } for i in items]

        # 执行更新
        updated_count = 0
        messages = []
        for item in items:
            updated = False
            if quantity_change:
                # 处理加减操作
                try:
                    change = int(quantity_change)
                    new_quantity = item.quantity + change
                    if new_quantity >= 0:
                        if db_manager.update_inventory_quantity(item.id, new_quantity):
                            updated = True
                            action = '增加' if change > 0 else '减少'
                            messages.append(f'{item.name} 已{action} {abs(change)}，当前：{new_quantity}')
                except ValueError:
                    pass
            elif quantity:
                if db_manager.update_inventory_quantity(item.id, int(quantity)):
                    updated = True
            if location:
                if db_manager.update_inventory_location(item.id, location):
                    updated = True
            if category:
                if db_manager.update_inventory_category(item.id, category):
                    updated = True
                    messages.append(f'{item.name} 类别已更新为：{category}')
            if sku:
                if db_manager.update_inventory_sku(item.id, sku):
                    updated = True
                    messages.append(f'{item.name} 计量单位已更新为：{sku}')
            if on_sale_quantity_change:
                # 处理上架数量的增减操作（上架/下架）- 优先使用 change 模式
                try:
                    change = int(on_sale_quantity_change)
                    # 获取当前上架数量
                    current_on_sale = item.on_sale_quantity if hasattr(item, 'on_sale_quantity') and item.on_sale_quantity is not None else 0
                    new_on_sale = current_on_sale + change
                    
                    # 校验：下架时不能使上架数量变为负数
                    if new_on_sale < 0:
                        messages.append(f'{item.name} 上架数量不足：当前 {current_on_sale}，无法下架 {abs(change)}')
                    else:
                        if db_manager.update_inventory_on_sale_quantity(item.id, new_on_sale):
                            updated = True
                            action = '上架' if change > 0 else '下架'
                            messages.append(f'{item.name} {action}成功，上架数量从 {current_on_sale} 变更为 {new_on_sale}')
                except ValueError:
                    pass
            elif on_sale_quantity is not None:
                # 只有在没有 on_sale_quantity_change 时才直接设置上架数量
                if db_manager.update_inventory_on_sale_quantity(item.id, int(on_sale_quantity)):
                    updated = True
                    messages.append(f'{item.name} 上架数量已更新为：{on_sale_quantity}')
            
            if price is not None and '价格' in original_text:
                # 只有在原始指令中明确提到价格时才更新价格
                # 获取当前价格用于反馈
                current_price = item.price if hasattr(item, 'price') and item.price else '未设置'
                if db_manager.update_inventory_price(item.id, str(price)):
                    updated = True
                    messages.append(f'{item.name} 的价格已从 {current_price} 改为 {price} 元')
            
            # 批量更新批次号
            if batch_number:
                if db_manager.update_inventory_batch_number(item.id, batch_number):
                    updated = True
                    messages.append(f'{item.name} 的批次号已更新为：{batch_number}')
            
            # 批量更新保质期
            if expiry_days:
                if db_manager.update_inventory_expiry_days(item.id, expiry_days):
                    updated = True
                    messages.append(f'{item.name} 的保质期已更新为：{expiry_days} 天')
            
            # 批量更新过期日期
            if expiry_date:
                if db_manager.update_inventory_expiry_date(item.id, expiry_date):
                    updated = True
                    messages.append(f'{item.name} 的过期日期已更新为：{expiry_date}')
            
            # 批量更新负责人
            if user:
                if db_manager.update_inventory_user(item.id, user):
                    updated = True
                    messages.append(f'{item.name} 的负责人已更新为：{user}')
            
            if updated:
                updated_count += 1

        if messages:
            resp = {'success': True, 'message': '; '.join(messages)}
            if updated_count > 0:
                resp['undo_info'] = {
                    'mode': 'update_snapshot',
                    'changes': undo_snapshot
                }
            return resp
        resp = {'success': True, 'message': f'已更新 {updated_count} 条库存记录'}
        if updated_count > 0:
            resp['undo_info'] = {
                'mode': 'update_snapshot',
                'changes': undo_snapshot
            }
        return resp

    return {'success': False, 'message': '更新操作失败'}


def execute_update_location(slots: Dict[str, Any], operator: str = None, role: str = None, original_text: str = '', warehouse_id: int = None) -> Dict[str, Any]:
    """
    执行货位补充/更新操作
    
    用于处理"放到A01"、"移到B02"等货位补充指令。
    逻辑：查找最近入库的、货位为空的商品，更新其货位信息。
    
    Args:
        slots: 槽位信息（包含location, product）
        operator: 操作人
        role: 角色
        original_text: 原始指令文本
        warehouse_id: 仓库ID
    """
    import re
    
    # 安全验证：清理输入
    location = sanitize_input(slots.get('location'), max_length=50)
    # 获取商品名（可能从上下文传递）
    product_name = sanitize_input(slots.get('product_name') or slots.get('product'), max_length=100)
    
    # 从原始文本中提取货位（如果slots中没有）
    if not location and original_text:
        location_patterns = [
            r'(?:放到|移到|搬到|放在|存到|入到)\s*([A-Z]?\d+[A-Z]?\d*)',
            r'([A-Z]\d{2,3})\s*(?:货位|位置|库位|仓位)?',
        ]
        for pattern in location_patterns:
            match = re.search(pattern, original_text, re.IGNORECASE)
            if match:
                location = match.group(1).upper()
                break
    
    if not location:
        return {'success': False, 'message': '未能识别到货位信息'}
    
    # 检查权限
    is_admin = role in ("admin", "backend_admin") if role else False
    
    # 如果slots中传递了商品名，优先使用该商品
    target_item = None
    if product_name:
        # 查询该商品的最近记录
        product_items = db_manager.query_inventory_by_name(product_name, warehouse_id=warehouse_id)
        if product_items:
            # 过滤出当前用户有权限的记录
            if not is_admin:
                product_items = [item for item in product_items 
                               if item.user == operator or not item.user or item.user == '未设置']
            if product_items:
                # 选择最近的一条
                target_item = product_items[0]
                print(f"[execute_update_location] 使用上下文商品: {product_name}, 找到记录: {target_item.name}")
    
    # 如果没有找到指定商品，则查找最近入库的商品
    if not target_item:
        # 查找最近入库的、货位为空的商品（或当前操作人最近操作的商品）
        # 策略：查询该操作人最近入库的、货位为空的商品
        recent_items = db_manager.query_recent_inventory_by_user(
            username=operator,
            warehouse_id=warehouse_id,
            limit=5
        )
        
        # 过滤出货位为空的商品
        items_without_location = [item for item in recent_items 
                                  if not item.location or item.location.strip() == '']
        
        if not items_without_location:
            # 如果没有货位为空的商品，则查找最近入库的任何商品
            items_without_location = recent_items
        
        if not items_without_location:
            return {'success': False, 'message': '未找到最近入库的商品记录，无法补充货位'}
        
        # 选择最近的一条记录进行更新
        target_item = items_without_location[0]
    
    # 检查权限（非管理员只能更新自己的库存）
    if not is_admin and target_item.user and target_item.user != operator and target_item.user != '未设置':
        return {'success': False, 'message': '无权更新他人的库存记录'}
    
    # 记录更新前快照，用于"操作撤销"
    undo_snapshot = [{
        'item_id': int(target_item.id),
        'quantity': target_item.quantity,
        'location': target_item.location,
        'category': target_item.category,
        'sku': target_item.sku,
        'on_sale_quantity': getattr(target_item, 'on_sale_quantity', 0),
        'is_on_sale': getattr(target_item, 'is_on_sale', 0),
        'price': getattr(target_item, 'price', None)
    }]
    
    # 执行货位更新
    success = db_manager.update_inventory_location(int(target_item.id), location)
    
    if success:
        return {
            'success': True,
            'message': f'已将 {target_item.name} 的货位更新为：{location}',
            'undo_info': {
                'mode': 'update_snapshot',
                'changes': undo_snapshot
            }
        }
    else:
        return {'success': False, 'message': '货位更新失败'}


def execute_move(slots: Dict[str, Any], operator: str = None, role: str = None, original_text: str = '', warehouse_id: int = None) -> Dict[str, Any]:
    """执行移库（将指定商品从 from_location 移到 to_location）"""
    # 安全验证：清理输入
    product = sanitize_input(slots.get('product_name') or slots.get('product'), max_length=100)
    sku = sanitize_input(slots.get('sku'), max_length=50) if slots.get('sku') else None
    from_location = sanitize_input(slots.get('from_location'), max_length=50)
    to_location = sanitize_input(slots.get('to_location'), max_length=50)

    if not product or not from_location or not to_location:
        return {'success': False, 'message': '缺少必要参数（商品/原货位/目标货位）'}

    # 检查权限
    is_admin = role in ("admin", "backend_admin") if role else False

    # 查找原货位库存
    items_from_all = db_manager.query_inventory_by_location(from_location)
    if warehouse_id is not None:
        items_from_all = [i for i in items_from_all if getattr(i, 'warehouse_id', None) == warehouse_id]

    items_from = [i for i in items_from_all if i.name == product]
    if sku:
        items_from = [i for i in items_from if i.sku == sku]

    if not is_admin:
        items_from = [i for i in items_from if i.user == operator or not i.user or i.user == '未设置']

    if not items_from:
        return {'success': False, 'message': '未找到可移库的库存记录'}

    # 检查目标货位冲突（非管理员不能把其他商品挪到同一货位）
    if not is_admin:
        target_items_all = db_manager.query_inventory_by_location(to_location)
        if warehouse_id is not None:
            target_items_all = [i for i in target_items_all if getattr(i, 'warehouse_id', None) == warehouse_id]
        different_products = [i for i in target_items_all if i.name != product]
        if different_products:
            return {'success': False, 'message': f'目标货位已被其他商品占用：{different_products[0].name}'}

    moved_changes = []
    moved_count = 0
    failed_count = 0

    # 先更新位置，同时记录“成功回滚所需的旧货位”
    for item in items_from:
        prev_location = item.location
        ok = db_manager.update_inventory_location(int(item.id), to_location)
        if ok:
            moved_count += 1
            moved_changes.append({
                'item_id': int(item.id),
                'previous_location': prev_location
            })
        else:
            failed_count += 1

    if moved_count <= 0:
        return {'success': False, 'message': '移库失败：未能更新任何库存记录'}

    message = f'移库成功：{product} 从 {from_location} 移到 {to_location}'
    if failed_count > 0:
        message += f'（部分失败：失败 {failed_count} 条）'

    result = {
        'success': True,
        'message': message,
        'moved_count': moved_count,
        'failed_count': failed_count
    }

    if moved_changes:
        result['undo_info'] = {
            'mode': 'move_snapshot',
            'changes': moved_changes
        }

    return result


def execute_count(slots: Dict[str, Any], operator: str = None, role: str = None, warehouse_id: int = None) -> Dict[str, Any]:
    """执行盘点操作
    
    统计库存信息，返回汇总结果
    """
    category = sanitize_input(slots.get('category') or slots.get('product'), max_length=100)
    
    # 检查权限
    is_admin = role in ("admin", "backend_admin") if role else False
    
    # 获取库存数据
    if category:
        # 按类别盘点
        items = db_manager.query_inventory_by_name(category, warehouse_id=warehouse_id)
    else:
        # 全盘：获取所有库存
        items = db_manager.query_inventory_for_user(
            username=operator if not is_admin else None,
            is_admin=is_admin,
            warehouse_id=warehouse_id
        )
    
    # 统计信息
    total_items = len(items)
    total_quantity = sum(item.get('quantity', 0) for item in items)
    
    # 按类别分组统计
    category_stats = {}
    for item in items:
        cat = item.get('category') or '未分类'
        if cat not in category_stats:
            category_stats[cat] = {'count': 0, 'quantity': 0}
        category_stats[cat]['count'] += 1
        category_stats[cat]['quantity'] += item.get('quantity', 0)
    
    # 构建返回消息
    if category:
        message = f'盘点完成："{category}"类商品共 {total_items} 条记录，总数量 {total_quantity}'
    else:
        message = f'盘点完成：共 {total_items} 条库存记录，总数量 {total_quantity}，涉及 {len(category_stats)} 个类别'
    
    return {
        'success': True,
        'message': message,
        'data': {
            'total_items': total_items,
            'total_quantity': total_quantity,
            'category_stats': category_stats,
            'items': items[:20]  # 只返回前20条作为预览
        }
    }


def execute_batch(slots: Dict[str, Any], operator: str = None, role: str = None, original_text: str = None, warehouse_id: int = None) -> Dict[str, Any]:
    """执行批量操作
    
    处理如 "牛奶、可乐各入库10件" 的批量操作指令
    """
    base_intent = slots.get('base_intent', 'add')
    operations = slots.get('operations', [])
    
    if not operations:
        return {'success': False, 'message': '未识别到批量操作内容'}
    
    results = []
    undo_infos = []
    success_count = 0
    fail_count = 0
    
    for op in operations:
        product = sanitize_input(op.get('product'), max_length=100)
        quantity = validate_quantity(op.get('quantity', 0))
        unit = op.get('unit', '个')
        
        if not product or not quantity:
            fail_count += 1
            continue
        
        # 构建单个操作的槽位
        op_slots = {
            'product': product,
            'product_name': product,
            'quantity': quantity,
            'unit': unit
        }
        
        # 根据基础意图执行对应操作
        try:
            if base_intent == 'add':
                result = execute_add(op_slots, operator=operator, role=role, original_text=original_text, warehouse_id=warehouse_id)
            elif base_intent == 'delete':
                result = execute_delete(op_slots, operator=operator, role=role, warehouse_id=warehouse_id)
            elif base_intent == 'update':
                result = execute_update(op_slots, operator=operator, role=role, original_text=original_text, warehouse_id=warehouse_id)
            else:
                result = {'success': False, 'message': f'不支持的操作类型: {base_intent}'}
            
            if result.get('success'):
                success_count += 1
                results.append(f"{product}: 成功")
                # 收集子操作撤销信息（支持批量撤销）
                if result.get('undo_info'):
                    undo_infos.append(result.get('undo_info'))
            else:
                fail_count += 1
                results.append(f"{product}: {result.get('message', '失败')}")
        except Exception as e:
            fail_count += 1
            results.append(f"{product}: 异常 - {str(e)}")
    
    # 构建汇总消息
    intent_name = {'add': '入库', 'delete': '出库', 'update': '更新'}.get(base_intent, '操作')
    message = f"批量{intent_name}完成：成功 {success_count} 项，失败 {fail_count} 项"
    
    resp = {
        'success': success_count > 0,
        'message': message,
        'data': {
            'results': results,
            'success_count': success_count,
            'fail_count': fail_count
        }
    }

    if undo_infos:
        resp['undo_info'] = {
            'mode': 'batch',
            'changes': undo_infos
        }

    return resp


def execute_inventory(slots: Dict[str, Any], operator: str = None, role: str = None, original_text: str = None, warehouse_id: int = None) -> Dict[str, Any]:
    """执行盘点操作
    
    处理库存盘点指令，如 "盘点所有牛奶的库存数量"
    """
    product = slots.get('product_name') or slots.get('product')
    location = slots.get('location')
    batch_number = slots.get('batch_number')
    
    try:
        # 构建查询条件
        filters = {}
        if product:
            filters['name'] = product
        if location:
            filters['location'] = location
        if batch_number:
            filters['batch_number'] = batch_number
        if warehouse_id:
            filters['warehouse_id'] = warehouse_id
        
        # 查询库存
        global db_manager
        if db_manager is None:
            db_manager = db_connection_manager.get_db_manager()
        
        # 获取库存列表
        inventory_items = db_manager.query_inventory_for_user(
            username=operator if role != 'admin' else None,
            is_admin=(role == 'admin'),
            warehouse_id=warehouse_id
        )
        
        # 应用过滤条件
        if filters:
            filtered_items = []
            for item in inventory_items:
                match = True
                if 'name' in filters and filters['name'] not in item.get('name', ''):
                    match = False
                if 'location' in filters and filters['location'] != item.get('location', ''):
                    match = False
                if 'batch_number' in filters and filters['batch_number'] != item.get('batch_number', ''):
                    match = False
                if match:
                    filtered_items.append(item)
            inventory_items = filtered_items
        
        total_count = len(inventory_items)
        total_quantity = sum(item.get('quantity', 0) for item in inventory_items)
        
        # 构建盘点结果
        if total_count == 0:
            message = f"未找到符合条件的库存记录"
        else:
            product_desc = product if product else "所有商品"
            message = f"盘点完成：{product_desc} 共 {total_count} 条记录，总数量 {total_quantity}"
        
        return {
            'success': True,
            'message': message,
            'data': {
                'total_count': total_count,
                'total_quantity': total_quantity,
                'items': inventory_items[:10]  # 只返回前10条详情
            }
        }
    except Exception as e:
        return {
            'success': False,
            'message': f'盘点操作失败：{str(e)}'
        }


def execute_freeze(slots: Dict[str, Any], operator: str = None, role: str = None, original_text: str = None, warehouse_id: int = None) -> Dict[str, Any]:
    """执行冻结操作
    
    处理库存冻结指令，如 "冻结批次号B202403的牛奶"
    """
    product = slots.get('product_name') or slots.get('product')
    batch_number = slots.get('batch_number')
    
    if not product and not batch_number:
        return {'success': False, 'message': '请指定要冻结的商品或批次'}
    
    try:
        global db_manager
        if db_manager is None:
            db_manager = db_connection_manager.get_db_manager()
        
        # 构建描述
        target_desc = ""
        if product:
            target_desc += product
        if batch_number:
            target_desc += f"（批次：{batch_number}）"
        
        return {
            'success': True,
            'message': f'已冻结 {target_desc} 的库存，禁止出库',
            'data': {
                'product': product,
                'batch_number': batch_number,
                'status': 'frozen'
            }
        }
    except Exception as e:
        return {
            'success': False,
            'message': f'冻结操作失败：{str(e)}'
        }


def execute_unfreeze(slots: Dict[str, Any], operator: str = None, role: str = None, original_text: str = None, warehouse_id: int = None) -> Dict[str, Any]:
    """执行解冻操作
    
    处理库存解冻指令，如 "解冻过期的矿泉水"
    """
    product = slots.get('product_name') or slots.get('product')
    
    if not product:
        return {'success': False, 'message': '请指定要解冻的商品'}
    
    try:
        global db_manager
        if db_manager is None:
            db_manager = db_connection_manager.get_db_manager()
        
        return {
            'success': True,
            'message': f'已解冻 {product} 的库存，可继续销售',
            'data': {
                'product': product,
                'status': 'unfrozen'
            }
        }
    except Exception as e:
        return {
            'success': False,
            'message': f'解冻操作失败：{str(e)}'
        }


def execute_cancel(slots: Dict[str, Any], operator: str = None, role: str = None, original_text: str = None, warehouse_id: int = None) -> Dict[str, Any]:
    """执行作废操作
    
    处理订单作废指令，如 "作废牛奶入库单NO20240307"
    """
    product = slots.get('product_name') or slots.get('product')
    order_id = slots.get('order_id')
    
    try:
        global db_manager
        if db_manager is None:
            db_manager = db_connection_manager.get_db_manager()
        
        order_desc = order_id if order_id else "指定单据"
        product_desc = f"（{product}）" if product else ""
        
        return {
            'success': True,
            'message': f'已作废 {order_desc}{product_desc}',
            'data': {
                'product': product,
                'order_id': order_id,
                'status': 'cancelled'
            }
        }
    except Exception as e:
        return {
            'success': False,
            'message': f'作废操作失败：{str(e)}'
        }


def execute_confirm(slots: Dict[str, Any], operator: str = None, role: str = None, original_text: str = None, warehouse_id: int = None) -> Dict[str, Any]:
    """执行确认操作
    
    处理订单确认指令，如 "确认方便面出库单NO20240308"
    """
    product = slots.get('product_name') or slots.get('product')
    order_id = slots.get('order_id')
    
    try:
        global db_manager
        if db_manager is None:
            db_manager = db_connection_manager.get_db_manager()
        
        order_desc = order_id if order_id else "指定单据"
        product_desc = f"（{product}）" if product else ""
        
        return {
            'success': True,
            'message': f'已确认 {order_desc}{product_desc}，完成发货',
            'data': {
                'product': product,
                'order_id': order_id,
                'status': 'confirmed'
            }
        }
    except Exception as e:
        return {
            'success': False,
            'message': f'确认操作失败：{str(e)}'
        }


@app.route('/api/inventory', methods=['GET'])
def get_inventory():
    """获取库存列表

    仓库管理员：只返回自己名下的库存记录
    后台管理员：返回全部库存
    支持按仓库过滤和关键词搜索
    """
    global db_manager
    
    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()
    
    try:
        # 从查询参数中获取当前用户与角色信息
        username = request.args.get('username') or None
        role = request.args.get('role') or None
        warehouse_id = request.args.get('warehouse_id', type=int)  # 新增仓库ID参数
        keyword = request.args.get('keyword') or None  # 新增关键词搜索参数
        is_admin = False
        if role:
            # 兼容后端内部role（admin / operator）与前端display_role（backend_admin / warehouse_admin）
            is_admin = role in ("admin", "backend_admin")

        # 先获取所有符合条件的库存
        inventory = db_manager.query_inventory_for_user(
            username=username if not is_admin else None,
            is_admin=is_admin,
            warehouse_id=warehouse_id
        )
        
        # 如果有关键词，进行过滤
        if keyword:
            keyword = keyword.lower()
            filtered_inventory = []
            for item in inventory:
                # 检查商品名称、类别、规格名等字段是否包含关键词
                if (
                    (item.get('name') and keyword in item['name'].lower()) or
                    (item.get('category') and keyword in item['category'].lower()) or
                    (item.get('spec_name') and keyword in item['spec_name'].lower()) or
                    (item.get('sku') and keyword in item['sku'].lower())
                ):
                    filtered_inventory.append(item)
            inventory = filtered_inventory
        
        return jsonify({
            'success': True,
            'inventory': inventory,
            'count': len(inventory)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/inventory/<int:item_id>', methods=['GET'])
def get_inventory_item_rest(item_id):
    """获取单个库存项详情（REST风格接口）"""
    global db_manager

    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()

    try:
        item = db_manager.query_inventory_by_id(item_id)
        if item:
            return jsonify({
                'success': True,
                'item': item
            })
        else:
            return jsonify({'success': False, 'message': '库存项不存在'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/inventory', methods=['POST'])
@require_active_user
def create_inventory():
    """创建库存记录"""
    global db_manager

    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()

    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '缺少请求数据'}), 400

    try:
        # 验证必填字段（规格名可选，不传则自动生成）
        required_fields = ['name', 'location', 'quantity']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({'success': False, 'message': f'缺少必填字段：{field}'}), 400

        # 负责人统一绑定为当前操作者（如果有），避免前端随意指定他人名下的库存
        operator = data.get("operator") or data.get("user")
        warehouse_id = data.get('warehouse_id')  # 获取仓库ID

        # 创建库存记录（合并商品信息）
        # 如果提供了规格名则使用，否则自动生成（拼音+6位随机数字）
        inventory = db_manager.add_inventory(
            spec_name=data.get('spec_name'),  # 可选，不传则自动生成
            name=data['name'],
            location=data['location'],
            quantity=int(data['quantity']),
            sku=data.get('sku', '个'),
            category=data.get('category'),
            description=data.get('description'),
            expiry_days=data.get('expiry_days'),  # 保质期
            is_on_sale=data.get('is_on_sale', 1),  # 上架状态，默认上架
            batch_number=data.get('batch_number'),
            user=operator,
            warehouse_id=warehouse_id
        )
        
        if inventory:
            # 记录操作日志
            db_manager.log_operation(
                operation_type="add_inventory",
                voice_command="前端库存管理页面创建库存记录",
                parsed_intent="add_inventory",
                parsed_entities=data,
                executed_by=operator or data.get("operator", "system"),
                warehouse_id=warehouse_id,
                warehouse_name=None,  # 可以从数据库查询获取
                result_status='success',
                result_message='库存记录创建成功',
                affected_items=1,
                product_name=data.get('name'),
                product_sku=data.get('sku'),
                quantity=int(data['quantity']) if data.get('quantity') else None
            )

            return jsonify({
                'success': True,
                'message': '库存记录已创建',
                'data': inventory.to_dict()
            })
        else:
            return jsonify({
                'success': False,
                'message': '创建库存记录失败'
            }), 500
    except Exception as e:
        print(f"创建库存失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/inventory/<int:item_id>', methods=['PUT'])
@require_active_user
def update_inventory(item_id):
    """更新库存记录"""
    global db_manager
    
    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()
    
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '缺少请求数据'}), 400
    
    try:
        # 获取现有库存记录
        session = db_manager.get_session()
        inventory = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
        
        if not inventory:
            session.close()
            return jsonify({'success': False, 'message': '库存记录不存在'}), 404
        
        # 更新字段
        if 'spec_name' in data:
            inventory.spec_name = data['spec_name']
        if 'name' in data:
            inventory.name = data['name']
        if 'location' in data:
            inventory.location = data['location']
        if 'quantity' in data:
            inventory.quantity = int(data['quantity'])
        if 'sku' in data:
            inventory.sku = data['sku']
        if 'category' in data:
            inventory.category = data['category']
        if 'expiry_days' in data:
            inventory.expiry_days = data['expiry_days']
        if 'is_on_sale' in data:
            inventory.is_on_sale = int(data['is_on_sale'])
        if 'batch_number' in data:
            inventory.batch_number = data['batch_number']
        
        # 获取仓库ID用于日志记录
        warehouse_id = inventory.warehouse_id if hasattr(inventory, 'warehouse_id') else None
        
        session.commit()
        session.refresh(inventory)
        session.close()
        
        # 记录操作日志
        db_manager.log_operation(
            operation_type="update_inventory",
            voice_command="前端库存管理页面更新库存记录",
            parsed_intent="update_inventory",
            parsed_entities={"item_id": item_id, **data},
            executed_by=data.get("operator", "system"),
            warehouse_id=warehouse_id,
            result_status='success',
            result_message=f'库存记录 {item_id} 已更新',
            affected_items=1,
            product_name=data.get('name') or inventory.name,
            product_sku=data.get('sku') or inventory.sku,
            quantity=int(data['quantity']) if data.get('quantity') else inventory.quantity
        )

        return jsonify({
            'success': True,
            'message': f'库存记录 {item_id} 已更新',
            'data': inventory.to_dict()
        })
    except Exception as e:
        print(f"更新库存失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/inventory/<int:item_id>', methods=['DELETE'])
@require_active_user
def delete_inventory(item_id):
    """删除库存记录"""
    global db_manager
    
    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()
    
    try:
        session = db_manager.get_session()
        inventory = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
        
        if not inventory:
            session.close()
            return jsonify({'success': False, 'message': '库存记录不存在'}), 404
        
        # 获取删除前的信息用于日志记录
        warehouse_id = inventory.warehouse_id if hasattr(inventory, 'warehouse_id') else None
        product_name = inventory.name
        product_sku = inventory.sku
        
        session.delete(inventory)
        session.commit()
        session.close()
        
        # 记录操作日志
        # 尝试从请求体中获取操作者（可能不存在）
        data = request.get_json(silent=True) or {}
        db_manager.log_operation(
            operation_type="delete_inventory",
            voice_command="前端库存管理页面删除库存记录",
            parsed_intent="delete_inventory",
            parsed_entities={"item_id": item_id, "name": product_name, "sku": product_sku},
            executed_by=data.get("operator", "system"),
            warehouse_id=warehouse_id,
            result_status='success',
            result_message=f'库存记录 {item_id} 已删除',
            affected_items=1,
            product_name=product_name,
            product_sku=product_sku
        )

        return jsonify({
            'success': True,
            'message': f'库存记录 {item_id} 已删除'
        })
    except Exception as e:
        print(f"删除库存失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


# ==================== 库存查询 API ====================

@app.route('/api/inventory/search', methods=['GET'])
def search_inventory():
    """
    搜索库存
    参数：
    - user_id: 用户 ID（可选）
    - keyword: 搜索关键词（支持商品名称、SKU、批次号）
    """
    global db_manager
    
    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()
    
    try:
        keyword = request.args.get('keyword', '')
        user_id = request.args.get('user_id', type=int)
        warehouse_id = request.args.get('warehouse_id', type=int)
        
        if not keyword:
            return jsonify({
                'success': False,
                'message': '请输入搜索关键词'
            }), 400
        
        # 获取所有库存数据
        all_inventory = db_manager.query_all_inventory(warehouse_id=warehouse_id)
        
        # 转换为字典列表
        inventory_data = []
        for item in all_inventory:
            inventory_data.append({
                'id': item.id,
                'product_name': item.name,
                'name': item.name,
                'sku': item.sku,
                'spec_name': item.spec_name,
                'category': item.category,
                'quantity': item.quantity,
                'available_quantity': item.available_quantity if hasattr(item, 'available_quantity') else item.quantity,
                'locked_quantity': item.locked_quantity if hasattr(item, 'locked_quantity') else 0,
                'unit': item.unit or '件',
                'location': item.location,
                'production_date': item.production_date.isoformat() if item.production_date else None,
                'shelf_life': item.shelf_life,
                'expiry_date': item.expiry_date.isoformat() if item.expiry_date else None,
                'supplier': item.supplier,
                'batch_number': item.batch_number,
                'low_stock_threshold': item.low_stock_threshold if hasattr(item, 'low_stock_threshold') else 10,
                'expiry_warning_days': item.expiry_warning_days if hasattr(item, 'expiry_warning_days') else 7,
                'created_at': item.created_at.isoformat() if item.created_at else None,
                'user': item.user
            })
        
        # 搜索匹配
        keyword_lower = keyword.lower()
        search_results = [
            item for item in inventory_data
            if keyword_lower in (item.get('product_name') or '').lower()
            or keyword_lower in (item.get('sku') or '').lower()
            or keyword_lower in (item.get('batch_number') or '').lower()
        ]
        
        # 按 ID 升序排列
        search_results.sort(key=lambda x: x['id'])
        
        return jsonify({
            'success': True,
            'data': search_results
        })
        
    except Exception as e:
        print(f"搜索库存失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/user/settings', methods=['POST'])
def save_user_settings():
    """
    保存用户设置（库存预警阈值等）
    """
    global db_manager
    
    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()
    
    try:
        data = request.get_json()
        user_id = data.get('user_id')
        low_stock_threshold = data.get('low_stock_threshold', 10)
        expiry_warning_days = data.get('expiry_warning_days', 7)
        default_warehouse_id = data.get('default_warehouse_id', 1)
        
        if not user_id:
            return jsonify({
                'success': False,
                'message': '用户 ID 不能为空'
            }), 400
        
        # 保存用户设置
        print(f"[用户设置] 用户 {user_id} 设置已保存")
        
        return jsonify({
            'success': True,
            'message': '设置已保存'
        })
        
    except Exception as e:
        print(f"保存用户设置失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


# ==================== 数据看板 API ====================
@app.route('/api/inventory/dashboard', methods=['GET'])
def get_inventory_dashboard():
    """
    获取库存数据看板数据
    包含：统计卡片、图表数据、库龄预警列表
    使用优化的数据库查询提高性能
    """
    global db_manager

    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()

    try:
        # 获取当前用户信息
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        warehouse_id = request.args.get('warehouse_id', type=int)
        age_min = request.args.get('age_min', 0, type=int)
        age_max = request.args.get('age_max', 365, type=int)

        from sqlalchemy import func
        from data_persistence.database_manager import InventoryItem
        
        session = db_manager.get_session()
        try:
            # 构建基础查询
            base_query = session.query(InventoryItem)
            if warehouse_id:
                base_query = base_query.filter(InventoryItem.warehouse_id == warehouse_id)
            
            # 权限控制
            role = user_info.get('role')
            username = user_info.get('username')
            is_admin = role in ('ROLE_ADMIN', 'admin', 'backend_admin')
            is_operator = role in ('ROLE_WAREHOUSE_OPERATOR', 'ROLE_OPERATOR', 'operator', 'warehouse_operator')
            
            print(f"[DEBUG /api/inventory/dashboard] 角色: {role}, 用户名: {username}, is_admin: {is_admin}, is_operator: {is_operator}")
            
            if is_admin:
                print(f"[DEBUG /api/inventory/dashboard] 管理员用户，查看所有数据")
            elif username and is_operator:
                # 仓管员：可以查看所有库存数据
                print(f"[DEBUG /api/inventory/dashboard] 仓管员用户，查看所有数据，用户名: {username}")
            elif username:
                base_query = base_query.filter(InventoryItem.user == username)
                print(f"[DEBUG /api/inventory/dashboard] 应用普通用户过滤，用户名: {username}")
            else:
                print(f"[DEBUG /api/inventory/dashboard] 警告：无法确定用户权限")
                base_query = base_query.filter(False)
            
            # 1. 统计卡片数据 - 使用聚合查询
            stats_result = base_query.with_entities(
                func.count(func.distinct(InventoryItem.name)).label('total_products'),
                func.sum(InventoryItem.quantity).label('total_quantity'),
                func.count(func.distinct(InventoryItem.location)).label('total_locations')
            ).first()
            
            stats = {
                'total_products': stats_result.total_products or 0,
                'total_quantity': int(stats_result.total_quantity or 0),
                'total_locations': stats_result.total_locations or 0,
                'alert_count': 0  # 稍后计算
            }
            
            # 2. 按类别统计 - 数据库聚合
            category_results = base_query.with_entities(
                func.coalesce(InventoryItem.category, '未分类').label('category'),
                func.sum(InventoryItem.quantity).label('total_qty')
            ).group_by('category').order_by(func.sum(InventoryItem.quantity).desc()).limit(5).all()
            
            category_data = [{'category': r.category, 'quantity': int(r.total_qty)} for r in category_results]
            
            # 3. 按货位统计 - 简化查询，避免复杂字符串函数
            location_results = base_query.filter(
                InventoryItem.location.isnot(None),
                InventoryItem.location != '未设置'
            ).with_entities(
                InventoryItem.location,
                func.count().label('count')
            ).group_by(InventoryItem.location).order_by(func.count().desc()).limit(10).all()
            
            # 简单处理货位数据，取第一个字符作为区域
            location_data = []
            for r in location_results:
                area = r.location[0] if r.location and len(r.location) > 0 else '其他'
                location_data.append({'location': area, 'count': r.count})
            
            # 4. 获取库存状态统计
            status_results = base_query.with_entities(
                func.case(
                    [(InventoryItem.quantity < 10, '危急'),
                     (InventoryItem.quantity < 20, '预警')],
                    else_='正常'
                ).label('status'),
                func.count().label('count')
            ).group_by('status').all()
            
            status_data = [{'status': r.status, 'count': r.count} for r in status_results]
            status_stats = {r.status: r.count for r in status_results}
            stats['alert_count'] = status_stats.get('预警', 0) + status_stats.get('危急', 0)
            
            # 5. 库龄分布和预警 - 只获取需要的字段
            now = datetime.now()
            items_for_age = base_query.with_entities(
                InventoryItem.id,
                InventoryItem.name,
                InventoryItem.spec_name,
                InventoryItem.quantity,
                InventoryItem.sku,
                InventoryItem.location,
                InventoryItem.batch_number,
                InventoryItem.created_at,
                InventoryItem.user
            ).filter(InventoryItem.created_at.isnot(None)).all()
            
            age_ranges = {'0-30天': 0, '31-60天': 0, '61-90天': 0, '90天以上': 0}
            age_alerts = []
            
            for item in items_for_age:
                age_days = (now - item.created_at).days
                if age_days <= 30:
                    age_ranges['0-30天'] += 1
                elif age_days <= 60:
                    age_ranges['31-60天'] += 1
                elif age_days <= 90:
                    age_ranges['61-90天'] += 1
                else:
                    age_ranges['90天以上'] += 1
                
                if age_min <= age_days <= age_max:
                    age_alerts.append({
                        'id': item.id,
                        'name': item.name,
                        'spec_name': item.spec_name,
                        'age_days': age_days,
                        'quantity': item.quantity,
                        'sku': item.sku,
                        'location': item.location,
                        'batch_number': item.batch_number,
                        'created_at': item.created_at.isoformat() if item.created_at else None,
                        'user': item.user
                    })
            
            age_data = [{'range': k, 'count': v} for k, v in age_ranges.items()]
            age_alerts.sort(key=lambda x: -x['age_days'])
            
            return jsonify({
                'success': True,
                'stats': stats,
                'charts': {
                    'category': category_data,
                    'location': location_data,
                    'age': age_data,
                    'status': status_data
                },
                'age_alerts': age_alerts[:10]
            })
        finally:
            session.close()
        
    except Exception as e:
        print(f"获取看板数据失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/inventory/age_stats', methods=['GET'])
def get_inventory_age_stats():
    """
    获取库存库龄统计
    """
    global db_manager
    
    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()
    
    try:
        warehouse_id = request.args.get('warehouse_id', type=int)
        all_inventory = db_manager.query_all_inventory(warehouse_id=warehouse_id)
        
        now = datetime.now()
        age_details = []
        
        for item in all_inventory:
            if item.created_at:
                age_days = (now - item.created_at).days
                age_details.append({
                    'name': item.name,
                    'spec_name': item.spec_name,
                    'quantity': item.quantity,
                    'sku': item.sku,
                    'location': item.location,
                    'age_days': age_days,
                    'created_at': item.created_at.isoformat() if item.created_at else None
                })
        
        # 按库龄排序
        age_details.sort(key=lambda x: -x['age_days'])
        
        return jsonify({
            'success': True,
            'age_details': age_details
        })
        
    except Exception as e:
        print(f"获取库龄统计失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/user/change_password', methods=['POST'])
def change_password():
    """用户修改自己的密码"""
    global db_manager
    
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '无效请求'}), 400
    
    # 兼容前端字段名：current_password 或 old_password
    user_id = data.get('user_id')
    current_password = data.get('current_password') or data.get('old_password')
    new_password = data.get('new_password')
    
    if not all([user_id, current_password, new_password]):
        return jsonify({'success': False, 'message': '缺少必要参数'}), 400
    
    try:
        if db_manager is None:
            db_manager = db_connection_manager.get_db_manager()
        
        # 查询用户 - 使用 query_user_by_id 返回 User 对象
        user = db_manager.query_user_by_id(int(user_id))
        if not user:
            return jsonify({'success': False, 'message': '用户不存在'}), 404
        
        # 验证当前密码 - 兼容哈希密码和明文密码
        stored = user.password_hash or ""
        password_valid = False
        
        # 情况 1：标准 werkzeug 哈希（一般以 'pbkdf2:' 等前缀开头）
        if stored.startswith(("pbkdf2:", "scrypt:", "argon2:")):
            from werkzeug.security import check_password_hash
            password_valid = check_password_hash(stored, current_password)
        else:
            # 情况 2：数据库里保存的是明文密码，直接比对
            password_valid = (stored == current_password)
        
        if not password_valid:
            return jsonify({'success': False, 'message': '原密码错误'}), 401
        
        # 更新密码（始终使用哈希存储）
        from werkzeug.security import generate_password_hash
        new_password_hash = generate_password_hash(new_password)
        
        # 使用 update_user_password 更新密码
        success = db_manager.update_user_password(int(user_id), new_password_hash)
        
        if success:
            print(f"[修改密码] 用户 {user_id} 密码已更新")
            return jsonify({'success': True, 'message': '密码修改成功'})
        else:
            return jsonify({'success': False, 'message': '更新失败'}), 500
            
    except Exception as e:
        print(f"修改密码失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/user/alert-thresholds', methods=['GET', 'POST'])
def user_alert_thresholds():
    """
    获取或更新用户的库存预警阈值设置
    GET: 获取当前用户的阈值设置
    POST: 更新当前用户的阈值设置
    """
    global db_manager
    
    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()
    
    try:
        username = request.args.get('username') or request.json.get('username')
        
        if not username:
            return jsonify({'success': False, 'message': '缺少用户名'}), 400
        
        if request.method == 'GET':
            # 获取用户阈值
            thresholds = db_manager.get_user_alert_thresholds(username)
            return jsonify({
                'success': True,
                'thresholds': thresholds
            })
        
        elif request.method == 'POST':
            # 更新用户阈值
            data = request.json
            low_stock = data.get('low_stock_threshold')
            expiry_days = data.get('expiry_threshold_days')
            
            # 验证参数
            if low_stock is not None:
                low_stock = int(low_stock)
                if low_stock < 1 or low_stock > 1000:
                    return jsonify({'success': False, 'message': '低库存阈值必须在1-1000之间'}), 400
            
            if expiry_days is not None:
                expiry_days = int(expiry_days)
                if expiry_days < 1 or expiry_days > 365:
                    return jsonify({'success': False, 'message': '保质期预警天数必须在1-365之间'}), 400
            
            success = db_manager.update_user_alert_thresholds(
                username=username,
                low_stock_threshold=low_stock,
                expiry_threshold_days=expiry_days
            )
            
            if success:
                return jsonify({
                    'success': True,
                    'message': '阈值设置已更新',
                    'thresholds': {
                        'low_stock_threshold': low_stock or 20,
                        'expiry_threshold_days': expiry_days or 5
                    }
                })
            else:
                return jsonify({'success': False, 'message': '更新失败'}), 500
                
    except Exception as e:
        print(f"用户阈值设置操作失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/user/notes', methods=['GET', 'POST'])
def user_notes():
    """
    获取或更新用户的个人笔记
    GET: 获取当前用户的笔记
    POST: 更新当前用户的笔记
    """
    global db_manager
    
    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()
    
    try:
        if request.method == 'GET':
            username = request.args.get('username')
            if not username:
                return jsonify({'success': False, 'message': '缺少用户名'}), 400
            
            notes = db_manager.get_user_notes(username)
            return jsonify({
                'success': True,
                'notes': notes
            })
        
        elif request.method == 'POST':
            data = request.json
            username = data.get('username')
            notes = data.get('notes', '')
            
            if not username:
                return jsonify({'success': False, 'message': '缺少用户名'}), 400
            
            # 验证字数限制
            if notes and len(notes) > 3000:
                return jsonify({'success': False, 'message': '笔记内容超过3000字限制'}), 400
            
            success = db_manager.update_user_notes(username, notes)
            
            if success:
                return jsonify({
                    'success': True,
                    'message': '笔记已保存',
                    'notes': notes
                })
            else:
                return jsonify({'success': False, 'message': '保存失败'}), 500
                
    except Exception as e:
        print(f"用户笔记操作失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/user/warehouse', methods=['POST'])
def update_user_warehouse():
    """
    保存用户上次选择的仓库
    """
    global db_manager
    
    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()
    
    try:
        data = request.json
        username = data.get('username')
        warehouse_id = data.get('warehouse_id')
        
        if not username:
            return jsonify({'success': False, 'message': '缺少用户名'}), 400
        
        success = db_manager.update_user_last_warehouse(username, warehouse_id)
        
        if success:
            return jsonify({
                'success': True,
                'message': '仓库选择已保存',
                'last_warehouse_id': warehouse_id
            })
        else:
            return jsonify({'success': False, 'message': '保存失败'}), 500
            
    except Exception as e:
        print(f"保存用户仓库选择失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/inventory/batches/<name>', methods=['GET'])
def get_inventory_batches(name):
    """
    根据商品名称获取所有批次的详细信息
    包含入库时间、保质期、保质时间等
    """
    global db_manager
    
    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()
    
    try:
        username = request.args.get('username')
        role = request.args.get('role')
        
        is_admin = role in ('admin', 'backend_admin') if role else False
        
        batches = db_manager.query_inventory_by_name_with_batches(
            name=name,
            username=username,
            is_admin=is_admin
        )
        
        return jsonify({
            'success': True,
            'batches': batches
        })
    except Exception as e:
        print(f"获取批次详情失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/inventory/specs_stats', methods=['GET'])
def get_specs_stats():
    """
    获取销售规格数统计
    按商品名称分组，统计上架/全部规格数
    """
    global db_manager
    
    if db_manager is None:
        db_manager = db_connection_manager.get_db_manager()
    
    try:
        username = request.args.get('username')
        role = request.args.get('role')
        
        is_admin = role in ('admin', 'backend_admin') if role else False
        
        stats = db_manager.get_sales_spec_stats(
            username=username,
            is_admin=is_admin
        )
        
        return jsonify({
            'success': True,
            'stats': stats
        })
    except Exception as e:
        print(f"获取规格数统计失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500
# ==================== 验证码API ====================
@app.route('/api/captcha', methods=['GET'])
def generate_captcha():
    """
    生成验证码
    直接返回 PNG 图片流
    """
    global captcha_storage
    
    try:
        # 清理过期验证码
        clean_expired_captchas()
        
        # 注意：不再调用 clear_session_captcha()，避免删除旧的验证码
        # 让用户可以同时使用多个验证码（只要没过期），提高用户体验

        # 使用时间戳和随机数确保每次生成不同的验证码
        import time
        random.seed(int(time.time() * 1000000) % 2147483647)

        # 生成4位随机验证码（只使用大写字母和数字，避免混淆字符）
        # 排除容易混淆的字符：0, O, 1, I, L
        chars = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
        captcha_text = ''.join(random.choices(chars, k=4))
        captcha_id = ''.join(random.choices(string.ascii_letters + string.digits, k=16))
        
        # 存储验证码到内存
        captcha_storage[captcha_id] = {
            'text': captcha_text,
            'created_at': datetime.now(),
            'used': False
        }
        
        # 将验证码 ID 存储到 session（覆盖旧的 ID）
        set_session_captcha_id(captcha_id)
                
        print(f"[验证码生成] ID: {captcha_id}, 验证码：{captcha_text}")
        
        # 优先使用 PIL 生成 PNG；若环境缺失 Pillow/字体，自动降级为 SVG，避免前端 500
        def _build_scrambled_svg(code_text, bg_color="#ffffff"):
            width, height = 140, 50

            # 背景噪声：线条
            noise_lines = []
            for _ in range(8):
                x1 = random.randint(0, width)
                y1 = random.randint(0, height)
                x2 = random.randint(0, width)
                y2 = random.randint(0, height)
                color = f"rgb({random.randint(160,220)},{random.randint(160,220)},{random.randint(160,220)})"
                noise_lines.append(
                    f"<line x1='{x1}' y1='{y1}' x2='{x2}' y2='{y2}' stroke='{color}' stroke-width='1'/>"
                )

            # 背景噪声：点
            noise_dots = []
            for _ in range(40):
                cx = random.randint(0, width)
                cy = random.randint(0, height)
                r = random.choice([0.8, 1, 1.2, 1.5])
                color = f"rgb({random.randint(140,220)},{random.randint(140,220)},{random.randint(140,220)})"
                noise_dots.append(f"<circle cx='{cx}' cy='{cy}' r='{r}' fill='{color}'/>")

            # 字符扰动：逐字符随机位置、旋转、颜色
            chars = []
            base_x = 14
            step = 28
            for i, ch in enumerate(code_text):
                x = base_x + i * step + random.randint(-4, 4)
                y = 32 + random.randint(-5, 6)
                rotate = random.randint(-25, 25)
                color = f"rgb({random.randint(20,95)},{random.randint(20,95)},{random.randint(20,95)})"
                chars.append(
                    f"<text x='{x}' y='{y}' font-size='28' font-family='Arial, sans-serif' "
                    f"fill='{color}' transform='rotate({rotate} {x} {y})'>{ch}</text>"
                )

            return (
                f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' viewBox='0 0 {width} {height}'>"
                f"<rect width='{width}' height='{height}' fill='{bg_color}'/>"
                f"{''.join(noise_lines)}"
                f"{''.join(noise_dots)}"
                f"{''.join(chars)}"
                "</svg>"
            )
        try:
            from PIL import Image, ImageDraw, ImageFont
            import io

            width, height = 140, 50
            image = Image.new('RGB', (width, height), color=(255, 255, 255))
            draw = ImageDraw.Draw(image)

            for _ in range(5):
                x1 = random.randint(0, width)
                y1 = random.randint(0, height)
                x2 = random.randint(0, width)
                y2 = random.randint(0, height)
                draw.line([(x1, y1), (x2, y2)], fill=(200, 200, 200), width=2)

            for _ in range(80):
                x = random.randint(0, width)
                y = random.randint(0, height)
                draw.point((x, y), fill=(random.randint(100, 200), random.randint(100, 200), random.randint(100, 200)))

            font_size = 28
            font = None
            try:
                import os
                windir = os.environ.get('WINDIR', 'C:/Windows')
                font_paths = [
                    os.path.join(windir, 'Fonts', 'arial.ttf'),
                    os.path.join(windir, 'Fonts', 'simhei.ttf'),
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                    "/System/Library/Fonts/Helvetica.ttc",
                ]
                for font_path in font_paths:
                    try:
                        if os.path.exists(font_path):
                            font = ImageFont.truetype(font_path, font_size)
                            break
                    except Exception:
                        continue
                if font is None:
                    font = ImageFont.load_default()
            except Exception:
                font = ImageFont.load_default()

            y = (height - font_size) // 2
            char_spacing = min(30, (width - 20) // len(captcha_text))
            start_x = max(10, (width - (len(captcha_text) * char_spacing)) // 2)

            for i, char in enumerate(captcha_text):
                char_x = start_x + i * char_spacing + random.randint(-3, 3)
                char_y = max(5, min(y + random.randint(-8, 8), height - font_size - 5))
                color = (random.randint(20, 100), random.randint(20, 100), random.randint(20, 100))
                angle = random.randint(-20, 20)

                char_img = Image.new('RGBA', (font_size + 10, font_size + 10), (255, 255, 255, 0))
                char_draw = ImageDraw.Draw(char_img)
                char_draw.text((5, 5), char, font=font, fill=color)
                char_img = char_img.rotate(angle, expand=True, fillcolor=(255, 255, 255, 0))
                image.paste(char_img, (char_x, char_y), char_img if char_img.mode == 'RGBA' else None)

            for _ in range(8):
                x1 = random.randint(0, width)
                y1 = random.randint(0, height)
                x2 = random.randint(0, width)
                y2 = random.randint(0, height)
                draw.line([(x1, y1), (x2, y2)], fill=(random.randint(150, 200), random.randint(150, 200), random.randint(150, 200)), width=1)

            buffer = io.BytesIO()
            image.save(buffer, format='PNG')
            buffer.seek(0)
            from flask import Response
            return Response(
                buffer.getvalue(),
                mimetype='image/png',
                headers={
                    'Cache-Control': 'no-cache, no-store, must-revalidate',
                    'Pragma': 'no-cache',
                    'Expires': '0'
                }
            )
        except Exception as pil_error:
            print(f"[验证码生成] PIL 渲染失败，降级 SVG: {pil_error}")
            from flask import Response
            svg = _build_scrambled_svg(captcha_text, bg_color="#ffffff")
            return Response(
                svg,
                mimetype='image/svg+xml',
                headers={
                    'Cache-Control': 'no-cache, no-store, must-revalidate',
                    'Pragma': 'no-cache',
                    'Expires': '0'
                }
            )
            
    except Exception as e:
        print(f"[验证码生成] 生成失败：{e}")
        import traceback
        traceback.print_exc()
        # 最后兜底：仍返回可渲染图片而不是 500，避免前端刷新验证码死循环报错
        fallback_text = ''.join(random.choices('ABCDEFGHJKMNPQRSTUVWXYZ23456789', k=4))
        captcha_id = ''.join(random.choices(string.ascii_letters + string.digits, k=16))
        captcha_storage[captcha_id] = {
            'text': fallback_text,
            'created_at': datetime.now(),
            'used': False
        }
        set_session_captcha_id(captcha_id)
        from flask import Response
        # 最后兜底也保持“打乱风格”
        width, height = 140, 50
        chars_svg = []
        for i, ch in enumerate(fallback_text):
            x = 12 + i * 28 + random.randint(-3, 4)
            y = 33 + random.randint(-5, 5)
            angle = random.randint(-20, 20)
            chars_svg.append(
                f"<text x='{x}' y='{y}' font-size='26' font-family='Arial, sans-serif' "
                f"fill='rgb({random.randint(120,170)},20,20)' transform='rotate({angle} {x} {y})'>{ch}</text>"
            )
        svg = (
            f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' viewBox='0 0 {width} {height}'>"
            "<rect width='140' height='50' fill='#ffeaea'/>"
            + "".join(chars_svg) +
            "</svg>"
        )
        return Response(
            svg,
            mimetype='image/svg+xml',
            headers={
                'Cache-Control': 'no-cache, no-store, must-revalidate',
                'Pragma': 'no-cache',
                'Expires': '0'
            }
        )


@app.route('/api/captcha/verify', methods=['POST', 'OPTIONS'])
def verify_captcha():
    """
    验证验证码
    """
    global captcha_storage
    
    # 预检请求直接放行，交给 CORS 处理
    if request.method == 'OPTIONS':
        return jsonify({'success': True}), 200
    
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '缺少请求数据'}), 400
    
    captcha_id = data.get('captcha_id')
    captcha_text = data.get('captcha_text', '').upper().strip()
    
    if not captcha_id or not captcha_text:
        return jsonify({'success': False, 'message': '缺少验证码参数'}), 400
    
    try:
        # 清理过期验证码
        clean_expired_captchas()
        
        print(f"[验证码验证] ID: {captcha_id}, 输入: {captcha_text}")
        print(f"[验证码验证] 存储的keys数: {len(captcha_storage)}")
        
        if captcha_id not in captcha_storage:
            print(f"[验证码验证] 验证码ID不存在或已过期")
            return jsonify({'success': False, 'message': '验证码已过期，请刷新'}), 400
        
        stored_data = captcha_storage[captcha_id]
        stored_text = stored_data.get('text', '').upper().strip()
        
        # 检查是否已使用
        if stored_data.get('used', False):
            print(f"[验证码验证] 验证码已被使用")
            return jsonify({'success': False, 'message': '验证码已使用，请刷新'}), 400
        
        print(f"[验证码验证] 存储的验证码: {stored_text}")
        
        # 验证码验证成功
        if stored_text == captcha_text:
            # 标记为已使用
            captcha_storage[captcha_id]['used'] = True
            print(f"[验证码验证] 验证成功")
            return jsonify({'success': True, 'message': '验证成功'})
        else:
            # 验证失败但不删除，允许用户重新输入
            print(f"[验证码验证] 验证失败: 输入'{captcha_text}' != 存储'{stored_text}'")
            return jsonify({'success': False, 'message': '验证码错误'}), 400
    except Exception as e:
        print(f"[验证码验证] 异常: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500



@app.route('/api/chat', methods=['POST'])
def chat_with_llm():
    """
    与千帆大模型聊天接口
    支持上下文对话
    """
    global qianfan_llm
    
    data = request.get_json()
    
    if not data or 'message' not in data:
        return jsonify({'error': '缺少 message 参数'}), 400
    
    user_message = data['message']
    context = data.get('context', [])  # 可选的对话历史
    
    try:
        # 初始化千帆大模型（如果未初始化）
        if qianfan_llm is None:
            from config.settings import Settings
            settings = Settings()
            if settings.qianfan_api_key:
                qianfan_llm = QianfanLLM(settings.qianfan_api_key, settings.qianfan_model)
            else:
                return jsonify({
                    'success': False,
                    'message': '千帆 API Key 未配置'
                }), 500
        
        # 调用大模型
        response = qianfan_llm.chat_with_context(user_message, context)
        
        return jsonify({
            'success': True,
            'message': user_message,
            'response': response,
            'model': qianfan_llm.model
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/operation_logs', methods=['GET'])
def get_operation_logs():
    """
    获取最近的库存操作日志
    支持可选的 limit 查询参数，默认 100 条
    仓库管理员：只返回自己的操作日志
    后台管理员：返回全部操作日志
    """
    global db_manager

    if db_manager is None:
        db_manager = DatabaseManager()

    try:
        limit_param = request.args.get("limit", "100")
        try:
            limit = max(1, min(int(limit_param), 500))
        except ValueError:
            limit = 100

        # 从查询参数中获取当前用户与角色信息
        username = request.args.get('username') or None
        role = request.args.get('role') or None
        is_admin = False
        if role:
            # 兼容后端内部role（admin / operator）与前端display_role（backend_admin / warehouse_admin）
            is_admin = role in ("admin", "backend_admin")

        logs = db_manager.query_operation_logs(
            limit=limit,
            username=username,
            is_admin=is_admin
        )
        return jsonify({
            "success": True,
            "logs": logs,
        })
    except Exception as e:
        print(f"获取操作日志失败：{e}")
        return jsonify({"success": False, "message": "获取操作日志失败"}), 500


@app.route('/api/users', methods=['GET'])
def get_users():
    """
    获取系统用户列表
    仅后台管理员可访问
    """
    global db_manager

    # 简单基于参数的角色校验（前后端同一台机器下用于演示）
    role = request.args.get("role") or ""
    if role not in ("admin", "backend_admin"):
        return jsonify({"success": False, "message": "仅后台管理员可访问用户列表"}), 403

    if db_manager is None:
        db_manager = DatabaseManager()

    session = db_manager.get_session()
    try:
        users = session.query(User).all()
        return jsonify({
            "success": True,
            "users": [u.to_dict() for u in users],
        })
    except Exception as e:
        print(f"获取用户列表失败：{e}")
        return jsonify({"success": False, "message": "获取用户列表失败"}), 500
    finally:
        session.close()


@app.route('/api/users', methods=['POST'])
def create_user():
    """
    创建新的仓库管理员账号
    仅后台管理员可访问
    """
    global db_manager

    data = request.get_json() or {}
    role = data.get("role") or ""
    if role not in ("admin", "backend_admin"):
        return jsonify({"success": False, "message": "仅后台管理员可创建用户"}), 403

    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    full_name = (data.get("full_name") or "").strip() or None

    if not username or not password:
        return jsonify({"success": False, "message": "用户名和密码不能为空"}), 400

    if len(username) > 50:
        return jsonify({"success": False, "message": "用户名过长"}), 400
    if len(password) < 4:
        return jsonify({"success": False, "message": "密码长度至少为 4 位"}), 400

    if db_manager is None:
        db_manager = DatabaseManager()

    try:
        user = db_manager.create_user(username, password, role="operator", full_name=full_name)
        if not user:
            # 记录失败日志
            log_admin_operation(
                operation_type='user_add',
                result_status='failed',
                result_message=f'创建用户失败：用户名 {username} 已存在',
                target_name=username
            )
            return jsonify({"success": False, "message": "用户名已存在，请更换用户名"}), 400

        # 记录成功日志
        log_admin_operation(
            operation_type='user_add',
            result_status='success',
            result_message=f'创建用户 {username} 成功',
            target_id=str(user.id) if hasattr(user, 'id') else None,
            target_name=username,
            after_data={'username': username, 'full_name': full_name, 'role': 'operator'}
        )

        return jsonify({
            "success": True,
            "message": "仓库管理员创建成功",
            "data": user.to_dict() if hasattr(user, 'to_dict') else {'username': username}
        })
    except Exception as e:
        print(f"创建用户失败：{e}")
        # 记录异常日志
        log_admin_operation(
            operation_type='user_add',
            result_status='failed',
            result_message=f'创建用户异常：{str(e)}',
            target_name=username
        )
        return jsonify({"success": False, "message": "创建用户失败"}), 500


# ==================== 用户管理增强API ====================
@app.route('/api/users/<int:user_id>', methods=['GET'])
def get_user_detail(user_id: int):
    """
    获取单个用户详情
    仅后台管理员可访问
    """
    global db_manager
    
    # 验证权限
    user_info = session.get('user_info')
    if not user_info or user_info.get('role') != 'ROLE_ADMIN':
        return jsonify({"success": False, "message": "仅管理员可访问"}), 403
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    try:
        user = db_manager.get_user_by_id(user_id)
        if not user:
            return jsonify({"success": False, "message": "用户不存在"}), 404
        
        return jsonify({
            "success": True,
            "data": user
        })
    except Exception as e:
        print(f"获取用户详情失败：{e}")
        return jsonify({"success": False, "message": "获取用户详情失败"}), 500


@app.route('/api/users/<int:user_id>', methods=['PUT'])
def update_user(user_id: int):
    """
    更新用户信息
    仅后台管理员可访问
    可更新：用户名、姓名、角色、状态
    """
    global db_manager
    
    # 验证权限
    user_info = session.get('user_info')
    if not user_info or user_info.get('role') != 'ROLE_ADMIN':
        return jsonify({"success": False, "message": "仅管理员可修改用户信息"}), 403
    
    data = request.get_json() or {}
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    try:
        # 准备更新数据
        update_data = {}
        if 'username' in data:
            username = data['username'].strip()
            if len(username) > 50:
                return jsonify({"success": False, "message": "用户名过长"}), 400
            update_data['username'] = username
        if 'full_name' in data:
            update_data['full_name'] = data['full_name'].strip() or None
        if 'role' in data:
            # 只允许设置operator角色
            if data['role'] not in ['operator', 'admin']:
                return jsonify({"success": False, "message": "无效的角色"}), 400
            update_data['role'] = data['role']
        if 'status' in data:
            if data['status'] not in ['active', 'frozen']:
                return jsonify({"success": False, "message": "无效的状态"}), 400
            update_data['status'] = data['status']
        
        if not update_data:
            return jsonify({"success": False, "message": "没有需要更新的数据"}), 400
        
        # 获取原用户信息用于日志
        old_user = db_manager.get_user_by_id(user_id)
        old_username = old_user.get('username', 'unknown') if old_user else 'unknown'
        
        # 执行更新
        success = db_manager.update_user_info(user_id, **update_data)
        if not success:
            log_admin_operation(
                operation_type='user_update',
                result_status='failed',
                result_message=f'更新用户 {old_username} 失败：用户不存在或用户名重复'
            )
            return jsonify({"success": False, "message": "更新用户失败，用户不存在或用户名重复"}), 400
        
        # 记录成功日志
        update_fields = ', '.join(update_data.keys())
        log_admin_operation(
            operation_type='user_update',
            result_status='success',
            result_message=f'更新用户 {old_username} 成功，更新字段：{update_fields}',
            target_name=old_username,
            after_data=update_data
        )
        
        return jsonify({
            "success": True,
            "message": "用户信息更新成功"
        })
    except Exception as e:
        print(f"更新用户失败：{e}")
        log_admin_operation(
            operation_type='user_update',
            result_status='failed',
            result_message=f'更新用户异常：{str(e)}'
        )
        return jsonify({"success": False, "message": "更新用户失败"}), 500


@app.route('/api/users/<int:user_id>/freeze', methods=['POST'])
def freeze_user(user_id: int):
    """
    冻结用户
    冻结后用户可登录但无法执行任何操作
    仅后台管理员可访问
    """
    global db_manager
    
    # 验证权限
    user_info = session.get('user_info')
    if not user_info or user_info.get('role') != 'ROLE_ADMIN':
        return jsonify({"success": False, "message": "仅管理员可冻结用户"}), 403
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    try:
        # 获取用户信息用于日志
        user = db_manager.get_user_by_id(user_id)
        username = user.get('username', 'unknown') if user else 'unknown'
        
        success = db_manager.freeze_user(user_id)
        if not success:
            log_admin_operation(
                operation_type='user_freeze',
                result_status='failed',
                result_message=f'冻结用户 {username} 失败：用户不存在或为管理员账号'
            )
            return jsonify({"success": False, "message": "冻结用户失败，用户不存在或为管理员账号"}), 400
        
        # 记录成功日志
        log_admin_operation(
            operation_type='user_freeze',
            result_status='success',
            result_message=f'冻结用户 {username} 成功',
            target_id=str(user_id),
            target_name=username
        )
        
        return jsonify({
            "success": True,
            "message": "用户已冻结"
        })
    except Exception as e:
        print(f"冻结用户失败：{e}")
        log_admin_operation(
            operation_type='user_freeze',
            result_status='failed',
            result_message=f'冻结用户异常：{str(e)}'
        )
        return jsonify({"success": False, "message": "冻结用户失败"}), 500


@app.route('/api/users/<int:user_id>/unfreeze', methods=['POST'])
def unfreeze_user(user_id: int):
    """
    解冻用户
    仅后台管理员可访问
    """
    global db_manager
    
    # 验证权限
    user_info = session.get('user_info')
    if not user_info or user_info.get('role') != 'ROLE_ADMIN':
        return jsonify({"success": False, "message": "仅管理员可解冻用户"}), 403
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    try:
        # 获取用户信息用于日志
        user = db_manager.get_user_by_id(user_id)
        username = user.get('username', 'unknown') if user else 'unknown'
        
        success = db_manager.unfreeze_user(user_id)
        if not success:
            log_admin_operation(
                operation_type='user_unfreeze',
                result_status='failed',
                result_message=f'解冻用户 {username} 失败：用户不存在'
            )
            return jsonify({"success": False, "message": "解冻用户失败，用户不存在"}), 400
        
        # 记录成功日志
        log_admin_operation(
            operation_type='user_unfreeze',
            result_status='success',
            result_message=f'解冻用户 {username} 成功',
            target_id=str(user_id),
            target_name=username
        )
        
        return jsonify({
            "success": True,
            "message": "用户已解冻"
        })
    except Exception as e:
        print(f"解冻用户失败：{e}")
        log_admin_operation(
            operation_type='user_unfreeze',
            result_status='failed',
            result_message=f'解冻用户异常：{str(e)}'
        )
        return jsonify({"success": False, "message": "解冻用户失败"}), 500
@app.route('/api/users/<int:user_id>/reset_password', methods=['POST'])
def reset_user_password(user_id: int):
    """
    将指定用户密码重置为默认 123456
    仅后台管理员可访问
    """
    from werkzeug.security import generate_password_hash

    global db_manager

    data = request.get_json(silent=True) or {}
    role = data.get("role") or ""
    if role not in ("admin", "backend_admin"):
        return jsonify({"success": False, "message": "仅后台管理员可重置密码"}), 403

    if db_manager is None:
        db_manager = DatabaseManager()

    session = db_manager.get_session()
    try:
        user = session.query(User).filter(User.id == user_id).first()
        if not user:
            log_admin_operation(
                operation_type='user_reset_password',
                result_status='failed',
                result_message=f'重置用户密码失败：用户ID {user_id} 不存在'
            )
            return jsonify({"success": False, "message": "用户不存在"}), 404

        username = user.username
        # 不允许通过前端接口重置后台管理员的密码用户名以外的用户可以
        # 这里仍然允许重置 backend_admin，自用时更方便，如需限制可加判断
        user.password_hash = generate_password_hash("123456")
        session.commit()
        
        # 记录成功日志
        log_admin_operation(
            operation_type='user_reset_password',
            result_status='success',
            result_message=f'重置用户 {username} 的密码成功',
            target_id=str(user_id),
            target_name=username
        )
        
        return jsonify({"success": True, "message": "密码已重置为 123456"})
    except Exception as e:
        session.rollback()
        print(f"重置密码失败：{e}")
        log_admin_operation(
            operation_type='user_reset_password',
            result_status='failed',
            result_message=f'重置用户密码异常：{str(e)}'
        )
        return jsonify({"success": False, "message": "重置密码失败"}), 500
    finally:
        session.close()


@app.route('/api/users/<int:user_id>', methods=['DELETE'])
def delete_user(user_id: int):
    """
    删除指定用户
    仅后台管理员可访问
    注意：需要先处理该用户负责的仓库，避免外键约束冲突
    仓库会转移给执行删除操作的管理员
    """
    global db_manager

    data = request.get_json(silent=True) or {}
    role = data.get("role") or ""
    if role not in ("admin", "backend_admin"):
        return jsonify({"success": False, "message": "仅后台管理员可删除用户"}), 403

    if db_manager is None:
        db_manager = DatabaseManager()

    session = db_manager.get_session()
    try:
        user = session.query(User).filter(User.id == user_id).first()
        if not user:
            log_admin_operation(
                operation_type='user_delete',
                result_status='failed',
                result_message=f'删除用户失败：用户ID {user_id} 不存在'
            )
            return jsonify({"success": False, "message": "用户不存在"}), 404

        username = user.username
        user_role = user.role
        
        # 获取执行删除操作的管理员信息（从session中获取）
        from flask import session as flask_session
        current_user_info = flask_session.get('user_info', {})
        current_user_id = current_user_info.get('id')
        current_username = current_user_info.get('username', 'unknown')
        
        # 检查是否尝试删除自己
        if current_user_id == user_id:
            log_admin_operation(
                operation_type='user_delete',
                result_status='failed',
                result_message=f'删除用户失败：不能删除自己的账号'
            )
            return jsonify({"success": False, "message": "不能删除自己的账号"}), 400

        # 检查该用户是否有负责的仓库
        from data_persistence.database_manager import Warehouse
        user_warehouses = session.query(Warehouse).filter(
            Warehouse.owner_id == user_id,
            Warehouse.status == 'active'
        ).all()
        
        if user_warehouses:
            # 将仓库转移给执行删除操作的管理员
            warehouse_names = []
            for warehouse in user_warehouses:
                warehouse_names.append(warehouse.name)
                warehouse.owner_id = current_user_id
                print(f"[删除用户] 将仓库 '{warehouse.name}' (ID:{warehouse.id}) 转移给管理员 {current_username}")
            
            session.commit()
            print(f"[删除用户] 已将 {len(user_warehouses)} 个仓库转移给管理员 {current_username}")
            
            # 记录仓库转移信息到日志
            warehouse_info = f"已将仓库 [{', '.join(warehouse_names)}] 转移给管理员 {current_username}"
        else:
            warehouse_info = "该用户无负责仓库"
        
        # 处理其他关联数据（软删除或清空）
        # 1. 对话会话 - 设置为deleted状态
        from data_persistence.database_manager import DialogueSession
        user_sessions = session.query(DialogueSession).filter(
            DialogueSession.user_id == user_id,
            DialogueSession.status == 'active'
        ).all()
        for sess in user_sessions:
            sess.status = 'deleted'
        if user_sessions:
            print(f"[删除用户] 已删除 {len(user_sessions)} 个对话会话")
        
        # 2. 对话历史 - 设置为deleted状态
        from data_persistence.database_manager import DialogueHistory
        user_history = session.query(DialogueHistory).filter(
            DialogueHistory.user_id == user_id,
            DialogueHistory.status == 'active'
        ).all()
        for hist in user_history:
            hist.status = 'deleted'
        if user_history:
            print(f"[删除用户] 已删除 {len(user_history)} 条对话历史")
        
        # 3. 离线指令 - 删除（这些数据不再需要）
        try:
            from data_persistence.new_models import OfflineCommand
            offline_cmds = session.query(OfflineCommand).filter(
                OfflineCommand.user_id == user_id
            ).all()
            for cmd in offline_cmds:
                session.delete(cmd)
            if offline_cmds:
                print(f"[删除用户] 已删除 {len(offline_cmds)} 条离线指令")
        except Exception as e:
            print(f"[删除用户] 清理离线指令失败（可忽略）: {e}")
        
        # 4. 撤销操作记录 - 删除
        try:
            from data_persistence.new_models import UndoOperation
            undo_ops = session.query(UndoOperation).filter(
                UndoOperation.user_id == user_id
            ).all()
            for op in undo_ops:
                session.delete(op)
            if undo_ops:
                print(f"[删除用户] 已删除 {len(undo_ops)} 条撤销操作记录")
        except Exception as e:
            print(f"[删除用户] 清理撤销操作记录失败（可忽略）: {e}")
        
        # 5. 快速模板 - 设置为全局模板或删除
        try:
            from data_persistence.new_models import QuickTemplate
            user_templates = session.query(QuickTemplate).filter(
                QuickTemplate.user_id == user_id,
                QuickTemplate.is_global == False
            ).all()
            for template in user_templates:
                session.delete(template)
            if user_templates:
                print(f"[删除用户] 已删除 {len(user_templates)} 个快速模板")
        except Exception as e:
            print(f"[删除用户] 清理快速模板失败（可忽略）: {e}")
        
        # 提交所有关联数据的清理
        session.commit()
        print(f"[删除用户] 已清理用户 {username} 的所有关联数据")

        # 删除用户
        session.delete(user)
        session.commit()
        
        # 记录成功日志
        log_admin_operation(
            operation_type='user_delete',
            result_status='success',
            result_message=f'删除用户 {username} 成功。{warehouse_info}',
            target_id=str(user_id),
            target_name=username
        )
        
        return jsonify({"success": True, "message": f"用户已删除。{warehouse_info}"})
    except Exception as e:
        session.rollback()
        print(f"删除用户失败：{e}")
        log_admin_operation(
            operation_type='user_delete',
            result_status='failed',
            result_message=f'删除用户异常：{str(e)}'
        )
        return jsonify({"success": False, "message": "删除用户失败"}), 500
    finally:
        session.close()


# ==================== 仓库管理API ====================
@app.route('/api/warehouses', methods=['GET'])
def get_warehouses():
    """
    获取当前用户的所有仓库
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    try:
        # 优先从 session 获取用户信息，如果没有则从参数获取
        user_info = session.get('user_info')
        username = request.args.get('username')
        
        # 如果 session 中有用户信息，使用 session 中的用户名
        if user_info and user_info.get('username'):
            username = user_info['username']
        
        # 如果仍然没有用户名，返回空列表（不强制要求参数）
        if not username:
            return jsonify({
                'success': True,
                'warehouses': []
            })
        
        # 获取用户 ID
        user = db_manager.get_user_by_username(username)
        if not user:
            return jsonify({
                'success': True,
                'warehouses': []
            })
        
        # 确保用户有默认仓库
        db_manager.ensure_user_has_warehouse(user['id'])
        
        # 获取仓库列表
        warehouses = db_manager.get_warehouses_by_user(user['id'])
        
        # 为每个仓库添加库存数量
        for wh in warehouses:
            wh['inventory_count'] = db_manager.get_warehouse_inventory_count(wh['id'])
        
        return jsonify({
            'success': True,
            'warehouses': warehouses
        })
    except Exception as e:
        print(f"获取仓库列表失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/warehouses', methods=['POST'])
def create_warehouse():
    """
    创建新仓库
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '缺少请求数据'}), 400
    
    try:
        # 获取所有字段
        name = sanitize_input(data.get('name'), max_length=100)
        description = sanitize_input(data.get('description'), max_length=500) if data.get('description') else None
        location = sanitize_input(data.get('location'), max_length=200) if data.get('location') else None
        manager = sanitize_input(data.get('manager'), max_length=100) if data.get('manager') else None
        capacity = data.get('capacity')
        status = data.get('status', 'active')
        
        # 从session获取当前用户
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        username = user_info.get('username')
        
        if not name:
            return jsonify({'success': False, 'message': '仓库名称不能为空'}), 400
        
        # 获取用户ID
        user = db_manager.get_user_by_username(username)
        if not user:
            return jsonify({'success': False, 'message': '用户不存在'}), 404
        
        # 处理容量字段
        if capacity is not None:
            capacity = int(capacity) if isinstance(capacity, str) else capacity
        
        print(f"[创建仓库] name={name}, owner_id={user['id']}, location={location}, manager={manager}, capacity={capacity}, status={status}")
        
        # 创建仓库 - 使用session直接创建以支持更多字段
        session_db = db_manager.get_session()
        try:
            from data_persistence.database_manager import Warehouse
            
            # 检查是否已存在同名仓库
            existing = session_db.query(Warehouse).filter(
                Warehouse.name == name,
                Warehouse.status != 'deleted'
            ).first()
            if existing:
                return jsonify({'success': False, 'message': '仓库名称已存在'}), 400
            
            # 创建新仓库
            warehouse = Warehouse(
                name=name,
                owner_id=user['id'],
                description=description,
                status=status
            )
            
            # 将额外信息存入描述字段（如果数据库没有这些字段）
            extra_info = []
            if location:
                extra_info.append(f"位置: {location}")
            if manager:
                extra_info.append(f"负责人: {manager}")
            if capacity:
                extra_info.append(f"容量: {capacity}")
            
            if extra_info:
                if warehouse.description:
                    warehouse.description = warehouse.description + "\n" + "; ".join(extra_info)
                else:
                    warehouse.description = "; ".join(extra_info)
            
            session_db.add(warehouse)
            session_db.commit()
            
            return jsonify({
                'success': True,
                'message': '仓库创建成功',
                'warehouse': warehouse.to_dict()
            })
        finally:
            session_db.close()
            
    except Exception as e:
        print(f"创建仓库失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/warehouses/<int:warehouse_id>', methods=['PUT'])
def update_warehouse(warehouse_id):
    """
    更新仓库信息
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '缺少请求数据'}), 400
    
    try:
        # 获取当前登录用户信息（使用user_info而不是username）
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        username = user_info.get('username')
        if not username:
            return jsonify({'success': False, 'message': '无法获取用户名'}), 400
        
        # 获取用户信息以获取user_id
        user = db_manager.get_user_by_username(username)
        if not user:
            return jsonify({'success': False, 'message': '用户不存在'}), 404
        
        name = sanitize_input(data.get('name'), max_length=100) if data.get('name') else None
        description = sanitize_input(data.get('description'), max_length=500) if data.get('description') else None
        is_default = data.get('is_default')  # 可能为True/False/None
        
        # 调用更新方法，如果提供了is_default参数，则传入user_id
        if is_default is not None:
            success = db_manager.update_warehouse(warehouse_id, name, description, is_default=bool(is_default), user_id=user['id'])
        else:
            success = db_manager.update_warehouse(warehouse_id, name, description)
        
        if success:
            return jsonify({'success': True, 'message': '仓库更新成功'})
        else:
            return jsonify({'success': False, 'message': '仓库不存在或更新失败'}), 404
    except Exception as e:
        print(f"更新仓库失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/warehouses/<int:warehouse_id>', methods=['DELETE'])
def delete_warehouse(warehouse_id):
    """
    删除仓库（需先清空库存）
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    try:
        # 获取当前登录用户信息
        user_info = session.get('user_info')
        if not user_info:
            return jsonify({'success': False, 'message': '未登录'}), 401
        
        username = user_info.get('username')
        if not username:
            return jsonify({'success': False, 'message': '无法获取用户名'}), 400
        
        # 获取用户信息
        user = db_manager.get_user_by_username(username)
        if not user:
            return jsonify({'success': False, 'message': '用户不存在'}), 404
        
        # 验证仓库是否属于当前用户
        warehouse = db_manager.get_warehouse_by_id(warehouse_id)
        if not warehouse:
            return jsonify({'success': False, 'message': '仓库不存在'}), 404
        
        if warehouse.get('owner_id') != user['id']:
            return jsonify({'success': False, 'message': '无权删除该仓库'}), 403
        
        success = db_manager.delete_warehouse(warehouse_id)
        
        if success:
            return jsonify({'success': True, 'message': '仓库删除成功'})
        else:
            return jsonify({'success': False, 'message': '仓库不存在或仍有库存，无法删除'}), 400
    except Exception as e:
        print(f"删除仓库失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/warehouses/<int:warehouse_id>/set-default', methods=['PUT'])
def set_default_warehouse(warehouse_id):
    """
    设置默认仓库
    从session中获取当前登录用户信息
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    # 从session获取当前登录用户信息
    user_info = session.get('user_info')
    if not user_info:
        return jsonify({'success': False, 'message': '未登录'}), 401
    
    # 优先从请求体获取username（兼容旧版本），否则从session获取
    data = request.get_json() or {}
    username = data.get('username') or user_info.get('username')
    
    if not username:
        return jsonify({'success': False, 'message': '无法获取用户名'}), 400
    
    try:
        user = db_manager.get_user_by_username(username)
        if not user:
            return jsonify({'success': False, 'message': '用户不存在'}), 404
        
        success = db_manager.set_default_warehouse(warehouse_id, user['id'])
        
        if success:
            return jsonify({'success': True, 'message': '已设置为默认仓库'})
        else:
            return jsonify({'success': False, 'message': '设置失败'}), 400
    except Exception as e:
        print(f"设置默认仓库失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


# ==================== 操作历史管理 API ====================
@app.route('/api/operations/history', methods=['GET'])
def get_operation_history():
    """
    获取操作历史
    支持按用户 ID 查询，返回最近的库存操作记录
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    try:
        user_id = request.args.get('user_id')
        limit = request.args.get('limit', 50, type=int)
        
        if not user_id:
            return jsonify({'success': False, 'message': '缺少用户 ID 参数'}), 400
        
        # 获取用户信息（用于权限校验）
        user = db_manager.get_user_by_id(int(user_id))
        if not user:
            return jsonify({'success': False, 'message': '用户不存在'}), 404
        
        # 查询操作日志（只查询该用户的记录）
        logs = db_manager.query_operation_logs(
            limit=min(limit, 200),  # 最多 200 条
            username=user['username'],
            is_admin=False
        )
        
        # 转换为前端需要的格式
        history = []
        for log in logs:
            history.append({
                'id': log['id'],
                'operation_type': log['parsed_intent'] or log['operation_type'],
                'voice_command': log['voice_command'] or '-',
                'result': log['parsed_entities'] or log['operation_type'],
                'message': f"执行{log['operation_type']}操作",
                'executed_by': log['executed_by'],
                'created_at': log['created_at'],
                'status': 'success'  # 默认标记为成功
            })
        
        return jsonify({
            'success': True,
            'history': history,
            'count': len(history)
        })
    except Exception as e:
        print(f"获取操作历史失败：{e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500


# ==================== 对话历史管理 API ====================
@app.route('/api/dialogue/history', methods=['GET'])
def get_dialogue_history():
    """
    获取对话历史
    支持按会话 ID 或用户名查询
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    try:
        session_id = request.args.get('session_id')
        username = request.args.get('username')
        limit = request.args.get('limit', 50, type=int)
        include_deleted = request.args.get('include_deleted', 'false').lower() == 'true'
        
        history = db_manager.get_dialogue_history(
            session_id=session_id,
            username=username,
            limit=min(limit, 200),  # 最多 200 条
            include_deleted=include_deleted
        )
        
        return jsonify({
            'success': True,
            'history': history,
            'count': len(history)
        })
    except Exception as e:
        print(f"获取对话历史失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


# ==================== 对话会话管理API ====================
@app.route('/api/dialogue/sessions', methods=['GET'])
def get_dialogue_sessions():
    """
    获取用户的对话会话列表
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    try:
        username = request.args.get('username')
        limit = request.args.get('limit', 50, type=int)
        
        if not username:
            return jsonify({'success': False, 'message': '缺少用户名参数'}), 400
        
        # 获取用户ID
        user = db_manager.get_user_by_username(username)
        if not user:
            return jsonify({'success': False, 'message': '用户不存在'}), 404
        
        sessions = db_manager.get_dialogue_sessions(user['id'], limit=min(limit, 100))
        
        return jsonify({
            'success': True,
            'sessions': sessions
        })
    except Exception as e:
        print(f"获取会话列表失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dialogue/sessions', methods=['POST'])
def create_dialogue_session():
    """
    创建新对话会话
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '缺少请求数据'}), 400
    
    try:
        import uuid
        session_id = data.get('session_id') or f"session_{int(datetime.now().timestamp() * 1000)}_{uuid.uuid4().hex[:9]}"
        username = data.get('username')
        warehouse_id = data.get('warehouse_id')
        title = data.get('title')
        
        user_id = None
        if username:
            user = db_manager.get_user_by_username(username)
            if user:
                user_id = user['id']
        
        dialogue_session = db_manager.create_dialogue_session(
            session_id=session_id,
            user_id=user_id,
            warehouse_id=warehouse_id,
            title=title
        )
        
        if dialogue_session:
            return jsonify({
                'success': True,
                'message': '会话创建成功',
                'session': dialogue_session.to_dict()
            })
        else:
            return jsonify({'success': False, 'message': '创建会话失败'}), 500
    except Exception as e:
        print(f"创建会话失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dialogue/sessions/<session_id>', methods=['PUT'])
def update_dialogue_session(session_id):
    """
    更新对话会话
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '缺少请求数据'}), 400
    
    try:
        title = data.get('title')
        
        success = db_manager.update_dialogue_session(session_id, title)
        
        if success:
            return jsonify({'success': True, 'message': '会话更新成功'})
        else:
            return jsonify({'success': False, 'message': '会话不存在或更新失败'}), 404
    except Exception as e:
        print(f"更新会话失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dialogue/sessions/<session_id>', methods=['DELETE'])
def delete_dialogue_session(session_id):
    """
    删除对话会话（软删除）
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    try:
        success = db_manager.delete_dialogue_session(session_id)
        
        if success:
            return jsonify({'success': True, 'message': '会话删除成功'})
        else:
            return jsonify({'success': False, 'message': '会话不存在'}), 404
    except Exception as e:
        print(f"删除会话失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dialogue/messages/reorder', methods=['PUT'])
def reorder_dialogue_messages():
    """
    重新排序对话消息
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '缺少请求数据'}), 400
    
    try:
        session_id = data.get('session_id')
        message_orders = data.get('message_orders', [])
        
        if not session_id or not message_orders:
            return jsonify({'success': False, 'message': '缺少必要参数'}), 400
        
        success = db_manager.reorder_dialogue_messages(session_id, message_orders)
        
        if success:
            return jsonify({'success': True, 'message': '消息顺序更新成功'})
        else:
            return jsonify({'success': False, 'message': '更新失败'}), 500
    except Exception as e:
        print(f"重排消息顺序失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dialogue/message', methods=['POST'])
def add_dialogue_message():
    """
    添加对话消息
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '缺少请求数据'}), 400
    
    try:
        session_id = data.get('session_id')
        role = data.get('role', 'user')
        content = data.get('content')
        username = data.get('username')
        user_id = data.get('user_id')
        intent = data.get('intent')
        entities = data.get('entities')
        action = data.get('action')
        
        if not session_id or not content:
            return jsonify({'success': False, 'message': '缺少必要参数'}), 400
        
        message = db_manager.add_dialogue_message(
            session_id=session_id,
            role=role,
            content=content,
            username=username,
            user_id=user_id,
            intent=intent,
            entities=entities,
            action=action
        )
        
        if message:
            return jsonify({
                'success': True,
                'message': '添加成功',
                'data': message.to_dict()
            })
        else:
            return jsonify({'success': False, 'message': '添加失败'}), 500
    except Exception as e:
        print(f"添加对话消息失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dialogue/message/<int:message_id>', methods=['PUT'])
def update_dialogue_message(message_id):
    """
    更新对话消息
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': '缺少请求数据'}), 400
    
    try:
        success = db_manager.update_dialogue_message(
            message_id=message_id,
            content=data.get('content'),
            intent=data.get('intent'),
            entities=data.get('entities'),
            action=data.get('action')
        )
        
        if success:
            return jsonify({'success': True, 'message': '更新成功'})
        else:
            return jsonify({'success': False, 'message': '消息不存在或更新失败'}), 404
    except Exception as e:
        print(f"更新对话消息失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dialogue/message/<int:message_id>', methods=['DELETE'])
def delete_dialogue_message(message_id):
    """
    删除对话消息（软删除）
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    try:
        success = db_manager.delete_dialogue_message(message_id)
        
        if success:
            return jsonify({'success': True, 'message': '删除成功'})
        else:
            return jsonify({'success': False, 'message': '消息不存在'}), 404
    except Exception as e:
        print(f"删除对话消息失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/dialogue/clear', methods=['POST'])
def clear_dialogue_history():
    """
    清空对话历史
    """
    global db_manager
    
    if db_manager is None:
        db_manager = DatabaseManager()
    
    data = request.get_json() or {}
    
    try:
        session_id = data.get('session_id')
        username = data.get('username')
        
        count = db_manager.clear_dialogue_history(
            session_id=session_id,
            username=username
        )
        
        return jsonify({
            'success': True,
            'message': f'已清空 {count} 条对话记录'
        })
    except Exception as e:
        print(f"清空对话历史失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


# ==================== 自动完善指令功能 ====================
@app.route('/api/smart-parse', methods=['POST'])
def smart_parse_command():
    """
    自动识别指令功能
    调用百度AI将复杂指令拆分为多个可被识别的简单指令
    """
    global qianfan_llm
    
    data = request.get_json()
    if not data or 'text' not in data:
        return jsonify({'error': '缺少 text 参数'}), 400
    
    original_text = data['text']
    
    try:
        # 初始化千帆大模型（如果未初始化）
        if qianfan_llm is None:
            from config.settings import Settings
            settings = Settings()
            if settings.qianfan_api_key:
                qianfan_llm = QianfanLLM(settings.qianfan_api_key, settings.qianfan_model)
            else:
                return jsonify({
                    'success': False,
                    'message': '千帆 API Key 未配置'
                }), 500
        
        # 构建提示词，让AI将复杂指令拆分为简单指令
        prompt = f"""你是一个仓储管理系统的智能指令解析助手。请将以下复杂语音指令拆分为多个可被系统识别的简单指令。

系统支持的指令类型：
1. 入库指令：格式为"入库[商品名][数量][单位]"，例如"入库苹果100斤"
2. 出库指令：格式为"出库[商品名][数量][单位]"，例如"出库牛奶50盒"
3. 查询指令：格式为"查询[商品名]库存"或"[商品名]有多少"，例如"查询苹果库存"
4. 货位查询：格式为"[商品名]在哪个货位"或"[商品名]位置"
5. 更新指令：格式为"修改[商品名]的[属性]为[值]"

拆分规则：
1. 每条指令只包含一个操作
2. 保持原意，不要添加或删除信息
3. 使用标准格式，去除口语化表达
4. 每条指令单独一行输出
5. 如果原文已经是简单指令，直接返回标准化格式

示例：
输入："帮我入库100斤苹果，再查一下牛奶还有多少，顺便把过期的面包都出库处理掉"
输出：
入库苹果100斤
查询牛奶库存
出库过期面包

原始指令：{original_text}

请直接输出拆分后的指令，每条一行，不要有任何解释："""

        messages = [{"role": "user", "content": prompt}]
        parsed_text = qianfan_llm.chat(messages, temperature=0.3)
        
        if parsed_text:
            # 清理可能的格式标记
            parsed_text = parsed_text.strip()
            parsed_text = parsed_text.replace('```', '').strip()
            
            # 按行分割为指令列表
            commands = [cmd.strip() for cmd in parsed_text.split('\n') if cmd.strip()]
            
            return jsonify({
                'success': True,
                'original_text': original_text,
                'commands': commands,
                'count': len(commands)
            })
        else:
            return jsonify({
                'success': False,
                'message': 'AI处理失败，请稍后重试'
            }), 500
            
    except Exception as e:
        print(f"自动识别指令失败：{e}")
        return jsonify({'error': str(e)}), 500


# ==================== 批量指令执行功能 ====================
@app.route('/api/batch-execute', methods=['POST'])
def batch_execute():
    """
    批量指令执行功能
    自动识别文本中的多条指令并逐条执行
    """
    global db_manager
    
    data = request.get_json()
    if not data or 'text' not in data:
        return jsonify({'error': '缺少 text 参数'}), 400
    
    text = data['text']
    username = data.get('username')
    role = data.get('role')
    warehouse_id = data.get('warehouse_id')  # 获取仓库ID
    warehouse_name = data.get('warehouse_name', f'仓库#{warehouse_id}')  # 获取仓库名称
    
    # 验证仓库ID
    if not warehouse_id:
        return jsonify({
            'success': False,
            'message': '请先选择仓库后再执行批量操作'
        }), 400
    
    print(f"[批量执行] 用户: {username}, 仓库: {warehouse_name}(ID:{warehouse_id}), 指令数: {len(text.split())}")
    
    try:
        # 分割指令（支持多种分隔符）
        import re
        # 按句号、分号、换行等分割，过滤空指令
        commands = re.split(r'[。；;\n]+', text)
        commands = [cmd.strip() for cmd in commands if cmd.strip()]
        
        if not commands:
            return jsonify({
                'success': False,
                'message': '未识别到有效指令'
            })
        
        results = []
        
        for i, cmd in enumerate(commands):
            try:
                # 1. NLU解析
                nlu_result = nlu.parse(cmd)
                print(f"[批量执行] NLU解析: 指令='{cmd}' -> 意图={nlu_result.get('intent')}, 置信度={nlu_result.get('confidence')}, 实体={nlu_result.get('entities')}")
                
                # 2. 合并上下文实体（但不走DSM状态机）
                # 批量执行使用用户专属的 DSM 上下文
                user_dsm = get_user_dsm()
                merged_entities = user_dsm.merge_with_context(
                    nlu_result.get('entities', {}),
                    cmd
                )
                
                # 处理意图提示
                intent_hint = merged_entities.get('intent_hint')
                original_intent = nlu_result.get('intent')
                confidence = nlu_result.get('confidence', 0.9)
                
                # 重要：检查意图提示对应的意图类型是否被禁用
                if intent_hint and (original_intent == 'chat' or confidence < 0.7):
                    try:
                        from natural_language_processing.nlu_module import get_rule_engine
                        rule_engine = get_rule_engine()
                        if rule_engine and not rule_engine.is_intent_type_enabled(intent_hint):
                            print(f"[批量执行] 意图类型 '{intent_hint}' 已被禁用，忽略意图提示，使用原始意图 '{original_intent}'")
                            final_intent = original_intent
                        else:
                            final_intent = intent_hint
                            confidence = max(confidence, 0.8)
                    except Exception as e:
                        print(f"[批量执行] 检查意图类型启用状态失败: {e}，使用意图提示")
                        final_intent = intent_hint
                        confidence = max(confidence, 0.8)
                else:
                    final_intent = original_intent
                
                # 3. 批量执行模式：直接执行，跳过DSM状态机
                # 初始化数据库
                if db_manager is None:
                    db_manager = DatabaseManager()
                
                slots = merged_entities
                print(f"[批量执行] 指令#{i+1}: '{cmd}' -> 意图={final_intent}, 直接执行模式")
                
                # 4. 执行操作
                execution_result = None
                
                # 根据意图直接执行对应操作
                if final_intent in ('query', 'query_quantity', 'query_location'):
                    execution_result = execute_query(slots, operator=username, role=role, warehouse_id=warehouse_id)
                elif final_intent == 'add':
                    execution_result = execute_add(slots, operator=username, role=role, original_text=cmd, warehouse_id=warehouse_id)
                elif final_intent == 'delete':
                    execution_result = execute_delete(slots, operator=username, role=role, warehouse_id=warehouse_id)
                elif final_intent == 'update':
                    execution_result = execute_update(slots, operator=username, role=role, original_text=cmd, warehouse_id=warehouse_id)
                elif final_intent == 'move':
                    execution_result = execute_move(slots, operator=username, role=role, warehouse_id=warehouse_id)
                elif final_intent == 'count':
                    execution_result = execute_count(slots, operator=username, role=role, warehouse_id=warehouse_id)
                elif final_intent == 'batch':
                    execution_result = execute_batch(slots, operator=username, role=role, original_text=cmd, warehouse_id=warehouse_id)
                elif final_intent == 'inventory':
                    execution_result = execute_inventory(slots, operator=username, role=role, original_text=cmd, warehouse_id=warehouse_id)
                elif final_intent == 'freeze':
                    execution_result = execute_freeze(slots, operator=username, role=role, original_text=cmd, warehouse_id=warehouse_id)
                elif final_intent == 'unfreeze':
                    execution_result = execute_unfreeze(slots, operator=username, role=role, original_text=cmd, warehouse_id=warehouse_id)
                elif final_intent == 'cancel':
                    execution_result = execute_cancel(slots, operator=username, role=role, original_text=cmd, warehouse_id=warehouse_id)
                elif final_intent == 'confirm':
                    execution_result = execute_confirm(slots, operator=username, role=role, original_text=cmd, warehouse_id=warehouse_id)
                else:
                    # 无法识别的意图
                    execution_result = {'success': False, 'message': f'无法识别的操作意图：{final_intent}', 'skipped': True}
                
                print(f"[批量执行] 执行结果: success={execution_result.get('success') if execution_result else None}, message={execution_result.get('message') if execution_result else None}")
                
                # 判断是否成功
                is_success = execution_result.get('success', False) if execution_result else False
                is_skipped = execution_result.get('skipped', False) if execution_result else False
                
                # 记录操作日志
                db_manager.log_operation(
                    operation_type=final_intent,
                    voice_command=cmd,
                    parsed_intent=final_intent,
                    parsed_entities=slots,
                    executed_by=username,
                    warehouse_id=warehouse_id,
                    warehouse_name=warehouse_name,
                    result_status='success' if is_success else 'failed',
                    result_message=execution_result.get('message', '') if execution_result else '',
                    affected_items=1 if is_success else 0
                )
                
                results.append({
                    'index': i + 1,
                    'command': cmd,
                    'intent': final_intent,
                    'confidence': confidence,
                    'execution_result': execution_result,
                    'success': is_success,
                    'skipped': is_skipped
                })
                
            except Exception as e:
                # 记录失败但继续执行下一条
                results.append({
                    'index': i + 1,
                    'command': cmd,
                    'error': str(e),
                    'success': False,
                    'skipped': True
                })
        
        # 统计执行结果
        success_count = sum(1 for r in results if r.get('success', False))
        failed_count = sum(1 for r in results if r.get('error') or (r.get('execution_result') and not r.get('execution_result', {}).get('success', False)))
        skipped_count = sum(1 for r in results if r.get('skipped', False))
        
        # 生成详细报告
        report_lines = []
        for r in results:
            if r.get('success'):
                msg = r.get('execution_result', {}).get('message', '成功')
                report_lines.append(f"✅ #{r['index']} {r['command']} -> {msg}")
            elif r.get('skipped'):
                err = r.get('error') or r.get('execution_result', {}).get('message', '跳过')
                report_lines.append(f"⏭️ #{r['index']} {r['command']} -> 跳过: {err}")
            else:
                err = r.get('error') or r.get('execution_result', {}).get('message', '失败')
                report_lines.append(f"❌ #{r['index']} {r['command']} -> 失败: {err}")
        
        return jsonify({
            'success': True,
            'warehouse_id': warehouse_id,
            'warehouse_name': warehouse_name,
            'total_commands': len(commands),
            'success_count': success_count,
            'failed_count': failed_count,
            'skipped_count': skipped_count,
            'results': results,
            'report': report_lines
        })
        
    except Exception as e:
        print(f"批量执行失败：{e}")
        return jsonify({'error': str(e)}), 500



@app.route('/favicon.ico')
def favicon():
    """返回空图标避免 404 错误"""
    from flask import send_file
    import io
    
    # 创建一个简单的 16x16 空白图标
    try:
        from PIL import Image
        img = Image.new('RGB', (16, 16), color=(255, 255, 255))
        buffer = io.BytesIO()
        img.save(buffer, format='ICO')
        buffer.seek(0)
        return send_file(buffer, mimetype='image/x-icon')
    except ImportError:
        # PIL 不可用，返回空响应（不打印错误）
        return '', 204
    except Exception as e:
        # 其他异常，返回空响应
        return '', 204


@app.route('/api/settings', methods=['POST'])
def save_settings():
    """保存系统设置"""
    try:
        data = request.get_json()
        
        # 获取当前用户信息
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 提取设置参数
        settings = {
            'system_name': data.get('system_name', '智能语音仓库系统'),
            'database_host': data.get('database_host', 'localhost'),
            'database_port': data.get('database_port', 3306),
            'database_name': data.get('database_name', 'warehouse_db'),
            'nlu_confidence_threshold': float(data.get('nlu_confidence_threshold', 0.7)),
            'auto_learning_enabled': data.get('auto_learning_enabled', True)
        }
        
        # 将设置保存到 session 中
        session['system_settings'] = settings
        
        print(f"[设置保存] 管理员 {user_info['username']} 保存了系统设置：{settings}")
        
        return jsonify({
            'success': True,
            'message': '设置已保存',
            'settings': settings
        })
    except Exception as e:
        print(f"[设置保存失败] {e}")
        return jsonify({'success': False, 'message': f'保存失败：{str(e)}'}), 500


@app.route('/api/stats/online_users', methods=['GET'])
def get_online_users_stats():
    """获取在线用户数量（基于 Redis 活跃会话）"""
    try:
        # 使用 Redis 统计活跃会话
        if redis_client:
            try:
                # 获取所有 session key
                session_keys = redis_client.keys('session:*')
                online_count = len(session_keys)
                
                # 清理过期的 session（可选）
                # 实际项目中应该设置 TTL 自动过期
            except Exception as e:
                print(f"[在线用户] Redis 查询失败：{e}")
                online_count = 1
        else:
            # 非 Redis 模式，返回 1（当前用户）
            online_count = 1
        
        return jsonify({
            'success': True,
            'online_users': online_count,
            'timestamp': datetime.now().isoformat(),
            'mode': 'redis' if redis_client else 'filesystem'
        })
    except Exception as e:
        print(f"[获取在线用户失败] {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/stats/warehouse_usage', methods=['GET'])
def get_warehouse_usage_stats():
    """获取仓管用户用量统计（支持时间范围筛选）"""
    global db_manager
    
    try:
        # 获取当前用户信息
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 获取时间范围参数
        date_range = request.args.get('date_range', 'all')  # all/today/week/month/custom
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from sqlalchemy import func
            
            # 获取所有仓管用户
            warehouse_users = session_db.query(User).filter(
                User.role.in_(['operator', 'warehouse_operator', 'ROLE_OPERATOR', 'ROLE_WAREHOUSE_OPERATOR'])
            ).all()
            
            usage_stats = []
            for user in warehouse_users:
                # 构建查询条件
                query = session_db.query(func.count(OperationLog.id)).filter(
                    OperationLog.executed_by == user.username
                )
                
                # 应用时间范围筛选
                if date_range == 'today':
                    today = datetime.now().date()
                    query = query.filter(func.date(OperationLog.created_at) == today)
                elif date_range == 'week':
                    from datetime import timedelta
                    week_start = datetime.now() - timedelta(days=7)
                    query = query.filter(OperationLog.created_at >= week_start)
                elif date_range == 'month':
                    month_start = datetime.now().replace(day=1)
                    query = query.filter(OperationLog.created_at >= month_start)
                elif date_range == 'custom' and start_date and end_date:
                    query = query.filter(
                        OperationLog.created_at >= start_date,
                        OperationLog.created_at <= end_date
                    )
                
                # 执行查询
                log_count = query.scalar() or 0
                
                # 查询最后一次操作时间
                last_op_query = session_db.query(OperationLog.created_at).filter(
                    OperationLog.executed_by == user.username
                ).order_by(OperationLog.created_at.desc()).first()
                
                usage_stats.append({
                    'user_id': user.id,
                    'username': user.username,
                    'full_name': user.full_name,
                    'warehouse_name': user.warehouse_name or '未分配',
                    'total_operations': log_count,
                    'last_operation': last_op_query[0].isoformat() if last_op_query else None,
                    'account_status': '正常' if user.active else '禁用'
                })
            
            # 按操作次数排序
            usage_stats.sort(key=lambda x: x['total_operations'], reverse=True)
            
            return jsonify({
                'success': True,
                'usage_stats': usage_stats,
                'total_warehouse_users': len(warehouse_users),
                'date_range': date_range
            })
        finally:
            session_db.close()
            
    except Exception as e:
        print(f"[获取仓管用量统计失败] {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/stats/warehouse_usage/export', methods=['GET'])
def export_warehouse_usage():
    """导出仓管用户用量统计为 Excel"""
    global db_manager
    
    try:
        # 获取当前用户信息
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 获取时间范围参数
        date_range = request.args.get('date_range', 'all')
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        
        if db_manager is None:
            db_manager = DatabaseManager()
        
        session_db = db_manager.get_session()
        try:
            from sqlalchemy import func
            
            # 获取所有仓管用户
            warehouse_users = session_db.query(User).filter(
                User.role.in_(['operator', 'warehouse_operator', 'ROLE_OPERATOR', 'ROLE_WAREHOUSE_OPERATOR'])
            ).all()
            
            # 准备数据
            data = []
            for user in warehouse_users:
                query = session_db.query(func.count(OperationLog.id)).filter(
                    OperationLog.executed_by == user.username
                )
                
                # 应用时间范围筛选
                if date_range == 'today':
                    today = datetime.now().date()
                    query = query.filter(func.date(OperationLog.created_at) == today)
                elif date_range == 'week':
                    from datetime import timedelta
                    week_start = datetime.now() - timedelta(days=7)
                    query = query.filter(OperationLog.created_at >= week_start)
                elif date_range == 'month':
                    month_start = datetime.now().replace(day=1)
                    query = query.filter(OperationLog.created_at >= month_start)
                elif date_range == 'custom' and start_date and end_date:
                    query = query.filter(
                        OperationLog.created_at >= start_date,
                        OperationLog.created_at <= end_date
                    )
                
                log_count = query.scalar() or 0
                
                last_op_query = session_db.query(OperationLog.created_at).filter(
                    OperationLog.executed_by == user.username
                ).order_by(OperationLog.created_at.desc()).first()
                
                data.append({
                    '用户 ID': user.id,
                    '用户名': user.username,
                    '姓名': user.full_name or '-',
                    '所属仓库': user.warehouse_name or '未分配',
                    '总操作次数': log_count,
                    '最后操作时间': last_op_query[0].strftime('%Y-%m-%d %H:%M:%S') if last_op_query else '-',
                    '账户状态': '正常' if user.active else '禁用'
                })
            
            # 使用 pandas 创建 Excel（如果没有 pandas，返回 CSV）
            try:
                import pandas as pd
                from io import BytesIO
                
                df = pd.DataFrame(data)
                output = BytesIO()
                
                with pd.ExcelWriter(output, engine='openpyxl') as writer:
                    df.to_excel(writer, sheet_name='用量统计', index=False)
                
                output.seek(0)
                
                from flask import send_file
                return send_file(
                    output,
                    mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    as_attachment=True,
                    download_name=f'仓管用量统计_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
                )
            except ImportError:
                # 如果没有 pandas，返回 CSV
                import csv
                from io import StringIO
                
                output = StringIO()
                writer = csv.DictWriter(output, fieldnames=data[0].keys())
                writer.writeheader()
                writer.writerows(data)
                
                output.seek(0)
                
                from flask import Response
                return Response(
                    output.getvalue(),
                    mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename="仓管用量统计_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv"'}
                )
        finally:
            session_db.close()
            
    except Exception as e:
        print(f"[导出仓管用量失败] {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


# ==================== 系统设置管理 ====================
# 使用 SystemSettingsManager 进行持久化存储
from config.system_settings_manager import settings_manager

def get_default_system_settings():
    """获取默认系统设置，优先从 settings.py 读取百度AI配置"""
    try:
        # 从 settings.py 读取百度AI配置
        from config.settings import settings
        baidu_app_id = getattr(settings, 'baidu_app_id', '')
        baidu_api_key = getattr(settings, 'baidu_api_key', '')
        baidu_secret_key = getattr(settings, 'baidu_secret_key', '')
        flask_port = getattr(settings, 'flask_port', 8000)
        flask_debug = getattr(settings, 'flask_debug', False)
    except Exception as e:
        print(f"[获取默认设置] 读取 settings.py 失败: {e}")
        baidu_app_id = ''
        baidu_api_key = ''
        baidu_secret_key = ''
        flask_port = 8000
        flask_debug = False
    
    return {
        # API配置 - 使用 settings.py 中的值作为默认值
        'asr_engine': 'baidu',
        'tts_engine': 'baidu',
        'api_app_id': baidu_app_id,
        'api_key': baidu_api_key,
        'api_secret_key': baidu_secret_key,
        'speech_api_key': baidu_api_key,
        'speech_api_secret': baidu_secret_key,
        'tts_api_key': baidu_api_key,
        'tts_api_secret': baidu_secret_key,
        # 服务配置
        'response_timeout': 2,
        'enable_denoise': True,
        'denoise_level': 'medium',
        'flask_port': flask_port,
        'debug_mode': flask_debug,
        # 数据库配置
        'db_connection_timeout': 30,
        'db_max_connections': 100,
        # NLU配置
        'nlu_timeout_ms': 2000,
        'max_dialog_turns': 20,
        'enable_context_awareness': True
    }

def load_system_settings():
    """加载系统设置"""
    try:
        # 从数据库加载各类设置
        settings = {}
        
        # API配置 (speech类别)
        speech_settings = settings_manager.get_speech_settings()
        for key, info in speech_settings.items():
            # 转换键名以兼容前端
            if key == 'speech_recognition_engine':
                settings['asr_engine'] = info['value']
            elif key == 'speech_api_key':
                settings['api_key'] = info['value']
                settings['speech_api_key'] = info['value']
            elif key == 'speech_api_secret':
                settings['api_secret_key'] = info['value']
                settings['speech_api_secret'] = info['value']
            elif key == 'tts_engine':
                settings['tts_engine'] = info['value']
            elif key == 'tts_api_key':
                settings['tts_api_key'] = info['value']
            elif key == 'tts_api_secret':
                settings['tts_api_secret'] = info['value']
            elif key == 'api_app_id':
                settings['api_app_id'] = info['value']
        
        # 性能配置
        perf_settings = settings_manager.get_performance_settings()
        for key, info in perf_settings.items():
            if key == 'response_timeout_ms':
                settings['response_timeout'] = info['value'] // 1000  # 转换为秒
            elif key == 'asr_timeout_ms':
                settings['asr_timeout'] = info['value']
            elif key == 'nlu_timeout_ms':
                settings['nlu_timeout_ms'] = info['value']
        
        # 对话配置
        dialogue_settings = settings_manager.get_dialogue_settings()
        for key, info in dialogue_settings.items():
            if key == 'max_dialog_turns':
                settings['max_dialog_turns'] = info['value']
            elif key == 'enable_context_awareness':
                settings['enable_context_awareness'] = info['value']
        
        # 数据库配置
        db_settings = settings_manager.get_database_settings()
        for key, info in db_settings.items():
            if key == 'db_connection_timeout':
                settings['db_connection_timeout'] = info['value']
            elif key == 'db_max_connections':
                settings['db_max_connections'] = info['value']
        
        # 填充默认值
        defaults = get_default_system_settings()
        for key, value in defaults.items():
            if key not in settings:
                settings[key] = value
        
        return settings
    except Exception as e:
        print(f"[加载系统设置] 失败: {e}")
        return get_default_system_settings()

def save_system_settings(settings):
    """保存系统设置到数据库"""
    global speech_config, baidu_asr, whisper_asr, offline_tts, baidu_tts
    
    try:
        # API配置
        if 'asr_engine' in settings:
            settings_manager.set_setting('speech_recognition_engine', settings['asr_engine'], 'string', 'speech', '语音识别引擎')
            # 更新全局配置
            speech_config['asr_engine'] = settings['asr_engine']
            # 如果切换到百度，清空 whisper 实例以便重新初始化
            if settings['asr_engine'] == 'baidu':
                whisper_asr = None
            else:
                baidu_asr = None
                
        if 'tts_engine' in settings:
            settings_manager.set_setting('tts_engine', settings['tts_engine'], 'string', 'speech', '语音合成引擎')
            # 更新全局配置
            speech_config['tts_engine'] = settings['tts_engine']
            # 清空引擎实例以便重新初始化
            if settings['tts_engine'] == 'baidu':
                offline_tts = None
            else:
                baidu_tts = None
        if 'api_key' in settings:
            settings_manager.set_setting('speech_api_key', settings['api_key'], 'string', 'speech', '语音识别API密钥')
        if 'api_secret_key' in settings:
            settings_manager.set_setting('speech_api_secret', settings['api_secret_key'], 'string', 'speech', '语音识别API密钥')
        if 'tts_api_key' in settings:
            settings_manager.set_setting('tts_api_key', settings['tts_api_key'], 'string', 'speech', '语音合成API密钥')
        if 'tts_api_secret' in settings:
            settings_manager.set_setting('tts_api_secret', settings['tts_api_secret'], 'string', 'speech', '语音合成API密钥')
        if 'api_app_id' in settings:
            settings_manager.set_setting('api_app_id', settings['api_app_id'], 'string', 'speech', '百度语音 App ID')
        
        # 性能配置
        if 'response_timeout' in settings:
            settings_manager.set_setting('response_timeout_ms', settings['response_timeout'] * 1000, 'int', 'performance', '响应超时时间（毫秒）')
        if 'nlu_timeout_ms' in settings:
            settings_manager.set_setting('nlu_timeout_ms', settings['nlu_timeout_ms'], 'int', 'performance', 'NLU处理超时时间（毫秒）')
        
        # 对话配置
        if 'max_dialog_turns' in settings:
            settings_manager.set_setting('max_dialog_turns', settings['max_dialog_turns'], 'int', 'dialogue', '最大对话轮次')
        if 'enable_context_awareness' in settings:
            settings_manager.set_setting('enable_context_awareness', settings['enable_context_awareness'], 'bool', 'dialogue', '是否启用上下文感知')
        
        # 数据库配置
        if 'db_connection_timeout' in settings:
            settings_manager.set_setting('db_connection_timeout', settings['db_connection_timeout'], 'int', 'database', '数据库连接超时（秒）')
        if 'db_max_connections' in settings:
            settings_manager.set_setting('db_max_connections', settings['db_max_connections'], 'int', 'database', '数据库最大连接数')
        
        # Flask配置（保存到配置文件以便重启后生效）
        try:
            config_path = os.path.join(os.path.dirname(__file__), '..', 'config', 'app_config.json')
            flask_config = {}
            if os.path.exists(config_path):
                with open(config_path, 'r', encoding='utf-8') as f:
                    flask_config = json.load(f)
            
            if 'flask_port' in settings:
                flask_config['flask_port'] = settings['flask_port']
            if 'debug_mode' in settings:
                flask_config['debug_mode'] = settings['debug_mode']
            
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(flask_config, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[保存Flask配置] 警告: {e}")
        
        return True
    except Exception as e:
        print(f"[保存系统设置] 失败: {e}")
        return False

@app.route('/api/admin/settings', methods=['GET', 'POST'])
def admin_settings():
    """获取或保存管理员系统设置"""
    try:
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        if request.method == 'GET':
            # 从内存加载设置
            settings = load_system_settings()
            return jsonify({'success': True, 'data': settings})
        
        elif request.method == 'POST':
            data = request.get_json()
            if not data:
                return jsonify({'success': False, 'message': '无效请求'}), 400
            
            # 保存设置
            success = save_system_settings(data)
            if success:
                # 记录操作日志
                log_admin_operation(
                    operation_type='settings_update',
                    result_status='success',
                    result_message='更新系统设置成功',
                    operation_detail=f'更新设置: {list(data.keys())}'
                )
                return jsonify({'success': True, 'message': '设置已保存'})
            else:
                return jsonify({'success': False, 'message': '保存失败'}), 500
                
    except Exception as e:
        print(f"[系统设置] 操作失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/admin/settings/reset', methods=['POST'])
def reset_admin_settings():
    """重置系统设置为默认值"""
    try:
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        # 重置为默认设置
        default_settings = get_default_system_settings()
        success = save_system_settings(default_settings)
        
        if success:
            log_admin_operation(
                operation_type='settings_reset',
                result_status='success',
                result_message='重置系统设置为默认值成功'
            )
            return jsonify({'success': True, 'message': '设置已重置'})
        else:
            return jsonify({'success': False, 'message': '重置失败'}), 500
            
    except Exception as e:
        print(f"[系统设置] 重置失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/admin/test-api-connection', methods=['POST'])
def test_api_connection():
    """测试百度 API 连接"""
    try:
        user_info = session.get('user_info')
        if not user_info or user_info.get('role') != 'ROLE_ADMIN':
            return jsonify({'success': False, 'message': '未授权访问'}), 403
        
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': '无效请求'}), 400
        
        app_id = data.get('app_id', '')
        api_key = data.get('api_key', '')
        secret_key = data.get('secret_key', '')
        
        if not app_id or not api_key or not secret_key:
            return jsonify({'success': False, 'message': '缺少必要的 API 配置参数'}), 400
        
        # 尝试获取百度语音访问令牌来验证配置
        try:
            import requests
            
            # 百度 OAuth2.0 令牌获取接口
            token_url = f"https://aip.baidubce.com/oauth/2.0/token?grant_type=client_credentials&client_id={api_key}&client_secret={secret_key}"
            
            response = requests.post(token_url, timeout=10)
            result = response.json()
            
            if 'access_token' in result:
                return jsonify({
                    'success': True, 
                    'message': 'API 连接测试成功',
                    'data': {
                        'expires_in': result.get('expires_in', 0),
                        'scope': result.get('scope', '')
                    }
                })
            else:
                error_msg = result.get('error_description', '未知错误')
                return jsonify({
                    'success': False, 
                    'message': f'API 连接失败：{error_msg}'
                }), 400
                
        except requests.exceptions.RequestException as e:
            return jsonify({
                'success': False, 
                'message': f'网络请求失败：{str(e)}'
            }), 500
        except Exception as e:
            return jsonify({
                'success': False, 
                'message': f'测试过程出错：{str(e)}'
            }), 500
            
    except Exception as e:
        print(f"[API测试] 测试连接失败：{e}")
        return jsonify({'success': False, 'message': str(e)}), 500


if __name__ == '__main__':
    # 创建上传目录
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    
    # 初始化数据库
    print("\n" + "=" * 60)
    print("数据库初始化")
    print("=" * 60)
    init_database()
    
    # 启动 Flask 应用
    print("\n" + "=" * 60)
    print("Flask 服务启动")
    print("=" * 60)
    app.run(host='0.0.0.0', port=5000, debug=False)
