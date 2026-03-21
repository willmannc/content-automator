"""
Scheduler - plant Posts zur optimalen Zeit ein.
"""

from datetime import datetime, timedelta
from config import OPTIMAL_POSTING_TIMES


def get_next_posting_time(platform: str, posting_times: dict = None) -> datetime:
    """
    Berechnet den nächsten optimalen Posting-Zeitpunkt für eine Plattform.

    Args:
        platform: Name der Plattform (youtube, instagram, tiktok).
        posting_times: Optionale Posting-Zeiten (aus Brand-Config). Fallback: globale Config.

    Returns:
        datetime-Objekt mit dem nächsten Posting-Zeitpunkt.
    """
    if posting_times is None:
        posting_times = OPTIMAL_POSTING_TIMES
    times = posting_times.get(platform, ["12:00"])
    now = datetime.now()

    # Finde den nächsten Zeitpunkt, der in der Zukunft liegt
    candidates = []
    for time_str in times:
        hour, minute = map(int, time_str.split(":"))

        # Heute versuchen
        candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate > now:
            candidates.append(candidate)

        # Morgen als Fallback
        candidate_tomorrow = candidate + timedelta(days=1)
        candidates.append(candidate_tomorrow)

    # Den frühesten zukünftigen Zeitpunkt wählen
    next_time = min(candidates)
    return next_time


def schedule_post(platform: str, post_data: dict, posting_times: dict = None) -> dict:
    """
    Plant einen Post für die optimale Zeit ein.

    Args:
        platform: Zielplattform.
        post_data: Dictionary mit Video-Pfad und Metadaten.
        posting_times: Optionale Posting-Zeiten (aus Brand-Config).

    Returns:
        Dictionary mit Scheduling-Infos.
    """
    posting_time = get_next_posting_time(platform, posting_times)

    scheduled = {
        "platform": platform,
        "scheduled_time": posting_time.isoformat(),
        "status": "scheduled",
        **post_data,
    }

    print(f"📅 Post geplant für {platform}: {posting_time.strftime('%d.%m.%Y um %H:%M')}")
    return scheduled


# --- Zum Testen ---
if __name__ == "__main__":
    for p in ["youtube", "instagram", "tiktok"]:
        t = get_next_posting_time(p)
        print(f"{p}: nächster Post um {t.strftime('%d.%m.%Y %H:%M')}")
