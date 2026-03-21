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

@app.route("/")
def index():
    env = _read_env()
    brand = _read_yaml(BRAND_YAML)
    social_brand = _read_yaml(SOCIAL_BRAND_YAML)
    linkedin_brand = _read_yaml(LINKEDIN_BRAND_YAML)
    newsletter = _read_yaml(NEWSLETTER_YAML)
    status = _check_status()

    # Assets auflisten
    social_templates = _list_files(BASE_DIR / "brands" / "default" / "templates" / "layouts", "*.html")
    social_assets = _list_files(BASE_DIR / "brands" / "default" / "assets")
    linkedin_templates = _list_files(BASE_DIR / "brands" / "default_linkedin" / "templates" / "layouts", "*.html")
    linkedin_assets = _list_files(BASE_DIR / "brands" / "default_linkedin" / "assets")

    return render_template("dashboard.html",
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


if __name__ == "__main__":
    print(f"\n  Config-Dashboard: http://localhost:8080\n")
    app.run(host="0.0.0.0", port=8080, debug=True)
