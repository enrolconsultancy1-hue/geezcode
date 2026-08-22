param([switch]$NoBlock)
$proc = Start-Process python -ArgumentList '-m', 'uvicorn', 'server.main:app', '--host', '127.0.0.1', '--port', '8000' -PassThru
if (-not $NoBlock) {
    Write-Host "Server started PID $($proc.Id)"
    Start-Sleep -Seconds 3
}