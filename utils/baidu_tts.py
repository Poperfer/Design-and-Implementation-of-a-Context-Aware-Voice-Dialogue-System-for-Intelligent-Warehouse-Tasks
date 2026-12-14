#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
百度 AI 语音合成 (TTS) 模块
使用百度语音合成 API 进行文字转语音
"""

import json
import base64
import requests
from typing import Optional, Dict, Any


class BaiduTTS:
    """百度语音合成客户端"""
    
    def __init__(self, app_id: str = "", api_key: str = "", secret_key: str = ""):
        """
        初始化百度语音合成客户端
        
        Args:
            app_id: 百度应用 ID
            api_key: 百度 API Key
            secret_key: 百度 Secret Key
        """
        self.app_id = app_id
        self.api_key = api_key
        self.secret_key = secret_key
        self.access_token = None
        
        # API 地址
        self.token_url = "https://aip.baidubce.com/oauth/2.0/token"
        self.tts_url = "https://tsn.baidu.com/text2audio"
        
        # 如果有密钥，自动获取 token
        if api_key and secret_key:
            self._get_access_token()
    
    def _get_access_token(self) -> bool:
        """
        获取百度 API 访问令牌
        
        Returns:
            是否成功获取 token
        """
        try:
            params = {
                "grant_type": "client_credentials",
                "client_id": self.api_key,
                "client_secret": self.secret_key
            }
            response = requests.post(self.token_url, params=params, timeout=10)
            result = response.json()
            
            if "access_token" in result:
                self.access_token = result["access_token"]
                print("[OK] 百度 TTS Token 获取成功")
                return True
            else:
                print(f"[ERROR] 获取 Token 失败: {result.get('error_description', '未知错误')}")
                return False
                
        except Exception as e:
            print(f"[ERROR] 获取 Token 异常: {e}")
            return False
    
    def synthesize(self, text: str, 
                   per: int = 4, 
                   spd: int = 5, 
                   pit: int = 5, 
                   vol: int = 5,
                   aue: int = 3) -> Dict[str, Any]:
        """
        语音合成
        
        Args:
            text: 要合成的文本（最长1024字节）
            per: 发音人选择
                0: 度小美（女声）
                1: 度小宇（男声）
                3: 度逍遥（情感男声）
                4: 度丫丫（情感女声）
                5: 度小娇（女声）
                6: 度小萌（萌系女声）
                7: 度米朵（可爱女声）
                8: 度小伟（男声）
                9: 度小新（男声）
                10: 度小鹿（女声）
                11: 度小薇（女声）
                103: 度米朵（精品）
                106: 度博文（男声）
                110: 度小童（童声）
                111: 度小萌（精品）
            spd: 语速，取值0-15，默认5
            pit: 音调，取值0-15，默认5
            vol: 音量，取值0-15，默认5
            aue: 音频格式
                3: mp3
                4: pcm-16k
                5: pcm-8k
                6: wav
            
        Returns:
            合成结果字典，包含 success 和 audio_data（base64编码）或 error
        """
        if not self.access_token:
            if not self._get_access_token():
                return {
                    "success": False,
                    "error": "无法获取访问令牌，请检查 API Key 配置"
                }
        
        if not text or len(text.encode('utf-8')) > 1024:
            return {
                "success": False,
                "error": "文本为空或超过1024字节限制"
            }
        
        try:
            # 构建请求参数
            params = {
                "tex": text,
                "tok": self.access_token,
                "cuid": "warehouse_voice_system",
                "ctp": 1,  # 客户端类型，web端固定为1
                "lan": "zh",  # 语言，中文
                "per": per,
                "spd": spd,
                "pit": pit,
                "vol": vol,
                "aue": aue
            }
            
            # 发送合成请求
            headers = {'Content-Type': 'application/x-www-form-urlencoded'}
            response = requests.post(
                self.tts_url,
                data=params,
                headers=headers,
                timeout=30
            )
            
            # 检查响应类型
            content_type = response.headers.get('Content-Type', '')
            
            if 'audio' in content_type or 'application/octet-stream' in content_type:
                # 成功返回音频数据
                audio_base64 = base64.b64encode(response.content).decode('utf-8')
                return {
                    "success": True,
                    "audio_data": audio_base64,
                    "content_type": content_type,
                    "audio_format": "mp3" if aue == 3 else ("pcm" if aue in [4, 5] else "wav")
                }
            else:
                # 返回错误信息
                try:
                    error_result = response.json()
                    error_msg = error_result.get('err_msg', error_result.get('error', '未知错误'))
                    
                    # Token 过期，尝试重新获取
                    if 'token' in error_msg.lower() or error_result.get('err_no') == 500:
                        print("Token 可能过期，尝试重新获取...")
                        if self._get_access_token():
                            return self.synthesize(text, per, spd, pit, vol, aue)
                    
                    return {
                        "success": False,
                        "error": f"合成失败: {error_msg}"
                    }
                except:
                    return {
                        "success": False,
                        "error": f"合成失败: {response.text[:200]}"
                    }
                
        except requests.exceptions.Timeout:
            return {
                "success": False,
                "error": "请求超时，请检查网络连接"
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"合成异常: {str(e)}"
            }
    
    def synthesize_to_file(self, text: str, output_path: str, **kwargs) -> Dict[str, Any]:
        """
        合成语音并保存到文件
        
        Args:
            text: 要合成的文本
            output_path: 输出文件路径
            **kwargs: 其他合成参数（per, spd, pit, vol, aue）
            
        Returns:
            合成结果字典
        """
        result = self.synthesize(text, **kwargs)
        
        if result.get("success"):
            try:
                audio_data = base64.b64decode(result["audio_data"])
                with open(output_path, 'wb') as f:
                    f.write(audio_data)
                result["file_path"] = output_path
                result["file_size"] = len(audio_data)
            except Exception as e:
                return {
                    "success": False,
                    "error": f"保存文件失败: {str(e)}"
                }
        
        return result


# 测试代码
if __name__ == "__main__":
    import os
    
    app_id = os.getenv("BAIDU_APP_ID", "")
    api_key = os.getenv("BAIDU_API_KEY", "")
    secret_key = os.getenv("BAIDU_SECRET_KEY", "")
    
    if api_key and secret_key:
        tts = BaiduTTS(app_id, api_key, secret_key)
        
        # 测试合成
        result = tts.synthesize("您好，欢迎使用智能仓储语音对话系统")
        if result.get("success"):
            print("语音合成成功")
            # 保存到文件测试
            tts.synthesize_to_file(
                "您好，欢迎使用智能仓储语音对话系统",
                "test_tts.mp3"
            )
        else:
            print(f"合成失败: {result.get('error')}")
    else:
        print("请配置百度 API 密钥环境变量")
