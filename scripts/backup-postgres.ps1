$ErrorActionPreference = "Stop"

$backupDirectory = Join-Path $PSScriptRoot "..\backups"
New-Item -ItemType Directory -Path $backupDirectory -Force | Out-Null

$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backupFile = Join-Path $backupDirectory "agentforge-$timestamp.sql"

docker compose exec -T postgres pg_dump `
    --username agentforge `
    --dbname agentforge `
    --format=plain `
    --no-owner `
    --no-privileges |
    Set-Content -Path $backupFile -Encoding utf8

Write-Host "PostgreSQL backup written to $backupFile"
