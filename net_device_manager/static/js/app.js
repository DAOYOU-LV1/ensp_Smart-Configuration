/**
 * 网络设备自动配置备份系统 - 前端交互逻辑
 * 使用 jQuery + Bootstrap 5，通过 AJAX 异步请求与后端 API 交互
 *
 * API 接口对照（与 main.py 路由一致）：
 * GET    /api/devices                         获取设备列表
 * POST   /api/devices/<device>/test           测试设备连接
 * POST   /api/generate                        AI 生成 CLI 命令
 * POST   /api/execute                         执行 CLI 命令
 * POST   /api/config/get/<device>             获取设备运行配置
 * POST   /api/config/compare                  配置差异比较
 * GET    /api/backups/<device>                查询备份列表
 * POST   /api/backups/<device>/create         创建备份
 * GET    /api/backups/<device>/<filename>     获取备份内容
 * POST   /api/backups/<device>/<filename>/delete  删除备份
 * GET    /api/backups/stats                   备份存储统计
 * POST   /api/ai/analyze                      AI 分析配置
 * POST   /api/ai/suggestions                  AI 优化建议
 * POST   /api/ai/detect                       AI 异常检测
 * POST   /api/ai/explain                      AI 命令解释
 * GET    /api/user/info                       获取当前用户信息
 */

$(document).ready(function () {
    // ==================== 全局状态 ====================
    var AppState = {
        devices: [],                // 设备列表缓存
        deviceStatus: [],           // 设备状态缓存
        currentDevice: null,        // 当前选中的设备名称
        currentPage: 'dashboard',   // 当前页面
        backupsCache: {},           // 备份列表缓存 { device_name: [...] }
        userPermissions: []         // 当前用户权限列表
    };

    // ==================== 初始化 ====================
    init();

    function init() {
        bindNavigation();       // 绑定导航事件
        bindDashboardEvents();  // 绑定仪表盘事件
        bindDeviceEvents();     // 绑定设备管理事件
        bindCommandEvents();    // 绑定命令中心事件
        bindBackupEvents();     // 绑定备份管理事件
        bindScanEvents();       // 绑定网络扫描事件
        bindConfigEvents();     // 绑定配置查看事件
        bindUserEvents();       // 绑定用户管理事件
        loadUserInfo();         // 加载用户信息
        loadDevices();          // 加载设备列表
    }

    // ==================== 通用工具函数 ====================

    /**
     * 显示 Toast 消息提示
     * @param {string} message - 消息内容
     * @param {string} type - 消息类型: success / error / warning / info
     * @param {string} title - 标题
     */
    function showToast(message, type, title) {
        type = type || 'info';
        title = title || '提示';

        var iconMap = {
            success: 'fas fa-check-circle text-success',
            error: 'fas fa-exclamation-circle text-danger',
            warning: 'fas fa-exclamation-triangle text-warning',
            info: 'fas fa-info-circle text-primary'
        };

        $('#toast-icon').attr('class', 'me-2 ' + (iconMap[type] || iconMap.info));
        $('#toast-title').text(title);
        $('#toast-body').text(message);
        $('#toast-time').text('刚刚');

        var toast = new bootstrap.Toast(document.getElementById('app-toast'), {
            autohide: true,
            delay: 3000
        });
        toast.show();
    }

    /**
     * 显示/隐藏全局加载遮罩
     * @param {boolean} show - 是否显示
     * @param {string} text - 加载提示文字
     */
    function showLoading(show, text) {
        text = text || '正在处理，请稍候...';
        if (show) {
            $('#loading-text').text(text);
            $('#loading-overlay').removeClass('d-none');
        } else {
            $('#loading-overlay').addClass('d-none');
        }
    }

    /**
     * 统一的 AJAX 请求封装，自动处理 401 未登录
     * @param {string} url - 请求地址
     * @param {string} method - 请求方法
     * @param {object} data - 请求数据
     * @returns {$.Deferred} jQuery 延迟对象
     */
    function apiRequest(url, method, data) {
        var options = {
            url: url,
            type: method || 'GET',
            contentType: 'application/json',
            dataType: 'json',
            timeout: 60000
        };

        if (data && method !== 'GET') {
            options.data = JSON.stringify(data);
        }

        return $.ajax(options).fail(function (xhr) {
            // 401 未登录时自动跳转到登录页
            if (xhr.status === 401) {
                showToast('登录已过期，请重新登录', 'warning');
                setTimeout(function () {
                    window.location.href = '/login';
                }, 1500);
            }
        });
    }

    // ==================== 用户信息 ====================

    /**
     * 加载当前用户信息和权限
     */
    function loadUserInfo() {
        apiRequest('/api/user/info')
            .done(function (resp) {
                if (resp.success && resp.user) {
                    AppState.userPermissions = resp.permissions || [];
                    $('#nav-username').text(resp.user.display_name || resp.user.username);
                    $('#nav-role').text(resp.user.role);

                    // 根据权限控制界面元素
                    applyPermissions();
                }
            })
            .fail(function () {
                // 获取用户信息失败，不做特殊处理
            });
    }

    /**
     * 根据用户权限控制界面元素的显示/禁用
     */
    function applyPermissions() {
        var perms = AppState.userPermissions;

        // 没有 execute 权限时，禁用执行相关按钮
        if (perms.indexOf('execute') === -1) {
            $('#btn-execute-cmd, #btn-test-connection').prop('disabled', true).attr('title', '权限不足');
        }

        // 没有 edit 权限时，禁用生成命令和删除设备按钮
        if (perms.indexOf('edit') === -1) {
            $('#btn-generate-cmd').prop('disabled', true).attr('title', '权限不足');
            $('#btn-delete-device').prop('disabled', true).attr('title', '权限不足');
        }

        // 没有 backup 权限时，禁用备份相关按钮
        if (perms.indexOf('backup') === -1) {
            $('#btn-create-backup, #btn-backup-now, #btn-backup-cmd').prop('disabled', true).attr('title', '权限不足');
        }

        // 没有 manage_users 权限时，隐藏用户管理导航
        if (perms.indexOf('manage_users') === -1) {
            $('#nav-users').hide();
        } else {
            $('#nav-users').show();
        }
    }

    // ==================== 导航切换 ====================

    function bindNavigation() {
        // 顶部导航链接点击
        $('.nav-link[data-page]').on('click', function (e) {
            e.preventDefault();
            var page = $(this).data('page');
            navigateTo(page);
        });
    }

    /**
     * 页面切换
     * @param {string} page - 页面名称
     */
    function navigateTo(page) {
        // 更新导航高亮
        $('.nav-link[data-page]').removeClass('active');
        $('.nav-link[data-page="' + page + '"]').addClass('active');

        // 切换页面显示
        $('.page-section').addClass('d-none');
        $('#page-' + page).removeClass('d-none');

        AppState.currentPage = page;

        // 页面切换时加载对应数据
        if (page === 'dashboard') {
            loadDashboardData();
            // 进入仪表盘时启动轮询
            startDeviceStatusPolling();
        } else {
            // 离开仪表盘时停止轮询（节省资源）
            stopDeviceStatusPolling();
            if (page === 'backups') {
                populateDeviceSelects();
            } else if (page === 'config') {
                populateDeviceSelects();
                // 重置配置查看页面的备份选择框和相关UI
                resetConfigPageState();
            } else if (page === 'users') {
                loadUsers();
            }
        }
    }

    /**
     * 重置配置查看页面的状态
     * 导航到配置页面时调用，清除残留数据，恢复初始状态
     */
    function resetConfigPageState() {
        // 重置查看配置标签页
        $('#view-backup-select').html('<option value="">-- 请先选择设备 --</option>').prop('disabled', true);
        $('#btn-view-config').prop('disabled', true);
        $('#view-config-title').text('配置内容');
        $('#config-view-content').html(
            '<div class="text-center text-muted py-5">' +
            '<i class="fas fa-file-code fa-3x mb-3 d-block"></i>' +
            '<p>选择设备和备份文件后点击查看</p></div>'
        );

        // 重置配置比较标签页
        $('#compare-backup-a').html('<option value="">-- 请先选择设备 --</option>').prop('disabled', true);
        $('#compare-backup-b').html('<option value="">-- 请先选择设备 --</option>').prop('disabled', true);
        $('#btn-compare-config').prop('disabled', true);
        $('#compare-stat-removed').text('删除: 0');
        $('#compare-stat-added').text('新增: 0');
        $('#compare-stat-unchanged').text('未变: 0');
        $('#config-diff-content').html(
            '<div class="text-center text-muted py-5">' +
            '<i class="fas fa-code-compare fa-3x mb-3 d-block"></i>' +
            '<p>选择两份配置文件后点击"开始比较"</p></div>'
        );

        // 确保默认显示查看配置标签页
        switchConfigTab('view');
    }

    // ==================== 设备数据加载 ====================

    /**
     * 从后端加载设备列表
     */
    function loadDevices() {
        apiRequest('/api/devices')
            .done(function (resp) {
                if (resp.success && resp.devices) {
                    AppState.devices = resp.devices;
                    renderDeviceList();
                    populateDeviceSelects();
                    loadDashboardData();
                } else {
                    showToast('获取设备列表失败: ' + (resp.error || '未知错误'), 'error');
                }
            })
            .fail(function (xhr) {
                if (xhr.status !== 401) {
                    showToast('请求设备列表失败，请检查后端服务', 'error');
                }
            });
    }

    /**
     * 填充所有设备下拉选择框
     * 备份相关下拉框额外加载已有备份记录的设备（包括已不在 config.DEVICES 中的设备）
     */
    function populateDeviceSelects() {
        // 普通设备选择框（命令中心、配置查看等）
        var standardSelects = [
            '#cmd-device-select',
            '#compare-device-a',
            '#compare-device-b'
        ];

        var options = '<option value="">-- 选择设备 --</option>';
        AppState.devices.forEach(function (d) {
            options += '<option value="' + d.name + '">' + d.name + ' (' + d.ip + ' - ' + d.model + ')</option>';
        });

        standardSelects.forEach(function (sel) {
            $(sel).html(options);
        });

        // 备份相关下拉框：合并 config.DEVICES 和已有备份记录的设备
        populateBackupDeviceSelect('#backup-device-select');
        populateBackupDeviceSelect('#view-device-select');
    }

    /**
     * 填充备份相关设备下拉框（只显示在线设备和有备份记录的设备）
     */
    function populateBackupDeviceSelect(selector) {
        var select = $(selector);
        select.html('<option value="">-- 加载中 --</option>');

        // 调用后端接口获取在线设备和有备份记录的设备
        apiRequest('/api/backups/devices')
            .done(function (resp) {
                if (resp.success && resp.devices) {
                    var options = '<option value="">-- 选择设备 --</option>';

                    // 按状态分组：在线设备在前，有备份的离线设备在后
                    var onlineDevices = resp.devices.filter(function(d) { return d.status === 'online'; });
                    var backupDevices = resp.devices.filter(function(d) { return d.status !== 'online' && d.has_backup; });

                    // 添加在线设备
                    if (onlineDevices.length > 0) {
                        onlineDevices.forEach(function (d) {
                            var info = d.ip ? (d.ip + ' - ' + d.model) : '';
                            var status = '🟢 在线';
                            var backupInfo = d.backup_count > 0 ? ', ' + d.backup_count + ' 个备份' : '';
                            options += '<option value="' + d.name + '">' + d.name + ' (' + status + (info ? ', ' + info : '') + backupInfo + ')</option>';
                        });
                    }

                    // 添加有备份的离线设备
                    if (backupDevices.length > 0) {
                        backupDevices.forEach(function (d) {
                            var info = d.ip ? (d.ip + ' - ' + d.model) : '';
                            var status = '🔴 离线';
                            var backupInfo = d.backup_count > 0 ? ', ' + d.backup_count + ' 个备份' : '';
                            options += '<option value="' + d.name + '">' + d.name + ' (' + status + (info ? ', ' + info : '') + backupInfo + ')</option>';
                        });
                    }

                    select.html(options);
                } else {
                    select.html('<option value="">-- 加载失败 --</option>');
                }
            })
            .fail(function () {
                select.html('<option value="">-- 加载失败 --</option>');
            });
    }

    // ==================== 仪表盘 ====================

    // 设备状态轮询定时器
    var deviceStatusTimer = null;

    function bindDashboardEvents() {
        // 仪表盘设备表格中的操作按钮（事件委托）
        $('#dashboard-device-table').on('click', '.btn-view-device', function () {
            var deviceName = $(this).data('device');
            navigateTo('devices');
            setTimeout(function () {
                selectDevice(deviceName);
            }, 100);
        });

        // 启动设备状态轮询（每5秒）
        startDeviceStatusPolling();
    }

    /**
     * 启动设备状态轮询
     */
    function startDeviceStatusPolling() {
        // 先停止之前的定时器（如果存在）
        stopDeviceStatusPolling();

        // 立即获取一次状态
        loadDeviceStatus();

        // 设置定时器，每5秒轮询一次
        deviceStatusTimer = setInterval(function () {
            // 只在仪表盘页面时轮询
            if (AppState.currentPage === 'dashboard') {
                loadDeviceStatus();
            }
        }, 5000);
    }

    /**
     * 停止设备状态轮询
     */
    function stopDeviceStatusPolling() {
        if (deviceStatusTimer) {
            clearInterval(deviceStatusTimer);
            deviceStatusTimer = null;
        }
    }

    /**
     * 加载设备状态
     */
    function loadDeviceStatus() {
        apiRequest('/api/devices/status')
            .done(function (resp) {
                if (resp.success && resp.devices) {
                    // 更新设备状态缓存
                    AppState.deviceStatus = resp.devices;
                    // 更新在线设备数
                    $('#stat-online-count').text(resp.online_count || 0);
                    // 重新渲染仪表盘表格
                    renderDashboardTable();
                }
            })
            .fail(function () {
                // 静默失败，不显示错误提示（避免频繁弹窗）
            });
    }

    /**
     * 加载仪表盘数据
     */
    function loadDashboardData() {
        $('#stat-device-count').text(AppState.devices.length);
        renderDashboardTable();

        // 使用后端统计接口获取备份统计
        apiRequest('/api/backups/stats')
            .done(function (resp) {
                if (resp.success) {
                    $('#stat-backup-count').text(resp.total_backups || 0);
                }
            });

        loadRecentBackups();
    }

    /**
     * 渲染仪表盘设备表格
     */
    function renderDashboardTable() {
        var tbody = $('#dashboard-device-table');
        tbody.empty();

        if (AppState.devices.length === 0) {
            tbody.html('<tr><td colspan="5" class="text-center text-muted py-4">暂无设备数据</td></tr>');
            return;
        }

        AppState.devices.forEach(function (device) {
            // 从状态缓存中获取设备状态
            var status = 'unknown';
            var statusText = '未知';
            var statusClass = 'unknown';

            if (AppState.deviceStatus) {
                var statusInfo = AppState.deviceStatus.find(function(s) {
                    return s.name === device.name;
                });
                if (statusInfo) {
                    status = statusInfo.status;
                    if (status === 'online') {
                        statusText = '在线';
                        statusClass = 'online';
                    } else if (status === 'offline') {
                        statusText = '离线';
                        statusClass = 'offline';
                    }
                }
            }

            var row = '<tr>' +
                '<td><strong>' + escapeHtml(device.name) + '</strong></td>' +
                '<td><code>' + escapeHtml(device.ip) + '</code></td>' +
                '<td>' + escapeHtml(device.model) + '</td>' +
                '<td><span class="status-dot ' + statusClass + '"></span><span class="text-' + (status === 'online' ? 'success' : status === 'offline' ? 'danger' : 'muted') + '">' + statusText + '</span></td>' +
                '<td><button class="btn btn-sm btn-outline-primary btn-view-device" data-device="' + device.name + '">' +
                '<i class="fas fa-eye me-1"></i>详情</button></td>' +
                '</tr>';
            tbody.append(row);
        });
    }

    /**
     * 加载最近备份记录（汇总所有设备）
     */
    function loadRecentBackups() {
        var container = $('#recent-backups-list');
        var allBackups = [];
        var loadedCount = 0;
        var totalDevices = AppState.devices.length;

        if (totalDevices === 0) {
            container.html('<div class="text-center text-muted py-4">暂无备份记录</div>');
            return;
        }

        AppState.devices.forEach(function (device) {
            apiRequest('/api/backups/' + device.name)
                .done(function (resp) {
                    if (resp.success && resp.backups) {
                        resp.backups.forEach(function (b) {
                            allBackups.push({
                                device: device.name,
                                filename: b.filename,
                                time: b.time_display || b.timestamp || ''
                            });
                        });
                    }
                })
                .always(function () {
                    loadedCount++;
                    if (loadedCount === totalDevices) {
                        renderRecentBackups(allBackups, container);
                    }
                });
        });
    }

    /**
     * 渲染最近备份列表
     */
    function renderRecentBackups(backups, container) {
        container.empty();

        if (backups.length === 0) {
            container.html('<div class="text-center text-muted py-4">暂无备份记录</div>');
            return;
        }

        // 按时间排序（最新的在前）
        backups.sort(function (a, b) {
            return (b.time || '').localeCompare(a.time || '');
        });

        // 只显示最近5条
        var recent = backups.slice(0, 5);
        recent.forEach(function (b) {
            var item = '<div class="recent-backup-item">' +
                '<span class="backup-device">' + escapeHtml(b.device) + '</span>' +
                '<span class="backup-time ms-auto">' + escapeHtml(b.time || b.filename) + '</span>' +
                '</div>';
            container.append(item);
        });
    }

    // ==================== 设备管理 ====================

    function bindDeviceEvents() {
        // 刷新设备列表
        $('#btn-refresh-devices').on('click', function () {
            loadDevices();
            showToast('设备列表已刷新', 'info');
        });

        // 设备列表项点击（事件委托）
        $('#device-list').on('click', '.device-list-item', function () {
            var deviceName = $(this).data('device');
            selectDevice(deviceName);
        });

        // 测试连接 - 使用专用接口 POST /api/devices/<device>/test
        $('#btn-test-connection').on('click', function () {
            testDeviceConnection();
        });

        // 获取配置 - 使用专用接口 POST /api/config/get/<device>
        $('#btn-get-config').on('click', function () {
            fetchDeviceConfig();
        });

        // 立即备份 - 使用 POST /api/backups/<device>/create
        $('#btn-backup-now').on('click', function () {
            backupDeviceConfig();
        });

        // 删除设备 - 使用 DELETE /api/devices/<device>
        $('#btn-delete-device').on('click', function () {
            deleteDevice();
        });
    }

    /**
     * 渲染设备列表
     */
    function renderDeviceList() {
        var list = $('#device-list');
        list.empty();

        if (AppState.devices.length === 0) {
            list.html('<div class="text-center text-muted py-4">暂无设备</div>');
            return;
        }

        AppState.devices.forEach(function (device) {
            var iconClass = device.model.indexOf('AR') >= 0 ? 'fas fa-route' : 'fas fa-network-wired';
            var desc = device.description ? '<div class="device-ip">' + escapeHtml(device.description) + '</div>' : '';
            var item = '<div class="device-list-item" data-device="' + device.name + '">' +
                '<div class="device-icon"><i class="' + iconClass + '"></i></div>' +
                '<div class="device-info">' +
                '<div class="device-name">' + escapeHtml(device.name) + '</div>' +
                '<div class="device-ip">' + escapeHtml(device.ip) + ' | ' + escapeHtml(device.model) + '</div>' +
                desc +
                '</div>' +
                '</div>';
            list.append(item);
        });
    }

    /**
     * 选中设备并显示详情
     * @param {string} deviceName - 设备名称
     */
    function selectDevice(deviceName) {
        AppState.currentDevice = deviceName;

        // 更新列表高亮
        $('#device-list .device-list-item').removeClass('active');
        $('#device-list .device-list-item[data-device="' + deviceName + '"]').addClass('active');

        // 查找设备信息
        var device = null;
        AppState.devices.forEach(function (d) {
            if (d.name === deviceName) device = d;
        });

        if (!device) return;

        // 显示详情
        $('#device-detail-placeholder').addClass('d-none');
        $('#device-detail-content').removeClass('d-none');
        $('#device-detail-title').html('<i class="fas fa-server me-2"></i>' + escapeHtml(device.name) + ' - 设备详情');

        $('#detail-name').text(device.name);
        $('#detail-ip').text(device.ip);
        $('#detail-model').text(device.model);

        // 清空配置预览
        $('#device-config-preview').html('<code class="text-muted">点击"获取配置"按钮查看设备运行配置...</code>');
    }

    /**
     * 测试设备连接 - POST /api/devices/<device>/test
     */
    function testDeviceConnection() {
        if (!AppState.currentDevice) {
            showToast('请先选择一个设备', 'warning');
            return;
        }

        showLoading(true, '正在测试连接 ' + AppState.currentDevice + '...');

        apiRequest('/api/devices/' + AppState.currentDevice + '/test', 'POST')
            .done(function (resp) {
                showLoading(false);
                if (resp.success) {
                    var msg = '设备 ' + AppState.currentDevice + ' 连接成功！';
                    if (resp.device_name) {
                        msg += ' (设备名: ' + resp.device_name + ')';
                    }
                    showToast(msg, 'success', '连接测试');
                } else {
                    showToast('连接失败: ' + (resp.error || '未知错误'), 'error', '连接测试');
                }
            })
            .fail(function () {
                showLoading(false);
                showToast('连接测试请求失败', 'error');
            });
    }

    /**
     * 获取设备运行配置 - POST /api/config/get/<device>
     */
    function fetchDeviceConfig() {
        if (!AppState.currentDevice) {
            showToast('请先选择一个设备', 'warning');
            return;
        }

        showLoading(true, '正在获取 ' + AppState.currentDevice + ' 的配置...');

        apiRequest('/api/config/get/' + AppState.currentDevice, 'POST')
            .done(function (resp) {
                showLoading(false);
                if (resp.success) {
                    var configText = resp.config || '无配置输出';
                    $('#device-config-preview').html('<code>' + escapeHtml(configText) + '</code>');
                    showToast('配置获取成功', 'success');
                } else {
                    showToast('获取配置失败: ' + (resp.error || '未知错误'), 'error');
                }
            })
            .fail(function () {
                showLoading(false);
                showToast('获取配置请求失败', 'error');
            });
    }

    /**
     * 备份设备配置 - POST /api/backups/<device>/create
     */
    function backupDeviceConfig() {
        if (!AppState.currentDevice) {
            showToast('请先选择一个设备', 'warning');
            return;
        }

        showLoading(true, '正在备份 ' + AppState.currentDevice + ' 的配置...');

        apiRequest('/api/backups/' + AppState.currentDevice + '/create', 'POST')
            .done(function (resp) {
                showLoading(false);
                if (resp.success) {
                    showToast('备份成功: ' + (resp.filename || '') + (resp.skipped ? ' (配置未变化)' : ''), 'success', '配置备份');
                } else {
                    showToast('备份失败: ' + (resp.error || '未知错误'), 'error');
                }
            })
            .fail(function () {
                showLoading(false);
                showToast('备份请求失败', 'error');
            });
    }

    /**
     * 删除设备 - DELETE /api/devices/<device>
     */
    function deleteDevice() {
        if (!AppState.currentDevice) {
            showToast('请先选择一个设备', 'warning');
            return;
        }

        // 二次确认，防止误删
        if (!confirm('确认要删除设备 ' + AppState.currentDevice + ' 吗？\n\n此操作不可恢复！')) {
            return;
        }

        showLoading(true, '正在删除设备 ' + AppState.currentDevice + '...');

        apiRequest('/api/devices/' + AppState.currentDevice, 'DELETE')
            .done(function (resp) {
                showLoading(false);
                if (resp.success) {
                    showToast('设备 ' + AppState.currentDevice + ' 已成功删除', 'success');
                    // 清空当前选中设备
                    AppState.currentDevice = null;
                    // 隐藏设备详情，显示占位提示
                    $('#device-detail-content').addClass('d-none');
                    $('#device-detail-placeholder').removeClass('d-none');
                    $('#device-detail-title').html('设备详情');
                    // 重新加载设备列表
                    loadDevices();
                } else {
                    showToast('删除失败: ' + (resp.error || '未知错误'), 'error');
                }
            })
            .fail(function () {
                showLoading(false);
                showToast('删除请求失败', 'error');
            });
    }

    // ==================== 命令中心 ====================

    function bindCommandEvents() {
        // 生成命令
        $('#btn-generate-cmd').on('click', function () {
            generateCommands();
        });

        // 执行命令
        $('#btn-execute-cmd').on('click', function () {
            executeCommands();
        });

        // 保存配置 - 使用 POST /api/devices/<device>/save
        $('#btn-save-cmd').on('click', function () {
            saveDeviceConfig();
        });

        // 备份配置 - 使用 POST /api/backups/<device>/create
        $('#btn-backup-cmd').on('click', function () {
            backupFromCommands();
        });

        // 清空
        $('#btn-clear-cmd').on('click', function () {
            clearCommandCenter();
        });

        // 命令编辑器内容变化时更新按钮状态
        $('#cmd-editor').on('input', function () {
            updateCommandButtons();
        });

        // 设备选择变化时更新按钮状态
        $('#cmd-device-select').on('change', function () {
            updateCommandButtons();
        });
    }

    /**
     * 生成 CLI 命令（调用 AI 接口） - POST /api/generate
     */
    function generateCommands() {
        var device = $('#cmd-device-select').val();
        var input = $('#cmd-natural-input').val().trim();

        if (!device) {
            showToast('请先选择目标设备', 'warning');
            return;
        }
        if (!input) {
            showToast('请输入口语化配置描述', 'warning');
            return;
        }

        showLoading(true, 'AI 正在生成命令...');

        apiRequest('/api/generate', 'POST', {
            device: device,
            input: input
        })
        .done(function (resp) {
            showLoading(false);
            if (resp.success) {
                $('#cmd-editor').val(resp.commands).prop('readonly', false);
                updateCommandButtons();
                showToast('命令生成成功，请检查后执行', 'success', 'AI 命令生成');
            } else {
                showToast('命令生成失败: ' + (resp.error || '未知错误'), 'error');
            }
        })
        .fail(function (xhr) {
            showLoading(false);
            if (xhr.status === 502) {
                showToast('AI 服务不可用，请检查 DeepSeek API 配置', 'error');
            } else if (xhr.status !== 401) {
                showToast('请求失败，请检查网络连接', 'error');
            }
        });
    }

    /**
     * 执行 CLI 命令 - POST /api/execute
     */
    function executeCommands() {
        var device = $('#cmd-device-select').val();
        var commands = $('#cmd-editor').val().trim();

        if (!device) {
            showToast('请先选择目标设备', 'warning');
            return;
        }
        if (!commands) {
            showToast('没有可执行的命令', 'warning');
            return;
        }

        if (!confirm('确认要在设备 ' + device + ' 上执行以下命令吗？\n\n' + commands)) {
            return;
        }

        showLoading(true, '正在执行命令...');
        $('#result-status').text('执行中...').removeClass().addClass('badge bg-warning');

        var outputBox = $('#cmd-output');
        outputBox.html('<div class="output-line info">[' + getCurrentTime() + '] 开始执行命令...</div>');

        apiRequest('/api/execute', 'POST', {
            device: device,
            commands: commands
        })
        .done(function (resp) {
            showLoading(false);
            if (resp.success) {
                outputBox.append('<div class="output-line command">--- 命令输出 ---</div>');
                outputBox.append('<div class="output-line output">' + escapeHtml(resp.output || '无输出') + '</div>');
                outputBox.append('<div class="output-line success">[' + getCurrentTime() + '] 命令执行成功！</div>');
                $('#result-status').text('执行成功').removeClass().addClass('badge bg-success');
                showToast('命令执行成功', 'success');
            } else {
                outputBox.append('<div class="output-line error">[' + getCurrentTime() + '] 执行失败: ' + escapeHtml(resp.error || '未知错误') + '</div>');
                $('#result-status').text('执行失败').removeClass().addClass('badge bg-danger');
                showToast('命令执行失败: ' + (resp.error || ''), 'error');
            }
        })
        .fail(function (xhr) {
            showLoading(false);
            if (xhr.status !== 401) {
                outputBox.append('<div class="output-line error">[' + getCurrentTime() + '] 请求失败: ' + escapeHtml(xhr.statusText || '网络错误') + '</div>');
                $('#result-status').text('请求失败').removeClass().addClass('badge bg-danger');
                showToast('执行请求失败', 'error');
            }
        });

        outputBox.scrollTop(outputBox[0].scrollHeight);
    }

    /**
     * 从命令中心备份配置 - POST /api/backups/<device>/create
     */
    function backupFromCommands() {
        var device = $('#cmd-device-select').val();
        if (!device) {
            showToast('请先选择目标设备', 'warning');
            return;
        }

        showLoading(true, '正在备份 ' + device + ' 的配置...');

        apiRequest('/api/backups/' + device + '/create', 'POST')
            .done(function (resp) {
                showLoading(false);
                if (resp.success) {
                    var outputBox = $('#cmd-output');
                    outputBox.append('<div class="output-line success">[' + getCurrentTime() + '] 备份成功: ' + escapeHtml(resp.filename || '') + '</div>');
                    outputBox.scrollTop(outputBox[0].scrollHeight);
                    showToast('备份成功', 'success');
                } else {
                    showToast('备份失败: ' + (resp.error || ''), 'error');
                }
            })
            .fail(function () {
                showLoading(false);
                showToast('备份请求失败', 'error');
            });
    }

    /**
     * 保存设备配置 - POST /api/devices/<device>/save
     */
    function saveDeviceConfig() {
        var device = $('#cmd-device-select').val();
        if (!device) {
            showToast('请先选择目标设备', 'warning');
            return;
        }

        // 确认保存
        if (!confirm('确认要保存设备 ' + device + ' 的配置吗？\n\n保存后配置将在设备重启后保留。')) {
            return;
        }

        showLoading(true, '正在保存 ' + device + ' 的配置...');
        var outputBox = $('#cmd-output');

        apiRequest('/api/devices/' + device + '/save', 'POST')
            .done(function (resp) {
                showLoading(false);
                if (resp.success) {
                    outputBox.append('<div class="output-line success">[' + getCurrentTime() + '] 配置保存成功！</div>');
                    if (resp.output) {
                        outputBox.append('<div class="output-line output">' + escapeHtml(resp.output) + '</div>');
                    }
                    showToast('配置已保存，重启后将保留', 'success');
                } else {
                    outputBox.append('<div class="output-line error">[' + getCurrentTime() + '] 保存失败: ' + escapeHtml(resp.error || '未知错误') + '</div>');
                    showToast('保存失败: ' + (resp.error || ''), 'error');
                }
                outputBox.scrollTop(outputBox[0].scrollHeight);
            })
            .fail(function () {
                showLoading(false);
                showToast('保存请求失败', 'error');
            });
    }

    /**
     * 清空命令中心
     */
    function clearCommandCenter() {
        $('#cmd-natural-input').val('');
        $('#cmd-editor').val('').prop('readonly', true);
        $('#cmd-output').html(
            '<div class="text-center text-muted py-5">' +
            '<i class="fas fa-terminal fa-3x mb-3 d-block"></i>' +
            '<p>执行命令后，结果将显示在这里</p></div>'
        );
        $('#result-status').text('等待执行').removeClass().addClass('badge bg-secondary');
        updateCommandButtons();
    }

    /**
     * 更新命令操作按钮的可用状态
     */
    function updateCommandButtons() {
        var hasCmd = $('#cmd-editor').val().trim().length > 0;
        var hasDevice = $('#cmd-device-select').val() !== '';
        // 只有有权限时才启用
        if (AppState.userPermissions.indexOf('execute') >= 0) {
            $('#btn-execute-cmd').prop('disabled', !hasCmd);
            // 保存配置按钮：有设备选择且有权限即可用
            $('#btn-save-cmd').prop('disabled', !hasDevice);
        }
        if (AppState.userPermissions.indexOf('backup') >= 0) {
            $('#btn-backup-cmd').prop('disabled', !hasCmd);
        }
    }

    // ==================== 备份管理 ====================

    function bindBackupEvents() {
        // 查询备份
        $('#btn-query-backups').on('click', function () {
            queryBackups();
        });

        // 新建备份 - POST /api/backups/<device>/create
        $('#btn-create-backup').on('click', function () {
            createBackup();
        });

        // 刷新备份列表
        $('#btn-refresh-backups').on('click', function () {
            queryBackups();
        });

        // 删除设备
        $('#btn-delete-backup-device').on('click', function () {
            deleteBackupDevice();
        });

        // 设备选择变化时自动查询，并更新删除按钮状态
        $('#backup-device-select').on('change', function () {
            var deviceName = $(this).val();
            if (deviceName) {
                queryBackups();
                // 检查设备是否离线，离线设备可以删除
                updateDeleteButtonState(deviceName);
            } else {
                $('#btn-delete-backup-device').prop('disabled', true);
            }
        });

        // 备份表格操作按钮（事件委托）
        $('#backup-table-body').on('click', '.btn-view-backup', function () {
            var device = $(this).data('device');
            var filename = $(this).data('filename');
            viewBackupContent(device, filename);
        });

        $('#backup-table-body').on('click', '.btn-delete-backup', function () {
            var device = $(this).data('device');
            var filename = $(this).data('filename');
            deleteBackup(device, filename);
        });
    }

    /**
     * 更新删除按钮状态
     * @param {string} deviceName - 设备名称
     */
    function updateDeleteButtonState(deviceName) {
        // 从备份设备列表中查找设备状态
        apiRequest('/api/backups/devices')
            .done(function (resp) {
                if (resp.success && resp.devices) {
                    var device = resp.devices.find(function(d) { return d.name === deviceName; });
                    // 离线设备可以删除（包括只有备份记录的设备）
                    if (device && device.status === 'offline') {
                        // 离线设备可以删除
                        $('#btn-delete-backup-device').prop('disabled', false);
                    } else {
                        // 在线设备不能删除
                        $('#btn-delete-backup-device').prop('disabled', true);
                    }
                } else {
                    $('#btn-delete-backup-device').prop('disabled', true);
                }
            })
            .fail(function () {
                $('#btn-delete-backup-device').prop('disabled', true);
            });
    }

    /**
     * 删除离线设备
     */
    function deleteBackupDevice() {
        var deviceName = $('#backup-device-select').val();
        if (!deviceName) {
            showToast('请先选择要删除的设备', 'warning');
            return;
        }

        // 确认删除
        if (!confirm('确认要删除设备 ' + deviceName + ' 吗？\n\n此操作将删除设备的所有备份数据！')) {
            return;
        }

        showLoading(true, '正在删除设备 ' + deviceName + '...');

        apiRequest('/api/devices/' + deviceName, 'DELETE')
            .done(function (resp) {
                showLoading(false);
                if (resp.success) {
                    showToast('设备 ' + deviceName + ' 已成功删除', 'success');
                    // 刷新设备选择框
                    populateBackupDeviceSelect('#backup-device-select');
                    // 清空备份列表
                    $('#backup-table-body').html('<tr><td colspan="5" class="text-center text-muted py-4">请选择设备后查询备份列表</td></tr>');
                    // 禁用删除按钮
                    $('#btn-delete-backup-device').prop('disabled', true);
                } else {
                    // 如果设备不存在，显示更友好的提示
                    if (resp.error && resp.error.includes('不存在')) {
                        showToast('设备 ' + deviceName + ' 已不存在，正在刷新列表...', 'info');
                        // 刷新设备选择框
                        populateBackupDeviceSelect('#backup-device-select');
                        // 禁用删除按钮
                        $('#btn-delete-backup-device').prop('disabled', true);
                    } else {
                        showToast('删除失败: ' + (resp.error || '未知错误'), 'error');
                    }
                }
            })
            .fail(function () {
                showLoading(false);
                showToast('删除请求失败', 'error');
            });
    }

    /**
     * 查询备份列表 - GET /api/backups/<device>
     */
    function queryBackups() {
        var device = $('#backup-device-select').val();
        if (!device) {
            showToast('请先选择设备', 'warning');
            return;
        }

        showLoading(true, '正在查询备份列表...');

        apiRequest('/api/backups/' + device)
            .done(function (resp) {
                showLoading(false);
                if (resp.success) {
                    renderBackupTable(device, resp.backups || []);
                    AppState.backupsCache[device] = resp.backups || [];
                    $('#backup-list-title').text(device + ' - 备份列表');
                } else {
                    showToast('查询失败: ' + (resp.error || ''), 'error');
                }
            })
            .fail(function () {
                showLoading(false);
                showToast('查询备份请求失败', 'error');
            });
    }

    /**
     * 渲染备份表格
     */
    function renderBackupTable(device, backups) {
        var tbody = $('#backup-table-body');
        tbody.empty();

        if (backups.length === 0) {
            tbody.html('<tr><td colspan="5" class="text-center text-muted py-4">该设备暂无备份记录</td></tr>');
            return;
        }

        backups.forEach(function (b) {
            var timeDisplay = b.time_display || b.timestamp || '-';
            var sizeDisplay = b.size_bytes ? (b.size_bytes > 1024 ? (b.size_bytes / 1024).toFixed(1) + ' KB' : b.size_bytes + ' B') : '-';
            var versionDisplay = b.version ? 'v' + b.version : '';

            var row = '<tr>' +
                '<td><strong>' + escapeHtml(device) + '</strong></td>' +
                '<td><code>' + escapeHtml(b.filename) + '</code> ' +
                (versionDisplay ? '<span class="badge bg-info">' + versionDisplay + '</span>' : '') + '</td>' +
                '<td class="backup-time">' + escapeHtml(timeDisplay) + '</td>' +
                '<td>' + sizeDisplay + '</td>' +
                '<td>' +
                '<div class="btn-group btn-group-sm">' +
                '<button class="btn btn-outline-primary btn-view-backup" data-device="' + device + '" data-filename="' + b.filename + '" title="查看">' +
                '<i class="fas fa-eye"></i></button>' +
                '<button class="btn btn-outline-danger btn-delete-backup" data-device="' + device + '" data-filename="' + b.filename + '" title="删除">' +
                '<i class="fas fa-trash"></i></button>' +
                '</div></td></tr>';
            tbody.append(row);
        });
    }

    /**
     * 新建备份 - POST /api/backups/<device>/create（带动画进度条）
     */
    function createBackup() {
        var device = $('#backup-device-select').val();
        if (!device) {
            showToast('请先选择设备', 'warning');
            return;
        }

        $('#backup-progress-area').removeClass('d-none');
        animateProgress(0, 90, 2000);

        apiRequest('/api/backups/' + device + '/create', 'POST')
            .done(function (resp) {
                animateProgress(90, 100, 500);
                setTimeout(function () {
                    $('#backup-progress-area').addClass('d-none');
                    if (resp.success) {
                        var msg = '备份创建成功: ' + (resp.filename || '');
                        if (resp.skipped) {
                            msg = '配置未变化，无需重复备份';
                        }
                        showToast(msg, 'success');
                        queryBackups();
                    } else {
                        showToast('备份失败: ' + (resp.error || ''), 'error');
                    }
                }, 600);
            })
            .fail(function () {
                $('#backup-progress-area').addClass('d-none');
                showToast('备份请求失败', 'error');
            });
    }

    /**
     * 进度条动画
     */
    function animateProgress(from, to, duration) {
        var bar = $('#backup-progress-bar');
        var text = $('#backup-progress-text');
        var start = Date.now();

        function step() {
            var elapsed = Date.now() - start;
            var progress = Math.min(from + (to - from) * (elapsed / duration), to);
            bar.css('width', progress + '%');
            text.text(Math.round(progress) + '%');
            if (progress < to) {
                requestAnimationFrame(step);
            }
        }
        requestAnimationFrame(step);
    }

    /**
     * 查看备份配置内容 - GET /api/backups/<device>/<filename>
     */
    function viewBackupContent(device, filename) {
        showLoading(true, '正在加载配置...');

        apiRequest('/api/backups/' + device + '/' + filename)
            .done(function (resp) {
                showLoading(false);
                if (resp.success) {
                    $('#configModalTitle').text(device + ' - ' + filename);
                    // 优先显示纯配置内容（去掉头部元数据）
                    var content = resp.config || resp.content || '无内容';
                    $('#configModalBody').text(content);
                    var modal = new bootstrap.Modal(document.getElementById('configModal'));
                    modal.show();
                } else {
                    showToast('加载失败: ' + (resp.error || ''), 'error');
                }
            })
            .fail(function () {
                showLoading(false);
                showToast('加载备份内容失败', 'error');
            });
    }

    /**
     * 删除备份 - POST /api/backups/<device>/<filename>/delete
     */
    function deleteBackup(device, filename) {
        if (!confirm('确认要删除备份文件 ' + filename + ' 吗？\n\n此操作不可恢复！')) {
            return;
        }

        apiRequest('/api/backups/' + device + '/' + filename + '/delete', 'POST')
            .done(function (resp) {
                if (resp.success) {
                    showToast('备份已删除', 'success');
                    queryBackups();
                } else {
                    showToast('删除失败: ' + (resp.error || ''), 'error');
                }
            })
            .fail(function () {
                showToast('删除请求失败', 'error');
            });
    }

    // ==================== 配置查看与比较 ====================

    function bindConfigEvents() {
        // 配置标签页切换
        $('#config-tabs .nav-link').on('click', function (e) {
            e.preventDefault();
            var tab = $(this).data('config-tab');
            switchConfigTab(tab);
        });

        // 查看配置 - 设备选择变化时加载备份列表
        $('#view-device-select').on('change', function () {
            loadBackupSelect($(this).val(), '#view-backup-select');
        });

        // 查看配置按钮
        $('#btn-view-config').on('click', function () {
            viewConfig();
        });

        // 比较配置 - 设备选择变化时加载备份列表
        $('#compare-device-a').on('change', function () {
            loadBackupSelect($(this).val(), '#compare-backup-a');
        });
        $('#compare-device-b').on('change', function () {
            loadBackupSelect($(this).val(), '#compare-backup-b');
        });

        // 开始比较按钮
        $('#btn-compare-config').on('click', function () {
            compareConfigs();
        });

        // 复制配置按钮
        $('#btn-copy-config').on('click', function () {
            copyConfigToClipboard();
        });

        // 备份选择变化时更新按钮状态（保留作为备用触发）
        $('#view-backup-select').on('change', function () {
            $('#btn-view-config').prop('disabled', !$(this).val());
        });
        $('#compare-backup-a, #compare-backup-b').on('change', function () {
            var a = $('#compare-backup-a').val();
            var b = $('#compare-backup-b').val();
            $('#btn-compare-config').prop('disabled', !(a && b));
        });
    }

    /**
     * 切换配置查看标签页
     */
    function switchConfigTab(tab) {
        $('#config-tabs .nav-link').removeClass('active');
        $('#config-tabs .nav-link[data-config-tab="' + tab + '"]').addClass('active');

        if (tab === 'view') {
            $('#config-tab-view').removeClass('d-none');
            $('#config-tab-compare').addClass('d-none');
        } else {
            $('#config-tab-view').addClass('d-none');
            $('#config-tab-compare').removeClass('d-none');
        }
    }

    /**
     * 加载备份文件下拉列表
     * @param {string} device - 设备名称
     * @param {string} selectSelector - 下拉框选择器
     */
    function loadBackupSelect(device, selectSelector) {
        var select = $(selectSelector);

        if (!device) {
            select.html('<option value="">-- 请先选择设备 --</option>').prop('disabled', true);
            // 更新对应的按钮状态
            updateConfigButtonStates(selectSelector);
            return;
        }

        select.html('<option value="">加载中...</option>').prop('disabled', true);

        // 检查缓存
        if (AppState.backupsCache[device]) {
            renderBackupOptions(select, device, AppState.backupsCache[device]);
            return;
        }

        apiRequest('/api/backups/' + device)
            .done(function (resp) {
                if (resp.success) {
                    AppState.backupsCache[device] = resp.backups || [];
                    renderBackupOptions(select, device, resp.backups || []);
                } else {
                    select.html('<option value="">-- 加载失败，请重试 --</option>').prop('disabled', true);
                    updateConfigButtonStates(selectSelector);
                    showToast('加载备份列表失败: ' + (resp.error || '未知错误'), 'error');
                }
            })
            .fail(function () {
                select.html('<option value="">-- 加载失败，请重试 --</option>').prop('disabled', true);
                updateConfigButtonStates(selectSelector);
                showToast('加载备份列表请求失败', 'error');
            });
    }

    /**
     * 更新配置查看/比较页面的按钮可用状态
     * @param {string} selectSelector - 触发更新的选择框选择器
     */
    function updateConfigButtonStates(selectSelector) {
        if (selectSelector === '#view-backup-select') {
            // 查看配置按钮：需要设备和备份文件都选中
            var viewBackup = $('#view-backup-select').val();
            $('#btn-view-config').prop('disabled', !viewBackup);
        } else if (selectSelector === '#compare-backup-a' || selectSelector === '#compare-backup-b') {
            // 比较按钮：需要两份备份文件都选中
            var backupA = $('#compare-backup-a').val();
            var backupB = $('#compare-backup-b').val();
            $('#btn-compare-config').prop('disabled', !(backupA && backupB));
        }
    }

    /**
     * 渲染备份文件选项
     * @param {jQuery} select - 选择框jQuery对象
     * @param {string} device - 设备名称
     * @param {Array} backups - 备份文件列表
     */
    function renderBackupOptions(select, device, backups) {
        select.empty();

        if (backups.length === 0) {
            // 没有备份文件时，保持选择框禁用状态
            select.append('<option value="">-- 暂无备份文件 --</option>');
            select.prop('disabled', true);
        } else {
            select.append('<option value="">-- 选择备份文件 --</option>');
            backups.forEach(function (b) {
                var timeDisplay = b.time_display || b.timestamp || '';
                select.append('<option value="' + b.filename + '">' + b.filename + ' (' + timeDisplay + ')</option>');
            });
            select.prop('disabled', false);
        }

        // 更新对应的按钮状态
        var selectId = select.attr('id');
        if (selectId) {
            updateConfigButtonStates('#' + selectId);
        }
    }

    /**
     * 查看配置内容 - GET /api/backups/<device>/<filename>
     */
    function viewConfig() {
        var device = $('#view-device-select').val();
        var filename = $('#view-backup-select').val();

        if (!device || !filename) {
            showToast('请选择设备和备份文件', 'warning');
            return;
        }

        showLoading(true, '正在加载 ' + device + ' 的配置...');

        apiRequest('/api/backups/' + device + '/' + filename)
            .done(function (resp) {
                showLoading(false);
                if (resp.success) {
                    var content = resp.config || resp.content || '无内容';
                    // 显示配置内容，使用等宽字体和语法高亮友好样式
                    $('#config-view-content').html('<pre class="mb-0">' + escapeHtml(content) + '</pre>');
                    $('#view-config-title').html('<i class="fas fa-file-code me-2"></i>' + escapeHtml(device) + ' - ' + escapeHtml(filename));
                    showToast('配置加载成功', 'success');
                } else {
                    showToast('加载配置失败: ' + (resp.error || '未知错误'), 'error');
                }
            })
            .fail(function () {
                showLoading(false);
                showToast('加载配置请求失败，请检查网络连接', 'error');
            });
    }

    /**
     * 配置比较 - 使用后端 POST /api/config/compare 接口
     * 先加载两份配置，再调用后端比较接口
     */
    function compareConfigs() {
        var deviceA = $('#compare-device-a').val();
        var filenameA = $('#compare-backup-a').val();
        var deviceB = $('#compare-device-b').val();
        var filenameB = $('#compare-backup-b').val();

        if (!deviceA || !filenameA || !deviceB || !filenameB) {
            showToast('请选择两份配置文件', 'warning');
            return;
        }

        var labelA = deviceA + '/' + filenameA;
        var labelB = deviceB + '/' + filenameB;

        showLoading(true, '正在加载并比较配置...');

        // 同时加载两份配置
        var reqA = apiRequest('/api/backups/' + deviceA + '/' + filenameA);
        var reqB = apiRequest('/api/backups/' + deviceB + '/' + filenameB);

        $.when(reqA, reqB)
        .done(function (respA, respB) {
            var dataA = respA[0];
            var dataB = respB[0];

            if (dataA.success && dataB.success) {
                var configA = dataA.config || dataA.content || '';
                var configB = dataB.config || dataB.content || '';

                // 调用后端比较接口
                apiRequest('/api/config/compare', 'POST', {
                    config1: configA,
                    config2: configB,
                    label1: labelA,
                    label2: labelB
                })
                .done(function (resp) {
                    showLoading(false);
                    if (resp.success) {
                        renderCompareResult(resp, labelA, labelB);
                        showToast('配置比较完成', 'success');
                    } else {
                        // 后端比较失败时使用前端简单比较
                        renderFrontendDiff(configA, configB, labelA, labelB);
                        showToast('配置比较完成（前端模式）', 'info');
                    }
                })
                .fail(function () {
                    showLoading(false);
                    // 后端比较接口不可用时使用前端简单比较
                    renderFrontendDiff(configA, configB, labelA, labelB);
                    showToast('配置比较完成（前端模式）', 'info');
                });
            } else {
                showLoading(false);
                var errorMsg = '';
                if (!dataA.success) errorMsg += '配置A加载失败: ' + (dataA.error || '') + '; ';
                if (!dataB.success) errorMsg += '配置B加载失败: ' + (dataB.error || '');
                showToast(errorMsg || '加载配置失败', 'error');
            }
        })
        .fail(function () {
            showLoading(false);
            showToast('配置加载请求失败，请检查网络连接', 'error');
        });
    }

    /**
     * 渲染后端比较结果
     */
    function renderCompareResult(resp, labelA, labelB) {
        var container = $('#config-diff-content');
        container.empty();

        var added = resp.added || 0;
        var removed = resp.removed || 0;
        var hasChanges = resp.has_changes;

        // 更新统计
        $('#compare-stat-removed').text('删除: ' + removed);
        $('#compare-stat-added').text('新增: ' + added);
        $('#compare-stat-unchanged').text(hasChanges ? '有变化' : '无变化');

        // 优先使用 unified_diff 格式
        if (resp.unified_diff) {
            var diffHtml = '<div class="diff-line-header">--- ' + escapeHtml(labelA) + '</div>';
            diffHtml += '<div class="diff-line-header">+++ ' + escapeHtml(labelB) + '</div>';

            var lines = resp.unified_diff.split('\n');
            lines.forEach(function (line) {
                if (line.startsWith('+') && !line.startsWith('+++')) {
                    diffHtml += '<div class="diff-line added">' + escapeHtml(line) + '</div>';
                } else if (line.startsWith('-') && !line.startsWith('---')) {
                    diffHtml += '<div class="diff-line removed">' + escapeHtml(line) + '</div>';
                } else {
                    diffHtml += '<div class="diff-line unchanged">' + escapeHtml(line) + '</div>';
                }
            });
            container.html(diffHtml);
        } else if (!hasChanges) {
            container.html('<div class="text-center text-success py-3"><i class="fas fa-check-circle me-2"></i>两份配置完全相同</div>');
        }
    }

    /**
     * 前端简单逐行比较（降级方案）
     */
    function renderFrontendDiff(configA, configB, labelA, labelB) {
        var container = $('#config-diff-content');
        container.empty();

        var linesA = configA.split('\n');
        var linesB = configB.split('\n');

        var addedCount = 0;
        var removedCount = 0;
        var unchangedCount = 0;

        var diffHtml = '';
        diffHtml += '<div class="diff-line-header">--- ' + escapeHtml(labelA) + '</div>';
        diffHtml += '<div class="diff-line-header">+++ ' + escapeHtml(labelB) + '</div>';

        // 使用简单的集合比较
        var setA = {};
        var setB = {};
        linesA.forEach(function (line) { setA[line] = (setA[line] || 0) + 1; });
        linesB.forEach(function (line) { setB[line] = (setB[line] || 0) + 1; });

        var removed = [];
        Object.keys(setA).forEach(function (line) {
            if (!setB[line]) {
                removed.push(line);
                removedCount += setA[line];
            }
        });

        var added = [];
        Object.keys(setB).forEach(function (line) {
            if (!setA[line]) {
                added.push(line);
                addedCount += setB[line];
            }
        });

        Object.keys(setA).forEach(function (line) {
            if (setB[line]) {
                unchangedCount += Math.min(setA[line], setB[line]);
            }
        });

        if (removed.length > 0) {
            diffHtml += '<div class="diff-line-header" style="color:#cb2431;">删除的行 (' + removedCount + ')</div>';
            removed.forEach(function (line) {
                diffHtml += '<div class="diff-line removed">- ' + escapeHtml(line) + '</div>';
            });
        }

        if (added.length > 0) {
            diffHtml += '<div class="diff-line-header" style="color:#22863a;">新增的行 (' + addedCount + ')</div>';
            added.forEach(function (line) {
                diffHtml += '<div class="diff-line added">+ ' + escapeHtml(line) + '</div>';
            });
        }

        if (removed.length === 0 && added.length === 0) {
            diffHtml += '<div class="text-center text-success py-3"><i class="fas fa-check-circle me-2"></i>两份配置完全相同</div>';
        }

        container.html(diffHtml);

        $('#compare-stat-removed').text('删除: ' + removedCount);
        $('#compare-stat-added').text('新增: ' + addedCount);
        $('#compare-stat-unchanged').text('未变: ' + unchangedCount);
    }

    /**
     * 复制配置到剪贴板
     */
    function copyConfigToClipboard() {
        var text = $('#configModalBody').text();
        if (!text) return;

        if (navigator.clipboard) {
            navigator.clipboard.writeText(text).then(function () {
                showToast('配置已复制到剪贴板', 'success');
            });
        } else {
            var textarea = document.createElement('textarea');
            textarea.value = text;
            document.body.appendChild(textarea);
            textarea.select();
            document.execCommand('copy');
            document.body.removeChild(textarea);
            showToast('配置已复制到剪贴板', 'success');
        }
    }

    // ==================== 网络扫描功能 ====================

    // 扫描相关全局状态
    var scanState = {
        isScanning: false,
        results: []
    };

    /**
     * 绑定网络扫描页面事件
     */
    function bindScanEvents() {
        // 开始扫描按钮
        $('#btn-start-scan').on('click', function () {
            startScan();
        });

        // 刷新结果按钮
        $('#btn-refresh-scan').on('click', function () {
            loadScanResults();
        });

        // 确认注册按钮
        $('#btn-confirm-register').on('click', function () {
            registerDevice();
        });
    }

    /**
     * 启动网络扫描
     */
    function startScan() {
        var portStart = parseInt($('#scan-port-start').val()) || 2000;
        var portEnd = parseInt($('#scan-port-end').val()) || 2050;

        if (portStart >= portEnd) {
            showToast('起始端口必须小于结束端口', 'warning');
            return;
        }

        // 显示进度条
        $('#scan-progress-area').removeClass('d-none');
        $('#btn-start-scan').prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-1"></i>扫描中...');
        scanState.isScanning = true;

        // 模拟进度更新
        var progress = 0;
        var progressInterval = setInterval(function () {
            progress += 5;
            if (progress > 90) progress = 90;
            $('#scan-progress-bar').css('width', progress + '%');
            $('#scan-progress-text').text(progress + '%');
        }, 200);

        // 发起扫描请求
        apiRequest('/api/scan/start', 'POST', {
            port_start: portStart,
            port_end: portEnd
        })
        .done(function (resp) {
            clearInterval(progressInterval);
            $('#scan-progress-bar').css('width', '100%');
            $('#scan-progress-text').text('100%');

            setTimeout(function () {
                $('#scan-progress-area').addClass('d-none');
                $('#btn-start-scan').prop('disabled', false).html('<i class="fas fa-search me-1"></i>开始扫描');
                scanState.isScanning = false;

                if (resp.success) {
                    scanState.results = resp.devices || [];
                    renderScanResults(scanState.results);
                    showToast('扫描完成，发现 ' + resp.total + ' 台设备', 'success');
                } else {
                    showToast('扫描失败: ' + (resp.error || ''), 'error');
                }
            }, 500);
        })
        .fail(function () {
            clearInterval(progressInterval);
            $('#scan-progress-area').addClass('d-none');
            $('#btn-start-scan').prop('disabled', false).html('<i class="fas fa-search me-1"></i>开始扫描');
            scanState.isScanning = false;
            showToast('扫描请求失败', 'error');
        });
    }

    /**
     * 加载扫描结果
     */
    function loadScanResults() {
        apiRequest('/api/scan/results')
            .done(function (resp) {
                if (resp.success) {
                    scanState.results = resp.devices || [];
                    renderScanResults(scanState.results);
                }
            });
    }

    /**
     * 渲染扫描结果表格
     */
    function renderScanResults(devices) {
        var tbody = $('#scan-table-body');
        tbody.empty();

        $('#scan-device-count').text(devices.length + ' 台设备');

        if (devices.length === 0) {
            tbody.html('<tr><td colspan="5" class="text-center text-muted py-4"><i class="fas fa-info-circle me-2"></i>未发现任何设备，请确保 eNSP 已启动</td></tr>');
            return;
        }

        devices.forEach(function (device) {
            var statusBadge = device.reachable
                ? '<span class="badge bg-success"><i class="fas fa-check me-1"></i>可达</span>'
                : '<span class="badge bg-secondary"><i class="fas fa-question me-1"></i>未知</span>';

            var row = '<tr>' +
                '<td><code>' + device.port + '</code></td>' +
                '<td>' + escapeHtml(device.model || 'Unknown') + '</td>' +
                '<td>' + escapeHtml(device.description || '-') + '</td>' +
                '<td>' + statusBadge + '</td>' +
                '<td>' +
                    '<button class="btn btn-sm btn-outline-primary btn-register-device" ' +
                        'data-port="' + device.port + '" ' +
                        'data-model="' + escapeHtml(device.model || 'S5700') + '" ' +
                        'data-desc="' + escapeHtml(device.description || '') + '">' +
                        '<i class="fas fa-plus me-1"></i>注册' +
                    '</button>' +
                '</td>' +
                '</tr>';
            tbody.append(row);
        });

        // 绑定注册按钮事件
        $('.btn-register-device').on('click', function () {
            var port = $(this).data('port');
            var model = $(this).data('model');
            var desc = $(this).data('desc');

            $('#register-device-port').val(port);
            $('#register-device-ip').val('127.0.0.1');
            $('#register-device-model').val(model || 'S5700');
            $('#register-device-desc').val(desc || '');
            $('#register-device-name').val('device_' + port);

            var modal = new bootstrap.Modal(document.getElementById('registerDeviceModal'));
            modal.show();
        });
    }

    /**
     * 注册设备到设备清单
     */
    function registerDevice() {
        var name = $('#register-device-name').val().trim();
        var ip = $('#register-device-ip').val().trim();
        var model = $('#register-device-model').val();
        var desc = $('#register-device-desc').val().trim();
        var port = $('#register-device-port').val();

        if (!name) {
            showToast('请输入设备名称', 'warning');
            return;
        }

        apiRequest('/api/scan/register', 'POST', {
            name: name,
            ip: ip + ':' + port,
            model: model,
            description: desc
        })
        .done(function (resp) {
            if (resp.success) {
                showToast('设备注册成功', 'success');

                // 关闭模态框
                var modal = bootstrap.Modal.getInstance(document.getElementById('registerDeviceModal'));
                if (modal) modal.hide();

                // 刷新设备列表
                loadDevices();
            } else {
                showToast('注册失败: ' + (resp.error || ''), 'error');
            }
        })
        .fail(function () {
            showToast('注册请求失败', 'error');
        });
    }

    // ==================== 辅助函数 ====================

    /**
     * HTML 转义（防 XSS）
     */
    function escapeHtml(text) {
        if (!text) return '';
        var div = document.createElement('div');
        div.appendChild(document.createTextNode(text));
        return div.innerHTML;
    }

    /**
     * 获取当前时间字符串
     */
    function getCurrentTime() {
        var now = new Date();
        var h = String(now.getHours()).padStart(2, '0');
        var m = String(now.getMinutes()).padStart(2, '0');
        var s = String(now.getSeconds()).padStart(2, '0');
        return h + ':' + m + ':' + s;
    }

    // ==================== 用户管理功能 ====================

    /**
     * 绑定用户管理页面事件
     */
    function bindUserEvents() {
        // 添加用户按钮
        $('#btn-add-user').on('click', function () {
            showUserModal('add');
        });

        // 刷新用户列表按钮
        $('#btn-refresh-users').on('click', function () {
            loadUsers();
        });

        // 保存用户按钮
        $('#btn-save-user').on('click', function () {
            saveUser();
        });

        // 保存权限按钮
        $('#btn-save-permissions').on('click', function () {
            savePermissions();
        });

        // 用户表格操作按钮（事件委托）
        $('#users-table-body').on('click', '.btn-edit-user', function () {
            var username = $(this).data('username');
            showUserModal('edit', username);
        });

        $('#users-table-body').on('click', '.btn-delete-user', function () {
            var username = $(this).data('username');
            deleteUser(username);
        });

        $('#users-table-body').on('click', '.btn-set-permissions', function () {
            var username = $(this).data('username');
            showPermissionsModal(username);
        });
    }

    /**
     * 加载用户列表
     */
    function loadUsers() {
        apiRequest('/api/users')
            .done(function (resp) {
                if (resp.success) {
                    renderUsersTable(resp.users, resp.roles);
                } else {
                    showToast('加载用户列表失败: ' + (resp.error || ''), 'error');
                }
            })
            .fail(function () {
                showToast('加载用户列表请求失败', 'error');
            });
    }

    /**
     * 渲染用户表格
     */
    function renderUsersTable(users, roles) {
        var tbody = $('#users-table-body');
        tbody.empty();

        if (!users || users.length === 0) {
            tbody.html('<tr><td colspan="5" class="text-center text-muted py-4">暂无用户数据</td></tr>');
            return;
        }

        users.forEach(function (user) {
            var roleDisplay = user.role === 'admin' ? '管理员' : '只读用户';
            var roleBadge = user.role === 'admin' ? 'bg-danger' : 'bg-info';
            var permissions = roles[user.role] || [];
            var permBadges = permissions.map(function(p) {
                var labels = {
                    'view': '查看',
                    'edit': '编辑',
                    'execute': '执行',
                    'backup': '备份',
                    'manage_users': '用户管理'
                };
                return '<span class="badge perm-badge me-1">' + (labels[p] || p) + '</span>';
            }).join('');

            var row = '<tr>' +
                '<td><strong>' + escapeHtml(user.username) + '</strong></td>' +
                '<td>' + escapeHtml(user.display_name) + '</td>' +
                '<td><span class="badge ' + roleBadge + '">' + roleDisplay + '</span></td>' +
                '<td>' + permBadges + '</td>' +
                '<td>' +
                    '<button class="btn btn-sm btn-outline-primary me-1 btn-edit-user" data-username="' + user.username + '">' +
                        '<i class="fas fa-edit"></i>' +
                    '</button>' +
                    '<button class="btn btn-sm btn-outline-warning me-1 btn-set-permissions" data-username="' + user.username + '">' +
                        '<i class="fas fa-shield-alt"></i>' +
                    '</button>' +
                    '<button class="btn btn-sm btn-outline-danger btn-delete-user" data-username="' + user.username + '">' +
                        '<i class="fas fa-trash"></i>' +
                    '</button>' +
                '</td>' +
                '</tr>';
            tbody.append(row);
        });
    }

    /**
     * 显示用户模态框
     */
    function showUserModal(mode, username) {
        $('#user-edit-mode').val(mode);
        $('#user-original-username').val(username || '');

        if (mode === 'add') {
            $('#userModalTitle').html('<i class="fas fa-user-plus me-2"></i>添加用户');
            $('#user-username').val('').prop('disabled', false);
            $('#user-password').val('');
            $('#user-display-name').val('');
            $('#user-role').val('viewer');
        } else {
            $('#userModalTitle').html('<i class="fas fa-user-edit me-2"></i>编辑用户');
            // 从表格中获取用户信息
            var row = $('button.btn-edit-user[data-username="' + username + '"]').closest('tr');
            $('#user-username').val(username).prop('disabled', true);
            $('#user-password').val('');
            $('#user-display-name').val(row.find('td:eq(1)').text());
            var roleText = row.find('td:eq(2) .badge').text();
            $('#user-role').val(roleText === '管理员' ? 'admin' : 'viewer');
        }

        var modal = new bootstrap.Modal(document.getElementById('userModal'));
        modal.show();
    }

    /**
     * 保存用户
     */
    function saveUser() {
        var mode = $('#user-edit-mode').val();
        var username = $('#user-username').val().trim();
        var password = $('#user-password').val().trim();
        var displayName = $('#user-display-name').val().trim();
        var role = $('#user-role').val();

        if (!username) {
            showToast('请输入用户名', 'warning');
            return;
        }

        if (mode === 'add' && !password) {
            showToast('请输入密码', 'warning');
            return;
        }

        if (mode === 'add') {
            // 添加用户
            apiRequest('/api/users', 'POST', {
                username: username,
                password: password,
                display_name: displayName,
                role: role
            })
            .done(function (resp) {
                if (resp.success) {
                    showToast('用户添加成功', 'success');
                    bootstrap.Modal.getInstance(document.getElementById('userModal')).hide();
                    loadUsers();
                } else {
                    showToast('添加失败: ' + (resp.error || ''), 'error');
                }
            })
            .fail(function () {
                showToast('添加用户请求失败', 'error');
            });
        } else {
            // 修改用户
            var originalUsername = $('#user-original-username').val();
            var data = {
                display_name: displayName,
                role: role
            };
            if (password) {
                data.password = password;
            }

            apiRequest('/api/users/' + originalUsername, 'PUT', data)
            .done(function (resp) {
                if (resp.success) {
                    showToast('用户修改成功', 'success');
                    bootstrap.Modal.getInstance(document.getElementById('userModal')).hide();
                    loadUsers();
                } else {
                    showToast('修改失败: ' + (resp.error || ''), 'error');
                }
            })
            .fail(function () {
                showToast('修改用户请求失败', 'error');
            });
        }
    }

    /**
     * 删除用户
     */
    function deleteUser(username) {
        if (!confirm('确认要删除用户 ' + username + ' 吗？\n\n此操作不可恢复！')) {
            return;
        }

        apiRequest('/api/users/' + username, 'DELETE')
            .done(function (resp) {
                if (resp.success) {
                    showToast('用户删除成功', 'success');
                    loadUsers();
                } else {
                    showToast('删除失败: ' + (resp.error || ''), 'error');
                }
            })
            .fail(function () {
                showToast('删除用户请求失败', 'error');
            });
    }

    /**
     * 显示权限设置模态框
     */
    function showPermissionsModal(username) {
        $('#perm-target-username').val(username);
        $('#perm-username').text(username);

        // 从表格中获取当前权限
        var row = $('button.btn-set-permissions[data-username="' + username + '"]').closest('tr');
        var badges = row.find('td:eq(3) .badge');

        // 重置所有复选框
        $('#perm-view').prop('checked', false);
        $('#perm-edit').prop('checked', false);
        $('#perm-execute').prop('checked', false);
        $('#perm-backup').prop('checked', false);
        $('#perm-manage-users').prop('checked', false);

        // 根据当前权限设置复选框
        badges.each(function() {
            var text = $(this).text();
            switch(text) {
                case '查看': $('#perm-view').prop('checked', true); break;
                case '编辑': $('#perm-edit').prop('checked', true); break;
                case '执行': $('#perm-execute').prop('checked', true); break;
                case '备份': $('#perm-backup').prop('checked', true); break;
                case '用户管理': $('#perm-manage-users').prop('checked', true); break;
            }
        });

        var modal = new bootstrap.Modal(document.getElementById('permissionsModal'));
        modal.show();
    }

    /**
     * 保存权限设置
     */
    function savePermissions() {
        var username = $('#perm-target-username').val();
        var permissions = [];

        if ($('#perm-view').is(':checked')) permissions.push('view');
        if ($('#perm-edit').is(':checked')) permissions.push('edit');
        if ($('#perm-execute').is(':checked')) permissions.push('execute');
        if ($('#perm-backup').is(':checked')) permissions.push('backup');
        if ($('#perm-manage-users').is(':checked')) permissions.push('manage_users');

        if (permissions.length === 0) {
            showToast('至少需要选择一个权限', 'warning');
            return;
        }

        apiRequest('/api/users/' + username + '/permissions', 'PUT', {
            permissions: permissions
        })
        .done(function (resp) {
            if (resp.success) {
                showToast('权限设置成功', 'success');
                bootstrap.Modal.getInstance(document.getElementById('permissionsModal')).hide();
                loadUsers();
            } else {
                showToast('设置失败: ' + (resp.error || ''), 'error');
            }
        })
        .fail(function () {
            showToast('设置权限请求失败', 'error');
        });
    }

    /**
     * 初始化用户管理页面（根据用户权限显示/隐藏）
     */
    function initUserManagement() {
        // 检查当前用户是否有管理权限
        apiRequest('/api/user/info')
            .done(function (resp) {
                if (resp.success && resp.permissions) {
                    if (resp.permissions.indexOf('manage_users') >= 0) {
                        // 显示用户管理导航
                        $('#nav-users').show();
                        // 如果当前在用户管理页面，加载用户列表
                        if (AppState.currentPage === 'users') {
                            loadUsers();
                        }
                    }
                }
            });
    }

    // 页面加载时初始化用户管理
    initUserManagement();
});
