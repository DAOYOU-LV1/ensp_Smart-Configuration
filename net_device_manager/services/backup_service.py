# -*- coding: utf-8 -*-
"""
配置备份管理模块
负责设备配置的自动备份、存储、版本管理和差异比较

功能：
1. 自动定时备份设备配置
2. 配置文件的版本管理（历史记录、版本号）
3. 配置文件的存储和检索
4. 配置差异比较功能
5. 备份日志记录
"""

import os
import json
import hashlib
import difflib
import threading
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional


# ============================================================
# 日志配置
# ============================================================

# 创建专用的日志记录器
logger = logging.getLogger("backup_service")
logger.setLevel(logging.DEBUG)

# 控制台输出
console_handler = logging.StreamFormatter = logging.Formatter(
    "[%(asctime)s] [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
)
console_handler = logging.StreamHandler()
console_handler.setFormatter(logging.Formatter(
    "[%(asctime)s] [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
))
logger.addHandler(console_handler)


# ============================================================
# 备份管理器核心类
# ============================================================

class BackupManager:
    """
    配置备份管理器

    职责：
    - 管理设备配置的备份存储
    - 维护备份版本历史
    - 提供配置差异比较
    - 记录备份操作日志
    - 支持自动定时备份
    """

    def __init__(self, backup_dir: str = "backups", max_versions: int = 50):
        """
        初始化备份管理器

        参数:
            backup_dir: 备份存储根目录路径
            max_versions: 每个设备保留的最大版本数量（防止磁盘占满）
        """
        # 备份根目录（转为绝对路径，确保一致性）
        self.backup_dir = os.path.abspath(backup_dir)
        # 最大版本保留数
        self.max_versions = max_versions
        # 定时备份调度器（后台线程）
        self._scheduler: Optional[threading.Timer] = None
        # 调度器运行标志
        self._running = False
        # 备份任务回调函数（用于连接设备获取配置）
        self._backup_callback = None

        # 初始化存储目录
        self._init_directories()
        # 初始化日志文件
        self._init_log_file()

        logger.info("备份管理器初始化完成，存储目录: %s", self.backup_dir)

    def _init_directories(self):
        """初始化备份存储目录结构"""
        # 创建备份根目录
        os.makedirs(self.backup_dir, exist_ok=True)
        # 创建日志目录
        logs_dir = os.path.join(self.backup_dir, "_logs")
        os.makedirs(logs_dir, exist_ok=True)
        logger.debug("目录结构初始化完成")

    def _init_log_file(self):
        """初始化备份日志文件处理器（按日期分割）"""
        today = datetime.now().strftime("%Y%m%d")
        log_file = os.path.join(self.backup_dir, "_logs", f"backup_{today}.log")

        # 添加文件日志处理器
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter(
            "[%(asctime)s] [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        ))
        logger.addHandler(file_handler)
        logger.debug("日志文件初始化完成: %s", log_file)

    # ============================================================
    # 1. 备份存储和检索
    # ============================================================

    def save_backup(self, device_name: str, config_text: str,
                    device_info: dict = None) -> dict:
        """
        保存设备配置备份

        参数:
            device_name: 设备名称（如 sw3、AR1）
            config_text: 设备配置文本内容
            device_info: 设备元信息（可选，如 ip、model）

        返回:
            dict: {
                "success": bool,
                "filename": str,     # 备份文件名
                "version": int,      # 版本号
                "md5": str,          # 配置内容MD5（用于去重）
                "error": str | None
            }
        """
        try:
            # 参数校验
            if not device_name or not device_name.strip():
                return {"success": False, "filename": "", "version": 0,
                        "md5": "", "error": "设备名称不能为空"}
            if not config_text or not config_text.strip():
                return {"success": False, "filename": "", "version": 0,
                        "md5": "", "error": "配置内容不能为空"}

            # 清理设备名称（移除路径分隔符防止目录遍历攻击）
            safe_name = self._sanitize_name(device_name)

            # 创建设备备份目录
            device_dir = os.path.join(self.backup_dir, safe_name)
            os.makedirs(device_dir, exist_ok=True)

            # 计算配置内容的MD5摘要（用于去重判断）
            config_md5 = hashlib.md5(config_text.encode("utf-8")).hexdigest()

            # 检查是否与上一次备份完全相同（避免重复存储）
            latest = self._get_latest_backup(safe_name)
            if latest and latest.get("md5") == config_md5:
                logger.info("设备 [%s] 配置未变化，跳过备份", device_name)
                return {
                    "success": True,
                    "filename": latest["filename"],
                    "version": latest["version"],
                    "md5": config_md5,
                    "error": None,
                    "skipped": True,
                    "message": "配置未变化，无需重复备份"
                }

            # 获取下一个版本号
            version = self._get_next_version(safe_name)

            # 生成备份文件名（时间戳 + 版本号，避免同秒冲突）
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{timestamp}_v{version}.txt"
            filepath = os.path.join(device_dir, filename)

            # 生成备份文件头信息（包含元数据）
            header = self._generate_header(
                device_name=device_name,
                device_info=device_info or {},
                version=version,
                config_md5=config_md5
            )

            # 写入备份文件
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(header)
                f.write(config_text)

            # 更新版本索引
            self._update_version_index(safe_name, {
                "filename": filename,
                "version": version,
                "md5": config_md5,
                "timestamp": datetime.now().isoformat(),
                "size": len(config_text.encode("utf-8")),
            })

            # 自动清理旧版本（保留最近N个版本）
            self._cleanup_old_versions(safe_name)

            # 记录备份日志
            self._log_backup_event(device_name, filename, "SUCCESS",
                                   f"备份成功，版本: {version}")

            logger.info("设备 [%s] 备份成功: %s (版本 %d)",
                        device_name, filename, version)

            return {
                "success": True,
                "filename": filename,
                "version": version,
                "md5": config_md5,
                "error": None
            }

        except Exception as e:
            error_msg = f"备份失败: {str(e)}"
            logger.error("设备 [%s] %s", device_name, error_msg)
            self._log_backup_event(device_name, "", "FAILED", error_msg)
            return {"success": False, "filename": "", "version": 0,
                    "md5": "", "error": error_msg}

    def get_backup(self, device_name: str, filename: str) -> dict:
        """
        获取指定备份文件内容

        参数:
            device_name: 设备名称
            filename: 备份文件名

        返回:
            dict: {
                "success": bool,
                "content": str,      # 完整备份内容
                "config": str,       # 纯配置内容（去除头部）
                "metadata": dict,    # 元数据信息
                "error": str | None
            }
        """
        try:
            safe_name = self._sanitize_name(device_name)
            filepath = os.path.join(self.backup_dir, safe_name, filename)

            if not os.path.exists(filepath):
                return {"success": False, "content": "", "config": "",
                        "metadata": {}, "error": f"备份文件不存在: {filename}"}

            with open(filepath, "r", encoding="utf-8") as f:
                full_content = f.read()

            # 分离头部元数据和配置内容
            config, metadata = self._parse_backup_file(full_content)

            return {
                "success": True,
                "content": full_content,
                "config": config,
                "metadata": metadata,
                "error": None
            }

        except Exception as e:
            return {"success": False, "content": "", "config": "",
                    "metadata": {}, "error": f"读取备份失败: {str(e)}"}

    def list_backups(self, device_name: str) -> dict:
        """
        列出指定设备的所有备份记录

        参数:
            device_name: 设备名称

        返回:
            dict: {
                "success": bool,
                "device": str,
                "backups": list,     # 备份记录列表
                "error": str | None
            }
        """
        try:
            safe_name = self._sanitize_name(device_name)
            device_dir = os.path.join(self.backup_dir, safe_name)

            if not os.path.exists(device_dir):
                return {"success": True, "device": device_name,
                        "backups": [], "error": None}

            # 读取版本索引
            index = self._load_version_index(safe_name)

            # 按版本号倒序排列（最新在前）
            backups = sorted(index.get("versions", []),
                           key=lambda x: x.get("version", 0), reverse=True)

            # 补充格式化时间显示
            for backup in backups:
                if "timestamp" in backup:
                    try:
                        dt = datetime.fromisoformat(backup["timestamp"])
                        backup["time_display"] = dt.strftime("%Y-%m-%d %H:%M:%S")
                    except (ValueError, TypeError):
                        backup["time_display"] = backup["timestamp"]

            return {"success": True, "device": device_name,
                    "backups": backups, "error": None}

        except Exception as e:
            return {"success": False, "device": device_name,
                    "backups": [], "error": f"查询备份列表失败: {str(e)}"}

    def delete_backup(self, device_name: str, filename: str) -> dict:
        """
        删除指定备份文件

        参数:
            device_name: 设备名称
            filename: 备份文件名

        返回:
            dict: {"success": bool, "error": str | None}
        """
        try:
            safe_name = self._sanitize_name(device_name)
            filepath = os.path.join(self.backup_dir, safe_name, filename)

            if not os.path.exists(filepath):
                return {"success": False, "error": f"备份文件不存在: {filename}"}

            # 删除文件
            os.remove(filepath)

            # 更新版本索引
            index = self._load_version_index(safe_name)
            index["versions"] = [
                v for v in index.get("versions", [])
                if v.get("filename") != filename
            ]
            self._save_version_index(safe_name, index)

            self._log_backup_event(device_name, filename, "DELETED", "备份已删除")
            logger.info("设备 [%s] 备份已删除: %s", device_name, filename)

            return {"success": True, "error": None}

        except Exception as e:
            return {"success": False, "error": f"删除备份失败: {str(e)}"}

    def delete_device_backups(self, device_name: str) -> dict:
        """
        删除设备的所有备份（包括备份目录和索引文件）

        参数:
            device_name: 设备名称

        返回:
            dict: {"success": bool, "error": str | None}
        """
        try:
            import shutil
            safe_name = self._sanitize_name(device_name)
            device_dir = os.path.join(self.backup_dir, safe_name)

            if not os.path.exists(device_dir):
                return {"success": False, "error": f"设备 {device_name} 的备份目录不存在"}

            # 删除整个设备备份目录
            shutil.rmtree(device_dir)

            self._log_backup_event(device_name, "", "DELETED_ALL", "设备所有备份已删除")
            logger.info("设备 [%s] 所有备份已删除", device_name)

            return {"success": True, "error": None}

        except Exception as e:
            return {"success": False, "error": f"删除设备备份失败: {str(e)}"}

    # ============================================================
    # 2. 版本管理
    # ============================================================

    def get_version_history(self, device_name: str) -> dict:
        """
        获取设备的完整版本历史

        参数:
            device_name: 设备名称

        返回:
            dict: {
                "success": bool,
                "device": str,
                "total_versions": int,
                "history": list,     # 版本历史列表
                "error": str | None
            }
        """
        try:
            safe_name = self._sanitize_name(device_name)
            index = self._load_version_index(safe_name)
            versions = index.get("versions", [])

            # 按版本号正序排列（从旧到新）
            history = sorted(versions, key=lambda x: x.get("version", 0))

            return {
                "success": True,
                "device": device_name,
                "total_versions": len(history),
                "history": history,
                "error": None
            }

        except Exception as e:
            return {"success": False, "device": device_name,
                    "total_versions": 0, "history": [],
                    "error": f"获取版本历史失败: {str(e)}"}

    def get_version_by_number(self, device_name: str, version: int) -> dict:
        """
        根据版本号获取备份内容

        参数:
            device_name: 设备名称
            version: 版本号

        返回:
            dict: {
                "success": bool,
                "content": str,
                "config": str,
                "metadata": dict,
                "error": str | None
            }
        """
        try:
            safe_name = self._sanitize_name(device_name)
            index = self._load_version_index(safe_name)

            # 查找对应版本
            target = None
            for v in index.get("versions", []):
                if v.get("version") == version:
                    target = v
                    break

            if not target:
                return {"success": False, "content": "", "config": "",
                        "metadata": {}, "error": f"版本 {version} 不存在"}

            return self.get_backup(device_name, target["filename"])

        except Exception as e:
            return {"success": False, "content": "", "config": "",
                    "metadata": {}, "error": f"获取版本失败: {str(e)}"}

    def _get_next_version(self, safe_name: str) -> int:
        """获取下一个版本号"""
        index = self._load_version_index(safe_name)
        current_max = index.get("max_version", 0)
        return current_max + 1

    def _update_version_index(self, safe_name: str, version_info: dict):
        """更新版本索引文件"""
        index = self._load_version_index(safe_name)
        index.setdefault("versions", []).append(version_info)
        index["max_version"] = version_info["version"]
        index["last_updated"] = datetime.now().isoformat()
        self._save_version_index(safe_name, index)

    def _load_version_index(self, safe_name: str) -> dict:
        """加载设备的版本索引文件"""
        index_file = os.path.join(self.backup_dir, safe_name, "_index.json")
        if os.path.exists(index_file):
            try:
                with open(index_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                logger.warning("版本索引文件损坏，将重新创建: %s", index_file)
        return {"versions": [], "max_version": 0, "last_updated": None}

    def _save_version_index(self, safe_name: str, index: dict):
        """保存版本索引文件"""
        index_file = os.path.join(self.backup_dir, safe_name, "_index.json")
        with open(index_file, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=2)

    def _get_latest_backup(self, safe_name: str) -> Optional[dict]:
        """获取最新的备份记录"""
        index = self._load_version_index(safe_name)
        versions = index.get("versions", [])
        if not versions:
            return None
        return max(versions, key=lambda x: x.get("version", 0))

    def _cleanup_old_versions(self, safe_name: str):
        """清理超出最大版本数的旧备份"""
        index = self._load_version_index(safe_name)
        versions = index.get("versions", [])

        if len(versions) <= self.max_versions:
            return

        # 按版本号排序，保留最新的N个版本
        versions_sorted = sorted(versions,
                                key=lambda x: x.get("version", 0), reverse=True)
        to_keep = versions_sorted[:self.max_versions]
        to_remove = versions_sorted[self.max_versions:]

        # 删除旧文件
        device_dir = os.path.join(self.backup_dir, safe_name)
        for old_version in to_remove:
            old_file = os.path.join(device_dir, old_version["filename"])
            if os.path.exists(old_file):
                os.remove(old_file)
                logger.info("自动清理旧版本备份: %s", old_version["filename"])

        # 更新索引
        index["versions"] = to_keep
        self._save_version_index(safe_name, index)

    # ============================================================
    # 3. 配置差异比较
    # ============================================================

    def diff_configs(self, config_old: str, config_new: str,
                     context_lines: int = 3) -> dict:
        """
        比较两份配置的差异

        参数:
            config_old: 旧配置文本
            config_new: 新配置文本
            context_lines: 差异上下文显示行数

        返回:
            dict: {
                "success": bool,
                "has_changes": bool,      # 是否有变化
                "added": int,             # 新增行数
                "removed": int,           # 删除行数
                "unified_diff": str,      # 统一差异格式（可直接显示）
                "side_by_side": list,     # 并排对比结果
                "error": str | None
            }
        """
        try:
            # 按行分割，保留换行符用于比较
            old_lines = config_old.splitlines(keepends=True)
            new_lines = config_new.splitlines(keepends=True)

            # 生成统一差异格式（类似 git diff 输出）
            diff = list(difflib.unified_diff(
                old_lines, new_lines,
                fromfile="旧版本配置",
                tofile="新版本配置",
                n=context_lines
            ))
            unified_diff = "".join(diff)

            # 生成并排对比格式（方便前端展示）
            side_by_side = list(difflib.ndiff(old_lines, new_lines))

            # 统计变化行数
            added = sum(1 for line in diff if line.startswith("+") and
                       not line.startswith("+++"))
            removed = sum(1 for line in diff if line.startswith("-") and
                         not line.startswith("---"))

            return {
                "success": True,
                "has_changes": len(diff) > 0,
                "added": added,
                "removed": removed,
                "unified_diff": unified_diff,
                "side_by_side": side_by_side,
                "error": None
            }

        except Exception as e:
            return {"success": False, "has_changes": False,
                    "added": 0, "removed": 0,
                    "unified_diff": "", "side_by_side": [],
                    "error": f"配置比较失败: {str(e)}"}

    def diff_by_version(self, device_name: str,
                        version_old: int, version_new: int) -> dict:
        """
        比较同一设备两个版本的配置差异

        参数:
            device_name: 设备名称
            version_old: 旧版本号
            version_new: 新版本号

        返回:
            dict: 差异比较结果
        """
        # 获取旧版本配置
        old_result = self.get_version_by_number(device_name, version_old)
        if not old_result["success"]:
            return {"success": False, "error": f"获取旧版本失败: {old_result['error']}"}

        # 获取新版本配置
        new_result = self.get_version_by_number(device_name, version_new)
        if not new_result["success"]:
            return {"success": False, "error": f"获取新版本失败: {new_result['error']}"}

        # 执行差异比较
        diff_result = self.diff_configs(old_result["config"], new_result["config"])
        diff_result["version_old"] = version_old
        diff_result["version_new"] = version_new
        return diff_result

    def diff_with_latest(self, device_name: str,
                         config_text: str) -> dict:
        """
        将指定配置与最新备份进行比较

        参数:
            device_name: 设备名称
            config_text: 待比较的配置文本

        返回:
            dict: 差异比较结果
        """
        safe_name = self._sanitize_name(device_name)
        latest = self._get_latest_backup(safe_name)

        if not latest:
            return {"success": True, "has_changes": True,
                    "added": len(config_text.splitlines()),
                    "removed": 0,
                    "unified_diff": f"（首次备份，共 {len(config_text.splitlines())} 行）",
                    "side_by_side": [], "error": None,
                    "is_first_backup": True}

        # 读取最新备份的配置
        latest_result = self.get_backup(device_name, latest["filename"])
        if not latest_result["success"]:
            return {"success": False, "error": f"读取最新备份失败: {latest_result['error']}"}

        return self.diff_configs(latest_result["config"], config_text)

    # ============================================================
    # 4. 自动定时备份
    # ============================================================

    def start_auto_backup(self, interval_minutes: int,
                          backup_callback) -> dict:
        """
        启动自动定时备份任务

        参数:
            interval_minutes: 备份间隔（分钟）
            backup_callback: 备份回调函数，签名为 callback() -> list[dict]
                           每个 dict 包含 {"device_name": str, "config": str}

        返回:
            dict: {"success": bool, "error": str | None}
        """
        try:
            if interval_minutes < 1:
                return {"success": False, "error": "备份间隔不能小于1分钟"}

            # 如果已有调度器在运行，先停止
            if self._scheduler and self._running:
                self.stop_auto_backup()

            self._backup_callback = backup_callback
            self._running = True

            # 启动定时器
            self._schedule_next(interval_minutes)

            logger.info("自动备份已启动，间隔: %d 分钟", interval_minutes)
            self._log_backup_event("SYSTEM", "", "AUTO_START",
                                   f"自动备份启动，间隔 {interval_minutes} 分钟")

            return {"success": True, "error": None}

        except Exception as e:
            return {"success": False, "error": f"启动自动备份失败: {str(e)}"}

    def stop_auto_backup(self) -> dict:
        """
        停止自动定时备份任务

        返回:
            dict: {"success": bool, "error": str | None}
        """
        try:
            self._running = False

            if self._scheduler:
                self._scheduler.cancel()
                self._scheduler = None

            logger.info("自动备份已停止")
            self._log_backup_event("SYSTEM", "", "AUTO_STOP", "自动备份已停止")

            return {"success": True, "error": None}

        except Exception as e:
            return {"success": False, "error": f"停止自动备份失败: {str(e)}"}

    def get_auto_backup_status(self) -> dict:
        """
        获取自动备份运行状态

        返回:
            dict: {
                "is_running": bool,
                "next_run": str,     # 下次运行时间
            }
        """
        return {
            "is_running": self._running,
            "next_run": str(self._scheduler) if self._scheduler else "未启动"
        }

    def _schedule_next(self, interval_minutes: int):
        """调度下一次备份任务"""
        if not self._running:
            return

        self._scheduler = threading.Timer(
            interval_minutes * 60.0,  # 转换为秒
            self._execute_auto_backup,
            args=[interval_minutes]
        )
        self._scheduler.daemon = True  # 设为守护线程，主程序退出时自动结束
        self._scheduler.start()

    def _execute_auto_backup(self, interval_minutes: int):
        """执行自动备份任务"""
        try:
            logger.info("开始执行自动备份任务...")
            self._log_backup_event("SYSTEM", "", "AUTO_BACKUP", "自动备份任务开始执行")

            if not self._backup_callback:
                logger.warning("未设置备份回调函数，跳过本次备份")
            else:
                # 调用回调函数获取所有设备配置
                results = self._backup_callback()
                success_count = 0
                fail_count = 0

                for item in (results or []):
                    device_name = item.get("device_name", "")
                    config = item.get("config", "")
                    if device_name and config:
                        result = self.save_backup(device_name, config)
                        if result["success"]:
                            success_count += 1
                        else:
                            fail_count += 1

                self._log_backup_event("SYSTEM", "", "AUTO_BACKUP",
                    f"自动备份完成: 成功 {success_count} 台, 失败 {fail_count} 台")

        except Exception as e:
            logger.error("自动备份执行异常: %s", str(e))
            self._log_backup_event("SYSTEM", "", "AUTO_BACKUP",
                                   f"自动备份异常: {str(e)}")
        finally:
            # 调度下一次备份
            self._schedule_next(interval_minutes)

    # ============================================================
    # 5. 备份日志记录
    # ============================================================

    def get_backup_logs(self, device_name: str = None,
                        date: str = None, limit: int = 100) -> dict:
        """
        获取备份操作日志

        参数:
            device_name: 按设备名称过滤（可选）
            date: 按日期过滤，格式 YYYY-MM-DD（可选，默认今天）
            limit: 返回记录数量上限

        返回:
            dict: {
                "success": bool,
                "logs": list,        # 日志记录列表
                "error": str | None
            }
        """
        try:
            if date is None:
                date = datetime.now().strftime("%Y-%m-%d")

            # 日志文件路径
            date_compact = date.replace("-", "")
            log_file = os.path.join(self.backup_dir, "_logs",
                                   f"backup_{date_compact}.log")

            if not os.path.exists(log_file):
                return {"success": True, "logs": [], "error": None}

            # 读取日志文件
            with open(log_file, "r", encoding="utf-8") as f:
                lines = f.readlines()

            # 解析日志记录
            logs = []
            for line in lines:
                line = line.strip()
                if not line:
                    continue

                log_entry = self._parse_log_line(line)
                if log_entry:
                    # 按设备名称过滤
                    if device_name and log_entry.get("device") != device_name:
                        continue
                    logs.append(log_entry)

            # 按时间倒序，限制数量
            logs = logs[-limit:][::-1]

            return {"success": True, "logs": logs, "error": None}

        except Exception as e:
            return {"success": False, "logs": [],
                    "error": f"读取日志失败: {str(e)}"}

    def _log_backup_event(self, device_name: str, filename: str,
                          event_type: str, message: str):
        """
        记录备份事件到结构化日志文件（JSON格式，便于检索）

        参数:
            device_name: 设备名称
            filename: 备份文件名
            event_type: 事件类型（SUCCESS/FAILED/DELETED/AUTO_START/AUTO_STOP/AUTO_BACKUP）
            message: 日志消息
        """
        try:
            # 结构化日志文件（JSON Lines 格式）
            today = datetime.now().strftime("%Y%m%d")
            json_log_file = os.path.join(
                self.backup_dir, "_logs", f"events_{today}.json"
            )

            event = {
                "timestamp": datetime.now().isoformat(),
                "device": device_name,
                "filename": filename,
                "event_type": event_type,
                "message": message
            }

            # 追加写入JSON Lines格式
            with open(json_log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")

        except Exception as e:
            logger.error("写入结构化日志失败: %s", str(e))

    def _parse_log_line(self, line: str) -> Optional[dict]:
        """解析日志行"""
        try:
            # 格式: [2026-06-22 14:30:52] [INFO] 设备 [sw3] 备份成功: 20260622_143052.txt (版本 1)
            if "] [" in line:
                parts = line.split("] [", 1)
                time_part = parts[0].lstrip("[").strip()
                rest = parts[1]
                level_end = rest.index("]")
                level = rest[:level_end].strip()
                message = rest[level_end + 1:].strip()

                # 提取设备名称
                device = ""
                if "设备 [" in message:
                    start = message.index("设备 [") + len("设备 [")
                    end = message.index("]", start)
                    device = message[start:end]

                return {
                    "time": time_part,
                    "level": level,
                    "device": device,
                    "message": message
                }
        except (ValueError, IndexError):
            pass
        return None

    # ============================================================
    # 内部工具方法
    # ============================================================

    def _sanitize_name(self, name: str) -> str:
        """
        清理设备名称（安全处理）
        移除路径分隔符等危险字符，防止目录遍历攻击
        """
        # 只保留字母、数字、下划线、连字符
        safe = "".join(c for c in name if c.isalnum() or c in ("_", "-"))
        return safe if safe else "unknown"

    def _generate_header(self, device_name: str, device_info: dict,
                         version: int, config_md5: str) -> str:
        """
        生成备份文件头部信息

        参数:
            device_name: 设备名称
            device_info: 设备元信息
            version: 版本号
            config_md5: 配置内容MD5

        返回:
            str: 格式化的文件头
        """
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ip = device_info.get("ip", "未知")
        model = device_info.get("model", "未知")

        header = (
            f"# =====================================================\n"
            f"# 设备配置备份\n"
            f"# =====================================================\n"
            f"# 设备名称: {device_name}\n"
            f"# 设备型号: {model}\n"
            f"# IP地址:   {ip}\n"
            f"# 备份时间: {now}\n"
            f"# 版本号:   {version}\n"
            f"# MD5校验:  {config_md5}\n"
            f"# =====================================================\n"
            f"#\n"
        )
        return header

    def _parse_backup_file(self, content: str) -> tuple:
        """
        解析备份文件，分离头部元数据和配置内容

        返回:
            tuple: (config_text, metadata_dict)
        """
        metadata = {}
        lines = content.split("\n")
        config_start = 0

        for i, line in enumerate(lines):
            if line.startswith("#"):
                # 解析元数据字段
                for key in ("设备名称", "设备型号", "IP地址", "备份时间", "版本号", "MD5校验"):
                    if f"# {key}:" in line:
                        value = line.split(f"# {key}:", 1)[1].strip()
                        metadata[key] = value
            else:
                config_start = i
                break

        config_text = "\n".join(lines[config_start:])
        return config_text, metadata

    def get_storage_stats(self) -> dict:
        """
        获取备份存储统计信息

        返回:
            dict: {
                "total_devices": int,
                "total_backups": int,
                "total_size_mb": float,
                "devices": list         # 各设备的统计信息
            }
        """
        total_backups = 0
        total_size = 0
        devices = []

        if not os.path.exists(self.backup_dir):
            return {"total_devices": 0, "total_backups": 0,
                    "total_size_mb": 0.0, "devices": []}

        for item in os.listdir(self.backup_dir):
            item_path = os.path.join(self.backup_dir, item)
            if os.path.isdir(item_path) and not item.startswith("_"):
                # 统计每个设备的备份数量和大小
                device_backups = 0
                device_size = 0
                for f in os.listdir(item_path):
                    if f.endswith(".txt"):
                        device_backups += 1
                        device_size += os.path.getsize(
                            os.path.join(item_path, f))

                devices.append({
                    "name": item,
                    "backup_count": device_backups,
                    "size_bytes": device_size,
                    "size_mb": round(device_size / (1024 * 1024), 2)
                })
                total_backups += device_backups
                total_size += device_size

        return {
            "total_devices": len(devices),
            "total_backups": total_backups,
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "devices": devices
        }


# ============================================================
# 模块级便捷函数（供 main.py 路由层直接调用）
# ============================================================

# 创建全局单例实例
_backup_manager: Optional[BackupManager] = None


def get_backup_manager(backup_dir: str = "backups") -> BackupManager:
    """获取备份管理器单例实例"""
    global _backup_manager
    if _backup_manager is None:
        _backup_manager = BackupManager(backup_dir=backup_dir)
    return _backup_manager


def save_backup(device_name: str, config_text: str,
                device_info: dict = None) -> dict:
    """保存设备配置备份（便捷函数）"""
    return get_backup_manager().save_backup(device_name, config_text, device_info)


def list_backups(device_name: str) -> dict:
    """列出设备所有备份（便捷函数）"""
    return get_backup_manager().list_backups(device_name)


def get_backup(device_name: str, filename: str) -> dict:
    """获取指定备份内容（便捷函数）"""
    return get_backup_manager().get_backup(device_name, filename)


def diff_configs(config_old: str, config_new: str) -> dict:
    """比较两份配置差异（便捷函数）"""
    return get_backup_manager().diff_configs(config_old, config_new)


def diff_by_version(device_name: str, version_old: int,
                    version_new: int) -> dict:
    """比较两个版本的配置差异（便捷函数）"""
    return get_backup_manager().diff_by_version(device_name, version_old,
                                                version_new)
