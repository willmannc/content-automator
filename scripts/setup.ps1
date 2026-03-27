# ============================================================
# Content Automator — Komplette Installation (Windows)
#
# Dieses Script installiert alles:
#   1. Python venv + alle Pakete
#   2. Playwright (Browser fuer Slide-Rendering)
#   3. .env Datei aus Vorlage + Keys uebernehmen
#   4. Optional: Scheduled Tasks fuer automatische Ausfuehrung
#   5. Startet das Config-Dashboard
#
# Ausfuehren:
#   cd content-automator
#   .\scripts\setup.ps1
# ============================================================

$ErrorActionPreference = "Continue"

$ProjectDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $ProjectDir

Write-Host ""
Write-Host "  ======================================================" -ForegroundColor Cyan
Write-Host "       Content Automator — Installation" -ForegroundColor Cyan
Write-Host "  ======================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Verzeichnis: $ProjectDir"
Write-Host ""

# ── Schritt 1: Python pruefen ────────────────────────────────

Write-Host "[1/5] Python pruefen..." -ForegroundColor White

$Python = $null
foreach ($cmd in @("python", "python3", "py")) {
    try {
        $ver = & $cmd --version 2>&1
        if ($ver -match "(\d+)\.(\d+)") {
            $major = [int]$Matches[1]
            $minor = [int]$Matches[2]
            if ($major -ge 3 -and $minor -ge 11) {
                $Python = $cmd
                Write-Host "  [OK] $cmd $($Matches[0]) gefunden" -ForegroundColor Green
                break
            }
        }
    } catch {}
}

if (-not $Python) {
    Write-Host "  [X] Python 3.11+ nicht gefunden!" -ForegroundColor Red
    Write-Host ""
    Write-Host "  Bitte installiere Python von: https://www.python.org/downloads/"
    Write-Host "  WICHTIG: Bei der Installation 'Add to PATH' ankreuzen!"
    Write-Host ""
    exit 1
}

# ── Schritt 2: Python-Umgebung einrichten ─────────────────────

Write-Host "[2/5] Python-Umgebung einrichten..." -ForegroundColor White

if (-not (Test-Path "venv")) {
    Write-Host "  Erstelle virtuelle Umgebung..."
    & $Python -m venv venv
    Write-Host "  [OK] venv erstellt" -ForegroundColor Green
} else {
    Write-Host "  [OK] venv existiert bereits" -ForegroundColor Green
}

Write-Host "  Installiere Pakete (dauert 1-2 Minuten)..."
& venv\Scripts\pip install -q --upgrade pip 2>$null
& venv\Scripts\pip install -q -r requirements.txt 2>&1 | Select-Object -Last 1
Write-Host "  [OK] Pakete installiert" -ForegroundColor Green

# ── Schritt 3: Playwright ────────────────────────────────────

Write-Host "[3/5] Playwright (Browser fuer Slide-Rendering)..." -ForegroundColor White

Write-Host "  Installiere Chromium (ca. 200 MB)..."
& venv\Scripts\playwright install chromium 2>&1 | Select-Object -Last 2
Write-Host "  [OK] Playwright bereit" -ForegroundColor Green

# ── Schritt 4: Konfiguration ─────────────────────────────────

Write-Host "[4/5] Konfiguration..." -ForegroundColor White

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "  [OK] .env aus Vorlage erstellt" -ForegroundColor Green

    # ai-dev-environment Keys uebernehmen
    $AiDevEnv = Join-Path $env:USERPROFILE "git\ai-dev-environment\.env"
    if (-not (Test-Path $AiDevEnv)) {
        $AiDevEnv = Join-Path (Split-Path -Parent $ProjectDir) "ai-dev-environment\.env"
    }

    if (Test-Path $AiDevEnv) {
        Write-Host "  ai-dev-environment gefunden — uebernehme Keys..." -ForegroundColor Blue
        $aiEnv = Get-Content $AiDevEnv

        foreach ($line in $aiEnv) {
            if ($line -match "^ANTHROPIC_API_KEY=(.+)" -and $Matches[1] -ne "sk-ant-api03-dein-key") {
                (Get-Content ".env") -replace "^ANTHROPIC_API_KEY=.*", "ANTHROPIC_API_KEY=$($Matches[1])" | Set-Content ".env"
                Write-Host "    [OK] Claude API Key uebernommen" -ForegroundColor Green
            }
            if ($line -match "^GOOGLE_AI_API_KEY=(.+)" -and $Matches[1] -ne "AIza-dein-key") {
                (Get-Content ".env") -replace "^GOOGLE_GENAI_API_KEY=.*", "GOOGLE_GENAI_API_KEY=$($Matches[1])" | Set-Content ".env"
                Write-Host "    [OK] Gemini API Key uebernommen" -ForegroundColor Green
            }
        }
    } else {
        Write-Host "  [!] Kein ai-dev-environment gefunden — Keys manuell eintragen" -ForegroundColor Yellow
    }
} else {
    Write-Host "  [OK] .env existiert bereits" -ForegroundColor Green
}

# Log-Verzeichnis
if (-not (Test-Path "logs")) { New-Item -ItemType Directory -Path "logs" | Out-Null }
Write-Host "  [OK] Log-Verzeichnis bereit" -ForegroundColor Green

# ── Schritt 5: Automatische Tasks ────────────────────────────

Write-Host "[5/5] Automatische Tasks einrichten?" -ForegroundColor White
Write-Host ""
Write-Host "  Newsletter-Watcher, Trend-Pipeline, Social-Media-Queues"
Write-Host "  (benoetigt Administrator-Rechte)"
Write-Host ""
$setupTasks = Read-Host "  Jetzt einrichten? (j/N)"

if ($setupTasks -eq "j" -or $setupTasks -eq "J") {
    $isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if ($isAdmin) {
        & powershell -ExecutionPolicy Bypass -File scripts\setup_tasks_windows.ps1
    } else {
        Write-Host "  Starte als Administrator..." -ForegroundColor Yellow
        Start-Process powershell -Verb RunAs -ArgumentList "-ExecutionPolicy Bypass -File `"$ProjectDir\scripts\setup_tasks_windows.ps1`""
    }
} else {
    Write-Host "  Uebersprungen (spaeter: .\scripts\setup_tasks_windows.ps1)" -ForegroundColor Yellow
}

# ── Fertig! ───────────────────────────────────────────────────

Write-Host ""
Write-Host "  ======================================================" -ForegroundColor Green
Write-Host "       Installation abgeschlossen!" -ForegroundColor Green
Write-Host "  ======================================================" -ForegroundColor Green
Write-Host ""
Write-Host "  Naechster Schritt: Config-Dashboard oeffnen" -ForegroundColor White
Write-Host ""
Write-Host "    venv\Scripts\python dashboard.py" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Dann im Browser: http://localhost:8080" -ForegroundColor White
Write-Host "  Dort alle Einstellungen eintragen (Tab 'Konfiguration')."
Write-Host ""
Write-Host "  Erster Test:" -ForegroundColor White
Write-Host "    venv\Scripts\python main.py --campaign"
Write-Host "    venv\Scripts\python create.py"
Write-Host ""

$startDashboard = Read-Host "  Dashboard jetzt starten? (J/n)"
if ($startDashboard -ne "n" -and $startDashboard -ne "N") {
    Write-Host ""
    Write-Host "  Dashboard: http://localhost:8080" -ForegroundColor Green
    Write-Host "  Beenden: Ctrl+C"
    Write-Host ""
    & venv\Scripts\python dashboard.py
}
