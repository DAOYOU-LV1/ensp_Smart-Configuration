"""
DeepSeek AI 集成模块 - 智能配置分析和建议

功能：
1. 集成 DeepSeek API
2. 配置文件智能分析
3. 配置优化建议
4. 异常配置检测

作者：NetDeviceManager 开发团队
日期：2026-06-22
"""

import re
import json
import time
import requests
from typing import Dict, List, Optional, Tuple


class DeepSeekService:
    """DeepSeek AI 服务类 - 封装所有 AI 相关功能"""

    def __init__(self, api_url: str, api_key: str, model: str = "deepseek-chat"):
        """
        初始化 DeepSeek 服务

        参数:
            api_url (str): DeepSeek API 地址
            api_key (str): API 密钥
            model (str): 模型名称，默认 deepseek-chat
        """
        self.api_url = api_url
        self.api_key = api_key
        self.model = model
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    def _call_api(self, prompt: str, temperature: float = 0.3, max_tokens: int = 2000) -> Dict:
        """
        调用 DeepSeek API 的内部方法

        参数:
            prompt (str): 提示词
            temperature (float): 温度参数，控制随机性
            max_tokens (int): 最大 token 数

        返回:
            dict: {"success": bool, "content": str, "error": str | None}
        """
        try:
            payload = {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature,
                "max_tokens": max_tokens
            }

            response = requests.post(
                self.api_url,
                headers=self.headers,
                json=payload,
                timeout=60
            )
            response.raise_for_status()

            result = response.json()
            content = result["choices"][0]["message"]["content"]

            # 清理可能的 think 标签内容
            content = re.sub(r'<think>.*?</think>', '', content, flags=re.DOTALL)
            content = content.strip()

            return {"success": True, "content": content, "error": None}

        except requests.exceptions.Timeout:
            return {"success": False, "content": "", "error": "API 请求超时，请稍后重试"}
        except requests.exceptions.RequestException as e:
            return {"success": False, "content": "", "error": f"API 请求错误: {str(e)}"}
        except (KeyError, IndexError) as e:
            return {"success": False, "content": "", "error": f"API 响应格式错误: {str(e)}"}
        except Exception as e:
            return {"success": False, "content": "", "error": f"未知错误: {str(e)}"}

    def generate_commands(self, user_input: str, device_model: str) -> Dict:
        """
        将用户口语输入转换为华为设备 CLI 命令

        参数:
            user_input (str): 用户的口语化配置描述
            device_model (str): 设备型号（S5700/S3700/AR2220）

        返回:
            dict: {"success": bool, "commands": str, "error": str | None}
        """
        prompt = f"""你是华为网络设备CLI命令生成助手。请将用户的口语化描述转换为华为设备标准CLI命令。

规则：
1. 只输出CLI命令，每行一条，不要任何解释
2. 必须是华为设备标准语法
3. 自动包含 system-view 进入系统视图
4. 自动包含 return 和 save 保存操作
5. 如果描述不明确，输出 "ERROR: 需要补充信息"
6. 设备型号为 {device_model}

用户描述：{user_input}"""

        result = self._call_api(prompt, temperature=0.2)

        if result["success"]:
            commands = result["content"]
            if commands.startswith("ERROR:"):
                return {"success": False, "commands": "", "error": commands}
            return {"success": True, "commands": commands, "error": None}

        return {"success": False, "commands": "", "error": result["error"]}

    def analyze_config(self, config_text: str, device_model: str) -> Dict:
        """
        智能分析设备配置文件

        参数:
            config_text (str): 设备配置文本
            device_model (str): 设备型号

        返回:
            dict: {
                "success": bool,
                "analysis": {
                    "summary": str,           # 配置概要
                    "vlan_config": str,        # VLAN 配置分析
                    "interface_config": str,   # 接口配置分析
                    "security_config": str,    # 安全配置分析
                    "routing_config": str,     # 路由配置分析
                },
                "error": str | None
            }
        """
        prompt = f"""你是华为网络设备配置分析专家。请分析以下 {device_model} 设备的配置文件。

要求：
1. 提供配置概要（设备类型、主要功能）
2. 分析 VLAN 配置（VLAN 列表、VLAN 接口）
3. 分析接口配置（接口类型、IP 地址、工作模式）
4. 分析安全配置（ACL、认证、加密）
5. 分析路由配置（静态路由、动态路由协议）
6. 使用中文输出

请按以下格式输出：
【配置概要】
设备类型和主要功能描述

【VLAN配置分析】
VLAN 配置详情

【接口配置分析】
接口配置详情

【安全配置分析】
安全配置详情

【路由配置分析】
路由配置详情

设备配置：
{config_text}"""

        result = self._call_api(prompt, temperature=0.3)

        if result["success"]:
            analysis = self._parse_analysis(result["content"])
            return {"success": True, "analysis": analysis, "error": None}

        return {"success": False, "analysis": {}, "error": result["error"]}

    def _parse_analysis(self, content: str) -> Dict:
        """
        解析配置分析结果

        参数:
            content (str): AI 返回的分析内容

        返回:
            dict: 解析后的结构化分析结果
        """
        analysis = {
            "summary": "",
            "vlan_config": "",
            "interface_config": "",
            "security_config": "",
            "routing_config": "",
            "raw_content": content
        }

        # 使用正则表达式提取各个部分
        sections = {
            "summary": r'【配置概要】\s*(.*?)(?=【|$)',
            "vlan_config": r'【VLAN配置分析】\s*(.*?)(?=【|$)',
            "interface_config": r'【接口配置分析】\s*(.*?)(?=【|$)',
            "security_config": r'【安全配置分析】\s*(.*?)(?=【|$)',
            "routing_config": r'【路由配置分析】\s*(.*?)(?=【|$)'
        }

        for key, pattern in sections.items():
            match = re.search(pattern, content, re.DOTALL)
            if match:
                analysis[key] = match.group(1).strip()

        return analysis

    def get_optimization_suggestions(self, config_text: str, device_model: str) -> Dict:
        """
        获取配置优化建议

        参数:
            config_text (str): 设备配置文本
            device_model (str): 设备型号

        返回:
            dict: {
                "success": bool,
                "suggestions": list,  # 建议列表
                "error": str | None
            }
        """
        prompt = f"""你是华为网络设备配置优化专家。请分析以下 {device_model} 设备的配置，并提供优化建议。

要求：
1. 识别配置中的潜在问题
2. 提供性能优化建议
3. 提供安全加固建议
4. 提供管理便捷性改进建议
5. 每条建议要具体可操作
6. 使用中文输出

请按以下格式输出（每条建议一行）：
【性能优化】
- 建议1
- 建议2

【安全加固】
- 建议1
- 建议2

【管理优化】
- 建议1
- 建议2

设备配置：
{config_text}"""

        result = self._call_api(prompt, temperature=0.4)

        if result["success"]:
            suggestions = self._parse_suggestions(result["content"])
            return {"success": True, "suggestions": suggestions, "error": None}

        return {"success": False, "suggestions": [], "error": result["error"]}

    def _parse_suggestions(self, content: str) -> List[Dict]:
        """
        解析优化建议

        参数:
            content (str): AI 返回的建议内容

        返回:
            list: 建议列表，每个元素包含 category 和 suggestion
        """
        suggestions = []

        # 解析各个类别的建议
        categories = {
            "性能优化": r'【性能优化】\s*(.*?)(?=【|$)',
            "安全加固": r'【安全加固】\s*(.*?)(?=【|$)',
            "管理优化": r'【管理优化】\s*(.*?)(?=【|$)'
        }

        for category, pattern in categories.items():
            match = re.search(pattern, content, re.DOTALL)
            if match:
                section_content = match.group(1).strip()
                # 提取每条建议（以 - 开头的行）
                for line in section_content.split('\n'):
                    line = line.strip()
                    if line.startswith('-') or line.startswith('•'):
                        suggestion = line.lstrip('-•').strip()
                        if suggestion:
                            suggestions.append({
                                "category": category,
                                "suggestion": suggestion
                            })

        return suggestions

    def detect_anomalies(self, config_text: str, device_model: str) -> Dict:
        """
        检测配置中的异常和潜在问题

        参数:
            config_text (str): 设备配置文本
            device_model (str): 设备型号

        返回:
            dict: {
                "success": bool,
                "anomalies": {
                    "critical": list,    # 严重问题
                    "warning": list,     # 警告
                    "info": list         # 信息提示
                },
                "risk_level": str,       # 整体风险等级：高/中/低
                "error": str | None
            }
        """
        prompt = f"""你是华为网络设备配置安全审计专家。请检测以下 {device_model} 设备配置中的异常和潜在问题。

检测要求：
1. 检查安全漏洞（弱密码、未授权访问等）
2. 检查配置错误（接口配置冲突、VLAN 配置错误等）
3. 检查性能问题（广播风暴风险、环路风险等）
4. 检查管理风险（缺少备份策略、缺少日志配置等）

请按以下格式输出：
【风险等级】高/中/低

【严重问题】
- 问题1
- 问题2

【警告】
- 警告1
- 警告2

【信息提示】
- 提示1
- 提示2

设备配置：
{config_text}"""

        result = self._call_api(prompt, temperature=0.2)

        if result["success"]:
            anomalies = self._parse_anomalies(result["content"])
            return {"success": True, **anomalies, "error": None}

        return {
            "success": False,
            "anomalies": {"critical": [], "warning": [], "info": []},
            "risk_level": "未知",
            "error": result["error"]
        }

    def _parse_anomalies(self, content: str) -> Dict:
        """
        解析异常检测结果

        参数:
            content (str): AI 返回的检测内容

        返回:
            dict: 包含 anomalies 和 risk_level 的字典
        """
        anomalies = {
            "critical": [],
            "warning": [],
            "info": []
        }
        risk_level = "低"

        # 提取风险等级
        risk_match = re.search(r'【风险等级】\s*(高|中|低)', content)
        if risk_match:
            risk_level = risk_match.group(1)

        # 提取各类问题
        sections = {
            "critical": r'【严重问题】\s*(.*?)(?=【|$)',
            "warning": r'【警告】\s*(.*?)(?=【|$)',
            "info": r'【信息提示】\s*(.*?)(?=【|$)'
        }

        for key, pattern in sections.items():
            match = re.search(pattern, content, re.DOTALL)
            if match:
                section_content = match.group(1).strip()
                for line in section_content.split('\n'):
                    line = line.strip()
                    if line.startswith('-') or line.startswith('•'):
                        item = line.lstrip('-•').strip()
                        if item:
                            anomalies[key].append(item)

        return {"anomalies": anomalies, "risk_level": risk_level}

    def compare_configs(self, config_old: str, config_new: str, device_model: str) -> Dict:
        """
        对比两份配置文件的差异

        参数:
            config_old (str): 旧配置文本
            config_new (str): 新配置文本
            device_model (str): 设备型号

        返回:
            dict: {
                "success": bool,
                "comparison": {
                    "added": list,       # 新增配置
                    "removed": list,     # 删除配置
                    "modified": list,    # 修改配置
                    "summary": str       # 变更摘要
                },
                "error": str | None
            }
        """
        prompt = f"""你是华为网络设备配置管理专家。请对比以下 {device_model} 设备的两份配置文件，分析差异。

要求：
1. 识别新增的配置项
2. 识别删除的配置项
3. 识别修改的配置项
4. 提供变更摘要和影响分析

请按以下格式输出：
【变更摘要】
总体变更描述

【新增配置】
+ 新增配置1
+ 新增配置2

【删除配置】
- 删除配置1
- 删除配置2

【修改配置】
~ 修改配置1
~ 修改配置2

旧配置：
{config_old}

新配置：
{config_new}"""

        result = self._call_api(prompt, temperature=0.3)

        if result["success"]:
            comparison = self._parse_comparison(result["content"])
            return {"success": True, "comparison": comparison, "error": None}

        return {"success": False, "comparison": {}, "error": result["error"]}

    def _parse_comparison(self, content: str) -> Dict:
        """
        解析配置对比结果

        参数:
            content (str): AI 返回的对比内容

        返回:
            dict: 解析后的对比结果
        """
        comparison = {
            "added": [],
            "removed": [],
            "modified": [],
            "summary": "",
            "raw_content": content
        }

        # 提取变更摘要
        summary_match = re.search(r'【变更摘要】\s*(.*?)(?=【|$)', content, re.DOTALL)
        if summary_match:
            comparison["summary"] = summary_match.group(1).strip()

        # 提取各类变更
        sections = {
            "added": r'【新增配置】\s*(.*?)(?=【|$)',
            "removed": r'【删除配置】\s*(.*?)(?=【|$)',
            "modified": r'【修改配置】\s*(.*?)(?=【|$)'
        }

        for key, pattern in sections.items():
            match = re.search(pattern, content, re.DOTALL)
            if match:
                section_content = match.group(1).strip()
                for line in section_content.split('\n'):
                    line = line.strip()
                    if line.startswith('+') or line.startswith('-') or line.startswith('~'):
                        item = line.lstrip('+-~').strip()
                        if item:
                            comparison[key].append(item)

        return comparison

    def explain_command(self, command: str, device_model: str) -> Dict:
        """
        解释华为设备 CLI 命令的含义

        参数:
            command (str): CLI 命令
            device_model (str): 设备型号

        返回:
            dict: {
                "success": bool,
                "explanation": str,
                "error": str | None
            }
        """
        prompt = f"""你是华为网络设备 CLI 命令专家。请解释以下 {device_model} 设备的 CLI 命令。

要求：
1. 解释命令的功能和作用
2. 说明命令的参数含义
3. 提供使用场景说明
4. 如果有相关命令，一并说明
5. 使用中文输出，简洁明了

命令：{command}"""

        result = self._call_api(prompt, temperature=0.3)

        if result["success"]:
            return {"success": True, "explanation": result["content"], "error": None}

        return {"success": False, "explanation": "", "error": result["error"]}

    def generate_config_template(self, device_type: str, requirements: str) -> Dict:
        """
        根据需求生成配置模板

        参数:
            device_type (str): 设备类型（交换机/路由器）
            requirements (str): 配置需求描述

        返回:
            dict: {
                "success": bool,
                "template": str,
                "error": str | None
            }
        """
        prompt = f"""你是华为网络设备配置专家。请根据以下需求生成 {device_type} 的配置模板。

要求：
1. 生成完整的配置模板
2. 包含基础配置（主机名、管理IP等）
3. 根据需求包含相应功能配置
4. 添加必要的注释说明
5. 使用华为标准 CLI 语法

需求描述：{requirements}

请直接输出配置模板，每行一条命令。"""

        result = self._call_api(prompt, temperature=0.4)

        if result["success"]:
            return {"success": True, "template": result["content"], "error": None}

        return {"success": False, "template": "", "error": result["error"]}


# 创建全局服务实例的工厂函数
def create_deepseek_service(api_url: str, api_key: str, model: str = "deepseek-chat") -> DeepSeekService:
    """
    创建 DeepSeek 服务实例

    参数:
        api_url (str): API 地址
        api_key (str): API 密钥
        model (str): 模型名称

    返回:
        DeepSeekService: 服务实例
    """
    return DeepSeekService(api_url, api_key, model)


# 使用示例
if __name__ == "__main__":
    # 测试配置
    from config import DEEPSEEK_API_URL, DEEPSEEK_API_KEY, DEEPSEEK_MODEL

    # 创建服务实例
    service = create_deepseek_service(DEEPSEEK_API_URL, DEEPSEEK_API_KEY, DEEPSEEK_MODEL)

    # 测试命令生成
    test_input = "帮我创建vlan10和vlan20"
    result = service.generate_commands(test_input, "S5700")
    print("命令生成测试:")
    print(json.dumps(result, ensure_ascii=False, indent=2))

    # 测试配置分析
    test_config = """
#
vlan batch 10 20
#
interface Vlanif10
 ip address 192.168.10.1 255.255.255.0
#
interface GigabitEthernet0/0/1
 port link-type access
 port default vlan 10
#
"""
    result = service.analyze_config(test_config, "S5700")
    print("\n配置分析测试:")
    print(json.dumps(result, ensure_ascii=False, indent=2))
