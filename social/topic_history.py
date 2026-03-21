"""
Themen-Gedaechtnis - merkt sich veroeffentlichte Themen fuer Abwechslung.

Speichert in topic_history.yaml welche Themen wann als Artikel veroeffentlicht
wurden. Der Ideator nutzt diese Historie um Wiederholungen zu vermeiden.
"""

import os
from datetime import datetime

import yaml

import config


HISTORY_FILE = os.path.join(config.TREND_OUTPUT_FOLDER, "..", "topic_history.yaml")
HISTORY_FILE = os.path.normpath(HISTORY_FILE)


def load_history() -> list:
    """Laedt die komplette Themen-Historie.

    Returns:
        Liste von dicts: [{topic, date, typ, category, keywords}]
    """
    if not os.path.exists(HISTORY_FILE):
        return []

    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception:
        return []

    return data.get("topics", [])


def get_recent_topics(weeks: int = 8) -> list:
    """Gibt Themen der letzten N Wochen zurueck.

    Args:
        weeks: Anzahl Wochen zurueckschauen (default 8)

    Returns:
        Liste von dicts mit den letzten Themen
    """
    from datetime import timedelta

    history = load_history()
    if not history:
        return []

    cutoff = datetime.now() - timedelta(weeks=weeks)

    recent = []
    for entry in history:
        try:
            entry_date = datetime.fromisoformat(entry["date"])
            if entry_date >= cutoff:
                recent.append(entry)
        except (KeyError, ValueError):
            continue

    return recent


def build_history_context(weeks: int = 8) -> str:
    """Baut einen Text-Block fuer den Ideation-Prompt.

    Args:
        weeks: Anzahl Wochen zurueckschauen

    Returns:
        Formatierter Text oder leerer String wenn keine Historie
    """
    recent = get_recent_topics(weeks)
    if not recent:
        return ""

    lines = ["### Kuerzlich veroeffentlichte Themen (letzte Wochen)"]
    lines.append("Vermeide diese Themen, AUSSER ein Thema ist in der aktuellen")
    lines.append("Recherche stark ueberrepraesentiert (mehrere News/Trends dazu).\n")

    for entry in recent:
        date_str = entry.get("date", "?")[:10]
        typ = entry.get("typ", "?")
        topic = entry.get("topic", "?")
        cat = entry.get("category", "")
        cat_str = f" [{cat}]" if cat else ""
        lines.append(f"- {date_str} ({typ}{cat_str}): {topic}")

    return "\n".join(lines)


def record_topic(topic: str, typ: str, date: str = "",
                 category: str = "", keywords: list = None):
    """Speichert ein veroeffentlichtes Thema in der Historie.

    Args:
        topic: Thema/Titel des Artikels
        typ: "privat" oder "gewerbe"
        date: ISO-Datum (default: jetzt)
        category: WordPress-Kategorie (optional)
        keywords: Liste von Schlagwoertern (optional)
    """
    history = load_history()

    entry = {
        "topic": topic,
        "typ": typ,
        "date": date or datetime.now().isoformat(),
        "category": category,
        "keywords": keywords or [],
    }

    history.append(entry)

    # Maximal 100 Eintraege behalten (ca. 2 Jahre bei 4/Woche)
    if len(history) > 100:
        history = history[-100:]

    data = {"topics": history, "updated_at": datetime.now().isoformat()}

    os.makedirs(os.path.dirname(HISTORY_FILE), exist_ok=True)
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)


def backfill_from_existing():
    """Scannt bestehende Trend-Artikel und fuellt die Historie auf.

    Durchsucht output/trend_research/*/articles/*/wp_draft.json
    """
    import json
    import glob

    pattern = os.path.join(config.TREND_OUTPUT_FOLDER, "*", "articles", "*", "wp_draft.json")
    drafts = glob.glob(pattern)

    if not drafts:
        print("Keine bestehenden Artikel gefunden.")
        return

    history = load_history()
    existing_topics = {e["topic"] for e in history}

    added = 0
    for draft_path in sorted(drafts):
        try:
            with open(draft_path, "r", encoding="utf-8") as f:
                info = json.load(f)
        except Exception:
            continue

        title = info.get("title", "")
        if not title or title in existing_topics:
            continue

        history.append({
            "topic": title,
            "typ": info.get("typ", ""),
            "date": info.get("created_at", ""),
            "category": "",
            "keywords": [],
        })
        existing_topics.add(title)
        added += 1

    if added:
        if len(history) > 100:
            history = history[-100:]

        data = {"topics": history, "updated_at": datetime.now().isoformat()}
        os.makedirs(os.path.dirname(HISTORY_FILE), exist_ok=True)
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True,
                      sort_keys=False)

    print(f"Backfill: {added} Themen zur Historie hinzugefuegt (gesamt: {len(history)})")
