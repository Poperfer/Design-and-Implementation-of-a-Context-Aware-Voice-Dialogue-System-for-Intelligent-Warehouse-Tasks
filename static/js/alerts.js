/**
 * 库龄预警页面 JavaScript
 */

(function() {
    "use strict";

    const state = {
        user: window.userInfo || {},
        warehouseId: null,
        currentPage: 1,
        pageSize: 20,
        totalItems: 0,
        totalPages: 0,
        alertLevel: 'all',
        warningThreshold: 90,    // 一般预警阈值（天）
        criticalThreshold: 180    // 严重预警阈值（天）
    };

    const el = {};

    function pickElements() {
        el.warehouseSelect = document.getElementById('warehouseSelect');
        el.alertLevel = document.getElementById('alertLevel');
        el.refreshBtn = document.getElementById('refreshBtn');
        el.exportBtn = document.getElementById('exportBtn');
        el.tableContent = document.getElementById('tableContent');
        el.totalCount = document.getElementById('totalCount');
        el.pagination = document.getElementById('pagination');
        el.prevPage = document.getElementById('prevPage');
        el.nextPage = document.getElementById('nextPage');
        el.pageInfo = document.getElementById('pageInfo');
        el.criticalCount = document.getElementById('criticalCount');
        el.warningCount = document.getElementById('warningCount');
        el.normalCount = document.getElementById('normalCount');
        // 阈值设置元素
        el.warningThresholdInput = document.getElementById('warningThreshold');
        el.criticalThresholdInput = document.getElementById('criticalThreshold');
        el.saveThresholdBtn = document.getElementById('saveThresholdBtn');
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

    // 加载仓库列表
    async function loadWarehouses() {
        try {
            const res = await api("/api/warehouses", { method: "GET" });
            const list = (res.warehouses || []).filter(w => w && (w.id || w.id === 0));
            
            if (!list.length) {
                el.warehouseSelect.innerHTML = '<option value="">默认仓库</option>';
                return;
            }
            
            // 恢复上次选择的仓库
            const savedWarehouseId = localStorage.getItem('lastWarehouseId');
            let selectedId = '';
            
            if (savedWarehouseId) {
                const found = list.find(w => String(w.id) === savedWarehouseId);
                if (found) selectedId = found.id;
            }
            
            el.warehouseSelect.innerHTML = '<option value="">全部仓库</option>' + 
                list.map(w => (
                    `<option value="${w.id}" ${w.id == selectedId ? 'selected' : ''}>${w.name || ('仓库#' + w.id)}</option>`
                )).join('');
            
            state.warehouseId = selectedId ? Number(selectedId) : null;
            
        } catch (err) {
            console.error('加载仓库失败:', err);
        }
    }

    // 加载预警数据
    async function loadAlerts() {
        try {
            showLoading();
            
            const params = new URLSearchParams();
            if (state.warehouseId) {
                params.set('warehouse_id', state.warehouseId);
            }
            params.set('page', state.currentPage);
            params.set('page_size', state.pageSize);
            params.set('alert_level', state.alertLevel);
            params.set('warning_threshold', state.warningThreshold);
            params.set('critical_threshold', state.criticalThreshold);
            
            const data = await api(`/api/alerts/list?${params.toString()}`, { method: "GET" });
            
            if (data.success) {
                updateStats(data.stats);
                renderTable(data.data || []);
                state.totalItems = data.total || 0;
                state.totalPages = Math.ceil(state.totalItems / state.pageSize);
                updatePagination();
            }
        } catch (err) {
            console.error('加载预警数据失败:', err);
            showError('加载失败：' + err.message);
        }
    }

    // 更新统计数据
    function updateStats(stats) {
        if (el.criticalCount) el.criticalCount.textContent = stats.critical || 0;
        if (el.warningCount) el.warningCount.textContent = stats.warning || 0;
        if (el.normalCount) el.normalCount.textContent = stats.normal || 0;
    }

    // 渲染表格
    function renderTable(items) {
        if (!items || items.length === 0) {
            el.tableContent.innerHTML = `
                <div class="empty-state" style="text-align: center; padding: 60px; color: #868e96;">
                    <p style="font-size: 48px; margin-bottom: 20px;">✅</p>
                    <p>暂无预警商品</p>
                </div>
            `;
            // 即使没有数据也要更新记录数
            el.totalCount.textContent = '共 0 条记录';
            return;
        }
        
        // 先更新记录数
        el.totalCount.textContent = `共 ${state.totalItems} 条记录`;
        
        // 获取阈值设置
        const warningThreshold = state.warningThreshold || 90;
        const criticalThreshold = state.criticalThreshold || 180;
        
        let html = `
            <table class="data-table">
                <thead>
                    <tr>
                        <th>商品名称</th>
                        <th>规格</th>
                        <th>SKU</th>
                        <th>仓库</th>
                        <th>库位</th>
                        <th>数量</th>
                        <th>入库时间</th>
                        <th>库龄(天)</th>
                        <th>预警级别</th>
                    </tr>
                </thead>
                <tbody>
        `;
        
        items.forEach(item => {
            const age = item.age_days || 0;
            let alertClass = 'alert-normal';
            let alertText = '正常';
            
            if (age > criticalThreshold) {
                alertClass = 'alert-critical';
                alertText = '严重';
            } else if (age > warningThreshold) {
                alertClass = 'alert-warning';
                alertText = '一般';
            }
            
            html += `
                <tr>
                    <td><strong>${item.name || '-'}</strong></td>
                    <td>${item.spec_name || '-'}</td>
                    <td>${item.sku || '-'}</td>
                    <td>${item.warehouse_name || '-'}</td>
                    <td>${item.location || '-'}</td>
                    <td>${item.quantity || 0}</td>
                    <td>${formatDate(item.created_at)}</td>
                    <td>${age}</td>
                    <td><span class="alert-badge ${alertClass}">${alertText}</span></td>
                </tr>
            `;
        });
        
        html += '</tbody></table>';
        el.tableContent.innerHTML = html;
    }

    // 更新分页
    function updatePagination() {
        // 始终更新记录数显示
        el.totalCount.textContent = `共 ${state.totalItems} 条记录`;
        
        if (state.totalPages <= 1) {
            el.pagination.style.display = 'none';
            return;
        }
        
        el.pagination.style.display = 'flex';
        el.pageInfo.textContent = `第 ${state.currentPage} / ${state.totalPages} 页`;
        el.prevPage.disabled = state.currentPage <= 1;
        el.nextPage.disabled = state.currentPage >= state.totalPages;
    }

    // 显示加载中
    function showLoading() {
        el.tableContent.innerHTML = `
            <div class="loading-spinner" style="text-align: center; padding: 60px;">
                <p>⏳ 正在加载预警数据...</p>
            </div>
        `;
    }

    // 显示错误
    function showError(message) {
        el.tableContent.innerHTML = `
            <div class="error-message" style="text-align: center; padding: 60px; color: #e03131;">
                <p style="font-size: 48px; margin-bottom: 20px;">❌</p>
                <p>${message}</p>
            </div>
        `;
    }

    // 格式化日期
    function formatDate(dateStr) {
        if (!dateStr) return '-';
        try {
            const date = new Date(dateStr);
            return date.toLocaleDateString('zh-CN');
        } catch (e) {
            return dateStr;
        }
    }

    // 保存状态
    function saveState() {
        localStorage.setItem('alertsWarehouseId', state.warehouseId);
        localStorage.setItem('alertsAlertLevel', state.alertLevel);
    }

    // 恢复状态
    function restoreState() {
        const savedAlertLevel = localStorage.getItem('alertsAlertLevel');
        if (savedAlertLevel && el.alertLevel) {
            el.alertLevel.value = savedAlertLevel;
            state.alertLevel = savedAlertLevel;
        }
        
        // 恢复阈值设置
        const savedWarningThreshold = localStorage.getItem('warningThreshold');
        const savedCriticalThreshold = localStorage.getItem('criticalThreshold');
        if (savedWarningThreshold) {
            state.warningThreshold = parseInt(savedWarningThreshold) || 90;
        }
        if (savedCriticalThreshold) {
            state.criticalThreshold = parseInt(savedCriticalThreshold) || 180;
        }
    }

    // 加载阈值设置（从服务器）
    async function loadThresholdSettings() {
        try {
            const data = await api('/api/alerts/thresholds', { method: 'GET' });
            if (data.success) {
                state.warningThreshold = data.warning_threshold || 90;
                state.criticalThreshold = data.critical_threshold || 180;
                
                // 更新输入框
                if (el.warningThresholdInput) {
                    el.warningThresholdInput.value = state.warningThreshold;
                }
                if (el.criticalThresholdInput) {
                    el.criticalThresholdInput.value = state.criticalThreshold;
                }
                
                // 更新统计卡片标签
                updateStatLabels();
            }
        } catch (err) {
            console.error('加载阈值设置失败:', err);
        }
    }

    // 保存阈值设置
    async function saveThresholdSettings() {
        try {
            const warningThreshold = parseInt(el.warningThresholdInput.value) || 90;
            const criticalThreshold = parseInt(el.criticalThresholdInput.value) || 180;
            
            // 验证阈值
            if (warningThreshold >= criticalThreshold) {
                alert('一般预警阈值必须小于严重预警阈值');
                return;
            }
            if (warningThreshold < 1 || criticalThreshold < 1) {
                alert('阈值必须大于0');
                return;
            }
            
            const data = await api('/api/alerts/thresholds', {
                method: 'POST',
                body: JSON.stringify({
                    warning_threshold: warningThreshold,
                    critical_threshold: criticalThreshold
                })
            });
            
            if (data.success) {
                state.warningThreshold = warningThreshold;
                state.criticalThreshold = criticalThreshold;
                
                // 保存到localStorage
                localStorage.setItem('warningThreshold', warningThreshold);
                localStorage.setItem('criticalThreshold', criticalThreshold);
                
                // 更新统计卡片标签
                updateStatLabels();
                
                // 重新加载数据
                loadAlerts();
                
                alert('阈值设置已保存');
            }
        } catch (err) {
            console.error('保存阈值设置失败:', err);
            alert('保存失败：' + err.message);
        }
    }

    // 更新统计卡片标签
    function updateStatLabels() {
        const criticalLabel = document.querySelector('.stat-card.critical h3');
        const warningLabel = document.querySelector('.stat-card.warning h3');
        const normalLabel = document.querySelector('.stat-card.normal h3');
        
        if (criticalLabel) {
            criticalLabel.textContent = `严重预警 (>${state.criticalThreshold}天)`;
        }
        if (warningLabel) {
            warningLabel.textContent = `一般预警 (${state.warningThreshold}-${state.criticalThreshold}天)`;
        }
        if (normalLabel) {
            normalLabel.textContent = `正常库存 (<${state.warningThreshold}天)`;
        }
    }

    // 导出报表
    async function exportReport() {
        try {
            const params = new URLSearchParams();
            if (state.warehouseId) {
                params.set('warehouse_id', state.warehouseId);
            }
            params.set('alert_level', state.alertLevel);
            params.set('warning_threshold', state.warningThreshold);
            params.set('critical_threshold', state.criticalThreshold);
            
            const response = await fetch(`/api/alerts/export?${params.toString()}`, {
                credentials: "same-origin"
            });
            
            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.message || '导出失败');
            }
            
            const blob = await response.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `库存预警报表_${new Date().toISOString().slice(0,10)}.xlsx`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
        } catch (err) {
            alert('导出失败：' + err.message);
        }
    }

    function bindEvents() {
        el.refreshBtn.addEventListener('click', () => {
            loadAlerts();
            saveState();
        });

        el.exportBtn.addEventListener('click', exportReport);

        el.warehouseSelect.addEventListener('change', async () => {
            const newWarehouseId = el.warehouseSelect.value ? Number(el.warehouseSelect.value) : null;
            state.warehouseId = newWarehouseId;
            
            // 保存到localStorage
            if (newWarehouseId) {
                localStorage.setItem('lastWarehouseId', String(newWarehouseId));
            }
            
            // 调用后端API同步仓库状态
            try {
                await api('/api/context/update_warehouse', {
                    method: 'POST',
                    body: JSON.stringify({ warehouse_id: newWarehouseId || 0 })
                });
                console.log('[仓库切换] 已同步到后端，仓库ID:', newWarehouseId);
            } catch (err) {
                console.error('[仓库切换] 同步失败:', err);
            }
            
            state.currentPage = 1;
            loadAlerts();
            saveState();
        });

        el.alertLevel.addEventListener('change', () => {
            state.alertLevel = el.alertLevel.value;
            state.currentPage = 1;
            loadAlerts();
            saveState();
        });

        el.prevPage.addEventListener('click', () => {
            if (state.currentPage > 1) {
                state.currentPage--;
                loadAlerts();
            }
        });

        el.nextPage.addEventListener('click', () => {
            if (state.currentPage < state.totalPages) {
                state.currentPage++;
                loadAlerts();
            }
        });
        
        // 阈值设置保存按钮
        if (el.saveThresholdBtn) {
            el.saveThresholdBtn.addEventListener('click', saveThresholdSettings);
        }
    }

    async function init() {
        pickElements();
        restoreState();
        await loadWarehouses();
        await loadThresholdSettings();
        bindEvents();
        await loadAlerts();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
