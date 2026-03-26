#!/bin/bash
# ============================================================
# Content Automator — macOS LaunchDaemons einrichten
#
# Erstellt LaunchDaemons fuer alle automatisierten Tasks.
# Muss mit sudo ausgefuehrt werden:
#   sudo bash scripts/setup_tasks_mac.sh
# ============================================================

set -e

# Farben
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Pfade ermitteln
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
PYTHON="$PROJECT_DIR/venv/bin/python3"
LOG_DIR="$PROJECT_DIR/logs"
PLIST_DIR="/Library/LaunchDaemons"
NAMESPACE="com.content-automator"

# Aktuellen Benutzer ermitteln
CURRENT_USER="${SUDO_USER:-$(whoami)}"
CURRENT_GROUP="staff"

echo ""
echo "╔══════════════════════════════════════════════════╗"
echo "║   Content Automator — macOS Tasks einrichten    ║"
echo "╚══════════════════════════════════════════════════╝"
echo ""
echo "  Projekt:  $PROJECT_DIR"
echo "  Python:   $PYTHON"
echo "  Benutzer: $CURRENT_USER"
echo ""

# Pruefen ob als root
if [ "$EUID" -ne 0 ]; then
    echo "Bitte mit sudo ausfuehren:"
    echo "  sudo bash $0"
    exit 1
fi

# Pruefen ob Python-venv existiert
if [ ! -f "$PYTHON" ]; then
    echo "Python-venv nicht gefunden: $PYTHON"
    echo "Bitte zuerst einrichten: python3 -m venv venv && venv/bin/pip install -r requirements.txt"
    exit 1
fi

# Log-Verzeichnis erstellen
mkdir -p "$LOG_DIR"
chown "$CURRENT_USER:$CURRENT_GROUP" "$LOG_DIR"

# ── Hilfsfunktion: LaunchDaemon erstellen ─────────────────────

create_daemon() {
    local NAME="$1"
    local LABEL="$NAMESPACE.$NAME"
    local SCRIPT="$2"
    local SCHEDULE_TYPE="$3"  # "keepalive", "daily", "calendar", "weekly"
    local EXTRA="$4"          # Zusaetzliche plist-Keys

    local PLIST="$PLIST_DIR/$LABEL.plist"

    echo -e "  ${GREEN}[+]${NC} $NAME"

    cat > "$PLIST" << PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$LABEL</string>

    <key>UserName</key>
    <string>$CURRENT_USER</string>

    <key>GroupName</key>
    <string>$CURRENT_GROUP</string>

    <key>ProgramArguments</key>
    <array>
        <string>$PYTHON</string>
        <string>$SCRIPT</string>
    </array>

    <key>WorkingDirectory</key>
    <string>$PROJECT_DIR</string>

$EXTRA

    <key>StandardOutPath</key>
    <string>$LOG_DIR/${NAME}.log</string>

    <key>StandardErrorPath</key>
    <string>$LOG_DIR/${NAME}_error.log</string>

    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/usr/local/bin:/usr/bin:/bin:$PROJECT_DIR/venv/bin</string>
    </dict>
</dict>
</plist>
PLISTEOF

    chmod 644 "$PLIST"

    # Daemon laden
    launchctl bootout "system/$LABEL" 2>/dev/null || true
    launchctl bootstrap system "$PLIST"
    echo "     -> $PLIST"
}

# ── Tasks erstellen ───────────────────────────────────────────

echo "Erstelle LaunchDaemons:"
echo ""

# 1. Dashboard (dauerhaft, Autostart)
create_daemon "dashboard" "$PROJECT_DIR/dashboard.py" "keepalive" "
    <key>KeepAlive</key>
    <true/>

    <key>RunAtLoad</key>
    <true/>"

# 2. Newsletter-Watcher (2x taeglich: 08:00 und 18:00)
create_daemon "newsletter-watcher" "$PROJECT_DIR/scripts/newsletter_watcher.py" "calendar" "
    <key>StartCalendarInterval</key>
    <array>
        <dict>
            <key>Hour</key>
            <integer>8</integer>
            <key>Minute</key>
            <integer>0</integer>
        </dict>
        <dict>
            <key>Hour</key>
            <integer>18</integer>
            <key>Minute</key>
            <integer>0</integer>
        </dict>
    </array>"

# 3. Trend-Pipeline (woechentlich: Sonntag 06:00)
create_daemon "trend-pipeline" "$PROJECT_DIR/social/trend_sm_pipeline.py" "weekly" "
    <key>StartCalendarInterval</key>
    <dict>
        <key>Weekday</key>
        <integer>0</integer>
        <key>Hour</key>
        <integer>6</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>"

# 4. Instagram Queue (taeglich 10:00)
create_daemon "instagram-queue" "$PROJECT_DIR/social/instagram_scheduler.py" "daily" "
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>10</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>

    <key>ProgramArguments</key>
    <array>
        <string>$PYTHON</string>
        <string>-m</string>
        <string>social.instagram_scheduler</string>
        <string>process</string>
    </array>"

# 5. LinkedIn Queue (taeglich 09:00)
create_daemon "linkedin-queue" "$PROJECT_DIR/social/linkedin_scheduler.py" "daily" "
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>9</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>

    <key>ProgramArguments</key>
    <array>
        <string>$PYTHON</string>
        <string>-m</string>
        <string>social.linkedin_scheduler</string>
        <string>process</string>
    </array>"

echo ""
echo "╔══════════════════════════════════════════════════╗"
echo "║   5 LaunchDaemons erstellt und gestartet         ║"
echo "╚══════════════════════════════════════════════════╝"
echo ""
echo "  Steuerung:"
echo "    sudo launchctl stop system/$NAMESPACE.<name>"
echo "    sudo launchctl start system/$NAMESPACE.<name>"
echo ""
echo "  Status pruefen:"
echo "    sudo launchctl list | grep $NAMESPACE"
echo ""
echo "  Alle entfernen:"
echo "    sudo bash scripts/remove_tasks_mac.sh"
echo ""
echo "  Logs:"
echo "    tail -f $LOG_DIR/dashboard.log"
echo "    tail -f $LOG_DIR/newsletter-watcher.log"
echo ""
