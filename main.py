#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
面向智能仓储作业的上下文感知语音对话系统
主入口文件 - Web 版

系统架构：
1. 前端交互层 - Web 浏览器界面
2. 后端服务层 - Python Flask RESTful API
3. 自然语言处理层 - 规则引擎 + 领域词典的 NLU 模块
4. 对话管理层 - 基于状态机（DSM）的上下文管理
5. 数据层 - MySQL 数据库（SQLAlchemy ORM）
6. 权限层 - 角色权限管理器（ROLE_WAREHOUSE_OPERATOR / ROLE_ADMIN）
"""

import os
import sys

# 添加项目根目录到系统路径
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_dir)

if project_root not in sys.path:
    sys.path.insert(0, project_root)

# 添加speech_system目录到路径
speech_system_path = os.path.join(project_root, 'speech_system')
if speech_system_path not in sys.path:
    sys.path.insert(0, speech_system_path)

# 设置FFmpeg路径（用于音频处理）
# 尝试多个可能的路径
possible_ffmpeg_paths = [
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ffmpeg', 'bin'),
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ffmpeg', 'bin'),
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
    print(f"[INFO] FFmpeg路径已设置: {ffmpeg_path}")
else:
    print(f"[WARNING] FFmpeg未找到，尝试路径: {possible_ffmpeg_paths}")

# 检查音频处理依赖
def check_audio_dependencies():
    """检查音频处理所需的依赖库"""
    missing_libs = []
    try:
        import librosa
    except ImportError:
        missing_libs.append('librosa')
    try:
        import soundfile
    except ImportError:
        missing_libs.append('soundfile')
    try:
        import numpy
    except ImportError:
        missing_libs.append('numpy')
    try:
        import pydub
    except ImportError:
        missing_libs.append('pydub')
    
    if missing_libs:
        print("\n" + "="*60)
        print("警告：缺少音频处理依赖库")
        print("="*60)
        print(f"缺少的库: {', '.join(missing_libs)}")
        print("\n请安装以下依赖：")
        print(f"  pip install {' '.join(missing_libs)}")
        print("="*60 + "\n")
        return False
    return True

check_audio_dependencies()

def main():
    """主函数 - 启动 Flask Web 服务"""
    print("=" * 70)
    print("智能仓储语音对话系统 - Web 版 v2.0")
    print("=" * 70)
    print(f"\n项目根目录：{project_root}")
    print("正在启动 Flask Web 服务...")
    print("提示：按 Ctrl+C 停止服务")
    print("=" * 70)
    
    try:
        # 启动 Flask 服务
        start_flask_server()
        
    except KeyboardInterrupt:
        print("\n\n用户中断服务...")
    except Exception as e:
        print(f"\n系统运行出错：{e}")
        import traceback
        traceback.print_exc()
    finally:
        print("系统已关闭")


def start_flask_server():
    """启动 Flask Web 服务"""
    from config.settings import Settings
    
    settings = Settings()
    
    print("\n[OK] Flask 服务启动成功！")
    print(f"服务地址：http://{settings.flask_host}:{settings.flask_port}")
    print("\n" + "=" * 70)
    print("[INFO] 访问链接（请在浏览器中打开）:")
    print("=" * 70)
    print(f"\n  - 登录页面：http://localhost:{settings.flask_port}/login")
    print(f"  - 仓管页面：http://localhost:{settings.flask_port}/?role=warehouse")
    print(f"  - 管理员页面：http://localhost:{settings.flask_port}/?role=admin")
    print("\n" + "-" * 70)
    print("测试账户:")
    print("  - 仓管用户：warehouse / warehouse123")
    print("  - 管理员：admin / admin123")
    print("\n" + "-" * 70)
    print("使用说明:")
    print("  1. 点击上方链接在浏览器中打开对应页面")
    print("  2. 首次访问请先登录")
    print("  3. 登录后系统会自动跳转到对应角色的主界面")
    print("  4. 支持多窗口同时打开仓管和管理员页面")
    print("=" * 70)
    print("\n服务已就绪，等待连接...\n")
    
    # 导入并启动 Flask 应用
    from backend_service.flask_app import app
    
    try:
        app.run(
            host=settings.flask_host,
            port=settings.flask_port,
            debug=False,
            use_reloader=False,
            threaded=True
        )
    except KeyboardInterrupt:
        print("\n\n用户中断服务...")
    except Exception as e:
        print(f"\nFlask 服务异常：{e}")
    finally:
        print("Flask 服务已停止")


def run_local_test():
    """运行本地测试"""
    from config.settings import Settings
    
    settings = Settings()
    
    print("\n运行本地模块测试...")
    
    # 测试 NLU 模块
    print("\n[测试 1] NLU 模块")
    print("-" * 60)
    from natural_language_processing.nlu_module import NaturalLanguageUnderstanding
    
    nlu = NaturalLanguageUnderstanding()
    test_commands = [
        "查询 SKU12345 的库存",
        "上架一批新商品到 A01 货位",
        "更新商品数量为 100",
    ]
    
    for cmd in test_commands:
        result = nlu.parse(cmd)
        print(f"指令：{cmd}")
        print(f"意图：{result['intent']} (置信度：{result['confidence']:.2f})")
        print(f"实体：{result['entities']}")
        print()
    
    # 测试数据库模块
    print("\n[测试 2] 数据库模块")
    print("-" * 60)
    from data_persistence.database_manager import DatabaseManager
    
    db = DatabaseManager()
    session = db.Session()
    
    # 查询用户列表
    from data_persistence.database_manager import User
    users = session.query(User).all()
    print(f"用户数量：{len(users)}")
    for user in users:
        print(f"  - {user.username} ({user.role})")
    
    session.close()
    print("\n[OK] 测试完成")


if __name__ == "__main__":
    main()
