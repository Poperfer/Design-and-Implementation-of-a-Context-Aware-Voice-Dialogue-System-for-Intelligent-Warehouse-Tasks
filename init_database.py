#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据库初始化脚本
确保所有必要的表都被创建，并插入初始数据
"""

import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data_persistence.database_manager import DatabaseManager

def init_database():
    """初始化数据库"""
    print("=" * 60)
    print("数据库初始化")
    print("=" * 60)
    
    db_manager = DatabaseManager()
    
    # 1. 检查用户表
    print("\n[1/4] 检查用户表...")
    session = db_manager.get_session()
    try:
        from data_persistence.database_manager import User, Warehouse
        
        admin_user = session.query(User).filter(User.username == 'admin').first()
        if not admin_user:
            print("  - 创建默认管理员账户...")
            # 创建默认管理员
            db_manager.create_user(
                username='admin',
                password='admin123',
                role='ROLE_ADMIN'
            )
            print("  ✓ 管理员账户创建成功：admin / admin123")
        else:
            print("  ✓ 管理员账户已存在")
        
        # 创建测试仓管用户
        warehouse_user = session.query(User).filter(User.username == 'warehouse').first()
        if not warehouse_user:
            print("  - 创建测试仓管账户...")
            db_manager.create_user(
                username='warehouse',
                password='warehouse123',
                role='ROLE_WAREHOUSE_OPERATOR'
            )
            print("  ✓ 仓管账户创建成功：warehouse / warehouse123")
        else:
            print("  ✓ 仓管账户已存在")
            
    except Exception as e:
        print(f"  ✗ 用户表检查失败：{e}")
    finally:
        session.close()
    
    # 2. 检查仓库表
    print("\n[2/4] 检查仓库表...")
    session = db_manager.get_session()
    try:
        # 获取所有用户
        users = session.query(User).all()
        
        for user in users:
            warehouses = session.query(Warehouse).filter(
                Warehouse.owner_id == user.id,
                Warehouse.status == 'active'
            ).count()
            
            if warehouses == 0:
                print(f"  - 为用户 {user.username} 创建默认仓库...")
                # 创建默认仓库
                default_warehouse = Warehouse(
                    name=f'{user.username}的默认仓库',
                    description='系统自动创建的默认仓库',
                    owner_id=user.id,
                    is_default=1,
                    status='active'
                )
                session.add(default_warehouse)
                session.commit()
                print(f"  ✓ 默认仓库创建成功")
            else:
                print(f"  ✓ 用户 {user.username} 已有 {warehouses} 个仓库")
                
    except Exception as e:
        print(f"  ✗ 仓库表检查失败：{e}")
        session.rollback()
    finally:
        session.close()
    
    # 3. 检查其他必要的数据表
    print("\n[3/4] 检查其他数据表...")
    try:
        # ExtendedDatabaseManager 会自动创建扩展表
        from data_persistence.extended_database_manager import ExtendedDatabaseManager
        extended_db = ExtendedDatabaseManager()
        print("  ✓ 扩展数据表已创建")
        
        # 检查新功能模块表
        from data_persistence.new_models import check_and_create_tables
        check_and_create_tables()
        print("  ✓ 新功能模块表已创建")
        
    except Exception as e:
        print(f"  ✗ 数据表检查失败：{e}")
    
    # 4. 初始化规则数据
    print("\n[4/5] 初始化规则数据...")
    session = db_manager.get_session()
    try:
        from data_persistence.new_models import IntentRule, SlotRule, DialogueStateRule
        
        # 检查是否已有规则数据
        intent_count = session.query(IntentRule).count()
        slot_count = session.query(SlotRule).count()
        state_count = session.query(DialogueStateRule).count()
        
        if intent_count == 0:
            print("  - 初始化意图规则...")
            # 默认意图规则
            intent_rules = [
                IntentRule(name='入库规则-基础', intent_type='add', pattern=r'(入库|添加|入仓|进货|存入).*([\u4e00-\u9fa5]+)?', priority=100, enabled=True, created_by='system'),
                IntentRule(name='入库规则-商品数量', intent_type='add', pattern=r'([\u4e00-\u9fa5]+)(入库|添加).*?(\d+)[件个条盒包瓶箱批套罐桶袋公斤千克克吨米厘米毫米升毫升只对提]?', priority=90, enabled=True, created_by='system'),
                IntentRule(name='出库规则-基础', intent_type='delete', pattern=r'(出库|下架|出仓|发货|拣货).*([\u4e00-\u9fa5]+)?', priority=100, enabled=True, created_by='system'),
                IntentRule(name='出库规则-商品数量', intent_type='delete', pattern=r'([\u4e00-\u9fa5]+)(出库|下架).*?(\d+)[件个条盒包瓶箱批套罐桶袋公斤千克克吨米厘米毫米升毫升只对提]?', priority=90, enabled=True, created_by='system'),
                IntentRule(name='更新规则-基础', intent_type='update', pattern=r'(更新|修改|变更|调整|设置).*([\u4e00-\u9fa5]+)?', priority=100, enabled=True, created_by='system'),
                IntentRule(name='更新规则-数量', intent_type='update', pattern=r'([\u4e00-\u9fa5]+).*(数量|库存).*(改为|改成|设置为|调整为)', priority=90, enabled=True, created_by='system'),
                IntentRule(name='查询规则-基础', intent_type='query', pattern=r'(查询|查找|查看|搜索|检索).*([\u4e00-\u9fa5]+)?', priority=100, enabled=True, created_by='system'),
                IntentRule(name='查询规则-库存', intent_type='query', pattern=r'([\u4e00-\u9fa5]+).*的?(库存|数量|位置|信息)', priority=90, enabled=True, created_by='system'),
                IntentRule(name='批量入库规则', intent_type='batch', pattern=r'批量(入库|添加).*([\u4e00-\u9fa5]+)?', priority=80, enabled=True, created_by='system'),
                IntentRule(name='批量出库规则', intent_type='batch', pattern=r'批量(出库|下架).*([\u4e00-\u9fa5]+)?', priority=80, enabled=True, created_by='system'),
                IntentRule(name='移库规则', intent_type='move', pattern=r'(移库|移动|调拨|转移).*([\u4e00-\u9fa5]+)?', priority=100, enabled=True, created_by='system'),
                IntentRule(name='盘点规则', intent_type='inventory', pattern=r'(盘点|清点|核对).*([\u4e00-\u9fa5]+)?', priority=100, enabled=True, created_by='system'),
            ]
            for rule in intent_rules:
                session.add(rule)
            session.commit()
            print(f"  ✓ 已添加 {len(intent_rules)} 条意图规则")
        else:
            print(f"  ✓ 意图规则已存在 ({intent_count} 条)")
        
        if slot_count == 0:
            print("  - 初始化槽位规则...")
            # 默认槽位规则
            slot_rules = [
                SlotRule(name='product', rule_type='regex', pattern=r'[\u4e00-\u9fa5]{2,20}', enabled=True, validation_rules={'min_length': 2, 'max_length': 20}),
                SlotRule(name='quantity', rule_type='regex', pattern=r'\d+', enabled=True, validation_rules={'min_value': 1}),
                SlotRule(name='location', rule_type='regex', pattern=r'[A-Z]\d{2,3}', enabled=True, validation_rules={'format': 'A01-A99'}),
                SlotRule(name='unit', rule_type='dictionary', pattern='件|个|条|盒|包|瓶|箱|批|套|罐|桶|袋|公斤|千克|克|吨|米|厘米|毫米|升|毫升|只|对|提', enabled=True, validation_rules={}),
            ]
            for rule in slot_rules:
                session.add(rule)
            session.commit()
            print(f"  ✓ 已添加 {len(slot_rules)} 条槽位规则")
        else:
            print(f"  ✓ 槽位规则已存在 ({slot_count} 条)")
        
        if state_count == 0:
            print("  - 初始化状态转移规则...")
            # 默认状态转移规则
            state_rules = [
                DialogueStateRule(current_state='IDLE', intent='add', next_state='SLOT_FILLING', action='request_slots', priority=100, enabled=True, conditions={'required_slots': ['product', 'quantity']}),
                DialogueStateRule(current_state='IDLE', intent='delete', next_state='SLOT_FILLING', action='request_slots', priority=100, enabled=True, conditions={'required_slots': ['product', 'quantity']}),
                DialogueStateRule(current_state='IDLE', intent='query', next_state='EXECUTING', action='execute_query', priority=100, enabled=True, conditions={}),
                DialogueStateRule(current_state='IDLE', intent='update', next_state='SLOT_FILLING', action='request_slots', priority=100, enabled=True, conditions={'required_slots': ['product']}),
                DialogueStateRule(current_state='SLOT_FILLING', intent='confirm', next_state='EXECUTING', action='execute_operation', priority=100, enabled=True, conditions={}),
                DialogueStateRule(current_state='SLOT_FILLING', intent='cancel', next_state='IDLE', action='cancel_operation', priority=100, enabled=True, conditions={}),
                DialogueStateRule(current_state='EXECUTING', intent='success', next_state='IDLE', action='complete', priority=100, enabled=True, conditions={}),
                DialogueStateRule(current_state='EXECUTING', intent='fail', next_state='IDLE', action='report_error', priority=100, enabled=True, conditions={}),
            ]
            for rule in state_rules:
                session.add(rule)
            session.commit()
            print(f"  ✓ 已添加 {len(state_rules)} 条状态转移规则")
        else:
            print(f"  ✓ 状态转移规则已存在 ({state_count} 条)")
            
    except Exception as e:
        print(f"  ✗ 规则初始化失败：{e}")
        session.rollback()
    finally:
        session.close()
    
    # 5. 初始化词典数据
    print("\n[5/6] 初始化词典数据...")
    session = db_manager.get_session()
    try:
        from data_persistence.new_models import DictionaryEntry
        
        # 检查是否已有词典数据
        dict_count = session.query(DictionaryEntry).count()
        
        if dict_count == 0:
            print("  - 初始化词典数据...")
            
            # 商品词典
            product_entries = [
                DictionaryEntry(word='可口可乐', dictionary_type='product', synonyms='可乐,可乐可乐,coke,coca-cola', pinyin='klk', category='饮料', description='可口可乐饮料', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='矿泉水', dictionary_type='product', synonyms='纯净水,饮用水,纯水', pinyin='kqs', category='饮料', description='矿泉水', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='方便面', dictionary_type='product', synonyms='泡面,速食面,即食面,快食面', pinyin='fbm', category='食品', description='方便面食品', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='薯片', dictionary_type='product', synonyms='薯条,土豆片,洋芋片', pinyin='sp', category='零食', description='薯片零食', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='洗衣液', dictionary_type='product', synonyms='洗衣水,洗涤液,洗衣剂,衣物洗涤剂', pinyin='xyy', category='日用品', description='洗衣液日用品', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='牛奶', dictionary_type='product', synonyms='纯牛奶,鲜奶,鲜牛奶,纯奶', pinyin='nn', category='饮品', description='牛奶饮品', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='面包', dictionary_type='product', synonyms='吐司,全麦面包,白面包', pinyin='mb', category='食品', description='面包食品', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='饼干', dictionary_type='product', synonyms='曲奇,苏打饼干,夹心饼干', pinyin='bg', category='零食', description='饼干零食', enabled=True, priority=100, created_by='system'),
            ]
            
            # 库位词典
            location_entries = [
                DictionaryEntry(word='A区', dictionary_type='location', synonyms='A货架,A仓库,区域A', pinyin='aq', category='存储区', description='A存储区域', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='B区', dictionary_type='location', synonyms='B货架,B仓库,区域B', pinyin='bq', category='存储区', description='B存储区域', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='C区', dictionary_type='location', synonyms='C货架,C仓库,区域C', pinyin='cq', category='存储区', description='C存储区域', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='A-1-1', dictionary_type='location', synonyms='A1-1,A11,A1层1位', pinyin='a11', category='库位', description='A区1层1位', enabled=True, priority=90, created_by='system'),
                DictionaryEntry(word='A-1-2', dictionary_type='location', synonyms='A1-2,A12,A1层2位', pinyin='a12', category='库位', description='A区1层2位', enabled=True, priority=90, created_by='system'),
                DictionaryEntry(word='B-1-1', dictionary_type='location', synonyms='B1-1,B11,B1层1位', pinyin='b11', category='库位', description='B区1层1位', enabled=True, priority=90, created_by='system'),
                DictionaryEntry(word='B-1-2', dictionary_type='location', synonyms='B1-2,B12,B1层2位', pinyin='b12', category='库位', description='B区1层2位', enabled=True, priority=90, created_by='system'),
                DictionaryEntry(word='C-1-1', dictionary_type='location', synonyms='C1-1,C11,C1层1位', pinyin='c11', category='库位', description='C区1层1位', enabled=True, priority=90, created_by='system'),
            ]
            
            # 单位词典
            unit_entries = [
                DictionaryEntry(word='件', dictionary_type='unit', synonyms='个,只,条,支', pinyin='j', category='计数单位', description='计数单位', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='箱', dictionary_type='unit', synonyms='箱装,盒装,整箱', pinyin='x', category='包装单位', description='箱装单位', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='盒', dictionary_type='unit', synonyms='盒子,小盒,包装盒', pinyin='h', category='包装单位', description='盒装单位', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='瓶', dictionary_type='unit', synonyms='瓶子,瓶装,罐装', pinyin='p', category='包装单位', description='瓶装单位', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='袋', dictionary_type='unit', synonyms='袋子,袋装,包装袋', pinyin='d', category='包装单位', description='袋装单位', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='公斤', dictionary_type='unit', synonyms='千克,kg,公斤装', pinyin='gj', category='重量单位', description='公斤重量单位', enabled=True, priority=90, created_by='system'),
                DictionaryEntry(word='克', dictionary_type='unit', synonyms='g,公克', pinyin='g', category='重量单位', description='克重量单位', enabled=True, priority=90, created_by='system'),
                DictionaryEntry(word='吨', dictionary_type='unit', synonyms='t,公吨', pinyin='d', category='重量单位', description='吨重量单位', enabled=True, priority=80, created_by='system'),
            ]
            
            # 操作词典
            action_entries = [
                DictionaryEntry(word='入库', dictionary_type='action', synonyms='添加,存入,放入,进库,入仓,进货', pinyin='rk', category='入库操作', description='入库操作', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='出库', dictionary_type='action', synonyms='取出,拿出,取货,出货,发货,下架', pinyin='ck', category='出库操作', description='出库操作', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='查询', dictionary_type='action', synonyms='查找,搜索,查看,检索,找,看一下,查一下', pinyin='cx', category='查询操作', description='查询操作', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='更新', dictionary_type='action', synonyms='修改,变更,调整,更改,改', pinyin='gx', category='更新操作', description='更新操作', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='删除', dictionary_type='action', synonyms='移除,清除,去掉,废弃', pinyin='sc', category='删除操作', description='删除操作', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='盘点', dictionary_type='action', synonyms='清点,核对,核查,盘库,对账', pinyin='pd', category='盘点操作', description='盘点操作', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='移库', dictionary_type='action', synonyms='移动,调拨,转移,搬迁', pinyin='yk', category='移库操作', description='移库操作', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='批量', dictionary_type='action', synonyms='大批量,批量操作,多个', pinyin='pl', category='批量操作', description='批量操作', enabled=True, priority=100, created_by='system'),
            ]
            
            # 分类词典
            category_entries = [
                DictionaryEntry(word='饮料', dictionary_type='category', synonyms='饮品,酒水,水饮', pinyin='yl', description='饮料分类', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='食品', dictionary_type='category', synonyms='食物,吃食,食品类', pinyin='sp', description='食品分类', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='日用品', dictionary_type='category', synonyms='生活用品,日用,生活必需品', pinyin='ryp', description='日用品分类', enabled=True, priority=100, created_by='system'),
                DictionaryEntry(word='零食', dictionary_type='category', synonyms='小食,点心,零嘴', pinyin='ls', description='零食分类', enabled=True, priority=100, created_by='system'),
            ]
            
            # 合并所有词条
            all_entries = product_entries + location_entries + unit_entries + action_entries + category_entries
            
            for entry in all_entries:
                session.add(entry)
            session.commit()
            print(f"  ✓ 已添加 {len(all_entries)} 条词典数据")
        else:
            print(f"  ✓ 词典数据已存在 ({dict_count} 条)")
            
    except Exception as e:
        print(f"  ✗ 词典初始化失败：{e}")
        session.rollback()
    finally:
        session.close()
    
    # 6. 统计信息
    print("\n[6/6] 数据库统计信息:")
    session = db_manager.get_session()
    try:
        user_count = session.query(User).count()
        warehouse_count = session.query(Warehouse).filter(Warehouse.status == 'active').count()
        
        print(f"  - 用户总数：{user_count}")
        print(f"  - 活跃仓库数：{warehouse_count}")
        
        # 显示规则统计
        try:
            from data_persistence.new_models import IntentRule, SlotRule, DialogueStateRule, DictionaryEntry
            intent_count = session.query(IntentRule).count()
            slot_count = session.query(SlotRule).count()
            state_count = session.query(DialogueStateRule).count()
            dict_count = session.query(DictionaryEntry).count()
            print(f"  - 意图规则数：{intent_count}")
            print(f"  - 槽位规则数：{slot_count}")
            print(f"  - 状态转移规则数：{state_count}")
            print(f"  - 词典条目数：{dict_count}")
        except:
            pass
        
    except Exception as e:
        print(f"  ✗ 统计失败：{e}")
    finally:
        session.close()
    
    print("\n" + "=" * 60)
    print("数据库初始化完成！")
    print("=" * 60)

if __name__ == '__main__':
    init_database()
