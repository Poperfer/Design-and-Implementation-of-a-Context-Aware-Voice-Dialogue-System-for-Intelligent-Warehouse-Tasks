/**
 * 数据看板页面 JavaScript
 */

(function() {
    "use strict";

    const state = {
        user: window.userInfo || {},
        warehouseId: null,
        charts: {}
    };

    const el = {};

    function pickElements() {
        el.warehouseSelect = document.getElementById('warehouseSelect');
        el.dateRange = document.getElementById('dateRange');
        el.refreshBtn = document.getElementById('refreshBtn');
        el.kpiProducts = document.getElementById('kpiProducts');
        el.kpiQuantity = document.getElementById('kpiQuantity');
        el.kpiLocations = document.getElementById('kpiLocations');
        el.kpiAlerts = document.getElementById('kpiAlerts');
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
            let selectedId = list[0].id;
            
            if (savedWarehouseId) {
                const found = list.find(w => String(w.id) === savedWarehouseId);
                if (found) selectedId = found.id;
            }
            
            el.warehouseSelect.innerHTML = list.map(w => (
                `<option value="${w.id}" ${w.id == selectedId ? 'selected' : ''}>${w.name || ('仓库#' + w.id)}</option>`
            )).join('');
            
            state.warehouseId = Number(selectedId);
            
        } catch (err) {
            console.error('加载仓库失败:', err);
        }
    }

    // 加载看板数据
    async function loadDashboardData() {
        try {
            const params = new URLSearchParams();
            if (state.warehouseId && state.warehouseId > 0) {
                params.set('warehouse_id', state.warehouseId);
            }
            params.set('days', el.dateRange ? el.dateRange.value : 30);
            
            console.log('[DEBUG] 加载看板数据，参数:', params.toString());
            const data = await api(`/api/dashboard/data?${params.toString()}`, { method: "GET" });
            console.log('[DEBUG] 看板数据返回:', data);
            
            if (data.success) {
                updateKPIs(data.data);
                updateCharts(data.data);
            }
        } catch (err) {
            console.error('加载看板数据失败:', err);
        }
    }

    // 更新 KPI 显示
    function updateKPIs(data) {
        if (el.kpiProducts) el.kpiProducts.textContent = data.product_count || 0;
        if (el.kpiQuantity) el.kpiQuantity.textContent = data.total_quantity || 0;
        if (el.kpiLocations) el.kpiLocations.textContent = data.location_count || 0;
        if (el.kpiAlerts) el.kpiAlerts.textContent = data.alert_count || 0;
    }

    // 更新图表
    function updateCharts(data) {
        // 检查echarts是否可用
        if (typeof window.echarts === 'undefined' || !window.echarts) {
            console.warn('ECharts不可用，使用简化图表显示');
            updateChartsSimple(data);
            return;
        }
        
        try {
            // 类别分布饼图
            if (state.charts.category) {
                state.charts.category.dispose();
            }
            const categoryEl = document.getElementById('chartCategory');
            if (categoryEl) {
                state.charts.category = window.echarts.init(categoryEl);
                state.charts.category.setOption({
                    tooltip: { trigger: 'item' },
                    series: [{
                        type: 'pie',
                        radius: ['40%', '70%'],
                        data: data.category_distribution || []
                    }]
                });
            }

            // 位置分布柱状图
            if (state.charts.location) {
                state.charts.location.dispose();
            }
            const locationEl = document.getElementById('chartLocation');
            if (locationEl) {
                state.charts.location = window.echarts.init(locationEl);
                state.charts.location.setOption({
                    tooltip: { trigger: 'axis' },
                    xAxis: { type: 'category', data: (data.location_distribution || []).map(d => d.name) },
                    yAxis: { type: 'value' },
                    series: [{
                        type: 'bar',
                        data: (data.location_distribution || []).map(d => d.value)
                    }]
                });
            }

            // 库龄分布
            if (state.charts.age) {
                state.charts.age.dispose();
            }
            const ageEl = document.getElementById('chartAge');
            if (ageEl) {
                state.charts.age = window.echarts.init(ageEl);
                state.charts.age.setOption({
                    tooltip: { trigger: 'axis' },
                    xAxis: { type: 'category', data: ['<30天', '30-60天', '60-90天', '90-180天', '>180天'] },
                    yAxis: { type: 'value' },
                    series: [{
                        type: 'bar',
                        data: data.age_distribution || [0, 0, 0, 0, 0],
                        itemStyle: {
                            color: (params) => {
                                const colors = ['#2b8a3e', '#40c057', '#fcc419', '#ff922b', '#e03131'];
                                return colors[params.dataIndex];
                            }
                        }
                    }]
                });
            }

            // 状态分布
            if (state.charts.status) {
                state.charts.status.dispose();
            }
            const statusEl = document.getElementById('chartStatus');
            if (statusEl) {
                state.charts.status = window.echarts.init(statusEl);
                state.charts.status.setOption({
                    tooltip: { trigger: 'item' },
                    legend: { bottom: '5%' },
                    series: [{
                        type: 'pie',
                        radius: '60%',
                        data: data.status_distribution || []
                    }]
                });
            }
        } catch (err) {
            console.error('ECharts渲染失败:', err);
            updateChartsSimple(data);
        }
    }
    
    // 简化图表显示（无ECharts时使用）
    function updateChartsSimple(data) {
        // 类别分布
        const categoryEl = document.getElementById('chartCategory');
        if (categoryEl) {
            const categoryData = data.category_distribution || [];
            categoryEl.innerHTML = '<div style="padding: 10px;">' + 
                categoryData.map(d => `<div style="margin: 5px 0;"><strong>${d.name}</strong>: ${d.value} 件</div>`).join('') +
                '</div>';
        }
        
        // 位置分布
        const locationEl = document.getElementById('chartLocation');
        if (locationEl) {
            const locationData = data.location_distribution || [];
            locationEl.innerHTML = '<div style="padding: 10px;">' + 
                locationData.map(d => `<div style="margin: 5px 0;"><strong>${d.name}</strong>: ${d.value} 件</div>`).join('') +
                '</div>';
        }
        
        // 库龄分布
        const ageEl = document.getElementById('chartAge');
        if (ageEl) {
            const ageData = data.age_distribution || [0, 0, 0, 0, 0];
            const ageLabels = ['<30天', '30-60天', '60-90天', '90-180天', '>180天'];
            ageEl.innerHTML = '<div style="padding: 10px;">' + 
                ageData.map((v, i) => `<div style="margin: 5px 0;"><strong>${ageLabels[i]}</strong>: ${v} 件</div>`).join('') +
                '</div>';
        }
        
        // 状态分布
        const statusEl = document.getElementById('chartStatus');
        if (statusEl) {
            const statusData = data.status_distribution || [];
            statusEl.innerHTML = '<div style="padding: 10px;">' + 
                statusData.map(d => `<div style="margin: 5px 0;"><strong>${d.name}</strong>: ${d.value} 件</div>`).join('') +
                '</div>';
        }
    }

    // 保存状态
    function saveState() {
        localStorage.setItem('dashboardWarehouseId', state.warehouseId);
        localStorage.setItem('dashboardDateRange', el.dateRange.value);
    }

    // 恢复状态
    function restoreState() {
        const savedDateRange = localStorage.getItem('dashboardDateRange');
        if (savedDateRange && el.dateRange) {
            el.dateRange.value = savedDateRange;
        }
    }

    function bindEvents() {
        el.refreshBtn.addEventListener('click', () => {
            loadDashboardData();
            saveState();
        });

        el.warehouseSelect.addEventListener('change', async () => {
            const newWarehouseId = Number(el.warehouseSelect.value) || null;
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
            
            loadDashboardData();
            saveState();
        });

        el.dateRange.addEventListener('change', () => {
            loadDashboardData();
            saveState();
        });

        window.addEventListener('resize', () => {
            Object.values(state.charts).forEach(chart => {
                if (chart && chart.resize) chart.resize();
            });
        });
    }

    // 等待ECharts加载完成
    function waitForECharts(maxWait = 5000) {
        return new Promise((resolve) => {
            if (typeof window.echarts !== 'undefined' && window.echarts) {
                resolve(true);
                return;
            }
            
            const startTime = Date.now();
            const checkInterval = setInterval(() => {
                if (typeof window.echarts !== 'undefined' && window.echarts) {
                    clearInterval(checkInterval);
                    resolve(true);
                } else if (Date.now() - startTime > maxWait) {
                    clearInterval(checkInterval);
                    console.warn('ECharts加载超时，使用简化图表');
                    resolve(false);
                }
            }, 100);
        });
    }

    async function init() {
        pickElements();
        restoreState();
        await loadWarehouses();
        bindEvents();
        
        // 等待ECharts加载
        const echartsLoaded = await waitForECharts();
        if (echartsLoaded) {
            console.log('[Dashboard] ECharts已就绪');
        }
        
        await loadDashboardData();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
