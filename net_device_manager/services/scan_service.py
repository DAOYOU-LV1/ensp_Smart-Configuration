# -*- coding: utf-8 -*-
"""
网络设备扫描服务模块
通过 TCP 端口扫描发现 eNSP 中的网络设备

核心逻辑参考 mcpensp1 项目
"""

import socket
import time
import threading
from typing import Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed


class NetworkScanner:
    """网络设备扫描器"""

    def __init__(self, host: str = '127.0.0.1', timeout: float = 0.5):
        """
        初始化扫描器

        参数:
            host (str): 扫描目标主机，默认本机
            timeout (float): 单次探测超时（秒）
        """
        self.host = host
        self.timeout = timeout
        self._scan_results = []
        self._is_scanning = False
        self._scan_progress = 0
        self._scan_total = 0
        self._lock = threading.Lock()

    def scan_ports(self, start: int = 2000, end: int = 2050) -> List[Dict]:
        """
        扫描指定端口范围，发现开放的端口

        参数:
            start (int): 起始端口
            end (int): 结束端口

        返回:
            list: 发现的开放端口列表 [{'port': int, 'path': str}, ...]
        """
        found = []
        for port in range(start, end + 1):
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(self.timeout)
                if s.connect_ex((self.host, port)) == 0:
                    found.append({
                        'port': port,
                        'path': f'{self.host}:{port}',
                        'status': 'open'
                    })
                s.close()
            except Exception:
                pass
        return found

    def scan_ports_threaded(self, start: int = 2000, end: int = 2050,
                           max_workers: int = 20) -> List[Dict]:
        """
        多线程扫描端口，提高扫描速度

        参数:
            start (int): 起始端口
            end (int): 结束端口
            max_workers (int): 最大并发线程数

        返回:
            list: 发现的开放端口列表
        """
        found = []
        ports = list(range(start, end + 1))

        with self._lock:
            self._scan_total = len(ports)
            self._scan_progress = 0
            self._is_scanning = True

        def check_port(port):
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(self.timeout)
                result = s.connect_ex((self.host, port))
                s.close()
                if result == 0:
                    return {
                        'port': port,
                        'path': f'{self.host}:{port}',
                        'status': 'open'
                    }
            except Exception:
                pass
            return None

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(check_port, port): port for port in ports}
            for future in as_completed(futures):
                with self._lock:
                    self._scan_progress += 1
                result = future.result()
                if result:
                    found.append(result)

        with self._lock:
            self._is_scanning = False

        return found

    def identify_device(self, port: int) -> Dict:
        """
        通过 Telnet 连接识别设备类型

        参数:
            port (int): 设备端口

        返回:
            dict: 设备信息
        """
        device_info = {
            'port': port,
            'path': f'{self.host}:{port}',
            'model': 'Unknown',
            'description': '',
            'reachable': False
        }

        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(2)
            s.connect((self.host, port))

            # 发送回车唤醒设备控制台
            s.send(b'\r\n')
            time.sleep(0.5)

            # 读取欢迎信息
            data = s.recv(4096).decode('gbk', errors='ignore')

            # 尝试获取设备型号信息
            s.send(b'display version\r\n')
            time.sleep(1.5)
            version_info = s.recv(8192).decode('gbk', errors='ignore')

            # 识别设备型号
            if 'S5700' in version_info:
                device_info['model'] = 'S5700'
                device_info['description'] = '华为 S5700 交换机'
            elif 'S3700' in version_info:
                device_info['model'] = 'S3700'
                device_info['description'] = '华为 S3700 交换机'
            elif 'AR2220' in version_info or 'AR' in version_info:
                device_info['model'] = 'AR2220'
                device_info['description'] = '华为 AR2220 路由器'
            elif 'Huawei' in version_info or 'HUAWEI' in version_info:
                device_info['model'] = 'Huawei'
                device_info['description'] = '华为网络设备'
            elif 'Cisco' in version_info:
                device_info['model'] = 'Cisco'
                device_info['description'] = '思科网络设备'

            device_info['reachable'] = True
            device_info['version_info'] = version_info[:500]  # 只保留前500字符

            s.close()

        except Exception as e:
            device_info['error'] = str(e)

        return device_info

    def scan_and_identify(self, start: int = 2000, end: int = 2050,
                          max_workers: int = 10) -> List[Dict]:
        """
        扫描并识别所有设备

        参数:
            start (int): 起始端口
            end (int): 结束端口
            max_workers (int): 最大并发线程数

        返回:
            list: 设备信息列表
        """
        # 先扫描开放端口
        open_ports = self.scan_ports_threaded(start, end, max_workers)

        # 逐个识别设备类型
        devices = []
        for port_info in open_ports:
            device = self.identify_device(port_info['port'])
            devices.append(device)

        return devices

    def get_scan_status(self) -> Dict:
        """
        获取扫描状态

        返回:
            dict: 扫描状态信息
        """
        with self._lock:
            return {
                'is_scanning': self._is_scanning,
                'progress': self._scan_progress,
                'total': self._scan_total,
                'percentage': round(self._scan_progress / self._scan_total * 100, 1) if self._scan_total > 0 else 0
            }

    def set_results(self, results: List[Dict]):
        """设置扫描结果"""
        self._scan_results = results

    def get_results(self) -> List[Dict]:
        """获取扫描结果"""
        return self._scan_results


# 便捷函数
def quick_scan(host: str = '127.0.0.1', start: int = 2000, end: int = 2050) -> List[Dict]:
    """
    快速扫描函数

    参数:
        host (str): 目标主机
        start (int): 起始端口
        end (int): 结束端口

    返回:
        list: 发现的设备列表
    """
    scanner = NetworkScanner(host)
    return scanner.scan_and_identify(start, end)


if __name__ == '__main__':
    # 测试扫描功能
    print("开始扫描本地 eNSP 设备...")
    print("扫描范围: 127.0.0.1:2000-2050")
    print("-" * 50)

    devices = quick_scan()

    if devices:
        print(f"\n发现 {len(devices)} 台设备:")
        for i, device in enumerate(devices, 1):
            print(f"\n设备 {i}:")
            print(f"  端口: {device['port']}")
            print(f"  型号: {device['model']}")
            print(f"  描述: {device['description']}")
            print(f"  可达: {device['reachable']}")
    else:
        print("\n未发现任何设备，请确保 eNSP 模拟器已启动")
