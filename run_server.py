"""
一键启动脚本
用法: python run_server.py
"""
import sys, os
ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

import uvicorn
from server.config import HOST, PORT

if __name__ == "__main__":
    print(f"启动健身计划生成器 Web 服务...")
    print(f"本机访问: http://127.0.0.1:{PORT}")
    print(f"接口文档: http://127.0.0.1:{PORT}/docs")
    if HOST == "0.0.0.0":
        print("⚠️  已开放局域网访问 (0.0.0.0)，仅限家用 WiFi 使用")
    print()
    uvicorn.run("server.main:app", host=HOST, port=PORT, reload=True)
