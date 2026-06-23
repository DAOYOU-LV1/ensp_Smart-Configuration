# 网络设备自动配置备份系统 (NetDeviceManager)

一个基于 Flask 的网络设备配置管理 Web 应用，支持设备管理、配置备份、AI 命令生成、配置比较等功能。

## 功能特性

### 用户认证与权限管理
- 三级用户角色：管理员(admin)、操作员(operator)、观察者(viewer)
- 基于角色的权限控制（RBAC）
- Session 会话管理

### 设备管理
- 设备列表展示（名称、IP、型号）
- 设备连接测试
- 设备运行配置获取

### 命令中心
- 口语化配置描述 → AI 自动生成 CLI 命令（DeepSeek API）
- 命令编辑与执行
- 执行结果实时显示

### 备份管理
- 一键备份设备配置
- 备份文件列表查询
- 备份内容查看
- 备份文件删除
- 版本管理与去重

### 配置查看与比较
- 查看历史备份配置
- 两份配置差异对比
- 可视化差异展示

### AI 智能分析（DeepSeek API）
- 配置文件智能分析
- 配置优化建议
- 异常配置检测
- CLI 命令解释

## 技术栈

| 类别 | 技术 |
|------|------|
| 后端 | Python 3.8+ / Flask 2.x |
| 前端 | Bootstrap 5 / jQuery 3 / Font Awesome 6 |
| AI | DeepSeek API |
| 设备连接 | Telnet (telnetlib) |
| 存储 | 文件系统 |

## 目录结构

```
net_device_manager/
├── main.py                     # Flask 主程序入口
├── config.py                   # 全局配置文件
├── requirements.txt            # Python 依赖清单
├── README.md                   # 项目说明文档
│
├── services/                   # 业务逻辑层
│   ├── __init__.py
│   ├── llm_service.py          # DeepSeek AI 服务
│   ├── device_service.py       # 设备连接服务
│   └── backup_service.py       # 备份管理服务
│
├── templates/                  # Flask 模板
│   ├── login.html              # 登录页面
│   └── index.html              # 主页面（SPA）
│
├── static/                     # 静态资源
│   ├── css/
│   │   └── style.css           # 自定义样式
│   └── js/
│       └── app.js              # 前端交互逻辑
│
└── backups/                    # 备份存储目录（运行时自动创建）
    └── {device_name}/
        └── {timestamp}.txt
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置参数

编辑 `config.py` 文件，配置以下参数：

- `DEEPSEEK_API_KEY`: DeepSeek API 密钥
- `DEVICES`: eNSP 设备清单
- `DEVICE_USERNAME` / `DEVICE_PASSWORD`: 设备登录凭据

### 3. 启动应用

```bash
python main.py
```

### 4. 访问系统

打开浏览器访问: http://localhost:5000

## 演示账号

| 角色 | 用户名 | 密码 | 权限 |
|------|--------|------|------|
| 管理员 | admin | admin123 | 全部权限 |
| 操作员 | operator | operator123 | 查看/编辑/执行/备份 |
| 观察者 | viewer | viewer123 | 仅查看 |

## API 接口

| 方法 | 路径 | 功能 | 权限 |
|------|------|------|------|
| GET | `/api/devices` | 获取设备列表 | viewer+ |
| POST | `/api/devices/<name>/test` | 测试设备连接 | operator+ |
| POST | `/api/generate` | AI 生成命令 | operator+ |
| POST | `/api/execute` | 执行 CLI 命令 | operator+ |
| POST | `/api/config/get/<name>` | 获取设备配置 | viewer+ |
| POST | `/api/config/compare` | 配置差异比较 | viewer+ |
| GET | `/api/backups/<name>` | 获取备份列表 | viewer+ |
| POST | `/api/backups/<name>/create` | 创建备份 | operator+ |
| GET | `/api/backups/<name>/<file>` | 获取备份内容 | viewer+ |
| POST | `/api/backups/<name>/<file>/delete` | 删除备份 | operator+ |
| GET | `/api/backups/stats` | 备份统计信息 | viewer+ |
| POST | `/api/ai/analyze` | AI 分析配置 | viewer+ |
| POST | `/api/ai/suggestions` | AI 优化建议 | viewer+ |
| POST | `/api/ai/detect` | AI 异常检测 | viewer+ |

## 注意事项

1. 使用 AI 功能需要配置有效的 DeepSeek API 密钥
2. 设备连接功能需要 eNSP 模拟器环境正常运行
3. 备份文件存储在 `backups/` 目录下，按设备名称分类
4. 生产环境请修改默认密码和 SECRET_KEY

## 许可证

本项目为网络编程课程设计作品。

---

**版本**: v1.0
**更新日期**: 2026-06-22
