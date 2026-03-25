"""Liest Newsletter-Quellen-Konfiguration und aggregiert Statistiken."""

from datetime import datetime
from pathlib import Path

import yaml

import config


BASE_DIR = Path(getattr(config, 'WEBSITE_PATH', None) or Path(__file__).parent.parent)
SOURCES_CONFIG = BASE_DIR / "config" / "newsletter_sources.yaml"
WATCHER_STATE = BASE_DIR / "scripts" / "watcher_state.yaml"
SCRAPED_DIR = BASE_DIR / "assets" / "newsletter" / "scraped"


def _load_yaml(path: Path) -> dict:
    """Laedt eine YAML-Datei, gibt leeres dict bei Fehler zurueck."""
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def get_sources() -> list:
    """Liest alle konfigurierten Newsletter-Quellen.

    Returns:
        Liste von Source-Dicts mit keys: id, name, type, category, enabled,
        url/sender, last_activity, article_count
    """
    cfg = _load_yaml(SOURCES_CONFIG)
    state = _load_yaml(WATCHER_STATE)
    sources_raw = cfg.get("sources", [])

    # Artikel zaehlen
    privat_count = _count_articles("privat")
    gewerbe_count = _count_articles("gewerbe")

    sources = []
    for src in sources_raw:
        source = {
            "id": src.get("id", ""),
            "name": src.get("name", ""),
            "type": src.get("type", ""),
            "category": src.get("category", ""),
            "enabled": src.get("enabled", True),
            "url": src.get("url", ""),
            "sender": src.get("sender", ""),
            "note": src.get("note", ""),
        }

        # Letzte Aktivitaet und Artikel-Anzahl je Quelle
        source["last_activity"] = _get_last_activity(src, state)
        source["article_count"] = _get_article_count(src, privat_count, gewerbe_count)
        source["last_edition"] = _get_last_edition(src, state)

        sources.append(source)

    return sources


def get_sources_summary() -> dict:
    """Gibt eine Zusammenfassung aller Quellen zurueck.

    Returns:
        dict mit keys: sources, total_articles, last_run, source_count
    """
    sources = get_sources()
    state = _load_yaml(WATCHER_STATE)
    total = sum(s.get("article_count", 0) for s in sources)

    return {
        "sources": sources,
        "total_articles": total,
        "last_run": state.get("last_run", ""),
        "source_count": len(sources),
    }


def add_source(source_data: dict) -> bool:
    """Fuegt eine neue Quelle zur Konfiguration hinzu.

    Args:
        source_data: dict mit keys: id, name, type, category, url/sender, enabled

    Returns:
        True bei Erfolg
    """
    cfg = _load_yaml(SOURCES_CONFIG)
    sources = cfg.get("sources", [])

    # ID generieren falls nicht vorhanden
    if not source_data.get("id"):
        base = source_data.get("name", "source").lower()
        base = base.replace(" ", "_").replace("-", "_")
        # Sonderzeichen entfernen
        base = "".join(c for c in base if c.isalnum() or c == "_")
        source_data["id"] = base

    # Pruefen ob ID schon existiert
    existing_ids = {s.get("id") for s in sources}
    if source_data["id"] in existing_ids:
        # Suffix anhaengen
        counter = 2
        while f"{source_data['id']}_{counter}" in existing_ids:
            counter += 1
        source_data["id"] = f"{source_data['id']}_{counter}"

    new_source = {
        "id": source_data["id"],
        "name": source_data.get("name", ""),
        "type": source_data.get("type", "web"),
        "category": source_data.get("category", "both"),
        "enabled": source_data.get("enabled", True),
    }

    if source_data.get("type") == "email":
        new_source["sender"] = source_data.get("sender", "")
    else:
        new_source["url"] = source_data.get("url", "")

    if source_data.get("note"):
        new_source["note"] = source_data["note"]

    sources.append(new_source)
    cfg["sources"] = sources

    # Config-Verzeichnis anlegen falls noetig
    SOURCES_CONFIG.parent.mkdir(parents=True, exist_ok=True)

    try:
        with open(SOURCES_CONFIG, "w", encoding="utf-8") as f:
            yaml.dump(cfg, f, default_flow_style=False, allow_unicode=True,
                      sort_keys=False)
        return True
    except Exception:
        return False


def _count_articles(category: str) -> int:
    """Zaehlt .txt-Dateien in einem Scraped-Unterordner."""
    folder = SCRAPED_DIR / category
    if not folder.is_dir():
        return 0
    return len([f for f in folder.iterdir() if f.suffix == ".txt"])


def _get_last_activity(src: dict, state: dict) -> str:
    """Ermittelt den Zeitpunkt der letzten Aktivitaet fuer eine Quelle."""
    src_id = src.get("id", "")

    if src_id == "vema_privat":
        return state.get("privat", {}).get("last_check", "")
    elif src_id == "vema_gewerbe":
        return state.get("gewerbe", {}).get("last_check", "")
    elif src_id == "vema_panorama":
        # Panorama hat keinen eigenen State-Eintrag, nutze last_run
        return state.get("last_run", "")
    elif src_id == "dvb_email":
        return state.get("dvb", {}).get("last_check", "")

    return ""


def _get_last_edition(src: dict, state: dict) -> str:
    """Gibt die letzte erkannte Edition zurueck (nur fuer VEMA)."""
    src_id = src.get("id", "")

    if src_id == "vema_privat":
        return state.get("privat", {}).get("last_edition", "")
    elif src_id == "vema_gewerbe":
        return state.get("gewerbe", {}).get("last_edition", "")
    elif src_id == "dvb_email":
        uid = state.get("dvb", {}).get("last_uid", "")
        return f"UID {uid}" if uid else ""

    return ""


def _get_article_count(src: dict, privat_count: int, gewerbe_count: int) -> int:
    """Schaetzt die Artikelanzahl pro Quelle.

    Da Artikel nicht nach Quelle getrennt gespeichert werden,
    wird nach Kategorie aufgeteilt.
    """
    cat = src.get("category", "")

    if cat == "privat":
        return privat_count
    elif cat == "gewerbe":
        return gewerbe_count
    elif cat == "both":
        return privat_count + gewerbe_count

    return 0
