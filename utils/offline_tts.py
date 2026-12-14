#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
离线语音合成模块 (pyttsx3)
使用 pyttsx3 进行本地文字转语音，无需联网
"""

import os
import tempfile
from typing import Optional, Dict, Any


class OfflineTTS:
    """离线语音合成客户端 (pyttsx3)"""
    
    def __init__(self):
        """初始化离线语音合成客户端"""
        self.engine = None
        self._init_engine()
    
    def _init_engine(self):
        """初始化 pyttsx3 引擎"""
        try:
            import pyttsx3
            print("[OfflineTTS] 正在初始化 pyttsx3 引擎...")
            self.engine = pyttsx3.init()
            
            # 获取可用的语音
            voices = self.engine.getProperty('voices')
            if voices:
                # 尝试找到中文语音
                chinese_voice = None
                for voice in voices:
                    if 'chinese' in voice.name.lower() or 'zh' in voice.id.lower():
                        chinese_voice = voice
                        break
                
                if chinese_voice:
                    self.engine.setProperty('voice', chinese_voice.id)
                    print(f"[OfflineTTS] 已设置中文语音: {chinese_voice.name}")
                else:
                    print(f"[OfflineTTS] 使用默认语音: {voices[0].name}")
            
            print("[OfflineTTS] 引擎初始化完成")
            
        except ImportError:
            print("[ERROR] 未安装 pyttsx3 库，请运行: pip install pyttsx3")
            raise
        except Exception as e:
            print(f"[ERROR] 初始化 pyttsx3 引擎失败: {e}")
            raise
    
    def synthesize(self, text: str, 
                   rate: int = 200,
                   volume: float = 0.9) -> Dict[str, Any]:
        """
        语音合成
        
        Args:
            text: 要合成的文本
            rate: 语速（默认200，范围通常100-300）
            volume: 音量（0.0-1.0）
            
        Returns:
            合成结果字典，包含音频文件路径
        """
        if self.engine is None:
            return {
                "success": False,
                "error": "TTS 引擎未初始化"
            }
        
        if not text or not text.strip():
            return {
                "success": False,
                "error": "文本内容为空"
            }
        
        try:
            # 保存当前设置
            original_rate = self.engine.getProperty('rate')
            original_volume = self.engine.getProperty('volume')
            
            # 设置语速和音量
            self.engine.setProperty('rate', rate)
            self.engine.setProperty('volume', volume)
            
            # 创建临时文件
            temp_file = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
            temp_path = temp_file.name
            temp_file.close()
            
            # 合成语音到文件
            self.engine.save_to_file(text, temp_path)
            self.engine.runAndWait()
            
            # 恢复原始设置
            self.engine.setProperty('rate', original_rate)
            self.engine.setProperty('volume', original_volume)
            
            # 读取音频数据
            with open(temp_path, 'rb') as f:
                audio_data = f.read()
            
            # 删除临时文件
            os.unlink(temp_path)
            
            return {
                "success": True,
                "audio_data": audio_data,
                "format": "wav",
                "text": text
            }
            
        except Exception as e:
            print(f"[OfflineTTS] 合成失败: {e}")
            return {
                "success": False,
                "error": f"合成失败: {str(e)}"
            }
    
    def speak(self, text: str, rate: int = 200, volume: float = 0.9) -> Dict[str, Any]:
        """
        直接播放语音（不保存文件）
        
        Args:
            text: 要播放的文本
            rate: 语速
            volume: 音量
            
        Returns:
            播放结果字典
        """
        if self.engine is None:
            return {
                "success": False,
                "error": "TTS 引擎未初始化"
            }
        
        try:
            # 保存当前设置
            original_rate = self.engine.getProperty('rate')
            original_volume = self.engine.getProperty('volume')
            
            # 设置语速和音量
            self.engine.setProperty('rate', rate)
            self.engine.setProperty('volume', volume)
            
            # 播放语音
            self.engine.say(text)
            self.engine.runAndWait()
            
            # 恢复原始设置
            self.engine.setProperty('rate', original_rate)
            self.engine.setProperty('volume', original_volume)
            
            return {
                "success": True,
                "message": "播放完成"
            }
            
        except Exception as e:
            print(f"[OfflineTTS] 播放失败: {e}")
            return {
                "success": False,
                "error": f"播放失败: {str(e)}"
            }
    
    def get_voices(self) -> list:
        """获取可用的语音列表"""
        if self.engine is None:
            return []
        
        try:
            voices = self.engine.getProperty('voices')
            return [
                {
                    "id": voice.id,
                    "name": voice.name,
                    "languages": voice.languages if hasattr(voice, 'languages') else [],
                    "gender": voice.gender if hasattr(voice, 'gender') else "unknown"
                }
                for voice in voices
            ]
        except Exception as e:
            print(f"[OfflineTTS] 获取语音列表失败: {e}")
            return []
    
    def is_available(self) -> bool:
        """检查 TTS 是否可用"""
        return self.engine is not None


# 全局 Offline TTS 实例（懒加载）
_offline_tts = None


def get_offline_tts() -> OfflineTTS:
    """获取 Offline TTS 实例（单例模式）"""
    global _offline_tts
    if _offline_tts is None:
        _offline_tts = OfflineTTS()
    return _offline_tts
