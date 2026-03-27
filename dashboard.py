"""
Config-Dashboard fuer Content Automator.

Web-UI zum Konfigurieren aller Einstellungen (.env, brand.yaml, etc.)
Starten: venv/bin/python3 dashboard.py
"""

import os
import re
import glob
from pathlib import Path

import yaml
from flask import Flask, render_template, request, jsonify

BASE_DIR = Path(__file__).parent
ENV_PATH = BASE_DIR / ".env"
BRAND_YAML = BASE_DIR / "config" / "brand.yaml"
SOCIAL_BRAND_YAML = BASE_DIR / "brands" / "default" / "brand.yaml"
LINKEDIN_BRAND_YAML = BASE_DIR / "brands" / "default_linkedin" / "brand.yaml"
NEWSLETTER_YAML = BASE_DIR / "config" / "newsletter_sources.yaml"

app = Flask(__name__)


# ── Helpers ──────────────────────────────────────────────────────

def _read_env():
    """Liest .env als dict (key→value). Kommentare werden ignoriert."""
    data = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip()
    return data


def _write_env(updates):
    """Aktualisiert .env: bestehende Keys updaten, neue anhaengen."""
    lines = []
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines()

    existing_keys = set()
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in updates:
                new_lines.append(f"{key}={updates[key]}")
                existing_keys.add(key)
            else:
                new_lines.append(line)
        else:
            new_lines.append(line)

    # Neue Keys anhaengen
    for k, v in updates.items():
        if k not in existing_keys:
            new_lines.append(f"{k}={v}")

    ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def _read_yaml(path):
    """Liest YAML-Datei."""
    if Path(path).exists():
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def _write_yaml(path, data):
    """Schreibt YAML-Datei."""
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True, sort_keys=False)


def _list_files(directory, pattern="*"):
    """Listet Dateien in einem Verzeichnis."""
    d = Path(directory)
    if d.exists():
        return sorted([f.name for f in d.glob(pattern) if f.is_file()])
    return []


def _check_status():
    """Prueft welche Configs vollstaendig sind."""
    env = _read_env()
    brand = _read_yaml(BRAND_YAML)
    status = {}

    # Business Identity
    biz_keys = ["BUSINESS_OWNER_NAME", "BUSINESS_COMPANY_TITLE", "BUSINESS_CITY"]
    status["business"] = all(env.get(k) for k in biz_keys)

    # API Keys
    status["apis"] = bool(env.get("ANTHROPIC_API_KEY"))

    # WordPress
    status["wordpress"] = all(env.get(k) for k in ["WORDPRESS_URL", "WORDPRESS_USER", "WORDPRESS_APP_PASSWORD"])

    # Social Media
    status["instagram"] = bool(env.get("INSTAGRAM_BUSINESS_ACCOUNT_ID"))
    status["linkedin"] = bool(env.get("LINKEDIN_ACCESS_TOKEN"))

    # Website Brand
    status["brand"] = bool(brand.get("name") and brand.get("person_name"))

    # Social Brand
    social = _read_yaml(SOCIAL_BRAND_YAML)
    status["social_brand"] = bool(social.get("display_name"))

    return status


# ── Routes ───────────────────────────────────────────────────────






# ── Routes ───────────────────────────────────────────────────────





@app.route("/config")
def config_page():
    env = _read_env()
    brand = _read_yaml(BRAND_YAML)
    social_brand = _read_yaml(SOCIAL_BRAND_YAML)
    linkedin_brand = _read_yaml(LINKEDIN_BRAND_YAML)
    newsletter = _read_yaml(NEWSLETTER_YAML)
    status = _check_status()

    social_templates = _list_files(BASE_DIR / "brands" / "default" / "templates" / "layouts", "*.html")
    social_assets = _list_files(BASE_DIR / "brands" / "default" / "assets")
    linkedin_templates = _list_files(BASE_DIR / "brands" / "default_linkedin" / "templates" / "layouts", "*.html")
    linkedin_assets = _list_files(BASE_DIR / "brands" / "default_linkedin" / "assets")

    brands = _load_brands()
    return render_template("config.html",
        active_page="config",
        env=env, brand=brand, social_brand=social_brand,
        linkedin_brand=linkedin_brand, newsletter=newsletter,
        status=status, brands=brands,
        social_templates=social_templates, social_assets=social_assets,
        linkedin_templates=linkedin_templates, linkedin_assets=linkedin_assets,
    )


@app.route("/save/env", methods=["POST"])
def save_env():
    data = request.json or {}
    updates = {}
    for k, v in data.items():
        if k.startswith("_"):
            continue
        updates[k] = v
    _write_env(updates)
    return jsonify({"ok": True, "message": "Gespeichert"})


@app.route("/save/brand", methods=["POST"])
def save_brand():
    data = request.json or {}
    brand = _read_yaml(BRAND_YAML)

    # Flache Felder
    for key in ["name", "person_name", "company_title", "email", "city", "region", "state", "country",
                 "dvb_sender", "user_agent"]:
        if key in data:
            brand[key] = data[key]

    # regional_cities (kommasepariert → Liste)
    if "regional_cities" in data:
        brand["regional_cities"] = [c.strip() for c in data["regional_cities"].split(",") if c.strip()]

    # Nested: colors
    if "colors" in data and isinstance(data["colors"], dict):
        brand.setdefault("colors", {}).update(data["colors"])

    # Nested: urls
    if "urls" in data and isinstance(data["urls"], dict):
        brand.setdefault("urls", {}).update(data["urls"])

    # Nested: seo
    if "seo" in data and isinstance(data["seo"], dict):
        brand.setdefault("seo", {}).update(data["seo"])
        if "regional_keywords_to_remove" in data["seo"]:
            val = data["seo"]["regional_keywords_to_remove"]
            if isinstance(val, str):
                brand["seo"]["regional_keywords_to_remove"] = [k.strip() for k in val.split(",") if k.strip()]

    # Nested: cta
    if "cta" in data and isinstance(data["cta"], dict):
        brand.setdefault("cta", {}).update(data["cta"])

    _write_yaml(BRAND_YAML, brand)
    return jsonify({"ok": True, "message": "Brand-Config gespeichert"})


@app.route("/save/social-brand", methods=["POST"])
def save_social_brand():
    data = request.json or {}
    brand = _read_yaml(SOCIAL_BRAND_YAML)

    for key in ["display_name", "linkinbio"]:
        if key in data:
            brand[key] = data[key]

    if "colors" in data and isinstance(data["colors"], dict):
        brand.setdefault("colors", {}).update(data["colors"])

    if "mascot_enabled" in data:
        brand.setdefault("mascot", {})["enabled"] = data["mascot_enabled"] == "true"

    if "slide_backgrounds" in data and isinstance(data["slide_backgrounds"], dict):
        brand["slide_backgrounds"] = data["slide_backgrounds"]

    _write_yaml(SOCIAL_BRAND_YAML, brand)
    return jsonify({"ok": True, "message": "Social-Brand gespeichert"})


@app.route("/save/linkedin-brand", methods=["POST"])
def save_linkedin_brand():
    data = request.json or {}
    brand = _read_yaml(LINKEDIN_BRAND_YAML)

    for key in ["display_name"]:
        if key in data:
            brand[key] = data[key]

    if "colors" in data and isinstance(data["colors"], dict):
        brand.setdefault("colors", {}).update(data["colors"])

    _write_yaml(LINKEDIN_BRAND_YAML, brand)
    return jsonify({"ok": True, "message": "LinkedIn-Brand gespeichert"})


@app.route("/save/newsletter", methods=["POST"])
def save_newsletter():
    data = request.json or {}
    newsletter = _read_yaml(NEWSLETTER_YAML)

    sources = newsletter.get("sources", [])
    if "sources" in data and isinstance(data["sources"], list):
        for update in data["sources"]:
            idx = update.get("_index")
            if idx is not None and 0 <= idx < len(sources):
                for k, v in update.items():
                    if k != "_index":
                        sources[idx][k] = v
        newsletter["sources"] = sources

    _write_yaml(NEWSLETTER_YAML, newsletter)
    return jsonify({"ok": True, "message": "Newsletter-Quellen gespeichert"})


# ── Operations-Routen ────────────────────────────────────────────

@app.route("/operations")
def operations():
    """Operations-Dashboard: Kampagnen, Queues, Drafts."""
    from social.campaign_manager import CampaignManager
    import glob

    mgr = CampaignManager()
    campaigns = mgr.list_campaigns()

    # Queues laden
    queues = {}
    for q_name in ("instagram_queue", "linkedin_queue", "instagram_story_queue"):
        q_path = BASE_DIR / f"{q_name}.yaml"
        if q_path.exists():
            with open(q_path, encoding="utf-8") as f:
                data = yaml.safe_load(f)
            if isinstance(data, list):
                queues[q_name] = data
            elif isinstance(data, dict) and "posts" in data:
                queues[q_name] = data["posts"]
            else:
                queues[q_name] = []
        else:
            queues[q_name] = []

    # Newsletter-Status
    nl_status_path = BASE_DIR / "output" / "newsletter_status.yaml"
    nl_status = {}
    if nl_status_path.exists():
        with open(nl_status_path, encoding="utf-8") as f:
            nl_status = yaml.safe_load(f) or {}

    # Newsletter-Quellen
    nl_sources = _read_yaml(NEWSLETTER_YAML)

    # Trend-Status
    trend_path = BASE_DIR / "output" / "trend_status.yaml"
    trend_status = {}
    if trend_path.exists():
        with open(trend_path, encoding="utf-8") as f:
            trend_status = yaml.safe_load(f) or {}

    # Archiv zaehlen
    archive_dir = BASE_DIR / "campaigns" / "_archiv"
    archive_count = len(list(archive_dir.iterdir())) if archive_dir.exists() else 0

    return render_template("operations.html",
        campaigns=campaigns,
        queues=queues,
        nl_status=nl_status,
        nl_sources=nl_sources,
        trend_status=trend_status,
        archive_count=archive_count,
    )


# ── Config-Text-Dateien editieren ─────────────────────────────

_EDITABLE_FILES = {
    "claude_md": ("CLAUDE.md", "Claude Code Kontext"),
    "brand_guide_social": ("brands/default/examples/brand_guide.md", "Brand Guide — Instagram/TikTok"),
    "brand_guide_linkedin": ("brands/default_linkedin/examples/brand_guide.md", "Brand Guide — LinkedIn"),
    "claude_md_social": ("brands/default/CLAUDE.md", "Design-Regeln — Instagram/TikTok"),
    "claude_md_linkedin": ("brands/default_linkedin/CLAUDE.md", "Design-Regeln — LinkedIn"),
    "env_example": (".env.example", ".env.example (Vorlage)"),
}


@app.route("/api/config/texts")
def api_config_texts():
    """Laedt alle editierbaren Config-Texte."""
    result = {}
    for key, (path, label) in _EDITABLE_FILES.items():
        full_path = BASE_DIR / path
        content = ""
        if full_path.exists():
            try:
                content = full_path.read_text(encoding="utf-8")
            except Exception:
                content = f"(Fehler beim Lesen von {path})"
        result[key] = {"path": path, "label": label, "content": content}
    return jsonify(result)


@app.route("/api/config/save-text", methods=["POST"])
def api_config_save_text():
    """Speichert eine editierte Config-Textdatei."""
    data = request.get_json(force=True)
    file_key = data.get("key", "")
    content = data.get("content", "")

    if file_key not in _EDITABLE_FILES:
        return jsonify({"ok": False, "error": f"Unbekannte Datei: {file_key}"}), 400

    path, label = _EDITABLE_FILES[file_key]
    full_path = BASE_DIR / path
    full_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        full_path.write_text(content, encoding="utf-8")
        return jsonify({"ok": True, "message": f"{label} gespeichert"})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/config/analyze-brand", methods=["POST"])
def api_analyze_brand():
    """Startet die Brand-Analyse fuer eine Brand-ID."""
    data = request.get_json(force=True)
    brand_id = data.get("brand_id", "default")

    # Validierung
    brand_dir = BASE_DIR / "brands" / brand_id
    if not brand_dir.is_dir():
        return jsonify({"ok": False, "error": f"Brand '{brand_id}' nicht gefunden"}), 404

    try:
        from social.content_generator import analyze_brand_examples
        result = analyze_brand_examples(brand_id)
        return jsonify({
            "ok": True,
            "summary": result.get("summary", ""),
            "rules": result.get("rules", []),
            "analyzed_files": result.get("analyzed_files", 0),
        })
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/archive-campaigns", methods=["POST"])
def api_archive():
    """Archiviert abgeschlossene Kampagnen."""
    count = social_queues.archive_completed()
    return jsonify({"ok": True, "count": count})


@app.route("/api/social/archive-campaign", methods=["POST"])
def api_archive_campaign():
    """Verschiebt eine einzelne Kampagne ins Archiv."""
    import shutil
    data = request.get_json(force=True)
    folder = data.get("folder", "")
    if not folder or "/" in folder:
        return jsonify({"ok": False, "error": "Ungueltiger Ordner"}), 400
    src = BASE_DIR / "campaigns" / folder
    if not src.is_dir():
        return jsonify({"ok": False, "error": "Kampagne nicht gefunden"}), 404
    archive_dir = BASE_DIR / "campaigns" / "_archiv" / "posted"
    archive_dir.mkdir(parents=True, exist_ok=True)
    dest = archive_dir / folder
    if dest.exists():
        shutil.rmtree(dest)
    shutil.move(str(src), str(dest))
    return jsonify({"ok": True, "message": f"Kampagne '{folder}' archiviert"})


@app.route("/api/social/restore-campaign", methods=["POST"])
def api_restore_campaign():
    """Holt eine Kampagne aus dem Archiv zurueck."""
    import shutil
    data = request.get_json(force=True)
    folder = data.get("folder", "")
    if not folder:
        return jsonify({"ok": False, "error": "Ordner fehlt"}), 400
    src = BASE_DIR / "campaigns" / folder
    if not src.is_dir():
        return jsonify({"ok": False, "error": "Kampagne nicht im Archiv"}), 404
    campaign_name = src.name
    dest = BASE_DIR / "campaigns" / campaign_name
    if dest.exists():
        return jsonify({"ok": False, "error": f"Kampagne '{campaign_name}' existiert bereits"}), 409
    shutil.move(str(src), str(dest))
    return jsonify({"ok": True, "message": f"Kampagne '{campaign_name}' wiederhergestellt"})


@app.route("/api/newsletter/add-source", methods=["POST"])
def add_newsletter_source():
    """Fuegt eine neue Newsletter-Quelle hinzu."""
    data = request.json or {}
    name = data.get("name", "").strip()
    src_type = data.get("type", "web")
    url = data.get("url", "").strip()
    sender = data.get("sender", "").strip()
    category = data.get("category", "both")

    if not name:
        return jsonify({"ok": False, "message": "Name ist Pflicht"}), 400

    newsletter = _read_yaml(NEWSLETTER_YAML)
    sources = newsletter.get("sources", [])
    if not isinstance(sources, list):
        sources = []

    # ID generieren
    src_id = name.lower().replace(" ", "_").replace("-", "_")[:30]

    new_source = {
        "id": src_id,
        "name": name,
        "type": src_type,
        "category": category,
        "enabled": True,
    }
    if src_type == "web":
        new_source["url"] = url
    else:
        new_source["sender"] = sender

    sources.append(new_source)
    newsletter["sources"] = sources
    _write_yaml(NEWSLETTER_YAML, newsletter)

    return jsonify({"ok": True, "message": f"Quelle '{name}' hinzugefuegt"})


@app.route("/upload/asset/<brand_id>", methods=["POST"])
def upload_asset(brand_id):
    """Laedt eine Datei in den Assets-Ordner eines Brands hoch."""
    if brand_id not in ("default", "default_linkedin"):
        return jsonify({"ok": False, "message": "Unbekannter Brand"}), 400

    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"ok": False, "message": "Keine Datei gewaehlt"}), 400

    assets_dir = BASE_DIR / "brands" / brand_id / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    # Logo speziell behandeln
    is_logo = request.form.get("type") == "logo"
    if is_logo:
        ext = Path(f.filename).suffix.lower()
        if ext not in (".png", ".jpg", ".jpeg", ".svg"):
            return jsonify({"ok": False, "message": "Logo muss PNG, JPG oder SVG sein"}), 400
        dest = assets_dir / f"logo{ext}"
    else:
        dest = assets_dir / f.filename

    f.save(str(dest))
    return jsonify({"ok": True, "message": f"Hochgeladen: {dest.name}", "filename": dest.name})


@app.route("/api/generate-color-scheme", methods=["POST"])
def generate_color_scheme():
    """Generiert ein Farbkonzept aus 2 Hauptfarben."""
    data = request.json or {}
    primary = data.get("primary", "#2962a8")
    accent = data.get("accent", "#e8a830")

    def _hex_to_rgb(h):
        h = h.lstrip("#")
        return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

    def _rgb_to_hex(r, g, b):
        return f"#{int(r):02x}{int(g):02x}{int(b):02x}"

    def _lighten(h, factor=0.7):
        r, g, b = _hex_to_rgb(h)
        return _rgb_to_hex(r + (255 - r) * factor, g + (255 - g) * factor, b + (255 - b) * factor)

    def _darken(h, factor=0.3):
        r, g, b = _hex_to_rgb(h)
        return _rgb_to_hex(r * (1 - factor), g * (1 - factor), b * (1 - factor))

    scheme = {
        "primary": primary,
        "secondary": _lighten(primary, 0.75),
        "accent": accent,
        "accent_light": _lighten(accent, 0.6),
        "text_dark": _darken(primary, 0.5),
        "text_light": "#ffffff",
        "slide_backgrounds": {
            "cover": primary,
            "content_1": _lighten(primary, 0.75),
            "content_2": primary,
            "content_3": _lighten(primary, 0.75),
            "cta": _lighten(primary, 0.75),
        },
    }
    return jsonify({"ok": True, "scheme": scheme})



# ── Reader Imports ─────────────────────────────────────────────
import sys
import json
import time
import signal
import subprocess
import threading
from flask import Response, send_file

sys.path.insert(0, str(BASE_DIR))
from readers import social_campaign_reader, social_queues, social_review, trend_status

CAMPAIGNS_DIR = BASE_DIR / "campaigns"
SINGLE_POSTS_DIR = BASE_DIR / "single_posts"

# Background script jobs
_running_jobs = {}


# ── Page Routes ────────────────────────────────────────────────

@app.route("/")
def index():
    stats = social_queues.get_stats()
    campaigns = social_queues.get_campaigns()
    archived = social_queues.get_archived_campaigns()
    nl_sources = _read_yaml(NEWSLETTER_YAML)
    status = _check_status()
    sources = (nl_sources or {}).get("sources", [])
    return render_template("index.html",
        active_page="index",
        campaigns=campaigns,
        archive_count=len(archived),
        queue_total=stats.get("total", 0),
        queue_ig=stats.get("instagram", 0),
        queue_li=stats.get("linkedin", 0),
        source_count=len(sources),
        source_active=sum(1 for s in sources if s.get("enabled", True)),
        trend_last="",
        status=status,
    )


def _load_brands():
    """Laedt alle verfuegbaren Brands aus dem brands/ Verzeichnis."""
    brands_dir = BASE_DIR / "brands"
    brands = []
    if brands_dir.exists():
        for d in sorted(brands_dir.iterdir()):
            if d.is_dir() and (d / "brand.yaml").exists():
                with open(d / "brand.yaml", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
                brands.append({
                    "id": data.get("brand_id", d.name),
                    "name": data.get("display_name", d.name),
                    "dir": d.name,
                })
    return brands


@app.route("/social")
def social_page():
    stats = social_queues.get_stats()
    queues = social_queues.get_all_queues()
    campaigns = social_queues.get_campaigns()
    archived = social_queues.get_archived_campaigns()
    brands = _load_brands()
    return render_template("social.html",
                           active_page="social",
                           stats=stats, queues=queues, campaigns=campaigns,
                           archived=archived, brands=brands,
                           token_status={"status": "unknown"},
                           config=type("C", (), {"POLL_SOCIAL": 120})())


@app.route("/social/campaign/<path:campaign_id>")
def social_campaign_page(campaign_id):
    campaign = social_campaign_reader.get_campaign_detail(campaign_id)
    if not campaign:
        return "Kampagne nicht gefunden", 404
    review = social_review.get_campaign_review_summary(campaign_id)
    return render_template("social_campaign.html",
                           active_page="social",
                           campaign=campaign, review=review,
                           config=type("C", (), {"POLL_SOCIAL": 120})())


@app.route("/trends")
def trends_page():
    status = trend_status.get_trend_status()
    ideas = trend_status.get_trend_ideas()
    return render_template("trends.html",
                           active_page="trends",
                           trend=status, ideas=ideas,
                           config=type("C", (), {"POLL_SOCIAL": 120})())


# ── Partials ───────────────────────────────────────────────────

@app.route("/partials/social-stats")
def partial_social_stats():
    stats = social_queues.get_stats()
    return render_template("partials/social_stats.html", stats=stats)


@app.route("/partials/social-queue/<platform>")
def partial_social_queue(platform):
    queue = social_queues.get_queue(platform)
    return render_template("partials/social_queue.html", platform=platform, queue=queue)


@app.route("/partials/social-post/<path:campaign_id>/<post_name>")
def partial_social_post(campaign_id, post_name):
    post = social_campaign_reader.get_post_detail(campaign_id, post_name)
    if not post:
        return "<p class='text-red-500 p-4'>Post nicht gefunden.</p>", 404
    return render_template("partials/social_post_detail.html", post=post, campaign_id=campaign_id)


@app.route("/partials/trend-banner")
def partial_trend_banner():
    status = trend_status.get_trend_status()
    return render_template("partials/trend_banner.html", trend=status)


@app.route("/partials/website-drafts")
def partial_website_drafts():
    try:
        from readers import website_content
        drafts = website_content.get_recent_drafts()
    except Exception:
        drafts = []
    return render_template("partials/website_drafts.html", drafts=drafts)


# ── Trends API ─────────────────────────────────────────────────

@app.route("/api/trends/approve-idea", methods=["POST"])
def api_approve_idea():
    data = request.json
    trend_status.approve_idea(data["trend_date"], data["idea_id"])
    return jsonify({"ok": True})


@app.route("/api/trends/reject-idea", methods=["POST"])
def api_reject_idea():
    data = request.json
    trend_status.reject_idea(data["trend_date"], data["idea_id"])
    return jsonify({"ok": True})


@app.route("/api/trends/reset-idea", methods=["POST"])
def api_reset_idea():
    data = request.json
    trend_status.reset_idea(data["trend_date"], data["idea_id"])
    return jsonify({"ok": True})


@app.route("/api/trends/update-idea", methods=["POST"])
def api_update_idea():
    data = request.json
    trend_status.update_idea(data["trend_date"], data["idea_id"], data)
    return jsonify({"ok": True})


@app.route("/api/trends/add-idea", methods=["POST"])
def api_add_idea():
    data = request.json
    trend_status.add_custom_idea(data["trend_date"], data)
    return jsonify({"ok": True})


@app.route("/api/trends/delete-idea", methods=["POST"])
def api_delete_idea():
    data = request.json
    trend_status.delete_idea(data["trend_date"], data["idea_id"])
    return jsonify({"ok": True})


@app.route("/api/trends/articles/<trend_date>")
def api_trend_articles(trend_date):
    articles = trend_status.get_trend_articles(trend_date)
    return jsonify(articles)


@app.route("/api/trends/approve-article", methods=["POST"])
def api_approve_article():
    data = request.json
    trend_status.approve_article(data["trend_date"], data["idea_id"])
    return jsonify({"ok": True})


@app.route("/api/trends/save-article", methods=["POST"])
def api_save_article():
    data = request.json
    trend_status.save_article_html(data["trend_date"], data["idea_id"], data["html"])
    return jsonify({"ok": True})


# ── Website + Social Media Routes ──────────────────────────────

@app.route("/website")
def website_page():
    try:
        from readers import website_content
        drafts = website_content.get_recent_drafts()
    except Exception:
        drafts = []
    nl_sources = _read_yaml(NEWSLETTER_YAML)
    return render_template("website.html",
                           active_page="website",
                           drafts=drafts, nl_sources=nl_sources,
                           nl_status={},
                           config=type("C", (), {"POLL_SOCIAL": 120})())


# ── Media Serving ──────────────────────────────────────────────

@app.route("/media/social/<path:filepath>")
def serve_social_media(filepath):
    if ".." in filepath:
        return "Forbidden", 403
    path = CAMPAIGNS_DIR / filepath
    if not path.exists():
        return "Not found", 404
    return send_file(path)


@app.route("/media/single-post/<path:filepath>")
def serve_single_post_media(filepath):
    if ".." in filepath:
        return "Forbidden", 403
    path = SINGLE_POSTS_DIR / filepath
    if not path.exists():
        return "Not found", 404
    return send_file(path)


# ── Social API Routes ─────────────────────────────────────────

@app.route("/api/social/save-text", methods=["POST"])
def api_save_text():
    data = request.json
    social_campaign_reader.save_post_text(
        data["campaign_id"], data["post_name"], data["field"], data["content"])
    return jsonify({"ok": True})


@app.route("/api/social/save-style", methods=["POST"])
def api_save_style():
    data = request.json
    ok = social_campaign_reader.save_style_override(
        data["campaign_id"], data["post_name"],
        data["field_key"], data["prop"], data.get("value"))
    return jsonify({"ok": ok})


@app.route("/api/social/approve-post", methods=["POST"])
def api_approve_post():
    data = request.json
    social_review.approve_post(data["campaign_id"], data["post_name"])
    return jsonify({"ok": True})


@app.route("/api/social/reject-post", methods=["POST"])
def api_reject_post():
    data = request.json
    social_review.reject_post(data["campaign_id"], data["post_name"],
                               data.get("feedback", ""))
    return jsonify({"ok": True})


@app.route("/api/social/schedule-post", methods=["POST"])
def api_schedule_post():
    data = request.json
    social_queues.schedule_post(data["campaign_id"], data["post_name"],
                                 data["platform"], data.get("scheduled_at"))
    return jsonify({"ok": True})


@app.route("/api/social/reschedule-post", methods=["POST"])
def api_reschedule_post():
    data = request.json
    social_queues.reschedule_post(data["platform"], data["queue_index"],
                                   data["scheduled_at"])
    return jsonify({"ok": True})


@app.route("/api/social/unschedule-post", methods=["POST"])
def api_unschedule_post():
    data = request.json
    social_queues.unschedule_post(data["platform"], data["queue_index"])
    return jsonify({"ok": True})


@app.route("/api/social/scheduled-posts")
def api_scheduled_posts():
    posts = social_queues.get_all_scheduled()
    return jsonify(posts)


# ── Script Runner (SSE) ───────────────────────────────────────

SCRIPT_MAP = {
    "process-instagram": "venv/bin/python3 -m social.instagram_scheduler process",
    "process-instagram-stories": "venv/bin/python3 -m social.instagram_scheduler stories",
    "process-linkedin": "venv/bin/python3 -m social.linkedin_scheduler process",
    "process-tiktok": "venv/bin/python3 -m social.tiktok_publisher process",
    "process-youtube": "venv/bin/python3 -m social.youtube_publisher process",
    "campaign-headless": "venv/bin/python3 main.py --campaign-headless",
    "newsletter-create": "venv/bin/python3 main.py --newsletter",
    "newsletter-social": "venv/bin/python3 main.py --newsletter-social",
    "trend-pipeline": "venv/bin/python3 -m social.trend_sm_pipeline",
    "trend-articles": "venv/bin/python3 -m social.trend_article_creator",
    "trend-write-articles": "venv/bin/python3 -m social.trend_article_creator --write",
    "trend-publish-articles": "venv/bin/python3 -m social.trend_article_creator --publish",
    "trend-social": "venv/bin/python3 -m social.trend_sm_pipeline --social-only",
    "re-render": "venv/bin/python3 -m social.campaign_generator --re-render",
}


@app.route("/api/social/run-script", methods=["POST"])
def api_run_script():
    data = request.json or {}
    action = data.get("action", "")
    campaign_id = data.get("campaign_id", "")
    extra = data.get("extra", {})

    cmd_template = SCRIPT_MAP.get(action)
    if not cmd_template:
        return jsonify({"error": f"Unknown action: {action}"}), 400

    cmd = cmd_template
    if campaign_id:
        cmd += f" --id {campaign_id}"
    for k, v in extra.items():
        cmd += f" --{k} {v}"

    job_id = f"job_{int(time.time()*1000)}"

    proc = subprocess.Popen(
        cmd, shell=True, cwd=str(BASE_DIR),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1,
    )
    _running_jobs[job_id] = {"proc": proc, "output": [], "done": False, "rc": None}

    def _reader():
        for line in proc.stdout:
            line = line.rstrip()
            _running_jobs[job_id]["output"].append(line)
        proc.wait()
        _running_jobs[job_id]["done"] = True
        _running_jobs[job_id]["rc"] = proc.returncode

    t = threading.Thread(target=_reader, daemon=True)
    t.start()

    return jsonify({"job_id": job_id})


@app.route("/api/social/script-output/<job_id>")
def api_script_output(job_id):
    job = _running_jobs.get(job_id)
    if not job:
        return "Job not found", 404

    def generate():
        sent = 0
        while True:
            lines = job["output"][sent:]
            for line in lines:
                # Strip ANSI colors
                clean = re.sub(r"\x1b\[[0-9;]*m", "", line)
                clean = re.sub(r"\033\[[0-9;]*m", "", clean)
                yield f"data: {clean}\n\n"
                sent += 1
            if job["done"]:
                yield f"data: [DONE:rc={job['rc']}]\n\n"
                break
            time.sleep(0.5)

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/api/social/script/<job_id>", methods=["DELETE"])
def api_cancel_script(job_id):
    job = _running_jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    proc = job["proc"]
    if proc.poll() is None:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    return jsonify({"ok": True})



def _find_free_port(start=8080, max_tries=20):
    """Findet einen freien Port ab start."""
    import socket
    for port in range(start, start + max_tries):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("0.0.0.0", port))
                return port
        except OSError:
            continue
    return start + max_tries


if __name__ == "__main__":
    preferred_port = int(os.getenv("DASHBOARD_PORT", "8080"))
    port = _find_free_port(preferred_port)
    if port != preferred_port:
        print(f"\n  Port {preferred_port} ist belegt — verwende Port {port}")
    print(f"\n  Config-Dashboard: http://localhost:{port}\n")
    app.run(host="0.0.0.0", port=port, debug=True)
