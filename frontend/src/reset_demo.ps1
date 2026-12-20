Write-Host "Stopping any running Flask process on port 5000..."
Get-NetTCPConnection -LocalPort 5000 -ErrorAction SilentlyContinue | ForEach-Object {
    Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue
}
Remove-Item -Path "violations.db" -ErrorAction SilentlyContinue
Remove-Item -Path "evidence\*.jpg" -ErrorAction SilentlyContinue
Write-Host "Demo data reset. Run 'python app.py' to start fresh."