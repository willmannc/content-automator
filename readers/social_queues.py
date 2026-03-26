import yaml
from pathlib import Path
from datetime import datetime
import os

SOCIAL_PATH = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOCIAL_CAMPAIGNS = SOCIAL_PATH / "campaigns"

QUEUES = {
    "instagram": ("Instagram", "instagram_queue.yaml"),
    "instagram_stories": ("Instagram Stories", "instagram_story_queue.yaml"),
    "linkedin": ("LinkedIn", "linkedin_queue.yaml"),
    "tiktok": ("TikTok", "tiktok_queue.yaml"),
    "youtube": ("YouTube", "youtube_queue.yaml"),
}


def get_queue(platform):
    """Laedt eine Plattform-Queue aus YAML."""
    entry = QUEUES.get(platform)
    if not entry:
        return []
    _, filename = entry
    path = SOCIAL_PATH / filename
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data if isinstance(data, list) else []


def get_all_queues():
    """Laedt alle Queues."""
    result = {}
    for key, (name, _) in QUEUES.items():
        entries = get_queue(key)
        result[key] = {"name": name, "entries": entries}
    return result


def get_stats():
    """Zaehlt Queue-Eintraege pro Plattform nach Status."""
    stats = {}
    for key, (name, _) in QUEUES.items():
        entries = get_queue(key)
        stats[key] = {
            "name": name,
            "total": len(entries),
            "scheduled": sum(1 for e in entries if e.get("status") == "scheduled"),
            "posted": sum(1 for e in entries if e.get("status") in ("posted", "published")),
            "failed": sum(1 for e in entries if e.get("status") == "failed"),
        }
    return stats


def get_all_scheduled() -> list:
    """Alle geplanten (noch nicht geposteten) Posts plattformuebergreifend, sortiert nach Datum."""
    scheduled = []
    for key, (name, filename) in QUEUES.items():
        if key == "instagram_stories":
            continue  # Stories separat
        path = SOCIAL_PATH / filename
        if not path.exists():
            continue
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if not isinstance(data, list):
            continue
        for i, e in enumerate(data):
            if e.get("status") == "scheduled":
                scheduled.append({
                    "platform": key,
                    "platform_name": name,
                    "queue_index": i,
                    "campaign_id": e.get("campaign_id", ""),
                    "post_type": e.get("post_type", ""),
                    "scheduled_at": e.get("scheduled_at", ""),
                    "post_dir": e.get("post_dir", ""),
                })
    scheduled.sort(key=lambda x: x.get("scheduled_at", ""))
    return scheduled


def reschedule_post(platform: str, queue_index: int, new_scheduled_at: str) -> bool:
    """Aendert scheduled_at eines Queue-Eintrags."""
    entry = QUEUES.get(platform)
    if not entry:
        return False
    _, filename = entry
    path = SOCIAL_PATH / filename
    if not path.exists():
        return False

    with open(path, "r", encoding="utf-8") as f:
        queue = yaml.safe_load(f) or []

    if queue_index < 0 or queue_index >= len(queue):
        return False

    e = queue[queue_index]
    if e.get("status") != "scheduled":
        return False

    old_at = e.get("scheduled_at", "")
    e["scheduled_at"] = new_scheduled_at

    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(queue, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)

    # Story-Queue mitsynchronisieren (Instagram)
    if platform == "instagram":
        _reschedule_stories(e.get("post_dir", ""), old_at, new_scheduled_at)

    # post_info.yaml aktualisieren
    _update_post_info_schedule(e.get("post_dir", ""), new_scheduled_at)

    return True


def unschedule_post(platform: str, queue_index: int) -> bool:
    """Entfernt einen Queue-Eintrag (setzt status auf 'cancelled')."""
    entry = QUEUES.get(platform)
    if not entry:
        return False
    _, filename = entry
    path = SOCIAL_PATH / filename
    if not path.exists():
        return False

    with open(path, "r", encoding="utf-8") as f:
        queue = yaml.safe_load(f) or []

    if queue_index < 0 or queue_index >= len(queue):
        return False

    e = queue[queue_index]
    if e.get("status") != "scheduled":
        return False

    e["status"] = "cancelled"
    e["cancelled_at"] = datetime.now().isoformat()

    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(queue, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)

    # Story-Queue: zugehoerige Stories ebenfalls stornieren (Instagram)
    if platform == "instagram":
        _cancel_stories(e.get("post_dir", ""))

    # post_info.yaml zuruecksetzen auf approved
    _update_post_info_schedule(e.get("post_dir", ""), None)

    return True


def _reschedule_stories(post_dir: str, old_at: str, new_at: str):
    """Synchronisiert Story-Queue bei Umplanung."""
    path = SOCIAL_PATH / "instagram_story_queue.yaml"
    if not path.exists():
        return
    with open(path, "r", encoding="utf-8") as f:
        queue = yaml.safe_load(f) or []

    changed = False
    for e in queue:
        if e.get("post_dir") == post_dir and e.get("status") == "scheduled":
            e["scheduled_at"] = new_at
            changed = True

    if changed:
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(queue, f, default_flow_style=False, allow_unicode=True,
                      sort_keys=False)


def _cancel_stories(post_dir: str):
    """Storniert zugehoerige Stories in der Story-Queue."""
    path = SOCIAL_PATH / "instagram_story_queue.yaml"
    if not path.exists():
        return
    with open(path, "r", encoding="utf-8") as f:
        queue = yaml.safe_load(f) or []

    changed = False
    for e in queue:
        if e.get("post_dir") == post_dir and e.get("status") == "scheduled":
            e["status"] = "cancelled"
            e["cancelled_at"] = datetime.now().isoformat()
            changed = True

    if changed:
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(queue, f, default_flow_style=False, allow_unicode=True,
                      sort_keys=False)


def _update_post_info_schedule(post_dir: str, scheduled_at: str | None):
    """Aktualisiert post_info.yaml bei Reschedule/Unschedule."""
    from pathlib import Path
    info_file = Path(post_dir) / "post_info.yaml"
    if not info_file.exists():
        return
    with open(info_file, "r", encoding="utf-8") as f:
        info = yaml.safe_load(f) or {}

    if scheduled_at is None:
        # Unschedule: zurueck auf approved
        info["status"] = "approved"
        info.pop("scheduled_at", None)
    else:
        info["scheduled_at"] = scheduled_at

    with open(info_file, "w", encoding="utf-8") as f:
        yaml.dump(info, f, default_flow_style=False, allow_unicode=True)


def get_campaigns():
    """Laedt Campaign-Metadaten aus campaigns/*/campaign.yaml.
    Ergaenzt Beschreibung und Suchtext aus Post-Captions."""
    if not SOCIAL_CAMPAIGNS.exists():
        return []
    campaigns = []
    for folder in sorted(SOCIAL_CAMPAIGNS.iterdir(), reverse=True):
        if folder.name.startswith("_"):
            continue
        meta_file = folder / "campaign.yaml"
        if not meta_file.exists():
            continue
        try:
            with open(meta_file, "r", encoding="utf-8") as f:
                meta = yaml.safe_load(f)
            if isinstance(meta, dict):
                meta["folder"] = folder.name
                desc, search = _get_campaign_description(folder)
                meta["description"] = desc
                meta["search_text"] = search
                campaigns.append(meta)
        except Exception:
            continue
    return campaigns[:20]


def _get_campaign_description(campaign_folder):
    """Extrahiert Kurzbeschreibungen aller Posts und Suchtext."""
    posts_dir = campaign_folder / "posts"
    if not posts_dir.is_dir():
        return [], ""

    post_summaries = []
    all_texts = []
    for post_dir in sorted(posts_dir.iterdir()):
        if not post_dir.is_dir():
            continue

        # Caption als Hauptquelle
        caption = ""
        cap_file = post_dir / "caption.txt"
        if cap_file.exists():
            try:
                caption = cap_file.read_text(encoding="utf-8", errors="replace")
                all_texts.append(caption)
            except Exception:
                pass

        # texte.txt als Fallback und fuer Suchindex
        text_file = post_dir / "texte.txt"
        if text_file.exists():
            try:
                text = text_file.read_text(encoding="utf-8", errors="replace")
                all_texts.append(text)
                if not caption:
                    caption = text
            except Exception:
                pass

        if caption:
            # Erste nicht-leere Zeile als Kurzbeschreibung
            first_line = ""
            for line in caption.split("\n"):
                line = line.strip()
                if line and not line.startswith("#"):
                    first_line = line[:100]
                    break
            if first_line:
                post_name = post_dir.name.replace("post_", "").replace("_", " ").strip()
                post_summaries.append({
                    "name": post_name,
                    "text": first_line,
                })

    search_text = " ".join(all_texts)[:3000].lower()
    return post_summaries, search_text


def get_archived_campaigns(archive_type=None):
    """Laedt archivierte Campaigns aus campaigns/_archiv/{type}/.

    Liest zusaetzlich die Post-Status aus post_info.yaml Dateien,
    um granulare Status-Infos pro Kampagne zu liefern.
    """
    archiv_dir = SOCIAL_CAMPAIGNS / "_archiv"
    if not archiv_dir.exists():
        return {}

    types = [archive_type] if archive_type else ["rejected", "scheduled", "posted"]
    result = {}
    for atype in types:
        type_dir = archiv_dir / atype
        if not type_dir.is_dir():
            result[atype] = []
            continue
        campaigns = []
        for folder in sorted(type_dir.iterdir(), reverse=True):
            if not folder.is_dir():
                continue
            meta_file = folder / "campaign.yaml"
            if not meta_file.exists():
                continue
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    meta = yaml.safe_load(f)
                if isinstance(meta, dict):
                    meta["folder"] = f"_archiv/{atype}/{folder.name}"
                    meta["post_stats"] = _count_post_statuses(folder)
                    desc, search = _get_campaign_description(folder)
                    meta["description"] = desc
                    meta["search_text"] = search
                    campaigns.append(meta)
            except Exception:
                continue
        result[atype] = campaigns
    return result


def _count_post_statuses(campaign_folder):
    """Zaehlt Post-Status aus post_info.yaml Dateien einer Kampagne."""
    posts_dir = campaign_folder / "posts"
    if not posts_dir.is_dir():
        return {}
    counts = {}
    for post_dir in posts_dir.iterdir():
        if not post_dir.is_dir():
            continue
        info_file = post_dir / "post_info.yaml"
        if info_file.exists():
            try:
                with open(info_file, "r", encoding="utf-8") as f:
                    info = yaml.safe_load(f) or {}
                st = info.get("status", "generated")
            except Exception:
                st = "generated"
        else:
            st = "generated"
        counts[st] = counts.get(st, 0) + 1
    return counts
