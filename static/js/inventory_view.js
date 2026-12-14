/**
 * 库存查看页面 JavaScript
 * 提供完整的库存查看、搜索、分页、编辑和删除功能
 */

(function() {
    "use strict";

    // 状态管理
    const state = {
        user: window.userInfo || {},
        warehouseId: null,
        currentPage: 1,
        pageSize: 20,
        totalItems: 0,
        totalPages: 0,
        searchTerm: '',
        editingItemId: null  // 当前编辑的商品ID
    };

    // DOM 元素引用
    const el = {};

    /**
     * 获取 DOM 元素引用
     */
    function pickElements() {
        el.warehouseSelect = document.getElementById('warehouseSelect');
        el.productSearch = document.getElementById('productSearch');
        el.searchBtn = document.getElementById('searchBtn');
        el.refreshBtn = document.getElementById('refreshBtn');
        el.tableContent = document.getElementById('tableContent');
        el.totalCount = document.getElementById('totalCount');
        el.totalRecords = document.getElementById('totalRecords');
        el.pagination = document.getElementById('pagination');
        el.prevPage = document.getElementById('prevPage');
        el.nextPage = document.getElementById('nextPage');
        el.pageInfo = document.getElementById('pageInfo');
        el.currentWarehouseName = document.getElementById('currentWarehouseName');
        el.warehouseInfo = document.getElementById('warehouseInfo');
        el.pageSizeSelect = document.getElementById('pageSizeSelect');
        el.pageJumpInput = document.getElementById('pageJumpInput');
        el.pageJumpBtn = document.getElementById('pageJumpBtn');
    }

    /**
     * API调用封装
     */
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

    /**
     * 加载仓库列表
     */
    async function loadWarehouses() {
        try {
            const res = await api("/api/warehouses", { method: "GET" });
            const list = (res.warehouses || []).filter(w => w && (w.id || w.id === 0));
            
            if (!list.length) {
                el.warehouseSelect.innerHTML = '<option value="">默认仓库</option>';
                return;
            }
            
            el.warehouseSelect.innerHTML = list.map(w => (
                `<option value="${w.id}">${w.name || ('仓库#' + w.id)}</option>`
            )).join("");
            
            // 恢复上次选择的仓库（优先localStorage，其次用户配置）
            const savedWarehouseId = localStorage.getItem('lastWarehouseId');
            const defaultId = savedWarehouseId && list.find(w => String(w.id) === savedWarehouseId) 
                ? Number(savedWarehouseId) 
                : Number(list[0].id);
            
            state.warehouseId = defaultId;
            el.warehouseSelect.value = String(defaultId);
            
            // 更新当前仓库名称显示
            const selectedWarehouse = list.find(w => w.id === defaultId);
            if (el.currentWarehouseName) {
                if (selectedWarehouse) {
                    el.currentWarehouseName.textContent = selectedWarehouse.name || ('仓库#' + selectedWarehouse.id);
                } else {
                    el.currentWarehouseName.textContent = list[0].name || ('仓库#' + list[0].id);
                }
            }
            
            // 加载初始库存数据
            loadInventory();
            
        } catch (err) {
            console.error('加载仓库列表失败:', err);
            el.warehouseSelect.innerHTML = '<option value="">加载失败</option>';
            showError('加载仓库列表失败：' + err.message);
        }
    }

    /**
     * 加载库存列表
     */
    async function loadInventory() {
        try {
            showLoading();
            
            const params = new URLSearchParams();
            // 只有当warehouseId有效时才添加仓库筛选
            if (state.warehouseId && state.warehouseId > 0) {
                params.set('warehouse_id', state.warehouseId);
            }
            params.set('page', state.currentPage);
            params.set('page_size', state.pageSize);
            
            // 使用通用搜索参数
            if (state.searchTerm) {
                params.set('search', state.searchTerm);
            }
            
            console.log('[DEBUG] 加载库存，参数:', params.toString());
            const data = await api(`/api/inventory/list?${params.toString()}`, { method: "GET" });
            console.log('[DEBUG] 库存数据返回:', data);
            
            const items = data.data || [];
            state.totalItems = data.total || 0;
            state.totalPages = Math.ceil(state.totalItems / state.pageSize) || 1;
            
            updatePagination();
            renderTable(items);
            
        } catch (err) {
            console.error('加载库存失败:', err);
            showError('加载库存数据失败：' + err.message);
        }
    }

    /**
     * 渲染库存表格
     */
    function renderTable(items) {
        if (!items || items.length === 0) {
            showEmpty();
            return;
        }
        
        let html = `
            <table class="data-table">
                <thead>
                    <tr>
                        <th width="5%">ID</th>
                        <th width="10%">商品名</th>
                        <th width="8%">规格</th>
                        <th width="5%">单位</th>
                        <th width="5%">数量</th>
                        <th width="7%">库位</th>
                        <th width="7%">类别</th>
                        <th width="6%">价格</th>
                        <th width="6%">保质期</th>
                        <th width="8%">批次号</th>
                        <th width="7%">操作人</th>
                        <th width="10%">入库时间</th>
                        <th width="5%">状态</th>
                        <th width="11%">操作</th>
                    </tr>
                </thead>
                <tbody>
        `;
        
        items.forEach(item => {
            const statusClass = getStockStatusClass(item);
            const statusText = getStockStatusText(item);
            
            // 格式化保质期显示
            let expiryDisplay = '-';
            if (item.expiry_days) {
                const remaining = item.remaining_days !== undefined ? item.remaining_days : item.expiry_days;
                const expiryClass = remaining < 7 ? 'expiry-warning' : (remaining < 30 ? 'expiry-caution' : '');
                expiryDisplay = `<span class="${expiryClass}">${remaining}天</span>`;
            }
            
            // 格式化价格显示
            const priceDisplay = item.price && item.price !== '未设置' ? `¥${item.price}` : '-';
            
            // 格式化上架状态
            const onSaleText = item.is_on_sale === 1 ? '上架' : '下架';
            const onSaleClass = item.is_on_sale === 1 ? 'status-on' : 'status-off';
            
            html += `
                <tr data-id="${item.id}">
                    <td>${item.id || '-'}</td>
                    <td><strong>${item.name || '-'}</strong></td>
                    <td>${item.spec_name || '-'}</td>
                    <td>${item.sku || '个'}</td>
                    <td>${item.quantity ?? 0}</td>
                    <td>${item.location || '-'}</td>
                    <td>${item.category || '-'}</td>
                    <td>${priceDisplay}</td>
                    <td>${expiryDisplay}</td>
                    <td>${item.batch_number || '-'}</td>
                    <td>${item.user || '-'}</td>
                    <td>${formatDate(item.created_at)}</td>
                    <td><span class="stock-status ${statusClass}">${statusText}</span></td>
                    <td class="action-cell">
                        <button class="btn btn-sm btn-primary" onclick="editItem(${item.id})" title="编辑">✏️</button>
                        <button class="btn btn-sm btn-danger" onclick="deleteItem(${item.id}, '${item.name}')" title="删除">🗑️</button>
                    </td>
                </tr>
            `;
        });
        
        html += '</tbody></table>';
        el.tableContent.innerHTML = html;
    }

    /**
     * 获取库存状态样式类
     */
    function getStockStatusClass(item) {
        const quantity = item.quantity || 0;
        if (quantity <= 10) return 'status-low';
        if (quantity > 100) return 'status-normal';
        return 'status-expiring';
    }

    /**
     * 获取库存状态文本
     */
    function getStockStatusText(item) {
        const quantity = item.quantity || 0;
        if (quantity <= 10) return '库存紧张';
        if (quantity > 100) return '充足';
        return '正常';
    }

    /**
     * 格式化日期
     */
    function formatDate(dateStr) {
        if (!dateStr || dateStr === '-') return '-';
        try {
            const date = new Date(dateStr);
            return date.toLocaleString('zh-CN', {
                year: 'numeric',
                month: '2-digit',
                day: '2-digit',
                hour: '2-digit',
                minute: '2-digit'
            });
        } catch (e) {
            return dateStr;
        }
    }

    /**
     * 更新分页控件
     */
    function updatePagination() {
        // 更新总记录数显示（两个位置）
        el.totalCount.textContent = `共 ${state.totalItems} 条记录`;
        if (el.totalRecords) {
            el.totalRecords.textContent = `共 ${state.totalItems} 条记录`;
        }
        
        if (state.totalPages <= 1) {
            el.pagination.style.display = 'none';
            return;
        }
        
        el.pagination.style.display = 'flex';
        el.pageInfo.textContent = `第 ${state.currentPage} / ${state.totalPages} 页`;
        el.prevPage.disabled = state.currentPage <= 1;
        el.nextPage.disabled = state.currentPage >= state.totalPages;
        
        // 更新页码跳转输入框
        if (el.pageJumpInput) {
            el.pageJumpInput.value = state.currentPage;
            el.pageJumpInput.max = state.totalPages;
        }
    }

    /**
     * 显示加载中
     */
    function showLoading() {
        el.tableContent.innerHTML = `
            <div class="loading-spinner">
                <p>⏳ 正在加载库存数据...</p>
            </div>
        `;
    }

    /**
     * 显示空状态
     */
    function showEmpty() {
        el.tableContent.innerHTML = `
            <div class="empty-state">
                <p style="font-size: 48px; margin-bottom: 20px;">📦</p>
                <p>暂无库存数据</p>
                <p style="font-size: 13px; color: #999; margin-top: 10px;">
                    当前筛选条件下没有找到相关库存记录
                </p>
            </div>
        `;
        el.totalCount.textContent = '共 0 条记录';
    }

    /**
     * 显示错误信息
     */
    function showError(message) {
        el.tableContent.innerHTML = `
            <div class="error-message">
                <p style="font-size: 48px; margin-bottom: 20px;">❌</p>
                <p>${message}</p>
                <button class="btn btn-primary" onclick="loadInventory()" style="margin-top: 20px;">
                    🔄 重试
                </button>
            </div>
        `;
    }

    // ==================== 弹窗功能 ====================
    
    /**
     * 打开新增商品弹窗
     */
    function openAddProductModal() {
        const modal = document.getElementById('addProductModal');
        const warehouseSelect = document.getElementById('addProductWarehouse');
        
        // 加载仓库列表到弹窗的下拉框
        api("/api/warehouses", { method: "GET" }).then(res => {
            const list = (res.warehouses || []).filter(w => w && (w.id || w.id === 0));
            if (list.length) {
                warehouseSelect.innerHTML = '<option value="">请选择仓库</option>' + 
                    list.map(w => `<option value="${w.id}" ${w.id === state.warehouseId ? 'selected' : ''}>${w.name || ('仓库#' + w.id)}</option>`).join('');
            }
        });
        
        modal.style.display = 'flex';
    }
    
    /**
     * 关闭新增商品弹窗
     */
    function closeAddProductModal() {
        document.getElementById('addProductModal').style.display = 'none';
        document.getElementById('addProductForm').reset();
    }
    
    /**
     * 打开新增仓库弹窗
     */
    function openAddWarehouseModal() {
        document.getElementById('addWarehouseModal').style.display = 'flex';
    }
    
    /**
     * 关闭新增仓库弹窗
     */
    function closeAddWarehouseModal() {
        document.getElementById('addWarehouseModal').style.display = 'none';
        document.getElementById('addWarehouseForm').reset();
    }
    
    /**
     * 处理新增商品表单提交
     */
    function handleAddProductSubmit(e) {
        e.preventDefault();
        
        // 获取所有表单字段
        const name = document.getElementById('addProductName').value.trim();
        const specName = document.getElementById('addProductSpecName').value.trim();
        const quantity = parseInt(document.getElementById('addProductQuantity').value, 10);
        const location = document.getElementById('addProductLocation').value.trim();
        const sku = document.getElementById('addProductSku').value.trim();
        const category = document.getElementById('addProductCategory').value.trim();
        const expiryDays = document.getElementById('addProductExpiryDays').value;
        const batchNumber = document.getElementById('addProductBatchNumber').value.trim();
        const price = document.getElementById('addProductPrice').value.trim();
        const isOnSale = parseInt(document.getElementById('addProductIsOnSale').value, 10);
        const description = document.getElementById('addProductDescription').value.trim();
        const warehouseId = parseInt(document.getElementById('addProductWarehouse').value, 10);
        
        // 验证必填字段
        if (!name) {
            alert('请输入商品名称！');
            return;
        }
        if (isNaN(quantity) || quantity <= 0) {
            alert('数量必须大于0！');
            return;
        }
        if (!location) {
            alert('请输入货位！');
            return;
        }
        if (!warehouseId) {
            alert('请选择所属仓库！');
            return;
        }
        
        // 构建请求数据
        const data = {
            name: name,
            spec_name: specName || null,
            quantity: quantity,
            location: location,
            sku: sku || '个',
            category: category || null,
            expiry_days: expiryDays ? parseInt(expiryDays, 10) : null,
            batch_number: batchNumber || null,
            price: price || null,
            is_on_sale: isOnSale,
            description: description || null,
            warehouse_id: warehouseId
        };
        
        console.log('[新增商品] 提交数据:', data);
        
        api('/api/inventory/add', {
            method: 'POST',
            body: JSON.stringify(data)
        }).then(() => {
            alert('商品添加成功！');
            closeAddProductModal();
            loadInventory(); // 刷新库存列表
        }).catch(err => {
            alert('添加商品失败：' + err.message);
        });
    }
    
    /**
     * 处理新增仓库表单提交
     */
    function handleAddWarehouseSubmit(e) {
        e.preventDefault();
        
        const name = document.getElementById('addWarehouseName').value.trim();
        const description = document.getElementById('addWarehouseDescription').value.trim();
        const location = document.getElementById('addWarehouseLocation').value.trim();
        const manager = document.getElementById('addWarehouseManager').value.trim();
        const capacity = document.getElementById('addWarehouseCapacity').value;
        const status = document.getElementById('addWarehouseStatus').value;
        
        if (!name) {
            alert('请输入仓库名称！');
            return;
        }
        
        const data = {
            name: name,
            description: description || null,
            location: location || null,
            manager: manager || null,
            capacity: capacity ? parseInt(capacity, 10) : null,
            status: status
        };
        
        console.log('[新增仓库] 提交数据:', data);
        
        api('/api/warehouses', {
            method: 'POST',
            body: JSON.stringify(data)
        }).then(() => {
            alert('仓库创建成功！');
            closeAddWarehouseModal();
            loadWarehouses(); // 刷新仓库列表
        }).catch(err => {
            alert('创建仓库失败：' + err.message);
        });
    }
    
    // 将关闭函数暴露到全局作用域供HTML调用
    window.closeAddProductModal = closeAddProductModal;
    window.closeAddWarehouseModal = closeAddWarehouseModal;
    
    /**
     * 绑定事件处理
     */
    function bindEvents() {
        // 仓库切换
        el.warehouseSelect.addEventListener('change', async function() {
            const newWarehouseId = Number(el.warehouseSelect.value);
            if (newWarehouseId) {
                state.warehouseId = newWarehouseId;
                state.currentPage = 1;
                
                // 保存选择的仓库到 localStorage
                localStorage.setItem('lastWarehouseId', String(newWarehouseId));
                
                // 更新显示的仓库名
                const selectedOption = el.warehouseSelect.options[el.warehouseSelect.selectedIndex];
                if (el.currentWarehouseName) {
                    el.currentWarehouseName.textContent = selectedOption.text;
                }
                
                // 调用后端API同步仓库状态（保存到数据库和DSM上下文）
                try {
                    await api('/api/context/update_warehouse', {
                        method: 'POST',
                        body: JSON.stringify({ warehouse_id: newWarehouseId })
                    });
                    console.log('[仓库切换] 已同步到后端:', newWarehouseId);
                } catch (err) {
                    console.error('[仓库切换] 同步失败:', err);
                }
                
                loadInventory();
            }
        });
        
        // 搜索按钮
        el.searchBtn.addEventListener('click', function() {
            state.searchTerm = el.productSearch.value.trim();
            state.currentPage = 1;
            loadInventory();
        });
        
        // 刷新按钮
        el.refreshBtn.addEventListener('click', function() {
            state.searchTerm = el.productSearch.value.trim();
            state.currentPage = 1;
            loadInventory();
        });
        
        // 回车键搜索
        el.productSearch.addEventListener('keypress', function(e) {
            if (e.key === 'Enter') {
                el.searchBtn.click();
            }
        });
        
        // 分页按钮
        el.prevPage.addEventListener('click', function() {
            if (state.currentPage > 1) {
                state.currentPage--;
                loadInventory();
                window.scrollTo({ top: 0, behavior: 'smooth' });
            }
        });
        
        el.nextPage.addEventListener('click', function() {
            if (state.currentPage < state.totalPages) {
                state.currentPage++;
                loadInventory();
                window.scrollTo({ top: 0, behavior: 'smooth' });
            }
        });
        
        // 每页显示数量选择
        if (el.pageSizeSelect) {
            el.pageSizeSelect.addEventListener('change', function() {
                state.pageSize = parseInt(this.value, 10);
                state.currentPage = 1;
                loadInventory();
            });
        }
        
        // 页码跳转
        if (el.pageJumpBtn && el.pageJumpInput) {
            el.pageJumpBtn.addEventListener('click', function() {
                const targetPage = parseInt(el.pageJumpInput.value, 10);
                if (targetPage >= 1 && targetPage <= state.totalPages) {
                    state.currentPage = targetPage;
                    loadInventory();
                    window.scrollTo({ top: 0, behavior: 'smooth' });
                } else {
                    alert(`请输入有效的页码（1-${state.totalPages}）`);
                }
            });
            
            el.pageJumpInput.addEventListener('keypress', function(e) {
                if (e.key === 'Enter') {
                    el.pageJumpBtn.click();
                }
            });
        }
        
        // 创建仓库按钮
        const createWarehouseBtn = document.getElementById('createWarehouseBtn');
        if (createWarehouseBtn) {
            createWarehouseBtn.addEventListener('click', openAddWarehouseModal);
        }
        
        // 新增商品按钮
        const addProductBtn = document.getElementById('addProductBtn');
        if (addProductBtn) {
            addProductBtn.addEventListener('click', openAddProductModal);
        }
        
        // 弹窗表单提交
        const addProductForm = document.getElementById('addProductForm');
        if (addProductForm) {
            addProductForm.addEventListener('submit', handleAddProductSubmit);
        }
        
        const addWarehouseForm = document.getElementById('addWarehouseForm');
        if (addWarehouseForm) {
            addWarehouseForm.addEventListener('submit', handleAddWarehouseSubmit);
        }
    }

    // ==================== 编辑和删除功能 ====================
    
    /**
     * 打开编辑商品弹窗
     */
    window.editItem = async function(itemId) {
        try {
            // 获取商品详情
            const response = await api(`/api/inventory/get/${itemId}`, { method: 'GET' });
            if (!response.success) {
                alert('获取商品信息失败：' + (response.message || '未知错误'));
                return;
            }
            
            const item = response.data;
            state.editingItemId = itemId;
            
            // 填充编辑表单
            document.getElementById('editProductId').value = item.id;
            document.getElementById('editProductName').value = item.name || '';
            document.getElementById('editProductSpecName').value = item.spec_name || '';
            document.getElementById('editProductQuantity').value = item.quantity || 0;
            document.getElementById('editProductLocation').value = item.location || '';
            document.getElementById('editProductSku').value = item.sku || '个';
            document.getElementById('editProductCategory').value = item.category || '';
            document.getElementById('editProductExpiryDays').value = item.expiry_days || '';
            document.getElementById('editProductBatchNumber').value = item.batch_number || '';
            document.getElementById('editProductPrice').value = item.price || '';
            document.getElementById('editProductIsOnSale').value = item.is_on_sale !== undefined ? item.is_on_sale : 1;
            document.getElementById('editProductDescription').value = item.description || '';
            
            // 加载仓库列表
            const warehouseRes = await api('/api/warehouses', { method: 'GET' });
            const warehouseList = (warehouseRes.warehouses || []).filter(w => w && (w.id || w.id === 0));
            const warehouseSelect = document.getElementById('editProductWarehouse');
            warehouseSelect.innerHTML = '<option value="">请选择仓库</option>' + 
                warehouseList.map(w => `<option value="${w.id}" ${w.id === item.warehouse_id ? 'selected' : ''}>${w.name || ('仓库#' + w.id)}</option>`).join('');
            
            // 显示编辑弹窗
            document.getElementById('editProductModal').style.display = 'flex';
            
        } catch (err) {
            alert('加载商品信息失败：' + err.message);
        }
    };
    
    /**
     * 关闭编辑商品弹窗
     */
    window.closeEditProductModal = function() {
        document.getElementById('editProductModal').style.display = 'none';
        document.getElementById('editProductForm').reset();
        state.editingItemId = null;
    };
    
    /**
     * 处理编辑商品表单提交
     */
    async function handleEditProductSubmit(e) {
        e.preventDefault();
        
        if (!state.editingItemId) {
            alert('商品ID无效');
            return;
        }
        
        // 获取表单数据
        const data = {
            name: document.getElementById('editProductName').value.trim(),
            spec_name: document.getElementById('editProductSpecName').value.trim() || null,
            quantity: parseInt(document.getElementById('editProductQuantity').value, 10),
            location: document.getElementById('editProductLocation').value.trim(),
            sku: document.getElementById('editProductSku').value.trim() || '个',
            category: document.getElementById('editProductCategory').value.trim() || null,
            expiry_days: document.getElementById('editProductExpiryDays').value ? parseInt(document.getElementById('editProductExpiryDays').value, 10) : null,
            batch_number: document.getElementById('editProductBatchNumber').value.trim() || null,
            price: document.getElementById('editProductPrice').value.trim() || null,
            is_on_sale: parseInt(document.getElementById('editProductIsOnSale').value, 10),
            description: document.getElementById('editProductDescription').value.trim() || null,
            warehouse_id: parseInt(document.getElementById('editProductWarehouse').value, 10) || null
        };
        
        // 验证必填字段
        if (!data.name) {
            alert('请输入商品名称！');
            return;
        }
        if (isNaN(data.quantity) || data.quantity < 0) {
            alert('数量必须大于等于0！');
            return;
        }
        if (!data.location) {
            alert('请输入货位！');
            return;
        }
        
        console.log('[编辑商品] 提交数据:', data);
        
        try {
            const response = await api(`/api/inventory/update/${state.editingItemId}`, {
                method: 'PUT',
                body: JSON.stringify(data)
            });
            
            if (response.success) {
                alert('商品更新成功！');
                closeEditProductModal();
                loadInventory();
            } else {
                alert('更新失败：' + (response.message || '未知错误'));
            }
        } catch (err) {
            alert('更新失败：' + err.message);
        }
    }
    
    /**
     * 删除商品
     */
    window.deleteItem = async function(itemId, itemName) {
        if (!confirm(`确定要删除商品 "${itemName}" 吗？\n此操作不可恢复！`)) {
            return;
        }
        
        try {
            const response = await api(`/api/inventory/delete/${itemId}`, {
                method: 'DELETE'
            });
            
            if (response.success) {
                alert(response.message || '商品已删除');
                loadInventory();
            } else {
                alert('删除失败：' + (response.message || '未知错误'));
            }
        } catch (err) {
            alert('删除失败：' + err.message);
        }
    };

    /**
     * 初始化函数
     */
    function init() {
        pickElements();
        bindEvents();
        loadWarehouses();
        
        // 绑定编辑表单提交事件
        const editProductForm = document.getElementById('editProductForm');
        if (editProductForm) {
            editProductForm.addEventListener('submit', handleEditProductSubmit);
        }
        
        console.log('[库存查看页面] 初始化完成');
    }

    // 页面加载完成后初始化
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

})();
