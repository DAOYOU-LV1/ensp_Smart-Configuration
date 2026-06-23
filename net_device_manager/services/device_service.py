# -*- coding: utf-8 -*-
"""
网络设备连接服务模块
支持 SSH (netmiko/paramiko) 和 Telnet 协议连接网络设备（交换机、路由器）

功能：
  - 单设备/批量设备连接
  - 执行配置命令（单条/批量）
  - 获取设备运行配置
  - 完善的错误处理和日志记录
  - 兼容 main.py 中的调用接口

参考实现：
  - switch_ssh_netmiko/backconfig.py  (netmiko 华为设备连接与命令执行)
  - switch_ssh_paramiko/switch.py     (paramiko 批量备份华为设备配置)
"""

import os
import re
import time
import logging
from datetime import datetime
from typing import Dict, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

import paramiko
from netmiko import ConnectHandler
from netmiko.exceptions import (
    NetMikoTimeoutException,
    NetMikoAuthenticationException,
    SSHException as NetMikoSSHException,
)

# 尝试导入 telnetlib（兼容旧代码中的 Telnet 模式）
try:
    import telnetlib
    TELNET_AVAILABLE = True
except ImportError:
    TELNET_AVAILABLE = False

# ==================== 日志配置 ====================
LOG_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs"
)
os.makedirs(LOG_DIR, exist_ok=True)

logger = logging.getLogger("device_service")
logger.setLevel(logging.DEBUG)

if not logger.handlers:
    # 控制台处理器
    _console = logging.StreamHandler()
    _console.setLevel(logging.INFO)
    _console.setFormatter(logging.Formatter(
        "[%(asctime)s] %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    ))
    logger.addHandler(_console)

    # 文件处理器（按日期命名）
    _log_file = os.path.join(
        LOG_DIR, "device_%s.log" % datetime.now().strftime("%Y%m%d")
    )
    _file = logging.FileHandler(_log_file, encoding="utf-8")
    _file.setLevel(logging.DEBUG)
    _file.setFormatter(logging.Formatter(
        "[%(asctime)s] %(levelname)s [%(funcName)s:%(lineno)d] - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    ))
    logger.addHandler(_file)


class DeviceManager:
    """
    网络设备连接管理器

    支持四种连接方式：
      - ssh_netmiko  : 使用 netmiko 库（推荐，自动处理分页/提示符等）
      - ssh_paramiko : 使用 paramiko 库（底层控制，适合自定义场景）
      - telnet       : 使用 netmiko 的 Telnet 设备类型
      - telnet_raw   : 使用原生 telnetlib（兼容旧代码）

    与 main.py 兼容的接口：
      connect()          -> dict {'success': bool, ...}
      disconnect()       -> None
      test_connection()  -> dict {'success': bool, ...}
      execute_commands() -> dict {'success': bool, 'output': str, ...}
      get_config()       -> dict {'success': bool, 'config': str, ...}
    """

    # 华为设备常用命令映射
    HUAWEI_CMD = {
        "get_config":     "display current-configuration",
        "get_version":    "display version",
        "get_interfaces": "display ip interface brief",
        "get_mac_table":  "display mac-address",
        "get_arp_table":  "display arp",
        "get_cpu":        "display cpu-usage",
        "get_memory":     "display memory-usage",
        "get_routes":     "display ip routing-table",
        "save_config":    "save",
        "disable_paging": "screen-length 0 temporary",
    }

    # Cisco 设备常用命令映射
    CISCO_CMD = {
        "get_config":     "show running-config",
        "get_version":    "show version",
        "get_interfaces": "show ip interface brief",
        "get_mac_table":  "show mac address-table",
        "get_arp_table":  "show arp",
        "get_cpu":        "show processes cpu",
        "get_memory":     "show memory statistics",
        "get_routes":     "show ip route",
        "save_config":    "write memory",
        "disable_paging": "terminal length 0",
    }

    def __init__(self, ip, username=None, password=None, device_type="huawei",
                 protocol="ssh_netmiko", port=22, secret="", timeout=30,
                 name="", model="", description=""):
        """
        初始化设备管理器

        参数：
            ip          : 设备 IP 地址
            username    : 登录用户名（默认从 config 读取）
            password    : 登录密码（默认从 config 读取）
            device_type : 设备类型，如 'huawei', 'cisco_ios'
            protocol    : 连接协议，'ssh_netmiko' / 'ssh_paramiko' / 'telnet' / 'telnet_raw'
            port        : SSH/Telnet 端口号
            secret      : 特权模式密码（Cisco 设备用）
            timeout     : 连接超时（秒）
            name        : 设备名称
            model       : 设备型号
            description : 设备描述
        """
        import config as app_config
        self._username = username or app_config.DEVICE_USERNAME
        self._password = password or app_config.DEVICE_PASSWORD

        self._ip = ip
        self._name = name or ip
        self._device_type = device_type
        self._protocol = protocol
        self._port = port
        self._secret = secret
        self._timeout = timeout
        self._model = model
        self._description = description

        # netmiko 连接对象（ssh_netmiko / telnet 模式使用）
        self._net_connect = None
        # paramiko 客户端和交互式 shell（ssh_paramiko 模式使用）
        self._ssh_client: Optional[paramiko.SSHClient] = None
        self._shell: Optional[paramiko.Channel] = None
        # 原生 telnet 连接（telnet_raw 模式使用，兼容旧代码）
        self.tn = None

        self._is_connected = False

        # 根据设备类型选择命令集
        if "cisco" in device_type.lower():
            self._cmd = self.CISCO_CMD
        else:
            self._cmd = self.HUAWEI_CMD

        logger.info(
            "DeviceManager 初始化: %s(%s), 协议=%s, 类型=%s",
            self._name, self._ip, protocol, device_type
        )

    # ------------------------------------------------------------------ #
    #                              属性
    # ------------------------------------------------------------------ #
    @property
    def is_connected(self):
        """是否已连接"""
        return self._is_connected

    # ------------------------------------------------------------------ #
    #                     连接 / 断开 / 测试
    # ------------------------------------------------------------------ #
    def connect(self):
        """
        连接设备

        返回格式: {'success': bool, 'message': str, 'error': str, ...}
        """
        start = time.time()
        logger.info("开始连接: %s(%s), 协议=%s", self._name, self._ip, self._protocol)

        try:
            if self._protocol == "ssh_netmiko":
                result = self._connect_netmiko()
            elif self._protocol == "ssh_paramiko":
                result = self._connect_paramiko()
            elif self._protocol == "telnet":
                result = self._connect_telnet()
            elif self._protocol == "telnet_raw":
                result = self._connect_telnet_raw()
            elif self._protocol == "socket":
                result = self._connect_socket()
            else:
                result = {"success": False, "error": "不支持的连接协议: %s" % self._protocol}

        except NetMikoTimeoutException:
            result = {"success": False, "error": "连接超时，请检查设备IP和网络连通性"}
        except NetMikoAuthenticationException:
            result = {"success": False, "error": "认证失败，请检查用户名和密码"}
        except paramiko.AuthenticationException:
            result = {"success": False, "error": "SSH认证失败，请检查用户名和密码"}
        except paramiko.SSHException as exc:
            result = {"success": False, "error": "SSH错误: %s" % exc}
        except Exception as exc:
            logger.exception("连接异常: %s(%s)", self._name, self._ip)
            result = {"success": False, "error": "连接异常: %s" % exc}

        result["elapsed_time"] = round(time.time() - start, 2)
        result.setdefault("device_ip", self._ip)
        result.setdefault("device_name", self._name)

        if result["success"]:
            self._is_connected = True
            logger.info("连接成功: %s(%s), 耗时%.2fs", self._name, self._ip, result["elapsed_time"])
        else:
            logger.error("连接失败: %s(%s), %s", self._name, self._ip, result.get("error", ""))
        return result

    def disconnect(self):
        """断开连接，释放资源"""
        try:
            if self._net_connect is not None:
                self._net_connect.disconnect()
                self._net_connect = None
                logger.info("netmiko 连接已断开: %s(%s)", self._name, self._ip)

            if self._ssh_client is not None:
                if self._shell:
                    self._shell.close()
                    self._shell = None
                self._ssh_client.close()
                self._ssh_client = None
                logger.info("paramiko 连接已断开: %s(%s)", self._name, self._ip)

            if self.tn is not None:
                try:
                    # 只发送一次 quit 命令
                    self.tn.write(b'quit\r\n')
                    time.sleep(0.5)
                    self.tn.close()
                except Exception:
                    pass
                self.tn = None
                logger.info("telnet_raw 连接已断开: %s(%s)", self._name, self._ip)

            # 断开 socket 连接（只在 socket 协议时调用）
            if self._protocol == "socket":
                self._disconnect_socket()

            self._is_connected = False
        except Exception as exc:
            logger.warning("断开连接异常: %s(%s), %s", self._name, self._ip, exc)

    def test_connection(self):
        """
        测试设备连接是否可达

        返回格式: {'success': bool, 'message': str, ...}
        """
        result = self.connect()
        if result["success"]:
            try:
                if self._protocol in ("ssh_netmiko", "telnet"):
                    prompt = self._net_connect.find_prompt()
                    result["message"] = "连接成功，设备提示符: %s" % prompt
                elif self._protocol == "telnet_raw":
                    # 原生 telnet 获取提示符
                    self.tn.write(b'\n')
                    time.sleep(0.5)
                    output = self.tn.read_very_eager().decode('ascii', errors='ignore')
                    device_name = ""
                    if '<' in output and '>' in output:
                        start = output.rfind('<') + 1
                        end = output.rfind('>')
                        if start < end:
                            device_name = output[start:end]
                    result["message"] = "连接成功，设备: %s" % device_name
                    result["device_name"] = device_name
                else:
                    result["message"] = "SSH (paramiko) 连接测试成功"
            except Exception:
                result["message"] = result.get("message", "连接成功")
        self.disconnect()
        return result

    # ------------------------------------------------------------------ #
    #                           命令执行
    # ------------------------------------------------------------------ #
    def execute_commands(self, commands):
        """
        执行一条或多条命令

        参数：
            commands : 字符串（多条命令用换行分隔）或命令列表

        返回格式:
            {'success': bool, 'output': str, 'message': str, ...}
        """
        if not self._is_connected:
            return {"success": False, "error": "设备未连接，请先调用 connect()", "output": ""}

        # 统一转为列表
        if isinstance(commands, str):
            cmd_list = [c.strip() for c in commands.strip().split("\n") if c.strip()]
        elif isinstance(commands, list):
            cmd_list = [c.strip() for c in commands if c.strip()]
        else:
            return {"success": False, "error": "命令格式错误", "output": ""}

        if not cmd_list:
            return {"success": False, "error": "没有要执行的命令", "output": ""}

        logger.info("执行命令: %s(%s), 共%d条", self._name, self._ip, len(cmd_list))

        outputs = []
        failed = []

        for cmd in cmd_list:
            single = self._execute_single(cmd)
            if single["success"]:
                outputs.append(">>> %s\n%s" % (cmd, single.get("output", "")))
            else:
                outputs.append(">>> %s\n[ERROR] %s" % (cmd, single.get("error", "")))
                failed.append(cmd)

        combined = "\n\n".join(outputs)

        if failed:
            logger.warning("部分命令失败: %s(%s), %s", self._name, self._ip, failed)
            return {
                "success": False,
                "output": combined,
                "error": "%d 条命令执行失败" % len(failed),
                "message": "部分命令失败: %s" % ", ".join(failed),
            }

        logger.info("全部命令执行成功: %s(%s)", self._name, self._ip)
        return {
            "success": True,
            "output": combined,
            "message": "全部 %d 条命令执行成功" % len(cmd_list),
        }

    def _execute_single(self, command, read_timeout=30):
        """执行单条命令，返回结果字典"""
        start = time.time()
        try:
            if self._protocol in ("ssh_netmiko", "telnet"):
                output = self._net_connect.send_command(command, read_timeout=read_timeout)
            elif self._protocol == "ssh_paramiko":
                # paramiko 方式（参考 switch_ssh_paramiko/switch.py）
                self._shell.send(command + "\n")
                time.sleep(2)
                output = self._recv_paramiko_output()
            elif self._protocol == "telnet_raw":
                # 原生 telnet 方式
                self.tn.write(command.encode('ascii') + b'\n')
                time.sleep(0.5)
                output = self.tn.read_very_eager().decode('ascii', errors='ignore')
            elif self._protocol == "socket":
                # 原始 socket 方式（参考 mcpensp1 项目）
                # 使用智能等待，最大 10 秒
                result = self._execute_socket(command, timeout=10)
                if not result["success"]:
                    return result
                output = result["output"]
            else:
                return {"success": False, "error": "不支持的协议: %s" % self._protocol, "output": ""}

            elapsed = time.time() - start
            logger.debug("命令完成: %s, 耗时%.2fs, 输出%d字符", command, elapsed, len(output))
            return {"success": True, "output": output}

        except Exception as exc:
            logger.error("命令异常: %s, %s", command, exc)
            return {"success": False, "error": str(exc), "output": ""}

    # ------------------------------------------------------------------ #
    #                    获取配置 / 版本 / 接口信息
    # ------------------------------------------------------------------ #
    def get_config(self):
        """
        获取设备当前运行配置

        返回格式（兼容 main.py）:
            {'success': bool, 'config': str, 'message': str, ...}
        """
        logger.info("获取设备配置: %s(%s)", self._name, self._ip)

        if self._protocol == "telnet_raw":
            # 原生 telnet 获取配置
            return self._get_config_telnet_raw()

        # socket 协议使用专门的方法获取配置
        if self._protocol == "socket":
            return self._get_config_socket()

        result = self._execute_single(self._cmd["get_config"], read_timeout=120)

        if result["success"]:
            config_text = self._clean_config_output(result["output"])
            logger.info("获取配置成功: %s(%s), 配置长度%d字符", self._name, self._ip, len(config_text))
            return {
                "success": True,
                "config": config_text,
                "message": "获取配置成功",
                "device_ip": self._ip,
                "device_name": self._name,
            }

        logger.error("获取配置失败: %s(%s), %s", self._name, self._ip, result.get("error"))
        return {
            "success": False,
            "config": "",
            "error": result.get("error", "获取配置失败"),
            "device_ip": self._ip,
            "device_name": self._name,
        }

    def _get_config_socket(self):
        """socket 协议获取配置（智能等待版本）"""
        import socket as sock

        if not self._is_connected:
            return {"success": False, "config": "", "error": "设备未连接"}

        try:
            # 发送 display current-configuration 命令
            self._socket.send(b'display current-configuration\r\n')

            # 基于数据就绪的轮询读取，检测提示符判断输出结束
            output = ""
            self._socket.settimeout(2)  # 每次 recv 等待 2 秒
            deadline = time.time() + 60  # 最大等待 60 秒

            while time.time() < deadline:
                try:
                    chunk = self._socket.recv(65536).decode('gbk', errors='ignore')
                    if chunk:
                        output += chunk
                        # 检测到提示符表示输出结束
                        stripped = output.rstrip()
                        if stripped.endswith('>') or stripped.endswith(']'):
                            break
                    else:
                        time.sleep(0.5)
                except sock.timeout:
                    if output:  # 已有数据且超时，认为输出结束
                        break

            self._socket.settimeout(None)  # 恢复默认超时

            # 清理配置输出
            config_text = self._clean_config_output(output)

            return {
                "success": True,
                "config": config_text,
                "message": "获取配置成功",
                "device_ip": self._ip,
                "device_name": self._name,
            }
        except Exception as e:
            logger.error("获取配置失败: %s(%s), %s", self._name, self._ip, str(e))
            return {
                "success": False,
                "config": "",
                "error": str(e),
                "device_ip": self._ip,
                "device_name": self._name,
            }

    def _get_config_telnet_raw(self):
        """原生 telnet 模式获取配置"""
        if not self.tn:
            return {"success": False, "config": "", "error": "未连接到设备"}
        try:
            self.tn.write(b'display current-configuration\n')
            time.sleep(3)
            config_text = ""
            max_retries = 10
            for _ in range(max_retries):
                chunk = self.tn.read_very_eager().decode('ascii', errors='ignore')
                config_text += chunk
                time.sleep(0.5)
                if 'return' in config_text and config_text.rstrip().endswith('>'):
                    break
            return {"success": True, "config": config_text, "error": None,
                    "device_ip": self._ip, "device_name": self._name}
        except Exception as exc:
            return {"success": False, "config": "", "error": "获取配置失败: %s" % exc,
                    "device_ip": self._ip, "device_name": self._name}

    def get_version(self):
        """获取设备版本信息"""
        r = self._execute_single(self._cmd["get_version"])
        r.setdefault("device_ip", self._ip)
        r.setdefault("device_name", self._name)
        return r

    def get_interfaces(self):
        """获取接口简要信息"""
        r = self._execute_single(self._cmd["get_interfaces"])
        r.setdefault("device_ip", self._ip)
        r.setdefault("device_name", self._name)
        return r

    def get_cpu_usage(self):
        """获取 CPU 使用率"""
        r = self._execute_single(self._cmd["get_cpu"])
        r.setdefault("device_ip", self._ip)
        r.setdefault("device_name", self._name)
        return r

    def get_memory_usage(self):
        """获取内存使用率"""
        r = self._execute_single(self._cmd["get_memory"])
        r.setdefault("device_ip", self._ip)
        r.setdefault("device_name", self._name)
        return r

    def save_config(self):
        """保存设备配置"""
        r = self._execute_single(self._cmd["save_config"])
        r.setdefault("device_ip", self._ip)
        r.setdefault("device_name", self._name)
        return r

    # ------------------------------------------------------------------ #
    #                        内部连接方法
    # ------------------------------------------------------------------ #
    def _connect_netmiko(self):
        """
        使用 netmiko 建立 SSH 连接
        参考: switch_ssh_netmiko/backconfig.py
        """
        params = {
            "device_type":  self._device_type,
            "host":         self._ip,
            "username":     self._username,
            "password":     self._password,
            "port":         self._port,
            "timeout":      self._timeout,
            "conn_timeout": self._timeout,
            "auth_timeout": self._timeout,
        }
        if self._secret:
            params["secret"] = self._secret

        logger.debug("netmiko SSH 连接: %s:%d", self._ip, self._port)
        self._net_connect = ConnectHandler(**params)
        # 禁用分页（华为: screen-length 0 temporary, Cisco: terminal length 0）
        self._net_connect.send_command(self._cmd["disable_paging"], read_timeout=10)
        return {"success": True, "message": "SSH (netmiko) 连接成功"}

    def _connect_paramiko(self):
        """
        使用 paramiko 建立 SSH 连接
        参考: switch_ssh_paramiko/switch.py
        """
        logger.debug("paramiko SSH 连接: %s:%d", self._ip, self._port)

        self._ssh_client = paramiko.SSHClient()
        self._ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        self._ssh_client.connect(
            hostname=self._ip,
            port=self._port,
            username=self._username,
            password=self._password,
            timeout=self._timeout,
            allow_agent=False,
            look_for_keys=False,
        )

        # 获取交互式 shell（参考 switch_ssh_paramiko/switch.py 的 invoke_shell 方式）
        self._shell = self._ssh_client.invoke_shell()
        self._shell.settimeout(self._timeout)

        # 等待登录完成，清空登录 banner
        time.sleep(1)
        self._recv_paramiko_output()

        # 禁用分页
        self._shell.send(self._cmd["disable_paging"] + "\n")
        time.sleep(0.5)
        self._recv_paramiko_output()

        return {"success": True, "message": "SSH (paramiko) 连接成功"}

    def _connect_telnet(self):
        """使用 netmiko 的 Telnet 模式连接"""
        telnet_type = self._device_type
        if not telnet_type.endswith("_telnet"):
            telnet_type += "_telnet"

        # 使用实际端口号，而不是硬编码的 23
        port = self._port if self._port else 23

        params = {
            "device_type":  telnet_type,
            "host":         self._ip,
            "username":     self._username,
            "password":     self._password,
            "port":         port,
            "timeout":      self._timeout,
            "conn_timeout": self._timeout,
        }
        if self._secret:
            params["secret"] = self._secret

        logger.debug("netmiko Telnet 连接: %s:%s", self._ip, port)
        self._net_connect = ConnectHandler(**params)
        self._net_connect.send_command(self._cmd["disable_paging"], read_timeout=10)
        return {"success": True, "message": "Telnet 连接成功"}

    def _connect_telnet_raw(self):
        """
        使用原生 telnetlib 建立 Telnet 连接（兼容旧代码）
        """
        if not TELNET_AVAILABLE:
            return {"success": False, "error": "telnetlib 模块不可用（Python 3.13+已移除）"}

        # 使用实际端口号，而不是硬编码的 23
        port = self._port if self._port else 23

        logger.debug("原生 Telnet 连接: %s:%s", self._ip, port)
        import config as app_config
        timeout = getattr(app_config, 'TELNET_TIMEOUT', self._timeout)

        self.tn = telnetlib.Telnet(self._ip, port=port, timeout=timeout)
        time.sleep(0.5)

        # 等待用户名提示并输入
        self.tn.read_until(b'Username:', timeout=5)
        self.tn.write(self._username.encode('ascii') + b'\n')
        time.sleep(0.3)

        # 等待密码提示并输入
        self.tn.read_until(b'Password:', timeout=5)
        self.tn.write(self._password.encode('ascii') + b'\n')
        time.sleep(0.5)

        # 读取登录后的输出，检查是否登录成功
        output = self.tn.read_very_eager().decode('ascii', errors='ignore')
        if 'Error' in output or 'failed' in output.lower():
            return {"success": False, "error": "登录失败: %s" % output.strip()}

        return {"success": True, "message": "Telnet (原生) 连接成功"}

    def _connect_socket(self):
        """
        使用原始 socket 连接 eNSP 设备（参考 mcpensp1 项目）
        eNSP 设备的端口映射是 TCP socket 透传，不需要 Telnet 协议协商
        """
        import socket as sock

        port = self._port if self._port else 2000

        logger.debug("Socket 直连: %s:%s", self._ip, port)

        try:
            self._socket = sock.socket(sock.AF_INET, sock.SOCK_STREAM)
            self._socket.settimeout(5)
            self._socket.connect((self._ip, port))

            # 发送回车唤醒控制台
            self._socket.send(b'\r\n')
            time.sleep(0.5)

            # 读取欢迎信息
            welcome = self._socket.recv(4096).decode('gbk', errors='ignore')
            logger.debug("Socket 连接成功，欢迎信息: %s", welcome[:100])

            # 禁用分页（关键！否则 display current-configuration 会被截断）
            self._socket.send(b'screen-length 0 temporary\r\n')
            time.sleep(1)
            self._socket.recv(4096)  # 读取并丢弃分页命令的输出

            return {"success": True, "message": "Socket 直连成功"}
        except Exception as e:
            logger.error("Socket 连接失败: %s", str(e))
            return {"success": False, "error": "Socket 连接失败: %s" % str(e)}

    def _execute_socket(self, command, wait_response=True, timeout=10):
        """
        使用 socket 执行命令（智能等待版本）

        参数:
            command: 要执行的命令
            wait_response: 是否等待响应
            timeout: 最大等待时间（秒）
        """
        import socket as sock

        try:
            # 发送命令
            self._socket.send(f'{command}\r\n'.encode())

            if not wait_response:
                return {"success": True, "output": ""}

            # 基于数据就绪的轮询读取，而不是固定等待
            output = ""
            self._socket.settimeout(1)  # 每次 recv 等待 1 秒
            deadline = time.time() + timeout

            while time.time() < deadline:
                try:
                    chunk = self._socket.recv(65536).decode('gbk', errors='ignore')
                    if chunk:
                        output += chunk
                        # 检测到提示符表示输出结束
                        stripped = output.rstrip()
                        if stripped.endswith('>') or stripped.endswith(']'):
                            break
                    else:
                        time.sleep(0.2)
                except sock.timeout:
                    if output:  # 已有数据且超时，认为输出结束
                        break

            self._socket.settimeout(None)  # 恢复默认超时
            return {"success": True, "output": output}
        except Exception as e:
            return {"success": False, "error": "Socket 执行命令失败: %s" % str(e)}

    def _execute_socket_with_confirm(self, command, confirm_char='y', timeout=3):
        """
        使用 socket 执行需要确认的命令

        参数:
            command: 要执行的命令
            confirm_char: 确认字符（y 或 yes）
            timeout: 等待响应的超时时间（秒）
        """
        import socket as sock

        try:
            # 发送命令
            self._socket.send(f'{command}\r\n'.encode())
            time.sleep(timeout)

            # 读取确认提示
            output1 = self._socket.recv(8192).decode('gbk', errors='ignore')

            # 发送确认字符（只发送字符，不发送回车）
            self._socket.send(confirm_char.encode())
            time.sleep(0.5)

            # 发送回车
            self._socket.send(b'\r\n')
            time.sleep(timeout)

            # 读取确认后的输出
            output2 = self._socket.recv(8192).decode('gbk', errors='ignore')

            return {"success": True, "output": output1 + '\n' + output2}
        except Exception as e:
            return {"success": False, "error": "Socket 执行命令失败: %s" % str(e)}

    def save_config(self):
        """
        保存设备配置（从 txt 文件读取命令并发送，不读取中间响应）

        流程：
        1. 读取 save_commands.txt 文件内容
        2. 逐条发送命令到设备，不读取中间响应
        3. 最后等待设备处理完成并读取最终输出

        返回:
            dict: {'success': bool, 'output': str, 'error': str}
        """
        if not self._is_connected:
            return {"success": False, "error": "设备未连接", "output": ""}

        try:
            # 读取 save_commands.txt 文件
            import os
            script_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            commands_file = os.path.join(script_dir, 'save_commands.txt')

            if not os.path.exists(commands_file):
                return {"success": False, "error": "命令文件不存在: %s" % commands_file, "output": ""}

            with open(commands_file, 'r', encoding='utf-8') as f:
                commands = [line.strip() for line in f.readlines() if line.strip()]

            if not commands:
                return {"success": False, "error": "命令文件为空", "output": ""}

            logger.info("从文件读取保存命令: %s, 命令: %s", commands_file, commands)

            # 根据协议选择不同的保存方式
            if self._protocol == "socket":
                # socket 协议：逐条发送命令，不读取中间响应
                for cmd in commands:
                    # 发送命令
                    self._socket.send((cmd + '\r\n').encode('gbk'))
                    time.sleep(2)  # 等待设备处理

                # 最后等待设备处理完成
                time.sleep(3)

                # 读取最终输出
                output = ""
                try:
                    output = self._socket.recv(8192).decode('gbk', errors='ignore')
                except:
                    pass
            elif self._protocol in ("ssh_netmiko", "telnet"):
                # netmiko 协议：逐条发送命令
                for cmd in commands:
                    self._net_connect.send_command_timing(cmd, read_timeout=5)
                    time.sleep(1)
                output = "配置已保存"
            elif self._protocol == "ssh_paramiko":
                # paramiko 协议：逐条发送命令
                for cmd in commands:
                    self._shell.send(cmd + '\n')
                    time.sleep(1)
                output = "配置已保存"
            elif self._protocol == "telnet_raw":
                # 原生 telnet 协议：逐条发送命令
                for cmd in commands:
                    self.tn.write(cmd.encode('ascii') + b'\n')
                    time.sleep(1)
                output = "配置已保存"
            else:
                return {"success": False, "error": "不支持的协议: %s" % self._protocol, "output": ""}

            return {
                "success": True,
                "output": output,
                "message": "配置已保存"
            }
        except Exception as e:
            logger.error("保存配置异常: %s(%s), %s", self._name, self._ip, e)
            return {"success": False, "error": str(e), "output": ""}

    def _disconnect_socket(self):
        """断开 socket 连接"""
        if hasattr(self, '_socket') and self._socket:
            try:
                # 不发送 quit 命令，直接关闭 socket
                # eNSP 设备会在 socket 关闭时自动断开
                self._socket.close()
            except:
                pass
            self._socket = None

    # ------------------------------------------------------------------ #
    #                          辅助方法
    # ------------------------------------------------------------------ #
    def _recv_paramiko_output(self, buffer_size=65535):
        """从 paramiko shell 通道接收输出"""
        output = ""
        try:
            while self._shell.recv_ready():
                chunk = self._shell.recv(buffer_size).decode("utf-8", errors="ignore")
                output += chunk
                time.sleep(0.1)
        except Exception as exc:
            logger.warning("paramiko 接收输出异常: %s", exc)
        return output

    def _clean_config_output(self, output):
        """清理配置输出中的提示符、命令回显、分页符等无关内容"""
        lines = output.split("\n")
        cleaned = []
        skip_patterns = [
            r"^\s*$",                       # 空行
            r"^<.*>$",                      # 提示符 <huawei>
            r"^\[.*\]$",                    # 方括号提示 [huawei]
            r"^display\s+current",          # 命令回显
            r"^----\s*More\s*----",         # 分页提示
            r"^screen-length",              # 分页命令回显
        ]
        for line in lines:
            stripped = line.strip()
            if not any(re.match(p, stripped) for p in skip_patterns):
                cleaned.append(line)
        return "\n".join(cleaned).strip()

    # ------------------------------------------------------------------ #
    #                    上下文管理器 & repr
    # ------------------------------------------------------------------ #
    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()
        return False

    def __repr__(self):
        return (
            "DeviceManager(name='%s', ip='%s', protocol='%s', connected=%s)"
            % (self._name, self._ip, self._protocol, self._is_connected)
        )


class BatchDeviceManager:
    """
    批量设备管理器
    支持同时连接和操作多台设备（使用线程池并发执行）

    用法示例：
        batch = BatchDeviceManager(max_workers=5)
        batch.add_devices_from_config(config.DEVICES)
        with batch:
            results = batch.get_config_all()
    """

    def __init__(self, max_workers=5):
        self._max_workers = max_workers
        self._devices: Dict[str, DeviceManager] = {}
        logger.info("BatchDeviceManager 初始化, 最大并发=%d", max_workers)

    def add_device(self, device):
        """添加单台设备"""
        self._devices[device._ip] = device

    def add_devices_from_config(self, devices_config, default_username=None,
                                 default_password=None, default_protocol="ssh_netmiko",
                                 default_device_type="huawei"):
        """
        从配置字典批量添加设备

        参数：
            devices_config : 配置字典，格式：
                {
                    "sw3": {"ip": "192.168.3.3", "model": "S5700", "description": "..."},
                    ...
                }
        """
        for name, info in devices_config.items():
            dm = DeviceManager(
                ip=info["ip"], name=name, username=default_username,
                password=default_password,
                device_type=info.get("device_type", default_device_type),
                protocol=info.get("protocol", default_protocol),
                model=info.get("model", ""), description=info.get("description", ""),
            )
            self.add_device(dm)
        logger.info("批量添加 %d 台设备", len(devices_config))

    def connect_all(self):
        """并发连接所有设备"""
        logger.info("批量连接 %d 台设备", len(self._devices))
        results = {}
        with ThreadPoolExecutor(max_workers=self._max_workers) as pool:
            future_map = {pool.submit(d.connect): ip for ip, d in self._devices.items()}
            for future in as_completed(future_map):
                ip = future_map[future]
                try:
                    results[ip] = future.result()
                except Exception as exc:
                    logger.exception("批量连接异常: %s", ip)
                    results[ip] = {"success": False, "error": str(exc), "device_ip": ip}
        ok = sum(1 for r in results.values() if r.get("success"))
        logger.info("批量连接完成: %d/%d 成功", ok, len(results))
        return results

    def disconnect_all(self):
        """断开所有设备"""
        logger.info("断开所有设备: %d 台", len(self._devices))
        for dm in self._devices.values():
            try:
                dm.disconnect()
            except Exception as exc:
                logger.warning("断开异常: %s, %s", dm._ip, exc)

    def execute_on_all(self, command):
        """在所有已连接设备上执行同一命令"""
        logger.info("批量执行命令: %s", command)
        results = {}
        connected = {ip: d for ip, d in self._devices.items() if d.is_connected}
        with ThreadPoolExecutor(max_workers=self._max_workers) as pool:
            future_map = {pool.submit(d.execute_commands, command): ip for ip, d in connected.items()}
            for future in as_completed(future_map):
                ip = future_map[future]
                try:
                    results[ip] = future.result()
                except Exception as exc:
                    logger.exception("批量执行异常: %s", ip)
                    results[ip] = {"success": False, "error": str(exc), "output": ""}
        ok = sum(1 for r in results.values() if r.get("success"))
        logger.info("批量执行完成: %d/%d 成功", ok, len(results))
        return results

    def get_config_all(self):
        """获取所有已连接设备的运行配置"""
        logger.info("批量获取设备配置")
        results = {}
        connected = {ip: d for ip, d in self._devices.items() if d.is_connected}
        with ThreadPoolExecutor(max_workers=self._max_workers) as pool:
            future_map = {pool.submit(d.get_config): ip for ip, d in connected.items()}
            for future in as_completed(future_map):
                ip = future_map[future]
                try:
                    results[ip] = future.result()
                except Exception as exc:
                    logger.exception("获取配置异常: %s", ip)
                    results[ip] = {"success": False, "error": str(exc), "config": ""}
        return results

    def __enter__(self):
        self.connect_all()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect_all()
        return False


# ==================== 便捷函数 ====================
def quick_connect(ip, username=None, password=None, protocol="ssh_netmiko", device_type="huawei"):
    """快速连接设备，返回已连接的 DeviceManager 实例"""
    dm = DeviceManager(ip=ip, username=username, password=password,
                       protocol=protocol, device_type=device_type)
    result = dm.connect()
    if not result["success"]:
        logger.error("快速连接失败: %s, %s", ip, result.get("error"))
    return dm


def batch_backup_configs(devices_config, backup_dir, username=None, password=None):
    """
    批量备份设备配置到本地文件

    参数：
        devices_config : 设备配置字典
        backup_dir     : 备份保存目录
        username       : 登录用户名
        password       : 登录密码

    返回：
        {'设备名': True/False, ...}
    """
    os.makedirs(backup_dir, exist_ok=True)
    results = {}

    batch = BatchDeviceManager()
    batch.add_devices_from_config(devices_config, username, password)

    with batch:
        config_results = batch.get_config_all()

        for ip, res in config_results.items():
            dev_name = ip
            for name, info in devices_config.items():
                if info.get("ip") == ip:
                    dev_name = name
                    break

            if res.get("success"):
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                filepath = os.path.join(backup_dir, "%s_%s_%s.txt" % (dev_name, ip, ts))
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(res.get("config", ""))
                results[dev_name] = True
                logger.info("备份成功: %s -> %s", dev_name, filepath)
            else:
                results[dev_name] = False
                logger.error("备份失败: %s, %s", dev_name, res.get("error"))

    return results


# ==================== 主程序入口（测试用） ====================
if __name__ == "__main__":
    print("=" * 60)
    print("  网络设备连接服务模块 - 功能测试")
    print("=" * 60)

    # 测试 1: 单设备 netmiko 连接
    print("\n[测试1] 单设备 SSH (netmiko) 连接")
    print("-" * 40)
    dm = DeviceManager(ip="192.168.3.3", name="sw3",
                       protocol="ssh_netmiko", device_type="huawei")
    with dm:
        if dm.is_connected:
            ver = dm.get_version()
            if ver.get("success"):
                print("版本信息:\n%s" % ver.get("output", "")[:500])

            intf = dm.get_interfaces()
            if intf.get("success"):
                print("\n接口信息:\n%s" % intf.get("output", "")[:500])

            cfg = dm.get_config()
            if cfg.get("success"):
                print("\n运行配置（前500字符）:\n%s" % cfg.get("config", "")[:500])
        else:
            print("连接失败，请检查设备配置")

    # 测试 2: 批量连接
    print("\n\n[测试2] 批量设备连接与配置获取")
    print("-" * 40)
    try:
        import config as app_config
        batch = BatchDeviceManager(max_workers=3)
        batch.add_devices_from_config(app_config.DEVICES)
        with batch:
            cfg_all = batch.get_config_all()
            for ip, res in cfg_all.items():
                status = "成功" if res.get("success") else "失败"
                print("  %s: %s" % (ip, status))
    except ImportError:
        print("  跳过批量测试（未找到 config 模块）")

    print("\n" + "=" * 60)
    print("  测试完成")
    print("=" * 60)
