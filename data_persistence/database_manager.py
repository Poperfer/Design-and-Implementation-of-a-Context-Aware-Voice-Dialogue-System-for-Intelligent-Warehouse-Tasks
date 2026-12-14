#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据持久化模块
基于 SQLAlchemy ORM 的数据库操作
"""

from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, ForeignKey, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from sqlalchemy.pool import QueuePool
from datetime import datetime
from typing import List, Optional, Dict, Any
from werkzeug.security import generate_password_hash, check_password_hash
import random
import string
import re
import json


def sanitize_input(value: str, max_length: int = 200, allow_wildcard: bool = False) -> str:
    """
    清理用户输入，防止SQL注入和XSS攻击
    
    Args:
        value: 输入值
        max_length: 最大长度
        allow_wildcard: 是否允许通配符（%和_）
        
    Returns:
        清理后的字符串
    """
    if not isinstance(value, str):
        return ''
    
    # 移除控制字符
    value = ''.join(char for char in value if ord(char) >= 32 or char in '\t\n\r')
    
    # 限制长度
    value = value[:max_length]
    
    # 如果不允许通配符，转义SQL LIKE特殊字符
    if not allow_wildcard:
        value = value.replace('%', '\\%').replace('_', '\\_')
    
    # 移除潜在危险的SQL关键字（用于非参数化查询场景）
    dangerous_patterns = [
        r'\b(SELECT|INSERT|UPDATE|DELETE|DROP|CREATE|ALTER|EXEC|EXECUTE)\b',
        r'\b(UNION|JOIN|TABLE|DATABASE|SCHEMA)\b',
        r'(--|#|/\*|\*/)',  # SQL注释
    ]
    
    for pattern in dangerous_patterns:
        value = re.sub(pattern, '', value, flags=re.IGNORECASE)
    
    return value.strip()


def validate_id(item_id) -> Optional[int]:
    """
    验证ID是否为有效的正整数
    
    Args:
        item_id: 待验证的ID
        
    Returns:
        有效的整数ID或None
    """
    try:
        if isinstance(item_id, str):
            item_id = int(item_id)
        if isinstance(item_id, int) and item_id > 0:
            return item_id
    except (ValueError, TypeError):
        pass
    return None


def validate_quantity(quantity) -> Optional[int]:
    """
    验证数量是否为有效的非负整数
    
    Args:
        quantity: 待验证的数量
        
    Returns:
        有效的整数数量或None
    """
    try:
        if isinstance(quantity, str):
            quantity = int(quantity)
        if isinstance(quantity, int) and quantity >= 0:
            return quantity
    except (ValueError, TypeError):
        pass
    return None

try:
    from pypinyin import lazy_pinyin
except ImportError:
    lazy_pinyin = None

Base = declarative_base()


class InventoryItem(Base):
    """库存表（合并商品信息）"""
    __tablename__ = 'inventory'
    
    id = Column(Integer, primary_key=True, autoincrement=False)  # 手动管理ID，填充空隙
    spec_name = Column(String(100), nullable=True, comment='规格名')  # 原product_code改为规格名
    name = Column(String(200), nullable=False, comment='商品名称')
    sku = Column(String(50), nullable=False, default='个', comment='计量单位（个、件、盒等）')
    category = Column(String(100), comment='商品类别')
    description = Column(String(500), comment='商品描述')
    location = Column(String(50), nullable=False, comment='货位位置')
    quantity = Column(Integer, default=0, comment='库存数量')
    price = Column(String(50), nullable=True, default='未设置', comment='价格')
    expiry_days = Column(Integer, default=None, comment='保质期（天数）')  # 新增保质期字段
    is_on_sale = Column(Integer, default=1, comment='是否上架（1上架，0下架）')  # 新增上架状态
    on_sale_quantity = Column(Integer, default=0, comment='上架数量')  # 上架数量
    batch_number = Column(String(100), comment='批次号')
    user = Column(String(100), comment='操作用户/负责人')
    warehouse_id = Column(Integer, ForeignKey('warehouse.id'), nullable=True, comment='所属仓库ID')  # 新增仓库关联
    created_at = Column(DateTime, default=datetime.now, comment='入库时间')
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment='更新时间')
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        # 计算保质时间（剩余天数）
        remaining_days = None
        if self.created_at and self.expiry_days:
            from datetime import datetime as dt
            expiry_date = self.created_at + __import__('datetime').timedelta(days=self.expiry_days)
            remaining_days = (expiry_date - dt.now()).days
        
        return {
            'id': self.id,
            'spec_name': self.spec_name,
            'name': self.name,
            'sku': self.sku,
            'category': self.category,
            'description': self.description,
            'location': self.location,
            'quantity': self.quantity,
            'price': self.price,
            'expiry_days': self.expiry_days,
            'remaining_days': remaining_days,
            'is_on_sale': self.is_on_sale,
            'on_sale_quantity': self.on_sale_quantity or 0,
            'batch_number': self.batch_number,
            'user': self.user,
            'warehouse_id': self.warehouse_id,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class User(Base):
    """系统用户表

    仅保留两种角色：
    - admin: 后台管理员（可管理所有仓库和仓库管理员）
    - operator: 仓库管理员（仅能管理自己名下的库存记录）
    
    用户状态：
    - active: 正常状态，可正常使用系统
    - frozen: 冻结状态，可登录但无法执行操作
    """
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), nullable=False, unique=True, comment='用户名')
    password_hash = Column(String(255), nullable=False, comment='密码哈希值')
    full_name = Column(String(100), nullable=True, comment='用户姓名')
    role = Column(String(50), nullable=False, default='operator', comment='用户角色')
    status = Column(String(20), default='active', comment='用户状态（active/frozen）')
    # 库存预警阈值设置
    low_stock_threshold = Column(Integer, default=20, comment='低库存预警阈值')
    expiry_threshold_days = Column(Integer, default=5, comment='保质期预警天数')
    # 用户个人笔记
    notes = Column(String(3000), default='', comment='用户个人笔记')
    # 用户上次选择的仓库
    last_warehouse_id = Column(Integer, ForeignKey('warehouse.id'), nullable=True, comment='用户上次选择的仓库ID')
    # 便捷指令（JSON格式存储）
    quick_commands = Column(Text, default='[]', comment='用户便捷指令列表')
    # 用户联系方式
    email = Column(String(100), nullable=True, comment='邮箱')
    phone = Column(String(20), nullable=True, comment='电话')
    created_at = Column(DateTime, default=datetime.now, comment='创建时间')

    def to_dict(self) -> Dict[str, Any]:
        import json
        quick_cmds = []
        try:
            quick_cmds = json.loads(self.quick_commands) if self.quick_commands else []
        except:
            quick_cmds = []
        return {
            'id': self.id,
            'username': self.username,
            'full_name': self.full_name,
            'role': self.role,
            'status': self.status,
            'low_stock_threshold': self.low_stock_threshold,
            'expiry_threshold_days': self.expiry_threshold_days,
            'notes': self.notes,
            'last_warehouse_id': self.last_warehouse_id,
            'quick_commands': quick_cmds,
            'email': getattr(self, 'email', None),
            'phone': getattr(self, 'phone', None),
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }
    
    def is_frozen(self) -> bool:
        """检查用户是否被冻结"""
        return self.status == 'frozen'


class Warehouse(Base):
    """仓库表 - 支持多仓库管理"""
    __tablename__ = 'warehouse'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, comment='仓库名称')
    description = Column(String(500), comment='仓库描述')
    owner_id = Column(Integer, ForeignKey('users.id'), nullable=False, comment='所属用户ID')
    is_default = Column(Integer, default=0, comment='是否为默认仓库（1是，0否）')
    status = Column(String(20), default='active', comment='状态（active/deleted）')
    created_at = Column(DateTime, default=datetime.now, comment='创建时间')
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment='更新时间')
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'owner_id': self.owner_id,
            'is_default': self.is_default == 1,
            'status': self.status,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class DialogueSession(Base):
    """对话会话表 - 支持多会话管理"""
    __tablename__ = 'dialogue_session'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(100), unique=True, nullable=False, comment='会话唯一标识')
    user_id = Column(Integer, ForeignKey('users.id'), nullable=True, comment='所属用户ID')
    warehouse_id = Column(Integer, ForeignKey('warehouse.id'), nullable=True, comment='关联仓库ID')
    title = Column(String(200), comment='会话标题')
    status = Column(String(20), default='active', comment='状态（active/deleted）')
    message_count = Column(Integer, default=0, comment='消息数量')
    last_message_at = Column(DateTime, comment='最后消息时间')
    created_at = Column(DateTime, default=datetime.now, comment='创建时间')
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment='更新时间')
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'id': self.id,
            'session_id': self.session_id,
            'user_id': self.user_id,
            'warehouse_id': self.warehouse_id,
            'title': self.title,
            'status': self.status,
            'message_count': self.message_count,
            'last_message_at': self.last_message_at.isoformat() if self.last_message_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class OperationLog(Base):
    """操作日志表"""
    __tablename__ = 'operation_logs'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    operation_type = Column(String(50), nullable=False, comment='操作类型')
    voice_command = Column(String(500), comment='语音指令原文')
    parsed_intent = Column(String(100), comment='解析的意图')
    parsed_entities = Column(String(1000), comment='解析的实体 (JSON)')
    executed_by = Column(String(100), comment='执行人')
    created_at = Column(DateTime, default=datetime.now, comment='操作时间')
    
    # 规则匹配相关字段
    matched_rule_pattern = Column(String(500), comment='匹配的规则模式')
    rule_match_type = Column(String(50), comment='匹配类型（complex_pattern/intent_pattern）')
    matching_confidence = Column(Float, comment='匹配置信度')
    
    # 仓库关联和执行结果
    warehouse_id = Column(Integer, comment='仓库ID')
    warehouse_name = Column(String(100), comment='仓库名称')
    result_status = Column(String(20), default='success', comment='执行结果状态: success/failed')
    result_message = Column(String(500), comment='执行结果消息')
    affected_items = Column(Integer, default=0, comment='影响的记录数')
    
    # 商品信息字段
    product_name = Column(String(200), comment='商品名称')
    product_sku = Column(String(100), comment='商品SKU')
    quantity = Column(Integer, comment='操作数量')
    operation_data = Column(String(2000), comment='操作数据详情 (JSON)')
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'id': self.id,
            'operation_type': self.operation_type,
            'voice_command': self.voice_command,
            'parsed_intent': self.parsed_intent,
            'parsed_entities': self.parsed_entities,
            'executed_by': self.executed_by,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'matched_rule_pattern': self.matched_rule_pattern,
            'rule_match_type': self.rule_match_type,
            'matching_confidence': self.matching_confidence,
            'warehouse_id': self.warehouse_id,
            'warehouse_name': self.warehouse_name,
            'result_status': self.result_status,
            'result_message': self.result_message,
            'affected_items': self.affected_items,
            'product_name': self.product_name,
            'product_sku': self.product_sku,
            'quantity': self.quantity,
            'operation_data': self.operation_data,
        }


class DialogueHistory(Base):
    """对话历史表 - 用于持久化存储对话记录"""
    __tablename__ = 'dialogue_history'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(100), ForeignKey('dialogue_session.session_id'), nullable=False, comment='会话ID')
    user_id = Column(Integer, ForeignKey('users.id'), nullable=True, comment='用户ID')
    username = Column(String(50), comment='用户名')
    role = Column(String(50), comment='角色（user/system）')
    content = Column(String(2000), nullable=False, comment='对话内容')
    intent = Column(String(100), comment='识别的意图')
    entities = Column(String(2000), comment='实体信息 (JSON)')
    action = Column(String(100), comment='执行动作')
    status = Column(String(50), default='active', comment='状态（active/deleted/modified）')
    parent_id = Column(Integer, ForeignKey('dialogue_history.id'), nullable=True, comment='父消息ID（用于修改追踪）')
    sequence_num = Column(Integer, default=0, comment='消息序号（用于排序）')
    edit_history = Column(String(4000), comment='编辑历史 (JSON)')
    created_at = Column(DateTime, default=datetime.now, comment='创建时间')
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment='更新时间')
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'id': self.id,
            'session_id': self.session_id,
            'user_id': self.user_id,
            'username': self.username,
            'role': self.role,
            'content': self.content,
            'intent': self.intent,
            'entities': self.entities,
            'action': self.action,
            'status': self.status,
            'parent_id': self.parent_id,
            'sequence_num': self.sequence_num,
            'edit_history': self.edit_history,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


# 全局数据库引擎和会话工厂（确保整个应用共享同一个连接池）
_global_engine = None
_global_session_factory = None

def get_global_engine(db_url: str = None):
    """获取全局数据库引擎（单例）"""
    global _global_engine
    if _global_engine is None:
        if db_url is None:
            db_url = "mysql+mysqlconnector://root:123456@localhost:3306/warehouse_db"
        _global_engine = create_engine(
            db_url, 
            echo=False,
            poolclass=QueuePool,      # 使用队列连接池
            pool_size=3,              # 减少连接池大小
            max_overflow=5,           # 减少最大溢出连接数
            pool_timeout=10,          # 减少获取连接的超时时间
            pool_recycle=1800,        # 缩短连接回收时间（30分钟）
            pool_pre_ping=True,       # 连接前ping测试，避免使用失效连接
            connect_args={
                'connect_timeout': 5  # 连接超时时间
            }
        )
    return _global_engine

def get_global_session_factory():
    """获取全局会话工厂"""
    global _global_session_factory
    if _global_session_factory is None:
        _global_session_factory = sessionmaker(bind=get_global_engine())
    return _global_session_factory


class DatabaseManager:
    """数据库管理器"""
    
    def __init__(self, db_url: str = None):
        """
        初始化数据库管理器
        :param db_url: 数据库连接 URL
        """
        # 使用全局引擎和会话工厂
        self.engine = get_global_engine(db_url)
        self.Session = get_global_session_factory()
        self._create_tables()
    
    def _create_tables(self):
        """创建数据库表，并迁移新增字段"""
        # 创建主表
        Base.metadata.create_all(self.engine)
        # 创建新功能模块的表
        try:
            from speech_system.data_persistence.new_models import Base as NewModelsBase
            NewModelsBase.metadata.create_all(self.engine)
            print("[OK] 新功能模块表已创建")
        except Exception as e:
            print(f"[WARN] 创建新功能表失败: {e}")
        # 迁移新增字段
        self._migrate_users_table()
        self._migrate_warehouse_tables()
        self._migrate_operation_logs_table()
    
    def get_session(self):
        """获取数据库会话"""
        return self.Session()
    
    def _migrate_users_table(self):
        """迁移users表，添加新增字段"""
        from sqlalchemy import text
        session = self.get_session()
        try:
            # 检查并添加 low_stock_threshold 字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'users' 
                AND COLUMN_NAME = 'low_stock_threshold'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE users 
                    ADD COLUMN low_stock_threshold INT DEFAULT 20 COMMENT '低库存预警阈值'
                """))
                print("[数据库迁移] 添加字段: low_stock_threshold")
            
            # 检查并添加 expiry_threshold_days 字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'users' 
                AND COLUMN_NAME = 'expiry_threshold_days'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE users 
                    ADD COLUMN expiry_threshold_days INT DEFAULT 5 COMMENT '保质期预警天数'
                """))
                print("[数据库迁移] 添加字段: expiry_threshold_days")
            
            # 检查并添加 notes 字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'users' 
                AND COLUMN_NAME = 'notes'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE users 
                    ADD COLUMN notes VARCHAR(3000) DEFAULT '' COMMENT '用户个人笔记'
                """))
                print("[数据库迁移] 添加字段: notes")
            
            # 检查并添加 last_warehouse_id 字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'users' 
                AND COLUMN_NAME = 'last_warehouse_id'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE users 
                    ADD COLUMN last_warehouse_id INT DEFAULT NULL COMMENT '用户上次选择的仓库ID'
                """))
                print("[数据库迁移] 添加字段: last_warehouse_id")
            
            # 检查并添加 full_name 字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'users' 
                AND COLUMN_NAME = 'full_name'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE users 
                    ADD COLUMN full_name VARCHAR(100) DEFAULT NULL COMMENT '用户姓名'
                """))
                print("[数据库迁移] 添加字段: full_name")
            
            # 检查并添加 status 字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'users' 
                AND COLUMN_NAME = 'status'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE users 
                    ADD COLUMN status VARCHAR(20) DEFAULT 'active' COMMENT '用户状态（active/frozen）'
                """))
                print("[数据库迁移] 添加字段: status")
            
            session.commit()
            print("[数据库迁移] users表迁移完成")
        except Exception as e:
            session.rollback()
            print(f"[数据库迁移] 失败: {e}")
            import traceback
            traceback.print_exc()
        finally:
            session.close()
    
    def _migrate_warehouse_tables(self):
        """迁移仓库相关表和字段"""
        from sqlalchemy import text
        session = self.get_session()
        try:
            # 检查warehouse表是否存在
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.TABLES 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'warehouse'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    CREATE TABLE warehouse (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        name VARCHAR(100) NOT NULL COMMENT '仓库名称',
                        description VARCHAR(500) COMMENT '仓库描述',
                        owner_id INT NOT NULL COMMENT '所属用户ID',
                        is_default INT DEFAULT 0 COMMENT '是否为默认仓库',
                        status VARCHAR(20) DEFAULT 'active' COMMENT '状态',
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        FOREIGN KEY (owner_id) REFERENCES users(id)
                    )
                """))
                print("[数据库迁移] 创建warehouse表")
            
            # 检查dialogue_session表是否存在
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.TABLES 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'dialogue_session'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    CREATE TABLE dialogue_session (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        session_id VARCHAR(100) UNIQUE NOT NULL COMMENT '会话唯一标识',
                        user_id INT COMMENT '所属用户ID',
                        warehouse_id INT COMMENT '关联仓库ID',
                        title VARCHAR(200) COMMENT '会话标题',
                        status VARCHAR(20) DEFAULT 'active' COMMENT '状态',
                        message_count INT DEFAULT 0 COMMENT '消息数量',
                        last_message_at DATETIME COMMENT '最后消息时间',
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        FOREIGN KEY (user_id) REFERENCES users(id),
                        FOREIGN KEY (warehouse_id) REFERENCES warehouse(id)
                    )
                """))
                print("[数据库迁移] 创建dialogue_session表")
            
            # 检查inventory表是否有warehouse_id字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'inventory' 
                AND COLUMN_NAME = 'warehouse_id'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE inventory 
                    ADD COLUMN warehouse_id INT COMMENT '所属仓库ID',
                    ADD FOREIGN KEY (warehouse_id) REFERENCES warehouse(id)
                """))
                print("[数据库迁移] inventory表添加warehouse_id字段")
            
            # 检查dialogue_history表是否有sequence_num字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'dialogue_history' 
                AND COLUMN_NAME = 'sequence_num'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE dialogue_history 
                    ADD COLUMN sequence_num INT DEFAULT 0 COMMENT '消息序号'
                """))
                print("[数据库迁移] dialogue_history表添加sequence_num字段")
            
            # 检查dialogue_history表是否有edit_history字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'dialogue_history' 
                AND COLUMN_NAME = 'edit_history'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE dialogue_history 
                    ADD COLUMN edit_history VARCHAR(4000) COMMENT '编辑历史'
                """))
                print("[数据库迁移] dialogue_history表添加edit_history字段")
            
            # 检查operation_logs表是否有warehouse_id字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'operation_logs' 
                AND COLUMN_NAME = 'warehouse_id'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE operation_logs 
                    ADD COLUMN warehouse_id INT COMMENT '仓库ID',
                    ADD COLUMN warehouse_name VARCHAR(100) COMMENT '仓库名称',
                    ADD COLUMN result_status VARCHAR(20) DEFAULT 'success' COMMENT '执行结果状态',
                    ADD COLUMN result_message VARCHAR(500) COMMENT '执行结果消息',
                    ADD COLUMN affected_items INT DEFAULT 0 COMMENT '影响的记录数'
                """))
                print("[数据库迁移] operation_logs表添加新字段")
            
            session.commit()
            print("[数据库迁移] 仓库相关表迁移完成")
        except Exception as e:
            session.rollback()
            print(f"[数据库迁移] 仓库表迁移失败: {e}")
            import traceback
            traceback.print_exc()
        finally:
            session.close()

    # ==================== 用户与登录相关操作 ====================
    def _migrate_operation_logs_table(self):
        """迁移operation_logs表，添加新增字段"""
        from sqlalchemy import text
        session = self.get_session()
        try:
            # 检查并添加 product_name 字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'operation_logs' 
                AND COLUMN_NAME = 'product_name'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE operation_logs 
                    ADD COLUMN product_name VARCHAR(200) COMMENT '商品名称'
                """))
                print("[数据库迁移] 添加字段: operation_logs.product_name")
            
            # 检查并添加 product_sku 字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'operation_logs' 
                AND COLUMN_NAME = 'product_sku'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE operation_logs 
                    ADD COLUMN product_sku VARCHAR(100) COMMENT '商品SKU'
                """))
                print("[数据库迁移] 添加字段: operation_logs.product_sku")
            
            # 检查并添加 quantity 字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'operation_logs' 
                AND COLUMN_NAME = 'quantity'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE operation_logs 
                    ADD COLUMN quantity INT COMMENT '操作数量'
                """))
                print("[数据库迁移] 添加字段: operation_logs.quantity")
            
            # 检查并添加 operation_data 字段
            result = session.execute(text("""
                SELECT COUNT(*) FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = DATABASE() 
                AND TABLE_NAME = 'operation_logs' 
                AND COLUMN_NAME = 'operation_data'
            """))
            if result.scalar() == 0:
                session.execute(text("""
                    ALTER TABLE operation_logs 
                    ADD COLUMN operation_data VARCHAR(2000) COMMENT '操作数据详情 (JSON)'
                """))
                print("[数据库迁移] 添加字段: operation_logs.operation_data")
            
            session.commit()
            print("[数据库迁移] operation_logs表迁移完成")
        except Exception as e:
            session.rollback()
            print(f"[数据库迁移] operation_logs表迁移失败: {e}")
        finally:
            session.close()

    def create_default_users(self):
        """
        创建默认管理员账户（如果不存在）
        仓库管理员：用户名 warehouse_admin，角色 operator
        后台管理员：用户名 backend_admin，角色 admin
        默认密码均为 123456
        """
        session = self.get_session()
        try:
            # 仓库管理员（对应仓库业务操作）
            warehouse_user = session.query(User).filter(User.username == "warehouse_admin").first()
            if not warehouse_user:
                warehouse_user = User(
                    username="warehouse_admin",
                    password_hash=generate_password_hash("123456"),
                    role="operator",
                )
                session.add(warehouse_user)

            # 后台管理员（对应系统管理）
            backend_user = session.query(User).filter(User.username == "backend_admin").first()
            if not backend_user:
                backend_user = User(
                    username="backend_admin",
                    password_hash=generate_password_hash("123456"),
                    role="admin",
                )
                session.add(backend_user)

            session.commit()
        except Exception as e:
            session.rollback()
            print(f"创建默认用户失败：{e}")
        finally:
            session.close()

    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        """根据用户名获取用户，返回字典而非ORM对象，避免session关闭后无法访问属性"""
        session = self.get_session()
        try:
            user = session.query(User).filter(User.username == username).first()
            if user:
                # 在session关闭前提取所有需要的属性
                # 使用 getattr 安全获取字段，避免字段不存在时报错
                
                # 处理 quick_commands 字段（可能是JSON字符串或列表）
                quick_commands = getattr(user, 'quick_commands', '[]')
                if isinstance(quick_commands, str):
                    try:
                        import json
                        quick_commands = json.loads(quick_commands) if quick_commands else []
                    except:
                        quick_commands = []
                
                return {
                    'id': user.id,
                    'username': user.username,
                    'password_hash': user.password_hash,
                    'full_name': getattr(user, 'full_name', None),
                    'role': user.role,
                    'status': getattr(user, 'status', 'active'),
                    'low_stock_threshold': user.low_stock_threshold,
                    'expiry_threshold_days': user.expiry_threshold_days,
                    'notes': user.notes,
                    'last_warehouse_id': getattr(user, 'last_warehouse_id', None),
                    'email': getattr(user, 'email', '') or '',
                    'phone': getattr(user, 'phone', '') or '',
                    'quick_commands': quick_commands or [],
                    'created_at': user.created_at.isoformat() if user.created_at else None,
                }
            return None
        except Exception as e:
            print(f"查询用户失败：{e}")
            import traceback
            traceback.print_exc()
            return None
        finally:
            session.close()

    def verify_user(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        """校验用户名和密码，返回用户字典或 None

        兼容两种情况：
        1）使用 werkzeug 生成的密码哈希；
        2）历史数据中直接存储明文密码（password_hash 即明文）。
        """
        print(f"[登录验证] 尝试验证用户: {username}")
        
        user = self.get_user_by_username(username)
        if not user:
            print(f"[登录验证] 用户不存在: {username}")
            return None

        stored = user.get('password_hash') or ""
        print(f"[登录验证] 找到用户，存储的密码哈希前缀: {stored[:20] if stored else '空'}...")
        
        # 情况 1：标准 werkzeug 哈希（一般以 'pbkdf2:' 等前缀开头）
        if stored.startswith(("pbkdf2:", "scrypt:", "argon2:")):
            print(f"[登录验证] 检测到哈希密码，使用werkzeug验证")
            if check_password_hash(stored, password):
                print(f"[登录验证] 哈希密码验证成功")
                return user
            print(f"[登录验证] 哈希密码验证失败")
            return None

        # 情况 2：数据库里保存的是明文密码，直接比对
        print(f"[登录验证] 检测到明文密码，直接比对")
        if stored == password:
            print(f"[登录验证] 明文密码验证成功")
            return user
        
        print(f"[登录验证] 明文密码验证失败")
        return None

    def create_user(self, username: str, password: str, role: str = "operator", 
                    full_name: str = None, status: str = "active") -> Optional[User]:
        """创建新用户（用于注册或管理员创建）
        
        Args:
            username: 用户名
            password: 密码
            role: 用户角色，默认为operator
            full_name: 用户姓名
            status: 用户状态，默认为active
            
        Returns:
            创建的User对象或None
        """
        session = self.get_session()
        try:
            # 避免重复用户名
            exists = session.query(User).filter(User.username == username).first()
            if exists:
                return None

            # 仅允许创建仓库管理员（operator），admin 账号由系统预置
            if role != "operator":
                role = "operator"

            user = User(
                username=username,
                password_hash=generate_password_hash(password),
                full_name=full_name,
                role=role,
                status=status,
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            return user
        except Exception as e:
            session.rollback()
            print(f"创建用户失败：{e}")
            return None
        finally:
            session.close()

    def update_user_alert_thresholds(self, username: str, low_stock_threshold: int = None, expiry_threshold_days: int = None) -> bool:
        """更新用户的库存预警阈值设置"""
        session = self.get_session()
        try:
            user = session.query(User).filter(User.username == username).first()
            if not user:
                return False
            
            if low_stock_threshold is not None:
                user.low_stock_threshold = low_stock_threshold
            if expiry_threshold_days is not None:
                user.expiry_threshold_days = expiry_threshold_days
            
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"更新用户阈值设置失败：{e}")
            return False
        finally:
            session.close()

    def get_user_alert_thresholds(self, username: str) -> Dict[str, int]:
        """获取用户的库存预警阈值设置"""
        session = self.get_session()
        try:
            user = session.query(User).filter(User.username == username).first()
            if user:
                return {
                    'low_stock_threshold': user.low_stock_threshold or 20,
                    'expiry_threshold_days': user.expiry_threshold_days or 5
                }
            return {'low_stock_threshold': 20, 'expiry_threshold_days': 5}
        except Exception as e:
            print(f"获取用户阈值设置失败：{e}")
            return {'low_stock_threshold': 20, 'expiry_threshold_days': 5}
        finally:
            session.close()

    def update_user_notes(self, username: str, notes: str) -> bool:
        """更新用户的个人笔记"""
        session = self.get_session()
        try:
            user = session.query(User).filter(User.username == username).first()
            if not user:
                return False
            
            # 限制字数
            if notes and len(notes) > 3000:
                notes = notes[:3000]
            
            user.notes = notes
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"更新用户笔记失败：{e}")
            return False
        finally:
            session.close()

    def get_user_notes(self, username: str) -> str:
        """获取用户的个人笔记"""
        session = self.get_session()
        try:
            user = session.query(User).filter(User.username == username).first()
            if user:
                return user.notes or ''
            return ''
        except Exception as e:
            print(f"获取用户笔记失败：{e}")
            return ''
        finally:
            session.close()

    def update_user_last_warehouse(self, username: str, warehouse_id: int) -> bool:
        """更新用户上次选择的仓库"""
        session = self.get_session()
        try:
            user = session.query(User).filter(User.username == username).first()
            if not user:
                return False
            
            user.last_warehouse_id = warehouse_id
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"更新用户仓库选择失败：{e}")
            return False
        finally:
            session.close()

    # ==================== 用户管理方法（管理员功能） ====================
    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        """根据用户ID获取用户信息
        
        Args:
            user_id: 用户ID
            
        Returns:
            用户字典或None
        """
        session = self.get_session()
        try:
            user = session.query(User).filter(User.id == user_id).first()
            if user:
                return {
                    'id': user.id,
                    'username': user.username,
                    'full_name': getattr(user, 'full_name', None),
                    'role': user.role,
                    'status': getattr(user, 'status', 'active'),
                    'low_stock_threshold': user.low_stock_threshold,
                    'expiry_threshold_days': user.expiry_threshold_days,
                    'notes': user.notes,
                    'last_warehouse_id': getattr(user, 'last_warehouse_id', None),
                    'created_at': user.created_at.isoformat() if user.created_at else None,
                }
            return None
        except Exception as e:
            print(f"查询用户失败：{e}")
            return None
        finally:
            session.close()

    def update_user_info(self, user_id: int, **kwargs) -> bool:
        """更新用户信息
        
        Args:
            user_id: 用户ID
            **kwargs: 要更新的字段，可包含：username, full_name, role, status
            
        Returns:
            是否更新成功
        """
        session = self.get_session()
        try:
            user = session.query(User).filter(User.id == user_id).first()
            if not user:
                return False
            
            # 允许更新的字段
            allowed_fields = ['username', 'full_name', 'role', 'status']
            for field, value in kwargs.items():
                if field in allowed_fields and value is not None:
                    # 对于username，需要检查是否重复
                    if field == 'username':
                        exists = session.query(User).filter(
                            User.username == value, User.id != user_id
                        ).first()
                        if exists:
                            print(f"用户名 {value} 已存在")
                            continue
                    setattr(user, field, value)
            
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"更新用户信息失败：{e}")
            return False
        finally:
            session.close()

    def update_user_password(self, user_id: int, password_hash: str) -> bool:
        """更新用户密码
        
        Args:
            user_id: 用户ID
            password_hash: 新密码的哈希值
            
        Returns:
            是否更新成功
        """
        session = self.get_session()
        try:
            user = session.query(User).filter(User.id == user_id).first()
            if not user:
                return False
            
            user.password_hash = password_hash
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"更新用户密码失败：{e}")
            return False
        finally:
            session.close()

    def freeze_user(self, user_id: int) -> bool:
        """冻结用户
        
        冻结后用户可登录但无法执行操作
        
        Args:
            user_id: 用户ID
            
        Returns:
            是否冻结成功
        """
        session = self.get_session()
        try:
            user = session.query(User).filter(User.id == user_id).first()
            if not user:
                return False
            
            # 不允许冻结管理员
            if user.role == 'admin':
                print("不允许冻结管理员账号")
                return False
            
            user.status = 'frozen'
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"冻结用户失败：{e}")
            return False
        finally:
            session.close()

    def unfreeze_user(self, user_id: int) -> bool:
        """解冻用户
        
        Args:
            user_id: 用户ID
            
        Returns:
            是否解冻成功
        """
        session = self.get_session()
        try:
            user = session.query(User).filter(User.id == user_id).first()
            if not user:
                return False
            
            user.status = 'active'
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"解冻用户失败：{e}")
            return False
        finally:
            session.close()

    def delete_user_permanently(self, user_id: int) -> bool:
        """永久删除用户（注销）
        
        注意：管理员账号不能被删除
        
        Args:
            user_id: 用户ID
            
        Returns:
            是否删除成功
        """
        session = self.get_session()
        try:
            user = session.query(User).filter(User.id == user_id).first()
            if not user:
                return False
            
            # 不允许删除管理员
            if user.role == 'admin':
                print("不允许删除管理员账号")
                return False
            
            session.delete(user)
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"删除用户失败：{e}")
            return False
        finally:
            session.close()

    def get_all_users(self) -> List[Dict[str, Any]]:
        """获取所有用户列表
        
        Returns:
            用户字典列表
        """
        session = self.get_session()
        try:
            users = session.query(User).all()
            result = []
            for user in users:
                # 获取用户负责的所有仓库（通过owner_id关联）
                warehouses = session.query(Warehouse).filter(
                    Warehouse.owner_id == user.id,
                    Warehouse.status == 'active'
                ).all()
                
                # 构建仓库名称列表
                warehouse_names = [w.name for w in warehouses]
                warehouse_ids = [w.id for w in warehouses]
                
                # 用于前端显示的仓库名称字符串
                if not warehouse_names:
                    warehouse_name_display = '-'
                elif len(warehouse_names) <= 2:
                    warehouse_name_display = '、'.join(warehouse_names)
                else:
                    # 如果仓库太多，只显示前2个+数量
                    warehouse_name_display = '、'.join(warehouse_names[:2]) + f' 等{len(warehouse_names)}个'
                
                result.append({
                    'id': user.id,
                    'username': user.username,
                    'full_name': getattr(user, 'full_name', None) or '-',
                    'role': user.role,
                    'status': getattr(user, 'status', 'active'),
                    'warehouse_name': warehouse_name_display,  # 用于表格显示的字符串
                    'warehouse_names': warehouse_names,  # 完整的仓库名称列表
                    'warehouse_ids': warehouse_ids,  # 仓库ID列表
                    'warehouse_count': len(warehouses),  # 仓库数量
                    'created_at': user.created_at.isoformat() if user.created_at else None,
                })
            return result
        except Exception as e:
            print(f"获取用户列表失败：{e}")
            return []
        finally:
            session.close()

    def query_user_by_id(self, user_id: int) -> Optional[User]:
        """根据 ID 查询用户"""
        session = self.get_session()
        try:
            user = session.query(User).filter(User.id == user_id).first()
            return user
        except Exception as e:
            print(f"查询用户失败：{e}")
            return None
        finally:
            session.close()

    # ==================== 操作日志记录 ====================
    def add_operation_log(self, operation_type: str, executed_by: str, 
                          voice_command: str = None, parsed_intent: str = None,
                          parsed_entities: str = None, warehouse_id: int = None,
                          warehouse_name: str = None, result_status: str = 'success',
                          result_message: str = None, affected_items: int = 0) -> OperationLog:
        """添加操作日志记录
        
        Args:
            operation_type: 操作类型（如 user_add, rule_create, system_config 等）
            executed_by: 执行人用户名
            voice_command: 语音指令原文（可选）
            parsed_intent: 解析的意图（可选）
            parsed_entities: 解析的实体JSON字符串（可选）
            warehouse_id: 仓库ID（可选）
            warehouse_name: 仓库名称（可选）
            result_status: 执行结果状态（success/failed）
            result_message: 执行结果消息（可选）
            affected_items: 影响的记录数（可选）
            
        Returns:
            创建的 OperationLog 对象
        """
        session = self.get_session()
        try:
            log = OperationLog(
                operation_type=operation_type,
                executed_by=executed_by,
                voice_command=voice_command,
                parsed_intent=parsed_intent,
                parsed_entities=parsed_entities,
                warehouse_id=warehouse_id,
                warehouse_name=warehouse_name,
                result_status=result_status,
                result_message=result_message,
                affected_items=affected_items
            )
            session.add(log)
            session.commit()
            # 刷新以获取生成的ID
            session.refresh(log)
            return log
        except Exception as e:
            session.rollback()
            print(f"[操作日志] 记录失败：{e}")
            raise
        finally:
            session.close()

    # ==================== 操作日志查询 ====================
    def query_operation_logs(self, limit: int = 100, username: str = None, is_admin: bool = False,
                              warehouse_id: int = None, page: int = 1, page_size: int = 20,
                              operation_type: str = None, result_status: str = None,
                              operator: str = None, product: str = None,
                              start_date = None, end_date = None) -> Dict[str, Any]:
        """按时间倒序查询操作日志

        Args:
            limit: 返回的最大记录数（用于兼容旧调用）
            username: 用户名（仓库管理员只查看自己的日志）
            is_admin: 是否为后台管理员（后台管理员可查看所有日志）
            warehouse_id: 仓库ID筛选
            page: 页码
            page_size: 每页数量
            operation_type: 操作类型筛选
            result_status: 操作结果状态筛选
            operator: 操作人筛选（管理员使用）
            product: 商品名称筛选（模糊匹配）
            start_date: 开始日期
            end_date: 结束日期
        
        Returns:
            包含logs、total、page、page_size的字典
        """
        session = self.get_session()
        try:
            query = session.query(OperationLog)

            # 如果不是后台管理员，只查询该用户自己的操作日志
            if not is_admin and username:
                query = query.filter(OperationLog.executed_by == username)
            
            # 操作人筛选（管理员使用）
            if operator and is_admin:
                query = query.filter(OperationLog.executed_by.ilike(f'%{operator}%'))
            
            # 仓库筛选
            if warehouse_id:
                query = query.filter(OperationLog.warehouse_id == warehouse_id)
            
            # 操作类型筛选
            if operation_type:
                query = query.filter(OperationLog.operation_type == operation_type)
            
            # 操作结果状态筛选
            if result_status:
                query = query.filter(OperationLog.result_status == result_status)
            
            # 商品名称筛选（模糊匹配product_name、product_sku或operation_data字段）
            if product:
                from sqlalchemy import or_
                query = query.filter(or_(
                    OperationLog.product_name.ilike(f'%{product}%'),
                    OperationLog.product_sku.ilike(f'%{product}%'),
                    OperationLog.voice_command.ilike(f'%{product}%'),
                    OperationLog.operation_data.ilike(f'%{product}%')
                ))
            
            # 日期范围筛选
            if start_date:
                query = query.filter(OperationLog.created_at >= start_date)
            if end_date:
                query = query.filter(OperationLog.created_at <= end_date)

            # 获取总数
            total = query.count()
            
            # 分页
            offset = (page - 1) * page_size
            logs = (
                query.order_by(OperationLog.created_at.desc())
                .offset(offset)
                .limit(page_size)
                .all()
            )
            
            return {
                'logs': [log.to_dict() for log in logs],
                'total': total,
                'page': page,
                'page_size': page_size,
                'total_pages': (total + page_size - 1) // page_size if page_size > 0 else 1
            }
        except Exception as e:
            print(f"查询操作日志失败：{e}")
            return {'logs': [], 'total': 0, 'page': 1, 'page_size': page_size, 'total_pages': 1}
        finally:
            session.close()
    
    # ==================== 仓库管理操作 ====================
    def get_warehouses_by_user(self, user_id: int) -> List[Dict[str, Any]]:
        """获取用户的所有仓库"""
        session = self.get_session()
        try:
            warehouses = session.query(Warehouse).filter(
                Warehouse.owner_id == user_id,
                Warehouse.status == 'active'
            ).order_by(Warehouse.is_default.desc(), Warehouse.created_at).all()
            return [w.to_dict() for w in warehouses]
        except Exception as e:
            print(f"获取仓库列表失败：{e}")
            return []
        finally:
            session.close()
    
    def get_warehouse_by_id(self, warehouse_id: int) -> Optional[Dict[str, Any]]:
        """根据ID获取仓库"""
        session = self.get_session()
        try:
            warehouse = session.query(Warehouse).filter(
                Warehouse.id == warehouse_id,
                Warehouse.status == 'active'
            ).first()
            return warehouse.to_dict() if warehouse else None
        except Exception as e:
            print(f"获取仓库失败：{e}")
            return None
        finally:
            session.close()
    
    def get_default_warehouse(self, user_id: int) -> Optional[Dict[str, Any]]:
        """获取用户的默认仓库"""
        session = self.get_session()
        try:
            warehouse = session.query(Warehouse).filter(
                Warehouse.owner_id == user_id,
                Warehouse.is_default == 1,
                Warehouse.status == 'active'
            ).first()
            return warehouse.to_dict() if warehouse else None
        except Exception as e:
            print(f"获取默认仓库失败：{e}")
            return None
        finally:
            session.close()
    
    def create_warehouse(self, name: str, owner_id: int, description: str = None, 
                        is_default: bool = False) -> Optional[Warehouse]:
        """创建新仓库"""
        session = self.get_session()
        try:
            # 如果设为默认仓库，先取消其他默认仓库
            if is_default:
                session.query(Warehouse).filter(
                    Warehouse.owner_id == owner_id,
                    Warehouse.is_default == 1
                ).update({'is_default': 0})
            
            warehouse = Warehouse(
                name=name,
                description=description,
                owner_id=owner_id,
                is_default=1 if is_default else 0,
                status='active'
            )
            session.add(warehouse)
            session.commit()
            session.refresh(warehouse)
            return warehouse
        except Exception as e:
            session.rollback()
            print(f"创建仓库失败：{e}")
            return None
        finally:
            session.close()
    
    def update_warehouse(self, warehouse_id: int, name: str = None,
                        description: str = None, is_default: bool = None, user_id: int = None) -> bool:
        """更新仓库信息"""
        session = self.get_session()
        try:
            warehouse = session.query(Warehouse).filter(
                Warehouse.id == warehouse_id
            ).first()
            if not warehouse:
                return False
                
            if name is not None:
                warehouse.name = name
            if description is not None:
                warehouse.description = description
                
            # 处理默认仓库设置
            if is_default is not None and user_id is not None:
                if is_default:
                    # 取消当前用户的所有默认仓库
                    session.query(Warehouse).filter(
                        Warehouse.owner_id == user_id,
                        Warehouse.is_default == 1
                    ).update({'is_default': 0})
                        
                    # 设置新的默认仓库
                    warehouse.is_default = 1
                        
                    # 同时更新用户的last_warehouse_id，确保下次登录时自动选择该仓库
                    user = session.query(User).filter(User.id == user_id).first()
                    if user:
                        user.last_warehouse_id = warehouse_id
                else:
                    # 如果取消默认，且这是当前默认仓库
                    if warehouse.is_default == 1:
                        warehouse.is_default = 0
                
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"更新仓库失败：{e}")
            return False
        finally:
            session.close()
    
    def set_default_warehouse(self, warehouse_id: int, user_id: int) -> bool:
        """设置默认仓库"""
        session = self.get_session()
        try:
            # 验证仓库是否存在且属于该用户
            warehouse = session.query(Warehouse).filter(
                Warehouse.id == warehouse_id,
                Warehouse.owner_id == user_id
            ).first()
            if not warehouse:
                return False
            
            # 取消当前默认仓库
            session.query(Warehouse).filter(
                Warehouse.owner_id == user_id,
                Warehouse.is_default == 1
            ).update({'is_default': 0})
            
            # 设置新的默认仓库
            warehouse.is_default = 1
            
            # 同时更新用户的last_warehouse_id，确保下次登录时自动选择该仓库
            user = session.query(User).filter(User.id == user_id).first()
            if user:
                user.last_warehouse_id = warehouse_id
            
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"设置默认仓库失败：{e}")
            return False
        finally:
            session.close()
    
    def delete_warehouse(self, warehouse_id: int) -> bool:
        """删除仓库（软删除），需先清空库存"""
        session = self.get_session()
        try:
            # 检查是否还有库存
            inventory_count = session.query(InventoryItem).filter(
                InventoryItem.warehouse_id == warehouse_id
            ).count()
            
            if inventory_count > 0:
                return False  # 还有库存，不能删除
            
            warehouse = session.query(Warehouse).filter(
                Warehouse.id == warehouse_id
            ).first()
            if not warehouse:
                return False
            
            warehouse.status = 'deleted'
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"删除仓库失败：{e}")
            return False
        finally:
            session.close()
    
    def get_warehouse_inventory_count(self, warehouse_id: int) -> int:
        """获取仓库的库存数量"""
        session = self.get_session()
        try:
            return session.query(InventoryItem).filter(
                InventoryItem.warehouse_id == warehouse_id
            ).count()
        except Exception as e:
            print(f"获取库存数量失败：{e}")
            return 0
        finally:
            session.close()
    
    def ensure_user_has_warehouse(self, user_id: int) -> Optional[Dict[str, Any]]:
        """确保用户有默认仓库，如果没有则创建"""
        default_warehouse = self.get_default_warehouse(user_id)
        if default_warehouse:
            return default_warehouse
        
        # 创建默认仓库
        warehouse = self.create_warehouse(
            name="默认仓库",
            owner_id=user_id,
            description="系统自动创建的默认仓库",
            is_default=True
        )
        return warehouse.to_dict() if warehouse else None
    
    # ==================== 对话会话管理操作 ====================
    def create_dialogue_session(self, session_id: str, user_id: int = None,
                                warehouse_id: int = None, title: str = None) -> Optional[DialogueSession]:
        """创建新对话会话"""
        session = self.get_session()
        try:
            dialogue_session = DialogueSession(
                session_id=session_id,
                user_id=user_id,
                warehouse_id=warehouse_id,
                title=title or f"新对话",
                status='active',
                message_count=0
            )
            session.add(dialogue_session)
            session.commit()
            session.refresh(dialogue_session)
            return dialogue_session
        except Exception as e:
            session.rollback()
            print(f"创建会话失败：{e}")
            return None
        finally:
            session.close()
    
    def get_dialogue_sessions(self, user_id: int, limit: int = 50) -> List[Dict[str, Any]]:
        """获取用户的对话会话列表，包含最后一条用户消息"""
        session = self.get_session()
        try:
            # MySQL 不支持 NULLS FIRST，但 DESC 排序默认会将 NULL 值排在前面
            # 使用 case 表达式显式控制 NULL 排序顺序
            from sqlalchemy import case
            sessions = session.query(DialogueSession).filter(
                DialogueSession.user_id == user_id,
                DialogueSession.status == 'active'
            ).order_by(
                case((DialogueSession.last_message_at.is_(None), 0), else_=1),
                DialogueSession.last_message_at.desc(),
                DialogueSession.created_at.desc()
            ).limit(limit).all()
            
            result = []
            for s in sessions:
                session_dict = s.to_dict()
                # 获取该会话最后一条用户消息
                last_user_msg = session.query(DialogueHistory).filter(
                    DialogueHistory.session_id == s.session_id,
                    DialogueHistory.role == 'user',
                    DialogueHistory.status == 'active'
                ).order_by(DialogueHistory.created_at.desc()).first()
                
                if last_user_msg:
                    session_dict['last_message'] = last_user_msg.content
                else:
                    session_dict['last_message'] = s.title
                
                result.append(session_dict)
            
            return result
        except Exception as e:
            print(f"获取会话列表失败：{e}")
            return []
        finally:
            session.close()
    
    def get_dialogue_session_by_id(self, session_id: str) -> Optional[Dict[str, Any]]:
        """根据session_id获取会话"""
        session = self.get_session()
        try:
            dialogue_session = session.query(DialogueSession).filter(
                DialogueSession.session_id == session_id,
                DialogueSession.status == 'active'
            ).first()
            return dialogue_session.to_dict() if dialogue_session else None
        except Exception as e:
            print(f"获取会话失败：{e}")
            return None
        finally:
            session.close()
    
    def update_dialogue_session(self, session_id: str, title: str = None) -> bool:
        """更新会话信息"""
        session = self.get_session()
        try:
            dialogue_session = session.query(DialogueSession).filter(
                DialogueSession.session_id == session_id
            ).first()
            if not dialogue_session:
                return False
            
            if title is not None:
                dialogue_session.title = title
            
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"更新会话失败：{e}")
            return False
        finally:
            session.close()
    
    def delete_dialogue_session(self, session_id: str) -> bool:
        """删除对话会话（软删除）"""
        session = self.get_session()
        try:
            dialogue_session = session.query(DialogueSession).filter(
                DialogueSession.session_id == session_id
            ).first()
            if not dialogue_session:
                return False
            
            dialogue_session.status = 'deleted'
            # 同时软删除该会话的所有消息
            session.query(DialogueHistory).filter(
                DialogueHistory.session_id == session_id
            ).update({'status': 'deleted'})
            
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"删除会话失败：{e}")
            return False
        finally:
            session.close()
    
    def update_session_message_count(self, session_id: str) -> None:
        """更新会话的消息数量和最后消息时间"""
        session = self.get_session()
        try:
            # 统计活跃消息数量
            count = session.query(DialogueHistory).filter(
                DialogueHistory.session_id == session_id,
                DialogueHistory.status == 'active'
            ).count()
            
            dialogue_session = session.query(DialogueSession).filter(
                DialogueSession.session_id == session_id
            ).first()
            
            if dialogue_session:
                dialogue_session.message_count = count
                dialogue_session.last_message_at = datetime.now()
                session.commit()
        except Exception as e:
            session.rollback()
            print(f"更新会话消息数量失败：{e}")
        finally:
            session.close()
    
    def reorder_dialogue_messages(self, session_id: str, message_orders: List[Dict[str, int]]) -> bool:
        """重新排序对话消息
        
        Args:
            session_id: 会话ID
            message_orders: 消息顺序列表，格式为 [{'id': 1, 'sequence_num': 1}, ...]
        """
        session = self.get_session()
        try:
            for item in message_orders:
                session.query(DialogueHistory).filter(
                    DialogueHistory.id == item['id'],
                    DialogueHistory.session_id == session_id
                ).update({'sequence_num': item['sequence_num']})
            
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"重排消息顺序失败：{e}")
            return False
        finally:
            session.close()
    
    # 库存相关操作
    def add_inventory(self, spec_name: str, name: str, location: str, quantity: int, 
                      sku: str = '个', category: str = None, description: str = None, 
                      expiry_days: int = None, is_on_sale: int = 1,
                      batch_number: str = None, user: str = None, warehouse_id: int = None) -> Optional[InventoryItem]:
        """
        添加库存（合并商品信息）
        
        执行商品入库操作，创建新的库存记录，支持以下功能：
        1. 自动生成库存ID（填充空隙）
        2. 自动生成规格名（基于商品名称的拼音）
        3. 自动生成批次号
        4. 输入验证和清理
        5. 设置默认值
        
        Args:
            spec_name: 规格名（如果为None则自动生成）
            name: 商品名称
            location: 货位位置
            quantity: 库存数量
            sku: 计量单位（默认为"个"）
            category: 商品类别
            description: 商品描述
            expiry_days: 保质期（天数）
            is_on_sale: 是否上架（1上架，0下架，默认1）
            batch_number: 批次号（如果为None则自动生成）
            user: 操作用户
            warehouse_id: 所属仓库ID
            
        Returns:
            InventoryItem: 创建的库存记录对象，失败则返回None
        """

        # 输入验证和清理
        valid_quantity = validate_quantity(quantity)
        if valid_quantity is None:
            print("添加库存失败：数量无效")
            return None
        
        # 清理字符串输入
        name = sanitize_input(name, max_length=200)
        spec_name = sanitize_input(spec_name, max_length=100)
        location = sanitize_input(location, max_length=50)
        sku = sanitize_input(sku, max_length=50) or '个'
        category = sanitize_input(category, max_length=100) if category else None
        description = sanitize_input(description, max_length=500) if description else None
        batch_number = sanitize_input(batch_number, max_length=100) if batch_number else None
        user = sanitize_input(user, max_length=100) if user else None
        
        if not name:
            print("添加库存失败：商品名称不能为空")
            return None
        
        session = self.get_session()
        try:
            # 生成ID（填充空隙）
            new_id = self._generate_id(session)

            # 如果没有提供规格名，根据名称自动生成
            if not spec_name:
                spec_name = self._generate_spec_name(session, name)

            # 如果没有提供批次号，自动生成
            if not batch_number:
                batch_number = self._generate_batch_number(session)

            # 设置默认值
            if not category:
                category = "未设置"
            if not location:
                location = "未设置"
            if not sku:
                sku = "个"

            inventory = InventoryItem(
                id=new_id,
                spec_name=spec_name,
                name=name,
                sku=sku,
                category=category,
                description=description,
                location=location,
                quantity=valid_quantity,
                expiry_days=expiry_days,
                is_on_sale=is_on_sale,
                batch_number=batch_number,
                user=user,
                warehouse_id=warehouse_id,
                created_at=datetime.now()  # 明确设置入库时间，确保库龄计算准确
            )
            session.add(inventory)
            session.commit()
            session.refresh(inventory)
            return inventory
        except Exception as e:
            session.rollback()
            print(f"添加库存失败：{e}")
            import traceback
            traceback.print_exc()
            return None
        finally:
            session.close()
    
    def _generate_id(self, session) -> int:
        """生成ID，优先填充空隙，没有空隙则按升序创建"""
        try:
            # 获取所有现有ID并排序
            existing_ids = session.query(InventoryItem.id).order_by(InventoryItem.id.asc()).all()
            existing_ids = [id[0] for id in existing_ids]
            
            if not existing_ids:
                return 1
            
            # 检查是否有空隙
            for i in range(len(existing_ids) - 1):
                if existing_ids[i + 1] - existing_ids[i] > 1:
                    # 发现空隙，返回空隙中的第一个ID
                    return existing_ids[i] + 1
            
            # 没有空隙，返回最大ID + 1
            return existing_ids[-1] + 1
        except Exception as e:
            print(f"生成ID失败：{e}")
            # 如果失败，使用当前最大ID + 1
            from sqlalchemy import func
            max_id = session.query(func.max(InventoryItem.id)).scalar()
            return (max_id or 0) + 1
    
    def _generate_batch_number(self, session) -> str:
        """生成批次号，格式为 BATCH0001，按序递增，不受删除影响"""
        try:
            # 查询当前最大的批次号
            from sqlalchemy import func
            result = session.query(func.max(InventoryItem.batch_number)).scalar()

            if result and result.startswith('BATCH'):
                try:
                    current_num = int(result[5:])
                    new_num = current_num + 1
                except ValueError:
                    new_num = 1
            else:
                new_num = 1

            return f"BATCH{new_num:04d}"
        except Exception as e:
            print(f"生成批次号失败：{e}")
            return "BATCH0001"

    def _generate_spec_name(self, session, name: str) -> str:
        """
        生成规格名，格式为：货物拼音 + 6位随机数字
        如：pingguo123456
        如果重复则重新生成
        """
        try:
            # 获取货物名称的拼音
            if lazy_pinyin and name:
                # 转换为拼音并拼接
                pinyin_list = lazy_pinyin(name)
                pinyin = ''.join(pinyin_list).lower()
                # 限制长度，避免编码过长
                pinyin = pinyin[:20]  # 最多取20个字符
            else:
                # 如果没有pypinyin或名称为空，使用默认前缀
                pinyin = "HW"

            # 最大尝试次数，防止无限循环
            max_attempts = 10
            for _ in range(max_attempts):
                # 生成6位随机数字
                random_digits = ''.join(random.choices(string.digits, k=6))
                spec_name = f"{pinyin}{random_digits}"

                # 检查是否已存在
                existing = session.query(InventoryItem).filter(
                    InventoryItem.spec_name == spec_name
                ).first()

                if not existing:
                    return spec_name

            # 如果多次尝试都重复，添加时间戳后缀
            from datetime import datetime
            timestamp = datetime.now().strftime('%H%M%S')
            random_digits = ''.join(random.choices(string.digits, k=3))
            return f"{pinyin}{timestamp}{random_digits}"

        except Exception as e:
            print(f"生成规格名失败：{e}")
            # 使用随机编码作为后备
            random_digits = ''.join(random.choices(string.digits, k=8))
            return f"HW{random_digits}"

    def query_inventory_by_spec_name(self, spec_name: str) -> List[InventoryItem]:
        """根据规格名查询库存"""
        session = self.get_session()
        try:
            items = session.query(InventoryItem).filter(InventoryItem.spec_name == spec_name).all()
            return items
        except Exception as e:
            print(f"查询库存失败：{e}")
            return []
        finally:
            session.close()

    def query_inventory_by_product_code(self, product_code: str) -> List[InventoryItem]:
        """根据规格名查询库存（兼容旧方法名）"""
        return self.query_inventory_by_spec_name(product_code)

    def query_inventory_by_sku(self, sku: str, warehouse_id: int = None) -> List[InventoryItem]:
        """根据SKU查询库存（兼容方法，实际查询spec_name）"""
        # SKU字段现在存储计量单位，此方法用于兼容旧代码调用
        # 实际根据spec_name或name查询
        # 输入清理
        sku = sanitize_input(sku, max_length=100, allow_wildcard=True)
        if not sku:
            return []
        
        session = self.get_session()
        try:
            # 先尝试按spec_name查询
            query = session.query(InventoryItem).filter(InventoryItem.spec_name == sku)
            if warehouse_id:
                query = query.filter(InventoryItem.warehouse_id == warehouse_id)
            items = query.all()
            if items:
                return items
            # 如果没有结果，尝试按name查询（使用参数化查询防止SQL注入）
            from sqlalchemy import text
            query = session.query(InventoryItem).filter(
                InventoryItem.name.like(text(':pattern'))
            ).params(pattern=f'%{sku}%')
            if warehouse_id:
                query = query.filter(InventoryItem.warehouse_id == warehouse_id)
            items = query.all()
            return items
        except Exception as e:
            print(f"查询库存失败：{e}")
            return []
        finally:
            session.close()
    
    def query_inventory_by_name(self, name: str, warehouse_id: int = None) -> List[InventoryItem]:
        """根据商品名称查询库存"""
        # 输入清理
        name = sanitize_input(name, max_length=200, allow_wildcard=True)
        if not name:
            return []
        
        session = self.get_session()
        try:
            # 使用参数化查询
            from sqlalchemy import text
            query = session.query(InventoryItem).filter(
                InventoryItem.name.like(text(':pattern'))
            ).params(pattern=f'%{name}%')
            
            # 如果指定了仓库ID，过滤该仓库的库存
            if warehouse_id:
                query = query.filter(InventoryItem.warehouse_id == warehouse_id)
            
            items = query.all()
            return items
        except Exception as e:
            print(f"查询库存失败：{e}")
            return []
        finally:
            session.close()
    
    def query_inventory_by_id(self, item_id) -> Optional[Dict[str, Any]]:
        """根据ID查询单个库存项"""
        # 验证ID
        valid_id = validate_id(item_id)
        if not valid_id:
            return None
        
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == valid_id).first()
            if item:
                return {
                    'id': item.id,
                    'spec_name': item.spec_name,
                    'name': item.name,
                    'category': item.category,
                    'location': item.location,
                    'quantity': item.quantity,
                    'sku': item.sku,
                    'expiry_days': item.expiry_days,
                    'is_on_sale': item.is_on_sale,
                    'batch_number': item.batch_number,
                    'user': item.user,
                    'created_at': item.created_at.isoformat() if item.created_at else None
                }
            return None
        except Exception as e:
            print(f"查询库存失败：{e}")
            return None
        finally:
            session.close()
    
    def query_inventory_by_location(self, location: str) -> List[InventoryItem]:
        """根据货位查询库存"""
        session = self.get_session()
        try:
            items = session.query(InventoryItem).filter(InventoryItem.location == location).all()
            return items
        except Exception as e:
            print(f"查询库存失败：{e}")
            return []
        finally:
            session.close()

    def get_inventory_alerts(self, warehouse_id: int = None) -> Dict[str, List[Dict[str, Any]]]:
        """
        获取库存预警信息
        
        包括：
        - 低库存预警（库存数量低于阈值）
        - 即将过期预警（商品即将在指定天数内过期）
        
        Args:
            warehouse_id: 可选的仓库ID筛选
            
        Returns:
            包含低库存和即将过期商品的字典
        """
        session = self.get_session()
        try:
            alerts = {
                'low_stock': [],
                'expiring_soon': []
            }
            
            # 获取所有库存
            query = session.query(InventoryItem)
            if warehouse_id:
                query = query.filter(InventoryItem.warehouse_id == warehouse_id)
            items = query.all()
            
            # 按商品名分组统计
            product_stats = {}
            for item in items:
                name = item.name
                if name not in product_stats:
                    product_stats[name] = {
                        'total_quantity': 0,
                        'items': [],
                        'threshold': getattr(item, 'min_stock_threshold', 10) or 10
                    }
                product_stats[name]['total_quantity'] += item.quantity
                product_stats[name]['items'].append(item)
            
            # 检查低库存
            for name, stats in product_stats.items():
                if stats['total_quantity'] < stats['threshold']:
                    alerts['low_stock'].append({
                        'name': name,
                        'total_quantity': stats['total_quantity'],
                        'threshold': stats['threshold']
                    })
            
            # 检查即将过期（30天内）
            from datetime import datetime, timedelta
            expiry_threshold = datetime.now() + timedelta(days=30)
            
            for item in items:
                expiry_date = getattr(item, 'expiry_date', None)
                if expiry_date and isinstance(expiry_date, datetime):
                    if expiry_date <= expiry_threshold and expiry_date >= datetime.now():
                        days_until_expiry = (expiry_date - datetime.now()).days
                        alerts['expiring_soon'].append({
                            'name': item.name,
                            'days_until_expiry': days_until_expiry,
                            'expiry_date': expiry_date.strftime('%Y-%m-%d')
                        })
            
            return alerts
        except Exception as e:
            print(f"获取库存预警失败：{e}")
            return {'low_stock': [], 'expiring_soon': []}
        finally:
            session.close()

    def query_recent_inventory_by_user(self, username: str, warehouse_id: int = None, limit: int = 5) -> List[InventoryItem]:
        """
        查询指定用户最近操作的库存记录
        
        Args:
            username: 用户名
            warehouse_id: 可选的仓库ID筛选
            limit: 返回记录数量限制
            
        Returns:
            最近操作的库存项列表，按创建时间倒序排列
        """
        session = self.get_session()
        try:
            query = session.query(InventoryItem).filter(InventoryItem.user == username)
            if warehouse_id:
                query = query.filter(InventoryItem.warehouse_id == warehouse_id)
            items = query.order_by(InventoryItem.created_at.desc()).limit(limit).all()
            return items
        except Exception as e:
            print(f"查询最近库存失败：{e}")
            return []
        finally:
            session.close()

    def update_inventory_quantity(self, item_id, quantity) -> bool:
        """更新库存数量"""
        # 验证输入
        valid_id = validate_id(item_id)
        valid_quantity = validate_quantity(quantity)
        if valid_id is None or valid_quantity is None:
            return False
        
        session = self.get_session()
        try:
            inventory = session.query(InventoryItem).filter(InventoryItem.id == valid_id).first()
            
            if inventory:
                inventory.quantity = valid_quantity
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            print(f"更新库存失败：{e}")
            return False
        finally:
            session.close()
    
    def query_all_inventory(self, warehouse_id: int = None) -> List[Any]:
        """查询所有库存
        
        Args:
            warehouse_id: 可选的仓库ID筛选
            
        Returns:
            库存项列表
        """
        session = self.get_session()
        try:
            query = session.query(InventoryItem)
            if warehouse_id:
                query = query.filter(InventoryItem.warehouse_id == warehouse_id)
            items = query.all()
            return items
        except Exception as e:
            print(f"查询所有库存失败：{e}")
            return []
        finally:
            session.close()

    def query_inventory_for_user(self, username: Optional[str], is_admin: bool = False, 
                                  warehouse_id: int = None) -> List[Dict[str, Any]]:
        """
        按用户和角色查询库存：
        - 后台管理员（is_admin=True）：返回所有库存
        - 仓库管理员（is_admin=False）：只返回 user 等于其用户名的库存记录
        - 支持按仓库ID过滤
        结果按ID升序排列
        """
        session = self.get_session()
        try:
            query = session.query(InventoryItem).order_by(InventoryItem.id.asc())
            if not is_admin and username:
                query = query.filter(InventoryItem.user == username)
            if warehouse_id:
                query = query.filter(InventoryItem.warehouse_id == warehouse_id)
            items = query.all()
            return [item.to_dict() for item in items]
        except Exception as e:
            print(f"按用户查询库存失败：{e}")
            return []
        finally:
            session.close()
    
    def get_inventory_by_id(self, item_id: int) -> Optional[InventoryItem]:
        """根据 ID 获取库存记录"""
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            return item
        except Exception as e:
            print(f"查询库存失败：{e}")
            return None
        finally:
            session.close()

    def delete_inventory(self, item_id) -> bool:
        """根据 ID 删除库存记录"""
        # 验证ID
        valid_id = validate_id(item_id)
        if not valid_id:
            return False
        
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == valid_id).first()
            if item:
                session.delete(item)
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            print(f"删除库存失败：{e}")
            return False
        finally:
            session.close()

    def delete_inventory_by_spec_name(self, spec_name: str) -> bool:
        """根据规格名删除所有相关库存记录"""
        session = self.get_session()
        try:
            items = session.query(InventoryItem).filter(InventoryItem.spec_name == spec_name).all()
            for item in items:
                session.delete(item)
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"按规格名删除库存失败：{e}")
            return False
        finally:
            session.close()

    def delete_inventory_by_product_code(self, product_code: str) -> bool:
        """根据规格名删除库存（兼容旧方法名）"""
        return self.delete_inventory_by_spec_name(product_code)

    def decrease_inventory_quantity(self, item_id: int, quantity_to_decrease: int) -> Dict[str, Any]:
        """
        减少库存数量（出库操作）

        Args:
            item_id: 库存记录ID
            quantity_to_decrease: 要减少的数量

        Returns:
            {
                'success': bool,
                'message': str,
                'new_quantity': int
            }
        """
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if not item:
                return {'success': False, 'message': '库存记录不存在'}

            current_quantity = item.quantity or 0
            decrease_amount = validate_quantity(quantity_to_decrease)

            if decrease_amount is None or decrease_amount <= 0:
                return {'success': False, 'message': '无效的数量'}

            if current_quantity < decrease_amount:
                return {'success': False, 'message': f'库存不足，当前库存：{current_quantity}，尝试出库：{decrease_amount}'}

            # 减少数量（保持记录不删除）
            item.quantity = current_quantity - decrease_amount
            session.commit()

            return {
                'success': True,
                'message': f'出库成功，出库数量：{decrease_amount}，剩余库存：{item.quantity}',
                'new_quantity': item.quantity
            }
        except Exception as e:
            session.rollback()
            print(f"减少库存数量失败：{e}")
            import traceback
            traceback.print_exc()
            return {'success': False, 'message': f'出库失败：{str(e)}'}
        finally:
            session.close()

    def update_inventory_quantity(self, item_id: int, quantity: int) -> bool:
        """更新库存数量"""
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item:
                item.quantity = quantity
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            print(f"更新库存数量失败：{e}")
            return False
        finally:
            session.close()

    def update_inventory_location(self, item_id: int, location: str) -> bool:
        """更新库存货位"""
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item:
                item.location = location
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            print(f"更新库存货位失败：{e}")
            return False
        finally:
            session.close()

    def update_inventory_category(self, item_id: int, category: str) -> bool:
        """更新库存商品类别"""
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item:
                item.category = category
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            print(f"更新库存类别失败：{e}")
            return False
        finally:
            session.close()

    def update_inventory_sku(self, item_id: int, sku: str) -> bool:
        """更新库存计量单位（sku）"""
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item:
                item.sku = sku
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            print(f"更新计量单位失败：{e}")
            return False
        finally:
            session.close()

    def update_inventory_expiry_days(self, item_id: int, expiry_days: int) -> bool:
        """更新库存保质期"""
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item:
                item.expiry_days = expiry_days
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            print(f"更新保质期失败：{e}")
            return False
        finally:
            session.close()

    def update_inventory_expiry_date(self, item_id: int, expiry_date_str: str) -> bool:
        """根据过期日期更新库存保质期天数
        
        Args:
            item_id: 库存记录ID
            expiry_date_str: 过期日期字符串，格式如 "2024-12-31" 或 "2024年12月31日"
        """
        from datetime import datetime
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item and item.created_at:
                # 解析过期日期
                expiry_date_str = expiry_date_str.replace('年', '-').replace('月', '-').replace('日', '').strip()
                if ' ' in expiry_date_str:
                    expiry_date_str = expiry_date_str.split(' ')[0]
                
                try:
                    expiry_date = datetime.strptime(expiry_date_str, '%Y-%m-%d')
                    # 计算从创建日期到过期日期的天数
                    delta = expiry_date - item.created_at
                    expiry_days = max(1, delta.days)  # 至少1天
                    item.expiry_days = expiry_days
                    session.commit()
                    return True
                except ValueError:
                    print(f"日期格式错误：{expiry_date_str}")
                    return False
            return False
        except Exception as e:
            session.rollback()
            print(f"更新过期日期失败：{e}")
            return False
        finally:
            session.close()

    def update_inventory_on_sale_status(self, item_id: int, is_on_sale: int) -> bool:
        """更新库存上架状态"""
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item:
                item.is_on_sale = is_on_sale
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            print(f"更新上架状态失败：{e}")
            return False
        finally:
            session.close()

    def update_inventory_on_sale_quantity(self, item_id: int, on_sale_quantity: int) -> bool:
        """更新库存上架数量"""
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item:
                # 上架数量不能超过库存数量
                if on_sale_quantity > item.quantity:
                    on_sale_quantity = item.quantity
                item.on_sale_quantity = on_sale_quantity
                # 如果上架数量大于0，自动设置为上架状态
                if on_sale_quantity > 0:
                    item.is_on_sale = 1
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            print(f"更新上架数量失败：{e}")
            return False
        finally:
            session.close()

    def update_inventory_price(self, item_id: int, price: str) -> bool:
        """更新商品价格"""
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item:
                item.price = price
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            print(f"更新价格失败：{e}")
            return False
        finally:
            session.close()

    def update_inventory_batch_number(self, item_id: int, batch_number: str) -> bool:
        """更新库存批次号"""
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item:
                item.batch_number = batch_number
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            print(f"更新批次号失败：{e}")
            return False
        finally:
            session.close()

    def update_inventory_user(self, item_id: int, user: str) -> bool:
        """更新库存负责人"""
        session = self.get_session()
        try:
            item = session.query(InventoryItem).filter(InventoryItem.id == item_id).first()
            if item:
                item.user = user
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            print(f"更新负责人失败：{e}")
            return False
        finally:
            session.close()

    def query_inventory_alerts(self, low_stock_threshold: int = 20, expiry_threshold_days: int = 5, 
                               username: str = None, is_admin: bool = False) -> Dict[str, Any]:
        """
        查询库存预警信息
        
        Args:
            low_stock_threshold: 低库存阈值（默认20）
            expiry_threshold_days: 保质期预警天数（默认5天）
            username: 用户名（仓库管理员只查看自己的预警）
            is_admin: 是否为后台管理员
            
        Returns:
            {
                'low_stock': [...],  # 库存不足预警（按商品名称+单位汇总）
                'expiring_soon': [...]  # 即将过期预警
            }
        """
        from datetime import datetime, timedelta
        from collections import defaultdict
        
        session = self.get_session()
        try:
            # 基础查询
            base_query = session.query(InventoryItem)
            if not is_admin and username:
                base_query = base_query.filter(InventoryItem.user == username)
            
            # 1. 低库存预警：按商品名称+单位汇总，检查总数量是否 < 阈值
            all_items = base_query.all()
            
            # 按商品名称+单位分组，计算总数量
            product_totals = defaultdict(lambda: {'items': [], 'total_quantity': 0})
            for item in all_items:
                key = (item.name, item.sku or '')  # 商品名称+单位作为唯一标识
                product_totals[key]['items'].append(item)
                product_totals[key]['total_quantity'] += item.quantity
            
            low_stock_alerts = []
            for (name, sku), data in product_totals.items():
                total_qty = data['total_quantity']
                if total_qty < low_stock_threshold:
                    unit_str = f'（单位：{sku}）' if sku else ''
                    # 获取该商品的所有批次信息
                    batches_info = []
                    for item in data['items']:
                        if item.quantity > 0:  # 只显示有库存的批次
                            batches_info.append({
                                'spec_name': item.spec_name,
                                'quantity': item.quantity,
                                'location': item.location
                            })
                    
                    low_stock_alerts.append({
                        'name': name,
                        'sku': sku,
                        'total_quantity': total_qty,
                        'unit_str': unit_str,
                        'alert_type': 'low_stock',
                        'alert_message': f'{name}{unit_str} 库存不足，当前总库存：{total_qty} {sku or "个"}',
                        'batches': batches_info  # 批次详情
                    })
            
            # 2. 即将过期预警：按单个批次检查（保质期预警需要具体到批次）
            expiring_soon_alerts = []
            now = datetime.now()
            
            for item in all_items:
                if item.created_at and item.expiry_days:
                    expiry_date = item.created_at + timedelta(days=item.expiry_days)
                    remaining_days = (expiry_date - now).days
                    
                    if remaining_days <= expiry_threshold_days:
                        expiring_soon_alerts.append({
                            'id': item.id,
                            'name': item.name,
                            'spec_name': item.spec_name,
                            'quantity': item.quantity,
                            'sku': item.sku,
                            'location': item.location,
                            'created_at': item.created_at.isoformat() if item.created_at else None,
                            'expiry_days': item.expiry_days,
                            'remaining_days': remaining_days,
                            'expiry_date': expiry_date.isoformat(),
                            'alert_type': 'expiring_soon',
                            'alert_message': f'{item.name}（{item.spec_name}）即将过期，剩余 {remaining_days} 天' if remaining_days > 0 else f'{item.name}（{item.spec_name}）已过期 {abs(remaining_days)} 天'
                        })
            
            return {
                'low_stock': low_stock_alerts,
                'expiring_soon': expiring_soon_alerts
            }
        except Exception as e:
            print(f"查询库存预警失败：{e}")
            import traceback
            traceback.print_exc()
            return {'low_stock': [], 'expiring_soon': []}
        finally:
            session.close()

    def query_inventory_by_name_with_batches(self, name: str, username: str = None, is_admin: bool = False) -> List[Dict[str, Any]]:
        """
        根据商品名称查询所有批次的库存，包含入库时间和保质期信息
        
        Returns:
            同一商品名下所有批次的详细信息
        """
        from datetime import datetime, timedelta
        
        session = self.get_session()
        try:
            query = session.query(InventoryItem).filter(InventoryItem.name == name)
            if not is_admin and username:
                query = query.filter(InventoryItem.user == username)
            
            items = query.order_by(InventoryItem.created_at.desc()).all()
            
            result = []
            now = datetime.now()
            for item in items:
                remaining_days = None
                expiry_date = None
                if item.created_at and item.expiry_days:
                    expiry_date = item.created_at + timedelta(days=item.expiry_days)
                    remaining_days = (expiry_date - now).days
                
                result.append({
                    'id': item.id,
                    'spec_name': item.spec_name,
                    'name': item.name,
                    'quantity': item.quantity,
                    'sku': item.sku,
                    'location': item.location,
                    'batch_number': item.batch_number,
                    'created_at': item.created_at.isoformat() if item.created_at else None,
                    'expiry_days': item.expiry_days,
                    'expiry_date': expiry_date.isoformat() if expiry_date else None,
                    'remaining_days': remaining_days,
                    'is_on_sale': item.is_on_sale,
                    'user': item.user
                })
            
            return result
        except Exception as e:
            print(f"查询批次详情失败：{e}")
            return []
        finally:
            session.close()

    def get_sales_spec_stats(self, username: str = None, is_admin: bool = False) -> List[Dict[str, Any]]:
        """
        获取销售规格数统计（按商品名称分组，统计上架/全部规格数）
        
        Returns:
            [{
                'name': 商品名称,
                'total_specs': 总规格数,
                'on_sale_specs': 上架规格数
            }, ...]
        """
        from sqlalchemy import func
        
        session = self.get_session()
        try:
            query = session.query(
                InventoryItem.name,
                func.count(func.distinct(InventoryItem.spec_name)).label('total_specs'),
                func.sum(func.IF(InventoryItem.is_on_sale == 1, 1, 0)).label('on_sale_specs')
            )
            
            if not is_admin and username:
                query = query.filter(InventoryItem.user == username)
            
            result = query.group_by(InventoryItem.name).all()
            
            stats = []
            for row in result:
                stats.append({
                    'name': row.name,
                    'total_specs': row.total_specs,
                    'on_sale_specs': int(row.on_sale_specs or 0)
                })
            
            return stats
        except Exception as e:
            print(f"获取销售规格数统计失败：{e}")
            # 回退方案：使用Python计算
            try:
                query = session.query(InventoryItem)
                if not is_admin and username:
                    query = query.filter(InventoryItem.user == username)
                items = query.all()
                
                # 按名称分组统计
                name_stats = {}
                for item in items:
                    if item.name not in name_stats:
                        name_stats[item.name] = {'total': set(), 'on_sale': set()}
                    name_stats[item.name]['total'].add(item.spec_name)
                    if item.is_on_sale == 1:
                        name_stats[item.name]['on_sale'].add(item.spec_name)
                
                stats = []
                for name, data in name_stats.items():
                    stats.append({
                        'name': name,
                        'total_specs': len(data['total']),
                        'on_sale_specs': len(data['on_sale'])
                    })
                return stats
            except Exception as e2:
                print(f"回退统计也失败：{e2}")
                return []
        finally:
            session.close()

    # 操作日志相关操作
    def log_operation(self, operation_type: str, voice_command: str, parsed_intent: str, 
                     parsed_entities: Dict[str, Any], executed_by: str = "system",
                     matched_rule_pattern: str = None, rule_match_type: str = None,
                     matching_confidence: float = None,
                     warehouse_id: int = None, warehouse_name: str = None,
                     result_status: str = 'success', result_message: str = None,
                     affected_items: int = 0,
                     product_name: str = None, product_sku: str = None,
                     quantity: int = None, operation_data: Dict[str, Any] = None) -> Optional[OperationLog]:
        """记录操作日志
        
        Args:
            operation_type: 操作类型
            voice_command: 语音指令原文
            parsed_intent: 解析的意图
            parsed_entities: 解析的实体
            executed_by: 执行人
            matched_rule_pattern: 匹配的规则模式
            rule_match_type: 匹配类型
            matching_confidence: 匹配置信度
            warehouse_id: 仓库ID
            warehouse_name: 仓库名称
            result_status: 执行结果状态 (success/failed)
            result_message: 执行结果消息
            affected_items: 影响的记录数
            product_name: 商品名称
            product_sku: 商品SKU
            quantity: 操作数量
            operation_data: 操作数据详情
        """
        session = self.get_session()
        try:
            import json
            
            # 从parsed_entities中提取商品信息（如果未直接提供）
            if parsed_entities and isinstance(parsed_entities, dict):
                if not product_name:
                    product_name = parsed_entities.get('product') or parsed_entities.get('商品') or parsed_entities.get('item_name')
                if not product_sku:
                    product_sku = parsed_entities.get('sku') or parsed_entities.get('SKU')
                if quantity is None:
                    qty = parsed_entities.get('quantity') or parsed_entities.get('数量') or parsed_entities.get('qty')
                    if qty:
                        try:
                            quantity = int(qty)
                        except (ValueError, TypeError):
                            pass
            
            log = OperationLog(
                operation_type=operation_type,
                voice_command=voice_command,
                parsed_intent=parsed_intent,
                parsed_entities=json.dumps(parsed_entities, ensure_ascii=False) if parsed_entities else None,
                executed_by=executed_by,
                matched_rule_pattern=matched_rule_pattern,
                rule_match_type=rule_match_type,
                matching_confidence=matching_confidence,
                warehouse_id=warehouse_id,
                warehouse_name=warehouse_name,
                result_status=result_status,
                result_message=result_message,
                affected_items=affected_items,
                product_name=product_name,
                product_sku=product_sku,
                quantity=quantity,
                operation_data=json.dumps(operation_data, ensure_ascii=False) if operation_data else None
            )
            session.add(log)
            session.commit()
            session.refresh(log)
            return log
        except Exception as e:
            session.rollback()
            print(f"记录日志失败：{e}")
            import traceback
            traceback.print_exc()
            return None
        finally:
            session.close()

    # ==================== 对话历史管理操作 ====================
    def add_dialogue_message(self, session_id: str, role: str, content: str,
                             username: str = None, user_id: int = None,
                             intent: str = None, entities: dict = None,
                             action: str = None) -> Optional[DialogueHistory]:
        """
        添加对话消息到历史记录
        
        Args:
            session_id: 会话ID
            role: 角色（user/system）
            content: 对话内容
            username: 用户名
            user_id: 用户ID
            intent: 识别的意图
            entities: 实体信息
            action: 执行动作
            
        Returns:
            创建的对话历史记录
        """
        session = self.get_session()
        try:
            message = DialogueHistory(
                session_id=session_id,
                user_id=user_id,
                username=username,
                role=role,
                content=content,
                intent=intent,
                entities=json.dumps(entities, ensure_ascii=False) if entities else None,
                action=action,
                status='active'
            )
            session.add(message)
            session.commit()
            session.refresh(message)
            return message
        except Exception as e:
            session.rollback()
            print(f"添加对话消息失败：{e}")
            return None
        finally:
            session.close()
    
    def get_dialogue_history(self, session_id: str = None, username: str = None,
                             limit: int = 50, include_deleted: bool = False) -> List[Dict[str, Any]]:
        """
        获取对话历史
        
        Args:
            session_id: 会话ID（可选，不传则获取所有）
            username: 用户名（可选）
            limit: 限制返回数量
            include_deleted: 是否包含已删除的记录
            
        Returns:
            对话历史列表
        """
        session = self.get_session()
        try:
            query = session.query(DialogueHistory)
            
            if session_id:
                query = query.filter(DialogueHistory.session_id == session_id)
            if username:
                query = query.filter(DialogueHistory.username == username)
            if not include_deleted:
                query = query.filter(DialogueHistory.status != 'deleted')
            
            messages = query.order_by(DialogueHistory.created_at.desc()).limit(limit).all()
            return [msg.to_dict() for msg in reversed(messages)]
        except Exception as e:
            print(f"获取对话历史失败：{e}")
            return []
        finally:
            session.close()
    
    def update_dialogue_message(self, message_id: int, content: str = None,
                                intent: str = None, entities: dict = None,
                                action: str = None) -> bool:
        """
        更新对话消息（软删除原消息并创建新消息）
        
        Args:
            message_id: 消息ID
            content: 新内容
            intent: 新意图
            entities: 新实体
            action: 新动作
            
        Returns:
            是否更新成功
        """
        session = self.get_session()
        try:
            message = session.query(DialogueHistory).filter(
                DialogueHistory.id == message_id,
                DialogueHistory.status == 'active'
            ).first()
            
            if not message:
                return False
            
            # 更新字段
            if content is not None:
                message.content = content
            if intent is not None:
                message.intent = intent
            if entities is not None:
                message.entities = json.dumps(entities, ensure_ascii=False)
            if action is not None:
                message.action = action
            
            message.status = 'modified'
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"更新对话消息失败：{e}")
            return False
        finally:
            session.close()
    
    def delete_dialogue_message(self, message_id: int) -> bool:
        """
        删除对话消息（软删除）
        
        Args:
            message_id: 消息ID
            
        Returns:
            是否删除成功
        """
        session = self.get_session()
        try:
            message = session.query(DialogueHistory).filter(
                DialogueHistory.id == message_id
            ).first()
            
            if not message:
                return False
            
            message.status = 'deleted'
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            print(f"删除对话消息失败：{e}")
            return False
        finally:
            session.close()
    
    def clear_dialogue_history(self, session_id: str = None, username: str = None) -> int:
        """
        清空对话历史（软删除）
        
        Args:
            session_id: 会话ID
            username: 用户名
            
        Returns:
            删除的消息数量
        """
        session = self.get_session()
        try:
            query = session.query(DialogueHistory).filter(DialogueHistory.status == 'active')
            
            if session_id:
                query = query.filter(DialogueHistory.session_id == session_id)
            if username:
                query = query.filter(DialogueHistory.username == username)
            
            count = query.update({DialogueHistory.status: 'deleted'})
            session.commit()
            return count
        except Exception as e:
            session.rollback()
            print(f"清空对话历史失败：{e}")
            return 0
        finally:
            session.close()
    
    def get_dialogue_context_for_recognition(self, session_id: str, limit: int = 20) -> List[Dict[str, str]]:
        """
        获取对话上下文用于意图识别
        
        Args:
            session_id: 会话ID
            limit: 限制返回数量
            
        Returns:
            对话上下文列表，格式为 [{'role': 'user/system', 'content': '...'}]
        """
        messages = self.get_dialogue_history(session_id=session_id, limit=limit)
        return [{'role': msg['role'], 'content': msg['content']} for msg in messages if msg['role'] in ('user', 'system')]
    
    def close(self):
        """关闭数据库连接"""
        self.engine.dispose()


# 测试代码
if __name__ == "__main__":
    # 初始化数据库管理器
    db_manager = DatabaseManager()
    
    print("数据库初始化完成，表已创建。")
    
    # 测试添加库存（合并商品信息）
    inventory = db_manager.add_inventory(
        sku="SKU12345",
        name="测试商品",
        location="A01",
        quantity=100,
        category="电子产品",
        description="这是一个测试商品",
        batch_number="BATCH001",
        user="admin"
    )
    if inventory:
        print(f"添加库存成功：{inventory.to_dict()}")
    
    # 测试查询库存
    queried = db_manager.query_inventory_by_sku("SKU12345")
    if queried:
        print(f"查询库存成功：{[item.to_dict() for item in queried]}")
    
    # 测试查询所有库存
    all_inventory = db_manager.query_all_inventory()
    print(f"所有库存：{all_inventory}")
