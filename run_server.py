"""
健身计划生成器 — Web 服务器启动入口
双击运行或通过命令行: python run_server.py
"""
import sys
import os

# 确保项目根目录在 sys.path 中
ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

if __name__ == "__main__":
    import uvicorn
    from server.config import HOST, PORT
    print("=" * 50)
    print("  健身计划生成器 Web 服务器")
    print(f"  启动地址: http://{HOST}:{PORT}")
    print("=" * 50)
    uvicorn.run("server.main:app", host=HOST, port=PORT, reload=True)
