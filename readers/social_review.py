"""
Social Media Review & Scheduling Reader.

Verwaltet den Review-Workflow für Newsletter-Campaigns:
- Posts genehmigen/ablehnen
- Posts schedulen (in Queue-YAML schreiben)
- Review-Zusammenfassung pro Campaign
"""

from datetime import datetime
from pathlib import Path

import yaml

from pathlib import Path; import os; SOCIAL_PATH = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); SOCIAL_CAMPAIGNS = SOCIAL_PATH / "campaigns"


def get_campaign_review_summary(campaign_id: str) -> dict:
    """Zusammenfassung des Review-Status einer Campaign.

    Returns:
        {
            total: int,
            approved: int,
            rejected: int,
            pending: int,
            generated: int,
            failed: int,
            all_reviewed: bool,
        }
    """
    campaign_dir = SOCIAL_CAMPAIGNS / campaign_id
    posts_dir = campaign_dir / "posts"

    summary = {
        "total": 0, "approved": 0, "rejected": 0,
        "pending": 0, "generated": 0, "failed": 0,
        "all_reviewed": False,
    }

    if not posts_dir.is_dir():
        return summary

    for post_dir in sorted(posts_dir.iterdir()):
        if not post_dir.is_dir():
            continue

        info_file = post_dir / "post_info.yaml"
        if not info_file.exists():
            continue

        summary["total"] += 1

        with open(info_file, "r", encoding="utf-8") as f:
            info = yaml.safe_load(f) or {}

        status = info.get("status", "generated")
        if status == "approved":
            summary["approved"] += 1
        elif status == "rejected":
            summary["rejected"] += 1
        elif status == "failed":
            summary["failed"] += 1
        elif status in ("generated", "text_generated", "text_approved"):
            summary["generated"] += 1
        else:
            summary["pending"] += 1

    reviewable = summary["generated"] + summary["approved"] + summary["rejected"]
    summary["all_reviewed"] = (
        summary["total"] > 0
        and summary["generated"] == 0
        and summary["pending"] == 0
    )

    return summary


def approve_post(campaign_id: str, post_name: str) -> bool:
    """Markiert einen Post als genehmigt."""
    info_file = SOCIAL_CAMPAIGNS / campaign_id / "posts" / post_name / "post_info.yaml"
    if not info_file.exists():
        return False

    with open(info_file, "r", encoding="utf-8") as f:
        info = yaml.safe_load(f) or {}

    info["status"] = "approved"
    info["reviewed_at"] = datetime.now().isoformat()

    with open(info_file, "w", encoding="utf-8") as f:
        yaml.dump(info, f, default_flow_style=False, allow_unicode=True)

    return True


def reject_post(campaign_id: str, post_name: str, feedback: str = "") -> bool:
    """Markiert einen Post als abgelehnt mit optionalem Feedback."""
    info_file = SOCIAL_CAMPAIGNS / campaign_id / "posts" / post_name / "post_info.yaml"
    if not info_file.exists():
        return False

    with open(info_file, "r", encoding="utf-8") as f:
        info = yaml.safe_load(f) or {}

    info["status"] = "rejected"
    info["reviewed_at"] = datetime.now().isoformat()
    if feedback:
        info["rejection_feedback"] = feedback

    with open(info_file, "w", encoding="utf-8") as f:
        yaml.dump(info, f, default_flow_style=False, allow_unicode=True)

    return True


def schedule_post(campaign_id: str, post_name: str, platform: str,
                  scheduled_at: str) -> bool:
    """Schreibt einen genehmigten Post in die Queue-YAML.

    Args:
        scheduled_at: ISO-Format datetime string (z.B. "2026-02-25T08:00:00")
    """
    post_dir = SOCIAL_CAMPAIGNS / campaign_id / "posts" / post_name

    # Post-Info lesen
    info_file = post_dir / "post_info.yaml"
    if not info_file.exists():
        return False

    with open(info_file, "r", encoding="utf-8") as f:
        info = yaml.safe_load(f) or {}

    # Post-Typ bestimmen
    post_type = info.get("type", "carousel")

    # Dateien sammeln
    images = sorted(
        str(p.name) for p in post_dir.iterdir()
        if p.suffix == ".png" and p.name not in ("story.png", "reel_cover.png")
    )

    # Queue-Eintrag bauen
    entry = {
        "campaign_id": campaign_id,
        "post_dir": str(post_dir),
        "post_type": post_type,
        "scheduled_at": scheduled_at,
        "status": "scheduled",
        "images": images,
    }

    # Caption lesen
    caption_file = post_dir / "caption.txt"
    if caption_file.exists():
        entry["caption"] = caption_file.read_text(encoding="utf-8").strip()

    # First Comment (Instagram)
    first_comment_file = post_dir / "first_comment.txt"
    if first_comment_file.exists():
        entry["first_comment"] = first_comment_file.read_text(encoding="utf-8").strip()

    # In Queue-Datei schreiben
    queue_file = SOCIAL_PATH / f"{platform}_queue.yaml"
    queue = []
    if queue_file.exists():
        with open(queue_file, "r", encoding="utf-8") as f:
            queue = yaml.safe_load(f) or []

    queue.append(entry)

    with open(queue_file, "w", encoding="utf-8") as f:
        yaml.dump(queue, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)

    # Instagram: automatisch Story-Serie schedulen
    if platform == "instagram" and post_type in ("carousel", "single_image"):
        _schedule_story_series(campaign_id, post_dir, images, post_type,
                               scheduled_at)

    # Post-Info aktualisieren
    info["status"] = "scheduled"
    info["scheduled_at"] = scheduled_at
    with open(info_file, "w", encoding="utf-8") as f:
        yaml.dump(info, f, default_flow_style=False, allow_unicode=True)

    # Campaign-Status aktualisieren wenn alle Posts gescheduled/rejected
    _update_campaign_status_if_done(campaign_id)

    return True


def _schedule_story_series(campaign_id: str, post_dir: Path, images: list,
                           post_type: str, scheduled_at: str):
    """Schreibt Bilder eines Instagram-Posts als Story-Serie in die Story-Queue.

    Carousel: alle Slide-Bilder als einzelne Stories (gleicher Zeitpunkt).
    Single-Image: das eine Bild als Story.
    Alle Stories bekommen den gleichen scheduled_at - der Scheduler postet
    sie dann direkt hintereinander mit kurzer Pause.
    """
    if not images:
        return

    story_queue_file = SOCIAL_PATH / "instagram_story_queue.yaml"
    story_queue = []
    if story_queue_file.exists():
        with open(story_queue_file, "r", encoding="utf-8") as f:
            story_queue = yaml.safe_load(f) or []

    for i, img_name in enumerate(images):
        story_entry = {
            "campaign_id": campaign_id,
            "post_dir": str(post_dir),
            "story_path": str(post_dir / img_name),
            "scheduled_at": scheduled_at,
            "status": "scheduled",
            "created_at": datetime.now().isoformat(),
        }
        story_queue.append(story_entry)

    with open(story_queue_file, "w", encoding="utf-8") as f:
        yaml.dump(story_queue, f, default_flow_style=False, allow_unicode=True,
                  sort_keys=False)


def _update_campaign_status_if_done(campaign_id: str):
    """Setzt Campaign-Status auf 'scheduled' wenn alle Posts gescheduled/rejected."""
    campaign_dir = SOCIAL_CAMPAIGNS / campaign_id
    posts_dir = campaign_dir / "posts"
    campaign_yaml = campaign_dir / "campaign.yaml"
    if not posts_dir.is_dir() or not campaign_yaml.exists():
        return

    all_done = True
    for post_dir in posts_dir.iterdir():
        if not post_dir.is_dir():
            continue
        info_file = post_dir / "post_info.yaml"
        if not info_file.exists():
            continue
        with open(info_file, "r", encoding="utf-8") as f:
            info = yaml.safe_load(f) or {}
        status = info.get("status", "")
        if status not in ("scheduled", "rejected"):
            all_done = False
            break

    if all_done:
        with open(campaign_yaml, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        data["status"] = "scheduled"
        data["updated_at"] = datetime.now().isoformat()
        with open(campaign_yaml, "w", encoding="utf-8") as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True,
                      sort_keys=False)


def schedule_campaign(campaign_id: str, times: dict = None) -> dict:
    """Scheduled alle genehmigten Posts einer Campaign.

    Args:
        times: Optional dict mit {post_name: scheduled_at} Zuordnungen.
               Wenn nicht angegeben, werden Standard-Zeiten verwendet.

    Returns:
        {scheduled: int, skipped: int, errors: [str]}
    """
    campaign_dir = SOCIAL_CAMPAIGNS / campaign_id
    posts_dir = campaign_dir / "posts"
    result = {"scheduled": 0, "skipped": 0, "errors": []}

    if not posts_dir.is_dir():
        result["errors"].append("Posts-Verzeichnis nicht gefunden")
        return result

    # Alle Posts durchgehen
    for post_dir in sorted(posts_dir.iterdir()):
        if not post_dir.is_dir():
            continue

        post_name = post_dir.name
        info_file = post_dir / "post_info.yaml"
        if not info_file.exists():
            continue

        with open(info_file, "r", encoding="utf-8") as f:
            info = yaml.safe_load(f) or {}

        # Nur genehmigte Posts schedulen
        if info.get("status") != "approved":
            result["skipped"] += 1
            continue

        platform = info.get("platform", "instagram")

        # Zeitpunkt bestimmen
        if times and post_name in times:
            scheduled_at = times[post_name]
        else:
            result["skipped"] += 1
            continue

        ok = schedule_post(campaign_id, post_name, platform, scheduled_at)
        if ok:
            result["scheduled"] += 1
        else:
            result["errors"].append(f"Fehler bei {post_name}")

    return result


def get_default_posting_times(campaign_id: str) -> list:
    """Generiert Vorschlags-Zeiten fuer alle genehmigten Posts.

    Returns:
        [{post_name, platform, suggested_at, title}]
    """
    campaign_dir = SOCIAL_CAMPAIGNS / campaign_id
    posts_dir = campaign_dir / "posts"
    suggestions = []

    if not posts_dir.is_dir():
        return suggestions

    # Standard-Zeiten pro Plattform
    default_times = {
        "linkedin": ["07:30", "12:00", "17:30"],
        "instagram": ["08:00", "12:00", "19:00"],
    }

    platform_counters = {"linkedin": 0, "instagram": 0}
    base_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    for post_dir in sorted(posts_dir.iterdir()):
        if not post_dir.is_dir():
            continue

        info_file = post_dir / "post_info.yaml"
        if not info_file.exists():
            continue

        with open(info_file, "r", encoding="utf-8") as f:
            info = yaml.safe_load(f) or {}

        if info.get("status") != "approved":
            continue

        platform = info.get("platform", "instagram")
        times = default_times.get(platform, ["12:00"])
        idx = platform_counters.get(platform, 0)

        # Auf verschiedene Tage verteilen
        day_offset = idx // len(times) + 1
        time_idx = idx % len(times)
        time_str = times[time_idx]

        from datetime import timedelta
        suggested = base_date + timedelta(days=day_offset)
        h, m = map(int, time_str.split(":"))
        suggested = suggested.replace(hour=h, minute=m)

        suggestions.append({
            "post_name": post_dir.name,
            "platform": platform,
            "suggested_at": suggested.isoformat(),
            "title": info.get("article_title", post_dir.name),
        })

        platform_counters[platform] = idx + 1

    return suggestions
