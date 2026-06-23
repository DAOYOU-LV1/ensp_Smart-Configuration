# -*- coding: utf-8 -*-
"""
Flask 主程序入口
实现路由定义、用户认证、权限管理、页面渲染
采用单页应用（SPA）架构，前端通过 AJAX 调用后端 API
"""

import os
import json
import difflib
from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, request, jsonify, redirect,
    url_for, session, flash, abort
)

import config
from services.device_service import DeviceManager
from services.backup_service import BackupManager
from services.llm_service import DeepSeekService
from services.scan_service import NetworkScanner

# ==================== 创建 Flask 应用 ====================
app = Flask(__name__)
app.secret_key = config.SECRET_KEY

# 初始化服务
backup_manager = BackupManager(backup_dir=config.BACKUP_DIR)
llm_service = DeepSeekService(
    api_url=config.DEEPSEEK_API_URL,
    api_key=config.DEEPSEEK_API_KEY,
    model=config.DEEPSEEK_MODEL
)
scanner = NetworkScanner(host=config.SCAN_HOST, timeout=config.SCAN_TIMEOUT)


def get_device_manager(device_name):
    """
    根据设备名称创建 DeviceManager 实例

    参数:
        device_name (str): 设备名称

    返回:
        tuple: (DeviceManager, error_message) 或 (DeviceManager, None)
    """
    device_info = config.DEVICES.get(device_name)
    if not device_info:
        return None, f'设备 {device_name} 不存在'

    # 解析 IP 和端口（格式：127.0.0.1:2000）
    ip_port = device_info['ip'].split(':')
    ip = ip_port[0]
    port = int(ip_port[1]) if len(ip_port) > 1 else 23

    # 获取设备协议（默认使用 socket 直连，eNSP 兼容性最好）
    protocol = device_info.get('protocol', 'socket')

    # 根据设备型号确定 netmiko device_type
    # 华为设备使用 huawei_telnet，思科设备使用 cisco_ios_telnet
    model = device_info.get('model', '').upper()
    if 'AR' in model or 'S5700' in model or 'S3700' in model or 'HUAWEI' in model:
        device_type = 'huawei'
    elif 'CISCO' in model or 'IOS' in model:
        device_type = 'cisco_ios'
    else:
        device_type = 'huawei'  # 默认使用华为

    dm = DeviceManager(
        ip=ip,
        port=port,
        username=config.DEVICE_USERNAME,
        password=config.DEVICE_PASSWORD,
        protocol=protocol,
        device_type=device_type
    )

    return dm, None


# ==================== 登录验证装饰器 ====================
def login_required(f):
    """登录验证装饰器，未登录用户重定向到登录页"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            if request.is_json or request.path.startswith('/api/'):
                return jsonify({'success': False, 'error': '未登录，请先登录'}), 401
            flash('请先登录', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


def permission_required(permission):
    """权限验证装饰器，检查用户是否拥有指定权限"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'username' not in session:
                if request.is_json or request.path.startswith('/api/'):
                    return jsonify({'success': False, 'error': '未登录，请先登录'}), 401
                flash('请先登录', 'warning')
                return redirect(url_for('login'))
            user_role = session.get('role', 'viewer')
            user_permissions = config.ROLE_PERMISSIONS.get(user_role, [])
            if permission not in user_permissions:
                if request.is_json or request.path.startswith('/api/'):
                    return jsonify({'success': False, 'error': '权限不足'}), 403
                abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def get_current_user():
    """获取当前登录用户信息"""
    return {
        'username': session.get('username'),
        'role': session.get('role'),
        'display_name': session.get('display_name')
    }


# ==================== 认证路由 ====================
@app.route('/login', methods=['GET', 'POST'])
def login():
    """用户登录页面"""
    if request.method == 'POST':
        # 支持 JSON 和表单两种登录方式
        if request.is_json:
            data = request.get_json()
            username = data.get('username', '').strip()
            password = data.get('password', '').strip()
        else:
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '').strip()

        if not username or not password:
            if request.is_json:
                return jsonify({'success': False, 'error': '请输入用户名和密码'})
            flash('请输入用户名和密码', 'danger')
            return render_template('login.html')

        user = config.USERS.get(username)
        if user and user['password'] == password:
            session['username'] = username
            session['role'] = user['role']
            session['display_name'] = user['display_name']
            if request.is_json:
                return jsonify({
                    'success': True,
                    'message': f'欢迎回来，{user["display_name"]}！',
                    'user': {
                        'username': username,
                        'role': user['role'],
                        'display_name': user['display_name']
                    }
                })
            flash(f'欢迎回来，{user["display_name"]}！', 'success')
            return redirect(url_for('index'))
        else:
            if request.is_json:
                return jsonify({'success': False, 'error': '用户名或密码错误'})
            flash('用户名或密码错误', 'danger')

    return render_template('login.html')


@app.route('/logout')
def logout():
    """用户登出"""
    session.clear()
    if request.is_json:
        return jsonify({'success': True, 'message': '已成功退出登录'})
    flash('已成功退出登录', 'info')
    return redirect(url_for('login'))


@app.route('/api/user/info', methods=['GET'])
@login_required
def api_user_info():
    """API: 获取当前用户信息"""
    return jsonify({
        'success': True,
        'user': get_current_user(),
        'permissions': config.ROLE_PERMISSIONS.get(session.get('role', 'viewer'), [])
    })


# ==================== 主要页面路由 ====================
@app.route('/')
@login_required
def index():
    """主页面（SPA 入口）"""
    return render_template('index.html', user=get_current_user())


# ==================== API 路由：设备管理 ====================
@app.route('/api/devices', methods=['GET'])
@login_required
def api_get_devices():
    """API: 获取设备列表"""
    devices = []
    for name, info in config.DEVICES.items():
        devices.append({
            'name': name,
            'ip': info['ip'],
            'model': info['model'],
            'description': info.get('description', '')
        })
    return jsonify({'success': True, 'devices': devices})


@app.route('/api/devices/<device_name>/test', methods=['POST'])
@login_required
@permission_required('execute')
def api_test_device(device_name):
    """API: 测试设备连接"""
    dm, error = get_device_manager(device_name)
    if error:
        return jsonify({'success': False, 'error': error})

    result = dm.test_connection()
    return jsonify(result)


@app.route('/api/devices/status', methods=['GET'])
@login_required
def api_get_devices_status():
    """API: 批量获取设备状态（用于仪表盘轮询）"""
    import socket
    import concurrent.futures

    devices_status = []

    def check_device_status(device_name, device_info):
        """检查单个设备状态（使用端口扫描，不发送命令）"""
        try:
            # 解析 IP 和端口
            ip_port = device_info['ip'].split(':')
            ip = ip_port[0]
            port = int(ip_port[1]) if len(ip_port) > 1 else 23

            # 使用 socket 端口扫描检测设备是否在线
            # 不发送任何命令，避免干扰设备
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(2)
            result = s.connect_ex((ip, port))
            s.close()

            return {
                'name': device_name,
                'ip': device_info['ip'],
                'model': device_info.get('model', 'Unknown'),
                'status': 'online' if result == 0 else 'offline',
                'error': '' if result == 0 else '端口无法连接'
            }
        except Exception as e:
            return {
                'name': device_name,
                'ip': device_info['ip'],
                'model': device_info.get('model', 'Unknown'),
                'status': 'offline',
                'error': str(e)
            }

    # 使用线程池并发检测设备状态
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = {
            executor.submit(check_device_status, name, info): name
            for name, info in config.DEVICES.items()
        }
        for future in concurrent.futures.as_completed(futures):
            try:
                status = future.result()
                devices_status.append(status)
            except Exception as e:
                device_name = futures[future]
                devices_status.append({
                    'name': device_name,
                    'ip': config.DEVICES[device_name]['ip'],
                    'model': config.DEVICES[device_name].get('model', 'Unknown'),
                    'status': 'unknown',
                    'error': str(e)
                })

    # 按设备名称排序
    devices_status.sort(key=lambda x: x['name'])

    return jsonify({
        'success': True,
        'devices': devices_status,
        'online_count': sum(1 for d in devices_status if d['status'] == 'online'),
        'total_count': len(devices_status)
    })


@app.route('/api/devices/<device_name>', methods=['DELETE'])
@login_required
@permission_required('edit')
def api_delete_device(device_name):
    """API: 删除设备（支持删除不在 config.DEVICES 中但有备份的设备）"""
    # 检查设备是否在 config.DEVICES 中
    if device_name in config.DEVICES:
        # 从设备清单中删除
        del config.DEVICES[device_name]
        # 持久化删除操作
        config._save_devices(config.DEVICES)

    # 删除设备的所有备份
    backup_result = backup_manager.delete_device_backups(device_name)

    # 如果设备不在 config.DEVICES 中且没有备份，返回错误
    if device_name not in config.DEVICES and not backup_result.get('success'):
        return jsonify({'success': False, 'error': f'设备 {device_name} 不存在且没有备份数据'})

    return jsonify({
        'success': True,
        'message': f'设备 {device_name} 已成功删除'
    })


# ==================== API 路由：配置管理 ====================
@app.route('/api/generate', methods=['POST'])
@login_required
@permission_required('edit')
def api_generate_commands():
    """API: 使用 AI 生成 CLI 命令"""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': '请求数据为空'})

    device_name = data.get('device', '')
    user_input = data.get('input', '')

    if not device_name or not user_input:
        return jsonify({'success': False, 'error': '缺少设备名称或输入内容'})

    device_info = config.DEVICES.get(device_name)
    if not device_info:
        return jsonify({'success': False, 'error': f'设备 {device_name} 不存在'})

    result = llm_service.generate_commands(user_input, device_info['model'])
    return jsonify(result)


@app.route('/api/execute', methods=['POST'])
@login_required
@permission_required('execute')
def api_execute_commands():
    """API: 执行 CLI 命令"""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': '请求数据为空'})

    device_name = data.get('device', '')
    commands = data.get('commands', '')

    if not device_name or not commands:
        return jsonify({'success': False, 'error': '缺少设备名称或命令'})

    dm, error = get_device_manager(device_name)
    if error:
        return jsonify({'success': False, 'error': error})

    connect_result = dm.connect()
    if not connect_result['success']:
        return jsonify(connect_result)

    exec_result = dm.execute_commands(commands)
    dm.disconnect()
    return jsonify(exec_result)


@app.route('/api/devices/<device_name>/save', methods=['POST'])
@login_required
@permission_required('execute')
def api_save_device_config(device_name):
    """API: 保存设备配置（执行 save 命令并自动确认）"""
    dm, error = get_device_manager(device_name)
    if error:
        return jsonify({'success': False, 'error': error})

    connect_result = dm.connect()
    if not connect_result['success']:
        return jsonify(connect_result)

    # 使用 save_config 方法，自动执行 save 并输入 yes 确认
    save_result = dm.save_config()
    dm.disconnect()

    if save_result.get('success'):
        return jsonify({
            'success': True,
            'message': f'设备 {device_name} 配置已保存',
            'output': save_result.get('output', '')
        })
    else:
        return jsonify({
            'success': False,
            'error': f'保存配置失败: {save_result.get("error", "未知错误")}'
        })


@app.route('/api/config/get/<device_name>', methods=['POST'])
@login_required
@permission_required('view')
def api_get_device_config(device_name):
    """API: 获取设备当前运行配置"""
    dm, error = get_device_manager(device_name)
    if error:
        return jsonify({'success': False, 'error': error})

    connect_result = dm.connect()
    if not connect_result['success']:
        return jsonify(connect_result)

    config_result = dm.get_config()
    dm.disconnect()
    return jsonify(config_result)


@app.route('/api/config/compare', methods=['POST'])
@login_required
@permission_required('view')
def api_config_compare():
    """API: 比较两份配置的差异"""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': '请求数据为空'})

    config1 = data.get('config1', '')
    config2 = data.get('config2', '')
    label1 = data.get('label1', '配置A')
    label2 = data.get('label2', '配置B')

    if not config1 or not config2:
        return jsonify({'success': False, 'error': '缺少配置内容'})

    # 使用 backup_manager 的差异比较功能
    diff_result = backup_manager.diff_configs(config1, config2)

    if diff_result['success']:
        # 生成 HTML 格式的差异
        html_diff = difflib.HtmlDiff().make_table(
            config1.splitlines(),
            config2.splitlines(),
            fromdesc=label1,
            todesc=label2,
            context=True
        )
        diff_result['diff_html'] = html_diff

    return jsonify(diff_result)


# ==================== API 路由：备份管理 ====================
@app.route('/api/backups/<device_name>', methods=['GET'])
@login_required
@permission_required('view')
def api_list_backups(device_name):
    """API: 获取指定设备的备份列表（不限制设备必须在 config.DEVICES 中）"""
    result = backup_manager.list_backups(device_name)
    return jsonify(result)


@app.route('/api/backups/devices', methods=['GET'])
@login_required
@permission_required('view')
def api_list_backup_devices():
    """API: 获取在线设备和有备份记录的设备列表（用于备份管理页面下拉框）"""
    import socket
    import concurrent.futures

    # 1. 获取所有有备份记录的设备
    stats = backup_manager.get_storage_stats()
    backup_devices = {}
    for d in stats.get('devices', []):
        backup_devices[d['name']] = {
            'name': d['name'],
            'backup_count': d['backup_count'],
            'size_bytes': d['size_bytes'],
            'has_backup': True
        }

    # 2. 获取所有在线设备（通过端口扫描）
    def check_device_online(device_name, device_info):
        """检查设备是否在线"""
        try:
            ip_port = device_info['ip'].split(':')
            ip = ip_port[0]
            port = int(ip_port[1]) if len(ip_port) > 1 else 23

            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(2)
            result = s.connect_ex((ip, port))
            s.close()

            return device_name, result == 0
        except:
            return device_name, False

    online_devices = set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = {
            executor.submit(check_device_online, name, info): name
            for name, info in config.DEVICES.items()
        }
        for future in concurrent.futures.as_completed(futures):
            try:
                device_name, is_online = future.result()
                if is_online:
                    online_devices.add(device_name)
            except:
                pass

    # 3. 合并在线设备和有备份的设备
    devices = []

    # 先添加在线设备
    for device_name in online_devices:
        device_info = config.DEVICES.get(device_name, {})
        backup_info = backup_devices.get(device_name, {})
        devices.append({
            'name': device_name,
            'ip': device_info.get('ip', ''),
            'model': device_info.get('model', ''),
            'status': 'online',
            'has_backup': backup_info.get('has_backup', False),
            'backup_count': backup_info.get('backup_count', 0),
            'size_bytes': backup_info.get('size_bytes', 0)
        })

    # 再添加有备份但不在线的设备
    for device_name, backup_info in backup_devices.items():
        if device_name not in online_devices:
            device_info = config.DEVICES.get(device_name, {})
            devices.append({
                'name': device_name,
                'ip': device_info.get('ip', ''),
                'model': device_info.get('model', ''),
                'status': 'offline',
                'has_backup': True,
                'backup_count': backup_info.get('backup_count', 0),
                'size_bytes': backup_info.get('size_bytes', 0)
            })

    # 按设备名称排序
    devices.sort(key=lambda x: x['name'])

    return jsonify({'success': True, 'devices': devices})


@app.route('/api/backups/<device_name>/create', methods=['POST'])
@login_required
@permission_required('backup')
def api_create_backup(device_name):
    """API: 创建设备配置备份"""
    # 获取设备信息（如果设备不在 config.DEVICES 中，使用默认值）
    device_info = config.DEVICES.get(device_name, {})

    dm, error = get_device_manager(device_name)
    if error:
        return jsonify({'success': False, 'error': error})

    # 先获取设备配置
    connect_result = dm.connect()
    if not connect_result['success']:
        return jsonify(connect_result)

    config_result = dm.get_config()
    dm.disconnect()

    if not config_result['success']:
        return jsonify(config_result)

    # 保存备份（device_info 可能为空，backup_manager 会使用默认值）
    save_result = backup_manager.save_backup(
        device_name=device_name,
        config_text=config_result['config'],
        device_info={
            'ip': device_info.get('ip', '未知'),
            'model': device_info.get('model', '未知')
        }
    )
    return jsonify(save_result)


@app.route('/api/backups/<device_name>/<filename>', methods=['GET'])
@login_required
@permission_required('view')
def api_get_backup_content(device_name, filename):
    """API: 获取备份文件内容"""
    result = backup_manager.get_backup(device_name, filename)
    return jsonify(result)


@app.route('/api/backups/<device_name>/<filename>/delete', methods=['POST'])
@login_required
@permission_required('backup')
def api_delete_backup(device_name, filename):
    """API: 删除备份文件"""
    result = backup_manager.delete_backup(device_name, filename)
    return jsonify(result)


@app.route('/api/backups/stats', methods=['GET'])
@login_required
@permission_required('view')
def api_backup_stats():
    """API: 获取备份存储统计信息"""
    stats = backup_manager.get_storage_stats()
    return jsonify({'success': True, **stats})


# ==================== API 路由：AI 分析 ====================
@app.route('/api/ai/analyze', methods=['POST'])
@login_required
@permission_required('view')
def api_analyze_config():
    """API: AI 分析设备配置"""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': '请求数据为空'})

    config_text = data.get('config', '')
    device_model = data.get('model', 'S5700')

    if not config_text:
        return jsonify({'success': False, 'error': '缺少配置内容'})

    result = llm_service.analyze_config(config_text, device_model)
    return jsonify(result)


@app.route('/api/ai/suggestions', methods=['POST'])
@login_required
@permission_required('view')
def api_get_suggestions():
    """API: 获取配置优化建议"""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': '请求数据为空'})

    config_text = data.get('config', '')
    device_model = data.get('model', 'S5700')

    if not config_text:
        return jsonify({'success': False, 'error': '缺少配置内容'})

    result = llm_service.get_optimization_suggestions(config_text, device_model)
    return jsonify(result)


@app.route('/api/ai/detect', methods=['POST'])
@login_required
@permission_required('view')
def api_detect_anomalies():
    """API: 检测配置异常"""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': '请求数据为空'})

    config_text = data.get('config', '')
    device_model = data.get('model', 'S5700')

    if not config_text:
        return jsonify({'success': False, 'error': '缺少配置内容'})

    result = llm_service.detect_anomalies(config_text, device_model)
    return jsonify(result)


@app.route('/api/ai/explain', methods=['POST'])
@login_required
@permission_required('view')
def api_explain_command():
    """API: 解释 CLI 命令"""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': '请求数据为空'})

    command = data.get('command', '')
    device_model = data.get('model', 'S5700')

    if not command:
        return jsonify({'success': False, 'error': '缺少命令内容'})

    result = llm_service.explain_command(command, device_model)
    return jsonify(result)


# ==================== API 路由：网络扫描 ====================
@app.route('/api/scan/start', methods=['POST'])
@login_required
@permission_required('execute')
def api_start_scan():
    """API: 启动网络扫描"""
    data = request.get_json() or {}
    port_start = data.get('port_start', config.SCAN_PORT_START)
    port_end = data.get('port_end', config.SCAN_PORT_END)

    # 执行扫描
    devices = scanner.scan_and_identify(port_start, port_end, config.SCAN_MAX_WORKERS)
    scanner.set_results(devices)

    return jsonify({
        'success': True,
        'devices': devices,
        'total': len(devices)
    })


@app.route('/api/scan/status', methods=['GET'])
@login_required
def api_scan_status():
    """API: 获取扫描进度和状态"""
    status = scanner.get_scan_status()
    return jsonify({'success': True, **status})


@app.route('/api/scan/results', methods=['GET'])
@login_required
def api_scan_results():
    """API: 获取扫描结果"""
    results = scanner.get_results()
    return jsonify({
        'success': True,
        'devices': results,
        'total': len(results)
    })


@app.route('/api/scan/register', methods=['POST'])
@login_required
@permission_required('edit')
def api_register_device():
    """API: 将扫描发现的设备注册到设备清单"""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': '请求数据为空'})

    device_name = data.get('name', '').strip()
    device_ip = data.get('ip', '').strip()
    device_model = data.get('model', 'S5700')
    device_desc = data.get('description', '')

    if not device_name or not device_ip:
        return jsonify({'success': False, 'error': '缺少设备名称或IP'})

    # 检查设备名是否已存在
    if device_name in config.DEVICES:
        return jsonify({'success': False, 'error': f'设备名 {device_name} 已存在'})

    # 添加到设备清单（默认使用 socket 协议，eNSP 兼容性最好）
    config.DEVICES[device_name] = {
        'ip': device_ip,
        'model': device_model,
        'description': device_desc,
        'protocol': 'socket'
    }

    # 持久化设备清单到文件，重启后自动恢复
    config._save_devices(config.DEVICES)

    return jsonify({
        'success': True,
        'message': f'设备 {device_name} 注册成功',
        'device': config.DEVICES[device_name]
    })


# ==================== 用户管理路由（仅管理员） ====================
@app.route('/api/users', methods=['GET'])
@login_required
@permission_required('manage_users')
def api_get_users():
    """API: 获取用户列表（仅管理员）"""
    users = []
    for username, info in config.USERS.items():
        users.append({
            'username': username,
            'role': info['role'],
            'display_name': info['display_name']
        })
    return jsonify({
        'success': True,
        'users': users,
        'roles': config.ROLE_PERMISSIONS
    })


@app.route('/api/users', methods=['POST'])
@login_required
@permission_required('manage_users')
def api_add_user():
    """API: 添加用户（仅管理员）"""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': '请求数据为空'})

    username = data.get('username', '').strip()
    password = data.get('password', '').strip()
    display_name = data.get('display_name', '').strip()
    role = data.get('role', 'viewer').strip()

    # 参数验证
    if not username or not password:
        return jsonify({'success': False, 'error': '用户名和密码不能为空'})

    if len(username) < 3:
        return jsonify({'success': False, 'error': '用户名至少3个字符'})

    if len(password) < 6:
        return jsonify({'success': False, 'error': '密码至少6个字符'})

    # 检查用户名是否已存在
    if username in config.USERS:
        return jsonify({'success': False, 'error': f'用户名 {username} 已存在'})

    # 检查角色是否有效
    if role not in config.ROLE_PERMISSIONS:
        return jsonify({'success': False, 'error': f'无效的角色: {role}'})

    # 添加用户
    config.USERS[username] = {
        'password': password,
        'role': role,
        'display_name': display_name or username
    }

    # 持久化用户数据
    config._save_users(config.USERS)

    return jsonify({
        'success': True,
        'message': f'用户 {username} 添加成功'
    })


@app.route('/api/users/<username>', methods=['PUT'])
@login_required
@permission_required('manage_users')
def api_update_user(username):
    """API: 修改用户（仅管理员）"""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': '请求数据为空'})

    # 检查用户是否存在
    if username not in config.USERS:
        return jsonify({'success': False, 'error': f'用户 {username} 不存在'})

    # 更新用户信息
    if 'password' in data and data['password'].strip():
        password = data['password'].strip()
        if len(password) < 6:
            return jsonify({'success': False, 'error': '密码至少6个字符'})
        config.USERS[username]['password'] = password

    if 'display_name' in data:
        config.USERS[username]['display_name'] = data['display_name'].strip() or username

    if 'role' in data:
        role = data['role'].strip()
        if role not in config.ROLE_PERMISSIONS:
            return jsonify({'success': False, 'error': f'无效的角色: {role}'})
        config.USERS[username]['role'] = role

    # 持久化用户数据
    config._save_users(config.USERS)

    return jsonify({
        'success': True,
        'message': f'用户 {username} 修改成功'
    })


@app.route('/api/users/<username>', methods=['DELETE'])
@login_required
@permission_required('manage_users')
def api_delete_user(username):
    """API: 删除用户（仅管理员）"""
    # 检查用户是否存在
    if username not in config.USERS:
        return jsonify({'success': False, 'error': f'用户 {username} 不存在'})

    # 不允许删除自己
    if username == session.get('username'):
        return jsonify({'success': False, 'error': '不能删除当前登录的用户'})

    # 不允许删除最后一个管理员
    admin_count = sum(1 for u in config.USERS.values() if u['role'] == 'admin')
    if config.USERS[username]['role'] == 'admin' and admin_count <= 1:
        return jsonify({'success': False, 'error': '不能删除最后一个管理员'})

    # 删除用户
    del config.USERS[username]

    # 持久化用户数据
    config._save_users(config.USERS)

    return jsonify({
        'success': True,
        'message': f'用户 {username} 删除成功'
    })


@app.route('/api/users/<username>/permissions', methods=['PUT'])
@login_required
@permission_required('manage_users')
def api_set_user_permissions(username):
    """API: 设置用户权限（仅管理员）"""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': '请求数据为空'})

    # 检查用户是否存在
    if username not in config.USERS:
        return jsonify({'success': False, 'error': f'用户 {username} 不存在'})

    # 获取权限列表
    permissions = data.get('permissions', [])

    # 根据权限确定角色
    # 如果拥有所有权限，设为 admin
    # 否则设为 viewer（只有 view 权限）
    all_permissions = ['view', 'edit', 'execute', 'backup', 'manage_users']
    if set(permissions) == set(all_permissions):
        role = 'admin'
    elif 'view' in permissions and len(permissions) == 1:
        role = 'viewer'
    else:
        # 对于自定义权限，我们仍然使用角色系统
        # 但可以扩展为支持自定义权限
        if 'manage_users' in permissions:
            role = 'admin'
        elif 'edit' in permissions or 'execute' in permissions or 'backup' in permissions:
            # 由于我们删除了 operator 角色，这里设为 admin
            role = 'admin'
        else:
            role = 'viewer'

    config.USERS[username]['role'] = role

    # 持久化用户数据
    config._save_users(config.USERS)

    return jsonify({
        'success': True,
        'message': f'用户 {username} 权限设置成功',
        'role': role,
        'permissions': config.ROLE_PERMISSIONS.get(role, [])
    })


# ==================== 错误处理 ====================
@app.errorhandler(400)
def bad_request(e):
    """400 请求错误"""
    if request.is_json or request.path.startswith('/api/'):
        return jsonify({'success': False, 'error': '请求参数错误'}), 400
    return render_template('login.html'), 400


@app.errorhandler(401)
def unauthorized(e):
    """401 未授权"""
    if request.is_json or request.path.startswith('/api/'):
        return jsonify({'success': False, 'error': '未登录，请先登录'}), 401
    flash('请先登录', 'warning')
    return redirect(url_for('login'))


@app.errorhandler(403)
def forbidden(e):
    """403 权限不足"""
    if request.is_json or request.path.startswith('/api/'):
        return jsonify({'success': False, 'error': '权限不足，无法访问该资源'}), 403
    return render_template('login.html'), 403


@app.errorhandler(404)
def page_not_found(e):
    """404 页面不存在"""
    if request.is_json or request.path.startswith('/api/'):
        return jsonify({'success': False, 'error': '请求的资源不存在'}), 404
    return redirect(url_for('index'))


@app.errorhandler(500)
def internal_error(e):
    """500 服务器内部错误"""
    if request.is_json or request.path.startswith('/api/'):
        return jsonify({'success': False, 'error': '服务器内部错误'}), 500
    return redirect(url_for('index'))


# ==================== 模板上下文处理器 ====================
@app.context_processor
def inject_globals():
    """向所有模板注入全局变量"""
    return {
        'app_name': '网络设备自动配置备份系统',
        'current_year': datetime.now().year,
        'role_permissions': config.ROLE_PERMISSIONS,
        'user': get_current_user() if 'username' in session else None
    }


# ==================== CORS 支持（开发环境） ====================
@app.after_request
def after_request(response):
    """添加 CORS 头（开发环境使用）"""
    response.headers.add('Access-Control-Allow-Origin', '*')
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
    response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE,OPTIONS')
    return response


# ==================== 启动应用 ====================
if __name__ == '__main__':
    # 确保备份目录存在
    os.makedirs(config.BACKUP_DIR, exist_ok=True)

    # 启动 Flask 应用
    app.run(host='0.0.0.0', port=5000, debug=True)






