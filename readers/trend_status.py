"""Liest den Trend-Research-Pipeline-Status und verwaltet Ideen-/Artikel-Review."""

import json
import re
from datetime import datetime
from pathlib import Path

import yaml

import os
_BASE = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def get_trend_status() -> dict:
    """Liest trend_status.yaml und gibt den aktuellen Status zurueck.

    Returns:
        dict mit keys: status, trend_date, week, ideas_count, ideas_approved,
        ideas_rejected, articles_created, error_message, updated_at
    """
    path = (_BASE / "output" / "trend_status.yaml")
    if not path.exists():
        return {"status": "idle"}

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception:
        return {"status": "unknown"}

    return {
        "status": data.get("status", "idle"),
        "trend_date": data.get("trend_date", ""),
        "week": data.get("week", ""),
        "started_at": data.get("started_at", ""),
        "updated_at": data.get("updated_at", ""),
        "ideas_count": data.get("ideas_count", 0),
        "ideas_approved": data.get("ideas_approved", 0),
        "ideas_rejected": data.get("ideas_rejected", 0),
        "articles_created": data.get("articles_created", []),
        "sm_campaigns": data.get("sm_campaigns", []),
        "error_message": data.get("error_message", ""),
    }


def get_trend_ideas() -> list:
    """Liest die aktuellen Trend-Ideen aus ideas.yaml.

    Returns:
        Liste von dicts mit Ideen-Daten
    """
    status = get_trend_status()
    trend_date = status.get("trend_date", "")
    if not trend_date:
        return []

    ideas_file = (_BASE / "output" / "trend_research") / trend_date / "ideas.yaml"
    if not ideas_file.exists():
        return []

    try:
        with open(ideas_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception:
        return []

    return data.get("ideas", [])


def approve_idea(trend_date: str, idea_id: str) -> bool:
    """Markiert eine Idee als genehmigt."""
    return _update_idea_status(trend_date, idea_id, "approved")


def reject_idea(trend_date: str, idea_id: str) -> bool:
    """Markiert eine Idee als abgelehnt."""
    return _update_idea_status(trend_date, idea_id, "rejected")


def reset_idea(trend_date: str, idea_id: str) -> bool:
    """Setzt eine Idee zurueck auf pending."""
    return _update_idea_status(trend_date, idea_id, "pending")


def update_idea(trend_date: str, idea_id: str, edits: dict) -> bool:
    """Aktualisiert Felder einer Idee (z.B. thema, kernbotschaft)."""
    ideas_file = (_BASE / "output" / "trend_research") / trend_date / "ideas.yaml"
    if not ideas_file.exists():
        return False

    try:
        with open(ideas_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception:
        return False

    editable_keys = (
        "thema", "kernbotschaft", "content_winkel", "zielgruppe",
        "warum_relevant", "typ", "zielkanal",
    )

    ideas = data.get("ideas", [])
    for idea in ideas:
        if idea.get("id") == idea_id:
            for key in editable_keys:
                if key in edits:
                    idea[key] = edits[key]
            idea["edited_at"] = datetime.now().isoformat()
            break
    else:
        return False

    with open(ideas_file, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)
    return True


def add_custom_idea(trend_date: str, idea_data: dict) -> dict | None:
    """Fuegt eine benutzerdefinierte Idee hinzu.

    Args:
        trend_date: Trend-Datum (YYYY-MM-DD)
        idea_data: {thema, typ, kernbotschaft, content_winkel, zielgruppe, warum_relevant}

    Returns:
        Die neue Idee als dict oder None bei Fehler
    """
    ideas_file = (_BASE / "output" / "trend_research") / trend_date / "ideas.yaml"
    if not ideas_file.exists():
        return None

    try:
        with open(ideas_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception:
        return None

    ideas = data.get("ideas", [])
    next_num = len(ideas) + 1
    typ = idea_data.get("typ", "privat")

    new_idea = {
        "id": f"idea_{next_num:02d}",
        "typ": typ,
        "thema": idea_data.get("thema", ""),
        "warum_relevant": idea_data.get("warum_relevant", "Eigenes Thema"),
        "kernbotschaft": idea_data.get("kernbotschaft", ""),
        "zielkanal": "instagram" if typ == "privat" else "linkedin",
        "zielgruppe": idea_data.get("zielgruppe", ""),
        "content_winkel": idea_data.get("content_winkel", ""),
        "research_highlights": [],
        "tiefenrecherche": {
            "zahlen_fakten": [],
            "typische_fragen": [],
            "regionale_relevanz": "",
        },
        "status": "pending",
        "created_at": datetime.now().isoformat(),
        "custom": True,
    }

    ideas.append(new_idea)
    data["ideas"] = ideas

    with open(ideas_file, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)

    # Status-Zaehler aktualisieren (Status zurueck auf ideas_ready falls reviewed)
    _sync_trend_status_counts(trend_date, ideas)

    return new_idea


def delete_idea(trend_date: str, idea_id: str) -> bool:
    """Loescht eine Idee (nur eigene/custom Ideen)."""
    ideas_file = (_BASE / "output" / "trend_research") / trend_date / "ideas.yaml"
    if not ideas_file.exists():
        return False

    try:
        with open(ideas_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception:
        return False

    ideas = data.get("ideas", [])
    original_len = len(ideas)
    ideas = [i for i in ideas if i.get("id") != idea_id]

    if len(ideas) == original_len:
        return False

    data["ideas"] = ideas

    with open(ideas_file, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)

    _sync_trend_status_counts(trend_date, ideas)
    return True


def _update_idea_status(trend_date: str, idea_id: str, new_status: str) -> bool:
    """Setzt den Status einer Idee und aktualisiert Zaehler."""
    ideas_file = (_BASE / "output" / "trend_research") / trend_date / "ideas.yaml"
    if not ideas_file.exists():
        return False

    try:
        with open(ideas_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception:
        return False

    ideas = data.get("ideas", [])
    for idea in ideas:
        if idea.get("id") == idea_id:
            idea["status"] = new_status
            idea["reviewed_at"] = datetime.now().isoformat()
            break
    else:
        return False

    with open(ideas_file, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)

    # Trend-Status aktualisieren
    _sync_trend_status_counts(trend_date, ideas)
    return True


def _sync_trend_status_counts(trend_date: str, ideas: list):
    """Aktualisiert Zaehler in trend_status.yaml basierend auf Ideen-Status."""
    status_path = (_BASE / "output" / "trend_status.yaml")
    if not status_path.exists():
        return

    try:
        with open(status_path, "r", encoding="utf-8") as f:
            status_data = yaml.safe_load(f) or {}
    except Exception:
        return

    approved = sum(1 for i in ideas if i.get("status") == "approved")
    rejected = sum(1 for i in ideas if i.get("status") == "rejected")
    pending = sum(1 for i in ideas if i.get("status") == "pending")

    status_data["ideas_approved"] = approved
    status_data["ideas_rejected"] = rejected
    status_data["updated_at"] = datetime.now().isoformat()

    # Wenn alle Ideen reviewed: Status auf "reviewed" setzen
    # Wenn noch pending: zurueck auf "ideas_ready"
    if pending == 0 and (approved + rejected) == len(ideas):
        status_data["status"] = "reviewed"
    elif pending > 0 and status_data.get("status") == "reviewed":
        status_data["status"] = "ideas_ready"

    status_data["ideas_count"] = len(ideas)

    with open(status_path, "w", encoding="utf-8") as f:
        yaml.dump(status_data, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)


# ── Artikel-Review ──────────────────────────────────────────────────────


def get_trend_articles(trend_date: str) -> list:
    """Liest alle geschriebenen Artikel fuer ein Trend-Datum.

    Returns:
        Liste von dicts mit keys: idea_id, thema, typ, word_count,
        review_status, html, written_at
    """
    articles_dir = (_BASE / "output" / "trend_research") / trend_date / "articles"
    if not articles_dir.is_dir():
        return []

    articles = []
    for entry in sorted(articles_dir.iterdir()):
        if not entry.is_dir():
            continue

        meta_file = entry / "article_meta.json"
        html_file = entry / "article.html"

        if not html_file.exists():
            continue

        # Meta lesen (oder Fallback)
        meta = {}
        if meta_file.exists():
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    meta = json.load(f)
            except Exception:
                pass

        # HTML lesen
        try:
            html = html_file.read_text(encoding="utf-8")
        except Exception:
            html = ""

        idea_id = meta.get("idea_id", entry.name.split("_")[0] + "_" + entry.name.split("_")[1]
                           if "_" in entry.name else entry.name)

        articles.append({
            "idea_id": idea_id,
            "dir_name": entry.name,
            "thema": meta.get("thema", entry.name),
            "typ": meta.get("typ", "privat"),
            "word_count": meta.get("word_count", len(html.split())),
            "review_status": meta.get("review_status", "approved"),
            "revision_count": meta.get("revision_count", 0),
            "written_at": meta.get("written_at", ""),
            "revised_at": meta.get("revised_at", ""),
            "html": html,
        })

    return articles


def approve_article(trend_date: str, idea_id: str) -> bool:
    """Markiert einen Artikel als genehmigt."""
    meta_file = _find_article_meta(trend_date, idea_id)
    if not meta_file:
        return False

    try:
        with open(meta_file, "r", encoding="utf-8") as f:
            meta = json.load(f)
        meta["review_status"] = "approved"
        meta["approved_at"] = datetime.now().isoformat()
        with open(meta_file, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def approve_all_articles(trend_date: str) -> bool:
    """Genehmigt alle ausstehenden Artikel auf einmal."""
    articles_dir = (_BASE / "output" / "trend_research") / trend_date / "articles"
    if not articles_dir.is_dir():
        return False

    count = 0
    for entry in articles_dir.iterdir():
        if not entry.is_dir():
            continue
        meta_file = entry / "article_meta.json"
        if not meta_file.exists():
            continue
        try:
            with open(meta_file, "r", encoding="utf-8") as f:
                meta = json.load(f)
            if meta.get("review_status") != "approved":
                meta["review_status"] = "approved"
                meta["approved_at"] = datetime.now().isoformat()
                with open(meta_file, "w", encoding="utf-8") as f:
                    json.dump(meta, f, ensure_ascii=False, indent=2)
                count += 1
        except Exception:
            continue

    return count > 0


def save_article_html(trend_date: str, idea_id: str, html: str) -> bool:
    """Speichert bearbeiteten HTML-Inhalt in article.html und aktualisiert article.txt."""
    article_dir = _find_article_dir(trend_date, idea_id)
    if not article_dir:
        return False

    try:
        # HTML speichern
        html_file = article_dir / "article.html"
        html_file.write_text(html, encoding="utf-8")

        # Plain-Text regenerieren
        plain_text = re.sub(r"<[^>]+>", "", html)
        plain_text = re.sub(r"\n{3,}", "\n\n", plain_text).strip()
        txt_file = article_dir / "article.txt"

        # Thema aus meta lesen fuer Header
        thema = ""
        meta_file = article_dir / "article_meta.json"
        if meta_file.exists():
            with open(meta_file, "r", encoding="utf-8") as f:
                meta = json.load(f)
            thema = meta.get("thema", "")
            # Word-Count aktualisieren
            meta["word_count"] = len(html.split())
            meta["revised_at"] = datetime.now().isoformat()
            with open(meta_file, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)

        txt_file.write_text(f"# {thema}\n\n{plain_text}", encoding="utf-8")
        return True
    except Exception:
        return False


def _find_article_dir(trend_date: str, idea_id: str) -> Path | None:
    """Findet das Artikel-Verzeichnis fuer eine Idee."""
    articles_dir = (_BASE / "output" / "trend_research") / trend_date / "articles"
    if not articles_dir.is_dir():
        return None

    for entry in articles_dir.iterdir():
        if entry.is_dir() and entry.name.startswith(idea_id + "_"):
            return entry
    return None


def _find_article_meta(trend_date: str, idea_id: str) -> Path | None:
    """Findet die article_meta.json fuer eine Idee."""
    article_dir = _find_article_dir(trend_date, idea_id)
    if not article_dir:
        return None
    meta_file = article_dir / "article_meta.json"
    return meta_file if meta_file.exists() else None
