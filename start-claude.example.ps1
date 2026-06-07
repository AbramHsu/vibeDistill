# ── Session log (auto-saves to project dir) ──
$timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$projectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$logFile = "$projectDir\claude-session-$timestamp.log"
$env:CLAUDE_CODE_LOG_FILE = $logFile
# 创建空日志文件（Claude Code 可能不会自动创建）
New-Item -ItemType File -Path $logFile -Force | Out-Null

# ── Ollama local model (gemma4:26b) ──
# 1. 将流量劫持到你本地的 Ollama 服务端口
#$env:ANTHROPIC_BASE_URL="http://127.0.0.1:11434"
# 2. 鉴权 Token（Claude Code 强制要求必须有这个参数，填 "ollama" 或任意字符做占位符即可）
#$env:ANTHROPIC_AUTH_TOKEN="ollama"
# 3. 将主模型和子任务模型全部指定为你本地拉取的模型名字
#$env:ANTHROPIC_MODEL="gemma4:26b"
#$env:ANTHROPIC_DEFAULT_HAIKU_MODEL="gemma4:26b"
#$env:CLAUDE_CODE_SUBAGENT_MODEL="gemma4:26b"
# 4. 启动开发终端
#claude

# ── DeepSeek online API ──
$env:ANTHROPIC_BASE_URL="https://api.deepseek.com/anthropic"
$env:ANTHROPIC_AUTH_TOKEN="sk-your-anthropic-api-key"
$env:ANTHROPIC_MODEL="deepseek-v4-flash"
$env:ANTHROPIC_DEFAULT_HAIKU_MODEL="deepseek-v4-flash"
$env:CLAUDE_CODE_SUBAGENT_MODEL="deepseek-v4-flash"

# ── DeepSeek API for analyser module (Whisper→观点提取→文案生成) ──
$env:DEEPSEEK_API_KEY="sk-your-deepseek-api-key"
$env:DEEPSEEK_MODEL="deepseek-chat"

# ── 激活项目虚拟环境 ──
$venvPath = "$projectDir\.venv"
if (Test-Path "$venvPath\Scripts\python.exe") {
    & "$venvPath\Scripts\Activate.ps1"
    Write-Host "Activated venv: $venvPath"
}

claude
