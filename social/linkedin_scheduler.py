"""
LinkedIn Scheduler - Zeitgesteuerte Veröffentlichung von Posts.

Optimale Posting-Zeiten für LinkedIn (B2B, DACH-Raum):
- Dienstag bis Donnerstag
- 8:00-10:00 Uhr und 17:00-18:00 Uhr
- Montag und Freitag als Ausweich-Tage

Das Scheduling nutzt die APScheduler-Bibliothek für zeitgesteuerte
Ausführung. Posts werden in einer Queue (YAML) gespeichert und
zum geplanten Zeitpunkt automatisch veröffentlicht.
"""

import os
import yaml
from datetime import datetime, timedelta

from config import CAMPAIGNS_FOLDER


# Optimale Posting-Zeiten (Stunde, Minute) - sortiert nach Priorität
OPTIMAL_TIMES = [
    (8, 30),    # Morgens: Pendler, Büro-Start
    (17, 30),   # Abends: Feierabend-Scroll
    (9, 0),     # Vormittag
    (12, 0),    # Mittagspause
    (10, 0),    # Später Vormittag
]

# Beste Wochentage (0=Mo, 1=Di, ..., 6=So) - sortiert nach Priorität
BEST_DAYS = [1, 2, 3, 0, 4]  # Di, Mi, Do, Mo, Fr


class LinkedInScheduler:
    """Plant und führt LinkedIn-Posts zeitgesteuert aus."""

    def __init__(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        self.queue_file = os.path.join(base_dir, "linkedin_queue.yaml")

    # ──────────────────────────────────────────────────────────
    #  Zeitplanung
    # ──────────────────────────────────────────────────────────

    def suggest_posting_times(self, num_posts: int,
                               start_date: datetime = None) -> list:
        """
        Schlägt optimale Posting-Zeiten für eine Anzahl Posts vor.

        Args:
            num_posts: Anzahl der zu planenden Posts
            start_date: Frühestes Datum (default: morgen)

        Returns:
            Liste von datetime-Objekten mit den vorgeschlagenen Zeiten
        """
        if start_date is None:
            start_date = datetime.now() + timedelta(days=1)
            # Auf nächsten Werktag setzen
            while start_date.weekday() > 4:  # Sa/So überspringen
                start_date += timedelta(days=1)

        times = []
        current_date = start_date
        time_index = 0

        while len(times) < num_posts:
            weekday = current_date.weekday()

            # Nur Werktage (Mo-Fr), bevorzugt Di-Do
            if weekday <= 4:
                hour, minute = OPTIMAL_TIMES[time_index % len(OPTIMAL_TIMES)]
                post_time = current_date.replace(
                    hour=hour, minute=minute, second=0, microsecond=0
                )

                # Nur zukünftige Zeiten
                if post_time > datetime.now():
                    times.append(post_time)
                    time_index += 1

                    # Max 1 Post pro Tag (für organische Reichweite)
                    current_date += timedelta(days=1)
                    continue

            current_date += timedelta(days=1)

            # Sicherheitsabbruch
            if current_date > start_date + timedelta(days=60):
                break

        return times

    def format_schedule(self, times: list) -> str:
        """Formatiert die geplanten Zeiten für die Anzeige."""
        wochentage = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
        lines = []
        for i, t in enumerate(times, 1):
            wt = wochentage[t.weekday()]
            lines.append(
                f"  {i}. {wt}, {t.strftime('%d.%m.%Y')} um {t.strftime('%H:%M')} Uhr"
            )
        return "\n".join(lines)

    # ──────────────────────────────────────────────────────────
    #  Queue-Management
    # ──────────────────────────────────────────────────────────

    def add_to_queue(self, campaign_id: str, post_index: int,
                      post_dir: str, post_type: str,
                      scheduled_at: datetime) -> dict:
        """
        Fügt einen Post zur Veröffentlichungs-Queue hinzu.

        Returns:
            Das Queue-Element
        """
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
        """Gibt die aktuelle Queue zurück, optional gefiltert."""
        queue = self._load_queue()
        if status:
            queue = [e for e in queue if e.get("status") == status]
        return queue

    def get_pending(self) -> list:
        """Gibt alle fälligen Posts zurück (scheduled_at <= jetzt)."""
        now = datetime.now().isoformat()
        queue = self._load_queue()
        return [
            e for e in queue
            if e.get("status") == "scheduled" and e.get("scheduled_at", "") <= now
        ]

    def mark_published(self, index: int, post_urn: str = ""):
        """Markiert einen Queue-Eintrag als veröffentlicht."""
        queue = self._load_queue()
        if 0 <= index < len(queue):
            queue[index]["status"] = "published"
            queue[index]["published_at"] = datetime.now().isoformat()
            if post_urn:
                queue[index]["post_urn"] = post_urn
            self._save_queue(queue)

    def mark_failed(self, index: int, error: str = ""):
        """Markiert einen Queue-Eintrag als fehlgeschlagen."""
        queue = self._load_queue()
        if 0 <= index < len(queue):
            queue[index]["status"] = "failed"
            queue[index]["error"] = error
            queue[index]["failed_at"] = datetime.now().isoformat()
            self._save_queue(queue)

    # ──────────────────────────────────────────────────────────
    #  Queue ausführen
    # ──────────────────────────────────────────────────────────

    def process_queue(self) -> list:
        """
        Verarbeitet alle fälligen Posts in der Queue.

        Returns:
            Liste der Ergebnisse [{post_dir, success, error?}]
        """
        from linkedin_publisher import LinkedInPublisher
        publisher = LinkedInPublisher()

        if not publisher.is_configured():
            return [{"success": False, "error": "LinkedIn nicht konfiguriert"}]

        queue = self._load_queue()
        results = []
        now = datetime.now().isoformat()

        for i, entry in enumerate(queue):
            if entry.get("status") != "scheduled":
                continue
            if entry.get("scheduled_at", "") > now:
                continue

            post_dir = entry.get("post_dir", "")
            post_type = entry.get("post_type", "")

            print(f"  Veröffentliche: {os.path.basename(post_dir)} ({post_type})...")

            try:
                result = publisher.publish_campaign_post(post_dir, post_type)
                self.mark_published(i, result.get("post_urn", ""))
                results.append({
                    "post_dir": post_dir,
                    "success": True,
                    "post_urn": result.get("post_urn", ""),
                })
                print(f"  ✅ Veröffentlicht!")
            except Exception as e:
                self.mark_failed(i, str(e))
                results.append({
                    "post_dir": post_dir,
                    "success": False,
                    "error": str(e),
                })
                print(f"  ❌ Fehler: {e}")

        return results

    def publish_now(self, post_dir: str, post_type: str) -> dict:
        """Veröffentlicht einen einzelnen Post sofort."""
        from linkedin_publisher import LinkedInPublisher
        publisher = LinkedInPublisher()

        if not publisher.is_configured():
            raise RuntimeError("LinkedIn nicht konfiguriert. "
                             "Führe zuerst 'python linkedin_auth.py' aus.")

        return publisher.publish_campaign_post(post_dir, post_type)

    # ──────────────────────────────────────────────────────────
    #  Interne Hilfsfunktionen
    # ──────────────────────────────────────────────────────────

    def _load_queue(self) -> list:
        """Lädt die Queue aus der YAML-Datei."""
        if os.path.exists(self.queue_file):
            with open(self.queue_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                return data if isinstance(data, list) else []
        return []

    def _save_queue(self, queue: list):
        """Speichert die Queue in die YAML-Datei."""
        os.makedirs(os.path.dirname(self.queue_file), exist_ok=True)
        with open(self.queue_file, "w", encoding="utf-8") as f:
            yaml.dump(queue, f, default_flow_style=False,
                      allow_unicode=True, sort_keys=False)
