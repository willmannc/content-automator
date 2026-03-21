"""
Trend-Social-Media-Pipeline (Phase E).

Liest Trend-Artikel-Texte und generiert SM-Posts:
  Privat  -> Instagram: 1 Carousel + Story
  Gewerbe -> LinkedIn:  1 Single-Image + 1 Carousel
"""

import json
import os
import shutil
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

import config


# ── Mapping: Typ -> Plattform + Brand ─────────────────────────────────────

TYPE_CONFIG = {
    "privat": {
        "platform": "instagram",
        "brand_id": "default",
    },
    "gewerbe": {
        "platform": "linkedin",
        "brand_id": "default_linkedin",
    },
}


def run_trend_sm_pipeline(trend_date: str):
    """Generiert Social-Media-Posts aus Trend-Artikeln.

    Args:
        trend_date: Datum im Format YYYY-MM-DD
    """
    print(f"\n=== Trend-SM-Pipeline fuer {trend_date} ===\n")

    # Status setzen
    status_file = os.path.join(config.TREND_OUTPUT_FOLDER, "..", "trend_status.yaml")
    status_file = os.path.normpath(status_file)
    _update_status(status_file, "generating_social")

    # Artikel-Verzeichnis
    articles_dir = os.path.join(config.TREND_OUTPUT_FOLDER, trend_date, "articles")
    if not os.path.isdir(articles_dir):
        print(f"FEHLER: Artikel-Verzeichnis nicht gefunden: {articles_dir}")
        _update_status(status_file, "articles_failed",
                       error_message="Artikel-Verzeichnis nicht gefunden")
        return

    # Artikel nach Typ gruppieren
    articles_by_type = {"privat": [], "gewerbe": []}

    for entry in sorted(os.listdir(articles_dir)):
        idea_dir = os.path.join(articles_dir, entry)
        if not os.path.isdir(idea_dir):
            continue

        article_txt = os.path.join(idea_dir, "article.txt")
        draft_json = os.path.join(idea_dir, "wp_draft.json")

        if not os.path.exists(article_txt):
            continue

        # Typ und Bild-Pfad aus wp_draft.json oder Verzeichnisname
        typ = "privat"
        image_path = None
        if "_gewerbe" in entry:
            typ = "gewerbe"

        if os.path.exists(draft_json):
            with open(draft_json, "r", encoding="utf-8") as f:
                draft = json.load(f)
                typ = draft.get("typ", typ)
                # LinkedIn-Bild (1080x1080) bevorzugen, Fallback auf Artikel-Bild
                image_path = draft.get("linkedin_image_path") or draft.get("image_path")

        # Artikel lesen
        with open(article_txt, "r", encoding="utf-8") as f:
            content = f.read()

        lines = content.strip().split("\n")
        title = "Ohne Titel"
        text = content

        if lines and lines[0].startswith("# "):
            title = lines[0].lstrip("# ").strip()
            text = "\n".join(lines[1:]).strip()

        articles_by_type[typ].append({
            "title": title,
            "text": text,
            "source_file": article_txt,
            "image_path": image_path,
        })

    # Pro Typ eine Campaign erstellen
    created_campaigns = []

    for typ, articles in articles_by_type.items():
        if not articles:
            continue

        tc = TYPE_CONFIG.get(typ)
        if not tc:
            continue

        platform = tc["platform"]
        brand_id = tc["brand_id"]

        print(f"\n--- {typ.upper()} -> {platform} ({len(articles)} Artikel) ---")

        try:
            campaign_id = _create_trend_campaign(
                typ=typ,
                platform=platform,
                brand_id=brand_id,
                articles=articles,
                trend_date=trend_date,
            )
            if campaign_id:
                created_campaigns.append(campaign_id)
        except Exception as e:
            print(f"  FEHLER bei {typ}: {e}")
            traceback.print_exc()

    # Status aktualisieren
    if created_campaigns:
        _update_status(status_file, "social_done",
                       sm_campaigns=created_campaigns)
        print(f"\n=== {len(created_campaigns)} SM-Campaigns erstellt ===")
    else:
        _update_status(status_file, "articles_failed",
                       error_message="Keine SM-Campaigns erstellt")
        print("\n=== FEHLER: Keine SM-Campaigns erstellt ===")


def _create_trend_campaign(typ: str, platform: str, brand_id: str,
                           articles: list, trend_date: str) -> str | None:
    """Erstellt eine SM-Campaign fuer einen Typ (privat/gewerbe).

    Returns:
        Campaign-ID oder None bei Fehler
    """
    date_str = trend_date.replace("-", "")
    brand = load_brand(brand_id)
    gen = CampaignGenerator()
    formatter = PlatformFormatter()

    # Campaign anlegen
    manager = CampaignManager()
    campaign_title = f"Trend {typ.title()} {date_str}"
    campaign = manager.create(campaign_title)
    campaign_id = campaign.campaign_id

    campaign.topic = {
        "title": campaign_title,
        "description": f"Social-Media-Posts aus Trend-Recherche ({typ})",
        "source": "trend",
    }
    campaign.status = "topic_defined"
    campaign._data["source"] = "trend"
    campaign._data["trend_type"] = typ
    campaign._data["trend_date"] = trend_date
    campaign.save()

    print(f"  Campaign: {campaign_id}")

    # Posts planen
    post_plans = []
    post_idx = 1

    for article in articles:
        title = article["title"]
        if typ == "gewerbe":
            # LinkedIn: Single-Image + Carousel
            post_plans.append({
                "index": post_idx,
                "title": title,
                "article": article,
                "format": "single_image",
                "platform": "linkedin",
            })
            post_idx += 1
            post_plans.append({
                "index": post_idx,
                "title": title,
                "article": article,
                "format": "carousel",
                "platform": "linkedin",
            })
            post_idx += 1
        else:
            # Instagram: Carousel (+ Story wird automatisch mitgeneriert)
            post_plans.append({
                "index": post_idx,
                "title": title,
                "article": article,
                "format": "carousel",
                "platform": "instagram",
            })
            post_idx += 1

    # Strategy speichern
    strategy = {
        "posts": [
            {
                "title": p["title"],
                "type": p["format"],
                "platform": p["platform"],
            }
            for p in post_plans
        ],
        "created_at": datetime.now().isoformat(),
    }
    campaign.save_strategy(strategy)
    campaign.save()

    # Posts generieren
    generated = 0

    for plan in post_plans:
        idx = plan["index"]
        title = plan["title"]
        article = plan["article"]
        fmt = plan["format"]
        plat = plan["platform"]

        post_name = f"post_{idx:02d}_{plat}_{fmt}"
        post_dir = Path(campaign.posts_folder) / post_name
        post_dir.mkdir(parents=True, exist_ok=True)

        print(f"  [{idx}/{len(post_plans)}] {title[:50]}... ({plat}/{fmt})")

        try:
            if fmt == "carousel":
                _generate_carousel(
                    article=article,
                    title=title,
                    brand=brand,
                    platform=plat,
                    output_dir=post_dir,
                    formatter=formatter,
                    gen=gen,
                )
            elif fmt == "single_image":
                _generate_single_image(
                    article=article,
                    title=title,
                    brand=brand,
                    platform=plat,
                    output_dir=post_dir,
                    formatter=formatter,
                    gen=gen,
                )
            generated += 1
        except Exception as e:
            print(f"    FEHLER: {e}")
            traceback.print_exc()

    # Campaign-Status
    if generated > 0:
        campaign.status = "pending_review"
    campaign.save()

    print(f"  -> {generated}/{len(post_plans)} Posts generiert")
    return campaign_id if generated > 0 else None


def _generate_carousel(article: dict, title: str, brand, platform: str,
                        output_dir: Path, formatter: PlatformFormatter,
                        gen: CampaignGenerator):
    """Generiert einen Carousel-Post (Instagram oder LinkedIn).

    Erstellt Slides, rendert Bilder und generiert Caption/First-Comment.
    Analog zu newsletter_pipeline._generate_carousel_post().
    """
    # Content via Claude generieren
    content = generate_carousel_content(
        topic=title,
        brand_config=brand,
        research_context=article["text"],
    )

    if not content or "slides" not in content:
        raise ValueError("Carousel-Content konnte nicht generiert werden")

    # Slides-JSON speichern
    with open(output_dir / "slides_content.json", "w", encoding="utf-8") as f:
        json.dump(content["slides"], f, ensure_ascii=False, indent=2)

    # Vollstaendigen Content speichern
    with open(output_dir / "carousel_content.json", "w", encoding="utf-8") as f:
        json.dump(content, f, ensure_ascii=False, indent=2)

    # Carousel-Bilder rendern (plattformspezifische Dimensionen aus Brand-Config)
    dimensions = brand.carousel.get("default_dimensions", "portrait")
    render_carousel(
        slides=content["slides"],
        dimensions=dimensions,
        brand_config=brand,
        output_dir=str(output_dir),
    )

    # Plattformspezifisch formatieren (Caption + First-Comment fuer Instagram)
    formatted = formatter.format_post(content, platform, brand_config=brand)

    # Text-Dateien speichern: caption.txt, first_comment.txt, post_info.yaml
    gen._save_text_files(formatted, str(output_dir), platform, post_type="carousel")

    # Lesbare Textdatei (texte.txt)
    gen._save_readable_texts(content, "carousel", str(output_dir), formatted)

    slide_count = len(list(output_dir.glob("*.png")))
    print(f"    -> {slide_count} Slides gerendert")


def _generate_single_image(article: dict, title: str, brand, platform: str,
                            output_dir: Path, formatter: PlatformFormatter,
                            gen: CampaignGenerator):
    """Generiert einen Single-Image-Post (LinkedIn).

    Kopiert das Gemini-Artikelbild als image.png und generiert
    LinkedIn-Storytelling-Caption. Analog zu newsletter_pipeline.
    """
    # Artikelbild kopieren (1080x1080 aus Trend-Publish-Schritt)
    if article.get("image_path") and os.path.exists(article["image_path"]):
        dst = output_dir / "image.png"
        shutil.copy2(article["image_path"], str(dst))
        print(f"    -> Artikelbild kopiert: image.png")
    else:
        print(f"    -> Kein Artikelbild gefunden, Post wird ohne Bild erstellt")

    # Caption generieren (LinkedIn-Storytelling)
    content = generate_single_image_content(
        topic=title,
        platform=platform,
        brand_config=brand,
        research_context=article["text"],
    )

    if not content:
        raise ValueError("Single-Image-Content konnte nicht generiert werden")

    # Content-JSON speichern
    with open(output_dir / "single_image_content.json", "w", encoding="utf-8") as f:
        json.dump(content, f, ensure_ascii=False, indent=2)

    # Plattformspezifisch formatieren
    formatted = formatter.format_post(content, platform, brand_config=brand)

    # Text-Dateien speichern: caption.txt, post_info.yaml
    gen._save_text_files(formatted, str(output_dir), platform, post_type="single_image")

    # Lesbare Textdatei (texte.txt)
    gen._save_readable_texts(content, "single_image", str(output_dir), formatted)

    print("    -> Single-Image-Post erstellt")


def _update_status(status_file: str, status: str, **extra):
    """Aktualisiert trend_status.yaml."""
    data = {}
    if os.path.exists(status_file):
        try:
            with open(status_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except Exception:
            pass

    data["status"] = status
    data["updated_at"] = datetime.now().isoformat()
    data.update(extra)

    os.makedirs(os.path.dirname(status_file), exist_ok=True)
    with open(status_file, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)
