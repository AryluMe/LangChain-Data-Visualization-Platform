@echo off
echo 启动 AI 数据处理与可视化平台...
echo.

REM 设置PYTHONPATH
set PYTHONPATH=%cd%

echo 启动 Streamlit 应用...
echo 访问地址: http://127.0.0.1:8080
echo.

streamlit run app/main.py --server.address 127.0.0.1 --server.port 8080
