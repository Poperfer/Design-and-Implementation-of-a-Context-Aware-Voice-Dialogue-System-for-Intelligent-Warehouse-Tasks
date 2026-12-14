/**
 * 后台管理员端 JavaScript
 * 实现所有管理功能的交互逻辑
 */

// ==================== 全局变量 ====================
let currentTab = 'rules';
let monitoringInterval = null;
let sessionCheckInterval = null;
let isRedirecting = false; // 防止重复重定向

// ==================== Session 状态检测 ====================
async function checkSessionStatus() {
    try {
        const response = await fetch('/api/auth/check', {
            credentials: 'same-origin'
        });
        
        // 检查响应状态码
        if (response.status === 404) {
            // API端点不存在，跳过检查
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
            handleSessionExpired('登录状态已失效，请重新登录');
            return false;
        }
        
        const result = await response.json();
        
        if (!result.success || !result.authenticated) {
            // Session已失效，需要重新登录
            handleSessionExpired('登录已过期，请重新登录');
            return false;
        }
        
        // 检查角色是否匹配
        if (result.user.role !== 'ROLE_ADMIN') {
            handleSessionExpired('当前登录账户已变更，请重新登录管理员账户');
            return false;
        }
        
        return true;
    } catch (error) {
        return true; // 网络错误时不强制登出
    }
}

function handleSessionExpired(message) {
    if (isRedirecting) return;
    isRedirecting = true;
    
    // 清理定时器
    if (monitoringInterval) clearInterval(monitoringInterval);
    if (sessionCheckInterval) clearInterval(sessionCheckInterval);
    
    alert(message);
    window.location.href = '/login';
}

// 统一处理API错误响应
async function handleApiError(response, defaultMessage) {
    if (response.status === 403) {
        // 收到403错误，检查session状态
        const isValid = await checkSessionStatus();
        if (!isValid) {
            return; // checkSessionStatus已经处理了重定向
        }
        // Session有效但权限不足，显示错误
        showNotification(defaultMessage || '权限不足', 'error');
    } else {
        showNotification(defaultMessage || '请求失败', 'error');
    }
}

// ==================== 页面初始化 ====================
document.addEventListener('DOMContentLoaded', function() {
    // 验证管理员权限
    if (!window.userInfo || window.userInfo.role !== 'ROLE_ADMIN') {
        alert('权限不足，需要管理员角色才能访问');
        window.location.href = '/login';
        return;
    }
    
    // 启动定期Session检查（每30秒检查一次）
    sessionCheckInterval = setInterval(checkSessionStatus, 30000);
    
    // 启动心跳机制保持会话活跃
    startHeartbeat();
    
    // 启动会话状态检查
    startSessionCheck();
    
    // 绑定日志分析日期范围选择器事件
    const analyticsDateRange = document.getElementById('analyticsDateRange');
    if (analyticsDateRange) {
        analyticsDateRange.addEventListener('change', function() {
            loadAnalytics();
        });
    }
    
    // 加载默认标签页数据
    loadCurrentTabData();
    
    // 启动状态监控（如果在监控页面）
    if (currentTab === 'monitoring') {
        startMonitoring();
    }
    
});

// ==================== 标签页切换 ====================
window.switchTab = function(tabName) {
    
    // 更新当前标签
    currentTab = tabName;
    
    // 隐藏所有标签内容
    document.querySelectorAll('.tab-content').forEach(content => {
        content.classList.remove('active');
    });
    
    // 显示目标标签内容
    const targetTab = document.getElementById(tabName + '-tab');
    if (targetTab) {
        targetTab.classList.add('active');
    }
    
    // 更新导航按钮状态
    document.querySelectorAll('.nav-tab').forEach(tab => {
        tab.classList.remove('active');
    });
    
    const activeNav = document.querySelector(`.nav-tab[data-tab="${tabName}"]`);
    if (activeNav) {
        activeNav.classList.add('active');
    }
    
    // 加载对应数据
    loadCurrentTabData();
};

function loadCurrentTabData() {
    switch(currentTab) {
        case 'rules':
            loadRules();
            break;
        case 'dictionary':
            loadDictionary();
            break;
        case 'users':
            loadUsers();
            loadOnlineUsers();
            // 定时刷新在线用户
            setInterval(loadOnlineUsers, 10000); // 每10秒刷新
            break;
        case 'monitoring':
            startMonitoring();
            break;
        case 'analytics':
            loadAnalytics();
            break;
        case 'logs':
            loadLogs();
            loadLogWarehouseFilter();
            break;
        case 'sandbox':
            // 沙箱页面不需要自动加载
            break;
        case 'version':
            loadVersions();
            break;
        case 'settings':
            // 设置页面不需要自动加载
            break;
    }
}

// ==================== 规则管理功能 ====================
let currentRuleType = 'all';
let ruleSearchKeyword = '';

async function loadRules() {
    try {
        const params = new URLSearchParams();
        if (currentRuleType !== 'all') {
            params.append('type', currentRuleType);
        }
        if (ruleSearchKeyword) {
            params.append('search', ruleSearchKeyword);
        }
        
        const response = await fetch(`/api/rules/list?${params.toString()}`, {
            credentials: 'same-origin'
        });
        
        if (response.status === 403) {
            await handleApiError(response, '加载规则失败：未授权访问');
            return;
        }
        
        const result = await response.json();
        
        if (result.success) {
            renderRulesTable(result.data);
        } else {
            showNotification('加载规则失败：' + result.message, 'error');
        }
    } catch (error) {
        showNotification('加载规则失败：' + error.message, 'error');
    }
}

function renderRulesTable(rules) {
    const tbody = document.getElementById('rulesTableBody');
    if (!tbody) return;
    
    tbody.innerHTML = '';
    
    if (rules.length === 0) {
        tbody.innerHTML = '<tr><td colspan="7" style="text-align: center; color: #999; padding: 30px;">暂无规则数据</td></tr>';
        return;
    }
    
    rules.forEach(rule => {
        const row = `
            <tr>
                <td>${rule.id}</td>
                <td>${rule.name}</td>
                <td>${getRuleTypeName(rule.type)}</td>
                <td>${rule.intent || rule.target || '-'}</td>
                <td title="${escapeHtml(rule.pattern || '')}" style="font-family:monospace;font-size:12px;max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(rule.pattern || '-')}</td>
                <td><span class="status-badge ${rule.enabled ? 'success' : 'secondary'}">${rule.enabled ? '启用' : '禁用'}</span></td>
                <td>
                    <button class="btn btn-sm" onclick="editRule(${rule.id}, '${rule.type}')">编辑</button>
                    <button class="btn btn-sm ${rule.enabled ? 'btn-warning' : 'btn-success'}" onclick="toggleRuleStatus(${rule.id}, '${rule.type}', ${rule.enabled})">${rule.enabled ? '禁用' : '启用'}</button>
                    <button class="btn btn-sm btn-danger" onclick="deleteRule(${rule.id}, '${rule.type}')">删除</button>
                </td>
            </tr>
        `;
        tbody.innerHTML += row;
    });
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function getRuleTypeName(type) {
    const types = {
        'intent': '意图规则',
        'slot': '槽位规则',
        'state': '状态转移规则'
    };
    return types[type] || type;
}

// 规则筛选
window.filterRules = function() {
    const typeFilter = document.getElementById('ruleTypeFilter');
    if (typeFilter) {
        currentRuleType = typeFilter.value;
    }
    loadRules();
};

// 规则搜索
window.searchRules = function() {
    const searchInput = document.getElementById('ruleSearchInput');
    if (searchInput) {
        ruleSearchKeyword = searchInput.value.trim();
    }
    loadRules();
};

// 新增规则
window.addRule = function() {
    const modal = document.createElement('div');
    modal.className = 'modal-overlay';
    modal.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;overflow-y:auto;';
    
    modal.innerHTML = `
        <div style="background:white;padding:30px;border-radius:12px;min-width:500px;max-width:600px;max-height:90vh;overflow-y:auto;">
            <h3 style="margin-bottom:20px;">新增规则</h3>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">规则类型 <span style="color:red;">*</span></label>
                <select id="addRuleType" onchange="updateRuleForm('add')" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                    <option value="intent">意图规则</option>
                    <option value="slot">槽位规则</option>
                    <option value="state">状态转移规则</option>
                </select>
            </div>
            <div id="addRuleForm">
                <!-- 动态生成表单 -->
            </div>
            <div style="display:flex;gap:10px;justify-content:flex-end;margin-top:20px;">
                <button onclick="this.closest('.modal-overlay').remove()" style="padding:10px 20px;border:1px solid #ddd;background:white;border-radius:6px;cursor:pointer;">取消</button>
                <button id="confirmAddRuleBtn" style="padding:10px 20px;border:none;background:#667eea;color:white;border-radius:6px;cursor:pointer;">确认创建</button>
            </div>
        </div>
    `;
    
    document.body.appendChild(modal);
    
    // 初始化表单
    updateRuleForm('add');
    
    // 点击遮罩关闭
    modal.addEventListener('click', function(e) {
        if (e.target === modal) {
            modal.remove();
        }
    });
    
    // 确认按钮事件
    modal.querySelector('#confirmAddRuleBtn').addEventListener('click', async function() {
        await submitAddRule(modal);
    });
};

// 更新规则表单
window.updateRuleForm = function(mode) {
    const typeSelect = document.getElementById(`${mode}RuleType`);
    const formContainer = document.getElementById(`${mode}RuleForm`);
    if (!typeSelect || !formContainer) return;
    
    const ruleType = typeSelect.value;
    
    let formHtml = '';
    
    if (ruleType === 'intent') {
        formHtml = `
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">规则名称 <span style="color:red;">*</span></label>
                <input type="text" id="${mode}RuleName" placeholder="请输入规则名称" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">意图类型 <span style="color:red;">*</span></label>
                <select id="${mode}RuleIntentType" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                    <option value="add">入库(add)</option>
                    <option value="delete">出库(delete)</option>
                    <option value="update">更新(update)</option>
                    <option value="query">查询(query)</option>
                    <option value="batch">批量(batch)</option>
                    <option value="move">移库(move)</option>
                    <option value="count">盘点(count)</option>
                </select>
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">匹配模式（正则表达式）<span style="color:red;">*</span></label>
                <textarea id="${mode}RulePattern" placeholder="请输入正则表达式，例如：(入库|入仓|添加)" rows="3" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;font-family:monospace;"></textarea>
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">优先级</label>
                <input type="number" id="${mode}RulePriority" value="100" min="1" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                <small style="color:#999;">数值越小优先级越高</small>
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">参数配置 (JSON格式)</label>
                <textarea id="${mode}RuleParameters" placeholder="{}" rows="2" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;font-family:monospace;">{}</textarea>
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:flex;align-items:center;gap:8px;">
                    <input type="checkbox" id="${mode}RuleEnabled" checked>
                    启用规则
                </label>
            </div>
        `;
    } else if (ruleType === 'slot') {
        formHtml = `
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">槽位名称 <span style="color:red;">*</span></label>
                <input type="text" id="${mode}RuleName" placeholder="例如：product, quantity, location" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">规则类型</label>
                <select id="${mode}RuleSlotType" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                    <option value="regex">正则表达式</option>
                    <option value="dictionary">词典匹配</option>
                    <option value="lookup">查表匹配</option>
                </select>
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">匹配模式（正则表达式）</label>
                <textarea id="${mode}RulePattern" placeholder="请输入正则表达式" rows="3" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;font-family:monospace;"></textarea>
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">验证规则 (JSON格式)</label>
                <textarea id="${mode}RuleValidation" placeholder="{}" rows="2" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;font-family:monospace;">{}</textarea>
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:flex;align-items:center;gap:8px;">
                    <input type="checkbox" id="${mode}RuleEnabled" checked>
                    启用规则
                </label>
            </div>
        `;
    } else if (ruleType === 'state') {
        formHtml = `
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">当前状态 <span style="color:red;">*</span></label>
                <input type="text" id="${mode}RuleCurrentState" placeholder="例如：IDLE, CONFIRMING" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">触发意图 <span style="color:red;">*</span></label>
                <input type="text" id="${mode}RuleIntent" placeholder="例如：add, delete, query" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">下一状态 <span style="color:red;">*</span></label>
                <input type="text" id="${mode}RuleNextState" placeholder="例如：CONFIRMING, EXECUTING" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">转移条件 (JSON格式)</label>
                <textarea id="${mode}RuleConditions" placeholder="{}" rows="2" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;font-family:monospace;">{}</textarea>
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">执行动作</label>
                <input type="text" id="${mode}RuleAction" placeholder="例如：execute_add" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">优先级</label>
                <input type="number" id="${mode}RulePriority" value="100" min="1" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:flex;align-items:center;gap:8px;">
                    <input type="checkbox" id="${mode}RuleEnabled" checked>
                    启用规则
                </label>
            </div>
        `;
    }
    
    formContainer.innerHTML = formHtml;
};

// 提交新增规则
async function submitAddRule(modal) {
    const ruleType = document.getElementById('addRuleType').value;
    
    const data = { type: ruleType };
    
    if (ruleType === 'intent') {
        data.name = document.getElementById('addRuleName').value.trim();
        data.intent_type = document.getElementById('addRuleIntentType').value;
        data.pattern = document.getElementById('addRulePattern').value.trim();
        data.priority = parseInt(document.getElementById('addRulePriority').value) || 100;
        data.enabled = document.getElementById('addRuleEnabled').checked;
        
        try {
            data.parameters = JSON.parse(document.getElementById('addRuleParameters').value || '{}');
        } catch (e) {
            showNotification('参数配置JSON格式错误', 'error');
            return;
        }
        
        if (!data.name || !data.intent_type || !data.pattern) {
            showNotification('请填写必填项', 'warning');
            return;
        }
    } else if (ruleType === 'slot') {
        data.name = document.getElementById('addRuleName').value.trim();
        data.rule_type = document.getElementById('addRuleSlotType').value;
        data.pattern = document.getElementById('addRulePattern').value.trim();
        data.enabled = document.getElementById('addRuleEnabled').checked;
        
        try {
            data.validation_rules = JSON.parse(document.getElementById('addRuleValidation').value || '{}');
        } catch (e) {
            showNotification('验证规则JSON格式错误', 'error');
            return;
        }
        
        if (!data.name) {
            showNotification('请填写槽位名称', 'warning');
            return;
        }
    } else if (ruleType === 'state') {
        data.current_state = document.getElementById('addRuleCurrentState').value.trim();
        data.intent = document.getElementById('addRuleIntent').value.trim();
        data.next_state = document.getElementById('addRuleNextState').value.trim();
        data.action = document.getElementById('addRuleAction').value.trim();
        data.priority = parseInt(document.getElementById('addRulePriority').value) || 100;
        data.enabled = document.getElementById('addRuleEnabled').checked;
        
        try {
            data.conditions = JSON.parse(document.getElementById('addRuleConditions').value || '{}');
        } catch (e) {
            showNotification('转移条件JSON格式错误', 'error');
            return;
        }
        
        if (!data.current_state || !data.intent || !data.next_state) {
            showNotification('请填写必填项', 'warning');
            return;
        }
    }
    
    try {
        const response = await fetch('/api/rules', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify(data)
        });
        const result = await response.json();
        
        if (result.success) {
            showNotification('规则创建成功', 'success');
            modal.remove();
            loadRules();
        } else {
            showNotification(result.message || '创建失败', 'error');
        }
    } catch (error) {
        showNotification('创建规则失败：' + error.message, 'error');
    }
}

// 编辑规则
window.editRule = async function(ruleId, ruleType) {
    try {
        // 获取规则详情
        const response = await fetch(`/api/rules/${ruleId}?type=${ruleType}`, {
            credentials: 'same-origin'
        });
        const result = await response.json();
        
        if (!result.success) {
            showNotification('获取规则信息失败', 'error');
            return;
        }
        
        const rule = result.data;
        const modal = document.createElement('div');
        modal.className = 'modal-overlay';
        modal.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;overflow-y:auto;';
        
        modal.innerHTML = `
            <div style="background:white;padding:30px;border-radius:12px;min-width:500px;max-width:600px;max-height:90vh;overflow-y:auto;">
                <h3 style="margin-bottom:20px;">编辑规则</h3>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">规则类型</label>
                    <input type="text" value="${getRuleTypeName(ruleType)}" disabled style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;background:#f5f5f5;">
                </div>
                <div id="editRuleForm">
                    <!-- 动态生成表单 -->
                </div>
                <div style="display:flex;gap:10px;justify-content:flex-end;margin-top:20px;">
                    <button onclick="this.closest('.modal-overlay').remove()" style="padding:10px 20px;border:1px solid #ddd;background:white;border-radius:6px;cursor:pointer;">取消</button>
                    <button id="testRuleBtn" style="padding:10px 20px;border:1px solid #667eea;background:#f0f4ff;color:#667eea;border-radius:6px;cursor:pointer;">🧪 测试规则</button>
                    <button id="confirmEditRuleBtn" style="padding:10px 20px;border:none;background:#667eea;color:white;border-radius:6px;cursor:pointer;">保存修改</button>
                </div>
            </div>
        `;
        
        document.body.appendChild(modal);
        
        // 根据规则类型生成表单并填充数据
        const formContainer = modal.querySelector('#editRuleForm');
        let formHtml = '';
        
        if (ruleType === 'intent') {
            formHtml = `
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">规则名称 <span style="color:red;">*</span></label>
                    <input type="text" id="editRuleName" value="${rule.name || ''}" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">意图类型 <span style="color:red;">*</span></label>
                    <select id="editRuleIntentType" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                        <option value="add" ${rule.intent_type === 'add' ? 'selected' : ''}>入库(add)</option>
                        <option value="delete" ${rule.intent_type === 'delete' ? 'selected' : ''}>出库(delete)</option>
                        <option value="update" ${rule.intent_type === 'update' ? 'selected' : ''}>更新(update)</option>
                        <option value="query" ${rule.intent_type === 'query' ? 'selected' : ''}>查询(query)</option>
                        <option value="batch" ${rule.intent_type === 'batch' ? 'selected' : ''}>批量(batch)</option>
                        <option value="move" ${rule.intent_type === 'move' ? 'selected' : ''}>移库(move)</option>
                        <option value="count" ${rule.intent_type === 'count' ? 'selected' : ''}>盘点(count)</option>
                    </select>
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">匹配模式（正则表达式）<span style="color:red;">*</span></label>
                    <textarea id="editRulePattern" rows="3" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;font-family:monospace;">${rule.pattern || ''}</textarea>
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">优先级</label>
                    <input type="number" id="editRulePriority" value="${rule.priority || 100}" min="1" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">参数配置 (JSON格式)</label>
                    <textarea id="editRuleParameters" rows="2" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;font-family:monospace;">${JSON.stringify(rule.parameters || {}, null, 2)}</textarea>
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:flex;align-items:center;gap:8px;">
                        <input type="checkbox" id="editRuleEnabled" ${rule.enabled ? 'checked' : ''}>
                        启用规则
                    </label>
                </div>
            `;
        } else if (ruleType === 'slot') {
            formHtml = `
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">槽位名称 <span style="color:red;">*</span></label>
                    <input type="text" id="editRuleName" value="${rule.name || ''}" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">规则类型</label>
                    <select id="editRuleSlotType" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                        <option value="regex" ${rule.rule_type === 'regex' ? 'selected' : ''}>正则表达式</option>
                        <option value="dictionary" ${rule.rule_type === 'dictionary' ? 'selected' : ''}>词典匹配</option>
                        <option value="lookup" ${rule.rule_type === 'lookup' ? 'selected' : ''}>查表匹配</option>
                    </select>
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">匹配模式</label>
                    <textarea id="editRulePattern" rows="3" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;font-family:monospace;">${rule.pattern || ''}</textarea>
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">验证规则 (JSON格式)</label>
                    <textarea id="editRuleValidation" rows="2" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;font-family:monospace;">${JSON.stringify(rule.validation_rules || {}, null, 2)}</textarea>
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:flex;align-items:center;gap:8px;">
                        <input type="checkbox" id="editRuleEnabled" ${rule.enabled ? 'checked' : ''}>
                        启用规则
                    </label>
                </div>
            `;
        } else if (ruleType === 'state') {
            formHtml = `
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">当前状态 <span style="color:red;">*</span></label>
                    <input type="text" id="editRuleCurrentState" value="${rule.current_state || ''}" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">触发意图 <span style="color:red;">*</span></label>
                    <input type="text" id="editRuleIntent" value="${rule.intent || ''}" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">下一状态 <span style="color:red;">*</span></label>
                    <input type="text" id="editRuleNextState" value="${rule.next_state || ''}" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">转移条件 (JSON格式)</label>
                    <textarea id="editRuleConditions" rows="2" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;font-family:monospace;">${JSON.stringify(rule.conditions || {}, null, 2)}</textarea>
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">执行动作</label>
                    <input type="text" id="editRuleAction" value="${rule.action || ''}" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">优先级</label>
                    <input type="number" id="editRulePriority" value="${rule.priority || 100}" min="1" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:flex;align-items:center;gap:8px;">
                        <input type="checkbox" id="editRuleEnabled" ${rule.enabled ? 'checked' : ''}>
                        启用规则
                    </label>
                </div>
            `;
        }
        
        formContainer.innerHTML = formHtml;
        
        // 添加测试面板（隐藏）
        const testPanel = document.createElement('div');
        testPanel.id = 'ruleTestPanel';
        testPanel.style.cssText = 'margin-top:20px;padding:20px;background:#f8f9fa;border-radius:8px;display:none;';
        testPanel.innerHTML = `
            <h4 style="margin-bottom:15px;color:#333;">🧪 规则测试</h4>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">测试文本</label>
                <div style="display:flex;gap:10px;">
                    <input type="text" id="testRuleInput" placeholder="输入测试文本..." style="flex:1;padding:10px;border:1px solid #ddd;border-radius:6px;">
                    <button id="runTestBtn" style="padding:10px 20px;border:none;background:#28a745;color:white;border-radius:6px;cursor:pointer;white-space:nowrap;">运行测试</button>
                </div>
            </div>
            <div id="testResultArea" style="display:none;padding:15px;background:white;border-radius:6px;border:1px solid #e0e0e0;">
                <!-- 测试结果将显示在这里 -->
            </div>
        `;
        formContainer.parentNode.insertBefore(testPanel, formContainer.nextSibling);
        
        // 测试按钮事件
        modal.querySelector('#testRuleBtn').addEventListener('click', function() {
            const panel = modal.querySelector('#ruleTestPanel');
            if (panel.style.display === 'none') {
                panel.style.display = 'block';
                this.textContent = '🧪 隐藏测试';
            } else {
                panel.style.display = 'none';
                this.textContent = '🧪 测试规则';
            }
        });
        
        // 运行测试按钮事件
        modal.querySelector('#runTestBtn').addEventListener('click', async function() {
            const testText = modal.querySelector('#testRuleInput').value.trim();
            if (!testText) {
                showNotification('请输入测试文本', 'warning');
                return;
            }
            await runRuleTest(modal, ruleId, ruleType, testText);
        });
        
        // 点击遮罩关闭
        modal.addEventListener('click', function(e) {
            if (e.target === modal) {
                modal.remove();
            }
        });
        
        // 保存按钮事件
        modal.querySelector('#confirmEditRuleBtn').addEventListener('click', async function() {
            await submitEditRule(modal, ruleId, ruleType);
        });
    } catch (error) {
        showNotification('获取规则信息失败：' + error.message, 'error');
    }
};

// 提交编辑规则
async function submitEditRule(modal, ruleId, ruleType) {
    const data = { type: ruleType };
    
    if (ruleType === 'intent') {
        data.name = document.getElementById('editRuleName').value.trim();
        data.intent_type = document.getElementById('editRuleIntentType').value;
        data.pattern = document.getElementById('editRulePattern').value.trim();
        data.priority = parseInt(document.getElementById('editRulePriority').value) || 100;
        data.enabled = document.getElementById('editRuleEnabled').checked;
        
        try {
            data.parameters = JSON.parse(document.getElementById('editRuleParameters').value || '{}');
        } catch (e) {
            showNotification('参数配置JSON格式错误', 'error');
            return;
        }
        
        if (!data.name || !data.intent_type || !data.pattern) {
            showNotification('请填写必填项', 'warning');
            return;
        }
    } else if (ruleType === 'slot') {
        data.name = document.getElementById('editRuleName').value.trim();
        data.rule_type = document.getElementById('editRuleSlotType').value;
        data.pattern = document.getElementById('editRulePattern').value.trim();
        data.enabled = document.getElementById('editRuleEnabled').checked;
        
        try {
            data.validation_rules = JSON.parse(document.getElementById('editRuleValidation').value || '{}');
        } catch (e) {
            showNotification('验证规则JSON格式错误', 'error');
            return;
        }
        
        if (!data.name) {
            showNotification('请填写槽位名称', 'warning');
            return;
        }
    } else if (ruleType === 'state') {
        data.current_state = document.getElementById('editRuleCurrentState').value.trim();
        data.intent = document.getElementById('editRuleIntent').value.trim();
        data.next_state = document.getElementById('editRuleNextState').value.trim();
        data.action = document.getElementById('editRuleAction').value.trim();
        data.priority = parseInt(document.getElementById('editRulePriority').value) || 100;
        data.enabled = document.getElementById('editRuleEnabled').checked;
        
        try {
            data.conditions = JSON.parse(document.getElementById('editRuleConditions').value || '{}');
        } catch (e) {
            showNotification('转移条件JSON格式错误', 'error');
            return;
        }
        
        if (!data.current_state || !data.intent || !data.next_state) {
            showNotification('请填写必填项', 'warning');
            return;
        }
    }
    
    try {
        const response = await fetch(`/api/rules/${ruleId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify(data)
        });
        const result = await response.json();
        
        if (result.success) {
            showNotification('规则更新成功', 'success');
            modal.remove();
            loadRules();
        } else {
            showNotification(result.message || '更新失败', 'error');
        }
    } catch (error) {
        showNotification('更新规则失败：' + error.message, 'error');
    }
}

// 测试规则匹配
async function runRuleTest(modal, ruleId, ruleType, testText) {
    const resultArea = modal.querySelector('#testResultArea');
    const runTestBtn = modal.querySelector('#runTestBtn');
    
    // 显示加载中
    runTestBtn.disabled = true;
    runTestBtn.textContent = '测试中...';
    resultArea.style.display = 'block';
    resultArea.innerHTML = '<div style="text-align:center;color:#666;">⏳ 正在测试...</div>';
    
    try {
        const response = await fetch(`/api/rules/${ruleId}/test`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({
                type: ruleType,
                test_text: testText
            })
        });
        
        const result = await response.json();
        
        if (!result.success) {
            resultArea.innerHTML = `
                <div style="color:#dc3545;padding:10px;background:#fff5f5;border-radius:4px;">
                    ❌ 测试失败：${result.message}
                </div>
            `;
            return;
        }
        
        const data = result.data;
        
        // 构建测试结果显示
        let html = '';
        
        // 匹配状态
        if (data.matched) {
            html += `<div style="padding:12px;background:#d4edda;border-radius:6px;margin-bottom:15px;border-left:4px solid #28a745;">
                <strong style="color:#155724;">✅ 匹配成功</strong>
                <div style="margin-top:8px;color:#155724;">置信度：${(data.confidence * 100).toFixed(1)}%</div>
            </div>`;
        } else {
            html += `<div style="padding:12px;background:#f8d7da;border-radius:6px;margin-bottom:15px;border-left:4px solid #dc3545;">
                <strong style="color:#721c24;">❌ 未匹配</strong>
                <div style="margin-top:8px;color:#721c24;">置信度：${(data.confidence * 100).toFixed(1)}%</div>
            </div>`;
        }
        
        // 详细信息
        html += '<div style="background:#f8f9fa;padding:12px;border-radius:6px;">';
        html += '<div style="margin-bottom:10px;"><strong>📋 规则信息：</strong></div>';
        html += '<div style="padding-left:15px;line-height:1.8;">';
        
        if (ruleType === 'intent') {
            html += `<div>意图类型：<code style="background:#e9ecef;padding:2px 6px;border-radius:3px;">${data.intent_type}</code></div>`;
            html += `<div>优先级：${data.priority}</div>`;
            html += `<div>状态：${data.enabled ? '<span style="color:#28a745;">启用</span>' : '<span style="color:#dc3545;">禁用</span>'}</div>`;
        } else if (ruleType === 'slot') {
            html += `<div>槽位名称：<code style="background:#e9ecef;padding:2px 6px;border-radius:3px;">${data.slot_name}</code></div>`;
            html += `<div>槽位类型：${data.slot_type}</div>`;
            html += `<div>状态：${data.enabled ? '<span style="color:#28a745;">启用</span>' : '<span style="color:#dc3545;">禁用</span>'}</div>`;
        } else if (ruleType === 'state') {
            html += `<div>当前状态：<code style="background:#e9ecef;padding:2px 6px;border-radius:3px;">${data.current_state}</code></div>`;
            html += `<div>触发意图：<code style="background:#e9ecef;padding:2px 6px;border-radius:3px;">${data.intent}</code></div>`;
            html += `<div>下一状态：<code style="background:#e9ecef;padding:2px 6px;border-radius:3px;">${data.next_state}</code></div>`;
            html += `<div>状态：${data.enabled ? '<span style="color:#28a745;">启用</span>' : '<span style="color:#dc3545;">禁用</span>'}</div>`;
        }
        
        html += '</div></div>';
        
        // 匹配详情
        if (data.matched && data.details) {
            html += '<div style="margin-top:15px;background:#f8f9fa;padding:12px;border-radius:6px;">';
            html += '<div style="margin-bottom:10px;"><strong>🔍 匹配详情：</strong></div>';
            
            if (data.details.match_text) {
                html += `<div style="padding-left:15px;line-height:1.8;">`;
                html += `<div>匹配文本：<code style="background:#e9ecef;padding:2px 6px;border-radius:3px;font-weight:bold;">${escapeHtml(data.details.match_text)}</code></div>`;
                html += `<div>匹配位置：${data.details.match_start} - ${data.details.match_end}</div>`;
                
                if (data.details.groups && data.details.groups.length > 0) {
                    html += '<div style="margin-top:8px;">捕获组：</div>';
                    html += '<div style="padding-left:15px;">';
                    data.details.groups.forEach((group, index) => {
                        html += `<div style="margin-bottom:4px;">组${index + 1}：<code style="background:#e9ecef;padding:2px 6px;border-radius:3px;">${escapeHtml(group || '(空)')}</code></div>`;
                    });
                    html += '</div>';
                }
                
                html += '</div>';
            } else if (data.details.message) {
                html += `<div style="padding-left:15px;color:#666;">${data.details.message}</div>`;
            }
            
            html += '</div>';
        }
        
        // 错误信息
        if (data.error) {
            html += `<div style="margin-top:15px;padding:12px;background:#fff3cd;border-radius:6px;border-left:4px solid #ffc107;">
                <strong style="color:#856404;">⚠️ 错误：</strong>
                <div style="margin-top:5px;color:#856404;">${data.error}</div>
            </div>`;
        }
        
        resultArea.innerHTML = html;
        
    } catch (error) {
        resultArea.innerHTML = `
            <div style="color:#dc3545;padding:10px;background:#fff5f5;border-radius:4px;">
                ❌ 测试请求失败：${error.message}
            </div>
        `;
    } finally {
        runTestBtn.disabled = false;
        runTestBtn.textContent = '运行测试';
    }
}

// 切换规则状态
window.toggleRuleStatus = async function(ruleId, ruleType, currentEnabled) {
    const action = currentEnabled ? '禁用' : '启用';
    
    if (!confirm(`确定要${action}该规则吗？`)) {
        return;
    }
    
    try {
        const response = await fetch(`/api/rules/${ruleId}/toggle`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({ type: ruleType })
        });
        const result = await response.json();
        
        if (result.success) {
            showNotification(result.message, 'success');
            loadRules();
        } else {
            showNotification(result.message || '操作失败', 'error');
        }
    } catch (error) {
        showNotification('操作失败：' + error.message, 'error');
    }
};

// 删除规则
window.deleteRule = async function(ruleId, ruleType) {
    if (!confirm('确定要删除此规则吗？此操作不可恢复。')) {
        return;
    }
    
    try {
        const response = await fetch(`/api/rules/${ruleId}?type=${ruleType}`, {
            method: 'DELETE',
            credentials: 'same-origin'
        });
        const result = await response.json();
        
        if (result.success) {
            showNotification('规则删除成功', 'success');
            loadRules();
        } else {
            showNotification(result.message || '删除失败', 'error');
        }
    } catch (error) {
        showNotification('删除规则失败：' + error.message, 'error');
    }
};

// ==================== 词典管理功能 ====================
let currentDictionaryType = 'all';
let dictionarySearchKeyword = '';

async function loadDictionary() {
    try {
        const params = new URLSearchParams();
        if (currentDictionaryType !== 'all') {
            params.append('type', currentDictionaryType);
        } else {
            params.append('type', 'all');
        }
        if (dictionarySearchKeyword) {
            params.append('search', dictionarySearchKeyword);
        }
        
        const response = await fetch(`/api/dictionary/list?${params.toString()}`, {
            credentials: 'same-origin'
        });
        
        if (response.status === 403) {
            await handleApiError(response, '加载词典失败：未授权访问');
            return;
        }
        
        const result = await response.json();
        
        if (result.success) {
            renderDictionaryTable(result.data);
        } else {
            showNotification('加载词典失败：' + result.message, 'error');
        }
    } catch (error) {
        showNotification('加载词典失败：' + error.message, 'error');
    }
}

function renderDictionaryTable(items) {
    const tbody = document.getElementById('dictionaryTableBody');
    if (!tbody) return;
    
    tbody.innerHTML = '';
    
    if (items.length === 0) {
        tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; color: #999; padding: 30px;">暂无词典数据</td></tr>';
        return;
    }
    
    const typeNames = {
        'product': '商品词典',
        'location': '库位词典',
        'unit': '单位词典',
        'action': '操作词典',
        'category': '分类词典'
    };
    
    items.forEach(item => {
        const synonyms = item.synonyms && item.synonyms !== '-' ? item.synonyms : '-';
        const synonymsDisplay = synonyms.length > 30 ? synonyms.substring(0, 30) + '...' : synonyms;
        const row = `
            <tr>
                <td>${item.id}</td>
                <td>${item.word || item.name}</td>
                <td>${typeNames[item.dictionary_type || item.type] || item.type}</td>
                <td title="${escapeHtml(synonyms)}">${escapeHtml(synonymsDisplay)}</td>
                <td>${item.pinyin || '-'}</td>
                <td>${item.category || '-'}</td>
                <td><span class="status-badge ${item.enabled ? 'success' : 'secondary'}">${item.enabled ? '启用' : '禁用'}</span></td>
                <td>
                    <button class="btn btn-sm" onclick="editDictionaryItem(${item.id})">编辑</button>
                    <button class="btn btn-sm ${item.enabled ? 'btn-warning' : 'btn-success'}" onclick="toggleDictionaryStatus(${item.id}, ${item.enabled})">${item.enabled ? '禁用' : '启用'}</button>
                    <button class="btn btn-sm btn-danger" onclick="deleteDictionaryItem(${item.id})">删除</button>
                </td>
            </tr>
        `;
        tbody.innerHTML += row;
    });
}

// 词典类型筛选
window.filterDictionary = function() {
    const typeFilter = document.getElementById('dictionaryTypeFilter');
    if (typeFilter) {
        currentDictionaryType = typeFilter.value;
    }
    loadDictionary();
};

// 词典搜索
window.searchDictionary = function() {
    const searchInput = document.getElementById('dictionarySearchInput');
    if (searchInput) {
        dictionarySearchKeyword = searchInput.value.trim();
    }
    loadDictionary();
};

// 新增词典条目
window.addDictionaryItem = function() {
    const modal = document.createElement('div');
    modal.className = 'modal-overlay';
    modal.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;overflow-y:auto;';
    
    modal.innerHTML = `
        <div style="background:white;padding:30px;border-radius:12px;min-width:500px;max-width:600px;max-height:90vh;overflow-y:auto;">
            <h3 style="margin-bottom:20px;">新增词典条目</h3>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">词条名称 <span style="color:red;">*</span></label>
                <input type="text" id="addDictWord" placeholder="请输入词条名称" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">词典类型 <span style="color:red;">*</span></label>
                <select id="addDictType" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                    <option value="product">商品词典</option>
                    <option value="location">库位词典</option>
                    <option value="unit">单位词典</option>
                    <option value="action">操作词典</option>
                    <option value="category">分类词典</option>
                </select>
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">同义词</label>
                <textarea id="addDictSynonyms" placeholder="输入同义词，用逗号或换行分隔，例如：可乐,可口可乐,百事可乐" rows="3" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;"></textarea>
                <small style="color:#999;">多个同义词用逗号、分号或换行分隔</small>
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">拼音缩写</label>
                <input type="text" id="addDictPinyin" placeholder="例如：kl（可乐的拼音首字母）" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">分类标签</label>
                <input type="text" id="addDictCategory" placeholder="例如：饮料、食品" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">描述说明</label>
                <textarea id="addDictDescription" placeholder="词条的详细说明" rows="2" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;"></textarea>
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">优先级</label>
                <input type="number" id="addDictPriority" value="100" min="1" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                <small style="color:#999;">数值越小优先级越高</small>
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:flex;align-items:center;gap:8px;">
                    <input type="checkbox" id="addDictEnabled" checked>
                    启用词条
                </label>
            </div>
            <div style="display:flex;gap:10px;justify-content:flex-end;margin-top:20px;">
                <button onclick="this.closest('.modal-overlay').remove()" style="padding:10px 20px;border:1px solid #ddd;background:white;border-radius:6px;cursor:pointer;">取消</button>
                <button id="confirmAddDictBtn" style="padding:10px 20px;border:none;background:#667eea;color:white;border-radius:6px;cursor:pointer;">确认创建</button>
            </div>
        </div>
    `;
    
    document.body.appendChild(modal);
    
    // 点击遮罩关闭
    modal.addEventListener('click', function(e) {
        if (e.target === modal) {
            modal.remove();
        }
    });
    
    // 确认按钮事件
    modal.querySelector('#confirmAddDictBtn').addEventListener('click', async function() {
        await submitAddDictionary(modal);
    });
};

// 提交新增词典
async function submitAddDictionary(modal) {
    const word = document.getElementById('addDictWord').value.trim();
    const dictionary_type = document.getElementById('addDictType').value;
    const synonyms = document.getElementById('addDictSynonyms').value.trim();
    const pinyin = document.getElementById('addDictPinyin').value.trim();
    const category = document.getElementById('addDictCategory').value.trim();
    const description = document.getElementById('addDictDescription').value.trim();
    const priority = parseInt(document.getElementById('addDictPriority').value) || 100;
    const enabled = document.getElementById('addDictEnabled').checked;
    
    // 验证
    if (!word) {
        showNotification('请输入词条名称', 'warning');
        return;
    }
    
    try {
        const response = await fetch('/api/dictionary', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({
                word: word,
                dictionary_type: dictionary_type,
                synonyms: synonyms,
                pinyin: pinyin,
                category: category,
                description: description,
                priority: priority,
                enabled: enabled
            })
        });
        const result = await response.json();
        
        if (result.success) {
            showNotification('词条创建成功', 'success');
            modal.remove();
            loadDictionary();
        } else {
            showNotification(result.message || '创建失败', 'error');
        }
    } catch (error) {
        showNotification('创建词条失败：' + error.message, 'error');
    }
}

// 编辑词典条目
window.editDictionaryItem = async function(itemId) {
    try {
        // 获取词条详情
        const response = await fetch(`/api/dictionary/${itemId}`, {
            credentials: 'same-origin'
        });
        const result = await response.json();
        
        if (!result.success) {
            showNotification('获取词条信息失败', 'error');
            return;
        }
        
        const entry = result.data;
        const modal = document.createElement('div');
        modal.className = 'modal-overlay';
        modal.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;overflow-y:auto;';
        
        modal.innerHTML = `
            <div style="background:white;padding:30px;border-radius:12px;min-width:500px;max-width:600px;max-height:90vh;overflow-y:auto;">
                <h3 style="margin-bottom:20px;">编辑词典条目</h3>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">词条ID</label>
                    <input type="text" value="${entry.id}" disabled style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;background:#f5f5f5;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">词条名称 <span style="color:red;">*</span></label>
                    <input type="text" id="editDictWord" value="${entry.word || ''}" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">词典类型</label>
                    <select id="editDictType" disabled style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;background:#f5f5f5;">
                        <option value="product" ${entry.dictionary_type === 'product' ? 'selected' : ''}>商品词典</option>
                        <option value="location" ${entry.dictionary_type === 'location' ? 'selected' : ''}>库位词典</option>
                        <option value="unit" ${entry.dictionary_type === 'unit' ? 'selected' : ''}>单位词典</option>
                        <option value="action" ${entry.dictionary_type === 'action' ? 'selected' : ''}>操作词典</option>
                        <option value="category" ${entry.dictionary_type === 'category' ? 'selected' : ''}>分类词典</option>
                    </select>
                    <small style="color:#999;">词典类型不可修改</small>
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">同义词</label>
                    <textarea id="editDictSynonyms" rows="3" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">${entry.synonyms || ''}</textarea>
                    <small style="color:#999;">多个同义词用逗号、分号或换行分隔</small>
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">拼音缩写</label>
                    <input type="text" id="editDictPinyin" value="${entry.pinyin || ''}" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">分类标签</label>
                    <input type="text" id="editDictCategory" value="${entry.category || ''}" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">描述说明</label>
                    <textarea id="editDictDescription" rows="2" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">${entry.description || ''}</textarea>
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">优先级</label>
                    <input type="number" id="editDictPriority" value="${entry.priority || 100}" min="1" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:flex;align-items:center;gap:8px;">
                        <input type="checkbox" id="editDictEnabled" ${entry.enabled ? 'checked' : ''}>
                        启用词条
                    </label>
                </div>
                <div style="display:flex;gap:10px;justify-content:flex-end;margin-top:20px;">
                    <button onclick="this.closest('.modal-overlay').remove()" style="padding:10px 20px;border:1px solid #ddd;background:white;border-radius:6px;cursor:pointer;">取消</button>
                    <button id="confirmEditDictBtn" style="padding:10px 20px;border:none;background:#667eea;color:white;border-radius:6px;cursor:pointer;">保存修改</button>
                </div>
            </div>
        `;
        
        document.body.appendChild(modal);
        
        // 点击遮罩关闭
        modal.addEventListener('click', function(e) {
            if (e.target === modal) {
                modal.remove();
            }
        });
        
        // 保存按钮事件
        modal.querySelector('#confirmEditDictBtn').addEventListener('click', async function() {
            await submitEditDictionary(modal, itemId);
        });
    } catch (error) {
        showNotification('获取词条信息失败：' + error.message, 'error');
    }
};

// 提交编辑词典
async function submitEditDictionary(modal, entryId) {
    const word = document.getElementById('editDictWord').value.trim();
    const synonyms = document.getElementById('editDictSynonyms').value.trim();
    const pinyin = document.getElementById('editDictPinyin').value.trim();
    const category = document.getElementById('editDictCategory').value.trim();
    const description = document.getElementById('editDictDescription').value.trim();
    const priority = parseInt(document.getElementById('editDictPriority').value) || 100;
    const enabled = document.getElementById('editDictEnabled').checked;
    
    if (!word) {
        showNotification('词条名称不能为空', 'warning');
        return;
    }
    
    try {
        const response = await fetch(`/api/dictionary/${entryId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({
                word: word,
                synonyms: synonyms,
                pinyin: pinyin,
                category: category,
                description: description,
                priority: priority,
                enabled: enabled
            })
        });
        const result = await response.json();
        
        if (result.success) {
            showNotification('词条更新成功', 'success');
            modal.remove();
            loadDictionary();
        } else {
            showNotification(result.message || '更新失败', 'error');
        }
    } catch (error) {
        showNotification('更新词条失败：' + error.message, 'error');
    }
}

// 切换词典状态
window.toggleDictionaryStatus = async function(entryId, currentEnabled) {
    const action = currentEnabled ? '禁用' : '启用';
    
    if (!confirm(`确定要${action}该词条吗？${currentEnabled ? '禁用后该词条将不会参与NLU识别。' : ''}`)) {
        return;
    }
    
    try {
        const response = await fetch(`/api/dictionary/${entryId}/toggle`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin'
        });
        const result = await response.json();
        
        if (result.success) {
            showNotification(result.message, 'success');
            loadDictionary();
        } else {
            showNotification(result.message || '操作失败', 'error');
        }
    } catch (error) {
        showNotification('操作失败：' + error.message, 'error');
    }
};

// 删除词典条目
window.deleteDictionaryItem = async function(itemId) {
    if (!confirm('确定要删除此词条吗？此操作不可恢复。')) {
        return;
    }
    
    try {
        const response = await fetch(`/api/dictionary/${itemId}`, {
            method: 'DELETE',
            credentials: 'same-origin'
        });
        const result = await response.json();
        
        if (result.success) {
            showNotification('词条删除成功', 'success');
            loadDictionary();
        } else {
            showNotification(result.message || '删除失败', 'error');
        }
    } catch (error) {
        showNotification('删除词条失败：' + error.message, 'error');
    }
};

// ==================== 用户管理功能 ====================
async function loadUsers() {
    try {
        // 显示加载状态
        const tbody = document.getElementById('usersTableBody');
        if (tbody) {
            tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; padding: 20px; color: #999;">正在加载用户数据...</td></tr>';
        }
        
        const response = await fetch('/api/users/list', {
            credentials: 'same-origin'
        });
        
        if (response.status === 403) {
            await handleApiError(response, '加载用户列表失败：未授权访问');
            return;
        }
        
        const result = await response.json();
        
        if (result.success) {
            renderUsersTable(result.data);
            // 更新最后刷新时间
            updateLastRefreshTime('usersLastRefreshTime');
            showNotification('用户列表已刷新', 'success');
        } else {
            showNotification('加载用户列表失败：' + result.message, 'error');
            if (tbody) {
                tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; padding: 20px; color: #e74c3c;">加载失败：' + (result.message || '未知错误') + '</td></tr>';
            }
        }
    } catch (error) {
        showNotification('加载用户列表失败：' + error.message, 'error');
        const tbody = document.getElementById('usersTableBody');
        if (tbody) {
            tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; padding: 20px; color: #e74c3c;">加载失败：' + error.message + '</td></tr>';
        }
    }
}

// 更新最后刷新时间
function updateLastRefreshTime(elementId) {
    const now = new Date();
    const timeStr = now.toLocaleString('zh-CN', { 
        month: '2-digit', 
        day: '2-digit', 
        hour: '2-digit', 
        minute: '2-digit',
        second: '2-digit'
    });
    
    // 更新底部状态栏的最后更新时间
    const lastUpdateEl = document.getElementById('lastUpdate');
    if (lastUpdateEl) {
        lastUpdateEl.textContent = timeStr;
    }
}

function renderUsersTable(users) {
    const tbody = document.getElementById('usersTableBody');
    if (!tbody) return;
    
    tbody.innerHTML = '';
    
    users.forEach(user => {
        const statusClass = user.status === 'active' ? 'success' : 'warning';
        const statusText = user.status === 'active' ? '正常' : '冻结';
        
        // 在线状态显示
        const isOnline = user.is_online;
        const onlineIndicator = isOnline 
            ? '<span class="online-indicator online" title="在线"></span><span class="online-text">在线</span>'
            : '<span class="online-indicator offline" title="离线"></span><span class="online-text offline-text">离线</span>';
        
        // 仓库显示优化：使用标签样式
        let warehouseDisplay = '-';
        if (user.warehouse_names && user.warehouse_names.length > 0) {
            if (user.warehouse_count <= 2) {
                // 仓库数量少时，显示所有标签
                warehouseDisplay = user.warehouse_names.map(name => 
                    `<span style="display:inline-block;background:#e8f4fd;color:#0066cc;padding:2px 8px;border-radius:4px;margin:2px;font-size:12px;">${name}</span>`
                ).join(' ');
            } else {
                // 仓库数量多时，显示前2个+更多标签
                const visibleNames = user.warehouse_names.slice(0, 2);
                warehouseDisplay = visibleNames.map(name => 
                    `<span style="display:inline-block;background:#e8f4fd;color:#0066cc;padding:2px 8px;border-radius:4px;margin:2px;font-size:12px;">${name}</span>`
                ).join(' ') + `<span style="display:inline-block;background:#f0f0f0;color:#666;padding:2px 8px;border-radius:4px;margin:2px;font-size:12px;">+${user.warehouse_count - 2}个</span>`;
            }
        }
        
        const row = `
            <tr>
                <td>${user.id}</td>
                <td>${user.username}</td>
                <td>${user.full_name || '-'}</td>
                <td>${getRoleName(user.role)}</td>
                <td title="${user.warehouse_names && user.warehouse_names.length > 0 ? '负责仓库：' + user.warehouse_names.join('、') : '暂无负责的仓库'}">${warehouseDisplay}</td>
                <td><span class="status-badge ${statusClass}">${statusText}</span></td>
                <td>${onlineIndicator}</td>
                <td>
                    <button class="btn btn-sm" onclick="editUser(${user.id})">编辑</button>
                    ${user.status === 'active' 
                        ? `<button class="btn btn-sm btn-warning" onclick="freezeUser(${user.id})">冻结</button>` 
                        : `<button class="btn btn-sm btn-success" onclick="unfreezeUser(${user.id})">解冻</button>`
                    }
                    <button class="btn btn-sm btn-danger" onclick="deleteUser(${user.id})">注销</button>
                </td>
            </tr>
        `;
        tbody.innerHTML += row;
    });
}

function getRoleName(role) {
    const roles = {
        'ROLE_ADMIN': '管理员',
        'ROLE_WAREHOUSE_OPERATOR': '仓管员',
        'admin': '管理员',
        'operator': '仓管员'
    };
    return roles[role] || role;
}

// 加载在线用户列表
async function loadOnlineUsers() {
    try {
        // 先检查会话状态
        const sessionValid = await checkSessionStatus();
        if (!sessionValid) {
            return;
        }
        
        const response = await fetch('/api/online/status', {
            credentials: 'same-origin'
        });
        
        if (response.status === 403) {
            await handleApiError(response, '加载在线用户失败：未授权访问');
            return;
        }
        
        const result = await response.json();
        
        if (result.success) {
            renderOnlineUsers(result.data);
            // 更新底部状态栏
            updateStatusBar(result.data);
        }
    } catch (error) {
        console.error('[在线用户] 加载失败:', error);
    }
}

// 心跳机制保持会话活跃
function startHeartbeat() {
    // 每分钟发送一次心跳
    setInterval(async () => {
        try {
            const response = await fetch('/api/online/heartbeat', {
                method: 'POST',
                credentials: 'same-origin',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ activity: 'active' })
            });
            
            if (response.status === 401) {
                // 会话已过期，尝试检查状态
                const isValid = await checkSessionStatus();
                if (!isValid) {
                    console.log('[心跳] 会话已过期，停止心跳');
                }
            }
        } catch (e) {
            // 静默处理网络错误
        }
    }, 60000);
}

// 启动会话状态检查
function startSessionCheck() {
    // 每30秒检查一次会话状态
    setInterval(async () => {
        const isValid = await checkSessionStatus();
        if (!isValid) {
            console.log('[会话检查] 会话已过期');
        }
    }, 30000);
}

// 保存上一次的在线用户数据，用于比较
let lastOnlineUsersData = null;

// 渲染在线用户列表
function renderOnlineUsers(data) {
    const container = document.getElementById('onlineUsersList');
    const countEl = document.getElementById('onlineUsersCount');
    
    if (!container) return;
    
    // 比较新数据和上次数据，如果相同则不更新（避免闪烁）
    const currentDataStr = JSON.stringify(data);
    if (lastOnlineUsersData === currentDataStr) {
        return; // 数据没有变化，跳过渲染
    }
    lastOnlineUsersData = currentDataStr;
    
    // 更新计数（只在变化时更新）
    if (countEl) {
        const newText = `${data.total} 人在线`;
        if (countEl.textContent !== newText) {
            countEl.textContent = newText;
        }
        const newBg = data.total > 0 ? '#27ae60' : '#95a5a6';
        if (countEl.style.background !== newBg) {
            countEl.style.background = newBg;
        }
    }
    
    // 获取用户列表
    const users = data.users || [];
    
    if (users.length === 0) {
        container.innerHTML = '<div style="padding: 20px; text-align: center; color: #999; width: 100%;">暂无在线用户</div>';
        return;
    }
    
    // 渲染用户卡片
    container.innerHTML = users.map(user => {
        // 角色颜色
        let roleColor = '#3498db'; // 默认蓝色
        let roleBgColor = '#ebf5fb';
        if (user.role === 'ROLE_ADMIN' || user.role === 'admin') {
            roleColor = '#9b59b6'; // 管理员紫色
            roleBgColor = '#f5eef8';
        } else if (user.role === 'ROLE_OPERATOR' || user.role === 'operator') {
            roleColor = '#27ae60'; // 仓管员绿色
            roleBgColor = '#eafaf1';
        }
        
        // 当前活动
        const activity = user.current_activity || '空闲中';
        
        return `
            <div class="online-user-card" style="
                background: white;
                border-radius: 8px;
                padding: 12px 16px;
                display: flex;
                align-items: center;
                gap: 12px;
                box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                min-width: 200px;
            ">
                <div class="user-avatar" style="
                    width: 40px;
                    height: 40px;
                    border-radius: 50%;
                    background: ${roleBgColor};
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    color: ${roleColor};
                    font-weight: bold;
                    font-size: 16px;
                ">
                    ${(user.full_name || user.username).charAt(0).toUpperCase()}
                </div>
                <div class="user-info">
                    <div class="user-name" style="font-weight: 500; color: #2c3e50;">
                        ${user.full_name || user.username}
                        <span class="online-dot" style="
                            display: inline-block;
                            width: 8px;
                            height: 8px;
                            background: #27ae60;
                            border-radius: 50%;
                            margin-left: 6px;
                        "></span>
                    </div>
                    <div class="user-meta" style="font-size: 12px; color: #7f8c8d;">
                        <span style="color: ${roleColor};">${user.role_display}</span>
                        ${user.warehouse_name ? `<span style="margin-left: 8px;">• ${user.warehouse_name}</span>` : ''}
                    </div>
                    <div class="user-activity" style="font-size: 11px; color: #95a5a6; margin-top: 2px;">
                        ${activity} · 在线 ${user.online_duration_display}
                    </div>
                </div>
            </div>
        `;
    }).join('');
}

// 更新底部状态栏
function updateStatusBar(data) {
    const onlineUsersEl = document.getElementById('onlineUsers');
    if (onlineUsersEl) {
        onlineUsersEl.textContent = `${data.total} 人在线`;
    }
    
    const lastUpdateEl = document.getElementById('lastUpdate');
    if (lastUpdateEl) {
        lastUpdateEl.textContent = new Date().toLocaleTimeString('zh-CN');
    }
}

// 新增用户
window.addUser = function() {
    const modal = document.createElement('div');
    modal.className = 'modal-overlay';
    modal.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;';
    
    modal.innerHTML = `
        <div style="background:white;padding:30px;border-radius:12px;min-width:450px;max-width:500px;">
            <h3 style="margin-bottom:20px;">新增用户</h3>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">用户名 <span style="color:red;">*</span></label>
                <input type="text" id="addUserUsername" placeholder="请输入用户名" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">姓名</label>
                <input type="text" id="addUserFullName" placeholder="请输入姓名" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">密码 <span style="color:red;">*</span></label>
                <input type="password" id="addUserPassword" placeholder="请输入密码（至少4位）" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">确认密码 <span style="color:red;">*</span></label>
                <input type="password" id="addUserPasswordConfirm" placeholder="请再次输入密码" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="display:flex;gap:10px;justify-content:flex-end;margin-top:20px;">
                <button onclick="this.closest('.modal-overlay').remove()" style="padding:10px 20px;border:1px solid #ddd;background:white;border-radius:6px;cursor:pointer;">取消</button>
                <button id="confirmAddUserBtn" style="padding:10px 20px;border:none;background:#667eea;color:white;border-radius:6px;cursor:pointer;">确认创建</button>
            </div>
        </div>
    `;
    
    document.body.appendChild(modal);
    
    // 点击遮罩关闭
    modal.addEventListener('click', function(e) {
        if (e.target === modal) {
            modal.remove();
        }
    });
    
    // 确认按钮事件
    modal.querySelector('#confirmAddUserBtn').addEventListener('click', async function() {
        const username = document.getElementById('addUserUsername').value.trim();
        const fullName = document.getElementById('addUserFullName').value.trim();
        const password = document.getElementById('addUserPassword').value;
        const passwordConfirm = document.getElementById('addUserPasswordConfirm').value;
        
        // 验证
        if (!username) {
            showNotification('请输入用户名', 'warning');
            return;
        }
        if (!password) {
            showNotification('请输入密码', 'warning');
            return;
        }
        if (password.length < 4) {
            showNotification('密码长度至少为4位', 'warning');
            return;
        }
        if (password !== passwordConfirm) {
            showNotification('两次输入的密码不一致', 'warning');
            return;
        }
        
        try {
            const response = await fetch('/api/users', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                credentials: 'same-origin',
                body: JSON.stringify({
                    username: username,
                    full_name: fullName || null,
                    password: password,
                    role: 'admin'  // 管理员创建用户时的权限验证
                })
            });
            const result = await response.json();
            if (result.success) {
                showNotification('用户创建成功', 'success');
                modal.remove();
                loadUsers();
            } else {
                showNotification(result.message || '创建失败', 'error');
            }
        } catch (error) {
            showNotification('创建用户失败：' + error.message, 'error');
        }
    });
};

// 编辑用户
window.editUser = async function(userId) {
    try {
        // 获取用户详情
        const response = await fetch(`/api/users/${userId}`, {
            credentials: 'same-origin'
        });
        const result = await response.json();
        
        if (!result.success) {
            showNotification('获取用户信息失败', 'error');
            return;
        }
        
        const user = result.data;
        const modal = document.createElement('div');
        modal.className = 'modal-overlay';
        modal.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;';
        
        modal.innerHTML = `
            <div style="background:white;padding:30px;border-radius:12px;min-width:450px;max-width:500px;">
                <h3 style="margin-bottom:20px;">编辑用户</h3>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">用户ID</label>
                    <input type="text" value="${user.id}" disabled style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;background:#f5f5f5;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">用户名</label>
                    <input type="text" id="editUserUsername" value="${user.username || ''}" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">姓名</label>
                    <input type="text" id="editUserFullName" value="${user.full_name || ''}" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">角色</label>
                    <select id="editUserRole" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;" ${user.role === 'admin' ? 'disabled' : ''}>
                        <option value="operator" ${user.role === 'operator' ? 'selected' : ''}>仓管员</option>
                        <option value="admin" ${user.role === 'admin' ? 'selected' : ''}>管理员</option>
                    </select>
                    ${user.role === 'admin' ? '<small style="color:#999;">管理员角色不可修改</small>' : ''}
                </div>
                <div style="margin-bottom:15px;">
                    <label style="display:block;margin-bottom:5px;font-weight:500;">状态</label>
                    <select id="editUserStatus" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
                        <option value="active" ${user.status === 'active' ? 'selected' : ''}>正常</option>
                        <option value="frozen" ${user.status === 'frozen' ? 'selected' : ''}>冻结</option>
                    </select>
                </div>
                <div style="display:flex;gap:10px;justify-content:flex-end;margin-top:20px;">
                    <button onclick="this.closest('.modal-overlay').remove()" style="padding:10px 20px;border:1px solid #ddd;background:white;border-radius:6px;cursor:pointer;">取消</button>
                    <button id="confirmEditUserBtn" style="padding:10px 20px;border:none;background:#667eea;color:white;border-radius:6px;cursor:pointer;">保存修改</button>
                </div>
            </div>
        `;
        
        document.body.appendChild(modal);
        
        // 点击遮罩关闭
        modal.addEventListener('click', function(e) {
            if (e.target === modal) {
                modal.remove();
            }
        });
        
        // 保存按钮事件
        modal.querySelector('#confirmEditUserBtn').addEventListener('click', async function() {
            const username = document.getElementById('editUserUsername').value.trim();
            const fullName = document.getElementById('editUserFullName').value.trim();
            const role = document.getElementById('editUserRole').value;
            const status = document.getElementById('editUserStatus').value;
            
            if (!username) {
                showNotification('用户名不能为空', 'warning');
                return;
            }
            
            try {
                const updateResponse = await fetch(`/api/users/${userId}`, {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json' },
                    credentials: 'same-origin',
                    body: JSON.stringify({
                        username: username,
                        full_name: fullName || null,
                        role: role,
                        status: status
                    })
                });
                const updateResult = await updateResponse.json();
                if (updateResult.success) {
                    showNotification('用户信息更新成功', 'success');
                    modal.remove();
                    loadUsers();
                } else {
                    showNotification(updateResult.message || '更新失败', 'error');
                }
            } catch (error) {
                showNotification('更新用户失败：' + error.message, 'error');
            }
        });
    } catch (error) {
        showNotification('获取用户信息失败：' + error.message, 'error');
    }
};

// 冻结用户
window.freezeUser = async function(userId) {
    if (!confirm('确定要冻结该用户吗？冻结后用户可登录但无法执行任何操作。')) {
        return;
    }
    
    try {
        const response = await fetch(`/api/users/${userId}/freeze`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin'
        });
        const result = await response.json();
        if (result.success) {
            showNotification('用户已冻结', 'success');
            loadUsers();
        } else {
            showNotification(result.message || '冻结失败', 'error');
        }
    } catch (error) {
        showNotification('冻结用户失败：' + error.message, 'error');
    }
};

// 解冻用户
window.unfreezeUser = async function(userId) {
    try {
        const response = await fetch(`/api/users/${userId}/unfreeze`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin'
        });
        const result = await response.json();
        if (result.success) {
            showNotification('用户已解冻', 'success');
            loadUsers();
        } else {
            showNotification(result.message || '解冻失败', 'error');
        }
    } catch (error) {
        showNotification('解冻用户失败：' + error.message, 'error');
    }
};

// 删除（注销）用户
window.deleteUser = async function(userId) {
    if (!confirm('确定要注销该用户吗？此操作不可恢复，用户账户将被永久删除。')) {
        return;
    }
    
    try {
        const response = await fetch(`/api/users/${userId}`, {
            method: 'DELETE',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({ role: 'admin' })
        });
        const result = await response.json();
        if (result.success) {
            showNotification('用户已注销', 'success');
            loadUsers();
        } else {
            showNotification(result.message || '注销失败', 'error');
        }
    } catch (error) {
        showNotification('注销用户失败：' + error.message, 'error');
    }
};

// 切换用户状态（旧方法，保留兼容性）
window.toggleUserStatus = function(userId) {
    showNotification('请使用冻结/解冻按钮', 'info');
};

// ==================== 上下文状态监控 ====================
function startMonitoring() {
    refreshMonitoring();
    loadRealTimeOperations();
    
    // 每 5 秒刷新一次
    if (monitoringInterval) {
        clearInterval(monitoringInterval);
    }
    monitoringInterval = setInterval(() => {
        refreshMonitoring();
        loadRealTimeOperations();
    }, 5000);
}

async function refreshMonitoring() {
    const monitoringGrid = document.getElementById('monitoringGrid');
    
    try {
        // 显示加载状态（仅在首次加载时）
        if (monitoringGrid && monitoringGrid.children.length === 1 && monitoringGrid.children[0].textContent.includes('正在加载')) {
            monitoringGrid.innerHTML = '<div style="padding: 40px; text-align: center; color: #999; grid-column: 1 / -1;"><span class="loading-spinner">🔄</span> 正在加载监控数据...</div>';
        }
        
        // 同时加载会话监控和在线用户（不再按仓库筛选）
        const [sessionsRes, usersRes] = await Promise.all([
            fetch('/api/sessions/monitoring', {
                credentials: 'same-origin'
            }),
            fetch('/api/monitoring/online_users', {
                credentials: 'same-origin'
            })
        ]);
        
        // 检查session状态
        if (sessionsRes.status === 403 || usersRes.status === 403) {
            await checkSessionStatus();
            return;
        }
        
        const sessionsResult = await sessionsRes.json();
        const usersResult = await usersRes.json();
        
        if (sessionsResult.success) {
            renderMonitoringCards(sessionsResult.data);
            // 更新统计卡片
            updateMonitoringStats(sessionsResult.data);
        } else {
            // API返回失败状态
            if (monitoringGrid) {
                monitoringGrid.innerHTML = '<div style="padding: 40px; text-align: center; color: #e74c3c; grid-column: 1 / -1;">加载失败: ' + (sessionsResult.message || '未知错误') + '</div>';
            }
        }
        
        // 更新在线用户数显示
        if (usersResult.success) {
            const onlineUsersEl = document.getElementById('onlineUsers');
            if (onlineUsersEl) {
                onlineUsersEl.textContent = usersResult.count || 0;
            }
            // 更新监控页面的在线用户数
            const monitoringOnlineCount = document.getElementById('monitoringOnlineCount');
            if (monitoringOnlineCount) {
                monitoringOnlineCount.textContent = usersResult.count || 0;
            }
        }
        
        // 更新最后刷新时间
        updateLastRefreshTime();
        
    } catch (error) {
        // 显示加载失败状态
        if (monitoringGrid) {
            monitoringGrid.innerHTML = '<div style="padding: 40px; text-align: center; color: #e74c3c; grid-column: 1 / -1;">加载失败: ' + error.message + '</div>';
        }
        console.error('[状态监控] 加载失败:', error);
    }
}

// 更新监控统计卡片
function updateMonitoringStats(data) {
    if (!data || !Array.isArray(data)) return;
    
    // 计算活跃会话数（有上下文状态的会话）
    const activeSessions = data.filter(session => session.dialog_state && session.dialog_state !== 'idle').length;
    const activeCountEl = document.getElementById('monitoringActiveCount');
    if (activeCountEl) {
        activeCountEl.textContent = activeSessions;
    }
    
    // 今日操作数需要从其他API获取，这里使用会话数作为估计
    const operationCountEl = document.getElementById('monitoringOperationCount');
    if (operationCountEl) {
        operationCountEl.textContent = data.length;
    }
}

// 加载实时操作记录
async function loadRealTimeOperations() {
    try {
        const response = await fetch('/api/monitoring/operations?limit=20', {
            credentials: 'same-origin'
        });
        
        if (response.status === 403) {
            await handleApiError(response, '加载操作记录失败：未授权访问');
            return;
        }
        
        const result = await response.json();
        
        if (result.success) {
            renderRealTimeOperations(result.data);
        }
    } catch (error) {
        // 静默处理错误
    }
}

// 渲染实时操作记录
function renderRealTimeOperations(operations) {
    // 检查是否已存在操作记录面板，如果不存在则创建
    let operationsPanel = document.getElementById('realTimeOperationsPanel');
    
    if (!operationsPanel) {
        // 在监控页面添加操作记录面板
        const monitoringTab = document.getElementById('monitoring-tab');
        if (!monitoringTab) return;
        
        operationsPanel = document.createElement('div');
        operationsPanel.id = 'realTimeOperationsPanel';
        operationsPanel.className = 'operations-panel';
        operationsPanel.innerHTML = `
            <div class="content-header" style="margin-top: 30px;">
                <h2>实时操作记录</h2>
                <span class="badge badge-info" id="operationsCount">0 条记录</span>
            </div>
            <div class="content-body">
                <div class="table-container">
                    <table class="data-table" id="operationsTable">
                        <thead>
                            <tr>
                                <th>时间</th>
                                <th>用户</th>
                                <th>操作类型</th>
                                <th>操作内容</th>
                                <th>结果</th>
                            </tr>
                        </thead>
                        <tbody id="operationsTableBody">
                        </tbody>
                    </table>
                </div>
            </div>
        `;
        
        monitoringTab.appendChild(operationsPanel);
    }
    
    // 更新记录数
    const countEl = document.getElementById('operationsCount');
    if (countEl) {
        countEl.textContent = `${operations.length} 条记录`;
    }
    
    // 渲染表格
    const tbody = document.getElementById('operationsTableBody');
    if (!tbody) return;
    
    if (operations.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" style="text-align: center; color: #999;">暂无操作记录</td></tr>';
        return;
    }
    
    tbody.innerHTML = operations.map(op => {
        const opTypeMap = {
            'add': '入库',
            'delete': '出库',
            'update': '更新',
            'query': '查询',
            'query_quantity': '查询数量',
            'query_location': '查询位置',
            'move': '移库',
            'count': '盘点',
            'batch': '批量操作'
        };
        
        const opData = op.operation_data || {};
        const slots = opData.slots || {};
        const productName = slots.product || slots.name || '-';
        const quantity = slots.quantity || '-';
        const location = slots.location || '-';
        
        let operationDetail = '';
        if (op.operation_type === 'query' || op.operation_type === 'query_quantity' || op.operation_type === 'query_location') {
            operationDetail = `查询: ${productName}`;
        } else if (op.operation_type === 'add') {
            operationDetail = `${productName} 入库 ${quantity} 到 ${location}`;
        } else if (op.operation_type === 'delete') {
            operationDetail = `${productName} 出库 ${quantity}`;
        } else if (op.operation_type === 'move') {
            operationDetail = `${productName} 移动到 ${location}`;
        } else {
            operationDetail = `${productName} ${quantity} ${location}`;
        }
        
        const result = op.result || {};
        const resultStatus = result.success ? 
            '<span style="color: #27ae60;">成功</span>' : 
            '<span style="color: #e74c3c;">失败</span>';
        
        const time = new Date(op.timestamp).toLocaleTimeString('zh-CN');
        
        return `
            <tr>
                <td>${time}</td>
                <td>${op.full_name || op.username}</td>
                <td>${opTypeMap[op.operation_type] || op.operation_type}</td>
                <td>${operationDetail}</td>
                <td>${resultStatus}</td>
            </tr>
        `;
    }).join('');
}

function renderMonitoringCards(sessions) {
    const grid = document.getElementById('monitoringGrid');
    if (!grid) return;
    
    // 分离在线和离线用户
    const onlineSessions = sessions.filter(s => !s.is_offline && s.current_state !== 'OFFLINE');
    const offlineSessions = sessions.filter(s => s.is_offline || s.current_state === 'OFFLINE');
    
    // 更新统计卡片（如果元素存在）
    // 在线仓管员：当前登录状态为在线的用户（不包括离线用户）
    const monitoringOnlineCount = document.getElementById('monitoringOnlineCount');
    if (monitoringOnlineCount) {
        monitoringOnlineCount.textContent = onlineSessions.length;
    }
    
    // 活跃会话：有实际操作活动的用户（操作次数 > 0 且在线）
    const monitoringActiveCount = document.getElementById('monitoringActiveCount');
    if (monitoringActiveCount) {
        monitoringActiveCount.textContent = onlineSessions.filter(s => 
            (s.operations_count || 0) > 0 || (s.current_state && s.current_state !== 'IDLE')
        ).length;
    }
    
    // 今日操作数：所有用户的今日操作总数
    const monitoringOperationCount = document.getElementById('monitoringOperationCount');
    if (monitoringOperationCount) {
        monitoringOperationCount.textContent = sessions.reduce((sum, s) => sum + (s.operations_count || 0), 0);
    }
    
    if (sessions.length === 0) {
        grid.innerHTML = '<div style="padding: 40px; text-align: center; color: #999; grid-column: 1 / -1;">暂无在线仓管员</div>';
        return;
    }
    
    let html = '';
    sessions.forEach(session => {
        // 意图显示名称
        const intentNames = {
            'add': '入库',
            'delete': '出库',
            'update': '更新',
            'query': '查询',
            'query_quantity': '查询数量',
            'query_location': '查询位置',
            'move': '移库',
            'count': '盘点',
            'batch': '批量操作'
        };
        const intentDisplay = intentNames[session.current_intent] || session.current_intent || '空闲';
        
        // 判断是否离线
        const isOffline = session.is_offline || session.current_state === 'OFFLINE';
        
        // 状态颜色
        let stateColor = '#95a5a6';
        let stateText = '空闲';
        let headerBg = 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)';
        let statusColor = '#27ae60';
        let statusText = '在线';
        let statusAnimation = 'animation: pulse 2s infinite;';
        
        if (isOffline) {
            stateColor = '#95a5a6';
            stateText = '离线';
            headerBg = 'linear-gradient(135deg, #95a5a6 0%, #7f8c8d 100%)';
            statusColor = '#95a5a6';
            statusText = '离线';
            statusAnimation = '';
        } else if (session.current_state === 'IDLE') {
            stateColor = '#95a5a6';
            stateText = '空闲';
        } else if (session.current_state === 'PROCESSING') {
            stateColor = '#3498db';
            stateText = '处理中';
        } else if (session.current_state === 'CONFIRMING') {
            stateColor = '#f39c12';
            stateText = '确认中';
        } else if (session.current_state === 'WAITING_SLOT') {
            stateColor = '#e67e22';
            stateText = '等待槽位';
        } else if (session.current_intent) {
            stateColor = '#27ae60';
            stateText = '活跃';
        }
        
        // 上次操作信息（仅离线用户显示）
        let lastOpHtml = '';
        if (isOffline && session.last_operation) {
            const opTime = session.last_operation.time ? new Date(session.last_operation.time).toLocaleString('zh-CN') : '';
            lastOpHtml = `
                <div class="info-row" style="display: flex; justify-content: space-between; margin-bottom: 10px;">
                    <span style="color: #7f8c8d; font-size: 13px;">上次操作</span>
                    <span style="color: #2c3e50; font-weight: 500;">${session.last_operation.type || '-'}</span>
                </div>
                <div class="info-row" style="display: flex; justify-content: space-between; margin-bottom: 10px;">
                    <span style="color: #7f8c8d; font-size: 13px;">操作时间</span>
                    <span style="color: #2c3e50;">${opTime || '-'}</span>
                </div>
            `;
        }
        
        html += `
            <div class="monitoring-card" style="background: white; border-radius: 12px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); overflow: hidden; ${isOffline ? 'opacity: 0.8;' : ''}">
                <div class="card-header" style="display: flex; justify-content: space-between; align-items: center; padding: 15px 20px; background: ${headerBg}; color: white;">
                    <h4 style="margin: 0; font-size: 16px;">${session.full_name || session.username}</h4>
                    <span style="display: flex; align-items: center; gap: 6px; background: rgba(255,255,255,0.2); padding: 4px 12px; border-radius: 20px; font-size: 12px;">
                        <span style="width: 8px; height: 8px; background: ${statusColor}; border-radius: 50%; ${statusAnimation}"></span>
                        ${statusText}
                    </span>
                </div>
                <div class="card-body" style="padding: 20px;">
                    <div class="info-row" style="display: flex; justify-content: space-between; margin-bottom: 10px;">
                        <span style="color: #7f8c8d; font-size: 13px;">角色</span>
                        <span style="color: #2c3e50; font-weight: 500;">${session.role_display || '仓管员'}</span>
                    </div>
                    <div class="info-row" style="display: flex; justify-content: space-between; margin-bottom: 10px;">
                        <span style="color: #7f8c8d; font-size: 13px;">仓库</span>
                        <span style="color: #2c3e50; font-weight: 500;">${session.warehouse_name || '未指定'}</span>
                    </div>
                    <div class="info-row" style="display: flex; justify-content: space-between; margin-bottom: 10px;">
                        <span style="color: #7f8c8d; font-size: 13px;">当前意图</span>
                        <span style="color: #3498db; font-weight: 500;">${intentDisplay}</span>
                    </div>
                    <div class="info-row" style="display: flex; justify-content: space-between; margin-bottom: 10px;">
                        <span style="color: #7f8c8d; font-size: 13px;">对话状态</span>
                        <span style="color: ${stateColor}; font-weight: 500;">${stateText}</span>
                    </div>
                    <div class="info-row" style="display: flex; justify-content: space-between; margin-bottom: 10px;">
                        <span style="color: #7f8c8d; font-size: 13px;">当前活动</span>
                        <span style="color: #2c3e50;">${session.current_activity || '空闲中'}</span>
                    </div>
                    ${!isOffline ? `
                    <div class="info-row" style="display: flex; justify-content: space-between; margin-bottom: 10px;">
                        <span style="color: #7f8c8d; font-size: 13px;">对话轮次</span>
                        <span style="color: #2c3e50;">${session.dialog_turn_count || 0}</span>
                    </div>
                    ` : ''}
                    <div class="info-row" style="display: flex; justify-content: space-between; margin-bottom: 10px;">
                        <span style="color: #7f8c8d; font-size: 13px;">操作次数</span>
                        <span style="color: #9b59b6; font-weight: 500;">${session.operations_count || 0}</span>
                    </div>
                    <div class="info-row" style="display: flex; justify-content: space-between;">
                        <span style="color: #7f8c8d; font-size: 13px;">${isOffline ? '状态' : '在线时长'}</span>
                        <span style="color: ${isOffline ? '#95a5a6' : '#27ae60'};">${session.online_duration_display || '刚刚'}</span>
                    </div>
                    ${lastOpHtml}
                </div>
            </div>
        `;
    });
    
    grid.innerHTML = html;
}

// ==================== 对话日志分析 ====================
async function loadAnalytics() {
    const dateRangeEl = document.getElementById('analyticsDateRange');
    const dateRange = dateRangeEl?.value || 'today';
    
    // 显示加载状态
    safeSetTextContent('totalCommands', '...');
    safeSetTextContent('successRate', '...');
    safeSetTextContent('failedCommands', '...');
    
    try {
        const response = await fetch(`/api/analytics/dialogue?range=${dateRange}`, {
            credentials: 'same-origin'
        });
        
        if (!response.ok) {
            if (response.status === 403) {
                showNotification('未授权访问日志分析，请确认已登录管理员账户', 'error');
            } else {
                showNotification('加载失败: HTTP ' + response.status, 'error');
            }
            // 重置显示
            resetAnalyticsDisplay();
            return;
        }
        
        const result = await response.json();
        
        if (result.success) {
            renderAnalyticsDashboard(result.data);
            showNotification('分析数据已加载', 'success');
        } else {
            showNotification('加载失败: ' + (result.message || '未知错误'), 'error');
            resetAnalyticsDisplay();
        }
    } catch (error) {
        showNotification('加载分析数据失败: ' + error.message, 'error');
        resetAnalyticsDisplay();
    }
}

// 重置分析数据显示
function resetAnalyticsDisplay() {
    safeSetTextContent('totalCommands', '0');
    safeSetTextContent('successRate', '0%');
    safeSetTextContent('failedCommands', '0');
    safeSetTextContent('topCommand', '--');
    const countEl = document.getElementById('topCommandCount');
    if (countEl) countEl.textContent = '0 次';
}

async function refreshAnalytics() {
    await loadAnalytics();
}

function renderAnalyticsDashboard(data) {
    if (!data) {
        console.warn('[日志分析] 无数据');
        // 显示空数据提示
        safeSetTextContent('totalCommands', '0');
        safeSetTextContent('successRate', '0%');
        safeSetTextContent('failedCommands', '0');
        safeSetTextContent('topCommand', '--');
        const countEl = document.getElementById('topCommandCount');
        if (countEl) countEl.textContent = '0 次';
        return;
    }
    
    // 更新统计卡片
    // 后端返回的 success_rate 是百分比数值(如85.5)
    let successRateDisplay = (data.success_rate || 0).toFixed(1) + '%';
    
    safeSetTextContent('totalCommands', data.total_commands || 0);
    safeSetTextContent('successRate', successRateDisplay);
    safeSetTextContent('failedCommands', data.failed_commands || 0);
    
    // 更新高频指令 - 添加空数组检查
    if (data.top_commands && data.top_commands.length > 0) {
        safeSetTextContent('topCommand', data.top_commands[0].name || '--');
        const countEl = document.getElementById('topCommandCount');
        if (countEl) {
            countEl.textContent = (data.top_commands[0].count || 0) + ' 次';
        }
    } else {
        safeSetTextContent('topCommand', '--');
        const countEl = document.getElementById('topCommandCount');
        if (countEl) {
            countEl.textContent = '0 次';
        }
    }
    
    // 渲染指令趋势图
    renderCommandTrendChart(data.time_trend || []);
    
    // 渲染意图分布图
    renderIntentDistributionChart(data.intent_distribution || []);
    
    // 渲染高频指令列表
    renderTopCommandsList(data.top_commands || []);
    
    // 渲染失败指令列表
    renderTopFailedList(data.top_failed_commands || []);
    
    // 渲染最近指令表格
    renderRecentCommandsTable(data.recent_commands || []);
}

// 渲染指令趋势图
function renderCommandTrendChart(trendData) {
    const chartDom = document.getElementById('commandTrendChart');
    if (!chartDom) return;
    
    // 检查ECharts是否可用
    if (typeof echarts === 'undefined') {
        console.warn('[图表] ECharts未加载，5秒后重试...');
        chartDom.innerHTML = '<div style="text-align:center;padding:40px;color:#999;">图表库加载中...</div>';
        // 延迟重试
        setTimeout(() => renderCommandTrendChart(trendData), 5000);
        return;
    }
    
    const chart = echarts.init(chartDom);
    const option = {
        tooltip: {
            trigger: 'axis'
        },
        xAxis: {
            type: 'category',
            data: trendData.map(item => item.time || ''),
            axisLabel: {
                rotate: 45
            }
        },
        yAxis: {
            type: 'value'
        },
        series: [{
            name: '指令数量',
            type: 'line',
            smooth: true,
            data: trendData.map(item => item.count || 0),
            areaStyle: {
                color: 'rgba(52, 152, 219, 0.3)'
            },
            lineStyle: {
                color: '#3498db'
            },
            itemStyle: {
                color: '#3498db'
            }
        }]
    };
    chart.setOption(option);
}

// 渲染意图分布图
function renderIntentDistributionChart(intentData) {
    const chartDom = document.getElementById('intentDistributionChart');
    if (!chartDom) return;
    
    // 检查ECharts是否可用
    if (typeof echarts === 'undefined') {
        console.warn('[图表] ECharts未加载，5秒后重试...');
        chartDom.innerHTML = '<div style="text-align:center;padding:40px;color:#999;">图表库加载中...</div>';
        // 延迟重试
        setTimeout(() => renderIntentDistributionChart(intentData), 5000);
        return;
    }
    
    const chart = echarts.init(chartDom);
    const option = {
        tooltip: {
            trigger: 'item',
            formatter: '{b}: {c} ({d}%)'
        },
        legend: {
            orient: 'vertical',
            left: 'left'
        },
        series: [{
            name: '意图分布',
            type: 'pie',
            radius: ['40%', '70%'],
            avoidLabelOverlap: false,
            itemStyle: {
                borderRadius: 10,
                borderColor: '#fff',
                borderWidth: 2
            },
            label: {
                show: false,
                position: 'center'
            },
            emphasis: {
                label: {
                    show: true,
                    fontSize: '16',
                    fontWeight: 'bold'
                }
            },
            labelLine: {
                show: false
            },
            data: intentData.map(item => ({
                name: item.name || item.intent,
                value: item.count
            }))
        }]
    };
    chart.setOption(option);
}

// 渲染高频指令列表
function renderTopCommandsList(commands) {
    const container = document.getElementById('topCommandsList');
    if (!container) return;
    
    if (commands.length === 0) {
        container.innerHTML = '<div style="padding: 20px; text-align: center; color: #999;">暂无数据</div>';
        return;
    }
    
    let html = '<ul style="list-style: none; padding: 0; margin: 0;">';
    commands.forEach((cmd, index) => {
        const colors = ['#27ae60', '#3498db', '#9b59b6', '#f39c12', '#e74c3c'];
        html += `
            <li style="display: flex; justify-content: space-between; align-items: center; padding: 10px; border-bottom: 1px solid #eee;">
                <span>
                    <span style="display: inline-block; width: 20px; height: 20px; background: ${colors[index] || '#999'}; color: white; border-radius: 50%; text-align: center; line-height: 20px; font-size: 12px; margin-right: 10px;">${index + 1}</span>
                    ${cmd.name || '--'}
                </span>
                <span style="color: #7f8c8d;">${cmd.count} 次</span>
            </li>
        `;
    });
    html += '</ul>';
    container.innerHTML = html;
}

// 渲染失败指令列表
function renderTopFailedList(commands) {
    const container = document.getElementById('topFailedList');
    if (!container) return;
    
    if (commands.length === 0) {
        container.innerHTML = '<div style="padding: 20px; text-align: center; color: #999;">暂无失败记录</div>';
        return;
    }
    
    let html = '<ul style="list-style: none; padding: 0; margin: 0;">';
    commands.forEach((cmd, index) => {
        html += `
            <li style="display: flex; justify-content: space-between; align-items: center; padding: 10px; border-bottom: 1px solid #eee;">
                <span>
                    <span style="display: inline-block; width: 20px; height: 20px; background: #e74c3c; color: white; border-radius: 50%; text-align: center; line-height: 20px; font-size: 12px; margin-right: 10px;">${index + 1}</span>
                    ${cmd.name || '--'}
                </span>
                <span style="color: #e74c3c;">${cmd.count} 次</span>
            </li>
        `;
    });
    html += '</ul>';
    container.innerHTML = html;
}

// 渲染最近指令表格
function renderRecentCommandsTable(commands) {
    const tbody = document.getElementById('recentCommandsTable');
    if (!tbody) return;
    
    if (commands.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" style="text-align: center; color: #999;">暂无数据</td></tr>';
        return;
    }
    
    let html = '';
    commands.forEach(cmd => {
        const statusClass = cmd.is_successful ? 'status-success' : 'status-failed';
        const statusText = cmd.is_successful ? '成功' : '失败';
        html += `
            <tr>
                <td>${cmd.created_at || '--'}</td>
                <td>${cmd.user_input || '--'}</td>
                <td>${cmd.intent_name || '--'}</td>
                <td><span class="status-badge ${statusClass}">${statusText}</span></td>
                <td>${cmd.confidence ? (cmd.confidence * 100).toFixed(0) + '%' : '--'}</td>
            </tr>
        `;
    });
    tbody.innerHTML = html;
}

window.exportAnalytics = async function() {
    const dateRange = document.getElementById('analyticsDateRange')?.value || 'today';
    const format = 'excel'; // 默认导出 Excel
    
    try {
        showNotification('正在导出分析报表...', 'info');
        
        // 同时导出操作日志和对话日志
        const response = await fetch(`/api/analytics/export?type=operations&range=${dateRange}&format=${format}`, {
            credentials: 'same-origin'
        });
        
        if (!response.ok) {
            if (response.status === 403) {
                showNotification('导出失败：未授权访问', 'error');
            } else {
                const errorData = await response.json().catch(() => ({}));
                showNotification('导出失败：' + (errorData.message || '请重试'), 'error');
            }
            return;
        }
        
        // 检查内容类型
        const contentType = response.headers.get('Content-Type') || '';
        if (contentType.includes('application/json')) {
            const errorData = await response.json();
            showNotification('导出失败：' + (errorData.message || '未知错误'), 'error');
            return;
        }
        
        // 获取文件名
        const contentDisposition = response.headers.get('Content-Disposition');
        let filename = `操作日志分析_${new Date().toISOString().split('T')[0]}.xlsx`;
        if (contentDisposition) {
            const match = contentDisposition.match(/filename="([^"]+)"/);
            if (match) {
                filename = match[1];
            }
        }
        
        // 下载文件
        const blob = await response.blob();
        if (blob.size === 0) {
            showNotification('导出失败：文件为空', 'error');
            return;
        }
        
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        window.URL.revokeObjectURL(url);
        
        showNotification('分析报表导出成功', 'success');
    } catch (error) {
        showNotification('导出失败: ' + error.message, 'error');
    }
};

// ==================== 仓管操作日志功能 ====================
// 日志筛选条件
let logFilters = {
    operation_type: '',
    result_status: '',
    warehouse_id: '',
    operator: '',
    product: '',
    start_date: '',
    end_date: ''
};

// 日志分页
let logPagination = {
    page: 1,
    page_size: 20,
    total: 0,
    total_pages: 1
};

async function loadLogs() {
    try {
        // 显示加载状态
        const tbody = document.getElementById('logsTableBody');
        if (tbody) {
            tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; padding: 20px; color: #999;">正在加载日志数据...</td></tr>';
        }
        
        // 构建查询参数
        const params = new URLSearchParams();
        if (logFilters.operation_type) params.append('operation_type', logFilters.operation_type);
        if (logFilters.result_status) params.append('result_status', logFilters.result_status);
        if (logFilters.warehouse_id) params.append('warehouse_id', logFilters.warehouse_id);
        if (logFilters.operator) params.append('operator', logFilters.operator);
        if (logFilters.product) params.append('product', logFilters.product);
        if (logFilters.start_date) params.append('start_date', logFilters.start_date);
        if (logFilters.end_date) params.append('end_date', logFilters.end_date);
        params.append('page', logPagination.page);
        params.append('page_size', logPagination.page_size);
        
        const response = await fetch(`/api/operation-logs?${params.toString()}`, {
            credentials: 'same-origin'
        });
        
        if (response.status === 403) {
            await handleApiError(response, '加载日志失败：未授权访问');
            return;
        }
        
        const result = await response.json();
        
        if (result.success) {
            renderLogsTable(result.data);
            logPagination = result.pagination || logPagination;
            renderLogPagination();
        } else {
            showNotification('加载日志失败：' + result.message, 'error');
            if (tbody) {
                tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; padding: 20px; color: #e74c3c;">加载失败：' + (result.message || '未知错误') + '</td></tr>';
            }
        }
    } catch (error) {
        console.error('[操作日志] 加载失败:', error);
        showNotification('加载日志失败：' + error.message, 'error');
        const tbody = document.getElementById('logsTableBody');
        if (tbody) {
            tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; padding: 20px; color: #e74c3c;">加载失败：' + error.message + '</td></tr>';
        }
    }
}

// 操作类型映射（中文显示）
const operationTypeMap = {
    'add': '入库',
    'delete': '出库',
    'update': '更新',
    'move': '移库',
    'query': '查询',
    'query_quantity': '查询数量',
    'query_location': '查询位置',
    'count': '盘点',
    'batch': '批量操作',
    'batch_execute': '批量执行',
    'add_inventory': '入库',
    'update_inventory': '更新',
    'delete_inventory': '出库',
    '入库': '入库',
    '出库': '出库',
    '移库': '移库',
    '盘点': '盘点',
    '查询': '查询'
};

function renderLogsTable(logs) {
    const tbody = document.getElementById('logsTableBody');
    if (!tbody) return;
    
    tbody.innerHTML = '';
    
    if (!logs || logs.length === 0) {
        tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; padding: 20px; color: #999;">暂无数据</td></tr>';
        return;
    }
    
    logs.forEach(log => {
        // 处理结果状态显示
        const resultStatus = log.result_status || (log.success ? 'success' : 'failed');
        const statusClass = resultStatus === 'success' ? 'success' : 'danger';
        const statusText = resultStatus === 'success' ? '成功' : '失败';
        
        // 处理操作类型显示（映射为中文）
        const opType = log.operation_type || '-';
        const opTypeDisplay = operationTypeMap[opType] || opType;
        
        // 提取商品信息
        let productName = log.product_name || '-';
        if (productName === '-' && log.parsed_entities) {
            try {
                const entities = typeof log.parsed_entities === 'string' ? JSON.parse(log.parsed_entities) : log.parsed_entities;
                productName = entities?.product || entities?.商品 || entities?.item_name || '-';
            } catch (e) {
                // 解析失败，使用默认值
            }
        }
        
        // 提取数量信息
        let quantity = log.quantity;
        if (!quantity && log.parsed_entities) {
            try {
                const entities = typeof log.parsed_entities === 'string' ? JSON.parse(log.parsed_entities) : log.parsed_entities;
                quantity = entities?.quantity || entities?.数量 || entities?.qty;
            } catch (e) {
                // 解析失败，使用默认值
            }
        }
        
        const row = `
            <tr>
                <td>${log.id}</td>
                <td>${log.created_at ? new Date(log.created_at).toLocaleString('zh-CN') : '-'}</td>
                <td>${log.executed_by || log.operator || '-'}</td>
                <td>${log.warehouse_name || log.warehouse || '-'}</td>
                <td>${opTypeDisplay}</td>
                <td>${productName}</td>
                <td>${quantity || '-'}</td>
                <td><span class="status-badge ${statusClass}">${statusText}</span></td>
            </tr>
        `;
        tbody.innerHTML += row;
    });
}

// 渲染分页
function renderLogPagination() {
    const paginationEl = document.getElementById('logPagination');
    if (!paginationEl) return;
    
    let html = '';
    
    // 上一页
    html += `<button class="page-btn" onclick="changeLogPage(${logPagination.page - 1})" ${logPagination.page <= 1 ? 'disabled' : ''}>上一页</button>`;
    
    // 页码
    html += `<span class="page-info">第 ${logPagination.page} / ${logPagination.total_pages} 页（共 ${logPagination.total} 条）</span>`;
    
    // 下一页
    html += `<button class="page-btn" onclick="changeLogPage(${logPagination.page + 1})" ${logPagination.page >= logPagination.total_pages ? 'disabled' : ''}>下一页</button>`;
    
    paginationEl.innerHTML = html;
}

// 切换页码
window.changeLogPage = function(page) {
    if (page < 1 || page > logPagination.total_pages) return;
    logPagination.page = page;
    loadLogs();
};

// 应用日志筛选
window.applyLogFilters = function() {
    logFilters.operation_type = document.getElementById('logOperationTypeFilter')?.value || '';
    logFilters.result_status = document.getElementById('logResultFilter')?.value || '';
    logFilters.warehouse_id = document.getElementById('logWarehouseFilter')?.value || '';
    logFilters.operator = document.getElementById('logUserFilter')?.value || '';
    logFilters.product = document.getElementById('logProductFilter')?.value || '';
    logFilters.start_date = document.getElementById('logStartDate')?.value || '';
    logFilters.end_date = document.getElementById('logEndDate')?.value || '';
    
    logPagination.page = 1; // 重置到第一页
    loadLogs();
    showNotification('筛选条件已应用', 'success');
};

// 重置日志筛选
window.resetLogFilters = function() {
    logFilters = {
        operation_type: '',
        result_status: '',
        warehouse_id: '',
        operator: '',
        product: '',
        start_date: '',
        end_date: ''
    };
    
    // 重置表单
    const elements = {
        'logOperationTypeFilter': '',
        'logResultFilter': '',
        'logWarehouseFilter': '',
        'logUserFilter': '',
        'logProductFilter': '',
        'logStartDate': '',
        'logEndDate': ''
    };
    
    for (const [id, value] of Object.entries(elements)) {
        const el = document.getElementById(id);
        if (el) el.value = value;
    }
    
    logPagination.page = 1;
    loadLogs();
    showNotification('筛选条件已重置', 'success');
};

// 加载仓库筛选选项
async function loadLogWarehouseFilter() {
    try {
        const response = await fetch('/api/warehouses/list', {
            credentials: 'same-origin'
        });
        
        if (!response.ok) return;
        
        const result = await response.json();
        if (result.success && Array.isArray(result.data)) {
            const select = document.getElementById('logWarehouseFilter');
            if (select) {
                select.innerHTML = '<option value="">全部仓库</option>';
                result.data.forEach(warehouse => {
                    select.innerHTML += `<option value="${warehouse.id}">${warehouse.name}</option>`;
                });
            }
        }
    } catch (error) {
        console.error('加载仓库列表失败:', error);
    }
}

window.exportLogs = async function() {
    try {
        showNotification('正在导出仓管操作日志...', 'info');
        
        // 获取筛选条件
        const dateFilter = document.getElementById('logDateFilter')?.value || '';
        const userFilter = document.getElementById('logUserFilter')?.value || '';
        
        // 构建查询参数
        const params = new URLSearchParams();
        params.append('format', 'excel');
        if (dateFilter) {
            params.append('start_date', dateFilter);
            params.append('end_date', dateFilter);
        }
        if (userFilter) {
            params.append('operator', userFilter);
        }
        
        // 发送请求
        const response = await fetch(`/api/operation-logs/export?${params.toString()}`, {
            credentials: 'same-origin'
        });
        
        if (!response.ok) {
            if (response.status === 403) {
                showNotification('导出失败：未授权访问', 'error');
            } else {
                const errorData = await response.json().catch(() => ({}));
                showNotification('导出失败：' + (errorData.message || '请重试'), 'error');
            }
            return;
        }
        
        // 检查内容类型
        const contentType = response.headers.get('Content-Type') || '';
        if (contentType.includes('application/json')) {
            const errorData = await response.json();
            showNotification('导出失败：' + (errorData.message || '未知错误'), 'error');
            return;
        }
        
        // 获取文件名
        const contentDisposition = response.headers.get('Content-Disposition');
        let filename = `仓管操作日志_${new Date().toISOString().split('T')[0]}.xlsx`;
        if (contentDisposition) {
            const match = contentDisposition.match(/filename="([^"]+)"/);
            if (match) {
                filename = match[1];
            }
        }
        
        // 下载文件
        const blob = await response.blob();
        if (blob.size === 0) {
            showNotification('导出失败：文件为空', 'error');
            return;
        }
        
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        window.URL.revokeObjectURL(url);
        
        showNotification('仓管操作日志导出成功', 'success');
    } catch (error) {
        console.error('[导出日志] 失败:', error);
        showNotification('导出失败: ' + error.message, 'error');
    }
};

// ==================== 规则测试沙箱 ====================
window.testRule = async function() {
    const testText = document.getElementById('testInputText')?.value || '';
    const enableSlotExtraction = document.getElementById('enableSlotExtraction')?.checked || false;
    const enableContextCheck = document.getElementById('enableContextCheck')?.checked || false;
    
    if (!testText.trim()) {
        showNotification('请输入测试语句', 'warning');
        return;
    }
    
    // 记录开始时间
    const startTime = performance.now();
    
    try {
        const response = await fetch('/api/nlu/test', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            credentials: 'same-origin',
            body: JSON.stringify({
                text: testText,
                enable_slot_extraction: enableSlotExtraction,
                enable_context_check: enableContextCheck
            })
        });
        
        // 记录网络耗时
        const networkTime = performance.now() - startTime;
        
        const result = await response.json();
        
        // 添加前端测量时间
        result.frontend_network_time_ms = networkTime;
        
        renderEnhancedTestResult(result);
    } catch (error) {
        console.error('[规则沙箱] 测试失败:', error);
        showNotification('测试失败:' + error.message, 'error');
        renderTestError(error);
    }
};

function renderEnhancedTestResult(result) {
    // 显示概览卡片
    const overviewDiv = document.getElementById('testOverview');
    if (overviewDiv) {
        overviewDiv.style.display = 'block';
        const testStatusEl = document.getElementById('testStatus');
        testStatusEl.textContent = result.test_status === 'success' ? '✓ 成功' : (result.test_status === 'error' ? '✗ 错误' : '✗ 失败');
        testStatusEl.className = 'card-value ' + (result.test_status === 'success' ? 'success' : 'error');
        document.getElementById('executionTime').textContent = result.execution_time_ms ? `${result.execution_time_ms.toFixed(2)}ms` : '--';
        document.getElementById('recognizedIntent').textContent = result.intent || '--';
        document.getElementById('confidenceValue').textContent = result.confidence ? `${(result.confidence * 100).toFixed(1)}%` : '--';
    }
    
    // 渲染匹配过程时间线
    renderMatchingProcess(result.matching_process || []);
    
    // 渲染槽位详情
    renderSlotDetails(result.slot_details || {});
    
    // 渲染场景分析
    renderSceneAnalysis(result.scene_analysis || {});
    
    // 保留原有详细结果展示
    renderTestResult(result);
}

function renderMatchingProcess(processSteps) {
    const timelineDiv = document.getElementById('processTimeline');
    const processContainer = document.getElementById('matchingProcess');
    
    if (!timelineDiv || !processContainer) return;
    
    if (processSteps.length === 0) {
        processContainer.style.display = 'none';
        return;
    }
    
    processContainer.style.display = 'block';
    timelineDiv.innerHTML = '';
    
    processSteps.forEach((step, index) => {
        const stepHtml = `
            <div class="process-step">
                <div class="step-indicator">${index + 1}</div>
                <div class="step-content">
                    <div class="step-header">
                        <span class="step-stage">${step.stage}</span>
                        <span class="step-duration">${step.duration_ms ? step.duration_ms.toFixed(2) + 'ms' : '--'}</span>
                    </div>
                    <div class="step-description">${step.description}</div>
                    ${step.result ? `<div class="step-result"><pre>${JSON.stringify(step.result, null, 2)}</pre></div>` : ''}
                </div>
            </div>
        `;
        timelineDiv.innerHTML += stepHtml;
    });
}

function renderSlotDetails(slotDetails) {
    const slotGrid = document.getElementById('slotGrid');
    const slotContainer = document.getElementById('slotDetails');
    
    if (!slotGrid || !slotContainer) return;
    
    if (Object.keys(slotDetails).length === 0) {
        slotContainer.style.display = 'none';
        return;
    }
    
    slotContainer.style.display = 'block';
    slotGrid.innerHTML = '';
    
    Object.entries(slotDetails).forEach(([slotName, slotInfo]) => {
        const slotHtml = `
            <div class="slot-card">
                <div class="slot-header">
                    <span class="slot-name">${slotName}</span>
                    <span class="slot-confidence">${slotInfo.confidence ? (slotInfo.confidence * 100).toFixed(1) + '%' : '--'}</span>
                </div>
                <div class="slot-value">${slotInfo.value || '--'}</div>
                ${slotInfo.unit ? `<div class="slot-unit">单位: ${slotInfo.unit}</div>` : ''}
                <div class="slot-source">来源: ${slotInfo.source || '--'}</div>
            </div>
        `;
        slotGrid.innerHTML += slotHtml;
    });
}

function renderSceneAnalysis(sceneAnalysis) {
    const sceneInfo = document.getElementById('sceneInfo');
    const sceneContainer = document.getElementById('sceneAnalysis');
    
    if (!sceneInfo || !sceneContainer) return;
    
    if (Object.keys(sceneAnalysis).length === 0) {
        sceneContainer.style.display = 'none';
        return;
    }
    
    sceneContainer.style.display = 'block';
    sceneInfo.innerHTML = `
        <div class="scene-item">
            <span class="label">场景类型:</span>
            <span class="value">${sceneAnalysis.scene_type || '--'}</span>
        </div>
        <div class="scene-item">
            <span class="label">操作类型:</span>
            <span class="value">${sceneAnalysis.operation || '--'}</span>
        </div>
        <div class="scene-item">
            <span class="label">需要确认:</span>
            <span class="value">${sceneAnalysis.requires_confirmation ? '是' : '否'}</span>
        </div>
    `;
}

function renderTestError(error) {
    const resultDiv = document.getElementById('testResult');
    if (!resultDiv) return;
    
    // 隐藏其他展示区域
    document.getElementById('testOverview').style.display = 'none';
    document.getElementById('matchingProcess').style.display = 'none';
    document.getElementById('slotDetails').style.display = 'none';
    document.getElementById('sceneAnalysis').style.display = 'none';
    
    resultDiv.innerHTML = `
        <div class="result-section error-section">
            <h4>测试错误</h4>
            <div class="error-message">${error.message || '未知错误'}</div>
        </div>
    `;
}

function renderTestResult(result) {
    const resultDiv = document.getElementById('testResult');
    if (!resultDiv) return;
    
    // 使用entities或slot_details作为实体槽位数据
    const slotsData = result.slot_details || result.entities || {};
    
    // 对话状态:优先使用后端返回的dialogue_state
    let dialogueState = result.dialogue_state || '--';
    if (dialogueState === '--') {
        // 备用方案:从matched_rules或scene_analysis中获取
        if (result.matched_rules && result.matched_rules.length > 0) {
            const firstRule = result.matched_rules[0];
            dialogueState = firstRule.next_state || firstRule.action || 'processing';
        } else if (result.scene_analysis) {
            dialogueState = result.scene_analysis.requires_confirmation ? 'waiting_confirmation' : 'completed';
        }
    }
    
    resultDiv.innerHTML = `
        <div class="result-section">
            <h4>解析结果</h4>
            <div class="result-item">
                <span class="label">意图:</span>
                <span class="value">${result.intent || '--'}</span>
            </div>
            <div class="result-item">
                <span class="label">置信度:</span>
                <span class="value">${result.confidence ? (result.confidence * 100).toFixed(1) + '%' : '--'}</span>
            </div>
            <div class="result-item">
                <span class="label">实体槽位:</span>
                <pre class="value">${Object.keys(slotsData).length > 0 ? JSON.stringify(slotsData, null, 2) : '无'}</pre>
            </div>
            <div class="result-item">
                <span class="label">对话状态:</span>
                <span class="value">${dialogueState}</span>
            </div>
        </div>
    `;
}

// ==================== 系统信息 ====================
async function loadSystemInfo() {
    console.log('[系统信息] 加载系统信息');
}

// ==================== 系统设置功能 ====================

// 加载系统设置
async function loadSystemSettings() {
    try {
        const response = await fetch('/api/admin/settings', {
            method: 'GET',
            credentials: 'same-origin'
        });
        
        const result = await response.json();
        if (result.success && result.data) {
            const settings = result.data;
            
            // 填充表单
            const asrEngine = document.getElementById('asrEngine');
            const ttsEngine = document.getElementById('ttsEngine');
            const responseTimeout = document.getElementById('responseTimeout');
            const apiAppId = document.getElementById('apiAppId');
            const apiKey = document.getElementById('apiKey');
            const apiSecretKey = document.getElementById('apiSecretKey');
            const enableDenoise = document.getElementById('enableDenoise');
            const denoiseLevel = document.getElementById('denoiseLevel');
            const flaskPort = document.getElementById('flaskPort');
            const debugMode = document.getElementById('debugMode');
            
            if (asrEngine && settings.asr_engine) asrEngine.value = settings.asr_engine;
            if (ttsEngine && settings.tts_engine) ttsEngine.value = settings.tts_engine;
            if (responseTimeout && settings.response_timeout) responseTimeout.value = settings.response_timeout;
            if (apiAppId && settings.api_app_id !== undefined) apiAppId.value = settings.api_app_id;
            if (apiKey && settings.api_key !== undefined) apiKey.value = settings.api_key;
            if (apiSecretKey && settings.api_secret_key !== undefined) apiSecretKey.value = settings.api_secret_key;
            if (enableDenoise && settings.enable_denoise !== undefined) enableDenoise.checked = settings.enable_denoise;
            if (denoiseLevel && settings.denoise_level) denoiseLevel.value = settings.denoise_level;
            if (flaskPort && settings.flask_port) flaskPort.value = settings.flask_port;
            if (debugMode && settings.debug_mode !== undefined) debugMode.checked = settings.debug_mode;
            
            console.log('[系统设置] 已加载保存的设置');
        }
    } catch (error) {
        console.error('[系统设置] 加载设置失败:', error);
    }
}

// 页面加载完成后加载设置
document.addEventListener('DOMContentLoaded', function() {
    // 延迟加载设置，确保DOM已完全渲染
    setTimeout(loadSystemSettings, 500);
});
window.saveSettings = async function() {
    try {
        const settings = {
            asr_engine: document.getElementById('asrEngine')?.value || 'baidu',
            tts_engine: document.getElementById('ttsEngine')?.value || 'baidu',
            response_timeout: parseInt(document.getElementById('responseTimeout')?.value || '2'),
            api_app_id: document.getElementById('apiAppId')?.value || '',
            api_key: document.getElementById('apiKey')?.value || '',
            api_secret_key: document.getElementById('apiSecretKey')?.value || '',
            enable_denoise: document.getElementById('enableDenoise')?.checked || false,
            denoise_level: document.getElementById('denoiseLevel')?.value || 'medium',
            flask_port: parseInt(document.getElementById('flaskPort')?.value || '8000'),
            debug_mode: document.getElementById('debugMode')?.checked || false
        };
        
        const response = await fetch('/api/admin/settings', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify(settings)
        });
        
        const result = await response.json();
        if (result.success) {
            showNotification('设置已保存', 'success');
        } else {
            showNotification(result.message || '保存失败', 'error');
        }
    } catch (error) {
        showNotification('保存失败：' + error.message, 'error');
    }
};

window.resetSettings = async function() {
    if (!confirm('确定要重置所有设置为默认值吗？')) {
        return;
    }
    
    try {
        const response = await fetch('/api/admin/settings/reset', {
            method: 'POST',
            credentials: 'same-origin'
        });
        
        const result = await response.json();
        if (result.success) {
            // 重置表单值为默认值
            const asrEngine = document.getElementById('asrEngine');
            const ttsEngine = document.getElementById('ttsEngine');
            const responseTimeout = document.getElementById('responseTimeout');
            const apiAppId = document.getElementById('apiAppId');
            const apiKey = document.getElementById('apiKey');
            const apiSecretKey = document.getElementById('apiSecretKey');
            const enableDenoise = document.getElementById('enableDenoise');
            const denoiseLevel = document.getElementById('denoiseLevel');
            const flaskPort = document.getElementById('flaskPort');
            const debugMode = document.getElementById('debugMode');
            
            if (asrEngine) asrEngine.value = 'baidu';
            if (ttsEngine) ttsEngine.value = 'baidu';
            if (responseTimeout) responseTimeout.value = '2';
            if (apiAppId) apiAppId.value = '';
            if (apiKey) apiKey.value = '';
            if (apiSecretKey) apiSecretKey.value = '';
            if (enableDenoise) enableDenoise.checked = true;
            if (denoiseLevel) denoiseLevel.value = 'medium';
            if (flaskPort) flaskPort.value = '8000';
            if (debugMode) debugMode.checked = false;
            
            showNotification('设置已重置为默认值', 'success');
        } else {
            showNotification(result.message || '重置失败', 'error');
        }
    } catch (error) {
        showNotification('重置失败：' + error.message, 'error');
    }
};

// ==================== API Key 可见性切换 ====================
function toggleApiKeyVisibility(inputId, button) {
    const input = document.getElementById(inputId);
    if (input) {
        if (input.type === 'password') {
            input.type = 'text';
            button.textContent = '🙉';
            button.title = '点击隐藏';
        } else {
            input.type = 'password';
            button.textContent = '🙈';
            button.title = '点击显示';
        }
    }
}

// ==================== 测试 API 连接 ====================
async function testApiConnection() {
    const appId = document.getElementById('apiAppId')?.value || '';
    const apiKey = document.getElementById('apiKey')?.value || '';
    const secretKey = document.getElementById('apiSecretKey')?.value || '';
    
    if (!appId || !apiKey || !secretKey) {
        showNotification('请填写完整的 API 配置信息', 'warning');
        return;
    }
    
    try {
        showNotification('正在测试连接...', 'info');
        
        const response = await fetch('/api/admin/test-api-connection', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({
                app_id: appId,
                api_key: apiKey,
                secret_key: secretKey
            })
        });
        
        const result = await response.json();
        if (result.success) {
            showNotification('API 连接测试成功！', 'success');
        } else {
            showNotification('API 连接测试失败：' + (result.message || '未知错误'), 'error');
        }
    } catch (error) {
        showNotification('测试连接失败：' + error.message, 'error');
    }
}

// ==================== 工具函数 ====================
function safeSetTextContent(elementId, text) {
    const element = document.getElementById(elementId);
    if (element) {
        element.textContent = text;
    }
}

function formatTime(timeStr) {
    if (!timeStr) return '--';
    try {
        const date = new Date(timeStr);
        return date.toLocaleString('zh-CN');
    } catch (e) {
        return timeStr;
    }
}

function showNotification(message, type = 'info') {
    const notification = document.createElement('div');
    notification.className = `notification notification-${type}`;
    notification.textContent = message;
    notification.style.cssText = `
        position: fixed;
        top: 80px;
        right: 20px;
        padding: 14px 24px;
        border-radius: 8px;
        box-shadow: 0 6px 20px rgba(0,0,0,0.2);
        z-index: 10000;
        background: ${type === 'success' ? '#4caf50' : type === 'error' ? '#f44336' : type === 'warning' ? '#ff9800' : '#2196f3'};
        color: white;
        font-size: 14px;
        font-weight: 500;
        animation: slideIn 0.3s ease-out;
    `;
    
    document.body.appendChild(notification);
    
    setTimeout(() => {
        notification.style.animation = 'slideOut 0.3s ease-out';
        setTimeout(() => notification.remove(), 300);
    }, 3000);
}

window.logout = function() {
    if (confirm('确定要退出登录吗？')) {
        fetch('/logout', { method: 'POST' })
            .then(response => response.json())
            .then(result => {
                if (result.success) {
                    window.location.href = '/login';
                }
            })
            .catch(error => {
                console.error('登出失败:', error);
                window.location.href = '/login';
            });
    }
};

// 切换账号
window.switchAccount = function() {
    window.location.href = '/login';
};

// 显示个人设置
window.showUserSettings = function() {
    // 创建模态框
    const modal = document.createElement('div');
    modal.className = 'modal-overlay';
    modal.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;';
    
    const userInfo = window.userInfo || {};
    
    modal.innerHTML = `
        <div style="background:white;padding:30px;border-radius:12px;min-width:400px;max-width:500px;">
            <h3 style="margin-bottom:20px;">个人设置</h3>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">用户名</label>
                <input type="text" value="${userInfo.username || ''}" disabled style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;background:#f5f5f5;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">姓名</label>
                <input type="text" id="adminSettingFullName" value="${userInfo.full_name || ''}" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;">
            </div>
            <div style="margin-bottom:15px;">
                <label style="display:block;margin-bottom:5px;font-weight:500;">角色</label>
                <input type="text" value="${userInfo.role === 'ROLE_ADMIN' ? '管理员' : '仓管员'}" disabled style="width:100%;padding:10px;border:1px solid #ddd;border-radius:6px;background:#f5f5f5;">
            </div>
            <div style="display:flex;gap:10px;justify-content:flex-end;margin-top:20px;">
                <button onclick="this.closest('.modal-overlay').remove()" style="padding:10px 20px;border:1px solid #ddd;background:white;border-radius:6px;cursor:pointer;">取消</button>
                <button id="adminSaveSettingsBtn" style="padding:10px 20px;border:none;background:#667eea;color:white;border-radius:6px;cursor:pointer;">保存</button>
            </div>
        </div>
    `;
    
    document.body.appendChild(modal);
    
    // 点击遮罩关闭
    modal.addEventListener('click', function(e) {
        if (e.target === modal) {
            modal.remove();
        }
    });
    
    // 保存按钮事件
    modal.querySelector('#adminSaveSettingsBtn').addEventListener('click', async function() {
        const fullName = modal.querySelector('#adminSettingFullName').value;
        try {
            const response = await fetch('/api/user/profile', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                credentials: 'same-origin',
                body: JSON.stringify({ full_name: fullName })
            });
            const result = await response.json();
            if (result.success) {
                showNotification('个人信息已更新', 'success');
                // 更新页面显示
                const userNameEl = document.querySelector('.user-menu-btn .user-name');
                if (userNameEl) {
                    userNameEl.textContent = fullName || userInfo.username;
                }
                modal.remove();
            } else {
                showNotification(result.message || '保存失败', 'error');
            }
        } catch (error) {
            showNotification('保存失败：' + error.message, 'error');
        }
    });
};

console.log('[管理员端] JavaScript 已加载');

// ==================== 管理员操作日志功能 ====================
let adminLogFilters = {
    category: '',
    type: '',
    operator: '',
    status: '',
    start_date: '',
    end_date: ''
};
let adminLogPagination = {
    page: 1,
    page_size: 20,
    total: 0,
    total_pages: 1
};

// 操作类别和类型中文映射
const categoryMap = {
    'user_management': '用户管理',
    'rule_management': '规则管理',
    'dictionary_management': '词典管理',
    'system_settings': '系统设置',
    'data_management': '数据管理'
};

const typeMap = {
    'user_add': '添加用户',
    'user_update': '修改用户',
    'user_delete': '删除用户',
    'user_freeze': '冻结用户',
    'user_unfreeze': '解冻用户',
    'user_reset_password': '重置密码',
    'rule_create': '创建规则',
    'rule_update': '修改规则',
    'rule_delete': '删除规则',
    'rule_enable': '启用规则',
    'rule_disable': '禁用规则',
    'dict_add': '添加词典项',
    'dict_update': '修改词典项',
    'dict_delete': '删除词典项',
    'dict_import': '导入词典',
    'dict_export': '导出词典',
    'settings_update': '更新设置',
    'config_change': '修改配置',
    'data_export': '导出数据',
    'data_import': '导入数据',
    'data_backup': '备份数据',
    'data_restore': '恢复数据'
};

// 加载管理员操作日志
async function loadAdminOperationLogs() {
    try {
        // 构建查询参数
        const params = new URLSearchParams();
        if (adminLogFilters.category) params.append('category', adminLogFilters.category);
        if (adminLogFilters.type) params.append('type', adminLogFilters.type);
        if (adminLogFilters.operator) params.append('operator', adminLogFilters.operator);
        if (adminLogFilters.status) params.append('status', adminLogFilters.status);
        if (adminLogFilters.start_date) params.append('start_date', adminLogFilters.start_date);
        if (adminLogFilters.end_date) params.append('end_date', adminLogFilters.end_date);
        params.append('page', adminLogPagination.page);
        params.append('page_size', adminLogPagination.page_size);
        
        const response = await fetch(`/api/admin/logs?${params.toString()}`, {
            credentials: 'same-origin'
        });
        
        if (response.status === 403) {
            await handleApiError(response, '加载管理员操作日志失败：未授权访问');
            return;
        }
        
        const result = await response.json();
        
        if (result.success) {
            renderAdminOperationLogsTable(result.data);
            adminLogPagination = result.pagination;
            renderAdminLogPagination();
        } else {
            showNotification('加载管理员操作日志失败：' + result.message, 'error');
        }
    } catch (error) {
        console.error('[管理员操作日志] 加载失败:', error);
        showNotification('加载管理员操作日志失败：' + error.message, 'error');
    }
}

// 渲染管理员操作日志表格
function renderAdminOperationLogsTable(logs) {
    const tbody = document.getElementById('adminLogsTableBody');
    if (!tbody) return;
    
    tbody.innerHTML = '';
    
    if (logs.length === 0) {
        tbody.innerHTML = '<tr><td colspan="7" style="text-align: center; padding: 20px;">暂无数据</td></tr>';
        return;
    }
    
    logs.forEach(log => {
        const category = categoryMap[log.operation_category] || log.operation_category || '-';
        const type = typeMap[log.operation_type] || log.operation_type || '-';
        const statusClass = log.result_status === 'success' ? 'success' : 'danger';
        const statusText = log.result_status === 'success' ? '成功' : '失败';
        
        const row = `
            <tr>
                <td>${formatDateTime(log.created_at)}</td>
                <td>${log.executed_by || '-'}</td>
                <td><span class="category-badge">${category}</span></td>
                <td>${type}</td>
                <td>${log.operation_detail || '-'}</td>
                <td>${log.target_name || log.target_id || '-'}</td>
                <td><span class="status-badge ${statusClass}">${statusText}</span></td>
            </tr>
        `;
        tbody.innerHTML += row;
    });
}

// 渲染分页
function renderAdminLogPagination() {
    const paginationEl = document.getElementById('adminLogPagination');
    if (!paginationEl) return;
    
    let html = '';
    
    // 上一页
    html += `<button class="page-btn" onclick="changeAdminLogPage(${adminLogPagination.page - 1})" ${adminLogPagination.page <= 1 ? 'disabled' : ''}>上一页</button>`;
    
    // 页码
    html += `<span class="page-info">第 ${adminLogPagination.page} / ${adminLogPagination.total_pages} 页（共 ${adminLogPagination.total} 条）</span>`;
    
    // 下一页
    html += `<button class="page-btn" onclick="changeAdminLogPage(${adminLogPagination.page + 1})" ${adminLogPagination.page >= adminLogPagination.total_pages ? 'disabled' : ''}>下一页</button>`;
    
    paginationEl.innerHTML = html;
}

// 切换页码
window.changeAdminLogPage = function(page) {
    if (page < 1 || page > adminLogPagination.total_pages) return;
    adminLogPagination.page = page;
    loadAdminOperationLogs();
};

// 应用筛选
window.applyAdminLogFilters = function() {
    adminLogFilters.category = document.getElementById('adminLogCategoryFilter')?.value || '';
    adminLogFilters.type = document.getElementById('adminLogTypeFilter')?.value || '';
    adminLogFilters.operator = document.getElementById('adminLogOperatorFilter')?.value || '';
    adminLogFilters.status = document.getElementById('adminLogStatusFilter')?.value || '';
    adminLogFilters.start_date = document.getElementById('adminLogStartDate')?.value || '';
    adminLogFilters.end_date = document.getElementById('adminLogEndDate')?.value || '';
    
    adminLogPagination.page = 1; // 重置到第一页
    loadAdminOperationLogs();
};

// 重置筛选
window.resetAdminLogFilters = function() {
    adminLogFilters = {
        category: '',
        type: '',
        operator: '',
        status: '',
        start_date: '',
        end_date: ''
    };
    
    // 重置表单
    const categoryEl = document.getElementById('adminLogCategoryFilter');
    const typeEl = document.getElementById('adminLogTypeFilter');
    const operatorEl = document.getElementById('adminLogOperatorFilter');
    const statusEl = document.getElementById('adminLogStatusFilter');
    const startDateEl = document.getElementById('adminLogStartDate');
    const endDateEl = document.getElementById('adminLogEndDate');
    
    if (categoryEl) categoryEl.value = '';
    if (typeEl) typeEl.value = '';
    if (operatorEl) operatorEl.value = '';
    if (statusEl) statusEl.value = '';
    if (startDateEl) startDateEl.value = '';
    if (endDateEl) endDateEl.value = '';
    
    // 重置操作类型下拉框选项
    if (typeEl) {
        typeEl.innerHTML = '<option value="">全部类型</option>';
    }
    
    adminLogPagination.page = 1;
    loadAdminOperationLogs();
    
    // 显示重置成功提示
    showNotification('筛选条件已重置', 'success');
};

// 导出管理员操作日志
window.exportAdminOperationLogs = function() {
    // 构建查询参数
    const params = new URLSearchParams();
    if (adminLogFilters.category) params.append('category', adminLogFilters.category);
    if (adminLogFilters.type) params.append('type', adminLogFilters.type);
    if (adminLogFilters.operator) params.append('operator', adminLogFilters.operator);
    if (adminLogFilters.status) params.append('status', adminLogFilters.status);
    if (adminLogFilters.start_date) params.append('start_date', adminLogFilters.start_date);
    if (adminLogFilters.end_date) params.append('end_date', adminLogFilters.end_date);
    params.append('format', 'excel'); // 仅支持Excel格式
    
    // 打开下载链接
    window.open(`/api/admin/logs/export?${params.toString()}`, '_blank');
    
    showNotification('正在导出Excel格式的日志...', 'success');
};

// 加载筛选选项
async function loadAdminLogFilters() {
    try {
        const response = await fetch('/api/admin/logs/filters', {
            credentials: 'same-origin'
        });
        
        if (response.status === 403) return;
        
        const result = await response.json();
        
        if (result.success) {
            const data = result.data;
            
            // 填充操作类别下拉框
            const categoryEl = document.getElementById('adminLogCategoryFilter');
            if (categoryEl) {
                categoryEl.innerHTML = '<option value="">全部类别</option>';
                data.categories.forEach(cat => {
                    const label = categoryMap[cat] || cat;
                    categoryEl.innerHTML += `<option value="${cat}">${label}</option>`;
                });
            }
            
            // 填充操作人下拉框
            const operatorEl = document.getElementById('adminLogOperatorFilter');
            if (operatorEl) {
                operatorEl.innerHTML = '<option value="">全部操作人</option>';
                data.operators.forEach(op => {
                    operatorEl.innerHTML += `<option value="${op}">${op}</option>`;
                });
            }
        }
    } catch (error) {
        console.error('[管理员操作日志] 加载筛选选项失败:', error);
    }
}

// 根据类别更新类型下拉框
window.updateAdminLogTypeFilter = function() {
    const category = document.getElementById('adminLogCategoryFilter')?.value;
    const typeEl = document.getElementById('adminLogTypeFilter');
    
    if (!typeEl) return;
    
    typeEl.innerHTML = '<option value="">全部类型</option>';
    
    if (category && categoryMap[category]) {
        const types = {
            'user_management': ['user_add', 'user_update', 'user_delete', 'user_freeze', 'user_unfreeze', 'user_reset_password'],
            'rule_management': ['rule_create', 'rule_update', 'rule_delete', 'rule_enable', 'rule_disable'],
            'dictionary_management': ['dict_add', 'dict_update', 'dict_delete', 'dict_import', 'dict_export'],
            'system_settings': ['settings_update', 'config_change'],
            'data_management': ['data_export', 'data_import', 'data_backup', 'data_restore']
        };
        
        const typeList = types[category] || [];
        typeList.forEach(type => {
            const label = typeMap[type] || type;
            typeEl.innerHTML += `<option value="${type}">${label}</option>`;
        });
    }
};

// 格式化日期时间
function formatDateTime(isoString) {
    if (!isoString) return '-';
    const date = new Date(isoString);
    return date.toLocaleString('zh-CN', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit'
    });
}
