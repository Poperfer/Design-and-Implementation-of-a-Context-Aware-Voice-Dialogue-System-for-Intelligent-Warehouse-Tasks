#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
百度 AI 语音识别 (ASR) 模块
使用百度语音识别 API 进行语音转文字
"""

import json
import base64
import requests
from typing import Optional, Dict, Any


class BaiduASR:
    """百度语音识别客户端"""
    
    def __init__(self, app_id: str = "", api_key: str = "", secret_key: str = ""):
        """
        初始化百度语音识别客户端
        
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
        self.asr_url = "https://vop.baidu.com/server_api"
        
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
                print("[OK] 百度 ASR Token 获取成功")
                return True
            else:
                print(f"[ERROR] 获取 Token 失败: {result.get('error_description', '未知错误')}")
                return False
                
        except Exception as e:
            print(f"[ERROR] 获取 Token 异常: {e}")
            return False
    
    def recognize(self, audio_data: bytes, format: str = "pcm", rate: int = 16000) -> Dict[str, Any]:
        """
        语音识别
        
        Args:
            audio_data: 音频数据 (bytes)
            format: 音频格式 (pcm/wav/amr/m4a)
            rate: 采样率 (16000/8000)
            
        Returns:
            识别结果字典
        """
        if not self.access_token:
            if not self._get_access_token():
                return {
                    "success": False,
                    "error": "无法获取访问令牌，请检查 API Key 配置"
                }
        
        try:
            # Base64 编码音频数据
            audio_base64 = base64.b64encode(audio_data).decode('utf-8')
            
            # 构建请求参数
            # dev_pid: 语音识别模型ID
            # 1537: 普通话(纯中文识别) 输入法模型
            # 1737: 英语
            # 1637: 粤语
            # 1837: 四川话
            params = {
                "format": format,
                "rate": rate,
                "channel": 1,
                "cuid": "warehouse_voice_system",
                "token": self.access_token,
                "speech": audio_base64,
                "len": len(audio_data),
                "dev_pid": 1537  # 使用普通话输入法模型，适合短句识别
            }
            
            # 发送识别请求
            headers = {'Content-Type': 'application/json'}
            response = requests.post(
                self.asr_url,
                data=json.dumps(params),
                headers=headers,
                timeout=30
            )
            
            result = response.json()
            print(f"百度ASR原始响应: {result}")
            
            # 解析结果
            if result.get("err_no") == 0:
                results = result.get("result", [])
                if results:
                    recognized_text = results[0]
                    print(f"识别到的文本: {recognized_text}")
                    # 检查识别结果是否为空或仅包含空白字符
                    if not recognized_text or recognized_text.strip() == '':
                        return {
                            "success": False,
                            "error": "识别结果为空"
                        }
                    return {
                        "success": True,
                        "text": recognized_text,
                        "confidence": result.get("confidence", 0.9),
                        "raw_result": result
                    }
                else:
                    return {
                        "success": False,
                        "error": "未识别到语音内容"
                    }
            else:
                error_msg = result.get("err_msg", "未知错误")
                # Token 过期，尝试重新获取
                if result.get("err_no") == 3302 or result.get("err_no") == 3301:
                    print("Token 可能过期，尝试重新获取...")
                    if self._get_access_token():
                        return self.recognize(audio_data, format, rate)
                
                return {
                    "success": False,
                    "error": f"识别失败: {error_msg}",
                    "err_no": result.get("err_no")
                }
                
        except requests.exceptions.Timeout:
            return {
                "success": False,
                "error": "请求超时，请检查网络连接"
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"识别异常: {str(e)}"
            }
    
    def recognize_from_file(self, file_path: str) -> Dict[str, Any]:
        """
        从音频文件识别
        
        Args:
            file_path: 音频文件路径
            
        Returns:
            识别结果字典
        """
        try:
            with open(file_path, 'rb') as f:
                audio_data = f.read()
            
            print(f"读取音频文件: {file_path}, 大小: {len(audio_data)} bytes")
            print(f"音频数据前20字节: {audio_data[:20]}")
            
            # 根据文件扩展名判断格式
            # 注意：百度ASR支持的格式：pcm, wav, amr, m4a
            # webm 和 ogg 需要先转换为 wav 格式
            format_map = {
                '.pcm': 'pcm',
                '.wav': 'wav',
                '.amr': 'amr',
                '.m4a': 'm4a',
                '.mp3': 'wav',  # mp3 需要转换
                '.webm': 'wav',  # webm 需要转换
                '.ogg': 'wav'    # ogg 需要转换
            }
            
            file_ext = file_path.lower()[file_path.rfind('.'):]
            audio_format = format_map.get(file_ext, 'wav')  # 默认使用 wav
            print(f"音频格式: {audio_format} (原始扩展名: {file_ext})")
            
            return self.recognize(audio_data, audio_format)
            
        except FileNotFoundError:
            return {
                "success": False,
                "error": f"文件不存在: {file_path}"
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"读取文件失败: {str(e)}"
            }


# 测试代码
if __name__ == "__main__":
    # 测试需要配置百度 API 密钥
    import os
    
    app_id = os.getenv("BAIDU_APP_ID", "")
    api_key = os.getenv("BAIDU_API_KEY", "")
    secret_key = os.getenv("BAIDU_SECRET_KEY", "")
    
    if api_key and secret_key:
        asr = BaiduASR(app_id, api_key, secret_key)
        print("百度 ASR 模块初始化完成")
    else:
        print("请配置百度 API 密钥环境变量:")
        print("  export BAIDU_API_KEY=your_api_key")
        print("  export BAIDU_SECRET_KEY=your_secret_key")
