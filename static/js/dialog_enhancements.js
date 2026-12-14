/**
 * 对话框功能增强模块
 * 提供批量操作、附件上传、快捷指令等功能
 */

// 批量操作管理
class BatchOperationManager {
    constructor() {
        this.operations = [];
        this.currentBatchId = null;
    }

    // 添加操作到批处理队列
    addOperation(operation) {
        this.operations.push({
            id: Date.now() + Math.random(),
            ...operation,
            status: 'pending',
            addedAt: new Date()
        });
        this.updateBatchUI();
    }

    // 移除操作
    removeOperation(operationId) {
        this.operations = this.operations.filter(op => op.id !== operationId);
        this.updateBatchUI();
    }

    // 清空所有操作
    clearAll() {
        this.operations = [];
        this.updateBatchUI();
    }

    // 执行批量操作
    async executeAll() {
        const results = [];
        for (const op of this.operations) {
            try {
                await this.executeSingle(op);
                results.push({ id: op.id, success: true });
            } catch (error) {
                results.push({ id: op.id, success: false, error: error.message });
            }
        }
        this.clearAll();
        return results;
    }

    // 执行单个操作（调用现有逻辑）
    async executeSingle(operation) {
        if (typeof executeCommand === 'function') {
            await executeCommand(operation.command);
        } else {
            throw new Error('executeCommand 函数未定义');
        }
    }

    // 更新批量操作 UI
    updateBatchUI() {
        const batchList = document.getElementById('batchOperationList');
        if (!batchList) return;

        if (this.operations.length === 0) {
            batchList.innerHTML = '<div class="empty-state">暂无批量操作</div>';
            return;
        }

        batchList.innerHTML = this.operations.map(op => `
            <div class="batch-operation-item">
                <span class="batch-op-text">${op.command}</span>
                <button class="btn-remove-batch" onclick="batchManager.removeOperation(${op.id})">×</button>
            </div>
        `).join('');
    }

    // 获取操作数量
    getCount() {
        return this.operations.length;
    }
}

// 附件上传管理
class AttachmentUploader {
    constructor() {
        this.attachments = [];
        this.maxFileSize = 10 * 1024 * 1024; // 10MB
        this.allowedTypes = ['text/plain', 'application/pdf', 'application/msword', 
                           'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                           'text/csv', 'application/vnd.ms-excel',
                           'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                           'image/jpeg', 'image/png', 'image/gif', 'image/webp'];
    }

    // 处理文件选择
    handleFileSelect(event) {
        const files = event.target.files;
        for (let file of files) {
            this.addFile(file);
        }
        this.updateAttachmentUI();
    }

    // 添加文件
    addFile(file) {
        if (file.size > this.maxFileSize) {
            showNotification(`文件 ${file.name} 超过大小限制`, 'error');
            return;
        }

        if (!this.allowedTypes.includes(file.type)) {
            showNotification(`不支持的文件类型：${file.type}`, 'error');
            return;
        }

        this.attachments.push({
            file: file,
            name: file.name,
            size: file.size,
            type: file.type,
            status: 'ready'
        });

        showNotification(`已添加附件：${file.name}`, 'success');
    }

    // 移除附件
    removeAttachment(index) {
        this.attachments.splice(index, 1);
        this.updateAttachmentUI();
    }

    // 清空所有附件
    clearAll() {
        this.attachments = [];
        this.updateAttachmentUI();
    }

    // 更新附件 UI
    updateAttachmentUI() {
        const attachmentList = document.getElementById('attachmentList');
        if (!attachmentList) return;

        if (this.attachments.length === 0) {
            attachmentList.innerHTML = '<div class="empty-state">暂无附件</div>';
            return;
        }

        attachmentList.innerHTML = this.attachments.map((att, index) => `
            <div class="attachment-item">
                <span class="attachment-icon">📎</span>
                <span class="attachment-name">${att.name}</span>
                <span class="attachment-size">(${this.formatFileSize(att.size)})</span>
                <button class="btn-remove-attachment" onclick="attachmentUploader.removeAttachment(${index})">×</button>
            </div>
        `).join('');
    }

    // 格式化文件大小
    formatFileSize(bytes) {
        if (bytes < 1024) return bytes + ' B';
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
        return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
    }

    // 上传所有附件
    async uploadAll(sessionId) {
        const results = [];
        for (const att of this.attachments) {
            try {
                await this.uploadSingle(att, sessionId);
                results.push({ name: att.name, success: true });
            } catch (error) {
                results.push({ name: att.name, success: false, error: error.message });
            }
        }
        return results;
    }

    // 上传单个附件
    async uploadSingle(attachment, sessionId) {
        const formData = new FormData();
        formData.append('file', attachment.file);
        formData.append('session_id', sessionId);

        const response = await fetch('/api/attachment/upload', {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            throw new Error('上传失败');
        }

        const result = await response.json();
        if (!result.success) {
            throw new Error(result.message || '上传失败');
        }
    }

    // 获取附件数量
    getCount() {
        return this.attachments.length;
    }
}

// 快捷指令管理
class QuickCommandManager {
    constructor() {
        this.commands = [
            { text: '查询库存', icon: '📦', category: 'query' },
            { text: '入库', icon: '📥', category: 'inbound' },
            { text: '出库', icon: '📤', category: 'outbound' },
            { text: '查看预警', icon: '⚠️', category: 'alert' },
            { text: '帮我盘点', icon: '📊', category: 'inventory' },
            { text: '历史记录', icon: '📝', category: 'history' },
            { text: '可乐入库 10 箱', icon: '🥤', category: 'example' },
            { text: '牛肉出库 5 件', icon: '🥩', category: 'example' }
        ];
    }

    // 渲染快捷指令按钮
    render(containerId) {
        const container = document.getElementById(containerId);
        if (!container) return;

        container.innerHTML = this.commands.map(cmd => `
            <button class="quick-command-btn" onclick="quickCommandManager.insertCommand('${cmd.text}')">
                ${cmd.icon} ${cmd.text}
            </button>
        `).join('');
    }

    // 插入指令到输入框
    insertCommand(commandText) {
        const textArea = document.getElementById('voiceTextInput');
        if (textArea) {
            textArea.value = commandText;
            textArea.focus();
            
            // 高亮显示
            textArea.style.borderColor = '#667eea';
            setTimeout(() => {
                textArea.style.borderColor = '#e0e0e0';
            }, 300);
        }
    }

    // 添加自定义指令
    addCommand(text, icon, category) {
        this.commands.push({ text, icon, category });
    }
}

// 创建全局实例
const batchManager = new BatchOperationManager();
const attachmentUploader = new AttachmentUploader();
const quickCommandManager = new QuickCommandManager();

// 初始化对话框增强功能
function initDialogEnhancements() {
    // 渲染快捷指令
    quickCommandManager.render('quickCommandsContainer');
    
    // 绑定附件上传事件
    const fileInput = document.getElementById('attachmentInput');
    if (fileInput) {
        fileInput.addEventListener('change', (e) => attachmentUploader.handleFileSelect(e));
    }
}

// 显示批量操作对话框
function showBatchOperationDialog() {
    const modal = document.getElementById('batchOperationModal');
    if (modal) {
        modal.classList.add('show');
        batchManager.updateBatchUI();
    }
}

// 关闭批量操作对话框
function closeBatchOperationDialog() {
    const modal = document.getElementById('batchOperationModal');
    if (modal) {
        modal.classList.remove('show');
    }
}

// 显示附件上传对话框
function showAttachmentDialog() {
    const fileInput = document.getElementById('attachmentInput');
    if (fileInput) {
        fileInput.click();
    }
}

// 执行批量操作
async function executeBatchOperations() {
    if (batchManager.getCount() === 0) {
        showNotification('没有待执行的批量操作', 'warning');
        return;
    }

    const confirmMsg = `确认要执行 ${batchManager.getCount()} 个操作吗？`;
    if (!confirm(confirmMsg)) return;

    try {
        const results = await batchManager.executeAll();
        const successCount = results.filter(r => r.success).length;
        showNotification(`批量操作完成：成功 ${successCount}/${results.length}`, 'success');
    } catch (error) {
        showNotification('批量操作失败：' + error.message, 'error');
    }
}

// 上传附件并发送到服务器
async function uploadAttachmentsAndSend() {
    if (attachmentUploader.getCount() === 0) {
        showNotification('请先选择要上传的附件', 'warning');
        return;
    }

    try {
        const sessionId = document.getElementById('sessionId')?.textContent || '';
        const results = await attachmentUploader.uploadAll(sessionId);
        const successCount = results.filter(r => r.success).length;
        showNotification(`附件上传完成：成功 ${successCount}/${results.length}`, 'success');
        attachmentUploader.clearAll();
    } catch (error) {
        showNotification('附件上传失败：' + error.message, 'error');
    }
}

// 页面加载完成后初始化
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initDialogEnhancements);
} else {
    initDialogEnhancements();
}
