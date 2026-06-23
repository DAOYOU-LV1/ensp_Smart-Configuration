# -*- coding: utf-8 -*-
"""
services 包初始化文件
导出所有服务类和便捷函数
"""

from .llm_service import DeepSeekService, create_deepseek_service
from .device_service import DeviceManager
from .backup_service import (
    BackupManager,
    get_backup_manager,
    save_backup,
    list_backups,
    get_backup,
    diff_configs,
    diff_by_version,
)
from .scan_service import NetworkScanner, quick_scan

__all__ = [
    # LLM 服务
    'DeepSeekService',
    'create_deepseek_service',

    # 设备服务
    'DeviceManager',

    # 备份服务
    'BackupManager',
    'get_backup_manager',
    'save_backup',
    'list_backups',
    'get_backup',
    'diff_configs',
    'diff_by_version',

    # 扫描服务
    'NetworkScanner',
    'quick_scan',
]
