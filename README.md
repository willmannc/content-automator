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

## Voraussetzungen

| Tool | Version | Zweck |
|------|---------|-------|
| Python | 3.11+ | Alles |
| Playwright | Aktuell | Slide-Rendering |
| Claude API Key | - | Content + Fact-Check |
| Gemini API Key | - | Bilder + Website-Texte |
| WordPress | 5.0+ | Website-Content (optional) |

## Lizenz

MIT
