# Content Automator — Claude Context

## Zweck
KI-basierte Content-Automatisierung: Social Media (Instagram, LinkedIn, TikTok, YouTube) + WordPress Website-Content. Trend-Research, Newsletter-Scraping, Blog-Artikel, Carousel-Posts, Reels.

## Python-Umgebung
```bash
cd /Users/willi/git/content-automator
venv/bin/python3 main.py          # Social Media CLI
venv/bin/python3 create.py        # Website Content Workflow
```
Python 3.13, venv unter `venv/`.

## Architektur

Das Repo hat zwei Haupt-Packages:

| Package | Zweck |
|---------|-------|
| `lib/` | WordPress-Content: WP-Client, Enfold ALB, Yoast SEO, Bildgenerierung, Fact-Checker |
| `social/` | Social Media: Kampagnen, Slides, Publisher, Trend-Pipeline, Newsletter-Pipeline |
| `config.py` | Gemeinsame Konfiguration (alle .env-Variablen) |

### Zwei Brand-Systeme

| System | Config-Datei | Zweck |
|--------|-------------|-------|
| Website-Brand | `config/brand.yaml` + `lib/brand.py` | Business-Identitaet (Name, Stadt, SEO, CTAs) |
| Social-Brand | `brands/*/brand.yaml` + `social/brand_config.py` | Visuelles Design (Farben, Fonts, Templates, Slides) |

## Wichtigste Dateien

### Social Media (`social/`)
| Datei | Zweck |
|-------|-------|
| `campaign_generator.py` | Carousel-Slides via Claude + Playwright |
| `content_generator.py` | Claude API fuer Texte (Titel, Captions, Hashtags) |
| `image_generator.py` | HTML/CSS → PNG via Playwright (Jinja2-Templates) |
| `trend_researcher.py` | Google Trends + Reddit Research |
| `trend_article_creator.py` | Blog-Artikel aus Trends (Claude + Fact-Check + WordPress) |
| `newsletter_pipeline.py` | Newsletter-Artikel → Blog + Social Posts |
| `instagram_publisher.py` | Instagram Graph API |
| `linkedin_publisher.py` | LinkedIn API (PDF-Carousels) |

### Website (`lib/`)
| Datei | Zweck |
|-------|-------|
| `wp_client.py` | WordPress REST API Client |
| `content_writer.py` | Gemini Textgenerierung |
| `alb_templates.py` | Enfold Advanced Layout Builder Templates |
| `enfold_builder.py` | ALB-Builder-Logik |
| `yoast_seo.py` | Yoast SEO Meta-Felder |
| `image_generator.py` | Gemini Bildgenerierung |
| `fact_checker.py` | Claude Fact-Check mit Web-Search |

## Konfiguration

Alle Einstellungen in `.env` (siehe `.env.example`).
Website-Brand in `config/brand.yaml`.
Social-Brand in `brands/*/brand.yaml`.

## Besonderheiten
- Enfold-ALB-spezifisch (kein generischer Page Builder)
- Content IMMER in `_aviaLayoutBuilderCleanData` Meta-Feld schreiben
- Fact-Check ist Pflicht bei Blog-Artikeln (Claude Sonnet + Web Search)
- Quellenlinks: Keine Vermittler/Versicherer, keine Revolverblaetter
