"""
YouTube Scheduler - Zeitgesteuerte Veröffentlichung von YouTube Shorts.

Posts werden in einer YAML-Queue gespeichert und zum geplanten
Zeitpunkt automatisch veröffentlicht.
"""

import os
import time

import yaml
from datetime import datetime, timedelta

from config import CAMPAIGNS_FOLDER


# Optimale YouTube-Zeiten (Stunde, Minute)
OPTIMAL_TIMES = [
    (15, 0),    # Nachmittag
    (12, 0),    # Mittag
    (18, 0),    # Abend
]


class YouTubeScheduler:
    """Plant und führt YouTube-Shorts zeitgesteuert aus."""

    def __init__(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        self.queue_file = os.path.join(base_dir, "youtube_queue.yaml")

    # ──────────────────────────────────────────────────────────
    #  Zeitplanung
    # ──────────────────────────────────────────────────────────

    def suggest_posting_times(self, num_posts: int,
                               start_date: datetime = None) -> list:
        """Schlägt optimale YouTube Posting-Zeiten vor."""
        if start_date is None:
            start_date = datetime.now().replace(
                hour=0, minute=0, second=0, microsecond=0
            ) + timedelta(days=1)

        times = []
        current_day = start_date
        time_index = 0

        while len(times) < num_posts:
            # YouTube Shorts: alle Tage, bevorzugt Werktage
            hour, minute = OPTIMAL_TIMES[time_index % len(OPTIMAL_TIMES)]
            post_time = current_day.replace(hour=hour, minute=minute)

            if post_time > datetime.now():
                times.append(post_time)

            current_day += timedelta(days=1)

            if current_day > start_date + timedelta(days=90):
                break

        return times

    # ──────────────────────────────────────────────────────────
    #  Queue-Management
    # ──────────────────────────────────────────────────────────

    def add_to_queue(self, campaign_id: str, post_index: int,
                      post_dir: str, post_type: str,
                      scheduled_at: datetime) -> dict:
        """Fügt einen Post zur YouTube-Queue hinzu."""
        queue = self._load_queue()

        entry = {
            "campaign_id": campaign_id,
            "post_index": post_index,
            "post_dir": post_dir,
            "post_type": post_type,
            "scheduled_at": scheduled_at.isoformat(),
            "status": "scheduled",
            "created_at": datetime.now().isoformat(),
        }

        queue.append(entry)
        self._save_queue(queue)
        return entry

    def get_queue(self, status: str = None) -> list:
        """Gibt die aktuelle Queue zurück."""
        queue = self._load_queue()
        if status:
            queue = [e for e in queue if e.get("status") == status]
        return queue

    def get_pending(self) -> list:
        """Gibt alle fälligen Posts zurück."""
        now = datetime.now()
        queue = self._load_queue()
        pending = []
        for e in queue:
            if e.get("status") != "scheduled":
                continue
            scheduled_at = e.get("scheduled_at", "")
            if not scheduled_at:
                continue
            try:
                scheduled_dt = datetime.fromisoformat(scheduled_at)
            except (ValueError, TypeError):
                continue
            if scheduled_dt <= now:
                pending.append(e)
        return pending

    # ──────────────────────────────────────────────────────────
    #  Queue ausführen
    # ──────────────────────────────────────────────────────────

    def process_queue(self) -> list:
        """Verarbeitet alle fälligen YouTube-Posts."""
        from youtube_publisher import YouTubePublisher
        publisher = YouTubePublisher()

        if not publisher.is_configured():
            return [{"success": False, "error": "YouTube nicht konfiguriert"}]

        queue = self._load_queue()
        results = []
        now = datetime.now().isoformat()

        for i, entry in enumerate(queue):
            if entry.get("status") != "scheduled":
                continue
            if entry.get("scheduled_at", "") > now:
                continue

            post_dir = entry.get("post_dir", "")

            print(f"  Veröffentliche auf YouTube: {os.path.basename(post_dir)}...")

            try:
                result = publisher.publish_campaign_reel(post_dir)
                entry["status"] = "published"
                entry["published_at"] = datetime.now().isoformat()
                entry["video_id"] = result.get("video_id", "")
                results.append({"post_dir": post_dir, "success": True, **result})
                print(f"  ✅ Veröffentlicht!")
            except Exception as e:
                entry["status"] = "failed"
                entry["error"] = str(e)
                entry["failed_at"] = datetime.now().isoformat()
                results.append({"post_dir": post_dir, "success": False, "error": str(e)})
                print(f"  ❌ Fehler: {e}")

            self._save_queue(queue)

            if i < len(queue) - 1:
                print("  Warte 10 Sekunden...")
                time.sleep(10)

        return results

    def publish_now(self, post_dir: str) -> dict:
        """Veröffentlicht einen einzelnen YouTube Short sofort."""
        from youtube_publisher import YouTubePublisher
        publisher = YouTubePublisher()

        if not publisher.is_configured():
            raise RuntimeError(
                "YouTube nicht konfiguriert. "
                "Führe zuerst aus: python main.py --youtube-auth"
            )

        return publisher.publish_campaign_reel(post_dir)

    # ──────────────────────────────────────────────────────────
    #  Interne Hilfsfunktionen
    # ──────────────────────────────────────────────────────────

    def _load_queue(self) -> list:
        if os.path.exists(self.queue_file):
            with open(self.queue_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                return data if isinstance(data, list) else []
        return []

    def _save_queue(self, queue: list):
        os.makedirs(os.path.dirname(self.queue_file), exist_ok=True)
        with open(self.queue_file, "w", encoding="utf-8") as f:
            yaml.dump(queue, f, default_flow_style=False,
                      allow_unicode=True, sort_keys=False)
