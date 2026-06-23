#!/usr/bin/env python3
"""
网络设备智能管理系统 - 启动脚本
"""
import os
import sys
from app import create_app, db

def init_app():
    """初始化应用"""
    # 获取环境配置，默认为开发环境
    env = os.environ.get('FLASK_ENV', 'development')

    # 创建应用实例
    app = create_app(env)

    # 确保备份目录存在
    backup_dir = app.config.get('BACKUP_DIR', 'backups')
    if not os.path.exists(backup_dir):
        os.makedirs(backup_dir)
        print(f"创建备份目录: {backup_dir}")

    return app

def main():
    """主函数"""
    print("=" * 50)
    print("网络设备智能管理系统 v1.0")
    print("=" * 50)

    # 初始化应用
    app = init_app()

    # 获取运行配置
    host = os.environ.get('FLASK_HOST', '0.0.0.0')
    port = int(os.environ.get('FLASK_PORT', 5000))
    debug = app.config.get('DEBUG', False)

    print(f"\n启动信息:")
    print(f"  环境: {os.environ.get('FLASK_ENV', 'development')}")
    print(f"  地址: http://{host}:{port}")
    print(f"  调试模式: {'开启' if debug else '关闭'}")
    print(f"  数据库: {app.config['SQLALCHEMY_DATABASE_URI']}")
    print("\n" + "=" * 50)
    print("按 Ctrl+C 停止服务")
    print("=" * 50 + "\n")

    try:
        # 启动Flask应用
        app.run(
            host=host,
            port=port,
            debug=debug,
            use_reloader=debug
        )
    except KeyboardInterrupt:
        print("\n服务已停止")
        sys.exit(0)
    except Exception as e:
        print(f"\n启动失败: {e}")
        sys.exit(1)

if __name__ == '__main__':
    # 创建数据库表
    app = init_app()
    with app.app_context():
        db.create_all()
        print("数据库初始化完成")

    # 启动应用
    main()