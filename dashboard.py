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

def _load_campaigns():
    """Laedt Kampagnen-Liste."""
    try:
        from social.campaign_manager import CampaignManager
        return CampaignManager().list_campaigns()
    except Exception:
        return []


def _load_queues():
    """Laedt Queue-Daten."""
    queues = {}
    for q_name, key in [("instagram_queue", "instagram"), ("linkedin_queue", "linkedin"),
                         ("instagram_story_queue", "stories")]:
        q_path = BASE_DIR / f"{q_name}.yaml"
        if q_path.exists():
            with open(q_path, encoding="utf-8") as f:
                data = yaml.safe_load(f)
            if isinstance(data, list):
                queues[key] = data
            elif isinstance(data, dict) and "posts" in data:
                queues[key] = data["posts"]
            else:
                queues[key] = []
        else:
            queues[key] = []
    return queues


def _load_trend_status():
    """Laedt Trend-Research-Status."""
    path = BASE_DIR / "output" / "trend_status.yaml"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def _load_trend_topics():
    """Laedt aktuelle Trend-Themen aus dem Output."""
    topics = []
    output_dir = BASE_DIR / "output" / "trend_research"
    if output_dir.exists():
        for f in sorted(output_dir.glob("*.yaml"), reverse=True)[:20]:
            try:
                with open(f, encoding="utf-8") as fh:
                    data = yaml.safe_load(fh)
                if isinstance(data, dict):
                    topics.append(data)
                elif isinstance(data, list):
                    topics.extend(data[:5])
            except Exception:
                pass
    return topics[:20]


def _count_archive():
    """Zaehlt archivierte Kampagnen."""
    d = BASE_DIR / "campaigns" / "_archiv"
    return len(list(d.iterdir())) if d.exists() else 0


# ── Routes ───────────────────────────────────────────────────────

@app.route("/")
def index():
    campaigns = _load_campaigns()
    queues = _load_queues()
    nl_sources = _read_yaml(NEWSLETTER_YAML)
    trend_status = _load_trend_status()
    status = _check_status()
    archive_count = _count_archive()

    queue_ig = len(queues.get("instagram", []))
    queue_li = len(queues.get("linkedin", []))
    sources = (nl_sources or {}).get("sources", [])

    return render_template("index.html",
        active_page="index",
        campaigns=campaigns,
        archive_count=archive_count,
        queue_total=queue_ig + queue_li,
        queue_ig=queue_ig, queue_li=queue_li,
        source_count=len(sources),
        source_active=sum(1 for s in sources if s.get("enabled", True)),
        trend_last=trend_status.get("last_run", ""),
        status=status,
    )


@app.route("/social")
def social_page():
    campaigns = _load_campaigns()
    queues = _load_queues()
    return render_template("social.html",
        active_page="social",
        campaigns=campaigns,
        queues=queues,
        archive_count=_count_archive(),
    )


@app.route("/trends")
def trends_page():
    return render_template("trends.html",
        active_page="trends",
        trend_status=_load_trend_status(),
        topics=_load_trend_topics(),
    )


@app.route("/website")
def website_page():
    nl_sources = _read_yaml(NEWSLETTER_YAML)
    nl_status_path = BASE_DIR / "output" / "newsletter_status.yaml"
    nl_status = {}
    if nl_status_path.exists():
        with open(nl_status_path, encoding="utf-8") as f:
            nl_status = yaml.safe_load(f) or {}

    # WordPress Drafts (falls WP konfiguriert)
    drafts = []
    # TODO: WP-Drafts laden wenn WP konfiguriert

    return render_template("website.html",
        active_page="website",
        nl_sources=nl_sources,
        nl_status=nl_status,
        drafts=drafts,
    )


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

    return render_template("config.html",
        active_page="config",
        env=env, brand=brand, social_brand=social_brand,
        linkedin_brand=linkedin_brand, newsletter=newsletter,
        status=status,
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


@app.route("/api/archive-campaigns", methods=["POST"])
def api_archive():
    """Archiviert abgeschlossene Kampagnen."""
    from social.campaign_manager import CampaignManager
    mgr = CampaignManager()
    archived = mgr.archive_finished()
    return jsonify({"ok": True, "archived": archived, "count": len(archived)})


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


if __name__ == "__main__":
    print(f"\n  Config-Dashboard: http://localhost:8080\n")
    app.run(host="0.0.0.0", port=8080, debug=True)
