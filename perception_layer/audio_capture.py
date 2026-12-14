#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
感知层 - 音频采集与降噪模块
负责从麦克风采集音频数据，并进行降噪处理
"""

import pyaudio
import numpy as np
import threading
import time
from typing import Optional, Callable


class AudioCapture:
    """音频采集与降噪类"""
    
    def __init__(self, settings):
        self.settings = settings
        self.is_running = False
        self.audio_data_callback: Optional[Callable] = None
        
        # 音频流对象
        self.audio_stream = None
        self.pyaudio_instance = None
        
        # 降噪相关
        self.noise_profile = None
        self.is_recording_noise_profile = False
        
        # 线程
        self.capture_thread = None
        
    def set_audio_callback(self, callback: Callable):
        """设置音频数据回调函数"""
        self.audio_data_callback = callback
    
    def start(self):
        """启动音频采集"""
        if self.is_running:
            return
            
        self.is_running = True
        self.pyaudio_instance = pyaudio.PyAudio()
        
        # 打开音频流
        self.audio_stream = self.pyaudio_instance.open(
            format=pyaudio.paInt16,
            channels=self.settings.channels,
            rate=self.settings.sample_rate,
            input=True,
            frames_per_buffer=self.settings.chunk_size
        )
        
        # 启动采集线程
        self.capture_thread = threading.Thread(target=self._capture_loop)
        self.capture_thread.daemon = True
        self.capture_thread.start()
        
        print("音频采集模块已启动")
    
    def stop(self):
        """停止音频采集"""
        self.is_running = False
        
        if self.audio_stream:
            self.audio_stream.stop_stream()
            self.audio_stream.close()
            
        if self.pyaudio_instance:
            self.pyaudio_instance.terminate()
            
        if self.capture_thread and self.capture_thread.is_alive():
            self.capture_thread.join(timeout=1.0)
            
        print("音频采集模块已停止")
    
    def _capture_loop(self):
        """音频采集循环"""
        while self.is_running:
            try:
                # 读取音频数据
                audio_data = self.audio_stream.read(self.settings.chunk_size)
                
                # 转换为numpy数组
                audio_array = np.frombuffer(audio_data, dtype=np.int16)
                
                # 降噪处理
                if self.settings.noise_reduction_enabled:
                    processed_audio = self._reduce_noise(audio_array)
                else:
                    processed_audio = audio_array
                
                # 调用回调函数处理音频数据
                if self.audio_data_callback:
                    self.audio_data_callback(processed_audio)
                    
            except Exception as e:
                print(f"音频采集错误: {e}")
                time.sleep(0.01)  # 避免忙等待
    
    def _reduce_noise(self, audio_data: np.ndarray) -> np.ndarray:
        """简单的降噪处理"""
        # 如果正在录制噪声样本，则更新噪声轮廓
        if self.is_recording_noise_profile:
            if self.noise_profile is None:
                self.noise_profile = np.abs(audio_data).mean()
            else:
                # 更新噪声轮廓（移动平均）
                alpha = 0.1
                self.noise_profile = (1 - alpha) * self.noise_profile + alpha * np.abs(audio_data).mean()
            return audio_data
        
        # 如果有噪声轮廓，则进行降噪
        if self.noise_profile is not None:
            # 简单的能量阈值降噪
            audio_abs = np.abs(audio_data)
            mask = audio_abs > (self.noise_profile * 1.5)  # 阈值为噪声水平的1.5倍
            denoised_audio = audio_data * mask
            return denoised_audio
        
        return audio_data
    
    def start_noise_profiling(self, duration: float = 2.0):
        """开始录制噪声样本"""
        self.is_recording_noise_profile = True
        print(f"开始录制噪声样本 {duration} 秒...")
        
        # 在指定时间后停止录制
        def stop_profiling():
            time.sleep(duration)
            self.is_recording_noise_profile = False
            print("噪声样本录制完成")
            
        threading.Thread(target=stop_profiling).start()


# 测试代码
if __name__ == "__main__":
    from config.settings import Settings
    
    settings = Settings()
    audio_capture = AudioCapture(settings)
    
    def audio_callback(data):
        # 简单的回调处理
        print(f"接收到音频数据，长度: {len(data)}")
    
    audio_capture.set_audio_callback(audio_callback)
    audio_capture.start()
    
    # 录制2秒噪声样本
    audio_capture.start_noise_profiling(2.0)
    
    try:
        time.sleep(5)
    except KeyboardInterrupt:
        pass
    finally:
        audio_capture.stop()