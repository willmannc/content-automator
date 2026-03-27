# Setup-Guide — Schritt fuer Schritt

## Voraussetzung

Du hast das **ai-dev-environment** bereits eingerichtet?
Dann hast du schon Python, VS Code und API-Keys. Das Setup-Script uebernimmt die Keys automatisch.

Falls nicht: Richte zuerst das [ai-dev-environment](https://github.com/willmannc/ai-dev-environment) ein.

---

## Schritt 1: Eigene Kopie des Repos erstellen

1. Oeffne diesen Link: **[github.com/willmannc/content-automator](https://github.com/willmannc/content-automator)**
2. Oben rechts siehst du einen gruenen Button **"Use this template"** — klicke darauf
3. Waehle **"Create a new repository"**
4. Auf der naechsten Seite:
   - **Repository name**: Gib einen Namen ein, z.B. `content-automator`
   - **Description**: Optional, z.B. "Mein Content Automator"
   - Waehle **Private** (damit nur du das Repo siehst)
   - Klicke den gruenen Button **"Create repository"**
5. Du landest jetzt auf **deinem eigenen Repo**. Die URL sieht so aus: `https://github.com/DEIN-NAME/content-automator`
6. Klicke auf den gruenen Button **"<> Code"** und kopiere die HTTPS-URL
7. Oeffne ein Terminal (oder VS Code Terminal mit `Ctrl+Backtick`) und tippe:

```bash
cd ~/git
git clone https://github.com/DEIN-GITHUB-USER/content-automator.git
cd content-automator
```

> **Windows:** `cd %USERPROFILE%\git` statt `cd ~/git`
>
> Falls der Ordner `~/git` nicht existiert: `mkdir -p ~/git` (Mac) oder `mkdir %USERPROFILE%\git` (Win) vorher ausfuehren.

---

## Schritt 2: Setup-Script ausfuehren

Das Script installiert automatisch alles: Python-Umgebung, Pakete, Browser-Engine, Konfiguration.
Es uebernimmt auch vorhandene API-Keys aus dem ai-dev-environment.

| Betriebssystem | Befehl |
|----------------|--------|
| **macOS / Linux** | `bash scripts/setup.sh` |
| **Windows** | Rechtsklick auf `scripts\setup.ps1` → "Mit PowerShell ausfuehren" |

Das Script fragt dich:
1. **Automatische Tasks einrichten?** → `j` wenn du willst dass Newsletter, Trends und Posts automatisch laufen. Kannst du auch spaeter nachholen.
2. **Dashboard jetzt starten?** → `J` (Enter druecken)

---

## Schritt 3: Im Dashboard konfigurieren

Das Dashboard oeffnet sich automatisch. Falls nicht:

```bash
venv/bin/python3 dashboard.py          # macOS / Linux
venv\Scripts\python dashboard.py       # Windows
```

Oeffne **http://localhost:8080** und klicke auf den Tab **"Konfiguration"**.

### Pflichtfelder (oben, mit roten Badges)

| Was | Wo im Dashboard | Woher |
|-----|-----------------|-------|
| **Dein Name** | Geschaeftsidentitaet | Eintragen |
| **Stadt + Region** | Geschaeftsidentitaet | Eintragen |
| **Claude API Key** | API-Schluessel | Wurde automatisch aus ai-dev-environment uebernommen. Falls nicht: [console.anthropic.com](https://console.anthropic.com/settings/keys) |
| **Gemini API Key** | API-Schluessel | Wurde automatisch uebernommen. Falls nicht: [aistudio.google.com](https://aistudio.google.com/apikey) |

→ **Speichern** klicken. Die Badges oben werden gruen.

### Farben + Logo einrichten

1. Unter **"Instagram-Brand"**:
   - 2 Hauptfarben waehlen (Colorpicker)
   - **"Farbkonzept generieren"** klicken → erzeugt 6 Farbschemen
   - Logo hochladen (PNG, mind. 200x200px)

2. Unter **"LinkedIn-Brand"**: gleicher Ablauf, professionellere Farben

### Optional: Brand-Stil lernen

1. Screenshots von Posts die dir gefallen in `brands/default/examples/liked/` legen
2. Im Dashboard unter **"Brand-Analyse"** auf **"Brand analysieren"** klicken
3. Claude extrahiert daraus Design-Regeln fuer deine Posts

---

## Schritt 4: Erster Test

Oeffne ein neues Terminal und probiere:

```bash
# Social-Media-Kampagne erstellen
venv/bin/python3 main.py --campaign

# Trend-Research starten
venv/bin/python3 -m social.trend_researcher

# Website-Blogartikel erstellen (nur mit WordPress)
venv/bin/python3 create.py
```

Im Dashboard (Tab **"Social Media"** / **"Trends"**) siehst du die Ergebnisse.

---

## Optionale Erweiterungen

### WordPress verbinden

1. WP-Admin → Benutzer → Profil → **Anwendungspasswoerter** → Neues erstellen
2. Im Dashboard unter **"WordPress"**: URL + Benutzername + App-Password eintragen

### Instagram / LinkedIn Auto-Posting

Im Dashboard unter **"Social-Media-Konten"** die API-Keys eintragen.
Anleitungen:
- Instagram: [developers.facebook.com](https://developers.facebook.com/) → App erstellen → Instagram Graph API
- LinkedIn: [linkedin.com/developers](https://www.linkedin.com/developers/) → App erstellen → Access Token

### Newsletter-Quellen

Im Dashboard Tab **"Website"** → **"Quelle hinzufuegen"**:
- **Web**: URL einer Newsletter-Archivseite
- **Email**: Absender-Adresse + IMAP-Zugangsdaten in .env

### Automatische Tasks (nachtraeglich)

Falls du beim Setup "Nein" gesagt hast:

```bash
# macOS
sudo bash scripts/setup_tasks_mac.sh

# Windows (als Administrator)
.\scripts\setup_tasks_windows.ps1
```

---

## Was brauchst du mindestens?

| Was | Pflicht? | Woher |
|-----|----------|-------|
| Python 3.11+ | Ja | ai-dev-environment |
| Claude API Key | Ja | ai-dev-environment oder console.anthropic.com |
| Gemini API Key | Ja | ai-dev-environment oder aistudio.google.com |
| WordPress | Nur fuer Blog | Deine Website |
| Instagram/LinkedIn | Nur fuer Auto-Posting | Developer-Portale |

**Ohne** WordPress und Social-Media-Konten kannst du trotzdem Kampagnen erstellen,
Trends recherchieren und alles im Dashboard reviewen — du postest dann manuell.

---

## Hilfe

| Problem | Loesung |
|---------|---------|
| Setup-Script bricht ab | Python 3.11+ installiert? `python3 --version` pruefen |
| Dashboard laeuft nicht | Port 8080 belegt? `lsof -i :8080` (Mac) oder `netstat -an | find "8080"` (Win) |
| "API Key invalid" | Key im Config-Tab pruefen, kein Leerzeichen am Ende? |
| Slides leer / nicht gerendert | `venv/bin/playwright install chromium` nochmal ausfuehren |
| WordPress 401 | App-Password mit Leerzeichen (nicht Bindestrichen) eintragen |
| Config-Badges rot | Fehlenden Wert im Config-Tab eintragen + Speichern |

**Claude Code:** Oeffne Terminal → `claude` tippen → Frage stellen. Claude kennt das Projekt.
