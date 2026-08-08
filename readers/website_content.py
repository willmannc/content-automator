"""Website-Content-Wizard: Bridge zu website-makler-willmann/lib/.

Stellt Funktionen bereit fuer:
  - Datei-Upload + Text-Extraktion (PDF/DOCX)
  - AI Content-Generierung (Gemini)
  - AI Bild-Generierung + WP-Upload
  - SEO-Meta-Generierung
  - WordPress Draft-Erstellung (Seite, Portfolio, Beitrag)
  - Draft-Tracking (website_drafts.yaml)
"""

import logging
import os
import sys
from datetime import datetime
from pathlib import Path

import yaml

import config

logger = logging.getLogger(__name__)

# ── Website-Repo einbinden ────────────────────────────────────────────────

WEBSITE_PATH = str(getattr(config, 'WEBSITE_PATH', None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if os.path.isdir(WEBSITE_PATH):
    sys.path.insert(0, WEBSITE_PATH)

_clients = None


def init_wp_clients() -> dict:
    """Initialisiert und cached alle Website-Clients."""
    global _clients
    if _clients is not None:
        return _clients

    config_path = os.path.join(WEBSITE_PATH, "config.env")
    if not os.path.exists(config_path):
        raise FileNotFoundError(
            f"Website config.env nicht gefunden: {config_path}\n"
            f"Bitte WEBSITE_PROJECT_PATH in .env setzen."
        )

    from lib.wp_client import WPClient
    from lib.yoast_seo import YoastSEO
    from lib.alb_templates import ALBTemplates
    from lib.media_uploader import MediaUploader
    from lib.content_writer import ContentWriter
    from lib.image_generator import ImageGenerator
    from lib.enfold_builder import EnfoldBuilder
    from lib.helpers import (
        suggest_category, generate_tags, generate_cta_label,
        generate_newsletter_excerpt,
    )

    wp = WPClient(config_path)
    if not wp.test_connection():
        raise RuntimeError("WordPress-Verbindung fehlgeschlagen!")

    _clients = {
        "wp": wp,
        "seo": YoastSEO(wp),
        "alb": ALBTemplates(),
        "uploader": MediaUploader(wp),
        "writer": ContentWriter(config_path),
        "img_gen": ImageGenerator(config_path),
        "enfold": EnfoldBuilder,
        "suggest_category": suggest_category,
        "generate_tags": generate_tags,
        "generate_cta_label": generate_cta_label,
        "generate_excerpt": generate_newsletter_excerpt,
    }
    return _clients


# ── Datei-Upload + Text-Extraktion ────────────────────────────────────────


def upload_and_read_document(file_storage) -> dict:
    """Speichert hochgeladene Datei und extrahiert Text.

    Args:
        file_storage: Flask FileStorage Objekt

    Returns:
        {filename, text, page_count}
    """
    upload_dir = config.UPLOAD_TMP
    upload_dir.mkdir(parents=True, exist_ok=True)

    filename = file_storage.filename or "upload"
    ext = os.path.splitext(filename)[1].lower()

    # Temporaer speichern
    tmp_path = upload_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}"
    file_storage.save(str(tmp_path))

    try:
        if ext == ".pdf":
            text, page_count = _read_pdf(str(tmp_path))
        elif ext in (".docx", ".doc"):
            text, page_count = _read_docx(str(tmp_path))
        elif ext == ".txt":
            with open(tmp_path, "r", encoding="utf-8") as f:
                text = f.read()
            page_count = 1
        else:
            raise ValueError(f"Nicht unterstuetztes Format: {ext}")
    finally:
        # Temp-Datei aufraeuemen
        if tmp_path.exists():
            tmp_path.unlink()

    return {
        "filename": filename,
        "text": text.strip(),
        "page_count": page_count,
    }


def _read_pdf(path: str) -> tuple[str, int]:
    """Liest Text aus PDF."""
    try:
        from lib.helpers import read_all_pdfs
        text = read_all_pdfs([path])
        # Seitenanzahl ueber PyPDF2
        try:
            from PyPDF2 import PdfReader
            reader = PdfReader(path)
            page_count = len(reader.pages)
        except Exception:
            page_count = text.count("\f") + 1
        return text, page_count
    except ImportError:
        # Fallback: PyPDF2 direkt
        from PyPDF2 import PdfReader
        reader = PdfReader(path)
        pages = []
        for page in reader.pages:
            pages.append(page.extract_text() or "")
        return "\n\n".join(pages), len(reader.pages)


def _read_docx(path: str) -> tuple[str, int]:
    """Liest Text aus DOCX."""
    from docx import Document
    doc = Document(path)
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    # Grobe Seitenabschaetzung (ca. 40 Absaetze pro Seite)
    page_count = max(1, len(paragraphs) // 40)
    return "\n\n".join(paragraphs), page_count


# ── AI Content-Generierung ────────────────────────────────────────────────


def generate_content(source_text: str, title: str, content_type: str,
                     bullet_points: str = "") -> str:
    """Generiert Website-HTML aus Quelltext oder Thema.

    Args:
        source_text: Text aus Dokument (oder leer)
        title: Seitentitel
        content_type: 'page', 'portfolio', 'post'
        bullet_points: Stichpunkte (fuer generate_from_topic)

    Returns:
        HTML-Content
    """
    clients = init_wp_clients()
    writer = clients["writer"]

    if source_text:
        return writer.rewrite_from_pdf(source_text, title, content_type)
    else:
        return writer.generate_from_topic(
            title, bullet_points=bullet_points, content_type=content_type
        )


# ── AI Bild-Generierung ──────────────────────────────────────────────────


def get_image_prompt(title: str) -> str:
    """Generiert einen Bild-Prompt fuer den Titel."""
    from lib.helpers import build_image_prompt
    return build_image_prompt(title, style='photo')


def generate_image(title: str, description: str = "",
                   content_type: str = "page",
                   custom_prompt: str = "") -> dict:
    """Generiert Featured Image und laedt es zu WordPress hoch.

    Returns:
        {media_id, image_url, alt_text}
    """
    clients = init_wp_clients()
    img_gen = clients["img_gen"]
    uploader = clients["uploader"]

    out_dir = os.path.join(str(config.WEBSITE_PATH), "output", "wizard_images")
    os.makedirs(out_dir, exist_ok=True)

    if not custom_prompt:
        from lib.helpers import build_image_prompt
        custom_prompt = build_image_prompt(title, style='photo')
    image_path, alt_text = img_gen.generate_image(
        title=title, description=description, custom_prompt=custom_prompt, output_dir=out_dir
    )

    if not image_path:
        raise RuntimeError("Bild konnte nicht generiert werden")

    media = uploader.upload_and_set_featured(
        image_path, title, post_type=content_type
    )

    if not media:
        raise RuntimeError("Bild konnte nicht hochgeladen werden")

    return {
        "media_id": media["id"],
        "image_url": media.get("source_url", ""),
        "alt_text": alt_text or title,
    }


# ── Portfolio-Extraktion ──────────────────────────────────────────────────


def generate_excerpt(title: str, content_type: str = "page",
                     context: str = "", sparte: str = "") -> str:
    """Generiert einen 2-3-saetzigen Teaser-Text fuer Seiten und Portfolio-Eintraege."""
    clients = init_wp_clients()
    writer = clients["writer"]

    if content_type == "portfolio":
        subject = f'einen Portfolio-Eintrag über "{title}" im Bereich {sparte or title}'
    else:
        subject = f'eine Spartenseite zum Thema "{title}"'

    ctx = f' Kontext: {context[:400]}' if context else ''
    prompt = (
        f'Schreibe 2-3 Sätze als Teaser-Text für {subject} '
        f'eines Versicherungsmaklers.{ctx} '
        f'Fachlich korrekt, kundenorientiert, keine Marketing-Floskeln. '
        f'Nur den Teaser-Text, keine Überschrift.'
    )
    return writer._generate_with_retry(prompt).text.strip()


def generate_portfolio_excerpt(title: str, sparte: str, content_html: str = "") -> str:
    """Rueckwaertskompatibel: Teaser fuer Portfolio-Eintrag."""
    return generate_excerpt(title, content_type="portfolio",
                            context=content_html, sparte=sparte)


def extract_portfolio_entries(source_text: str, sparte: str) -> list:
    """Extrahiert Portfolio-Eintraege aus PDF-Text via AI.

    Returns:
        [{title, topic}, ...]
    """
    import json
    clients = init_wp_clients()
    writer = clients["writer"]
    from lib.content_writer import strip_code_fences

    prompt = f"""Analysiere folgenden Text zum Thema "{sparte}".
Identifiziere alle einzelnen Fachbegriffe/Leistungspunkte, die als separate Portfolio-Eintraege angelegt werden koennten.

TEXT:
{source_text[:10000]}

Antworte als JSON-Array. Pro Eintrag:
{{"title": "Begriffsname", "topic": "Kurze Beschreibung oder Stichpunkte"}}

NUR das JSON-Array, keine Erklaerung."""

    response = writer._generate_with_retry(prompt)
    raw = strip_code_fences(response.text.strip())
    return json.loads(raw)


# ── SEO-Generierung ──────────────────────────────────────────────────────


def generate_seo(title: str, content_html: str, content_type: str,
                 sparte: str = "") -> dict:
    """Generiert SEO-Meta-Daten.

    Der Titel kommt aus der Systematik (lib/seo_titel): das Modell formuliert,
    eine deterministische Pruefung entscheidet. Vorher war es der auf 55 Zeichen
    gekuerzte Seitentitel mit Markenzusatz.

    Args:
        sparte: Oberthema eines Portfolio-Eintrags. Fehlt es, haelt die
            Systematik den Fachbegriff fuer sein eigenes Thema und der
            Notfall-Titel doppelt ihn ("Vorsorge: Das leistet die Vorsorge").

    Returns:
        {seo_title, meta_description, focus_keyword}
    """
    clients = init_wp_clients()
    writer = clients["writer"]

    seo_data = writer.generate_seo_meta(title, content_html, content_type)

    from lib.seo_titel import (PROFIL_ARTIKEL, PROFIL_PORTFOLIO,
                               erzeuge as titel_erzeugen, klassifiziere)

    if content_type == "portfolio":
        if not sparte:
            logger.warning("SEO-Titel fuer Portfolio '%s' ohne Sparte — die "
                           "Systematik kann den fachlichen Bezug nicht setzen", title)
        profil, thema, zusatz = PROFIL_PORTFOLIO, sparte or title, title
    else:
        profil, thema, zusatz = klassifiziere(content_type, title)
        # Traegt der Titel kein erkennbares Profil (Formular-, Danke-Seite),
        # bleibt die Themenfassung ohne Ortsanspruch die sichere Wahl.
        profil, thema = profil or PROFIL_ARTIKEL, thema or title

    ergebnis = titel_erzeugen(writer, thema, profil, kontext=content_html,
                              zusatz=zusatz, seitentitel=title)
    if ergebnis.warnungen:
        logger.warning("SEO-Titel fuer '%s' bleibt unsauber: %s",
                       title, "; ".join(ergebnis.warnungen))
    seo_title = ergebnis.text

    return {
        "seo_title": seo_title,
        "meta_description": seo_data.get("meta_description", ""),
        "focus_keyword": seo_data.get("focus_keyword", ""),
    }


# ── Draft-Erstellung ─────────────────────────────────────────────────────


def create_page_draft(data: dict) -> dict:
    """Erstellt eine WordPress-Spartenseite als Draft.

    Args:
        data: {title, slug, content_html, media_id, image_url,
               seo_title, meta_description, focus_keyword,
               termin_url, portfolio_kategorie, rechner_id,
               parent, description}

    Returns:
        {wp_id, wp_link, title}
    """
    clients = init_wp_clients()
    wp = clients["wp"]
    seo = clients["seo"]
    alb = clients["alb"]

    from slugify import slugify
    title = data["title"]
    slug = data.get("slug") or slugify(title, lowercase=True)
    content_html = data.get("content_html", "")
    media_id = data.get("media_id", 0)
    image_url = data.get("image_url", "")
    termin_url = data.get("termin_url", config.COMPANY_BOOKING_URL)

    # Einleitung und Haupttext aufteilen
    # Erster Abschnitt = Einleitung, Rest = Haupttext
    einleitung_html = content_html
    haupttext_html = ""
    if "<h2>" in content_html:
        # Erste H2 + Absatz = Einleitung, Rest = Haupttext
        parts = content_html.split("<h2>", 2)
        if len(parts) > 2:
            einleitung_html = parts[0] + "<h2>" + parts[1]
            haupttext_html = "<h2>" + parts[2]
        else:
            einleitung_html = parts[0]
            haupttext_html = "<h2>" + parts[1] if len(parts) > 1 else ""

    # ALB Spartenseite-Layout
    content = alb.build_spartenseite(
        sparte=title,
        sparte_slug=slug,
        termin_url=termin_url,
        bild_url=image_url,
        bild_attachment_id=str(media_id) if media_id else "",
        einleitung_html=einleitung_html,
        haupttext_html=haupttext_html,
        portfolio_kategorie_slug=data.get("portfolio_kategorie", ""),
        rechner_page_id=data.get("rechner_id") or None,
    )

    excerpt = data.get("excerpt") or generate_excerpt(title, content_type="page",
                                                       context=content_html)

    result = wp.create_page(
        title=title,
        content=content,
        slug=slug,
        status="draft",
        parent=data.get("parent", 0),
        featured_media=media_id or 0,
        meta={"_aviaLayoutBuilder_active": "active"},
        excerpt=excerpt,
    )

    if not result:
        raise RuntimeError("Seite konnte nicht erstellt werden")

    page_id = result["id"]
    page_link = result.get("link", "")

    # Yoast SEO
    meta = seo.generate_meta(
        title=title,
        description=data.get("meta_description", ""),
        focus_keyword=data.get("focus_keyword", ""),
        slug=slug,
        image_url=image_url,
        content_type="page",
        seo_title=data.get("seo_title", ""),
    )
    seo.apply_meta(page_id, "page", meta)

    draft_info = {
        "wp_id": page_id,
        "wp_link": page_link,
        "title": title,
        "type": "page",
        "created_at": datetime.now().isoformat(),
    }
    save_draft_record(draft_info)
    return draft_info


def create_portfolio_draft(data: dict) -> dict:
    """Erstellt einen WordPress-Portfolio-Eintrag als Draft.

    Args:
        data: {title, slug, content_html, media_id, image_url,
               seo_title, meta_description, focus_keyword, category,
               sparte, sparte_url, termin_url, rechner_id, spartenseite_id}
    """
    clients = init_wp_clients()
    wp = clients["wp"]
    seo = clients["seo"]
    alb = clients["alb"]

    from slugify import slugify
    title = data["title"]
    slug = data.get("slug") or slugify(title, lowercase=True)
    content_html = data.get("content_html", "")
    media_id = data.get("media_id", 0)
    image_url = data.get("image_url", "")
    sparte = data.get("sparte", title)
    sparte_slug = slugify(sparte, lowercase=True)
    termin_url = data.get("termin_url", config.COMPANY_BOOKING_URL)

    # sparte_url als volle URL sicherstellen (fuer CTA-Buttons)
    raw_sparte_url = data.get("sparte_url", f"/{sparte_slug}/")
    if raw_sparte_url and not raw_sparte_url.startswith("http"):
        site_url = wp.site_url.rstrip("/")
        sparte_url_full = site_url + "/" + raw_sparte_url.lstrip("/")
    else:
        sparte_url_full = raw_sparte_url

    # ALB Portfolio-Layout
    content = alb.build_portfolio_eintrag(
        titel=title,
        sparte=sparte,
        sparte_slug=sparte_slug,
        sparte_url=sparte_url_full,
        termin_url=termin_url,
        bild_url=image_url,
        bild_attachment_id=str(media_id) if media_id else "",
        haupttext_html=content_html,
        rechner_page_id=data.get("rechner_id") or None,
        spartenseite_id=data.get("spartenseite_id") or None,
        has_rechner=bool(data.get("rechner_id")),
    )

    portfolio_cats = None
    if data.get("category"):
        raw_cats = [c.strip() for c in data["category"].split(",")]
        # Kategorien als IDs auflösen (REST API braucht Integer-IDs, keine Slugs)
        portfolio_cats = []
        for cat in raw_cats:
            try:
                portfolio_cats.append(int(cat))
            except (ValueError, TypeError):
                # Slug -> ID auflösen
                cat_id = wp.get_or_create_portfolio_category(cat, slug=slugify(cat, lowercase=True))
                if cat_id:
                    portfolio_cats.append(int(cat_id))
        if not portfolio_cats:
            portfolio_cats = None

    excerpt = data.get("excerpt") or generate_portfolio_excerpt(title, sparte, content_html)

    result = wp.create_portfolio(
        title=title,
        content=content,
        slug=slug,
        status="draft",
        featured_media=media_id or 0,
        portfolio_categories=portfolio_cats,
        meta={"_aviaLayoutBuilder_active": "active"},
        excerpt=excerpt,
    )

    if not result:
        raise RuntimeError("Portfolio-Eintrag konnte nicht erstellt werden")

    post_id = result["id"]
    post_link = result.get("link", "")

    # Yoast SEO
    meta = seo.generate_meta(
        title=title,
        description=data.get("meta_description", ""),
        focus_keyword=data.get("focus_keyword", ""),
        slug=f"info/{slug}",
        image_url=image_url,
        content_type="portfolio",
        seo_title=data.get("seo_title", ""),
    )
    seo.apply_meta(post_id, "portfolio", meta)

    draft_info = {
        "wp_id": post_id,
        "wp_link": post_link,
        "title": title,
        "type": "portfolio",
        "created_at": datetime.now().isoformat(),
    }
    save_draft_record(draft_info)
    return draft_info


def create_post_draft(data: dict) -> dict:
    """Erstellt einen WordPress-Beitrag als Draft.

    Args:
        data: {title, slug, content_html, media_id, image_url,
               seo_title, meta_description, focus_keyword}
    """
    clients = init_wp_clients()
    wp = clients["wp"]
    seo = clients["seo"]
    alb = clients["alb"]
    writer = clients["writer"]

    from slugify import slugify
    title = data["title"]
    slug = data.get("slug") or slugify(title, lowercase=True)
    content_html = data.get("content_html", "")
    media_id = data.get("media_id", 0)
    image_url = data.get("image_url", "")

    # Kategorie + Tags
    category_name = clients["suggest_category"](writer, title, content_html)
    cat_id = wp.get_or_create_category(category_name)
    tag_names = clients["generate_tags"](writer, title, content_html)
    tag_ids = [wp.get_or_create_tag(t) for t in tag_names if t]
    tag_ids = [t for t in tag_ids if t]

    # Excerpt
    excerpt = clients["generate_excerpt"](writer, title, content_html)

    # CTA
    cta_label = clients["generate_cta_label"](writer, title)

    # ALB-Content
    post_content = alb.build_blogbeitrag(
        content_html,
        bild_url=image_url,
        bild_attachment_id=str(media_id) if media_id else "",
        bild_alt=title,
        cta_label=cta_label,
    )

    result = wp.create_post(
        title=title,
        content=post_content,
        slug=slug,
        status="draft",
        categories=[cat_id] if cat_id else None,
        tags=tag_ids or None,
        featured_media=media_id or None,
        excerpt=excerpt,
        meta={"_aviaLayoutBuilder_active": "active"},
    )

    if not result:
        raise RuntimeError("Beitrag konnte nicht erstellt werden")

    post_id = result["id"]
    post_link = result.get("link", "")

    # Yoast SEO
    seo_meta = seo.generate_meta(
        title=title,
        description=data.get("meta_description", ""),
        focus_keyword=data.get("focus_keyword", ""),
        slug=slug,
        image_url=image_url,
        content_type="post",
        seo_title=data.get("seo_title", ""),
    )
    seo.apply_meta(post_id, "post", seo_meta)

    draft_info = {
        "wp_id": post_id,
        "wp_link": post_link,
        "title": title,
        "type": "post",
        "category": category_name,
        "tags": tag_names,
        "created_at": datetime.now().isoformat(),
    }
    save_draft_record(draft_info)
    return draft_info


def create_full_portfolio_entry(data: dict) -> dict:
    """Erstellt einen kompletten Portfolio-Eintrag: Content + Bild + SEO + WP-Draft.

    Fuer die Batch-Erstellung aus dem Sparte-Wizard.

    Args:
        data: {title, description, sparte, sparte_url, termin_url,
               rechner_id, spartenseite_id, category, source_text}

    Returns:
        {wp_id, wp_link, title}
    """
    title = data["title"]
    source_text = data.get("source_text", "")
    description = data.get("description", "")

    # 1. Content generieren
    content_html = generate_content(
        source_text=source_text,
        title=title,
        content_type="portfolio",
        bullet_points=description,
    )

    # 2. Bild generieren
    try:
        img_result = generate_image(title, description, "portfolio")
    except Exception:
        img_result = {"media_id": 0, "image_url": "", "alt_text": ""}

    # 3. SEO generieren
    seo_result = generate_seo(title, content_html, "portfolio",
                              sparte=data.get("sparte", ""))

    # 4. Portfolio-Draft erstellen
    data["content_html"] = content_html
    data["media_id"] = img_result["media_id"]
    data["image_url"] = img_result["image_url"]
    data["seo_title"] = seo_result["seo_title"]
    data["meta_description"] = seo_result["meta_description"]
    data["focus_keyword"] = seo_result["focus_keyword"]

    return create_portfolio_draft(data)


# ── Draft-Tracking ────────────────────────────────────────────────────────


def get_recent_drafts(limit: int = 20) -> list:
    """Liest Drafts aus website_drafts.yaml UND direkt aus WordPress."""
    drafts = []

    # 1. Lokale YAML-Drafts
    drafts_file = config.WEBSITE_DRAFTS
    if drafts_file.exists():
        try:
            with open(drafts_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            drafts.extend(data.get("drafts", []))
        except Exception:
            pass

    # 2. WordPress-Drafts direkt abfragen (Posts, Pages, Portfolios)
    try:
        clients = init_wp_clients()
        wp = clients.get("wp")
        if wp:
            known_wp_ids = {d.get("wp_id") for d in drafts if d.get("wp_id")}
            for post_type in ["posts", "pages", "portfolio"]:
                try:
                    r = wp.session.get(
                        f"{wp.api_base}/{post_type}",
                        params={"status": "draft", "per_page": 20,
                                "orderby": "modified", "order": "desc"},
                        timeout=10,
                    )
                    if r.status_code != 200:
                        continue
                    for p in r.json():
                        wp_id = p.get("id")
                        if wp_id in known_wp_ids:
                            continue
                        title = p.get("title", {})
                        if isinstance(title, dict):
                            title = title.get("rendered", title.get("raw", "?"))
                        drafts.append({
                            "wp_id": wp_id,
                            "title": title,
                            "type": post_type.rstrip("s") if post_type != "portfolio" else "portfolio",
                            "date": p.get("modified", p.get("date", "")),
                            "wp_url": p.get("link", ""),
                            "status": "draft",
                            "source": "wordpress",
                        })
                except Exception:
                    pass
    except Exception:
        pass

    # Nach Datum sortieren (neueste zuerst)
    drafts.sort(key=lambda d: d.get("date", ""), reverse=True)
    return drafts[:limit]


def save_draft_record(draft_info: dict):
    """Speichert einen neuen Draft-Eintrag (max 50 behalten)."""
    drafts_file = config.WEBSITE_DRAFTS
    drafts_file.parent.mkdir(parents=True, exist_ok=True)

    data = {}
    if drafts_file.exists():
        try:
            with open(drafts_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except Exception:
            pass

    drafts = data.get("drafts", [])
    drafts.insert(0, draft_info)
    drafts = drafts[:50]

    data["drafts"] = drafts
    data["updated_at"] = datetime.now().isoformat()

    with open(drafts_file, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)
