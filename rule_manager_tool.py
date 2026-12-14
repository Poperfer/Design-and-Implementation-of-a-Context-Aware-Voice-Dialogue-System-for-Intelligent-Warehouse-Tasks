#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
规则管理工具

功能：
1. 查看所有规则的分布情况
2. 查看特定意图类型的规则详情
3. 禁用/启用某个意图类型的所有规则
"""

import sys
import os

# 添加项目根目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def show_all_rules():
    """显示所有规则的统计信息"""
    from data_persistence.extended_database_manager import ExtendedDatabaseManager
    from data_persistence.new_models import IntentRule
    
    db = ExtendedDatabaseManager()
    session = db.get_session()
    
    try:
        rules = session.query(IntentRule).all()
        
        # 按意图类型分组统计
        stats = {}
        for rule in rules:
            if rule.intent_type not in stats:
                stats[rule.intent_type] = {
                    'total': 0, 
                    'enabled': 0, 
                    'disabled': 0,
                    'rules': []
                }
            stats[rule.intent_type]['total'] += 1
            if rule.enabled:
                stats[rule.intent_type]['enabled'] += 1
            else:
                stats[rule.intent_type]['disabled'] += 1
            
            stats[rule.intent_type]['rules'].append(rule)
        
        print("="*80)
        print("规则统计总览")
        print("="*80)
        print(f"\n总规则数: {len(rules)}")
        print(f"意图类型数: {len(stats)}")
        
        print("\n各意图类型规则分布：")
        print("-"*80)
        for intent_type in sorted(stats.keys()):
            count = stats[intent_type]
            status = "✅ 启用" if count['enabled'] > 0 else "❌ 禁用"
            print(f"{intent_type:15} | 总计: {count['total']:2} | 启用: {count['enabled']:2} | 禁用: {count['disabled']:2} | {status}")
        
        return stats
        
    finally:
        session.close()

def show_intent_type_rules(intent_type):
    """显示特定意图类型的所有规则"""
    from data_persistence.extended_database_manager import ExtendedDatabaseManager
    from data_persistence.new_models import IntentRule
    
    db = ExtendedDatabaseManager()
    session = db.get_session()
    
    try:
        rules = session.query(IntentRule).filter(
            IntentRule.intent_type == intent_type
        ).order_by(IntentRule.priority.asc()).all()
        
        print("="*80)
        print(f"意图类型 '{intent_type}' 的规则详情")
        print("="*80)
        print(f"\n规则数量: {len(rules)}")
        
        enabled_count = sum(1 for r in rules if r.enabled)
        disabled_count = len(rules) - enabled_count
        print(f"启用: {enabled_count}, 禁用: {disabled_count}")
        
        if enabled_count == 0:
            print(f"\n⚠️  该意图类型的所有规则都已禁用！")
        else:
            print(f"\n✅ 该意图类型仍有启用的规则")
        
        print("\n规则列表：")
        print("-"*80)
        print(f"{'ID':<5} {'状态':<6} {'优先级':<8} {'规则名称':<35} {'匹配模式'}")
        print("-"*80)
        
        for rule in rules:
            status = "✅" if rule.enabled else "❌"
            pattern_preview = rule.pattern[:50] + "..." if len(rule.pattern) > 50 else rule.pattern
            print(f"{rule.id:<5} {status:<6} {rule.priority:<8} {rule.name:<35} {pattern_preview}")
        
        return rules
        
    finally:
        session.close()

def disable_intent_type(intent_type, confirm=True):
    """禁用某个意图类型的所有规则"""
    from data_persistence.extended_database_manager import ExtendedDatabaseManager
    from data_persistence.new_models import IntentRule
    
    db = ExtendedDatabaseManager()
    session = db.get_session()
    
    try:
        rules = session.query(IntentRule).filter(
            IntentRule.intent_type == intent_type
        ).all()
        
        if not rules:
            print(f"❌ 未找到意图类型 '{intent_type}' 的规则")
            return False
        
        # 统计当前状态
        enabled_rules = [r for r in rules if r.enabled]
        disabled_rules = [r for r in rules if not r.enabled]
        
        print("="*80)
        print(f"禁用意图类型 '{intent_type}' 的所有规则")
        print("="*80)
        print(f"\n当前状态：")
        print(f"  总规则数: {len(rules)}")
        print(f"  已启用: {len(enabled_rules)}")
        print(f"  已禁用: {len(disabled_rules)}")
        
        if len(enabled_rules) == 0:
            print(f"\n✅ 该意图类型的所有规则已经禁用，无需操作")
            return True
        
        print(f"\n即将禁用的规则：")
        print("-"*80)
        for rule in enabled_rules:
            print(f"  [{rule.id:3}] {rule.name:35} 优先级: {rule.priority}")
        
        if confirm:
            answer = input(f"\n确认禁用这 {len(enabled_rules)} 条规则？(y/n): ")
            if answer.lower() != 'y':
                print("❌ 操作已取消")
                return False
        
        # 执行禁用
        for rule in enabled_rules:
            rule.enabled = False
        
        session.commit()
        print(f"\n✅ 成功禁用 {len(enabled_rules)} 条规则")
        print(f"💡 提示：请重新登录或刷新规则缓存以使更改生效")
        
        return True
        
    except Exception as e:
        session.rollback()
        print(f"❌ 操作失败: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        session.close()

def enable_intent_type(intent_type, confirm=True):
    """启用某个意图类型的所有规则"""
    from data_persistence.extended_database_manager import ExtendedDatabaseManager
    from data_persistence.new_models import IntentRule
    
    db = ExtendedDatabaseManager()
    session = db.get_session()
    
    try:
        rules = session.query(IntentRule).filter(
            IntentRule.intent_type == intent_type
        ).all()
        
        if not rules:
            print(f"❌ 未找到意图类型 '{intent_type}' 的规则")
            return False
        
        # 统计当前状态
        enabled_rules = [r for r in rules if r.enabled]
        disabled_rules = [r for r in rules if not r.enabled]
        
        print("="*80)
        print(f"启用意图类型 '{intent_type}' 的所有规则")
        print("="*80)
        print(f"\n当前状态：")
        print(f"  总规则数: {len(rules)}")
        print(f"  已启用: {len(enabled_rules)}")
        print(f"  已禁用: {len(disabled_rules)}")
        
        if len(disabled_rules) == 0:
            print(f"\n✅ 该意图类型的所有规则已经启用，无需操作")
            return True
        
        print(f"\n即将启用的规则：")
        print("-"*80)
        for rule in disabled_rules:
            print(f"  [{rule.id:3}] {rule.name:35} 优先级: {rule.priority}")
        
        if confirm:
            answer = input(f"\n确认启用这 {len(disabled_rules)} 条规则？(y/n): ")
            if answer.lower() != 'y':
                print("❌ 操作已取消")
                return False
        
        # 执行启用
        for rule in disabled_rules:
            rule.enabled = True
        
        session.commit()
        print(f"\n✅ 成功启用 {len(disabled_rules)} 条规则")
        print(f"💡 提示：请重新登录或刷新规则缓存以使更改生效")
        
        return True
        
    except Exception as e:
        session.rollback()
        print(f"❌ 操作失败: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        session.close()

def print_usage():
    """打印使用说明"""
    print("="*80)
    print("规则管理工具")
    print("="*80)
    print("\n使用方法：")
    print("  python rule_manager_tool.py [命令] [参数]")
    print("\n可用命令：")
    print("  list                          - 显示所有规则的统计信息")
    print("  show <intent_type>            - 显示特定意图类型的规则详情")
    print("  disable <intent_type>         - 禁用某个意图类型的所有规则")
    print("  enable <intent_type>          - 启用某个意图类型的所有规则")
    print("\n示例：")
    print("  python rule_manager_tool.py list")
    print("  python rule_manager_tool.py show add")
    print("  python rule_manager_tool.py disable add")
    print("  python rule_manager_tool.py enable add")
    print("\n可用的意图类型：")
    print("  add     - 入库")
    print("  delete  - 出库")
    print("  update  - 更新")
    print("  query   - 查询")
    print("  move    - 移动")
    print("  batch   - 批量操作")
    print("="*80)

def main():
    """主函数"""
    if len(sys.argv) < 2:
        print_usage()
        return
    
    command = sys.argv[1]
    
    if command == 'list':
        show_all_rules()
    
    elif command == 'show':
        if len(sys.argv) < 3:
            print("❌ 请指定意图类型")
            print("用法: python rule_manager_tool.py show <intent_type>")
            return
        intent_type = sys.argv[2]
        show_intent_type_rules(intent_type)
    
    elif command == 'disable':
        if len(sys.argv) < 3:
            print("❌ 请指定意图类型")
            print("用法: python rule_manager_tool.py disable <intent_type>")
            return
        intent_type = sys.argv[2]
        disable_intent_type(intent_type)
    
    elif command == 'enable':
        if len(sys.argv) < 3:
            print("❌ 请指定意图类型")
            print("用法: python rule_manager_tool.py enable <intent_type>")
            return
        intent_type = sys.argv[2]
        enable_intent_type(intent_type)
    
    else:
        print(f"❌ 未知命令: {command}")
        print_usage()

if __name__ == "__main__":
    main()
