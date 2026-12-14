// 登录页面JavaScript - 增强版（兼容浏览器扩展）

// 使用闭包隔离全局作用域，防止与扩展冲突
(function() {
    'use strict';
    
    // 刷新验证码函数（全局可访问）
    window.refreshCaptcha = function() {
        const captchaImg = document.getElementById('captchaImage');
        if (captchaImg) {
            // 添加时间戳防止浏览器缓存
            const timestamp = new Date().getTime();
            
            console.log('[验证码] 开始刷新验证码，时间戳:', timestamp);
            
            // 先设置一个加载状态
            captchaImg.style.opacity = '0.5';
            captchaImg.src = `/api/captcha?t=${timestamp}`;
            
            // 图片加载完成后恢复透明度
            captchaImg.onload = function() {
                captchaImg.style.opacity = '1';
                console.log('[验证码] 验证码加载成功');
            };
            
            // 图片加载失败时的处理
            captchaImg.onerror = function() {
                captchaImg.style.opacity = '1';
                console.error('[验证码] 验证码加载失败，请刷新页面重试');
            };
            
            // 清空验证码输入框，方便用户重新输入
            const captchaInput = document.getElementById('captcha');
            if (captchaInput) {
                captchaInput.value = '';
                captchaInput.focus();
            }
        }
    };
    
    // 登录表单提交
    document.addEventListener('DOMContentLoaded', function() {
        const loginForm = document.getElementById('loginForm');
        
        if (loginForm) {
            loginForm.addEventListener('submit', async function(e) {
                e.preventDefault();
                
                const username = document.getElementById('username').value.trim();
                const password = document.getElementById('password').value;
                const captcha = document.getElementById('captcha').value.trim();
                
                // 隐藏错误消息
                const errorDiv = document.getElementById('errorMessage');
                if (errorDiv) {
                    errorDiv.style.display = 'none';
                }
                
                // 禁用登录按钮
                const submitBtn = this.querySelector('button[type="submit"]');
                submitBtn.disabled = true;
                submitBtn.textContent = '登录中...';
                
                try {
                    console.log('[登录] 开始提交登录请求');
                    const response = await fetch('/api/login', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        body: JSON.stringify({
                            username: username,
                            password: password,
                            captcha: captcha
                        })
                    });
                    
                    console.log('[登录] 收到响应，状态码:', response.status);
                    const data = await response.json();
                    console.log('[登录] 响应数据:', data);
                    
                    if (data.success) {
                        console.log('[登录成功] 用户信息:', data.user);
                        console.log('[登录成功] 角色:', data.user.role);
                        console.log('[登录成功] Origin:', window.location.origin);
                        
                        // 根据用户角色跳转（使用绝对路径，避免被扩展拦截）
                        // 使用 window.location.href 而不是 replace，确保 session 正确传递
                        if (data.user.role === 'ROLE_OPERATOR' || data.user.role === 'ROLE_WAREHOUSE_OPERATOR') {
                            console.log('[登录成功] 跳转到操作员页面');
                            const targetUrl = window.location.origin + '/operator';
                            console.log('[登录成功] 目标 URL:', targetUrl);
                            
                            // 延迟跳转，确保 session 已保存
                            setTimeout(() => {
                                window.location.href = targetUrl;
                            }, 100);
                        } else if (data.user.role === 'ROLE_ADMIN') {
                            console.log('[登录成功] 跳转到管理员页面');
                            const targetUrl = window.location.origin + '/admin';
                            console.log('[登录成功] 目标 URL:', targetUrl);
                            
                            // 延迟跳转，确保 session 已保存
                            setTimeout(() => {
                                window.location.href = targetUrl;
                            }, 100);
                        } else {
                            console.error('[登录错误] 未知的用户角色:', data.user.role);
                            throw new Error('未知的用户角色：' + data.user.role);
                        }
                    } else {
                        console.error('[登录失败]', data.message);
                        throw new Error(data.message || '登录失败');
                    }
                } catch (error) {
                    if (errorDiv) {
                        errorDiv.textContent = error.message;
                        errorDiv.style.display = 'block';
                    }
                    // 登录失败后刷新验证码
                    refreshCaptcha();
                } finally {
                    submitBtn.disabled = false;
                    submitBtn.textContent = '登录';
                }
            });
        }
        
        // 页面加载时自动刷新验证码（带延迟，确保 DOM 完全加载）
        setTimeout(function() {
            refreshCaptcha();
        }, 100);
    });
})();
