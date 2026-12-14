(function () {
    "use strict";

    const state = {
        user: window.userInfo || {},
        files: [],
        recognition: null,
        listening: false,
        warehouseId: null,
        // 对话轮次管理
        sessions: [],
        currentSessionId: null,
        sessionMessages: {},  // sessionId -> messages[]
        // TTS状态
        ttsEnabled: false,
        ttsVolume: 80,
        ttsSpeed: 5,
        ttsPitch: 5,
        ttsSpeaking: false,
        ttsAudio: null  // 当前播放的音频对象
    };
    
    // Session状态检测
    let sessionCheckInterval = null;
    let isRedirecting = false;
    
    async function checkSessionStatus() {
        try {
            const response = await fetch('/api/auth/check', {
                credentials: 'same-origin'
            });
            
            // 检查响应状态码
            if (response.status === 404) {
                // API端点不存在，跳过检查
                console.warn('[Session检查] /api/auth/check 端点不存在，跳过检查');
                return true;
            }
            
            if (response.status === 401 || response.status === 403) {
                handleSessionExpired('登录已过期，请重新登录');
                return false;
            }
            
            // 检查内容类型，确保是JSON
            const contentType = response.headers.get('content-type');
            if (!contentType || !contentType.includes('application/json')) {
                // 返回的不是JSON，可能是HTML错误页面
                console.warn('[Session检查] 返回非JSON响应，可能已登出');
                handleSessionExpired('登录状态已失效，请重新登录');
                return false;
            }
            
            const result = await response.json();
            
            if (!result.success || !result.authenticated) {
                handleSessionExpired('登录已过期，请重新登录');
                return false;
            }
            
            // 检查角色是否匹配（仓管员）
            const role = result.user.role;
            if (role !== 'ROLE_OPERATOR' && role !== 'ROLE_WAREHOUSE_OPERATOR') {
                handleSessionExpired('当前登录账户已变更，请重新登录仓管员账户');
                return false;
            }
            
            return true;
        } catch (error) {
            console.error('[Session检查] 检查失败:', error);
            // 解析JSON失败，可能是Session过期返回了HTML页面
            if (error instanceof SyntaxError) {
                console.warn('[Session检查] JSON解析失败，可能已登出');
                // 不立即跳转，给网络波动留余地
            }
            return true; // 网络错误时不强制登出
        }
    }
    
    function handleSessionExpired(message) {
        if (isRedirecting) return;
        isRedirecting = true;
        
        if (sessionCheckInterval) clearInterval(sessionCheckInterval);
        
        // 会话过期时，调用logout API清理在线状态
        fetch('/api/logout', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            credentials: 'same-origin'
        }).then(response => {
            console.log('[会话过期] 已尝试清理在线状态');
        }).catch(error => {
            console.error('[会话过期] 清理在线状态失败:', error);
        }).finally(() => {
            // 无论API调用是否成功，都显示提示并跳转
            alert(message);
            window.location.href = '/login';
        });
    }

    const el = {};

    function pick() {
        el.chatStream = document.getElementById("chatStream");
        el.commandInput = document.getElementById("commandInput");
        el.startVoiceBtn = document.getElementById("startVoiceBtn");
        el.stopVoiceBtn = document.getElementById("stopVoiceBtn");
        el.sendCommandBtn = document.getElementById("sendCommandBtn");
        el.asrStatus = document.getElementById("asrStatus");
        el.refreshContextBtn = document.getElementById("refreshContextBtn");
        el.resetContextBtn = document.getElementById("resetContextBtn");
        el.ctxState = document.getElementById("ctxState");
        el.ctxTurn = document.getElementById("ctxTurn");
        el.ctxIntent = document.getElementById("ctxIntent");
        el.ctxScene = document.getElementById("ctxScene");
        el.ctxSummary = document.getElementById("ctxSummary");
        el.ctxJson = document.getElementById("ctxJson");
        el.batchInput = document.getElementById("batchInput");
        el.runBatchBtn = document.getElementById("runBatchBtn");
        el.batchResultHint = document.getElementById("batchResultHint");
        el.batchResultBox = document.getElementById("batchResultBox");
        el.attachmentInput = document.getElementById("attachmentInput");
        el.attachmentList = document.getElementById("attachmentList");
        el.extractAttachmentBtn = document.getElementById("extractAttachmentBtn");
        el.refreshAlertBtn = document.getElementById("refreshAlertBtn");
        el.lowStockThreshold = document.getElementById("lowStockThreshold");
        el.expiryThreshold = document.getElementById("expiryThreshold");
        el.alertList = document.getElementById("alertList");
        el.refreshUndoBtn = document.getElementById("refreshUndoBtn");
        el.undoList = document.getElementById("undoList");
        el.toast = document.getElementById("toast");
        el.logoutBtn = document.getElementById("logoutBtn");
        el.warehouseSelect = document.getElementById("warehouseSelect");
        el.inventoryViewBtn = document.getElementById("inventoryViewBtn");
        el.warehouseManageBtn = document.getElementById("warehouseManageBtn");
        el.currentWarehouseName = document.getElementById("currentWarehouseName");
        el.helpBtn = document.getElementById("helpBtn");
        el.helpModal = document.getElementById("helpModal");
        el.closeHelpBtn = document.getElementById("closeHelpBtn");
        el.insertHelpExampleBtn = document.getElementById("insertHelpExampleBtn");
        el.guideBtn = document.getElementById("guideBtn");
        el.guideTooltip = document.getElementById("guideTooltip");
        // 新增：个人设置和库存查看相关元素
        el.userName = document.getElementById("userName");
        // 对话轮次管理元素
        el.sessionList = document.getElementById("sessionList");
        el.newSessionBtn = document.getElementById("newSessionBtn");
        // TTS相关元素
        el.ttsToggleBtn = document.getElementById("ttsToggleBtn");
        el.ttsStatus = document.getElementById("ttsStatus");
        el.ttsControlPanel = document.getElementById("ttsControlPanel");
        el.closeTtsPanelBtn = document.getElementById("closeTtsPanelBtn");
        el.ttsVolumeSlider = document.getElementById("ttsVolumeSlider");
        el.ttsVolumeValue = document.getElementById("ttsVolumeValue");
        el.ttsSpeedSlider = document.getElementById("ttsSpeedSlider");
        el.ttsSpeedValue = document.getElementById("ttsSpeedValue");
        el.ttsPitchSlider = document.getElementById("ttsPitchSlider");
        el.ttsPitchValue = document.getElementById("ttsPitchValue");
        el.ttsTestBtn = document.getElementById("ttsTestBtn");
    }

    function notify(msg) {
        if (!el.toast) return;
        el.toast.textContent = msg;
        el.toast.classList.add("show");
        window.setTimeout(() => el.toast.classList.remove("show"), 1800);
    }

    async function api(path, options) {
        const res = await fetch(path, {
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            ...(options || {})
        });
        const ct = res.headers.get("content-type") || "";
        const data = ct.includes("application/json") ? await res.json() : {};
        if (!res.ok) {
            throw new Error(data.message || data.error || "请求失败");
        }
        return data;
    }

    // 消息ID计数器
    let messageIdCounter = 0;
    
    // 存储消息元数据
    const messageMeta = new Map();  // id -> { type, text, executionData }

    function appendMessage(type, text, saveToSession = true, executionData = null) {
        const div = document.createElement("div");
        const msgId = 'msg_' + (++messageIdCounter);
        div.className = `message ${type}`;
        div.id = msgId;
        
        // 存储消息元数据
        messageMeta.set(msgId, { type, text, executionData });
        
        // 创建消息内容区域
        const contentDiv = document.createElement("div");
        contentDiv.className = "message-content";
        contentDiv.textContent = text;
        div.appendChild(contentDiv);
        
        // 创建编辑输入框（默认隐藏）
        const editInput = document.createElement("textarea");
        editInput.className = "edit-input";
        editInput.value = text;
        div.appendChild(editInput);
        
        // 创建操作按钮区域
        const actionsDiv = document.createElement("div");
        actionsDiv.className = "message-actions";
        
        if (type === 'user') {
            // 用户消息：编辑、复制
            actionsDiv.innerHTML = `
                <button class="msg-action-btn btn-edit" onclick="editMessage('${msgId}')">✏️ 编辑</button>
                <button class="msg-action-btn btn-copy" onclick="copyMessage('${msgId}')">📋 复制</button>
                <button class="msg-action-btn btn-save" style="display:none;" onclick="saveEdit('${msgId}')">💾 保存</button>
                <button class="msg-action-btn btn-cancel" style="display:none;" onclick="cancelEdit('${msgId}')">取消</button>
            `;
        } else {
            // 系统/错误消息：再次执行、撤销、删除
            actionsDiv.innerHTML = `
                <button class="msg-action-btn btn-rerun" onclick="rerunCommand('${msgId}')">🔄 再次执行</button>
                <button class="msg-action-btn btn-undo" onclick="undoLastOperation()">↩️ 撤销</button>
                <button class="msg-action-btn btn-delete" onclick="deleteMessage('${msgId}')">🗑️ 删除</button>
            `;
        }
        
        div.appendChild(actionsDiv);
        
        el.chatStream.appendChild(div);
        el.chatStream.scrollTop = el.chatStream.scrollHeight;
        
        // 保存到对话轮次
        if (saveToSession) {
            const role = (type === 'user') ? 'user' : 'assistant';
            addMessageToSession(role, text); // 异步保存，不等待
        }
        
        return msgId;
    }
    
    // 编辑消息
    window.editMessage = function(msgId) {
        const msgDiv = document.getElementById(msgId);
        if (!msgDiv) return;
        
        msgDiv.classList.add('editing');
        
        // 显示保存和取消按钮，隐藏编辑和复制按钮
        const actions = msgDiv.querySelector('.message-actions');
        actions.querySelector('.btn-edit').style.display = 'none';
        actions.querySelector('.btn-copy').style.display = 'none';
        actions.querySelector('.btn-save').style.display = 'inline-block';
        actions.querySelector('.btn-cancel').style.display = 'inline-block';
        
        // 聚焦输入框
        const editInput = msgDiv.querySelector('.edit-input');
        editInput.focus();
        editInput.setSelectionRange(editInput.value.length, editInput.value.length);
    };
    
    // 保存编辑
    window.saveEdit = async function(msgId) {
        const msgDiv = document.getElementById(msgId);
        if (!msgDiv) return;
        
        const editInput = msgDiv.querySelector('.edit-input');
        const newText = editInput.value.trim();
        
        if (!newText) {
            notify('指令内容不能为空');
            return;
        }
        
        const meta = messageMeta.get(msgId);
        const oldText = meta.text;
        
        if (newText === oldText) {
            cancelEdit(msgId);
            return;
        }
        
        // 更新消息内容
        const contentDiv = msgDiv.querySelector('.message-content');
        contentDiv.textContent = newText;
        meta.text = newText;
        
        // 退出编辑模式
        cancelEdit(msgId);
        
        // 执行新指令
        notify('正在执行编辑后的指令...');
        try {
            await executeSingleCommand(newText);
        } catch (err) {
            notify('执行失败: ' + err.message);
        }
    };
    
    // 取消编辑
    window.cancelEdit = function(msgId) {
        const msgDiv = document.getElementById(msgId);
        if (!msgDiv) return;
        
        msgDiv.classList.remove('editing');
        
        const actions = msgDiv.querySelector('.message-actions');
        actions.querySelector('.btn-edit').style.display = 'inline-block';
        actions.querySelector('.btn-copy').style.display = 'inline-block';
        actions.querySelector('.btn-save').style.display = 'none';
        actions.querySelector('.btn-cancel').style.display = 'none';
        
        // 恢复原始内容
        const meta = messageMeta.get(msgId);
        const editInput = msgDiv.querySelector('.edit-input');
        editInput.value = meta.text;
    };
    
    // 复制消息
    window.copyMessage = async function(msgId) {
        const meta = messageMeta.get(msgId);
        if (!meta) return;
        
        try {
            await navigator.clipboard.writeText(meta.text);
            notify('已复制到剪贴板');
        } catch (err) {
            // 降级方案
            const textarea = document.createElement('textarea');
            textarea.value = meta.text;
            document.body.appendChild(textarea);
            textarea.select();
            document.execCommand('copy');
            document.body.removeChild(textarea);
            notify('已复制到剪贴板');
        }
    };
    
    // 再次执行命令
    window.rerunCommand = async function(msgId) {
        // 找到对应的用户消息
        const msgDiv = document.getElementById(msgId);
        if (!msgDiv) return;
        
        // 向上查找最近的用户消息
        let prevElement = msgDiv.previousElementSibling;
        while (prevElement) {
            if (prevElement.classList.contains('user')) {
                const meta = messageMeta.get(prevElement.id);
                if (meta && meta.text) {
                    notify('正在重新执行指令...');
                    try {
                        await executeSingleCommand(meta.text);
                    } catch (err) {
                        notify('执行失败: ' + err.message);
                    }
                    return;
                }
            }
            prevElement = prevElement.previousElementSibling;
        }
        
        notify('未找到对应的用户指令');
    };
    
    // 撤销最后操作
    window.undoLastOperation = async function() {
        try {
            const data = await api("/api/undo/available?limit=1", { method: "GET" });
            const operations = data.operations || [];
            
            if (operations.length === 0) {
                notify('暂无可撤销的操作');
                return;
            }
            
            const operationId = operations[0].id;
            const result = await api("/api/undo/rollback", {
                method: "POST",
                body: JSON.stringify({ operation_id: operationId })
            });
            
            notify(result.message || '撤销成功');
            await refreshUndo();
            await refreshAlerts();
        } catch (err) {
            notify('撤销失败: ' + err.message);
        }
    };
    
    // 删除消息
    window.deleteMessage = function(msgId) {
        const msgDiv = document.getElementById(msgId);
        if (!msgDiv) return;
        
        // 淡出动画
        msgDiv.style.transition = 'opacity 0.3s, transform 0.3s';
        msgDiv.style.opacity = '0';
        msgDiv.style.transform = 'translateX(20px)';
        
        setTimeout(() => {
            msgDiv.remove();
            messageMeta.delete(msgId);
            notify('消息已删除');
        }, 300);
    };

    function mapRoleForApi(role) {
        if (role === "ROLE_ADMIN") return "backend_admin";
        return "warehouse_admin";
    }

    // 意图翻译映射表
    function translateIntent(intent) {
        const intentMap = {
            'add': '📥 入库操作',
            'delete': '📤 出库操作',
            'update': '📝 更新操作',
            'inbound': '📥 入库操作',
            'outbound': '📤 出库操作',
            'query': '🔍 库存查询',
            'check': '📋 库存盘点',
            'move': '🔄 移库操作',
            'inventory': '📋 库存盘点',
            'inventory_inbound': '📥 入库操作',
            'inventory_outbound': '📤 出库操作',
            'inventory_query': '🔍 库存查询',
            'inventory_check': '📋 库存盘点',
            'inventory_move': '🔄 移库操作',
            'batch': '📦 批量操作',
            'freeze': '❄️ 冻结操作',
            'unfreeze': '🔓 解冻操作',
            'unknown': '❓ 未知意图'
        };
        return intentMap[intent] || `📝 ${intent}`;
    }

    // 格式化实体信息
    function formatEntities(entities) {
        if (!entities || Object.keys(entities).length === 0) return '';
        
        const parts = [];
        if (entities.product) parts.push(`商品:${entities.product}`);
        if (entities.quantity) parts.push(`数量:${entities.quantity}`);
        if (entities.location) parts.push(`库位:${entities.location}`);
        if (entities.unit) parts.push(`单位:${entities.unit}`);
        if (entities.from_location) parts.push(`从:${entities.from_location}`);
        if (entities.to_location) parts.push(`到:${entities.to_location}`);
        
        return parts.join(' | ');
    }

    async function executeSingleCommand(rawText) {
        const text = (rawText || "").trim();
        if (!text) return;
        
        // 如果没有当前对话轮次，自动创建一个
        if (!state.currentSessionId) {
            createSession(text.substring(0, 20) + (text.length > 20 ? '...' : '')); // 异步创建
        } else {
            // 更新对话名称为最后一条指令
            updateSessionName(text); // 异步更新
        }

        appendMessage("user", text);

        const nlu = await api("/api/nlu", {
            method: "POST",
            body: JSON.stringify({ text })
        });

        // 显示意图识别结果（翻译）
        if (nlu && nlu.intent) {
            const intentTranslation = translateIntent(nlu.intent);
            const entitiesStr = formatEntities(nlu.entities);
            
            // 检查是否有同义词替换（比较original_text和normalized_text）
            const normalizedText = nlu.normalized_text || '';
            const originalInputText = text;
            let synonymInfo = '';
            
            // 如果normalized_text与original_text不同，说明进行了同义词替换
            if (normalizedText && normalizedText !== originalInputText.replace(/\s+/g, '')) {
                synonymInfo = '\n🔄 同义词替换："' + originalInputText + '" → "' + normalizedText + '"';
            }
            
            const translationText = `📝 识别结果：${intentTranslation}${entitiesStr ? ' | ' + entitiesStr : ''}${synonymInfo}`;
            appendMessage("system", translationText);
        }

        const dialogue = await api("/api/dialogue", {
            method: "POST",
            body: JSON.stringify({
                intent: nlu.intent,
                entities: nlu.entities || {},
                confidence: nlu.confidence || 0.9,
                original_text: text,
                warehouse_id: state.warehouseId
            })
        });

        if (dialogue && dialogue.response) {
            appendMessage("system", dialogue.response);
            // TTS播报对话响应
            if (state.ttsEnabled) {
                speakText(dialogue.response);
            }
        }

        if (dialogue && dialogue.action === "execute") {
            // 获取当前仓库名称
            const warehouseName = el.currentWarehouseName ? el.currentWarehouseName.textContent : `仓库#${state.warehouseId}`;
            
            // 显示执行中提示
            const processingMsgId = appendMessage("system", "⏳ 正在执行操作...", false);
            
            try {
                const exec = await api("/api/execute", {
                    method: "POST",
                    body: JSON.stringify({
                        intent: dialogue.intent,
                        slots: dialogue.slots || {},
                        original_text: text,
                        operator: state.user.username || "warehouse",
                        role: mapRoleForApi(state.user.role),
                        warehouse_id: state.warehouseId,
                        warehouse_name: warehouseName
                    })
                });
                
                // 移除执行中提示
                const processingMsg = document.getElementById(processingMsgId);
                if (processingMsg) processingMsg.remove();
                
                // 显示执行结果
                const execMsg = exec.message || (exec.success ? '操作执行成功' : '操作执行失败');
                
                // 构建更详细的执行结果消息
                let detailedMsg = execMsg;
                
                // 如果有执行摘要，添加摘要信息
                if (exec.execution_summary) {
                    const summary = exec.execution_summary;
                    const timestamp = new Date(summary.timestamp).toLocaleString('zh-CN');
                    detailedMsg += `\n\n📋 执行摘要：\n- 操作类型：${translateIntent(summary.intent)}\n- 操作员：${summary.operator}\n- 执行时间：${timestamp}`;
                }
                
                // 如果有受影响的商品信息，添加商品详情
                if (exec.affected_items && exec.affected_items.length > 0) {
                    detailedMsg += `\n\n📦 影响商品：`;
                    exec.affected_items.forEach(item => {
                        detailedMsg += `\n- ${item.product_name}：${item.action} ${item.quantity} ${item.unit}`;
                    });
                }
                
                appendMessage(exec.success ? "system" : "error", detailedMsg);
                
                // 如果是入库/出库/批量操作，额外刷新库存列表
                if (exec.success && (dialogue.intent === 'add' || dialogue.intent === 'delete' || dialogue.intent === 'update' || dialogue.intent === 'batch')) {
                    // 延迟刷新以确保数据库已更新
                    setTimeout(async () => {
                        await refreshInventory();
                        await refreshAlerts();
                    }, 500);
                }
                
                // TTS播报执行结果
                if (state.ttsEnabled) {
                    speakText(execMsg);
                }
            } catch (execErr) {
                // 移除执行中提示
                const processingMsg = document.getElementById(processingMsgId);
                if (processingMsg) processingMsg.remove();
                
                appendMessage("error", `执行失败：${execErr.message}`);
                if (state.ttsEnabled) {
                    speakText('操作执行失败');
                }
            }
        }

        await refreshContext();
        await refreshAlerts();
        await refreshUndo();
    }

    async function runBatch() {
        const text = (el.batchInput.value || "").trim();
        if (!text) {
            notify("请输入批量指令");
            return;
        }
        
        // 验证仓库是否已选择
        if (!state.warehouseId) {
            notify("请先选择仓库");
            return;
        }
        
        // 获取当前仓库名称用于显示
        const warehouseName = el.currentWarehouseName ? el.currentWarehouseName.textContent : `仓库#${state.warehouseId}`;
        
        el.batchResultHint.textContent = "执行中...";
        el.batchResultBox.innerHTML = '<div class="batch-loading">正在逐条执行指令...</div>';
        
        try {
            const result = await api("/api/batch-execute", {
                method: "POST",
                body: JSON.stringify({
                    text,
                    username: state.user.username,
                    role: mapRoleForApi(state.user.role),
                    warehouse_id: state.warehouseId,
                    warehouse_name: warehouseName
                })
            });
            
            // 显示执行统计（包含仓库信息）
            const stats = `📦 ${warehouseName} | ✅ 成功: ${result.success_count} | ❌ 失败: ${result.failed_count} | ⏭️ 跳过: ${result.skipped_count} | 共: ${result.total_commands}`;
            el.batchResultHint.textContent = stats;
            
            // 显示详细报告
            if (result.results && result.results.length > 0) {
                const reportHtml = result.results.map(r => {
                    let className = 'batch-item';
                    let statusIcon = '❓';
                    let detailHtml = '';
                    
                    if (r.success) {
                        className += ' batch-success';
                        statusIcon = '✅';
                        // 显示执行结果详情
                        const execResult = r.execution_result || {};
                        if (execResult.message) {
                            detailHtml = `<div class="batch-detail">${execResult.message}</div>`;
                        }
                        if (execResult.inventory) {
                            detailHtml += `<div class="batch-inventory">商品ID: ${execResult.inventory.id || '-'} | 数量: ${execResult.inventory.quantity || '-'} | 货位: ${execResult.inventory.location || '-'}</div>`;
                        }
                    } else if (r.skipped) {
                        className += ' batch-skipped';
                        statusIcon = '⏭️';
                        const errMsg = r.error || (r.execution_result && r.execution_result.message) || '跳过';
                        detailHtml = `<div class="batch-detail batch-error">${errMsg}</div>`;
                    } else {
                        className += ' batch-failed';
                        statusIcon = '❌';
                        const errMsg = r.error || (r.execution_result && r.execution_result.message) || '失败';
                        detailHtml = `<div class="batch-detail batch-error">${errMsg}</div>`;
                    }
                    
                    const intentLabel = r.intent ? `<span class="batch-intent">[${r.intent}]</span>` : '';
                    return `<div class="${className}">
                        <div class="batch-main">${statusIcon} #${r.index} ${intentLabel} ${r.command}</div>
                        ${detailHtml}
                    </div>`;
                }).join('');
                el.batchResultBox.innerHTML = reportHtml;
            } else {
                el.batchResultBox.textContent = '无执行结果';
            }
            
            // 刷新相关数据
            await refreshAlerts();
            await refreshUndo();
            
            // TTS播报批量执行结果
            if (state.ttsEnabled) {
                const summaryText = `批量执行完成，成功${result.success_count}条，失败${result.failed_count}条`;
                speakText(summaryText);
            }
            
        } catch (err) {
            el.batchResultHint.textContent = "执行失败";
            el.batchResultBox.innerHTML = `<div class="batch-failed">错误: ${err.message}</div>`;
            // TTS播报错误
            if (state.ttsEnabled) {
                speakText('批量执行失败，' + err.message);
            }
        }
    }

    function renderFiles() {
        if (!state.files.length) {
            el.attachmentList.innerHTML = '<div class="empty-hint">暂无附件</div>';
            return;
        }
        el.attachmentList.innerHTML = state.files.map((f, i) => (
            `<div class="attachment-item">
                <div class="file-info">
                    <span class="file-icon">📄</span>
                    <span class="file-name">${f.name}</span>
                    <span class="file-size">(${Math.round(f.size / 1024)}KB)</span>
                </div>
                <button class="btn-remove" onclick="window.removeAttachment(${i})" title="删除">×</button>
            </div>`
        )).join("");
    }
    
    // 删除单个附件
    window.removeAttachment = function(idx) {
        state.files.splice(idx, 1);
        renderFiles();
        notify("已删除附件");
    };
    
    // 清空所有附件
    function clearAllAttachments() {
        if (!state.files.length) {
            notify("暂无附件可清空");
            return;
        }
        state.files = [];
        renderFiles();
        notify("已清空所有附件");
    }

    async function extractTextFromAttachments() {
        if (!state.files.length) {
            notify("请先选择附件");
            return;
        }
        const chunks = [];
        for (const file of state.files) {
            const fd = new FormData();
            const isImage = file.type && file.type.startsWith("image/");
            if (isImage) {
                fd.append("image", file);
                const res = await fetch("/api/ocr/image", { method: "POST", body: fd, credentials: "same-origin" });
                const data = await res.json();
                if (data.success && data.text) chunks.push(data.text);
            } else {
                fd.append("document", file);
                const res = await fetch("/api/ocr/document", { method: "POST", body: fd, credentials: "same-origin" });
                const data = await res.json();
                if (data.success && data.text) chunks.push(data.text);
            }
        }
        if (!chunks.length) {
            notify("未提取到可用文本");
            return;
        }
        el.commandInput.value = `${el.commandInput.value}\n${chunks.join("\n")}`.trim();
        notify("附件文本已追加到指令框");
    }

    async function refreshContext() {
        try {
            const ctx = await api("/api/context", { method: "GET" });
            el.ctxState.textContent = ctx.dialog_state || "--";
            el.ctxTurn.textContent = String(ctx.dialog_turn ?? "--");
            el.ctxIntent.textContent = ctx.current_intent || "--";
            el.ctxScene.textContent = ctx.scene || "--";
            el.ctxSummary.textContent = ctx.context_summary || "--";
            el.ctxJson.textContent = JSON.stringify({
                slots: ctx.slots || {},
                entities: ctx.context_entities || {},
                chain: ctx.context_chain || []
            }, null, 2);
        } catch (err) {
            el.ctxState.textContent = "获取失败";
            el.ctxJson.textContent = err.message;
        }
    }

    async function resetContext() {
        await api("/api/context/reset", { method: "POST", body: JSON.stringify({}) });
        await refreshContext();
        notify("上下文已重置");
    }

        async function refreshAlerts() {
        try {
            const q = new URLSearchParams({
                low_stock_threshold: String(el.lowStockThreshold?.value || 20),
                expiry_threshold_days: String(el.expiryThreshold?.value || 5)
            });
            
            // 添加仓库筛选参数
            if (state.warehouseId) {
                q.set('warehouse_id', String(state.warehouseId));
            }
            
            const data = await api(`/api/inventory/alerts?${q.toString()}`, { method: "GET" });
            
            const alerts = data.alerts || [];
            
            // 更新统计卡片
            const lowStockAlerts = alerts.filter(a => (a.alert_types || []).some(t => t.includes('低库存')));
            const expiryAlerts = alerts.filter(a => (a.alert_types || []).some(t => t.includes('临期') || t.includes('过期')));
            
            const lowStockCountEl = document.getElementById('lowStockCount');
            const expiryCountEl = document.getElementById('expiryCount');
            if (lowStockCountEl) lowStockCountEl.textContent = lowStockAlerts.length;
            if (expiryCountEl) expiryCountEl.textContent = expiryAlerts.length;
            
            if (!alerts.length) {
                el.alertList.innerHTML = '<div style="color: #28a745; padding: 10px;">✓ 当前无预警</div>';
                return;
            }
            
            el.alertList.innerHTML = alerts.map((a) => {
                const alertTypeText = (a.alert_types || []).join(', ');
                const isCritical = a.alert_level === 'critical';
                const bgColor = isCritical ? '#fff5f5' : '#fffbe6';
                const textColor = isCritical ? '#dc3545' : '#856404';
                return `<div class="item-row" style="background: ${bgColor}; border-left: 3px solid ${textColor}; padding: 8px; margin: 4px 0; border-radius: 4px;">
                    <div style="font-weight: 600; color: ${textColor};">${a.product_name || a.name || "未知商品"}</div>
                    <div style="font-size: 12px; color: #666;">库存: ${a.quantity ?? "-"} | 库位: ${a.location || "-"}</div>
                    <div style="font-size: 12px; color: ${textColor}; font-weight: 500;">${alertTypeText}</div>
                </div>`;
            }).join("");
        } catch (err) {
            el.alertList.innerHTML = `<div style="color: #dc3545; padding: 10px;">加载失败: ${err.message}</div>`;
            // 重置统计卡片
            const lowStockCountEl = document.getElementById('lowStockCount');
            const expiryCountEl = document.getElementById('expiryCount');
            if (lowStockCountEl) lowStockCountEl.textContent = '0';
            if (expiryCountEl) expiryCountEl.textContent = '0';
        }
    }

    async function refreshUndo() {
        try {
            // 改为获取15条记录
            const data = await api("/api/undo/available?limit=15", { method: "GET" });
            const list = data.operations || [];
            
            // 更新统计信息
            const availableCountEl = document.getElementById('undoAvailableCount');
            const expiringCountEl = document.getElementById('undoExpiringCount');
            
            // 计算即将过期（5分钟内）的数量
            const now = new Date();
            const expiringCount = list.filter(item => {
                if (!item.expires_at) return false;
                const expiresAt = new Date(item.expires_at);
                const remainingMs = expiresAt - now;
                return remainingMs > 0 && remainingMs < 5 * 60 * 1000; // 5分钟内
            }).length;
            
            if (availableCountEl) availableCountEl.textContent = list.length;
            if (expiringCountEl) expiringCountEl.textContent = expiringCount;
            
            if (!list.length) {
                el.undoList.innerHTML = '<div class="undo-empty">暂无可撤销操作</div>';
                return;
            }
            
            el.undoList.innerHTML = list.map((item) => {
                // 提取操作信息
                const opData = item.operation_data || {};
                const commandText = opData.command || opData.voice_command || '未知指令';
                const operationType = item.operation_type || '操作';
                const executedAt = item.executed_at ? new Date(item.executed_at).toLocaleString('zh-CN', {
                    month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'
                }) : '未知时间';
                
                // 计算剩余时间
                let remainingText = '';
                if (item.expires_at) {
                    const expiresAt = new Date(item.expires_at);
                    const now = new Date();
                    const remainingMs = expiresAt - now;
                    if (remainingMs > 0) {
                        const remainingMins = Math.floor(remainingMs / 60000);
                        const remainingSecs = Math.floor((remainingMs % 60000) / 1000);
                        remainingText = remainingMins > 0 ? `${remainingMins}分${remainingSecs}秒` : `${remainingSecs}秒`;
                    }
                }
                
                // 获取操作结果信息
                const resultStatus = item.operation_result?.status || item.operation_result?.result_status || '未知';
                const statusClass = resultStatus === 'success' ? 'status-success' : 'status-failed';
                const statusText = resultStatus === 'success' ? '成功' : (resultStatus === 'failed' ? '失败' : resultStatus);
                
                return `<div class="undo-item">
                    <div class="undo-item-header">
                        <span class="undo-type">${operationType}</span>
                        <span class="undo-time">${executedAt}</span>
                    </div>
                    <div class="undo-command" title="${commandText}">${commandText}</div>
                    <div class="undo-item-footer">
                        <span class="undo-status ${statusClass}">${statusText}</span>
                        <span class="undo-remaining">剩余: ${remainingText || '已过期'}</span>
                        <button class="undo-action-btn" data-opid="${item.id}">撤销</button>
                    </div>
                </div>`;
            }).join("");
            
            el.undoList.querySelectorAll(".undo-action-btn").forEach((btn) => {
                btn.addEventListener("click", async () => {
                    const operationId = Number(btn.getAttribute("data-opid"));
                    try {
                        const ret = await api("/api/undo/rollback", {
                            method: "POST",
                            body: JSON.stringify({ operation_id: operationId })
                        });
                        notify(ret.message || "撤销成功");
                        await refreshUndo();
                        await refreshAlerts();
                    } catch (e) {
                        notify(`撤销失败: ${e.message}`);
                    }
                });
            });
        } catch (err) {
            el.undoList.innerHTML = `<div class="undo-error">加载失败: ${err.message}</div>`;
        }
    }

    function renderDashboardCharts(charts) {
        if (!window.echarts || !el.chartCategory || !el.chartLocation || !el.chartAge || !el.chartStatus) return;
        const categoryChart = window.echarts.init(el.chartCategory);
        const locationChart = window.echarts.init(el.chartLocation);
        const ageChart = window.echarts.init(el.chartAge);
        const statusChart = window.echarts.init(el.chartStatus);

        const categoryNames = (charts.category || []).map((x) => x.category);
        const categoryValues = (charts.category || []).map((x) => x.quantity);
        categoryChart.setOption({
            title: { text: "品类库存 Top5", left: "center", textStyle: { fontSize: 13 } },
            grid: { top: 38, left: 40, right: 18, bottom: 30 },
            tooltip: {},
            xAxis: { type: "category", data: categoryNames, axisLabel: { rotate: 20 } },
            yAxis: { type: "value" },
            series: [{ type: "bar", data: categoryValues, itemStyle: { color: "#4c6ef5" } }]
        });

        locationChart.setOption({
            title: { text: "货位分布", left: "center", textStyle: { fontSize: 13 } },
            tooltip: { trigger: "item" },
            legend: { bottom: 4 },
            series: [{
                type: "pie",
                radius: "62%",
                data: (charts.location || []).map((x) => ({ name: x.location, value: x.count }))
            }]
        });

        ageChart.setOption({
            title: { text: "库存库龄分布", left: "center", textStyle: { fontSize: 13 } },
            tooltip: { trigger: "item" },
            legend: { bottom: 4 },
            series: [{
                type: "pie",
                radius: ["36%", "66%"],
                data: (charts.age || []).map((x) => ({ name: x.range, value: x.count }))
            }]
        });

        statusChart.setOption({
            title: { text: "库存健康状态", left: "center", textStyle: { fontSize: 13 } },
            tooltip: { trigger: "axis" },
            grid: { top: 38, left: 36, right: 16, bottom: 24 },
            xAxis: { type: "category", data: (charts.status || []).map((x) => x.status) },
            yAxis: { type: "value" },
            series: [{
                type: "line",
                smooth: true,
                data: (charts.status || []).map((x) => x.count),
                areaStyle: {},
                lineStyle: { color: "#2f9e44" },
                itemStyle: { color: "#2f9e44" }
            }]
        });
    }

    function renderAgeAlertTable(ageAlerts) {
        const list = ageAlerts || [];
        if (!el.ageAlertTableBody) return;
        if (!list.length) {
            el.ageAlertTableBody.innerHTML = '<tr><td colspan="7">当前筛选下无库龄预警数据</td></tr>';
            return;
        }
        el.ageAlertTableBody.innerHTML = list.map((item) => `
            <tr>
                <td>${item.name || "-"}</td>
                <td>${item.spec_name || "-"}</td>
                <td>${item.sku || "-"}</td>
                <td>${item.location || "-"}</td>
                <td>${item.quantity ?? "-"}</td>
                <td>${item.age_days ?? "-"}</td>
                <td>${item.batch_number || "-"}</td>
            </tr>
        `).join("");
    }

    function showHelpModal() {
        if (el.helpModal) {
            el.helpModal.classList.add("show");
        } else {
            alert('语音指令帮助：\n\n1. 入库：可乐入库 20 箱到 A01\n2. 出库：可乐出库 10 箱\n3. 查询：查询可乐库存\n4. 盘点：盘点 A01 货位\n5. 移库：将可乐从 A01 移到 B02');
        }
    }

    function hideHelpModal() {
        if (el.helpModal) {
            el.helpModal.classList.remove("show");
        }
    }

    function runGuide() {
        // 简化新手引导，直接显示提示
        alert('新手引导：\n\n1. 在输入框输入或粘贴仓储指令\n2. 点击"开始语音"可直接说指令\n3. 点击"执行指令"触发处理流程\n4. 右侧面板显示上下文状态和预警信息\n5. 顶部按钮可快速访问各功能页面');
    }
    
    function runGuideOld() {
        const steps = [
            { target: el.commandInput, text: "第一步：在这里输入或粘贴你的仓储指令。" },
            { target: el.startVoiceBtn, text: "第二步：点击开始语音可直接说指令。" },
            { target: el.sendCommandBtn, text: "第三步：点击执行指令触发 NLU + 执行流程。" },
            { target: el.batchInput, text: "第四步：这里可一次粘贴多条指令并批量执行。" },
            { target: document.querySelector('.panel-shortcuts'), text: "第五步：使用快捷功能入口可查看数据看板、库龄预警等。" }
        ];
        let idx = 0;

        function clearHighlight() {
            steps.forEach((s) => s.target && s.target.classList.remove("guide-highlight"));
        }

        function showStep() {
            clearHighlight();
            if (idx >= steps.length) {
                el.guideTooltip.classList.remove("show");
                notify("新手引导完成");
                return;
            }
            const cur = steps[idx];
            if (!cur.target) {
                idx += 1;
                showStep();
                return;
            }
            const rect = cur.target.getBoundingClientRect();
            cur.target.classList.add("guide-highlight");
            el.guideTooltip.innerHTML = `${cur.text}<br><small>点击提示进入下一步</small>`;
            el.guideTooltip.style.top = `${Math.max(10, rect.top - 70)}px`;
            el.guideTooltip.style.left = `${Math.max(10, rect.left)}px`;
            el.guideTooltip.classList.add("show");
        }

        el.guideTooltip.onclick = function () {
            idx += 1;
            showStep();
        };
        showStep();
    }

    // 语音识别重试配置
    let asrRetryCount = 0;
    const ASR_MAX_RETRY = 3;
    const ASR_RETRY_DELAY = 1000; // 1秒
    
    // 录音回放确认相关变量
    let mediaRecorder = null;
    let audioChunks = [];
    let audioBlob = null;
    let audioUrl = null;
    let recordingTimer = null;
    let recordingStartTime = 0;
    const MAX_RECORDING_TIME = 15000; // 最大录音时间15秒
    let pendingRecognizeText = ''; // 待确认的识别文本
    let isWaitingConfirmation = false; // 是否在等待用户确认
    let isUserStopped = false; // 是否用户主动停止（用于区分错误导致的停止）
    let isConfirmShowing = false; // 防止确认窗口重复显示
    
    // 语音按钮状态管理
    const VoiceState = {
        IDLE: 'idle',
        RECORDING: 'recording',
        PROCESSING: 'processing',
        RECOGNIZED: 'recognized',
        ERROR: 'error'
    };
    let currentVoiceState = VoiceState.IDLE;
    
    // 更新语音按钮状态
    function updateVoiceButtonState(voiceState) {
        currentVoiceState = voiceState;
        const startBtn = el.startVoiceBtn;
        const stopBtn = el.stopVoiceBtn;
        
        if (!startBtn || !stopBtn) return;
        
        // 清除所有状态类
        startBtn.classList.remove('recording', 'processing', 'recognized', 'error');
        stopBtn.classList.remove('recording', 'processing', 'recognized', 'error');
        
        // 更新按钮文字和样式
        const startBtnText = startBtn.querySelector('.btn-text');
        const stopBtnText = stopBtn.querySelector('.btn-text');
        
        switch (voiceState) {
            case VoiceState.IDLE:
                if (startBtnText) startBtnText.textContent = '开始语音';
                if (stopBtnText) stopBtnText.textContent = '停止语音';
                startBtn.disabled = false;
                stopBtn.disabled = true;
                break;
            case VoiceState.RECORDING:
                startBtn.classList.add('recording');
                stopBtn.classList.add('recording');
                if (startBtnText) startBtnText.textContent = '录音中...';
                if (stopBtnText) stopBtnText.textContent = '点击停止';
                startBtn.disabled = true;
                stopBtn.disabled = false;
                break;
            case VoiceState.PROCESSING:
                startBtn.classList.add('processing');
                stopBtn.classList.add('processing');
                if (startBtnText) startBtnText.textContent = '识别中...';
                if (stopBtnText) stopBtnText.textContent = '处理中';
                startBtn.disabled = true;
                stopBtn.disabled = true;
                break;
            case VoiceState.RECOGNIZED:
                startBtn.classList.add('recognized');
                stopBtn.classList.add('recognized');
                if (startBtnText) startBtnText.textContent = '已识别';
                if (stopBtnText) stopBtnText.textContent = '停止语音';
                startBtn.disabled = false;
                stopBtn.disabled = true;
                break;
            case VoiceState.ERROR:
                startBtn.classList.add('error');
                if (startBtnText) startBtnText.textContent = '重新录音';
                if (stopBtnText) stopBtnText.textContent = '停止语音';
                startBtn.disabled = false;
                stopBtn.disabled = true;
                break;
        }
    }

    function initVoice() {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            el.asrStatus.textContent = "浏览器不支持 Web Speech API";
            el.asrStatus.classList.add('badge-warning');
            if (el.startVoiceBtn) el.startVoiceBtn.disabled = true;
            if (el.stopVoiceBtn) el.stopVoiceBtn.disabled = true;
            return;
        }
        const rec = new SpeechRecognition();
        rec.lang = "zh-CN";
        rec.continuous = false; // 改为单次识别模式，便于回放确认
        rec.interimResults = true;
        rec.maxAlternatives = 1;

        rec.onstart = function () {
            state.listening = true;
            asrRetryCount = 0;
            isUserStopped = false; // 重置用户停止标志
            isConfirmShowing = false; // 重置确认窗口显示标志
            
            // 更新按钮状态为录音中
            updateVoiceButtonState(VoiceState.RECORDING);
            
            // 更新ASR状态
            el.asrStatus.textContent = "🎤 录音中...";
            el.asrStatus.classList.remove('badge-info', 'badge-success', 'badge-danger');
            el.asrStatus.classList.add('badge-warning');
            
            // 开始录音前停止TTS播报，避免干扰
            if (state.ttsSpeaking) {
                stopSpeaking();
            }
            
            // 开始录音
            startAudioRecording();
            
            // 隐藏确认区域
            hideAudioConfirmInline();
        };
        rec.onend = async function () {
            state.listening = false;
            
            // 如果是用户主动停止，让停止按钮的处理逻辑来显示确认窗口
            if (isUserStopped) {
                await stopAudioRecording();
                return;
            }
            
            // 如果有待确认的文本，显示确认区域
            if (pendingRecognizeText && isWaitingConfirmation) {
                // 等待录音停止完成，确保音频URL已创建
                await stopAudioRecording();
                updateVoiceButtonState(VoiceState.RECOGNIZED);
                showAudioConfirmInline();
            } else {
                // 如果没有识别结果，恢复空闲状态
                if (!isWaitingConfirmation) {
                    await stopAudioRecording();
                    updateVoiceButtonState(VoiceState.IDLE);
                    el.asrStatus.textContent = "ASR 待机";
                    el.asrStatus.classList.remove('badge-success', 'badge-danger', 'badge-warning');
                    el.asrStatus.classList.add('badge-info');
                }
            }
        };
        rec.onresult = function (event) {
            let finalText = "";
            let interimText = "";
            
            for (let i = event.resultIndex; i < event.results.length; i += 1) {
                const transcript = event.results[i][0].transcript;
                const isFinal = event.results[i].isFinal;
                
                if (isFinal) {
                    finalText += transcript;
                } else {
                    interimText += transcript;
                }
            }
            
            // 显示实时识别结果
            if (interimText) {
                el.commandInput.value = interimText;
                el.asrStatus.textContent = "🎤 听到: " + interimText.substring(0, 10) + (interimText.length > 10 ? '...' : '');
                
                // 更新为处理中状态
                updateVoiceButtonState(VoiceState.PROCESSING);
            }
            
            // 最终结果 - 存储待确认
            if (finalText) {
                pendingRecognizeText = finalText.trim();
                isWaitingConfirmation = true;
                el.asrStatus.textContent = "✅ 已识别，请确认";
                el.asrStatus.classList.remove('badge-info', 'badge-warning');
                el.asrStatus.classList.add('badge-success');
            }
        };
        rec.onerror = function (event) {
            // 如果是用户主动停止导致的错误，不处理错误，直接返回
            if (isUserStopped) {
                return;
            }
            
            let errorMsg = "ASR 异常";
            let shouldRetry = false;
            
            switch(event.error) {
                case 'not-allowed':
                    errorMsg = "麦克风权限被拒绝，请在浏览器设置中允许麦克风访问";
                    break;
                case 'no-speech':
                    errorMsg = "未检测到语音，请对着麦克风说话";
                    // no-speech 错误不应该重试，提示用户重新开始
                    shouldRetry = false;
                    break;
                case 'network':
                    errorMsg = "网络连接失败，正在重试...";
                    shouldRetry = true;
                    break;
                case 'audio-capture':
                    errorMsg = "无法访问麦克风，请检查麦克风是否被其他程序占用";
                    break;
                case 'aborted':
                    errorMsg = "语音识别被中断";
                    // 用户中断，不需要重试
                    shouldRetry = false;
                    break;
                case 'service-not-allowed':
                    errorMsg = "语音识别服务不可用，请检查网络连接";
                    shouldRetry = true;
                    break;
                case 'language-not-supported':
                    errorMsg = "不支持当前语言设置";
                    break;
                default:
                    errorMsg = "ASR 错误: " + event.error;
            }
            
            // 停止录音
            stopAudioRecording();
            
            // 更新状态为错误
            updateVoiceButtonState(VoiceState.ERROR);
            
            el.asrStatus.textContent = errorMsg;
            el.asrStatus.classList.remove('badge-success', 'badge-info');
            el.asrStatus.classList.add('badge-danger');
            
            // 网络错误时尝试重试
            if (shouldRetry && asrRetryCount < ASR_MAX_RETRY) {
                asrRetryCount++;
                console.log(`[语音识别] 网络错误，第 ${asrRetryCount} 次重试...`);
                el.asrStatus.textContent = `网络错误，重试中(${asrRetryCount}/${ASR_MAX_RETRY})...`;
                el.asrStatus.classList.remove('badge-danger');
                el.asrStatus.classList.add('badge-warning');
                
                // 延迟后重新启动
                setTimeout(() => {
                    if (state.recognition && !state.listening) {
                        try {
                            state.recognition.start();
                        } catch (e) {
                            console.error('[语音识别] 重试启动失败:', e);
                            notify("语音识别重试失败，请手动点击开始");
                        }
                    }
                }, ASR_RETRY_DELAY);
            } else if (shouldRetry) {
                // 重试次数用尽
                notify("网络连接不稳定，语音识别暂时不可用。请检查网络后重试");
                // 提供手动重试按钮
                el.asrStatus.textContent = "网络错误 点击重试";
                el.asrStatus.style.cursor = "pointer";
                el.asrStatus.onclick = function() {
                    asrRetryCount = 0;
                    el.asrStatus.style.cursor = "default";
                    el.asrStatus.onclick = null;
                    if (state.recognition) {
                        try {
                            state.recognition.start();
                        } catch (e) {
                            notify("启动失败: " + e.message);
                        }
                    }
                };
            } else {
                notify(errorMsg);
            }
        };

        state.recognition = rec;
        
        // 初始化渲染附件列表
        renderFiles();
    }
    
    // ===================== 录音回放确认功能 =====================
    
    // 开始音频录制
    async function startAudioRecording() {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            mediaRecorder = new MediaRecorder(stream);
            audioChunks = [];
            
            mediaRecorder.ondataavailable = (event) => {
                if (event.data.size > 0) {
                    audioChunks.push(event.data);
                }
            };
            
            mediaRecorder.onstop = () => {
                audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
                audioUrl = URL.createObjectURL(audioBlob);
            };
            
            mediaRecorder.start();
            recordingStartTime = Date.now();
            
            // 设置最大录音时间
            recordingTimer = setTimeout(() => {
                if (state.listening) {
                    console.log('[录音] 达到最大录音时间，自动停止');
                    isUserStopped = true; // 标记为用户主动停止（超时自动停止）
                    if (state.recognition) {
                        state.recognition.stop();
                    }
                }
            }, MAX_RECORDING_TIME);
            
            console.log('[录音] 开始录制');
        } catch (err) {
            console.error('[录音] 无法启动录音:', err);
            notify('无法访问麦克风: ' + err.message);
        }
    }
    
    // 停止音频录制
    function stopAudioRecording() {
        return new Promise((resolve) => {
            if (recordingTimer) {
                clearTimeout(recordingTimer);
                recordingTimer = null;
            }
            
            if (mediaRecorder && mediaRecorder.state !== 'inactive') {
                // 设置 onstop 回调以在停止完成后解析 Promise
                const originalOnStop = mediaRecorder.onstop;
                mediaRecorder.onstop = (event) => {
                    // 先执行原始的 onstop 处理
                    if (originalOnStop) originalOnStop(event);
                    
                    // 然后解析 Promise
                    console.log('[录音] 录制已停止，音频URL已创建');
                    resolve(audioUrl);
                };
                
                mediaRecorder.stop();
                // 停止所有音轨
                mediaRecorder.stream.getTracks().forEach(track => track.stop());
                console.log('[录音] 正在停止录制...');
            } else {
                // 如果没有正在录制，立即解析
                resolve(audioUrl);
            }
        });
    }
    
    // 使用后端百度ASR识别音频
    async function recognizeWithBaiduASR() {
        if (!audioBlob) {
            console.error('[百度ASR] 没有音频数据');
            return null;
        }
        
        try {
            console.log('[百度ASR] 开始调用后端ASR接口...');
            el.asrStatus.textContent = "🔄 正在识别...";
            el.asrStatus.classList.remove('badge-info', 'badge-success', 'badge-danger');
            el.asrStatus.classList.add('badge-warning');
            
            const formData = new FormData();
            formData.append('audio', audioBlob, 'recording.webm');
            
            const response = await fetch('/api/asr', {
                method: 'POST',
                body: formData
            });
            
            const result = await response.json();
            console.log('[百度ASR] 识别结果:', result);
            
            if (result.success && result.text) {
                return result.text;
            } else {
                console.error('[百度ASR] 识别失败:', result.error || '未知错误');
                return null;
            }
        } catch (error) {
            console.error('[百度ASR] 调用失败:', error);
            return null;
        }
    }
    
    // 显示录音确认行内区域
    function showAudioConfirmInline() {
        // 防止重复显示
        if (isConfirmShowing) {
            console.log('[录音确认] 确认区域已在显示中，跳过');
            return;
        }
        
        const confirmInline = document.getElementById('audioConfirmInline');
        const audioPlayback = document.getElementById('audioPlayback');
        const textDisplay = document.getElementById('recognizedTextDisplay');
        
        console.log('[录音确认] 尝试显示确认区域:', {
            confirmInline: !!confirmInline,
            audioPlayback: !!audioPlayback,
            textDisplay: !!textDisplay,
            audioUrl: !!audioUrl,
            pendingRecognizeText: pendingRecognizeText
        });
        
        if (!confirmInline) {
            console.error('[录音确认] 确认区域元素未找到');
            // 降级处理：直接填入指令框
            if (pendingRecognizeText) {
                el.commandInput.value = pendingRecognizeText;
                notify('已填入识别结果');
            }
            resetAudioState();
            return;
        }
        
        // 设置音频源
        if (audioUrl && audioPlayback) {
            audioPlayback.src = audioUrl;
            console.log('[录音确认] 音频源已设置');
        } else {
            console.warn('[录音确认] 音频URL不可用:', { audioUrl: !!audioUrl, audioPlayback: !!audioPlayback });
        }
        
        // 显示识别文本
        if (textDisplay) {
            textDisplay.textContent = pendingRecognizeText || '(未识别到内容)';
        }
        
        // 显示确认区域
        confirmInline.style.display = 'block';
        isConfirmShowing = true;
        
        console.log('[录音确认] 显示行内确认区域成功');
    }
    
    // 隐藏录音确认行内区域
    function hideAudioConfirmInline() {
        const confirmInline = document.getElementById('audioConfirmInline');
        if (confirmInline) {
            confirmInline.style.display = 'none';
        }
        
        // 重置显示标志
        isConfirmShowing = false;
        
        // 暂停音频播放
        const audioPlayback = document.getElementById('audioPlayback');
        if (audioPlayback) {
            audioPlayback.pause();
            audioPlayback.currentTime = 0;
        }
        
        // 清理音频URL
        if (audioUrl) {
            URL.revokeObjectURL(audioUrl);
            audioUrl = null;
        }
        audioBlob = null;
        audioChunks = [];
    }
    
    // 重置音频状态
    function resetAudioState() {
        pendingRecognizeText = '';
        isWaitingConfirmation = false;
        hideAudioConfirmInline();
    }
    
    // 确认识别结果
    function confirmRecognizedText() {
        if (pendingRecognizeText) {
            el.commandInput.value = pendingRecognizeText;
            notify('已确认识别结果');
        }
        resetAudioState();
        updateVoiceButtonState(VoiceState.IDLE);
        el.asrStatus.textContent = "ASR 待机";
        el.asrStatus.classList.remove('badge-success', 'badge-danger', 'badge-warning');
        el.asrStatus.classList.add('badge-info');
    }
    
    // 取消录音确认
    function cancelAudioRecording() {
        console.log('[取消录音] 用户取消录音确认');
        resetAudioState();
        isUserStopped = false;
        state.listening = false;
        pendingRecognizeText = '';
        isWaitingConfirmation = false;
        
        // 清理输入框
        el.commandInput.value = '';
        
        updateVoiceButtonState(VoiceState.IDLE);
        el.asrStatus.textContent = "ASR 待机";
        el.asrStatus.classList.remove('badge-success', 'badge-danger', 'badge-warning');
        el.asrStatus.classList.add('badge-info');
        notify('已取消录音');
    }
    
    // 重新录音
    async function retryAudioRecording() {
        console.log('[重新录音] 开始重新录音流程');
        
        // 先确保完全停止当前的语音识别和录音
        if (state.recognition) {
            try {
                state.recognition.stop();
                console.log('[重新录音] 已停止旧语音识别实例');
            } catch (e) {
                // 忽略停止错误
                console.log('[重新录音] 停止旧实例时出错(可忽略):', e.message);
            }
        }
        
        // 等待录音完全停止
        await stopAudioRecording();
        
        // 重置所有状态
        resetAudioState();
        isUserStopped = false;
        isConfirmShowing = false;
        state.listening = false;
        pendingRecognizeText = '';
        isWaitingConfirmation = false;
        
        // 清理输入框
        el.commandInput.value = '';
        
        // 清理旧的语音识别实例引用
        state.recognition = null;
        
        updateVoiceButtonState(VoiceState.IDLE);
        el.asrStatus.textContent = "🎤 请重新说话...";
        el.asrStatus.classList.remove('badge-info', 'badge-success', 'badge-danger');
        el.asrStatus.classList.add('badge-warning');
        
        // 延迟后重新初始化并启动录音
        setTimeout(() => {
            console.log('[重新录音] 重新初始化语音识别...');
            // 重新初始化语音识别（创建新实例）
            initVoice();
            
            // 再延迟一点确保初始化完成
            setTimeout(() => {
                if (state.recognition) {
                    try {
                        state.recognition.start();
                        console.log('[重新录音] 语音识别启动成功');
                    } catch (e) {
                        console.error('[重新录音] 启动失败:', e);
                        notify('重新录音失败: ' + e.message + '，请刷新页面重试');
                    }
                } else {
                    notify('语音识别初始化失败，请刷新页面重试');
                }
            }, 300);
        }, 500);
    }

    // ===================== 对话轮次管理 =====================
    
    // 生成唯一ID
    function generateId() {
        return 'session_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
    }
    
    // 格式化时间
    function formatTime(date) {
        const d = new Date(date);
        const now = new Date();
        const isToday = d.toDateString() === now.toDateString();
        if (isToday) {
            return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
        }
        return d.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' });
    }
    
    // 渲染对话轮次列表
    function renderSessionList() {
        if (!el.sessionList) return;
        
        if (state.sessions.length === 0) {
            el.sessionList.innerHTML = '<div class="session-empty">暂无对话记录</div>';
            return;
        }
        
        const html = state.sessions.map(session => `
            <div class="session-item ${session.id === state.currentSessionId ? 'active' : ''}" data-id="${session.id}">
                <div class="session-name" title="${session.name}">${session.name}</div>
                <div class="session-time">${formatTime(session.updatedAt)}</div>
                <div class="session-actions">
                    <button class="session-action-btn" onclick="event.stopPropagation(); renameSession('${session.id}')">重命名</button>
                    <button class="session-action-btn" onclick="event.stopPropagation(); deleteSession('${session.id}')">删除</button>
                </div>
            </div>
        `).join('');
        
        el.sessionList.innerHTML = html;
        
        // 绑定点击事件
        el.sessionList.querySelectorAll('.session-item').forEach(item => {
            item.addEventListener('click', () => {
                const sessionId = item.dataset.id;
                switchSession(sessionId);
            });
        });
    }
    
    // 创建新对话轮次
    async function createSession(name = null) {
        const sessionId = generateId();
        const sessionName = name || '新对话';
        
        try {
            // 在数据库中创建会话
            const data = await api('/api/dialogue/sessions', {
                method: 'POST',
                body: JSON.stringify({
                    session_id: sessionId,
                    title: sessionName,
                    warehouse_id: state.warehouseId,
                    username: state.user.username
                })
            });
            
            if (data.success) {
                const session = {
                    id: sessionId,
                    name: sessionName,
                    createdAt: new Date().toISOString(),
                    updatedAt: new Date().toISOString(),
                    messageCount: 0
                };
                state.sessions.unshift(session);
                state.sessionMessages[sessionId] = [];
                state.currentSessionId = sessionId;
                renderSessionList();
                clearChatStream();
                return session;
            } else {
                console.error('创建会话失败:', data.message);
                return null;
            }
        } catch (e) {
            console.error('创建会话失败:', e);
            // 后备：仅在本地创建
            const session = {
                id: sessionId,
                name: sessionName,
                createdAt: new Date().toISOString(),
                updatedAt: new Date().toISOString()
            };
            state.sessions.unshift(session);
            state.sessionMessages[sessionId] = [];
            state.currentSessionId = sessionId;
            renderSessionList();
            clearChatStream();
            return session;
        }
    }
    
    // 切换到指定对话
    async function switchSession(sessionId) {
        if (!state.sessions.find(s => s.id === sessionId)) return;
        state.currentSessionId = sessionId;
        renderSessionList();
        await loadSessionMessages(sessionId);
    }
    
    // 加载对话消息（从数据库）
    async function loadSessionMessages(sessionId) {
        try {
            const data = await api(`/api/dialogue/history?session_id=${sessionId}`, { method: 'GET' });
            
            if (data.success && data.history) {
                clearChatStream();
                // 更新本地缓存
                state.sessionMessages[sessionId] = data.history.map(msg => ({
                    role: msg.role,
                    content: msg.content
                }));
                // 渲染消息
                data.history.forEach(msg => {
                    if (msg.status === 'active') {
                        const type = (msg.role === 'user') ? 'user' : 'system';
                        appendMessage(type, msg.content, false);
                    }
                });
            }
        } catch (e) {
            console.error('加载会话消息失败:', e);
            // 尝试从本地缓存加载
            loadSessionMessagesFromLocal(sessionId);
        }
    }
    
    // 从本地缓存加载消息（后备）
    function loadSessionMessagesFromLocal(sessionId) {
        const messages = state.sessionMessages[sessionId] || [];
        clearChatStream();
        messages.forEach(msg => {
            const type = (msg.role === 'user') ? 'user' : 'system';
            appendMessage(type, msg.content, false);
        });
    }
    
    // 清空聊天流
    function clearChatStream() {
        if (el.chatStream) {
            el.chatStream.innerHTML = '';
        }
        // 清空消息元数据
        messageMeta.clear();
        messageIdCounter = 0;
    }
    
    // 重命名对话
    window.renameSession = async function(sessionId) {
        const session = state.sessions.find(s => s.id === sessionId);
        if (!session) return;
        
        const newName = prompt('请输入新的对话名称:', session.name);
        if (newName && newName.trim()) {
            try {
                // 更新数据库
                const data = await api(`/api/dialogue/sessions/${sessionId}`, {
                    method: 'PUT',
                    body: JSON.stringify({ title: newName.trim() })
                });
                
                if (data.success) {
                    session.name = newName.trim();
                    session.updatedAt = new Date().toISOString();
                    renderSessionList();
                    notify('对话已重命名');
                } else {
                    notify('重命名失败: ' + data.message);
                }
            } catch (e) {
                console.error('重命名失败:', e);
                // 后备：本地更新
                session.name = newName.trim();
                session.updatedAt = new Date().toISOString();
                renderSessionList();
                notify('对话已重命名（仅本地）');
            }
        }
    };
    
    // 删除对话
    window.deleteSession = async function(sessionId) {
        if (!confirm('确定要删除这个对话吗？')) return;
        
        const index = state.sessions.findIndex(s => s.id === sessionId);
        if (index === -1) return;
        
        try {
            // 从数据库删除
            const data = await api(`/api/dialogue/sessions/${sessionId}`, {
                method: 'DELETE'
            });
            
            if (data.success) {
                state.sessions.splice(index, 1);
                delete state.sessionMessages[sessionId];
                
                // 如果删除的是当前对话，切换到其他对话或清空
                if (state.currentSessionId === sessionId) {
                    if (state.sessions.length > 0) {
                        state.currentSessionId = state.sessions[0].id;
                        await loadSessionMessages(state.currentSessionId);
                    } else {
                        state.currentSessionId = null;
                        clearChatStream();
                    }
                }
                
                renderSessionList();
                notify('对话已删除');
            } else {
                notify('删除失败: ' + data.message);
            }
        } catch (e) {
            console.error('删除对话失败:', e);
            // 后备：本地删除
            state.sessions.splice(index, 1);
            delete state.sessionMessages[sessionId];
            
            if (state.currentSessionId === sessionId) {
                if (state.sessions.length > 0) {
                    state.currentSessionId = state.sessions[0].id;
                    loadSessionMessagesFromLocal(state.currentSessionId);
                } else {
                    state.currentSessionId = null;
                    clearChatStream();
                }
            }
            
            renderSessionList();
            notify('对话已删除（仅本地）');
        }
    };
    
    // 新建空对话
    function newEmptySession() {
        createSession('新对话'); // 异步创建
        notify('已创建新对话');
    }
    
    // 保存对话到localStorage
    function saveSessions() {
        try {
            const data = {
                sessions: state.sessions,
                sessionMessages: state.sessionMessages,
                currentSessionId: state.currentSessionId
            };
            localStorage.setItem('chat_sessions_' + state.user.username, JSON.stringify(data));
        } catch (e) {
            console.error('保存对话失败:', e);
        }
    }
    
    // 从数据库加载对话轮次列表
    async function loadSessions() {
        try {
            // 先尝试从数据库加载
            const data = await api(`/api/dialogue/sessions?username=${encodeURIComponent(state.user.username)}`, { method: 'GET' });
            
            if (data.success && data.sessions) {
                // 转换数据库格式为前端格式
                state.sessions = data.sessions.map(s => ({
                    id: s.session_id,
                    name: s.title || '新对话',
                    createdAt: s.created_at,
                    updatedAt: s.updated_at || s.last_message_at,
                    messageCount: s.message_count,
                    lastMessage: s.last_message
                }));
                
                // 如果有会话，默认选中第一个
                if (state.sessions.length > 0 && !state.currentSessionId) {
                    state.currentSessionId = state.sessions[0].id;
                    await loadSessionMessages(state.currentSessionId);
                }
            } else {
                // 如果数据库没有数据，尝试从localStorage迁移
                await migrateFromLocalStorage();
            }
        } catch (e) {
            console.error('加载对话失败:', e);
            // 尝试从localStorage加载作为后备
            loadSessionsFromLocalStorage();
        }
        renderSessionList();
    }
    
    // 从localStorage加载（后备方案）
    function loadSessionsFromLocalStorage() {
        try {
            const data = localStorage.getItem('chat_sessions_' + state.user.username);
            if (data) {
                const parsed = JSON.parse(data);
                state.sessions = parsed.sessions || [];
                state.sessionMessages = parsed.sessionMessages || {};
                state.currentSessionId = parsed.currentSessionId;
                
                if (state.currentSessionId && state.sessionMessages[state.currentSessionId]) {
                    loadSessionMessagesFromLocal(state.currentSessionId);
                }
            }
        } catch (e) {
            console.error('从localStorage加载对话失败:', e);
        }
    }
    
    // 从localStorage迁移数据到数据库
    async function migrateFromLocalStorage() {
        try {
            const localData = localStorage.getItem('chat_sessions_' + state.user.username);
            if (!localData) return;
            
            const parsed = JSON.parse(localData);
            const sessions = parsed.sessions || [];
            const sessionMessages = parsed.sessionMessages || {};
            
            console.log('[对话迁移] 开始迁移', sessions.length, '个会话');
            
            for (const session of sessions) {
                // 创建会话
                try {
                    await api('/api/dialogue/sessions', {
                        method: 'POST',
                        body: JSON.stringify({
                            session_id: session.id,
                            title: session.name,
                            warehouse_id: state.warehouseId
                        })
                    });
                    
                    // 保存该会话的所有消息
                    const messages = sessionMessages[session.id] || [];
                    for (const msg of messages) {
                        await api('/api/dialogue/message', {
                            method: 'POST',
                            body: JSON.stringify({
                                session_id: session.id,
                                role: msg.role,
                                content: msg.content,
                                username: state.user.username,
                                user_id: state.user.id
                            })
                        });
                    }
                } catch (e) {
                    console.error('[对话迁移] 会话迁移失败:', session.id, e);
                }
            }
            
            // 迁移完成后清除localStorage
            localStorage.removeItem('chat_sessions_' + state.user.username);
            console.log('[对话迁移] 迁移完成');
            
            // 重新加载
            await loadSessions();
        } catch (e) {
            console.error('[对话迁移] 迁移失败:', e);
        }
    }
    
    // 更新当前对话名称（使用最后一条指令）
    async function updateSessionName(command) {
        if (!state.currentSessionId) return;
        const session = state.sessions.find(s => s.id === state.currentSessionId);
        if (session) {
            // 如果是默认名称或新对话，更新为指令内容
            if (session.name === '新对话' || session.name.startsWith('对话')) {
                const newName = command.substring(0, 20) + (command.length > 20 ? '...' : '');
                session.name = newName;
                
                try {
                    await api(`/api/dialogue/sessions/${state.currentSessionId}`, {
                        method: 'PUT',
                        body: JSON.stringify({ title: newName })
                    });
                } catch (e) {
                    console.error('更新会话名称失败:', e);
                }
            }
            session.updatedAt = new Date().toISOString();
            renderSessionList();
        }
    }
    
    // 添加消息到当前对话（保存到数据库）
    async function addMessageToSession(role, content) {
        if (!state.currentSessionId) {
            // 如果没有当前对话，创建一个新对话
            await createSession(content.substring(0, 20) + (content.length > 20 ? '...' : ''));
        }
        
        if (!state.currentSessionId) return; // 创建失败
        
        // 本地缓存
        if (!state.sessionMessages[state.currentSessionId]) {
            state.sessionMessages[state.currentSessionId] = [];
        }
        state.sessionMessages[state.currentSessionId].push({
            role: role,
            content: content,
            timestamp: new Date().toISOString()
        });
        
        // 保存到数据库
        try {
            await api('/api/dialogue/message', {
                method: 'POST',
                body: JSON.stringify({
                    session_id: state.currentSessionId,
                    role: role,
                    content: content,
                    username: state.user.username,
                    user_id: state.user.id
                })
            });
        } catch (e) {
            console.error('保存消息到数据库失败:', e);
        }
    }

    async function loadWarehouses() {
        try {
            console.log('[DEBUG] 开始加载仓库列表...');
            const res = await api("/api/warehouses", { method: "GET" });
            console.log('[DEBUG] 仓库API返回:', res);
            const list = (res.warehouses || []).filter((w) => w && (w.id || w.id === 0));
            console.log('[DEBUG] 过滤后的仓库列表:', list);
            
            if (!list.length) {
                el.warehouseSelect.innerHTML = '<option value="">默认仓库</option>';
                if (el.dashboardWarehouseSelect) {
                    el.dashboardWarehouseSelect.innerHTML = '<option value="">默认仓库</option>';
                }
                // 没有仓库时显示默认文本
                if (el.currentWarehouseName) {
                    el.currentWarehouseName.textContent = '默认仓库';
                }
                return;
            }
            const optionsHtml = list.map((w) => (
                `<option value="${w.id}">${w.name || ("仓库#" + w.id)}</option>`
            )).join("");
            
            el.warehouseSelect.innerHTML = optionsHtml;
            if (el.dashboardWarehouseSelect) {
                el.dashboardWarehouseSelect.innerHTML = optionsHtml;
            }
            
            // 恢复上次选择的仓库
            const savedWarehouseId = localStorage.getItem('lastWarehouseId');
            const defaultId = savedWarehouseId && list.find(w => String(w.id) === savedWarehouseId) 
                ? Number(savedWarehouseId) 
                : Number(list[0].id);
            
            console.log('[DEBUG] savedWarehouseId:', savedWarehouseId, 'defaultId:', defaultId);
            
            state.warehouseId = defaultId;
            el.warehouseSelect.value = String(defaultId);
            
            // 更新当前仓库名称显示
            const selectedWarehouse = list.find(w => w.id === defaultId);
            console.log('[DEBUG] selectedWarehouse:', selectedWarehouse, 'el.currentWarehouseName:', el.currentWarehouseName);
            
            if (el.currentWarehouseName) {
                if (selectedWarehouse) {
                    el.currentWarehouseName.textContent = selectedWarehouse.name || ('仓库#' + selectedWarehouse.id);
                    console.log('[DEBUG] 更新仓库名称为:', el.currentWarehouseName.textContent);
                } else {
                    el.currentWarehouseName.textContent = list[0].name || ('仓库#' + list[0].id);
                    console.log('[DEBUG] 使用第一个仓库:', el.currentWarehouseName.textContent);
                }
            } else {
                console.warn('[DEBUG] currentWarehouseName元素未找到');
            }
            
            // 保存到 localStorage
            localStorage.setItem('lastWarehouseId', String(defaultId));
            
            // 异步更新仓库上下文，不阻塞主流程
            api("/api/context/update_warehouse", {
                method: "POST",
                body: JSON.stringify({ warehouse_id: state.warehouseId })
            }).catch(() => {});
        } catch (err) {
            console.error('[DEBUG] 加载仓库失败:', err);
            el.warehouseSelect.innerHTML = '<option value="">加载仓库失败</option>';
            if (el.currentWarehouseName) {
                el.currentWarehouseName.textContent = '加载失败';
            }
        }
    }

    // ==================== 新增功能：个人设置 ====================
    async function showUserSettings() {
        try {
            const profile = await api("/api/user/profile", { method: "GET" });
            const userData = profile.data || {};
            const quickCommands = userData.quick_commands || [];
            
            // 创建模态框
            const modal = document.createElement('div');
            modal.className = 'settings-modal show';
            modal.innerHTML = `
                <div class="settings-content">
                    <div class="settings-header">
                        <h3>⚙️ 个人设置</h3>
                        <button class="close-btn" onclick="this.closest('.settings-modal').remove()">×</button>
                    </div>
                    
                    <div class="settings-tabs">
                        <button class="tab-btn active" data-tab="profile">基本信息</button>
                        <button class="tab-btn" data-tab="password">修改密码</button>
                        <button class="tab-btn" data-tab="quick-commands">便捷指令</button>
                        <button class="tab-btn" data-tab="tts-settings">语音播报</button>
                    </div>
                    
                    <div class="settings-body">
                        <!-- 基本信息 -->
                        <div class="tab-content active" id="tab-profile">
                            <div class="form-row">
                                <div class="form-group">
                                    <label>用户名</label>
                                    <input type="text" value="${userData.username || ''}" disabled class="form-control">
                                </div>
                                <div class="form-group">
                                    <label>角色</label>
                                    <input type="text" value="${userData.role === 'admin' ? '管理员' : '仓管员'}" disabled class="form-control">
                                </div>
                            </div>
                            <div class="form-row">
                                <div class="form-group">
                                    <label>姓名</label>
                                    <input type="text" id="settingFullName" value="${userData.full_name || ''}" class="form-control">
                                </div>
                                <div class="form-group">
                                    <label>所属仓库</label>
                                    <input type="text" value="${userData.warehouse_name || '-'}" disabled class="form-control">
                                </div>
                            </div>
                            <div class="form-row">
                                <div class="form-group">
                                    <label>邮箱</label>
                                    <input type="email" id="settingEmail" value="${userData.email || ''}" class="form-control">
                                </div>
                                <div class="form-group">
                                    <label>电话</label>
                                    <input type="tel" id="settingPhone" value="${userData.phone || ''}" class="form-control">
                                </div>
                            </div>
                            <div class="form-actions">
                                <button class="btn btn-primary" id="saveSettingsBtn">💾 保存修改</button>
                            </div>
                        </div>
                        
                        <!-- 修改密码 -->
                        <div class="tab-content" id="tab-password">
                            <div class="form-group">
                                <label>原密码</label>
                                <input type="password" id="oldPassword" class="form-control" placeholder="请输入原密码">
                            </div>
                            <div class="form-group">
                                <label>新密码</label>
                                <input type="password" id="newPassword" class="form-control" placeholder="请输入新密码（至少6位）">
                            </div>
                            <div class="form-group">
                                <label>确认新密码</label>
                                <input type="password" id="confirmPassword" class="form-control" placeholder="请再次输入新密码">
                            </div>
                            <div class="form-actions">
                                <button class="btn btn-warning" id="changePasswordBtn">🔑 修改密码</button>
                            </div>
                        </div>
                        
                        <!-- 便捷指令 -->
                        <div class="tab-content" id="tab-quick-commands">
                            <div class="quick-commands-info">
                                <p>💡 添加常用指令，点击即可快速输入到指令框</p>
                            </div>
                            <div class="quick-commands-list" id="quickCommandsList">
                                ${quickCommands.map((cmd, idx) => `
                                    <div class="quick-cmd-item" data-idx="${idx}">
                                        <span class="cmd-name">${cmd.name}</span>
                                        <span class="cmd-text">${cmd.text}</span>
                                        <button class="btn-icon btn-delete" onclick="removeQuickCommand(${idx})" title="删除">🗑️</button>
                                    </div>
                                `).join('') || '<div class="empty-hint">暂无便捷指令，请添加</div>'}
                            </div>
                            <div class="quick-cmd-add">
                                <input type="text" id="newCmdName" placeholder="指令名称" class="form-control-sm">
                                <input type="text" id="newCmdText" placeholder="指令内容" class="form-control-sm">
                                <button class="btn btn-success btn-sm" id="addQuickCmdBtn">➕ 添加</button>
                            </div>
                        </div>
                        
                        <!-- 语音播报设置 -->
                        <div class="tab-content" id="tab-tts-settings">
                            <div class="tts-settings-info">
                                <p>🔊 配置语音播报的音量、语速和音调参数</p>
                            </div>
                            <div class="tts-settings-form">
                                <div class="tts-setting-row">
                                    <label>音量</label>
                                    <div class="tts-slider-group">
                                        <input type="range" id="settingTtsVolume" min="0" max="100" value="${state.ttsVolume}">
                                        <span id="settingTtsVolumeValue">${state.ttsVolume}%</span>
                                    </div>
                                </div>
                                <div class="tts-setting-row">
                                    <label>语速</label>
                                    <div class="tts-slider-group">
                                        <input type="range" id="settingTtsSpeed" min="0" max="9" value="${state.ttsSpeed}">
                                        <span id="settingTtsSpeedValue">${state.ttsSpeed}</span>
                                    </div>
                                </div>
                                <div class="tts-setting-row">
                                    <label>音调</label>
                                    <div class="tts-slider-group">
                                        <input type="range" id="settingTtsPitch" min="0" max="9" value="${state.ttsPitch}">
                                        <span id="settingTtsPitchValue">${state.ttsPitch}</span>
                                    </div>
                                </div>
                            </div>
                            <div class="tts-test-section">
                                <button class="btn btn-secondary btn-sm" id="ttsTestBtnSettings">🎵 测试语音</button>
                                <span class="tts-test-hint">点击测试当前设置效果</span>
                            </div>
                            <div class="form-actions">
                                <button class="btn btn-primary" id="saveTtsSettingsBtn">💾 保存语音设置</button>
                            </div>
                        </div>
                    </div>
                </div>
            `;
            
            document.body.appendChild(modal);
            
            // 标签页切换
            modal.querySelectorAll('.tab-btn').forEach(btn => {
                btn.addEventListener('click', function() {
                    modal.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
                    modal.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
                    this.classList.add('active');
                    modal.querySelector('#tab-' + this.dataset.tab).classList.add('active');
                });
            });
            
            // 绑定保存按钮事件
            modal.querySelector('#saveSettingsBtn').addEventListener('click', async function() {
                try {
                    const fullName = modal.querySelector('#settingFullName').value;
                    const email = modal.querySelector('#settingEmail')?.value || '';
                    const phone = modal.querySelector('#settingPhone')?.value || '';
                    
                    const result = await api("/api/user/profile", {
                        method: "POST",
                        body: JSON.stringify({ full_name: fullName, email, phone })
                    });
                    
                    if (result.success) {
                        notify("个人信息已更新");
                        if (el.userName) {
                            el.userName.textContent = fullName || userData.username;
                        }
                    } else {
                        notify(`保存失败：${result.message || '未知错误'}`);
                    }
                } catch (err) {
                    notify(`保存失败：${err.message}`);
                }
            });
            
            // 绑定修改密码按钮事件
            modal.querySelector('#changePasswordBtn').addEventListener('click', async function() {
                const oldPwd = modal.querySelector('#oldPassword').value;
                const newPwd = modal.querySelector('#newPassword').value;
                const confirmPwd = modal.querySelector('#confirmPassword').value;
                
                if (!oldPwd || !newPwd || !confirmPwd) {
                    notify("请填写所有密码字段");
                    return;
                }
                
                if (newPwd.length < 6) {
                    notify("新密码长度不能少于 6 位");
                    return;
                }
                
                if (newPwd !== confirmPwd) {
                    notify("两次输入的新密码不一致");
                    return;
                }
                
                try {
                    const result = await api("/api/user/change_password", {
                        method: "POST",
                        body: JSON.stringify({ 
                            user_id: userData.id,
                            current_password: oldPwd,
                            new_password: newPwd 
                        })
                    });
                    
                    if (result.success) {
                        notify(result.message || "密码已修改，请重新登录");
                        modal.remove();
                        setTimeout(() => {
                            window.location.href = "/login";
                        }, 1500);
                    } else {
                        notify(`修改失败：${result.message || '未知错误'}`);
                    }
                } catch (err) {
                    notify(`修改失败：${err.message}`);
                }
            });
            
            // 添加便捷指令按钮
            modal.querySelector('#addQuickCmdBtn').addEventListener('click', async function() {
                const nameInput = modal.querySelector('#newCmdName');
                const textInput = modal.querySelector('#newCmdText');
                const name = nameInput.value.trim();
                const text = textInput.value.trim();
                
                if (!name || !text) {
                    notify("请填写指令名称和内容");
                    return;
                }
                
                try {
                    const currentCmds = [...quickCommands, { name, text }];
                    await api("/api/user/quick_commands", {
                        method: "POST",
                        body: JSON.stringify({ quick_commands: currentCmds })
                    });
                    
                    quickCommands.push({ name, text });
                    renderQuickCommandsList(modal, quickCommands);
                    renderQuickCommandsBar(quickCommands);
                    nameInput.value = '';
                    textInput.value = '';
                    notify("便捷指令已添加");
                } catch (err) {
                    notify(`添加失败：${err.message}`);
                }
            });
            
            // TTS设置滑块事件绑定
            const volumeSlider = modal.querySelector('#settingTtsVolume');
            const speedSlider = modal.querySelector('#settingTtsSpeed');
            const pitchSlider = modal.querySelector('#settingTtsPitch');
            
            if (volumeSlider) {
                volumeSlider.addEventListener('input', function() {
                    modal.querySelector('#settingTtsVolumeValue').textContent = this.value + '%';
                });
            }
            
            if (speedSlider) {
                speedSlider.addEventListener('input', function() {
                    modal.querySelector('#settingTtsSpeedValue').textContent = this.value;
                });
            }
            
            if (pitchSlider) {
                pitchSlider.addEventListener('input', function() {
                    modal.querySelector('#settingTtsPitchValue').textContent = this.value;
                });
            }
            
            // TTS测试按钮
            modal.querySelector('#ttsTestBtnSettings').addEventListener('click', function() {
                const volume = parseInt(modal.querySelector('#settingTtsVolume').value, 10);
                const speed = parseInt(modal.querySelector('#settingTtsSpeed').value, 10);
                const pitch = parseInt(modal.querySelector('#settingTtsPitch').value, 10);
                
                // 临时更新状态用于测试
                const originalVolume = state.ttsVolume;
                const originalSpeed = state.ttsSpeed;
                const originalPitch = state.ttsPitch;
                
                state.ttsVolume = volume;
                state.ttsSpeed = speed;
                state.ttsPitch = pitch;
                state.ttsEnabled = true;
                
                speakText('这是语音播报测试，当前音量' + volume + '，语速' + speed + '，音调' + pitch);
                
                // 恢复原始状态（如果未保存）
                setTimeout(() => {
                    state.ttsVolume = originalVolume;
                    state.ttsSpeed = originalSpeed;
                    state.ttsPitch = originalPitch;
                }, 100);
            });
            
            // 保存TTS设置按钮
            modal.querySelector('#saveTtsSettingsBtn').addEventListener('click', async function() {
                try {
                    const volume = parseInt(modal.querySelector('#settingTtsVolume').value, 10);
                    const speed = parseInt(modal.querySelector('#settingTtsSpeed').value, 10);
                    const pitch = parseInt(modal.querySelector('#settingTtsPitch').value, 10);
                    
                    // 更新状态
                    state.ttsVolume = volume;
                    state.ttsSpeed = speed;
                    state.ttsPitch = pitch;
                    
                    // 保存到localStorage
                    localStorage.setItem('ttsVolume', volume);
                    localStorage.setItem('ttsSpeed', speed);
                    localStorage.setItem('ttsPitch', pitch);
                    
                    // 同步更新主界面滑块
                    if (el.ttsVolumeSlider) el.ttsVolumeSlider.value = volume;
                    if (el.ttsVolumeValue) el.ttsVolumeValue.textContent = volume + '%';
                    if (el.ttsSpeedSlider) el.ttsSpeedSlider.value = speed;
                    if (el.ttsSpeedValue) el.ttsSpeedValue.textContent = speed;
                    if (el.ttsPitchSlider) el.ttsPitchSlider.value = pitch;
                    if (el.ttsPitchValue) el.ttsPitchValue.textContent = pitch;
                    
                    notify("语音播报设置已保存");
                } catch (err) {
                    notify(`保存失败：${err.message}`);
                }
            });
            
        } catch (err) {
            notify(`加载个人资料失败：${err.message}`);
        }
    }
    
    // 渲染便捷指令列表
    function renderQuickCommandsList(modal, commands) {
        const listEl = modal.querySelector('#quickCommandsList');
        if (!listEl) return;
        
        if (commands.length === 0) {
            listEl.innerHTML = '<div class="empty-hint">暂无便捷指令，请添加</div>';
            return;
        }
        
        listEl.innerHTML = commands.map((cmd, idx) => `
            <div class="quick-cmd-item" data-idx="${idx}">
                <span class="cmd-name">${cmd.name}</span>
                <span class="cmd-text">${cmd.text}</span>
                <button class="btn-icon btn-delete" onclick="window.removeQuickCommand(${idx})" title="删除">🗑️</button>
            </div>
        `).join('');
    }
    
    // 删除便捷指令
    window.removeQuickCommand = async function(idx) {
        try {
            const profile = await api("/api/user/profile", { method: "GET" });
            const commands = profile.data.quick_commands || [];
            commands.splice(idx, 1);
            
            await api("/api/user/quick_commands", {
                method: "POST",
                body: JSON.stringify({ quick_commands: commands })
            });
            
            // 更新UI
            const modal = document.querySelector('.settings-modal');
            if (modal) {
                renderQuickCommandsList(modal, commands);
            }
            renderQuickCommandsBar(commands);
            notify("便捷指令已删除");
        } catch (err) {
            notify(`删除失败：${err.message}`);
        }
    };
    
    // 渲染便捷指令栏
    function renderQuickCommandsBar(commands) {
        let bar = document.getElementById('quickCommandsBar');
        if (!bar) {
            bar = document.createElement('div');
            bar.id = 'quickCommandsBar';
            bar.className = 'quick-commands-bar';
            
            // 插入到指令输入框后面
            const composer = document.querySelector('.composer');
            if (composer) {
                composer.parentNode.insertBefore(bar, composer.nextSibling);
            }
        }
        
        if (!commands || commands.length === 0) {
            bar.style.display = 'none';
            return;
        }
        
        bar.style.display = 'flex';
        bar.innerHTML = `
            <span class="bar-label">快捷指令：</span>
            <div class="bar-items">
                ${commands.map((cmd, idx) => `
                    <button class="quick-cmd-btn" data-text="${cmd.text.replace(/"/g, '&quot;')}" title="${cmd.text}">
                        ${cmd.name}
                    </button>
                `).join('')}
            </div>
        `;
        
        // 绑定点击事件
        bar.querySelectorAll('.quick-cmd-btn').forEach(btn => {
            btn.addEventListener('click', function() {
                const text = this.dataset.text;
                if (el.commandInput) {
                    el.commandInput.value = text;
                    el.commandInput.focus();
                }
            });
        });
    }

    // ==================== 新增功能：库存查看（跳转到独立页面）====================
    function showInventoryViewer() {
        // 直接跳转到库存查看页面
        console.log('[DEBUG] showInventoryViewer 被调用，准备跳转到 /operator/inventory');
        window.location.href = '/operator/inventory';
    }
    
    // ==================== 新增功能：仓库管理（跳转到独立页面）====================
    function showWarehouseManager() {
        // 直接跳转到仓库管理页面
        console.log('[DEBUG] showWarehouseManager 被调用，准备跳转到 /operator/warehouses');
        window.location.href = '/operator/warehouses';
    }

    function bind() {
        console.log('[DEBUG] bind() 开始执行');
        
        // 退出登录按钮
        if (el.logoutBtn) {
            el.logoutBtn.addEventListener("click", async function (e) {
                e.preventDefault();
                e.stopPropagation();
                
                try {
                    // 调用后端logout API，清理在线状态
                    const response = await fetch('/api/logout', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        credentials: 'same-origin'
                    });
                    
                    if (response.ok) {
                        console.log('[退出登录] 已清理在线状态');
                    } else {
                        console.warn('[退出登录] API调用失败，但仍然跳转');
                    }
                } catch (error) {
                    console.error('[退出登录] 调用失败:', error);
                    // 即使API调用失败，也继续跳转
                } finally {
                    // 无论API调用是否成功，都跳转到登录页
                    window.location.href = "/login";
                }
            });
        }
        
        // 切换账号按钮
        const switchAccountBtn = document.getElementById("switchAccountBtn");
        if (switchAccountBtn) {
            switchAccountBtn.addEventListener("click", async function (e) {
                e.preventDefault();
                e.stopPropagation();
                
                try {
                    // 调用后端logout API，清理在线状态
                    const response = await fetch('/api/logout', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        credentials: 'same-origin'
                    });
                    
                    if (response.ok) {
                        console.log('[切换账号] 已清理在线状态');
                    } else {
                        console.warn('[切换账号] API调用失败，但仍然跳转');
                    }
                } catch (error) {
                    console.error('[切换账号] 调用失败:', error);
                    // 即使API调用失败，也继续跳转
                } finally {
                    // 无论API调用是否成功，都跳转到登录页
                    window.location.href = "/login";
                }
            });
        }
        
        // 用户菜单点击事件（防止下拉菜单立即关闭）
        const userDropdownMenu = document.getElementById("userDropdownMenu");
        if (userDropdownMenu) {
            userDropdownMenu.addEventListener("click", function (e) {
                if (e.target.classList.contains("dropdown-item")) {
                    // 允许链接点击
                    return;
                }
                e.stopPropagation();
            });
        }

        // 执行指令按钮
        if (el.sendCommandBtn) {
            el.sendCommandBtn.addEventListener("click", async function () {
                try {
                    await executeSingleCommand(el.commandInput.value);
                    el.commandInput.value = "";
                } catch (err) {
                    appendMessage("error", err.message);
                }
            });
        }

        if (el.runBatchBtn) el.runBatchBtn.addEventListener("click", runBatch);
        if (el.refreshContextBtn) el.refreshContextBtn.addEventListener("click", refreshContext);
        el.resetContextBtn.addEventListener("click", async function () {
            try { await resetContext(); } catch (err) { notify(err.message); }
        });
        if (el.refreshAlertBtn) el.refreshAlertBtn.addEventListener("click", refreshAlerts);
        if (el.refreshUndoBtn) el.refreshUndoBtn.addEventListener("click", refreshUndo);
        if (el.refreshDashboardBtn) el.refreshDashboardBtn.addEventListener("click", refreshDashboard);
        if (el.applyDashboardFilterBtn) el.applyDashboardFilterBtn.addEventListener("click", refreshDashboard);
        if (el.dashboardRangePreset) {
            el.dashboardRangePreset.addEventListener("change", function () {
                applyPresetRange();
                refreshDashboard();
            });
        }
        // 绑定帮助按钮
        if (el.helpBtn) {
            el.helpBtn.addEventListener("click", showHelpModal);
        }
        if (el.closeHelpBtn) {
            el.closeHelpBtn.addEventListener("click", hideHelpModal);
        }
        if (el.helpModal) {
            el.helpModal.addEventListener("click", function (evt) {
                if (evt.target === el.helpModal) hideHelpModal();
            });
        }
        if (el.insertHelpExampleBtn) {
            el.insertHelpExampleBtn.addEventListener("click", function () {
                el.commandInput.value = "可乐入库 20 箱到 A01";
                hideHelpModal();
                notify("已插入示例指令");
            });
        }
        if (el.guideBtn) {
            el.guideBtn.addEventListener("click", runGuide);
        }
        
        // 新增：个人设置和库存查看按钮绑定
        const settingsBtn = document.getElementById("settingsBtn");
        if (settingsBtn) {
            settingsBtn.addEventListener("click", showUserSettings);
        }
        
        console.log('[DEBUG] 绑定管理库存按钮, el.inventoryViewBtn:', el.inventoryViewBtn);
        if (el.inventoryViewBtn) {
            el.inventoryViewBtn.addEventListener("click", showInventoryViewer);
            console.log('[DEBUG] 管理库存按钮绑定成功');
        }
        
        console.log('[DEBUG] 绑定仓库管理按钮, el.warehouseManageBtn:', el.warehouseManageBtn);
        if (el.warehouseManageBtn) {
            el.warehouseManageBtn.addEventListener("click", showWarehouseManager);
            console.log('[DEBUG] 仓库管理按钮绑定成功');
        }

        if (el.startVoiceBtn) {
            el.startVoiceBtn.addEventListener("click", function () {
                // 重置状态
                pendingRecognizeText = '';
                isWaitingConfirmation = false;
                hideAudioConfirmInline();
                if (state.recognition && !state.listening) {
                    try {
                        state.recognition.start();
                    } catch (e) {
                        notify('启动语音识别失败: ' + e.message);
                        updateVoiceButtonState(VoiceState.ERROR);
                    }
                }
            });
        }
        if (el.stopVoiceBtn) {
            el.stopVoiceBtn.addEventListener("click", async function () {
                console.log('[语音] 用户点击停止按钮');
                
                // 标记为用户主动停止
                isUserStopped = true;
                
                // 立即停止语音识别（不再等待浏览器结果）
                if (state.recognition && state.listening) {
                    try {
                        state.recognition.stop();
                    } catch (e) {
                        console.error('[语音] 停止识别失败:', e);
                    }
                }
                
                // 立即更新状态
                state.listening = false;
                
                // 等待音频录制停止完成
                await stopAudioRecording();
                
                // 立即显示确认窗口（带音频播放）
                if (audioBlob) {
                    pendingRecognizeText = '正在识别...';
                    isWaitingConfirmation = true;
                    updateVoiceButtonState(VoiceState.RECOGNIZED);
                    showAudioConfirmInline();
                    
                    // 后台调用百度ASR进行识别
                    console.log('[语音] 后台调用百度ASR识别...');
                    const recognizedText = await recognizeWithBaiduASR();
                    console.log('[语音] 百度ASR识别结果:', recognizedText);
                    
                    // 更新确认窗口中的识别结果
                    const textDisplay = document.getElementById('recognizedTextDisplay');
                    if (textDisplay) {
                        if (recognizedText) {
                            pendingRecognizeText = recognizedText;
                            textDisplay.textContent = recognizedText;
                            // 同时填充到指令输入框
                            el.commandInput.value = recognizedText;
                        } else {
                            pendingRecognizeText = '';
                            textDisplay.textContent = '(未能识别，请重试)';
                            notify('未能识别语音，请重试');
                        }
                    }
                } else {
                    // 没有音频数据，恢复空闲状态
                    console.log('[语音] 没有音频数据，恢复空闲状态');
                    updateVoiceButtonState(VoiceState.IDLE);
                    el.asrStatus.textContent = "ASR 待机";
                    el.asrStatus.classList.remove('badge-success', 'badge-danger', 'badge-warning');
                    el.asrStatus.classList.add('badge-info');
                    notify('未能录制音频，请重试');
                }
            });
        }
        
        // 录音确认按钮绑定
        const retryRecordingBtn = document.getElementById('retryRecordingBtn');
        if (retryRecordingBtn) {
            retryRecordingBtn.addEventListener('click', retryAudioRecording);
        }
        
        const confirmRecordingBtn = document.getElementById('confirmRecordingBtn');
        if (confirmRecordingBtn) {
            confirmRecordingBtn.addEventListener('click', confirmRecognizedText);
        }
        
        const cancelRecordingBtn = document.getElementById('cancelRecordingBtn');
        if (cancelRecordingBtn) {
            cancelRecordingBtn.addEventListener('click', cancelAudioRecording);
        }

        if (el.attachmentInput) {
            el.attachmentInput.addEventListener("change", function (e) {
                state.files = Array.from(e.target.files || []);
                renderFiles();
            });
        }
        if (el.extractAttachmentBtn) {
            el.extractAttachmentBtn.addEventListener("click", async function () {
                try { await extractTextFromAttachments(); } catch (err) { notify(err.message); }
            });
        }
        
        // 清空附件按钮
        const clearAttachmentsBtn = document.getElementById("clearAttachmentsBtn");
        if (clearAttachmentsBtn) {
            clearAttachmentsBtn.addEventListener("click", clearAllAttachments);
        }

        if (el.warehouseSelect) {
            el.warehouseSelect.addEventListener("change", async function () {
            const id = Number(el.warehouseSelect.value);
            if (!id) return;
            state.warehouseId = id;
            
            // 更新当前仓库名称显示
            const selectedOption = el.warehouseSelect.options[el.warehouseSelect.selectedIndex];
            if (el.currentWarehouseName && selectedOption) {
                el.currentWarehouseName.textContent = selectedOption.text;
            }
            
            // 保存到 localStorage
            localStorage.setItem('lastWarehouseId', String(id));
            
            try {
                await api("/api/context/update_warehouse", {
                    method: "POST",
                    body: JSON.stringify({ warehouse_id: id })
                });
                notify("仓库上下文已切换到: " + selectedOption.text);
                
                // 刷新预警数据
                refreshAlerts();
            } catch (err) {
                notify(err.message);
            }
            });
        }
        
        // 对话轮次管理事件
        if (el.newSessionBtn) {
            el.newSessionBtn.addEventListener("click", newEmptySession);
        }
        
        console.log('[DEBUG] bind() 执行完成');
    }

    async function bootstrap() {
        pick();
        bind();
        initVoice();
        initTTS();  // 初始化TTS功能
        
        // 初始化按钮状态
        updateVoiceButtonState(VoiceState.IDLE);
        
        // 启动定期Session检查（每30秒检查一次）
        sessionCheckInterval = setInterval(checkSessionStatus, 30000);
        
        // 加载对话轮次
        await loadSessions();
        
        appendMessage("system", "工作台已就绪。你可以直接语音或文本下达仓储指令。", false);
        
        // 并行加载独立数据，提高启动速度
        await loadWarehouses();
        
        // 加载便捷指令
        await loadQuickCommands();
        
        // 并行执行不依赖的初始化操作
        const initTasks = [
            refreshContext(),
            refreshAlerts(),
            refreshUndo()
        ];
        
        await Promise.all(initTasks);
        
        // 设置定时刷新
        window.setInterval(refreshContext, 12000);
        
        // 监听页面可见性变化，切换回页面时重新加载对话轮次
        document.addEventListener('visibilitychange', handleVisibilityChange);
    }
    
    // 处理页面可见性变化
    async function handleVisibilityChange() {
        if (document.visibilityState === 'visible') {
            console.log('[页面可见性] 页面重新可见，刷新对话轮次');
            // 重新加载对话轮次列表
            await loadSessions();
            // 如果有当前选中的对话，刷新其消息
            if (state.currentSessionId) {
                await loadSessionMessages(state.currentSessionId);
            }
            // 刷新其他数据
            await refreshContext();
            await refreshAlerts();
            await refreshUndo();
        }
    }
    
    // 加载便捷指令
    async function loadQuickCommands() {
        try {
            const profile = await api("/api/user/profile", { method: "GET" });
            const quickCommands = profile.data?.quick_commands || [];
            renderQuickCommandsBar(quickCommands);
        } catch (err) {
            console.warn('[DEBUG] 加载便捷指令失败:', err);
        }
    }

    // ==================== TTS语音合成功能 ====================
    
    // 初始化TTS功能
    function initTTS() {
        // 从localStorage加载TTS设置
        const savedTtsEnabled = localStorage.getItem('ttsEnabled');
        const savedTtsVolume = localStorage.getItem('ttsVolume');
        const savedTtsSpeed = localStorage.getItem('ttsSpeed');
        const savedTtsPitch = localStorage.getItem('ttsPitch');
        
        if (savedTtsEnabled !== null) {
            state.ttsEnabled = savedTtsEnabled === 'true';
        }
        if (savedTtsVolume !== null) {
            state.ttsVolume = parseInt(savedTtsVolume, 10);
        }
        if (savedTtsSpeed !== null) {
            state.ttsSpeed = parseInt(savedTtsSpeed, 10);
        }
        if (savedTtsPitch !== null) {
            state.ttsPitch = parseInt(savedTtsPitch, 10);
        }
        
        // 更新UI显示
        updateTTSUI();
        
        // 绑定TTS事件
        bindTTSEvents();
        
        console.log('[TTS] 初始化完成，状态:', state.ttsEnabled ? '开启' : '关闭');
    }
    
    // 绑定TTS事件
    function bindTTSEvents() {
        if (el.ttsToggleBtn) {
            el.ttsToggleBtn.addEventListener('click', toggleTTS);
        }
        if (el.closeTtsPanelBtn) {
            el.closeTtsPanelBtn.addEventListener('click', hideTTSControlPanel);
        }
        if (el.ttsVolumeSlider) {
            el.ttsVolumeSlider.addEventListener('input', function() {
                state.ttsVolume = parseInt(this.value, 10);
                if (el.ttsVolumeValue) {
                    el.ttsVolumeValue.textContent = state.ttsVolume + '%';
                }
                localStorage.setItem('ttsVolume', state.ttsVolume);
            });
        }
        if (el.ttsSpeedSlider) {
            el.ttsSpeedSlider.addEventListener('input', function() {
                state.ttsSpeed = parseInt(this.value, 10);
                if (el.ttsSpeedValue) {
                    el.ttsSpeedValue.textContent = state.ttsSpeed;
                }
                localStorage.setItem('ttsSpeed', state.ttsSpeed);
            });
        }
        if (el.ttsPitchSlider) {
            el.ttsPitchSlider.addEventListener('input', function() {
                state.ttsPitch = parseInt(this.value, 10);
                if (el.ttsPitchValue) {
                    el.ttsPitchValue.textContent = state.ttsPitch;
                }
                localStorage.setItem('ttsPitch', state.ttsPitch);
            });
        }
        if (el.ttsTestBtn) {
            el.ttsTestBtn.addEventListener('click', function() {
                speakText('语音播报功能测试成功，这是TTS语音合成效果。');
            });
        }
    }
    
    // 切换TTS开关
    function toggleTTS() {
        state.ttsEnabled = !state.ttsEnabled;
        localStorage.setItem('ttsEnabled', state.ttsEnabled);
        updateTTSUI();
        
        if (state.ttsEnabled) {
            notify('语音播报已开启');
            // 播放提示音
            speakText('语音播报已开启');
        } else {
            notify('语音播报已关闭');
            stopSpeaking();
        }
    }
    
    // 更新TTS UI显示
    function updateTTSUI() {
        if (!el.ttsStatus || !el.ttsToggleBtn) return;
        
        const ttsIcon = el.ttsToggleBtn.querySelector('.tts-icon');
        const ttsText = el.ttsToggleBtn.querySelector('.tts-text');
        
        if (state.ttsEnabled) {
            el.ttsStatus.textContent = 'TTS 开启';
            el.ttsStatus.classList.remove('badge-secondary');
            el.ttsStatus.classList.add('badge-success');
            el.ttsToggleBtn.classList.add('active');
            if (ttsIcon) ttsIcon.textContent = '🔊';
            if (ttsText) ttsText.textContent = '关闭TTS';
        } else {
            el.ttsStatus.textContent = 'TTS 关闭';
            el.ttsStatus.classList.remove('badge-success');
            el.ttsStatus.classList.add('badge-secondary');
            el.ttsToggleBtn.classList.remove('active');
            if (ttsIcon) ttsIcon.textContent = '🔇';
            if (ttsText) ttsText.textContent = '开启TTS';
        }
        
        // 更新滑块值
        if (el.ttsVolumeSlider) el.ttsVolumeSlider.value = state.ttsVolume;
        if (el.ttsVolumeValue) el.ttsVolumeValue.textContent = state.ttsVolume + '%';
        if (el.ttsSpeedSlider) el.ttsSpeedSlider.value = state.ttsSpeed;
        if (el.ttsSpeedValue) el.ttsSpeedValue.textContent = state.ttsSpeed;
        if (el.ttsPitchSlider) el.ttsPitchSlider.value = state.ttsPitch;
        if (el.ttsPitchValue) el.ttsPitchValue.textContent = state.ttsPitch;
    }
    
    // 显示TTS控制面板
    function showTTSControlPanel() {
        if (el.ttsControlPanel) {
            el.ttsControlPanel.style.display = 'block';
        }
    }
    
    // 隐藏TTS控制面板
    function hideTTSControlPanel() {
        if (el.ttsControlPanel) {
            el.ttsControlPanel.style.display = 'none';
        }
    }
    
    // 语音播报文本
    async function speakText(text) {
        // 如果TTS未开启或正在录音，不播报
        if (!state.ttsEnabled || state.listening) {
            return;
        }
        
        // 如果正在播放，先停止
        if (state.ttsSpeaking) {
            stopSpeaking();
        }
        
        // 过滤掉emoji和特殊字符，保留中文、英文、数字和基本标点
        const cleanText = text.replace(/[\u{1F300}-\u{1F9FF}]/gu, '')
                              .replace(/[📥📤📝🔍🔄📦✅❌⏭️🎤]/g, '')
                              .trim();
        
        if (!cleanText) return;
        
        try {
            state.ttsSpeaking = true;
            
            // 调用后端TTS API
            const response = await fetch('/api/tts', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                credentials: 'same-origin',
                body: JSON.stringify({
                    text: cleanText,
                    vol: Math.round(state.ttsVolume / 20), // 0-100转换为0-5
                    spd: state.ttsSpeed,
                    pit: state.ttsPitch,
                    per: 4  // 度丫丫（情感女声）
                })
            });
            
            const result = await response.json();
            
            if (result.success && result.audio_data) {
                // 播放返回的音频
                await playAudioData(result.audio_data);
            } else if (result.fallback) {
                // 后端TTS不可用，使用浏览器原生TTS
                await speakWithBrowserTTS(cleanText);
            } else {
                console.warn('[TTS] 语音合成失败:', result.error);
            }
        } catch (error) {
            console.error('[TTS] 语音播报失败:', error);
            // 尝试使用浏览器原生TTS作为后备
            try {
                await speakWithBrowserTTS(cleanText);
            } catch (e) {
                console.error('[TTS] 浏览器TTS也失败:', e);
            }
        } finally {
            state.ttsSpeaking = false;
        }
    }
    
    // 播放Base64音频数据
    function playAudioData(base64Data) {
        return new Promise((resolve, reject) => {
            try {
                const audio = new Audio('data:audio/mp3;base64,' + base64Data);
                state.ttsAudio = audio;
                
                audio.onended = function() {
                    state.ttsAudio = null;
                    resolve();
                };
                
                audio.onerror = function(e) {
                    state.ttsAudio = null;
                    reject(new Error('音频播放失败'));
                };
                
                audio.play().catch(reject);
            } catch (error) {
                reject(error);
            }
        });
    }
    
    // 使用浏览器原生TTS
    function speakWithBrowserTTS(text) {
        return new Promise((resolve, reject) => {
            if (!window.speechSynthesis) {
                reject(new Error('浏览器不支持语音合成'));
                return;
            }
            
            // 停止当前播放
            window.speechSynthesis.cancel();
            
            const utterance = new SpeechSynthesisUtterance(text);
            utterance.lang = 'zh-CN';
            utterance.volume = state.ttsVolume / 100;
            utterance.rate = 0.8 + (state.ttsSpeed * 0.04); // 0-9映射到0.8-1.16
            utterance.pitch = 0.5 + (state.ttsPitch * 0.1); // 0-9映射到0.5-1.4
            
            // 尝试找到中文语音
            const voices = window.speechSynthesis.getVoices();
            const zhVoice = voices.find(v => v.lang.includes('zh') || v.lang.includes('cmn'));
            if (zhVoice) {
                utterance.voice = zhVoice;
            }
            
            utterance.onend = function() {
                state.ttsSpeaking = false;
                resolve();
            };
            
            utterance.onerror = function(e) {
                state.ttsSpeaking = false;
                reject(e);
            };
            
            window.speechSynthesis.speak(utterance);
        });
    }
    
    // 停止语音播报
    function stopSpeaking() {
        // 停止音频播放
        if (state.ttsAudio) {
            state.ttsAudio.pause();
            state.ttsAudio = null;
        }
        
        // 停止浏览器TTS
        if (window.speechSynthesis) {
            window.speechSynthesis.cancel();
        }
        
        state.ttsSpeaking = false;
    }
    
    // 包装appendMessage函数，添加TTS播报
    const originalAppendMessage = appendMessage;
    window.appendMessageWithTTS = function(type, text, saveToSession = true, executionData = null) {
        // 调用原始函数
        const msgId = originalAppendMessage(type, text, saveToSession, executionData);
        
        // 系统消息和错误消息进行TTS播报
        if (state.ttsEnabled && (type === 'system' || type === 'error')) {
            // 延迟一点播放，避免与录音冲突
            setTimeout(() => {
                speakText(text);
            }, 100);
        }
        
        return msgId;
    };

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", bootstrap);
    } else {
        bootstrap();
    }
})();
