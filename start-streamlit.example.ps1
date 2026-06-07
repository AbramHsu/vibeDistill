# 启动 Streamlit 分析界面（带 DeepSeek API 环境变量）
# 用法: 复制为 start-streamlit.ps1 并填入你的 API Key
#       .\start-streamlit.ps1

$env:DEEPSEEK_API_KEY = "sk-your-deepseek-api-key"
$env:DEEPSEEK_MODEL = "deepseek-chat"
$env:DEEPSEEK_BASE_URL = "https://api.deepseek.com"

Write-Host "Starting Streamlit analysis UI..." -ForegroundColor Cyan
Write-Host "   DEEPSEEK_API_KEY configured" -ForegroundColor Green

.venv\Scripts\streamlit run app.py --server.port 8501
