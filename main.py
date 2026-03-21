"""
Social Media Automator - Hauptprogramm
=======================================

Überwacht Ordner auf neue Videos und Bild-Post-Inputs:
1. Videos: Generiert Titel, Beschreibung & Hashtags (via Claude AI)
2. Bild-Posts: Generiert komplette Carousel-Posts als PNG-Bilder
3. Plant Posts zur optimalen Zeit ein

Nutzung:
    python main.py                                      # Ordner-Überwachung starten
    python main.py --carousel "Thema"                   # Carousel (Default-Brand)
    python main.py --carousel "Thema" --brand cw_social # Carousel mit Brand
    python main.py --single-post                         # Interaktiven Einzelpost erstellen
    python main.py --single-post-headless --topic "X"   # Einzelpost headless erstellen
    python main.py --single-post-list                   # Alle Einzelposts anzeigen
    python main.py --campaign                           # Interaktive Kampagne starten
    python main.py --campaign-resume <ID>               # Kampagne fortsetzen
    python main.py --campaign-list                      # Alle Kampagnen anzeigen
    python main.py --linkedin-auth                      # LinkedIn-Authentifizierung
    python main.py --linkedin-publish <ID>              # LinkedIn-Posts veröffentlichen
    python main.py --linkedin-process-queue             # Geplante LinkedIn-Posts senden
    python main.py --instagram-auth                     # Instagram-Setup (Token + Account)
    python main.py --instagram-publish <ID>             # Instagram-Posts veröffentlichen (day_offset beachtet)
    python main.py --instagram-process-queue            # Geplante Instagram-Posts senden
    python main.py --instagram-process-stories          # Geplante Instagram-Stories senden
    python main.py --instagram-setup-cron               # Cron-Job für Queue-Verarbeitung einrichten
    python main.py --tiktok-auth                        # TikTok-Authentifizierung
    python main.py --tiktok-publish <ID>                # TikTok-Posts veröffentlichen
    python main.py --tiktok-process-queue               # Geplante TikTok-Posts senden
    python main.py --youtube-auth                       # YouTube-Authentifizierung
    python main.py --youtube-publish <ID>               # YouTube Shorts veröffentlichen
    python main.py --youtube-process-queue              # Geplante YouTube Shorts senden

Beende mit Strg+C.
"""

import argparse
import json
import os
import sys
from datetime import datetime

from social.brand_config import load_brand, list_brands
from social.content_generator import generate_metadata, generate_carousel_content
from social.file_watcher import start_watching
from social.image_generator import render_carousel
from social.scheduler import schedule_post
from config import WATCH_FOLDER, IMAGE_POSTS_FOLDER


# Plattformen für Video-Posts
TARGET_PLATFORMS = ["instagram", "youtube", "tiktok"]

# Hier werden geplante Posts gespeichert
SCHEDULED_POSTS_FILE = "scheduled_posts.json"


def load_scheduled_posts() -> list:
    """Lädt die Liste der geplanten Posts aus der JSON-Datei."""
    if os.path.exists(SCHEDULED_POSTS_FILE):
        with open(SCHEDULED_POSTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def save_scheduled_posts(posts: list):
    """Speichert die Liste der geplanten Posts."""
    with open(SCHEDULED_POSTS_FILE, "w", encoding="utf-8") as f:
        json.dump(posts, f, ensure_ascii=False, indent=2)


def process_new_video(video_path: str):
    """
    Wird aufgerufen, wenn ein neues Video erkannt wird.
    Generiert Metadaten und plant Posts ein.
    """
    filename = os.path.basename(video_path)
    print(f"\n{'='*60}")
    print(f"  Verarbeite Video: {filename}")
    print(f"{'='*60}\n")

    description_hint = os.path.splitext(filename)[0].replace("-", " ").replace("_", " ")

    txt_file = os.path.splitext(video_path)[0] + ".txt"
    if os.path.exists(txt_file):
        with open(txt_file, "r", encoding="utf-8") as f:
            description_hint = f.read().strip()
        print(f"  Beschreibung aus Datei geladen: {txt_file}\n")

    all_posts = load_scheduled_posts()

    for platform in TARGET_PLATFORMS:
        print(f"  Generiere Metadaten für {platform}...")

        try:
            metadata = generate_metadata(
                video_description=description_hint,
                platform=platform,
            )

            print(f"    Titel: {metadata['title']}")

            post_data = {
                "content_type": "video",
                "video_path": video_path,
                "created_at": datetime.now().isoformat(),
                **metadata,
            }

            scheduled = schedule_post(platform, post_data)
            all_posts.append(scheduled)

        except Exception as e:
            print(f"    Fehler bei {platform}: {e}")

    save_scheduled_posts(all_posts)
    print(f"\n  {len(TARGET_PLATFORMS)} Video-Posts geplant und gespeichert.\n")


def parse_image_post_input(file_path: str) -> dict:
    """
    Liest eine Bild-Post-Eingabedatei.

    Unterstütztes Format (.txt):
        TYPE: info_card | carousel
        TOPIC: Thema des Posts
        DIMENSIONS: square | portrait | story
        BRAND: cw_social | cw_linkedin (optional)

    Returns:
        Dictionary mit den geparsten Feldern.
    """
    result = {}

    if file_path.endswith(".json"):
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)

    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if ":" in line:
                key, value = line.split(":", 1)
                result[key.strip().lower()] = value.strip()

    return result


def process_new_image_post(input_path: str, brand_config=None):
    """
    Wird aufgerufen, wenn eine neue Bild-Post-Eingabedatei erkannt wird.
    Generiert einen Carousel-Post und plant ihn ein.
    """
    if brand_config is None:
        brand_config = load_brand()

    filename = os.path.basename(input_path)
    print(f"\n{'='*60}")
    print(f"  Verarbeite Bild-Post: {filename}")
    print(f"  Brand: {brand_config.display_name}")
    print(f"{'='*60}\n")

    post_config = parse_image_post_input(input_path)
    topic = post_config.get("topic", "")
    dimensions = post_config.get("dimensions",
                                 brand_config.carousel.get("default_dimensions", "portrait"))

    # Brand aus Eingabedatei überschreiben, falls angegeben
    if post_config.get("brand"):
        brand_config = load_brand(post_config["brand"])

    if not topic:
        print("  Fehler: Kein TOPIC in der Eingabedatei gefunden.")
        return

    # Content via Claude generieren
    print(f"  Generiere Carousel-Inhalte via Claude AI...")
    print(f"  Thema: {topic}\n")

    try:
        carousel_data = generate_carousel_content(topic, brand_config=brand_config)
    except Exception as e:
        print(f"  Fehler bei Content-Generierung: {e}")
        return

    # Carousel rendern
    print(f"  Rendere {len(carousel_data['slides'])} Slides ({dimensions})...\n")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_topic = "".join(c if c.isalnum() or c in "-_ " else "" for c in topic)[:40].strip()
    output_prefix = f"{safe_topic}_{timestamp}".replace(" ", "_")

    image_paths = render_carousel(
        slides=carousel_data["slides"],
        dimensions=dimensions,
        output_prefix=output_prefix,
        brand_config=brand_config,
    )

    # Post planen
    all_posts = load_scheduled_posts()

    post_data = {
        "content_type": "carousel",
        "brand": brand_config.brand_id,
        "image_paths": image_paths,
        "post_type": "carousel",
        "created_at": datetime.now().isoformat(),
        "title": topic,
        "description": carousel_data.get("caption", ""),
        "hashtags": carousel_data.get("hashtags", ""),
    }

    # Für jede Plattform der Brand einen Post planen
    for platform in brand_config.platforms:
        scheduled = schedule_post(platform, post_data,
                                  posting_times=brand_config.posting_times)
        all_posts.append(scheduled)

    save_scheduled_posts(all_posts)
    print(f"\n  Carousel-Post geplant und gespeichert!")
    print(f"  {len(image_paths)} Slides in: {os.path.dirname(image_paths[0])}")
    print(f"  Caption und Hashtags in: {SCHEDULED_POSTS_FILE}\n")


def generate_single_carousel(topic: str, dimensions: str = None,
                              brand_config=None):
    """Generiert einen einzelnen Carousel-Post direkt über CLI."""
    if brand_config is None:
        brand_config = load_brand()

    if dimensions is None:
        dimensions = brand_config.carousel.get("default_dimensions", "portrait")

    print(f"\n{'='*60}")
    print(f"  Carousel-Generierung")
    print(f"  Brand: {brand_config.display_name}")
    print(f"  Thema: {topic}")
    print(f"{'='*60}\n")

    print("  Generiere Inhalte via Claude AI...")
    carousel_data = generate_carousel_content(topic, brand_config=brand_config)

    print(f"  Rendere {len(carousel_data['slides'])} Slides...\n")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_topic = "".join(c if c.isalnum() or c in "-_ " else "" for c in topic)[:40].strip()
    output_prefix = f"{safe_topic}_{timestamp}".replace(" ", "_")

    image_paths = render_carousel(
        slides=carousel_data["slides"],
        dimensions=dimensions,
        output_prefix=output_prefix,
        brand_config=brand_config,
    )

    print(f"\n  Fertig! {len(image_paths)} Slides generiert.")
    print(f"  Ordner: {os.path.dirname(image_paths[0])}")
    print(f"\n  Caption:\n  {carousel_data.get('caption', '')[:200]}...")
    print(f"\n  Hashtags:\n  {carousel_data.get('hashtags', '')[:200]}...")


def _re_render_post(post_dir: str, brand_override: str = None, theme_sequence: str = None):
    """Rendert Bilder eines Posts neu (Carousel oder Single-Image)."""
    import yaml as _yaml
    post_path = os.path.realpath(post_dir)

    # Brand aus post_info.yaml ermitteln
    info_file = os.path.join(post_path, "post_info.yaml")
    info = {}
    brand_id = brand_override
    if not brand_id and os.path.exists(info_file):
        with open(info_file, "r", encoding="utf-8") as f:
            info = _yaml.safe_load(f) or {}
        brand_id = info.get("brand")
        if not brand_id:
            dirname = os.path.basename(post_path)
            if "linkedin" in dirname:
                brand_id = "cw_linkedin"
            else:
                brand_id = "cw_social"

    brand = load_brand(brand_id)

    # Theme-Sequenz setzen (wenn angegeben)
    if theme_sequence:
        brand.set_selected_sequence(theme_sequence)
        print(f"Farbsequenz gesetzt: {theme_sequence}")

    # Reel-Cover?
    reel_cover_file = os.path.join(post_path, "reel_cover_content.json")
    if os.path.exists(reel_cover_file):
        _re_render_reel_cover(post_path, reel_cover_file, brand, brand_id)
        return

    # Single-Image-Post?
    single_file = os.path.join(post_path, "single_image_content.json")
    if os.path.exists(single_file):
        _re_render_single_image(post_path, single_file, brand)
        return

    # Carousel-Post
    carousel_file = os.path.join(post_path, "carousel_content.json")
    slides_file = os.path.join(post_path, "slides_content.json")

    slides = None
    if os.path.exists(carousel_file):
        with open(carousel_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        slides = data.get("slides", data) if isinstance(data, dict) else data
    elif os.path.exists(slides_file):
        with open(slides_file, "r", encoding="utf-8") as f:
            slides = json.load(f)

    if not slides:
        print(f"Fehler: Keine Slide-Daten gefunden in {post_path}")
        return

    # Theme-Sequenz in Slides injizieren
    seq_id = brand.get_selected_sequence_id()
    if seq_id:
        seq = brand.get_sequence(seq_id)
        if seq and "slides" in seq:
            theme_names = seq["slides"]
            for i, slide in enumerate(slides):
                if i < len(theme_names):
                    content = slide.get("content", slide)
                    content["theme"] = theme_names[i]
            print(f"Farbsequenz '{seq_id}': {' → '.join(theme_names)}")

    dimensions = brand.carousel.get("default_dimensions", "portrait")
    print(f"Re-Render: {len(slides)} Slides mit Brand '{brand_id}' ({dimensions})")
    render_carousel(
        slides=slides,
        dimensions=dimensions,
        brand_config=brand,
        output_dir=post_path,
    )
    print("Fertig - Bilder aktualisiert.")


def _re_render_reel_cover(post_path: str, cover_file: str, brand, brand_id: str):
    """Rendert ein Reel-Cover neu aus reel_cover_content.json."""
    from image_generator import render_slide

    with open(cover_file, "r", encoding="utf-8") as f:
        content = json.load(f)

    dimensions = brand.carousel.get("default_dimensions", "portrait")
    cover_path = os.path.join(post_path, "reel_cover.png")

    print(f"Re-Render: Reel-Cover mit Brand '{brand_id}' ({dimensions})")
    render_slide(
        template_name="cover",
        content=content,
        dimensions=dimensions,
        output_path=cover_path,
        brand_config=brand,
    )
    print("Fertig - Reel-Cover aktualisiert.")


def _re_render_single_image(post_path: str, content_file: str, brand):
    """Rendert ein Single-Image-Post neu aus single_image_content.json."""
    from image_generator import render_slide

    with open(content_file, "r", encoding="utf-8") as f:
        content = json.load(f)

    image_type = content.get("image_type", "infographic")
    image_path = os.path.join(post_path, "image.png")

    if image_type == "infographic" and content.get("infographic"):
        infographic_data = content["infographic"]
        colors = brand.colors
        bg_style = infographic_data.get("bg_style", "dark")

        if bg_style == "dark":
            bg_color = colors.get("primary", "#1a5fa6")
            text_color = colors.get("text_light", "#ffffff")
        else:
            bg_color = colors.get("secondary", "#d4eaf7")
            text_color = colors.get("text_dark", "#1a3d6e")

        template_content = {
            "bg_color": bg_color,
            "text_color": text_color,
            "accent_color": colors.get("accent", "#f0901e"),
            "headline": infographic_data.get("headline", []),
            "facts": infographic_data.get("facts", []),
            "stat_callout": infographic_data.get("stat_callout"),
            "footer_text": infographic_data.get("footer_text", ""),
            "bg_decoration": infographic_data.get("bg_decoration", ""),
        }

        if brand.mascot.get("enabled"):
            template_content["comic"] = infographic_data.get("comic")

        dimensions = brand.carousel.get("default_dimensions", "portrait")

        print(f"Re-Render: Single-Image (infographic) mit Brand '{brand.brand_id}' ({dimensions})")
        render_slide(
            template_name="infographic",
            content=template_content,
            dimensions=dimensions,
            output_path=image_path,
            brand_config=brand,
        )
        print("Fertig - image.png aktualisiert.")
    elif image_type == "photo":
        print("Hinweis: Photo-Posts koennen nicht neu gerendert werden (Gemini-generiert).")
    else:
        print(f"Fehler: Unbekannter image_type '{image_type}' in {content_file}")


def _check_archive(manager):
    """Prüft ob abgeschlossene Kampagnen archiviert werden können."""
    archived = manager.archive_finished()
    if archived:
        print(f"\n  📦 {len(archived)} Kampagne(n) archiviert:")
        for a in archived:
            print(f"     {a}")


def _linkedin_publish_campaign(campaign_id: str):
    """Veröffentlicht alle LinkedIn-Posts einer Kampagne sofort."""
    from campaign_manager import CampaignManager
    from linkedin_auth import check_token
    from linkedin_scheduler import LinkedInScheduler

    if not check_token():
        print("\n  ❌ LinkedIn nicht verbunden.")
        print("  Führe zuerst aus: python main.py --linkedin-auth\n")
        return

    manager = CampaignManager()
    try:
        campaign = manager.load(campaign_id)
    except FileNotFoundError:
        print(f"\n  ❌ Kampagne nicht gefunden: {campaign_id}")
        print("  Verfügbare Kampagnen: python main.py --campaign-list\n")
        return

    if campaign.platform != "linkedin":
        print(f"\n  ❌ Diese Kampagne ist für {campaign.platform}, nicht LinkedIn.\n")
        return

    strategy = campaign.strategy
    posts = strategy.get("posts", [])
    publishable = [
        (i, p) for i, p in enumerate(posts)
        if p.get("status") == "generated" and p.get("output_dir")
    ]

    if not publishable:
        print("\n  Keine veröffentlichbaren Posts gefunden.\n")
        return

    scheduler = LinkedInScheduler()
    print(f"\n  Veröffentliche {len(publishable)} Posts auf LinkedIn...\n")

    import time
    for idx, (i, post) in enumerate(publishable, 1):
        post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
        post_type = post.get("type", "")

        print(f"  [{idx}/{len(publishable)}] {post.get('topic_angle', '?')}...")
        try:
            result = scheduler.publish_now(post_dir, post_type)
            post["linkedin_published"] = True
            post["linkedin_post_urn"] = result.get("post_urn", "")
            print(f"  ✅ Veröffentlicht!")
        except Exception as e:
            print(f"  ❌ Fehler: {e}")

        if idx < len(publishable):
            print("  Warte 5 Sekunden...")
            time.sleep(5)

    campaign.save_strategy(strategy)
    campaign.save()
    _check_archive(manager)
    print(f"\n  Fertig!\n")


def _youtube_publish_campaign(campaign_id: str):
    """Veröffentlicht alle Posts einer Kampagne als YouTube Shorts."""
    from campaign_manager import CampaignManager
    from youtube_auth import check_token
    from youtube_scheduler import YouTubeScheduler

    if not check_token():
        print("\n  ❌ YouTube nicht verbunden.")
        print("  Führe zuerst aus: python main.py --youtube-auth\n")
        return

    manager = CampaignManager()
    try:
        campaign = manager.load(campaign_id)
    except FileNotFoundError:
        print(f"\n  ❌ Kampagne nicht gefunden: {campaign_id}")
        print("  Verfügbare Kampagnen: python main.py --campaign-list\n")
        return

    strategy = campaign.strategy
    posts = strategy.get("posts", [])
    publishable = [
        (i, p) for i, p in enumerate(posts)
        if p.get("status") == "generated" and p.get("output_dir")
    ]

    if not publishable:
        print("\n  Keine veröffentlichbaren Posts gefunden.\n")
        return

    scheduler = YouTubeScheduler()
    print(f"\n  Veröffentliche {len(publishable)} Posts als YouTube Shorts...\n")

    import time
    for idx, (i, post) in enumerate(publishable, 1):
        post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])

        print(f"  [{idx}/{len(publishable)}] {post.get('topic_angle', '?')}...")
        try:
            result = scheduler.publish_now(post_dir)
            post["youtube_published"] = True
            post["youtube_video_id"] = result.get("video_id", "")
            print(f"  ✅ Veröffentlicht!")
        except Exception as e:
            print(f"  ❌ Fehler: {e}")

        if idx < len(publishable):
            print("  Warte 10 Sekunden...")
            time.sleep(10)

    campaign.save_strategy(strategy)
    campaign.save()
    _check_archive(manager)
    print(f"\n  Fertig!\n")


def _youtube_process_queue():
    """Verarbeitet alle fälligen Posts aus der YouTube-Queue."""
    from youtube_auth import check_token
    from youtube_scheduler import YouTubeScheduler

    if not check_token():
        print("\n  ❌ YouTube nicht verbunden.")
        print("  Führe zuerst aus: python main.py --youtube-auth\n")
        return

    scheduler = YouTubeScheduler()

    queue = scheduler.get_queue()
    scheduled = [e for e in queue if e.get("status") == "scheduled"]
    pending = scheduler.get_pending()

    print(f"\n  YouTube-Queue: {len(scheduled)} geplant, {len(pending)} fällig\n")

    if not pending:
        print("  Keine fälligen Posts.\n")
        if scheduled:
            print("  Nächste geplante Posts:")
            for e in scheduled[:3]:
                print(f"    {e.get('scheduled_at', '?')} - {os.path.basename(e.get('post_dir', '?'))}")
            print()
        return

    results = scheduler.process_queue()

    success = sum(1 for r in results if r.get("success"))
    failed = sum(1 for r in results if not r.get("success"))

    print(f"\n  Ergebnis: {success} veröffentlicht, {failed} fehlgeschlagen\n")


def _tiktok_publish_campaign(campaign_id: str):
    """Veröffentlicht alle TikTok-Posts einer Kampagne sofort."""
    from campaign_manager import CampaignManager
    from tiktok_auth import check_token
    from tiktok_scheduler import TikTokScheduler

    if not check_token():
        print("\n  ❌ TikTok nicht verbunden.")
        print("  Führe zuerst aus: python main.py --tiktok-auth\n")
        return

    manager = CampaignManager()
    try:
        campaign = manager.load(campaign_id)
    except FileNotFoundError:
        print(f"\n  ❌ Kampagne nicht gefunden: {campaign_id}")
        print("  Verfügbare Kampagnen: python main.py --campaign-list\n")
        return

    strategy = campaign.strategy
    posts = strategy.get("posts", [])
    publishable = [
        (i, p) for i, p in enumerate(posts)
        if p.get("status") == "generated" and p.get("output_dir")
    ]

    if not publishable:
        print("\n  Keine veröffentlichbaren Posts gefunden.\n")
        return

    scheduler = TikTokScheduler()
    print(f"\n  Veröffentliche {len(publishable)} Posts auf TikTok...\n")

    import time
    for idx, (i, post) in enumerate(publishable, 1):
        post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
        post_type = post.get("type", "")

        print(f"  [{idx}/{len(publishable)}] {post.get('topic_angle', '?')}...")
        try:
            result = scheduler.publish_now(post_dir, post_type)
            post["tiktok_published"] = True
            print(f"  ✅ Veröffentlicht!")
        except Exception as e:
            print(f"  ❌ Fehler: {e}")

        if idx < len(publishable):
            print("  Warte 15 Sekunden...")
            time.sleep(15)

    campaign.save_strategy(strategy)
    campaign.save()
    _check_archive(manager)
    print(f"\n  Fertig!\n")


def _tiktok_process_queue():
    """Verarbeitet alle fälligen Posts aus der TikTok-Queue."""
    from tiktok_auth import check_token
    from tiktok_scheduler import TikTokScheduler

    if not check_token():
        print("\n  ❌ TikTok nicht verbunden.")
        print("  Führe zuerst aus: python main.py --tiktok-auth\n")
        return

    scheduler = TikTokScheduler()

    queue = scheduler.get_queue()
    scheduled = [e for e in queue if e.get("status") == "scheduled"]
    pending = scheduler.get_pending()

    print(f"\n  TikTok-Queue: {len(scheduled)} geplant, {len(pending)} fällig\n")

    if not pending:
        print("  Keine fälligen Posts.\n")
        if scheduled:
            print("  Nächste geplante Posts:")
            for e in scheduled[:3]:
                print(f"    {e.get('scheduled_at', '?')} - {os.path.basename(e.get('post_dir', '?'))}")
            print()
        return

    results = scheduler.process_queue()

    success = sum(1 for r in results if r.get("success"))
    failed = sum(1 for r in results if not r.get("success"))

    print(f"\n  Ergebnis: {success} veröffentlicht, {failed} fehlgeschlagen\n")


def _instagram_publish_campaign(campaign_id: str):
    """
    Veröffentlicht Instagram-Posts einer Kampagne zeitversetzt.

    Posts mit day_offset=0 werden sofort veröffentlicht.
    Posts mit day_offset>0 werden in die Queue eingereiht und
    über --instagram-process-queue zum richtigen Zeitpunkt gesendet.
    """
    from datetime import datetime, timedelta

    from brand_config import load_brand
    from campaign_manager import CampaignManager
    from instagram_auth import check_token
    from instagram_scheduler import InstagramScheduler

    if not check_token():
        print("\n  ❌ Instagram nicht verbunden.")
        print("  Führe zuerst aus: python main.py --instagram-auth\n")
        return

    manager = CampaignManager()
    try:
        campaign = manager.load(campaign_id)
    except FileNotFoundError:
        print(f"\n  ❌ Kampagne nicht gefunden: {campaign_id}")
        print("  Verfügbare Kampagnen: python main.py --campaign-list\n")
        return

    if campaign.platform != "instagram":
        print(f"\n  ❌ Diese Kampagne ist für {campaign.platform}, nicht Instagram.\n")
        return

    strategy = campaign.strategy
    posts = strategy.get("posts", [])
    publishable = [
        (i, p) for i, p in enumerate(posts)
        if p.get("status") == "generated" and p.get("output_dir")
    ]

    if not publishable:
        print("\n  Keine veröffentlichbaren Posts gefunden.\n")
        return

    # Posting-Zeiten aus Brand-Config laden
    brand_id = posts[0].get("brand", "cw_social") if posts else "cw_social"
    brand = load_brand(brand_id)
    posting_times_cfg = brand.posting_times.get("instagram", ["08:00", "12:00", "19:00"])

    # Posts aufteilen: sofort (day_offset=0) vs. geplant (day_offset>0)
    immediate_posts = [(i, p) for i, p in publishable if p.get("day_offset", 0) == 0]
    scheduled_posts = [(i, p) for i, p in publishable if p.get("day_offset", 0) > 0]

    scheduler = InstagramScheduler()
    today = datetime.now().replace(second=0, microsecond=0)

    # ── Sofortige Posts veröffentlichen ──
    if immediate_posts:
        print(f"\n  Veröffentliche {len(immediate_posts)} Post(s) sofort...\n")

        import time
        for idx, (i, post) in enumerate(immediate_posts, 1):
            post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            post_type = post.get("type", "")

            print(f"  [{idx}/{len(immediate_posts)}] {post.get('topic_angle', '?')}...")
            try:
                result = scheduler.publish_now(post_dir, post_type, post_story=True)
                post["instagram_published"] = True
                post["instagram_media_id"] = result.get("media_id", "")
                print(f"  ✅ Veröffentlicht!")
            except Exception as e:
                print(f"  ❌ Fehler: {e}")

            if idx < len(immediate_posts):
                print("  Warte 10 Sekunden...")
                time.sleep(10)

    # ── Geplante Posts in Queue einreihen ──
    if scheduled_posts:
        print(f"\n  Plane {len(scheduled_posts)} Post(s) zeitversetzt ein...\n")

        for i, post in scheduled_posts:
            post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            post_type = post.get("type", "")
            day_offset = post.get("day_offset", 0)

            # Posting-Zeit: rotiere durch die verfügbaren Zeiten
            time_str = posting_times_cfg[i % len(posting_times_cfg)]
            hour, minute = map(int, time_str.split(":"))

            scheduled_at = (today + timedelta(days=day_offset)).replace(
                hour=hour, minute=minute
            )

            # Post in Queue einreihen
            scheduler.add_to_queue(
                campaign_id=campaign_id,
                post_index=i,
                post_dir=post_dir,
                post_type=post_type,
                scheduled_at=scheduled_at,
            )

            # Story ebenfalls einreihen
            story_path = scheduler._get_story_image(post_dir, post_type)
            if story_path:
                scheduler.add_story_to_queue(
                    campaign_id=campaign_id,
                    post_index=i,
                    story_path=story_path,
                    scheduled_at=scheduled_at + timedelta(minutes=5),
                )

            post["instagram_scheduled"] = scheduled_at.isoformat()
            print(f"  📅 {scheduled_at.strftime('%d.%m.%Y %H:%M')} - {post.get('topic_angle', '?')}")

        print(f"\n  Starte die Queue-Verarbeitung regelmäßig mit:")
        print(f"    python main.py --instagram-process-queue")
        print(f"    python main.py --instagram-process-stories")
        print(f"\n  Oder richte einen Cron-Job ein:")
        print(f"    python main.py --instagram-setup-cron\n")

    campaign.save_strategy(strategy)
    campaign.save()
    _check_archive(manager)

    if immediate_posts and not scheduled_posts:
        print(f"\n  Fertig! Alle {len(immediate_posts)} Posts veröffentlicht.\n")
    elif immediate_posts and scheduled_posts:
        print(f"\n  Fertig! {len(immediate_posts)} sofort, {len(scheduled_posts)} geplant.\n")
    else:
        print(f"\n  Fertig! {len(scheduled_posts)} Posts geplant.\n")


def _instagram_process_queue():
    """Verarbeitet alle fälligen Posts aus der Instagram-Queue."""
    from instagram_auth import check_token
    from instagram_scheduler import InstagramScheduler

    if not check_token():
        print("\n  ❌ Instagram nicht verbunden.")
        print("  Führe zuerst aus: python main.py --instagram-auth\n")
        return

    scheduler = InstagramScheduler()

    # Übersicht anzeigen
    queue = scheduler.get_queue()
    scheduled = [e for e in queue if e.get("status") == "scheduled"]
    pending = scheduler.get_pending()

    print(f"\n  Instagram-Queue: {len(scheduled)} geplant, {len(pending)} fällig\n")

    if not pending:
        print("  Keine fälligen Posts.\n")
        if scheduled:
            print("  Nächste geplante Posts:")
            for e in scheduled[:3]:
                print(f"    {e.get('scheduled_at', '?')} - {os.path.basename(e.get('post_dir', '?'))}")
            print()
        return

    results = scheduler.process_queue()

    success = sum(1 for r in results if r.get("success"))
    failed = sum(1 for r in results if not r.get("success"))

    print(f"\n  Ergebnis: {success} veröffentlicht, {failed} fehlgeschlagen\n")


def _instagram_process_stories():
    """Verarbeitet alle fälligen Stories aus der Instagram-Story-Queue."""
    from instagram_auth import check_token
    from instagram_scheduler import InstagramScheduler

    if not check_token():
        print("\n  ❌ Instagram nicht verbunden.")
        print("  Führe zuerst aus: python main.py --instagram-auth\n")
        return

    scheduler = InstagramScheduler()

    # Übersicht anzeigen
    queue = scheduler.get_story_queue()
    scheduled = [e for e in queue if e.get("status") == "scheduled"]
    pending = scheduler.get_pending_stories()

    print(f"\n  Instagram-Story-Queue: {len(scheduled)} geplant, {len(pending)} fällig\n")

    if not pending:
        print("  Keine fälligen Stories.\n")
        if scheduled:
            print("  Nächste geplante Stories:")
            for e in scheduled[:5]:
                print(f"    {e.get('scheduled_at', '?')} - {os.path.basename(e.get('story_path', '?'))}")
            print()
        return

    results = scheduler.process_story_queue()

    success = sum(1 for r in results if r.get("success"))
    failed = sum(1 for r in results if not r.get("success"))

    print(f"\n  Ergebnis: {success} Stories veröffentlicht, {failed} fehlgeschlagen\n")


def _instagram_setup_cron():
    """Richtet einen Cron-Job ein, der stündlich die Instagram-Queue verarbeitet."""
    import subprocess
    import sys

    python_path = sys.executable
    script_path = os.path.abspath(__file__)

    cron_line_queue = f"0 * * * * cd \"{os.path.dirname(script_path)}\" && \"{python_path}\" \"{script_path}\" --instagram-process-queue >> /tmp/instagram_queue.log 2>&1"
    cron_line_stories = f"5 * * * * cd \"{os.path.dirname(script_path)}\" && \"{python_path}\" \"{script_path}\" --instagram-process-stories >> /tmp/instagram_stories.log 2>&1"

    print("\n  Folgende Cron-Einträge werden hinzugefügt:\n")
    print(f"  {cron_line_queue}")
    print(f"  {cron_line_stories}")
    print()

    answer = input("  Einrichten? (j/n): ").strip().lower()
    if answer != "j":
        print("  Abgebrochen.\n")
        return

    # Bestehende Crontab lesen
    try:
        result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        existing = result.stdout if result.returncode == 0 else ""
    except Exception:
        existing = ""

    # Alte Einträge für dieses Skript entfernen
    lines = [
        line for line in existing.splitlines()
        if "instagram-process-queue" not in line
        and "instagram-process-stories" not in line
    ]

    # Neue Einträge anfügen
    lines.append(cron_line_queue)
    lines.append(cron_line_stories)
    new_crontab = "\n".join(lines) + "\n"

    # Crontab setzen
    proc = subprocess.run(
        ["crontab", "-"],
        input=new_crontab,
        capture_output=True,
        text=True,
    )

    if proc.returncode == 0:
        print("  ✅ Cron-Jobs eingerichtet! Queue wird stündlich verarbeitet.")
        print("  Logs: /tmp/instagram_queue.log und /tmp/instagram_stories.log\n")
    else:
        print(f"  ❌ Fehler beim Einrichten: {proc.stderr}\n")


def _linkedin_process_queue():
    """Verarbeitet alle fälligen Posts aus der LinkedIn-Queue."""
    from linkedin_auth import check_token
    from linkedin_scheduler import LinkedInScheduler

    if not check_token():
        print("\n  ❌ LinkedIn nicht verbunden.")
        print("  Führe zuerst aus: python main.py --linkedin-auth\n")
        return

    scheduler = LinkedInScheduler()

    # Übersicht anzeigen
    queue = scheduler.get_queue()
    scheduled = [e for e in queue if e.get("status") == "scheduled"]
    pending = scheduler.get_pending()

    print(f"\n  LinkedIn-Queue: {len(scheduled)} geplant, {len(pending)} fällig\n")

    if not pending:
        print("  Keine fälligen Posts.\n")
        if scheduled:
            print("  Nächste geplante Posts:")
            for e in scheduled[:3]:
                print(f"    {e.get('scheduled_at', '?')} - {os.path.basename(e.get('post_dir', '?'))}")
            print()
        return

    results = scheduler.process_queue()

    success = sum(1 for r in results if r.get("success"))
    failed = sum(1 for r in results if not r.get("success"))

    print(f"\n  Ergebnis: {success} veröffentlicht, {failed} fehlgeschlagen\n")


def main():
    parser = argparse.ArgumentParser(description="Social Media Automator")
    parser.add_argument("--carousel", type=str, help="Carousel-Post zu einem Thema generieren")
    parser.add_argument("--dimensions", type=str, default=None,
                        choices=["square", "portrait", "story"],
                        help="Bild-Format (default: aus Brand-Config)")
    parser.add_argument("--brand", type=str, default=None,
                        help=f"Brand-Linie (verfügbar: {', '.join(list_brands())})")
    parser.add_argument("--campaign", action="store_true",
                        help="Interaktive Kampagnen-Erstellung starten")
    parser.add_argument("--campaign-resume", type=str, metavar="ID",
                        help="Bestehende Kampagne fortsetzen")
    parser.add_argument("--campaign-list", action="store_true",
                        help="Alle Kampagnen anzeigen")
    parser.add_argument("--campaign-headless", action="store_true",
                        help="Kampagne ohne interaktive Eingaben erstellen (für Dashboard/CI)")
    parser.add_argument("--topic", type=str, default=None,
                        help="Kampagnen-Thema (required mit --campaign-headless)")
    parser.add_argument("--platform", type=str, default="instagram",
                        choices=["instagram", "linkedin"],
                        help="Plattform (default: instagram)")
    parser.add_argument("--num-posts", type=int, default=4,
                        help="Anzahl Posts (default: 4, nur mit --campaign-headless)")
    parser.add_argument("--no-research", action="store_true",
                        help="Recherche-Phase überspringen (nur mit --campaign-headless)")
    parser.add_argument("--newsletter-headless", type=str, metavar="DIR",
                        help="Newsletter-Pipeline: Social-Media-Posts aus Newsletter-Texten generieren")
    parser.add_argument("--trend-pipeline", action="store_true",
                        help="Trend-Research-Pipeline: Recherche + Ideenfindung starten")
    parser.add_argument("--trend-articles", type=str, metavar="DATE",
                        help="Trend-Artikel schreiben (ohne WP-Upload, mit Review-Pause)")
    parser.add_argument("--trend-write-articles", type=str, metavar="DATE",
                        help="Trend-Artikel schreiben (ohne WP-Upload)")
    parser.add_argument("--trend-publish-articles", type=str, metavar="DATE",
                        help="Genehmigte Trend-Artikel als WP-Drafts veroeffentlichen")
    parser.add_argument("--trend-social", type=str, metavar="DATE",
                        help="Trend-Social-Media-Posts generieren fuer ein bestimmtes Datum")
    parser.add_argument("--web-search", action="store_true",
                        help="Web-Recherche bei Kampagnen aktivieren")
    parser.add_argument("--linkedin-auth", action="store_true",
                        help="LinkedIn-Authentifizierung durchführen")
    parser.add_argument("--linkedin-publish", type=str, metavar="ID",
                        help="LinkedIn-Posts einer Kampagne veröffentlichen")
    parser.add_argument("--linkedin-process-queue", action="store_true",
                        help="Geplante LinkedIn-Posts aus der Queue senden")
    parser.add_argument("--instagram-auth", action="store_true",
                        help="Instagram-Setup (Token validieren, Account ermitteln)")
    parser.add_argument("--instagram-publish", type=str, metavar="ID",
                        help="Instagram-Posts einer Kampagne veröffentlichen")
    parser.add_argument("--instagram-process-queue", action="store_true",
                        help="Geplante Instagram-Posts aus der Queue senden")
    parser.add_argument("--instagram-process-stories", action="store_true",
                        help="Geplante Instagram-Stories aus der Queue senden")
    parser.add_argument("--instagram-setup-cron", action="store_true",
                        help="Cron-Job für automatisches Queue-Processing einrichten")
    parser.add_argument("--tiktok-auth", action="store_true",
                        help="TikTok-Authentifizierung durchführen")
    parser.add_argument("--tiktok-publish", type=str, metavar="ID",
                        help="TikTok-Posts einer Kampagne veröffentlichen")
    parser.add_argument("--tiktok-process-queue", action="store_true",
                        help="Geplante TikTok-Posts aus der Queue senden")
    parser.add_argument("--youtube-auth", action="store_true",
                        help="YouTube-Authentifizierung durchführen")
    parser.add_argument("--youtube-publish", type=str, metavar="ID",
                        help="YouTube Shorts einer Kampagne veröffentlichen")
    parser.add_argument("--youtube-process-queue", action="store_true",
                        help="Geplante YouTube Shorts aus der Queue senden")
    parser.add_argument("--re-render", type=str, metavar="POST_DIR",
                        help="Carousel-Bilder eines Posts neu rendern (absoluter Pfad)")
    parser.add_argument("--theme-sequence", type=str, metavar="SEQUENCE_ID",
                        help="Farbsequenz-ID für Re-Render (z.B. klassisch, orange_pop)")
    parser.add_argument("--single-post", action="store_true",
                        help="Interaktiven Einzelpost erstellen (ohne Kampagne)")
    parser.add_argument("--single-post-headless", action="store_true",
                        help="Einzelpost ohne interaktive Eingaben erstellen (für Dashboard)")
    parser.add_argument("--single-post-list", action="store_true",
                        help="Alle Einzelposts anzeigen")
    parser.add_argument("--post-type", type=str, default="single_image",
                        choices=["single_image", "carousel", "reel_concept"],
                        help="Post-Typ (nur mit --single-post-headless)")
    parser.add_argument("--extra-info", type=str, default=None,
                        help="Zusaetzliche Infos fuer Content-Generierung (nur mit --single-post-headless)")
    args = parser.parse_args()

    # LinkedIn-Modi
    if args.linkedin_auth:
        from linkedin_auth import run_oauth_flow
        run_oauth_flow()
        return

    if args.linkedin_publish:
        _linkedin_publish_campaign(args.linkedin_publish)
        return

    if args.linkedin_process_queue:
        _linkedin_process_queue()
        return

    # Instagram-Modi
    if args.instagram_auth:
        from instagram_auth import run_setup_flow
        run_setup_flow()
        return

    if args.instagram_publish:
        _instagram_publish_campaign(args.instagram_publish)
        return

    if args.instagram_process_queue:
        _instagram_process_queue()
        return

    if args.instagram_process_stories:
        _instagram_process_stories()
        return

    if args.instagram_setup_cron:
        _instagram_setup_cron()
        return

    # TikTok-Modi
    if args.tiktok_auth:
        from tiktok_auth import run_oauth_flow
        run_oauth_flow()
        return

    if args.tiktok_publish:
        _tiktok_publish_campaign(args.tiktok_publish)
        return

    if args.tiktok_process_queue:
        _tiktok_process_queue()
        return

    # YouTube-Modi
    if args.youtube_auth:
        from youtube_auth import run_setup_flow
        run_setup_flow()
        return

    if args.youtube_publish:
        _youtube_publish_campaign(args.youtube_publish)
        return

    if args.youtube_process_queue:
        _youtube_process_queue()
        return

    # Einzelpost-Modi
    if args.single_post:
        from single_post_dialog import SinglePostDialog
        SinglePostDialog().start()
        return

    if args.single_post_list:
        from single_post_manager import SinglePostManager
        SinglePostManager().print_posts()
        return

    if args.single_post_headless:
        if not args.topic:
            print("Fehler: --topic ist erforderlich mit --single-post-headless")
            sys.exit(1)
        from single_post_dialog import SinglePostDialog
        SinglePostDialog().start_headless(
            topic=args.topic,
            platform=args.platform,
            post_type=args.post_type,
            brand=args.brand,
            extra_info=args.extra_info,
        )
        return

    # Kampagnen-Modi
    if args.campaign:
        from campaign_dialog import CampaignDialog
        CampaignDialog().start(web_search=args.web_search)
        return

    if args.campaign_resume:
        from campaign_dialog import CampaignDialog
        CampaignDialog().start(resume_id=args.campaign_resume,
                               web_search=args.web_search)
        return

    if args.campaign_list:
        from campaign_manager import CampaignManager
        CampaignManager().print_campaigns()
        return

    if args.re_render:
        _re_render_post(args.re_render, args.brand, args.theme_sequence)
        return

    if args.newsletter_headless:
        from newsletter_pipeline import run_newsletter_pipeline
        run_newsletter_pipeline(args.newsletter_headless)
        return

    if args.trend_pipeline:
        from trend_pipeline import run_trend_pipeline
        run_trend_pipeline()
        return

    if args.trend_articles:
        from trend_article_creator import write_trend_articles_for_date
        write_trend_articles_for_date(args.trend_articles)
        return

    if args.trend_write_articles:
        from trend_article_creator import write_trend_articles_for_date
        write_trend_articles_for_date(args.trend_write_articles)
        return

    if args.trend_publish_articles:
        from trend_article_creator import publish_trend_articles_for_date
        publish_trend_articles_for_date(args.trend_publish_articles)
        return

    if args.trend_social:
        from trend_sm_pipeline import run_trend_sm_pipeline
        run_trend_sm_pipeline(args.trend_social)
        return

    if args.campaign_headless:
        if not args.topic:
            print("Fehler: --topic ist erforderlich mit --campaign-headless")
            sys.exit(1)
        from campaign_dialog import CampaignDialog
        CampaignDialog().start_headless(
            topic=args.topic,
            platform=args.platform,
            brand=args.brand,
            num_posts=args.num_posts,
            no_research=args.no_research,
        )
        return

    # Brand laden
    brand_config = load_brand(args.brand)

    if args.carousel:
        generate_single_carousel(args.carousel, args.dimensions,
                                  brand_config=brand_config)
        return

    print(f"""
    =============================================
      Social Media Automator v2.0

      Brand:      {brand_config.display_name}
      Plattformen: {', '.join(brand_config.platforms)}
      Videos:     {os.path.abspath(WATCH_FOLDER)}
      Bild-Posts: {os.path.abspath(IMAGE_POSTS_FOLDER)}

      Beende mit Strg+C
    =============================================
    """)

    start_watching(
        video_callback=process_new_video,
        image_callback=lambda path: process_new_image_post(path, brand_config),
    )


if __name__ == "__main__":
    main()
