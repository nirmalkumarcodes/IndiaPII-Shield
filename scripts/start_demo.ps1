# One-command launcher for IndiaPII Shield v1.1.0 Demo
$ErrorActionPreference = "Stop"

$env:LLM_PROVIDER = "mock"
$env:NER_CUE_GATING = "false"
$env:AUDIT_HMAC_KEY = "0123456789abcdef0123456789abcdef"
$env:VAULT_MASTER_KEY = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
$env:API_KEYS_JSON = '[{"key":"alpha-key","tenant_id":"alpha","permissions":["sanitize","desanitize","proxy","ingest","documents","query","audit"]},{"key":"beta-key","tenant_id":"beta","permissions":["sanitize","query"]}]'
$env:ALPHA_API_KEY = "alpha-key"
$env:BETA_API_KEY = "beta-key"

Write-Host "Starting IndiaPII Shield API on http://127.0.0.1:8000 ..."
$api = Start-Process -FilePath ".\.venv\Scripts\python.exe" -ArgumentList "-m", "uvicorn", "app.api.main:create_app", "--factory", "--host", "127.0.0.1", "--port", "8000" -PassThru -NoNewWindow

Start-Sleep -Seconds 3
Write-Host "Starting Streamlit Demo..."
try {
    .\.venv\Scripts\python.exe -m streamlit run app/demo/streamlit_app.py
} finally {
    if ($api -and !$api.HasExited) {
        Stop-Process -Id $api.Id -Force
    }
}
