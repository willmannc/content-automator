# Content Automator

KI-basierte Content-Automatisierung fuer Versicherungsmakler: Social Media + WordPress Website.

## Was kann das Tool?

| Funktion | Beschreibung |
|----------|-------------|
| **Kampagnen** | Carousel-Slides, Single Images, Reels fuer Instagram, LinkedIn, TikTok |
| **Blog-Artikel** | Aus Trends und Newslettern automatisch Blogartikel erstellen |
| **Fact-Check** | Jeder Artikel wird mit Claude + Web-Search auf Fakten geprueft |
| **WordPress** | Seiten, Portfolios, Blog-Posts direkt in WordPress erstellen |
| **Trend-Research** | Google Trends + Reddit automatisch nach relevanten Themen durchsuchen |
| **Newsletter** | VEMA + DVB Newsletter scrapen und zu Content verarbeiten |
| **Publishing** | Posts zeitgesteuert auf Instagram, LinkedIn, TikTok, YouTube veroeffentlichen |
| **Bild-Generierung** | Gemini AI Bilder + Playwright Slide-Rendering |

## Schnellstart

```bash
# 1. Repo klonen
git clone https://github.com/DEIN-USER/content-automator.git
cd content-automator

# 2. Python-Umgebung einrichten
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/playwright install chromium

# 3. Konfiguration
cp .env.example .env
# Dann .env bearbeiten ODER Config-Dashboard nutzen:
venv/bin/python3 dashboard.py
# → http://localhost:8080

# 4. Los gehts
venv/bin/python3 main.py              # Social Media CLI
venv/bin/python3 create.py             # Website Content
```

## Architektur

```
content-automator/
├── config/
│   ├── brand.yaml              # Website-Brand (Name, Stadt, SEO, Farben)
│   └── newsletter_sources.yaml # Newsletter-Quellen
├── brands/
│   ├── default/                # Social-Brand: Instagram/TikTok
│   │   ├── brand.yaml          # Farben, Fonts, Tonalitaet
│   │   └── templates/layouts/  # Slide-Templates (HTML/CSS)
│   └── default_linkedin/       # Social-Brand: LinkedIn
├── lib/                        # WordPress-Content-Erstellung
│   ├── wp_client.py            # WordPress REST API
│   ├── content_writer.py       # Gemini Textgenerierung
│   ├── fact_checker.py         # Claude Fact-Check + Web Search
│   ├── alb_templates.py        # Enfold Layout Builder
│   └── yoast_seo.py            # SEO Meta-Felder
├── social/                     # Social-Media-Automatisierung
│   ├── campaign_generator.py   # Kampagnen erstellen
│   ├── content_generator.py    # Claude Texte
│   ├── image_generator.py      # Playwright Slide-Rendering
│   ├── trend_researcher.py     # Google Trends + Reddit
│   └── *_publisher.py          # Platform-Publisher
├── main.py                     # Social Media CLI
├── create.py                   # Website Content Workflow
├── dashboard.py                # Config-Dashboard (Port 8080)
└── scripts/
    └── newsletter_watcher.py   # Newsletter-Scraper
```

## Konfiguration

### 1. Config-Dashboard (empfohlen)

```bash
venv/bin/python3 dashboard.py
```

Oeffne http://localhost:8080 und fuege alle Daten ein:
- Geschaeftsidentitaet (Name, Stadt, Region)
- API-Schluessel (Claude, Gemini)
- WordPress-Zugangsdaten
- Social-Media-Konten
- Brand-Farben mit Colorpicker + Farbkonzept-Generator
- Logo-Upload

### 2. Manuell (.env + YAML)

Siehe `.env.example` und `config/brand.yaml`.

## Dashboard

Das Dashboard (Port 8080) hat 5 Tabs:

| Tab | Funktionen |
|-----|-----------|
| **Uebersicht** | KPI-Cards, Config-Status, letzte Kampagnen |
| **Social Media** | Kampagnen verwalten, Queue-Processing, Post-Review (Approve/Reject), Scheduling-Kalender, Bild-Regenerierung, Script-Runner |
| **Trends** | Trend-Research starten, Ideen reviewen, Artikel-Pipeline, Workflow-Fortschritt |
| **Website** | Newsletter-Quellen verwalten, Content-Wizard (Sparten/Blog/Einzelseite), WordPress-Drafts, Bild-Regenerierung |
| **Konfiguration** | Alle Settings, Colorpicker, Logo-Upload, Farbkonzept-Generator, Newsletter-Quellen |

## Workflows

### Trend-Pipeline (automatisch)
1. **Recherche** — Google Trends + Reddit nach relevanten Themen
2. **Ideenfindung** — Claude generiert Content-Ideen
3. **Review** — Du genehmigst/ablehnst Ideen im Dashboard
4. **Artikel** — Claude schreibt Blog-Artikel, Fact-Check mit Web-Search
5. **Social Posts** — Carousel + Single Image fuer jedes Thema
6. **Publishing** — Zeitgesteuert auf allen Plattformen

### Newsletter-Pipeline
1. Newsletter-Quellen werden gescrapt (Web oder Email)
2. Neue Artikel werden erkannt und zusammengefasst
3. Blog-Artikel werden generiert + Fact-Check
4. Social-Media-Posts werden erstellt
5. Alles als WordPress-Draft + Queue

### Website-Content
1. **Spartenseiten** — Komplette Versicherungssparte mit 15+ Portfolios
2. **Einzelseiten** — Blog-Artikel, Landingpages
3. **Automatische SEO** — Yoast-Meta, Enfold ALB Templates

## Automatisierung (optional)

Fuer dauerhaften Betrieb kannst du Cronjobs oder LaunchDaemons einrichten:

```bash
# Newsletter-Watcher (2x taeglich)
0 8,18 * * * cd /pfad/zu/content-automator && venv/bin/python3 scripts/newsletter_watcher.py

# Trend-Pipeline (1x woechentlich, Sonntag)
0 6 * * 0 cd /pfad/zu/content-automator && venv/bin/python3 -m social.trend_sm_pipeline

# Instagram Queue verarbeiten (taeglich)
0 10 * * * cd /pfad/zu/content-automator && venv/bin/python3 -m social.instagram_scheduler process

# LinkedIn Queue verarbeiten (taeglich)
0 9 * * * cd /pfad/zu/content-automator && venv/bin/python3 -m social.linkedin_scheduler process
```

## Voraussetzungen

| Tool | Version | Zweck |
|------|---------|-------|
| Python | 3.11+ | Alles |
| Playwright | Aktuell | Slide-Rendering (`venv/bin/playwright install chromium`) |
| Claude API Key | - | Content + Fact-Check ([console.anthropic.com](https://console.anthropic.com)) |
| Gemini API Key | - | Bilder + Website-Texte ([aistudio.google.com](https://aistudio.google.com/apikey)) |
| WordPress | 5.0+ | Website-Content (optional, mit Application Passwords) |

## Fuer Claude Code Nutzer

Dieses Repo hat eine `CLAUDE.md` mit allen Kontext-Informationen. Claude Code kann:
- Kampagnen erstellen und verwalten
- Bilder regenerieren
- Artikel schreiben und fact-checken
- Posts schedulen und publishen
- Newsletter-Quellen konfigurieren

## Lizenz

MIT
