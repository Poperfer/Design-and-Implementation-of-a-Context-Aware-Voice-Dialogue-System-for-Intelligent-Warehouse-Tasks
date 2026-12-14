#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Whisper 离线语音识别模块
使用 OpenAI Whisper 模型进行本地语音转文字，无需联网
"""

import os
import tempfile
import wave
from typing import Optional, Dict, Any


class WhisperASR:
    """Whisper 离线语音识别客户端"""
    
    def __init__(self, model_size: str = "base"):
        """
        初始化 Whisper 语音识别客户端
        
        Args:
            model_size: 模型大小，可选 "tiny", "base", "small", "medium", "large"
                - tiny: 最快，准确率较低，约 39M
                - base: 平衡速度和准确率，约 74M (推荐)
                - small: 较慢，准确率较高，约 244M
                - medium: 慢，准确率高，约 769M
                - large: 最慢，准确率最高，约 1550M
        """
        self.model_size = model_size
        self.model = None
        self._load_model()
    
    def _load_model(self):
        """加载 Whisper 模型"""
        try:
            import whisper
            print(f"[Whisper] 正在加载 {self.model_size} 模型...")
            self.model = whisper.load_model(self.model_size)
            print(f"[Whisper] 模型加载完成")
        except ImportError:
            print("[ERROR] 未安装 whisper 库，请运行: pip install openai-whisper")
            raise
        except Exception as e:
            print(f"[ERROR] 加载 Whisper 模型失败: {e}")
            raise
    
    def recognize(self, audio_data: bytes, format: str = "pcm", rate: int = 16000) -> Dict[str, Any]:
        """
        语音识别
        
        Args:
            audio_data: 音频数据 (bytes)
            format: 音频格式 (pcm/wav/webm)
            rate: 采样率 (16000/44100)
            
        Returns:
            识别结果字典
        """
        if self.model is None:
            return {
                "success": False,
                "error": "Whisper 模型未加载"
            }
        
        try:
            # 将音频数据保存为临时文件
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
                temp_path = temp_file.name
                
                # 如果是 PCM 数据，需要添加 WAV 头
                if format.lower() == "pcm":
                    self._write_pcm_to_wav(audio_data, temp_path, rate)
                else:
                    temp_file.write(audio_data)
            
            # 使用 Whisper 进行识别
            result = self.model.transcribe(temp_path, language="zh")
            
            # 删除临时文件
            os.unlink(temp_path)
            
            text = result.get("text", "").strip()
            
            if text:
                return {
                    "success": True,
                    "text": text,
                    "confidence": result.get("confidence", 0.9),
                    "language": result.get("language", "zh")
                }
            else:
                return {
                    "success": False,
                    "error": "未能识别语音内容"
                }
                
        except Exception as e:
            print(f"[Whisper] 识别失败: {e}")
            return {
                "success": False,
                "error": f"识别失败: {str(e)}"
            }
    
    def _write_pcm_to_wav(self, pcm_data: bytes, wav_path: str, rate: int):
        """将 PCM 数据写入 WAV 文件"""
        with wave.open(wav_path, 'wb') as wav_file:
            wav_file.setnchannels(1)  # 单声道
            wav_file.setsampwidth(2)  # 16位
            wav_file.setframerate(rate)
            wav_file.writeframes(pcm_data)
    
    def is_available(self) -> bool:
        """检查 Whisper 是否可用"""
        return self.model is not None


# 全局 Whisper ASR 实例（懒加载）
_whisper_asr = None


def get_whisper_asr(model_size: str = "base") -> WhisperASR:
    """获取 Whisper ASR 实例（单例模式）"""
    global _whisper_asr
    if _whisper_asr is None:
        _whisper_asr = WhisperASR(model_size)
    return _whisper_asr
