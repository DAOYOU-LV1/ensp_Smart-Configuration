# 网络设备智能管理系统

基于Flask和Netmiko的网络设备智能管理系统，集成DeepSeek AI大模型，提供智能化的网络设备配置管理和故障诊断服务。

## 功能特性

### 核心功能
- **设备管理**：添加、编辑、删除网络设备信息
- **配置备份**：自动/手动备份设备配置文件
- **配置推送**：批量推送配置到多个设备
- **连通性测试**：测试设备SSH/TELNET连通性
- **故障诊断**：基于AI的智能故障分析和建议

### AI智能功能
- **自然语言查询**：用自然语言描述需求，AI生成配置命令
- **故障分析**：AI分析设备日志和告警信息
- **配置优化**：AI建议配置优化方案
- **知识问答**：网络技术知识智能问答

## 技术栈

### 后端
- **Python 3.8+**
- **Flask 3.0** - Web框架
- **SQLAlchemy** - ORM数据库
- **Netmiko** - 网络设备连接管理
- **Paramiko** - SSH协议实现

### AI大模型
- **DeepSeek API** - 智能对话和分析

### 数据库
- **SQLite** (开发环境)
- **MySQL/PostgreSQL** (生产环境)

## 项目结构

```
网络设备智能管理系统/
├── net_device_manager/
│   ├── __init__.py          # 应用工厂
│   ├── app.py               # Flask应用
│   ├── config.py            # 配置文件
│   ├── models/              # 数据模型
│   │   ├── device.py        # 设备模型
│   │   └── backup.py        # 备份模型
│   ├── services/            # 业务逻辑
│   │   ├── device_service.py
│   │   ├── backup_service.py
│   │   └── ai_service.py
│   ├── routes/              # API路由
│   │   ├── device_routes.py
│   │   └── ai_routes.py
│   └── utils/               # 工具函数
│       ├── netmiko_helper.py
│       └── validators.py
├── backups/                 # 配置备份目录
├── logs/                    # 日志目录
├── requirements.txt         # Python依赖
├── config.py                # 全局配置
├── run.py                   # 启动脚本
└── README.md                # 项目说明
```

## 快速开始

### 1. 环境准备

```bash
# 克隆项目
git clone <repository-url>
cd 网络设备智能管理系统

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或
venv\Scripts\activate  # Windows

# 安装依赖（使用清华镜像源）
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### 2. 配置环境变量

创建 `.env` 文件：

```env
# Flask配置
FLASK_ENV=development
FLASK_HOST=0.0.0.0
FLASK_PORT=5000
SECRET_KEY=your-secret-key-here

# DeepSeek API配置
DEEPSEEK_API_KEY=your-deepseek-api-key

# 数据库配置（可选，默认使用SQLite）
# DATABASE_URL=mysql://user:password@localhost/dbname
```

### 3. 启动应用

```bash
# 开发环境启动
python run.py

# 或使用Flask命令
flask run --host=0.0.0.0 --port=5000
```

### 4. 访问应用

- Web界面：http://localhost:5000
- API文档：http://localhost:5000/api/docs

## API接口

### 设备管理

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /api/devices | 获取设备列表 |
| POST | /api/devices | 添加设备 |
| GET | /api/devices/{id} | 获取设备详情 |
| PUT | /api/devices/{id} | 更新设备 |
| DELETE | /api/devices/{id} | 删除设备 |
| POST | /api/devices/{id}/test | 测试连通性 |

### 配置管理

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /api/devices/{id}/backup | 备份配置 |
| POST | /api/devices/{id}/push | 推送配置 |
| GET | /api/backups | 获取备份列表 |
| GET | /api/backups/{id} | 下载备份文件 |

### AI服务

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /api/ai/chat | AI对话 |
| POST | /api/ai/analyze | 故障分析 |
| POST | /api/ai/generate | 生成配置 |

## 支持的设备类型

- Cisco IOS/IOS-XE
- Huawei VRP
- H3C Comware
- Juniper JunOS
- Arista EOS
- Linux/Unix服务器

## 开发指南

### 添加新设备类型

1. 在 `netmiko_helper.py` 中添加设备类型映射
2. 在 `device.py` 模型中添加设备类型枚举
3. 实现特定设备的命令集

### 扩展AI功能

1. 在 `ai_service.py` 中添加新的AI服务方法
2. 设计合适的prompt模板
3. 在路由中添加对应API接口

## 部署说明

### 生产环境部署

```bash
# 设置环境变量
export FLASK_ENV=production
export SECRET_KEY=<strong-random-key>
export DEEPSEEK_API_KEY=<your-api-key>

# 使用Gunicorn部署
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:5000 run:app
```

### Docker部署

```bash
# 构建镜像
docker build -t network-manager .

# 运行容器
docker run -d -p 5000:5000 --env-file .env network-manager
```

## 常见问题

### Q: 如何获取DeepSeek API Key？
A: 访问 [DeepSeek官网](https://platform.deepseek.com/) 注册账号并获取API Key。

### Q: 设备连接超时怎么办？
A: 检查网络连通性，确认设备SSH服务已启用，调整 `config.py` 中的超时参数。

### Q: 如何备份所有设备？
A: 使用批量备份API或设置定时任务自动备份。

## 许可证

MIT License

## 联系方式

- 项目维护者：[Your Name]
- 邮箱：[your.email@example.com]
- 项目地址：[GitHub Repository URL]

## 更新日志

### v1.0.0 (2026-06-22)
- 初始版本发布
- 设备管理CRUD功能
- 配置备份和推送
- DeepSeek AI集成
- 故障诊断功能