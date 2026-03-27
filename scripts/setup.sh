#!/bin/bash
# ============================================================
# Content Automator — Komplette Installation (macOS / Linux)
#
# Dieses Script installiert alles was noetig ist:
#   1. Python venv + alle Pakete
#   2. Playwright (Browser fuer Slide-Rendering)
#   3. .env Datei aus Vorlage
#   4. Optional: LaunchDaemons fuer automatische Tasks
#   5. Startet das Config-Dashboard
#
# Ausfuehren:
#   cd content-automator
#   bash scripts/setup.sh
# ============================================================

set -e

# Farben
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BLUE='\033[0;34m'
BOLD='\033[1m'
NC='\033[0m'

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"

echo ""
echo -e "${BLUE}${BOLD}╔══════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}${BOLD}║       Content Automator — Installation           ║${NC}"
echo -e "${BLUE}${BOLD}╚══════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "  Verzeichnis: ${BOLD}$PROJECT_DIR${NC}"
echo ""

# ── Schritt 1: Python pruefen ────────────────────────────────

echo -e "${BOLD}[1/5] Python pruefen...${NC}"

PYTHON=""
for cmd in python3 python; do
    if command -v $cmd &>/dev/null; then
        version=$($cmd --version 2>&1 | grep -oE '[0-9]+\.[0-9]+')
        major=$(echo "$version" | cut -d. -f1)
        minor=$(echo "$version" | cut -d. -f2)
        if [ "$major" -ge 3 ] && [ "$minor" -ge 11 ]; then
            PYTHON=$cmd
            echo -e "  ${GREEN}✓${NC} $cmd $version gefunden"
            break
        fi
    fi
done

if [ -z "$PYTHON" ]; then
    echo -e "  ${RED}✗ Python 3.11+ nicht gefunden!${NC}"
    echo ""
    echo "  Bitte installiere Python:"
    echo "    macOS:  brew install python3"
    echo "    Linux:  sudo apt install python3 python3-venv"
    echo ""
    exit 1
fi

# ── Schritt 2: Python-Umgebung einrichten ─────────────────────

echo -e "${BOLD}[2/5] Python-Umgebung einrichten...${NC}"

if [ ! -d "venv" ]; then
    echo "  Erstelle virtuelle Umgebung..."
    $PYTHON -m venv venv
    echo -e "  ${GREEN}✓${NC} venv erstellt"
else
    echo -e "  ${GREEN}✓${NC} venv existiert bereits"
fi

echo "  Installiere Pakete (dauert 1-2 Minuten)..."
venv/bin/pip install -q --upgrade pip 2>/dev/null
venv/bin/pip install -q -r requirements.txt 2>&1 | tail -1
echo -e "  ${GREEN}✓${NC} Pakete installiert"

# ── Schritt 3: Playwright (Browser) ──────────────────────────

echo -e "${BOLD}[3/5] Playwright (Browser fuer Slide-Rendering)...${NC}"

if venv/bin/python3 -c "from playwright.sync_api import sync_playwright" 2>/dev/null; then
    # Pruefen ob Chromium installiert ist
    CHROMIUM_PATH=$(venv/bin/python3 -c "from playwright._impl._driver import compute_driver_executable; import pathlib; p=pathlib.Path(compute_driver_executable()).parent.parent / 'chromium-'; print(list(pathlib.Path(compute_driver_executable()).parent.parent.glob('chromium*')))" 2>/dev/null || echo "")
    if [ -z "$CHROMIUM_PATH" ] || [ "$CHROMIUM_PATH" = "[]" ]; then
        echo "  Installiere Chromium (ca. 200 MB Download)..."
        venv/bin/playwright install chromium 2>&1 | tail -2
    fi
    echo -e "  ${GREEN}✓${NC} Playwright + Chromium bereit"
else
    echo "  Installiere Playwright + Chromium..."
    venv/bin/pip install -q playwright
    venv/bin/playwright install chromium 2>&1 | tail -2
    echo -e "  ${GREEN}✓${NC} Playwright installiert"
fi

# ── Schritt 4: Konfiguration ─────────────────────────────────

echo -e "${BOLD}[4/5] Konfiguration...${NC}"

if [ ! -f ".env" ]; then
    cp .env.example .env
    echo -e "  ${GREEN}✓${NC} .env aus Vorlage erstellt"

    # Pruefen ob ai-dev-environment .env existiert und Keys uebernehmen
    AI_DEV_ENV="$HOME/git/ai-dev-environment/.env"
    if [ -f "$AI_DEV_ENV" ]; then
        echo -e "  ${BLUE}↳${NC} ai-dev-environment gefunden — uebernehme API Keys..."

        # Anthropic Key
        ANTHROPIC=$(grep "^ANTHROPIC_API_KEY=" "$AI_DEV_ENV" 2>/dev/null | head -1 | cut -d= -f2-)
        if [ -n "$ANTHROPIC" ] && [ "$ANTHROPIC" != "sk-ant-api03-dein-key" ]; then
            sed -i '' "s|^ANTHROPIC_API_KEY=.*|ANTHROPIC_API_KEY=$ANTHROPIC|" .env 2>/dev/null || \
            sed -i "s|^ANTHROPIC_API_KEY=.*|ANTHROPIC_API_KEY=$ANTHROPIC|" .env
            echo -e "    ${GREEN}✓${NC} Claude API Key uebernommen"
        fi

        # Gemini Key
        GEMINI=$(grep "^GOOGLE_AI_API_KEY=" "$AI_DEV_ENV" 2>/dev/null | head -1 | cut -d= -f2-)
        if [ -n "$GEMINI" ] && [ "$GEMINI" != "AIza-dein-key" ]; then
            sed -i '' "s|^GOOGLE_GENAI_API_KEY=.*|GOOGLE_GENAI_API_KEY=$GEMINI|" .env 2>/dev/null || \
            sed -i "s|^GOOGLE_GENAI_API_KEY=.*|GOOGLE_GENAI_API_KEY=$GEMINI|" .env
            echo -e "    ${GREEN}✓${NC} Gemini API Key uebernommen"
        fi

        # Vertex AI
        GCP_PROJECT=$(grep "^GOOGLE_CLOUD_PROJECT=" "$AI_DEV_ENV" 2>/dev/null | head -1 | cut -d= -f2-)
        if [ -n "$GCP_PROJECT" ] && [ "$GCP_PROJECT" != "dein-projekt-id" ]; then
            # Vertex AI Zeilen einkommentieren
            sed -i '' "s|^# GOOGLE_CLOUD_PROJECT=.*|GOOGLE_CLOUD_PROJECT=$GCP_PROJECT|" .env 2>/dev/null || \
            sed -i "s|^# GOOGLE_CLOUD_PROJECT=.*|GOOGLE_CLOUD_PROJECT=$GCP_PROJECT|" .env
            echo -e "    ${GREEN}✓${NC} Google Cloud Projekt uebernommen"
        fi
    else
        echo -e "  ${YELLOW}!${NC} Kein ai-dev-environment gefunden — API Keys manuell eintragen"
    fi
else
    echo -e "  ${GREEN}✓${NC} .env existiert bereits"
fi

# Log-Verzeichnis
mkdir -p logs
echo -e "  ${GREEN}✓${NC} Log-Verzeichnis bereit"

# ── Schritt 5: Automatische Tasks (optional) ──────────────────

echo -e "${BOLD}[5/5] Automatische Tasks einrichten?${NC}"
echo ""
echo "  Die Tasks starten automatisch Newsletter-Watcher, Trend-Pipeline"
echo "  und Social-Media-Queue-Verarbeitung."
echo ""
read -p "  Automatische Tasks jetzt einrichten? (j/N) " SETUP_TASKS

if [ "$SETUP_TASKS" = "j" ] || [ "$SETUP_TASKS" = "J" ]; then
    if [ "$(uname)" = "Darwin" ]; then
        echo ""
        echo "  macOS erkannt — richte LaunchDaemons ein..."
        echo "  (benoetigt sudo-Passwort)"
        sudo bash scripts/setup_tasks_mac.sh
    else
        echo ""
        echo "  Linux erkannt — richte Crontab-Eintraege ein..."
        CRON_ENTRIES="
# Content Automator Tasks
0 8,18 * * * cd $PROJECT_DIR && venv/bin/python3 scripts/newsletter_watcher.py >> logs/newsletter.log 2>&1
0 6 * * 0 cd $PROJECT_DIR && venv/bin/python3 -m social.trend_sm_pipeline >> logs/trend.log 2>&1
*/30 * * * * cd $PROJECT_DIR && venv/bin/python3 -m social.instagram_scheduler process >> logs/instagram.log 2>&1
*/30 * * * * cd $PROJECT_DIR && venv/bin/python3 -m social.linkedin_scheduler process >> logs/linkedin.log 2>&1
"
        (crontab -l 2>/dev/null | grep -v "content-automator"; echo "$CRON_ENTRIES") | crontab -
        echo -e "  ${GREEN}✓${NC} Crontab-Eintraege erstellt"
    fi
else
    echo -e "  ${YELLOW}→${NC} Uebersprungen (kannst du spaeter mit setup_tasks_mac.sh nachholen)"
fi

# ── Fertig! ───────────────────────────────────────────────────

echo ""
echo -e "${GREEN}${BOLD}╔══════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║       Installation abgeschlossen!                 ║${NC}"
echo -e "${GREEN}${BOLD}╚══════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "  ${BOLD}Naechster Schritt:${NC} Config-Dashboard oeffnen"
echo ""
echo -e "    ${BLUE}venv/bin/python3 dashboard.py${NC}"
echo ""
echo -e "  Dann im Browser: ${BOLD}http://localhost:8080${NC}"
echo -e "  Dort alle Einstellungen eintragen (Tab 'Konfiguration')."
echo ""
echo -e "  ${BOLD}Erster Test:${NC}"
echo -e "    venv/bin/python3 main.py --campaign      # Social-Media-Kampagne"
echo -e "    venv/bin/python3 create.py                # Website-Blogartikel"
echo ""

# Dashboard direkt starten?
read -p "  Config-Dashboard jetzt starten? (J/n) " START_DASHBOARD
if [ "$START_DASHBOARD" != "n" ] && [ "$START_DASHBOARD" != "N" ]; then
    echo ""
    echo -e "  Dashboard startet auf ${BOLD}http://localhost:8080${NC}"
    echo "  Zum Beenden: Ctrl+C"
    echo ""
    venv/bin/python3 dashboard.py
fi
