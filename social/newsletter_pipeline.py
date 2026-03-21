"""
Newsletter-to-Social-Media Pipeline.

Liest Newsletter-Textexporte und generiert LinkedIn + Instagram Carousel-Posts.
Wird headless vom Dashboard aufgerufen nach erfolgreicher Artikel-Erstellung.

Usage:
    python main.py --newsletter-headless /pfad/zu/newsletter-texte/
    python main.py --newsletter-headless /pfad/zu/newsletter-texte/privat/
"""

import json
import os
import re
import shutil
import sys
import traceback
from datetime import datetime
from pathlib import Path

import yaml

from social.brand_config import load_brand
from social.campaign_generator import CampaignGenerator
from social.campaign_manager import CampaignManager
from social.content_generator import generate_carousel_content, generate_single_image_content
from social.image_generator import render_carousel
from social.platform_formatter import PlatformFormatter

# ──────────────────────────────────────────────────────────
#  Deduplizierung: Tracking verarbeiteter Artikel
# ──────────────────────────────────────────────────────────

PROCESSED_FILE = Path(__file__).parent / "data" / "newsletter_processed.yaml"


def load_processed() -> set[str]:
    """Liest bereits verarbeitete Dateinamen aus der Tracking-Datei."""
    if PROCESSED_FILE.exists():
        with open(PROCESSED_FILE, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return set(data.get("processed", [])) if data else set()
    return set()


def save_processed(processed: set[str]):
    """Speichert verarbeitete Dateinamen in der Tracking-Datei."""
    PROCESSED_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(PROCESSED_FILE, "w", encoding="utf-8") as f:
        yaml.dump({"processed": sorted(processed),
                    "updated_at": datetime.now().isoformat(timespec="seconds")},
                   f, default_flow_style=False, allow_unicode=True)


# ──────────────────────────────────────────────────────────
#  Artikel-Erkennung
# ──────────────────────────────────────────────────────────

def find_article_dirs(texts_path: Path) -> list[tuple[str, list[Path]]]:
    """Findet Newsletter-Artikel gruppiert nach Typ (privat/gewerbe).

    Returns:
        Liste von (typ, [artikel_pfade]) Tupeln.
    """
    results = []

    if not texts_path.is_dir():
        return results

    # Fall 1: Direktes Typ-Verzeichnis (z.B. newsletter-texte/privat/)
    txt_files = sorted(texts_path.glob("*.txt"))
    if txt_files:
        nl_type = texts_path.name if texts_path.name in ("privat", "gewerbe") else "mixed"
        results.append((nl_type, txt_files))
        return results

    # Fall 2: Elternverzeichnis (z.B. newsletter-texte/) mit Unterordnern
    for subdir in sorted(texts_path.iterdir()):
        if subdir.is_dir():
            sub_files = sorted(subdir.glob("*.txt"))
            if sub_files:
                nl_type = subdir.name if subdir.name in ("privat", "gewerbe") else subdir.name
                results.append((nl_type, sub_files))

    return results


def read_article(path: Path) -> tuple[str, str]:
    """Liest Artikeltitel und Text aus einer Textdatei.

    Erwartetes Format:
        # Titel

        Artikeltext...
    """
    text = path.read_text(encoding="utf-8").strip()
    lines = text.split("\n")

    # Titel aus Markdown-Heading
    title = lines[0].lstrip("# ").strip() if lines else path.stem

    # Body nach dem Heading
    body_start = 1
    while body_start < len(lines) and not lines[body_start].strip():
        body_start += 1
    body = "\n".join(lines[body_start:]).strip()

    return title, body


def extract_date(path: Path) -> str:
    """Extrahiert Datum aus Dateiname (YYYY-MM-DD_slug.txt)."""
    match = re.match(r"(\d{4}-\d{2}-\d{2})", path.name)
    return match.group(1) if match else datetime.now().strftime("%Y-%m-%d")


def find_linkedin_image(article_path: Path) -> Path | None:
    """Findet das zugehörige LinkedIn-Bild für einen Artikel.

    Sucht zuerst exakt nach {stem}-linkedin.jpg, dann per Glob-Fallback
    falls die Dateinamen unterschiedliche Umlaut-Schreibweisen haben
    (z.B. TXT mit 'ü', JPG mit 'u').
    """
    stem = article_path.stem  # z.B. "2026-02-24_die-gesundheitskarte"
    linkedin_img = article_path.parent / f"{stem}-linkedin.jpg"
    if linkedin_img.exists():
        return linkedin_img

    # Fallback: Datum-Prefix matchen und nach -linkedin.jpg suchen
    date_prefix = stem[:10]  # "2026-02-24"
    for jpg in article_path.parent.glob(f"{date_prefix}_*-linkedin.jpg"):
        # Slug ohne Umlaute mit Slug mit Umlauten vergleichen
        jpg_slug = jpg.stem.replace("-linkedin", "")
        if _normalize_slug(jpg_slug) == _normalize_slug(stem):
            return jpg

    return None


def _normalize_slug(s: str) -> str:
    """Normalisiert Umlaute und Sonderzeichen für Slug-Vergleiche."""
    replacements = {
        "ä": "a", "ö": "o", "ü": "u", "ß": "ss",
        "Ä": "A", "Ö": "O", "Ü": "U",
    }
    for src, dst in replacements.items():
        s = s.replace(src, dst)
    return s.lower()


# ──────────────────────────────────────────────────────────
#  Pipeline
# ──────────────────────────────────────────────────────────

def run_newsletter_pipeline(texts_dir: str):
    """Haupteinstiegspunkt: Generiert Social-Media-Posts aus Newsletter-Texten."""
    texts_path = Path(texts_dir)

    if not texts_path.exists():
        print(f"Fehler: Verzeichnis existiert nicht: {texts_path}")
        print("Hinweis: Zuerst Newsletter-Artikel erstellen (create_headless.py).")
        sys.exit(1)

    article_groups = find_article_dirs(texts_path)
    if not article_groups:
        print(f"Keine Newsletter-Artikel gefunden in: {texts_path}")
        sys.exit(1)

    # Bereits verarbeitete Artikel rausfiltern
    processed = load_processed()
    filtered_groups = []
    skipped = 0
    for nl_type, article_files in article_groups:
        new_files = [f for f in article_files if f.name not in processed]
        skipped += len(article_files) - len(new_files)
        if new_files:
            filtered_groups.append((nl_type, new_files))

    if skipped:
        print(f"\n  {skipped} bereits verarbeitete Artikel uebersprungen.")

    if not filtered_groups:
        print(f"\nKeine neuen Newsletter-Artikel zu verarbeiten.")
        return

    total_articles = sum(len(files) for _, files in filtered_groups)
    print(f"\n{'='*60}")
    print(f"  Newsletter Social-Media Pipeline")
    print(f"  {total_articles} neue Artikel in {len(filtered_groups)} Gruppe(n)")
    print(f"{'='*60}")

    # Pro Typ eine eigene Campaign erstellen
    for nl_type, article_files in filtered_groups:
        ok_files = _process_newsletter_type(nl_type, article_files)
        if ok_files:
            processed.update(f.name for f in ok_files)
            save_processed(processed)


def _process_newsletter_type(nl_type: str, article_files: list[Path]) -> list[Path]:
    """Verarbeitet alle Artikel eines Newsletter-Typs zu einer Campaign.

    Privat  → Instagram: 1 Carousel + Story pro Artikel
    Gewerbe → LinkedIn:  2 Posts pro Artikel (Single-Image + Carousel)

    Returns:
        Liste der erfolgreich verarbeiteten Artikel-Pfade.
    """
    date_str = extract_date(article_files[0])

    # Plattform-Zuordnung
    if nl_type == "gewerbe":
        platform = "linkedin"
        brand_id = "default_linkedin"
        posts_per_article = 2  # Single-Image + Carousel
    else:
        platform = "instagram"
        brand_id = "default"
        posts_per_article = 1  # Carousel (+ Story)

    total_posts = len(article_files) * posts_per_article
    print(f"\n  Newsletter: {nl_type.title()} ({date_str})")
    print(f"  Artikel: {len(article_files)}")
    print(f"  Posts: {total_posts} ({platform})")

    # Campaign erstellen
    manager = CampaignManager()
    campaign_title = f"Newsletter {nl_type.title()} {date_str}"
    campaign = manager.create(campaign_title)

    campaign.topic = {
        "title": campaign_title,
        "description": f"Social-Media-Posts aus VEMA-Newsletter ({nl_type})",
        "source": "newsletter",
    }
    campaign.status = "topic_defined"
    campaign._data["source"] = "newsletter"
    campaign._data["newsletter_type"] = nl_type
    campaign._data["newsletter_date"] = date_str
    campaign.save()

    # Artikeldaten laden
    articles = []
    for path in article_files:
        title, text = read_article(path)
        linkedin_img = find_linkedin_image(path)
        articles.append({
            "title": title,
            "text": text,
            "source_file": str(path),
            "linkedin_image": str(linkedin_img) if linkedin_img else None,
        })

    # Strategie: Posts je nach Typ aufbauen
    posts = []
    for article in articles:
        if nl_type == "gewerbe":
            # LinkedIn: Single-Image-Post
            posts.append({
                "platform": "linkedin",
                "brand": "default_linkedin",
                "type": "single_image",
                "topic_angle": article["title"],
                "source_file": article["source_file"],
                "status": "planned",
                "day_offset": 0,
            })
            # LinkedIn: Carousel-Post
            posts.append({
                "platform": "linkedin",
                "brand": "default_linkedin",
                "type": "carousel",
                "topic_angle": article["title"],
                "source_file": article["source_file"],
                "status": "planned",
                "day_offset": 0,
            })
        else:
            # Instagram: Carousel + Story
            posts.append({
                "platform": "instagram",
                "brand": "default",
                "type": "carousel",
                "topic_angle": article["title"],
                "source_file": article["source_file"],
                "status": "planned",
                "day_offset": 0,
            })

    strategy = {
        "summary": (f"Newsletter {nl_type.title()} - {len(articles)} Artikel, "
                    f"{len(posts)} Posts ({platform})"),
        "source": "newsletter",
        "newsletter_type": nl_type,
        "newsletter_date": date_str,
        "total_posts": len(posts),
        "posts": posts,
    }
    campaign.save_strategy(strategy)
    campaign.save()

    # Posts generieren
    gen = CampaignGenerator()
    formatter = PlatformFormatter()
    generated = 0
    failed = 0

    for i, post_plan in enumerate(posts):
        post_type = post_plan["type"]
        title = post_plan["topic_angle"]

        # Zugehörigen Artikel finden
        article_idx = i // posts_per_article
        article = articles[article_idx]

        # Verzeichnisname: post_01_linkedin_single, post_02_linkedin_carousel, etc.
        type_suffix = "single" if post_type == "single_image" else "carousel"
        output_dir_name = f"post_{i+1:02d}_{platform}_{type_suffix}"

        print(f"\n  [{i+1}/{len(posts)}] {title}")
        print(f"         [{platform}] {post_type}")

        brand = load_brand(brand_id)
        post_plan["output_dir"] = f"posts/{output_dir_name}"
        output_dir = os.path.join(campaign.posts_folder, output_dir_name)
        os.makedirs(output_dir, exist_ok=True)

        try:
            if post_type == "single_image":
                _generate_single_image_post(
                    gen, formatter, article, title, brand, platform,
                    output_dir, post_plan,
                )
            else:
                _generate_carousel_post(
                    gen, formatter, article, title, brand, platform,
                    output_dir, post_plan,
                )

            post_plan["status"] = "generated"
            generated += 1
            print(f"         ✅ Erfolgreich")

        except Exception as e:
            post_plan["status"] = "failed"
            failed += 1
            print(f"         ❌ Fehler: {e}")
            traceback.print_exc()

        # Nach jedem Post speichern (Crash-Safety)
        campaign.save_strategy(strategy)
        campaign.save()

    # Finalen Status setzen
    if generated > 0:
        campaign.status = "pending_review"
    campaign.save()

    print(f"\n  {'─'*50}")
    print(f"  Campaign: {campaign.campaign_id}")
    print(f"  Generiert: {generated}/{len(posts)}")
    if failed > 0:
        print(f"  Fehlgeschlagen: {failed}")
    print(f"  Status: {campaign.status}")

    # Erfolgreich verarbeitete Artikel-Dateien zurueckgeben
    ok_files = []
    for i, post_plan in enumerate(posts):
        if post_plan["status"] == "generated":
            idx = i // posts_per_article
            f = article_files[idx]
            if f not in ok_files:
                ok_files.append(f)
    return ok_files


# ──────────────────────────────────────────────────────────
#  Post-Generierung (einzelne Post-Typen)
# ──────────────────────────────────────────────────────────

def _generate_single_image_post(gen, formatter, article, title, brand,
                                 platform, output_dir, post_plan):
    """Generiert einen Single-Image-Post (LinkedIn).

    Kopiert das Gemini-Bild als image.png und generiert
    LinkedIn-Storytelling-Caption via generate_single_image_content().
    """
    # Gemini-Bild kopieren (1080x1080 aus create_headless.py)
    if article.get("linkedin_image") and os.path.exists(article["linkedin_image"]):
        dst = os.path.join(output_dir, "image.png")
        shutil.copy2(article["linkedin_image"], dst)
        print(f"         Gemini-Bild → image.png")
    else:
        print(f"         ⚠ Kein LinkedIn-Bild gefunden, Post wird ohne Bild erstellt")

    # Caption generieren (LinkedIn-Storytelling)
    content = generate_single_image_content(
        topic=title,
        platform=platform,
        brand_config=brand,
        research_context=article["text"],
    )

    # Content-JSON speichern
    with open(os.path.join(output_dir, "single_image_content.json"), "w",
              encoding="utf-8") as f:
        json.dump(content, f, ensure_ascii=False, indent=2)

    # Plattformspezifisch formatieren
    formatted = formatter.format_post(content, platform, brand_config=brand)

    # Text-Dateien speichern
    gen._save_text_files(formatted, output_dir, platform, post_type="single_image")

    # Lesbare Textdatei
    gen._save_readable_texts(content, "single_image", output_dir, formatted)


def _generate_carousel_post(gen, formatter, article, title, brand,
                             platform, output_dir, post_plan):
    """Generiert einen Carousel-Post (LinkedIn oder Instagram).

    Erstellt 5 Slides, rendert Bilder und generiert Caption.
    Für Instagram wird zusätzlich ein Story-Teaser erstellt.
    """
    # Carousel-Content generieren
    content = generate_carousel_content(
        topic=title,
        brand_config=brand,
        research_context=article["text"],
    )

    # Slides-JSON speichern
    with open(os.path.join(output_dir, "slides_content.json"), "w",
              encoding="utf-8") as f:
        json.dump(content["slides"], f, ensure_ascii=False, indent=2)

    # Vollständigen Content speichern
    with open(os.path.join(output_dir, "carousel_content.json"), "w",
              encoding="utf-8") as f:
        json.dump(content, f, ensure_ascii=False, indent=2)

    # Carousel-Bilder rendern
    dimensions = brand.carousel.get("default_dimensions", "portrait")
    render_carousel(
        slides=content["slides"],
        dimensions=dimensions,
        brand_config=brand,
        output_dir=output_dir,
    )

    # Plattformspezifisch formatieren
    formatted = formatter.format_post(content, platform, brand_config=brand)

    # Text-Dateien speichern
    gen._save_text_files(formatted, output_dir, platform, post_type="carousel")

    # Lesbare Textdatei
    gen._save_readable_texts(content, "carousel", output_dir, formatted)

    # Stories werden automatisch beim Schedulen aus den Carousel-Slides erstellt
