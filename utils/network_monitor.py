#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
网络监控模块
检测网络状态，支持离线模式切换
"""

import socket
import threading
import time
from datetime import datetime
from typing import Callable, Optional
import requests
import urllib.parse


class NetworkMonitor:
    """网络监控器"""
    
    def __init__(self):
        self.is_online = True
        self.check_interval = 5  # 检查间隔（秒）
        self.callbacks = []
        self.monitor_thread = None
        self.is_monitoring = False
        self.last_check_time = None
        self.test_urls = [
            'https://www.baidu.com',
            'https://www.google.com',
            'http://www.qq.com'
        ]
        self.timeout = 3  # 网络测试超时时间
    
    def add_callback(self, callback: Callable[[bool], None]):
        """
        添加网络状态变化回调
        
        Args:
            callback: 回调函数，参数为网络状态（True=在线，False=离线）
        """
        self.callbacks.append(callback)
    
    def remove_callback(self, callback: Callable[[bool], None]):
        """移除回调"""
        if callback in self.callbacks:
            self.callbacks.remove(callback)
    
    def start_monitoring(self):
        """开始监控网络状态"""
        if self.is_monitoring:
            return
        
        self.is_monitoring = True
        self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.monitor_thread.start()
    
    def stop_monitoring(self):
        """停止监控"""
        self.is_monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=1)
    
    def _monitor_loop(self):
        """监控循环"""
        while self.is_monitoring:
            previous_state = self.is_online
            self.is_online = self.check_network()
            
            # 如果状态发生变化，触发回调
            if self.is_online != previous_state:
                self._notify_callbacks(self.is_online)
            
            time.sleep(self.check_interval)
    
    def check_network(self) -> bool:
        """
        检查网络状态
        
        Returns:
            True=在线，False=离线
        """
        try:
            self.last_check_time = datetime.now()
            
            # 尝试连接多个URL
            for url in self.test_urls:
                try:
                    response = requests.get(url, timeout=self.timeout)
                    if response.status_code == 200:
                        return True
                except:
                    continue
            
            # 如果都失败了，尝试DNS解析
            try:
                socket.gethostbyname('www.baidu.com')
                return True
            except:
                pass
            
            # 尝试TCP连接
            try:
                sock = socket.create_connection(("8.8.8.8", 53), timeout=self.timeout)
                sock.close()
                return True
            except:
                pass
            
            return False
        
        except Exception as e:
            print(f"网络检查异常: {e}")
            return False
    
    def _notify_callbacks(self, is_online: bool):
        """通知所有回调"""
        for callback in self.callbacks:
            try:
                callback(is_online)
            except Exception as e:
                print(f"回调执行异常: {e}")
    
    def is_network_available(self) -> bool:
        """检查当前是否在线"""
        return self.is_online
    
    def get_last_check_time(self) -> Optional[datetime]:
        """获取最后检查时间"""
        return self.last_check_time
    
    def get_network_status(self) -> Dict[str, Any]:
        """获取网络状态信息"""
        return {
            'is_online': self.is_online,
            'last_check_time': self.last_check_time.isoformat() if self.last_check_time else None,
            'check_interval': self.check_interval,
            'is_monitoring': self.is_monitoring
        }


class OfflineModeManager:
    """离线模式管理器"""
    
    def __init__(self, network_monitor: NetworkMonitor):
        self.network_monitor = network_monitor
        self.is_offline_mode = False
        self.auto_sync = True
        self.sync_on_reconnect = True
        self.network_monitor.add_callback(self._on_network_change)
    
    def _on_network_change(self, is_online: bool):
        """网络状态变化回调"""
        if is_online:
            # 网络恢复
            print("网络已恢复，检查是否需要同步")
            
            if self.sync_on_reconnect and self.auto_sync:
                self.sync_pending_commands()
            
            self.is_offline_mode = False
        else:
            # 网络断开
            print("网络已断开，切换到离线模式")
            self.is_offline_mode = True
    
    def enable_offline_mode(self):
        """启用离线模式"""
        self.is_offline_mode = True
        print("离线模式已启用")
    
    def disable_offline_mode(self):
        """禁用离线模式"""
        self.is_offline_mode = False
        print("离线模式已禁用")
    
    def is_offline(self) -> bool:
        """当前是否为离线状态"""
        return self.is_offline_mode or not self.network_monitor.is_network_available()
    
    def get_mode_status(self) -> Dict[str, Any]:
        """获取模式状态"""
        return {
            'is_offline_mode': self.is_offline_mode,
            'is_network_available': self.network_monitor.is_network_available(),
            'auto_sync': self.auto_sync,
            'sync_on_reconnect': self.sync_on_reconnect
        }


# 全局网络监控器实例
network_monitor = NetworkMonitor()
offline_manager = OfflineModeManager(network_monitor)
