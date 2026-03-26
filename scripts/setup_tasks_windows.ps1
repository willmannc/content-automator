# ============================================================
# Content Automator — Windows Aufgabenplanung einrichten
#
# Erstellt Scheduled Tasks fuer alle automatisierten Tasks.
# Muss als Administrator ausgefuehrt werden:
#   Rechtsklick -> "Als Administrator ausfuehren"
# ============================================================

#Requires -RunAsAdministrator

$ErrorActionPreference = "Stop"

# Pfade ermitteln
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectDir = Split-Path -Parent $ScriptDir
$Python = Join-Path $ProjectDir "venv\Scripts\python.exe"
$LogDir = Join-Path $ProjectDir "logs"
$Prefix = "ContentAutomator"

Write-Host ""
Write-Host "  ╔══════════════════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "  ║  Content Automator — Windows Tasks einrichten    ║" -ForegroundColor Cyan
Write-Host "  ╚══════════════════════════════════════════════════╝" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Projekt:  $ProjectDir"
Write-Host "  Python:   $Python"
Write-Host ""

# Pruefen ob Python-venv existiert
if (-not (Test-Path $Python)) {
    Write-Host "Python-venv nicht gefunden: $Python" -ForegroundColor Red
    Write-Host "Bitte zuerst einrichten: python -m venv venv && venv\Scripts\pip install -r requirements.txt"
    exit 1
}

# Log-Verzeichnis erstellen
if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir | Out-Null
}

# ── Hilfsfunktion ─────────────────────────────────────────────

function Remove-ExistingTask($TaskName) {
    $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($existing) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "     (alter Task entfernt)" -ForegroundColor DarkGray
    }
}

# ── 1. Dashboard (Autostart, dauerhaft) ──────────────────────

$TaskName = "$Prefix-Dashboard"
Write-Host "  [+] $TaskName" -ForegroundColor Green
Remove-ExistingTask $TaskName

$Action = New-ScheduledTaskAction `
    -Execute $Python `
    -Argument "dashboard.py" `
    -WorkingDirectory $ProjectDir

$Trigger = New-ScheduledTaskTrigger -AtStartup

$Settings = New-ScheduledTaskSettingsSet `
    -RestartCount 5 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit (New-TimeSpan -Days 365) `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Content Automator Dashboard (Port 8080)" `
    -RunLevel Highest | Out-Null

Write-Host "     -> Autostart, dauerhaft laufend"

# ── 2. Newsletter-Watcher (2x taeglich) ─────────────────────

$TaskName = "$Prefix-Newsletter"
Write-Host "  [+] $TaskName" -ForegroundColor Green
Remove-ExistingTask $TaskName

$Action = New-ScheduledTaskAction `
    -Execute $Python `
    -Argument "scripts\newsletter_watcher.py" `
    -WorkingDirectory $ProjectDir

$Trigger1 = New-ScheduledTaskTrigger -Daily -At "08:00"
$Trigger2 = New-ScheduledTaskTrigger -Daily -At "18:00"

$Settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger @($Trigger1, $Trigger2) `
    -Settings $Settings `
    -Description "Newsletter-Quellen scrapen (VEMA, DVB etc.)" | Out-Null

Write-Host "     -> 08:00 + 18:00 taeglich"

# ── 3. Trend-Pipeline (woechentlich Sonntag) ─────────────────

$TaskName = "$Prefix-TrendPipeline"
Write-Host "  [+] $TaskName" -ForegroundColor Green
Remove-ExistingTask $TaskName

$Action = New-ScheduledTaskAction `
    -Execute $Python `
    -Argument "-m social.trend_sm_pipeline" `
    -WorkingDirectory $ProjectDir

$Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At "06:00"

$Settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Trend-Research + Social Media Posts generieren" | Out-Null

Write-Host "     -> Sonntag 06:00"

# ── 4. Instagram Queue (alle 30 Min — damit geplante Posts puenktlich gepostet werden) ──

$TaskName = "$Prefix-Instagram"
Write-Host "  [+] $TaskName" -ForegroundColor Green
Remove-ExistingTask $TaskName

$Action = New-ScheduledTaskAction `
    -Execute $Python `
    -Argument "-m social.instagram_scheduler process" `
    -WorkingDirectory $ProjectDir

# Alle 30 Minuten von 6:00 bis 23:00
$Trigger = New-ScheduledTaskTrigger -Once -At "06:00" -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Hours 17)

$Settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Geplante Instagram-Posts veroeffentlichen" | Out-Null

Write-Host "     -> alle 30 Min (06:00-23:00)"

# ── 5. LinkedIn Queue (alle 30 Min) ─────────────────────────

$TaskName = "$Prefix-LinkedIn"
Write-Host "  [+] $TaskName" -ForegroundColor Green
Remove-ExistingTask $TaskName

$Action = New-ScheduledTaskAction `
    -Execute $Python `
    -Argument "-m social.linkedin_scheduler process" `
    -WorkingDirectory $ProjectDir

$Trigger = New-ScheduledTaskTrigger -Once -At "06:00" -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Hours 17)

$Settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Geplante LinkedIn-Posts veroeffentlichen" | Out-Null

Write-Host "     -> 09:00 taeglich"

# ── Zusammenfassung ──────────────────────────────────────────

Write-Host ""
Write-Host "  ╔══════════════════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "  ║  5 Scheduled Tasks erstellt                      ║" -ForegroundColor Cyan
Write-Host "  ╚══════════════════════════════════════════════════╝" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Task                    Zeitplan" -ForegroundColor White
Write-Host "  ────────────────────    ─────────────────────────"
Write-Host "  Dashboard               Autostart (dauerhaft)"
Write-Host "  Newsletter              08:00 + 18:00 taeglich"
Write-Host "  Trend-Pipeline          Sonntag 06:00"
Write-Host "  Instagram Queue         alle 30 Min (06:00-23:00)"
Write-Host "  LinkedIn Queue          alle 30 Min (06:00-23:00)"
Write-Host ""
Write-Host "  Steuerung:" -ForegroundColor Yellow
Write-Host "    Get-ScheduledTask -TaskName '$Prefix-*'"
Write-Host "    Start-ScheduledTask -TaskName '$Prefix-Dashboard'"
Write-Host "    Stop-ScheduledTask -TaskName '$Prefix-Dashboard'"
Write-Host ""
Write-Host "  Alle entfernen:" -ForegroundColor Yellow
Write-Host "    Get-ScheduledTask -TaskName '$Prefix-*' | Unregister-ScheduledTask"
Write-Host ""
Write-Host "  Dashboard: http://localhost:8080" -ForegroundColor Green
Write-Host ""
