# run_cinematic.ps1 — Mediahouz Cinematic Video Pipeline (PowerShell runner)
# ---------------------------------------------------------------------------
# Usage:
#   .\run_cinematic.ps1 -Prompt "A wolf crossing a frozen mountain at sunrise"
#   .\run_cinematic.ps1 -Prompt "..." -Style dramatic -Aspect 9:16 -Publish instagram,tiktok
#
# Requirements:
#   - Python 3.10+ in PATH
#   - pip packages installed (fal-client, groq, httpx, ffmpeg available)
#   - .env file at project root (or env vars already set)
# ---------------------------------------------------------------------------

param(
    [Parameter(Mandatory=$true)]
    [string]$Prompt,

    [string]$Style      = "cinematic",
    [string]$Aspect     = "9:16",
    [int]$Scenes        = 5,
    [string]$Music      = "",
    [switch]$Captions,
    [switch]$Standard,
    [string]$Ref        = "",
    [string[]]$Publish  = @(),
    [string]$Caption    = ""
)

# ── Load .env if present ────────────────────────────────────────────────────
$envFile = Join-Path $PSScriptRoot ".env"
if (Test-Path $envFile) {
    Get-Content $envFile | ForEach-Object {
        if ($_ -match '^\s*([^#][^=]+)=(.*)$') {
            $key   = $matches[1].Trim()
            $value = $matches[2].Trim().Trim('"').Trim("'")
            [System.Environment]::SetEnvironmentVariable($key, $value, "Process")
        }
    }
    Write-Host "[run_cinematic] .env loaded from $envFile" -ForegroundColor Cyan
}

# ── Build argument list ──────────────────────────────────────────────────────
$args_list = @(
    "run_cinematic.py",
    "--prompt",  $Prompt,
    "--style",   $Style,
    "--aspect",  $Aspect,
    "--scenes",  $Scenes
)

if ($Music)    { $args_list += @("--music",   $Music)   }
if ($Ref)      { $args_list += @("--ref",     $Ref)     }
if ($Caption)  { $args_list += @("--caption", $Caption) }
if ($Captions) { $args_list += "--captions" }
if ($Standard) { $args_list += "--standard" }

if ($Publish.Count -gt 0) {
    $args_list += "--publish"
    $args_list += $Publish
}

# ── Run ──────────────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Magenta
Write-Host " Mediahouz Cinematic Pipeline" -ForegroundColor Magenta
Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Magenta
Write-Host " Prompt : $Prompt" -ForegroundColor White
Write-Host " Style  : $Style" -ForegroundColor White
Write-Host " Aspect : $Aspect" -ForegroundColor White
Write-Host " Scenes : $Scenes" -ForegroundColor White
Write-Host " Model  : $(if ($Standard) { 'Kling 2.5 Standard' } else { 'Kling 2.5 Pro' })" -ForegroundColor White
if ($Publish.Count -gt 0) {
Write-Host " Publish: $($Publish -join ', ')" -ForegroundColor Green
}
Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Magenta
Write-Host ""

$startTime = Get-Date
python @args_list
$elapsed = (Get-Date) - $startTime

Write-Host ""
Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Magenta
Write-Host " Done in $([math]::Round($elapsed.TotalSeconds)) seconds" -ForegroundColor Green
Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Magenta
