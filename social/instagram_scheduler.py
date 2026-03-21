"""
Instagram Scheduler - Plant und verwaltet Instagram-Posts in einer Queue.

Posts können sofort oder zu optimalen Zeiten veröffentlicht werden.
Die Queue wird in einer YAML-Datei persistent gespeichert.
"""

import os
from datetime import datetime, timedelta

import yaml
from dotenv import load_dotenv
from PIL import Image

from config import CAMPAIGNS_FOLDER

load_dotenv()


class InstagramScheduler:
    """Plant und veröffentlicht Instagram-Posts und Stories."""

    def __init__(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        self.queue_file = os.path.join(base_dir, "instagram_queue.yaml")
        self.story_queue_file = os.path.join(base_dir, "instagram_story_queue.yaml")

    # ──────────────────────────────────────────────────────────
    #  Posting-Zeiten
    # ──────────────────────────────────────────────────────────

    def suggest_posting_times(self, num_posts: int,
                               start_date: datetime = None) -> list:
        """
        Schlägt optimale Posting-Zeiten vor.

        Instagram Empfehlungen:
        - Montag bis Freitag (Wochentage)
        - Beste Zeiten: 08:00, 12:00, 19:00
        - Max 1-2 Posts pro Tag für organische Reichweite

        Args:
            num_posts: Anzahl der zu planenden Posts
            start_date: Ab wann planen (Default: morgen)

        Returns:
            Liste von datetime-Objekten
        """
        if start_date is None:
            start_date = datetime.now().replace(
                hour=0, minute=0, second=0, microsecond=0
            ) + timedelta(days=1)

        # Posting-Zeiten (Stunde, Minute)
        posting_times = [(8, 0), (12, 0), (19, 0)]

        times = []
        current_day = start_date
        time_index = 0

        while len(times) < num_posts:
            weekday = current_day.weekday()

            # Wochenenden überspringen (Sa=5, So=6)
            if weekday < 5:
                hour, minute = posting_times[time_index % len(posting_times)]
                post_time = current_day.replace(hour=hour, minute=minute)

                # Nur Zukunft
                if post_time > datetime.now():
                    times.append(post_time)

                time_index += 1

                # Naechster Tag, naechste Uhrzeit rotieren
                current_day += timedelta(days=1)
            else:
                current_day += timedelta(days=1)

        return times

    # ──────────────────────────────────────────────────────────
    #  Queue-Management
    # ──────────────────────────────────────────────────────────

    def _load_queue(self) -> list:
        """Lädt die Queue aus der YAML-Datei."""
        if not os.path.exists(self.queue_file):
            return []
        with open(self.queue_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return data if isinstance(data, list) else []

    def _save_queue(self, queue: list):
        """Speichert die Queue in die YAML-Datei."""
        os.makedirs(os.path.dirname(self.queue_file), exist_ok=True)
        with open(self.queue_file, "w", encoding="utf-8") as f:
            yaml.dump(queue, f, default_flow_style=False, allow_unicode=True)

    def add_to_queue(self, campaign_id: str, post_index: int,
                     post_dir: str, post_type: str,
                     scheduled_at: datetime,
                     share_to_facebook: bool = True) -> dict:
        """
        Fügt einen Post zur Queue hinzu.

        Args:
            campaign_id: ID der Kampagne
            post_index: Index des Posts in der Strategie
            post_dir: Pfad zum Post-Ordner
            post_type: carousel, single_image, reel_concept
            scheduled_at: Geplanter Zeitpunkt
            share_to_facebook: Ob der Post auch auf Facebook gepostet werden soll

        Returns:
            Queue-Eintrag als Dict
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
            "media_id": "",
            "share_to_facebook": share_to_facebook,
        }

        queue.append(entry)
        self._save_queue(queue)
        return entry

    def get_queue(self, status: str = None) -> list:
        """Gibt die aktuelle Queue zurück, optional nach Status gefiltert."""
        queue = self._load_queue()
        if status:
            return [e for e in queue if e.get("status") == status]
        return queue

    def get_pending(self) -> list:
        """Gibt alle fälligen Posts zurück (scheduled_at <= jetzt)."""
        queue = self._load_queue()
        now = datetime.now()
        pending = []

        for entry in queue:
            if entry.get("status") != "scheduled":
                continue
            try:
                scheduled = datetime.fromisoformat(entry["scheduled_at"])
                if scheduled <= now:
                    pending.append(entry)
            except (ValueError, KeyError):
                continue

        return pending

    # ──────────────────────────────────────────────────────────
    #  Veröffentlichung
    # ──────────────────────────────────────────────────────────

    def publish_now(self, post_dir: str, post_type: str,
                    post_story: bool = True,
                    share_to_facebook: bool = True) -> dict:
        """
        Veröffentlicht einen Instagram-Post sofort.

        Args:
            post_dir: Pfad zum Post-Ordner
            post_type: Art des Posts
            post_story: Ob zusätzlich eine Story gepostet werden soll
            share_to_facebook: Ob der Post auch auf Facebook gepostet werden soll

        Returns:
            Dict mit Ergebnis
        """
        from instagram_publisher import InstagramPublisher

        publisher = InstagramPublisher()
        if not publisher.is_configured():
            raise RuntimeError(
                "Instagram nicht konfiguriert. "
                "Führe aus: python main.py --instagram-auth"
            )

        result = publisher.publish_campaign_post(post_dir, post_type)

        # Story-Teaser posten (für alle Post-Typen)
        if post_story:
            story_path = self._get_story_image(post_dir, post_type)
            if story_path:
                try:
                    print("    Poste Story-Teaser...")
                    story_result = publisher.publish_story(story_path)
                    result["story_media_id"] = story_result.get("media_id", "")

                    # Story auch auf Facebook posten
                    if share_to_facebook:
                        try:
                            print("    Poste Story-Bild auf Facebook...")
                            fb_story = publisher.fb_post_story_image(story_path)
                            if fb_story.get("success"):
                                result["fb_story_id"] = fb_story.get(
                                    "fb_post_id", "")
                        except Exception as e:
                            print(f"    ⚠️  FB-Story fehlgeschlagen: {e}")

                except Exception as e:
                    print(f"    ⚠️  Story konnte nicht gepostet werden: {e}")

        # Facebook Cross-Post
        if share_to_facebook:
            try:
                print("    Cross-Post auf Facebook...")
                fb_result = publisher.fb_cross_post(post_dir, post_type)
                if fb_result.get("success"):
                    result["fb_post_id"] = fb_result.get(
                        "fb_post_id", fb_result.get("fb_video_id", ""))
                    print("    ✅ Auf Facebook gepostet!")
                else:
                    print(f"    ⚠️  FB: {fb_result.get('error', '?')}")
            except Exception as e:
                print(f"    ⚠️  Facebook-Post fehlgeschlagen: {e}")

        return result

    def _get_story_image(self, post_dir: str, post_type: str) -> str:
        """Gibt den Pfad zum Story-Bild zurück (story.png bevorzugt)."""
        # Story-Teaser (generiert in campaign_generator)
        story_path = os.path.join(post_dir, "story.png")
        if os.path.exists(story_path):
            return story_path

        # Fallback: Cover-Slide für Carousel
        if post_type == "carousel":
            cover_path = os.path.join(post_dir, "1.png")
            if os.path.exists(cover_path):
                return self._ensure_story_format(cover_path)

        # Fallback: Einzelbild
        if post_type == "single_image":
            for ext in ["png", "jpg", "jpeg"]:
                image_path = os.path.join(post_dir, f"image.{ext}")
                if os.path.exists(image_path):
                    return self._ensure_story_format(image_path)

        return ""

    @staticmethod
    def _ensure_story_format(image_path: str) -> str:
        """
        Passt ein Bild auf 9:16 Story-Format (1080x1920) an.

        Bilder die nicht 9:16 sind werden zentriert auf einem Hintergrund
        platziert, dessen Farbe vom Bildrand abgeleitet wird.

        Returns:
            Pfad zur Story-Version (story_<name>.png im selben Ordner)
        """
        STORY_W, STORY_H = 1080, 1920

        img = Image.open(image_path).convert("RGB")
        w, h = img.size

        # Bereits 9:16? Dann direkt zurückgeben
        if w == STORY_W and h == STORY_H:
            return image_path

        # Hintergrundfarbe vom Bildrand ermitteln (Durchschnitt der Randpixel)
        pixels = []
        for x in range(w):
            pixels.append(img.getpixel((x, 0)))
            pixels.append(img.getpixel((x, h - 1)))
        for y in range(h):
            pixels.append(img.getpixel((0, y)))
            pixels.append(img.getpixel((w - 1, y)))
        avg_r = sum(p[0] for p in pixels) // len(pixels)
        avg_g = sum(p[1] for p in pixels) // len(pixels)
        avg_b = sum(p[2] for p in pixels) // len(pixels)
        bg_color = (avg_r, avg_g, avg_b)

        # Bild skalieren (Breite auf 1080, Höhe proportional)
        scale = STORY_W / w
        new_h = int(h * scale)
        if new_h > STORY_H:
            # Bild ist zu hoch – an Höhe anpassen
            scale = STORY_H / h
            new_w = int(w * scale)
            new_h = STORY_H
        else:
            new_w = STORY_W

        img_resized = img.resize((new_w, new_h), Image.LANCZOS)

        # Auf 9:16 Canvas zentrieren
        canvas = Image.new("RGB", (STORY_W, STORY_H), bg_color)
        x_offset = (STORY_W - new_w) // 2
        y_offset = (STORY_H - new_h) // 2
        canvas.paste(img_resized, (x_offset, y_offset))

        # Speichern
        base_name = os.path.splitext(os.path.basename(image_path))[0]
        story_out = os.path.join(
            os.path.dirname(image_path), f"story_{base_name}.png"
        )
        canvas.save(story_out, "PNG")
        print(f"    Story-Format erstellt: {os.path.basename(story_out)}")
        return story_out

    def process_queue(self) -> list:
        """
        Verarbeitet alle fälligen Posts aus der Queue.

        Returns:
            Liste mit Ergebnissen pro Post
        """
        import time

        queue = self._load_queue()
        now = datetime.now()
        results = []

        for i, entry in enumerate(queue):
            if entry.get("status") != "scheduled":
                continue

            try:
                scheduled = datetime.fromisoformat(entry["scheduled_at"])
            except (ValueError, KeyError):
                continue

            if scheduled > now:
                continue

            post_dir = entry.get("post_dir", "")
            post_type = entry.get("post_type", "")
            share_fb = entry.get("share_to_facebook", True)

            print(f"  Veröffentliche: {os.path.basename(post_dir)}...")
            try:
                result = self.publish_now(post_dir, post_type,
                                          share_to_facebook=share_fb)
                entry["status"] = "published"
                entry["media_id"] = result.get("media_id", "")
                entry["published_at"] = datetime.now().isoformat()
                results.append({"success": True, **result})
                print(f"  ✅ Veröffentlicht!")
            except Exception as e:
                entry["status"] = "failed"
                entry["error"] = str(e)
                results.append({"success": False, "error": str(e)})
                print(f"  ❌ Fehler: {e}")

            self._save_queue(queue)

            # Pause zwischen Posts (Rate-Limit)
            if i < len(queue) - 1:
                print("  Warte 10 Sekunden...")
                time.sleep(10)

        return results

    # ──────────────────────────────────────────────────────────
    #  Story-Queue
    # ──────────────────────────────────────────────────────────

    def _load_story_queue(self) -> list:
        """Lädt die Story-Queue aus der YAML-Datei."""
        if not os.path.exists(self.story_queue_file):
            return []
        with open(self.story_queue_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return data if isinstance(data, list) else []

    def _save_story_queue(self, queue: list):
        """Speichert die Story-Queue in die YAML-Datei."""
        os.makedirs(os.path.dirname(self.story_queue_file), exist_ok=True)
        with open(self.story_queue_file, "w", encoding="utf-8") as f:
            yaml.dump(queue, f, default_flow_style=False, allow_unicode=True)

    def suggest_story_times(self, num_stories: int,
                             start_date: datetime = None) -> list:
        """
        Schlägt optimale Story-Zeiten vor (1 Story pro Tag).

        Stories werden täglich gepostet (auch am Wochenende),
        um die tägliche Sichtbarkeit in der Story-Leiste zu halten.

        Args:
            num_stories: Anzahl der zu planenden Stories
            start_date: Ab wann planen (Default: morgen)

        Returns:
            Liste von datetime-Objekten
        """
        if start_date is None:
            start_date = datetime.now().replace(
                hour=0, minute=0, second=0, microsecond=0
            ) + timedelta(days=1)

        # Stories um 10:00 posten (hohe Aktivität, vor dem Mittagsloch)
        story_hour, story_minute = 10, 0

        times = []
        current_day = start_date

        while len(times) < num_stories:
            post_time = current_day.replace(
                hour=story_hour, minute=story_minute
            )
            if post_time > datetime.now():
                times.append(post_time)
            current_day += timedelta(days=1)

        return times

    def add_story_to_queue(self, campaign_id: str, post_index: int,
                            story_path: str,
                            scheduled_at: datetime,
                            share_to_facebook: bool = True) -> dict:
        """
        Fügt eine Story zur Queue hinzu.

        Args:
            campaign_id: ID der Kampagne
            post_index: Index des zugehörigen Posts
            story_path: Absoluter Pfad zum Story-Bild
            scheduled_at: Geplanter Zeitpunkt
            share_to_facebook: Ob die Story auch auf Facebook gepostet werden soll

        Returns:
            Queue-Eintrag als Dict
        """
        queue = self._load_story_queue()

        entry = {
            "campaign_id": campaign_id,
            "post_index": post_index,
            "story_path": story_path,
            "scheduled_at": scheduled_at.isoformat(),
            "status": "scheduled",
            "created_at": datetime.now().isoformat(),
            "share_to_facebook": share_to_facebook,
        }

        queue.append(entry)
        self._save_story_queue(queue)
        return entry

    def get_story_queue(self, status: str = None) -> list:
        """Gibt die Story-Queue zurück, optional nach Status gefiltert."""
        queue = self._load_story_queue()
        if status:
            return [e for e in queue if e.get("status") == status]
        return queue

    def get_pending_stories(self) -> list:
        """Gibt alle fälligen Stories zurück (scheduled_at <= jetzt)."""
        queue = self._load_story_queue()
        now = datetime.now()
        pending = []

        for entry in queue:
            if entry.get("status") != "scheduled":
                continue
            try:
                scheduled = datetime.fromisoformat(entry["scheduled_at"])
                if scheduled <= now:
                    pending.append(entry)
            except (ValueError, KeyError):
                continue

        return pending

    def process_story_queue(self) -> list:
        """
        Verarbeitet alle fälligen Stories aus der Queue.

        Returns:
            Liste mit Ergebnissen pro Story
        """
        import time

        from instagram_publisher import InstagramPublisher

        publisher = InstagramPublisher()
        if not publisher.is_configured():
            raise RuntimeError(
                "Instagram nicht konfiguriert. "
                "Führe aus: python main.py --instagram-auth"
            )

        queue = self._load_story_queue()
        now = datetime.now()
        results = []

        for i, entry in enumerate(queue):
            if entry.get("status") != "scheduled":
                continue

            try:
                scheduled = datetime.fromisoformat(entry["scheduled_at"])
            except (ValueError, KeyError):
                continue

            if scheduled > now:
                continue

            story_path = entry.get("story_path", "")
            if not story_path or not os.path.exists(story_path):
                entry["status"] = "failed"
                entry["error"] = "Story-Bild nicht gefunden"
                self._save_story_queue(queue)
                results.append({"success": False, "error": "Datei nicht gefunden"})
                print(f"  ❌ Story nicht gefunden: {story_path}")
                continue

            # Bild auf 9:16 Story-Format anpassen falls nötig
            story_path = self._ensure_story_format(story_path)

            share_fb = entry.get("share_to_facebook", True)

            print(f"  Poste Story: {os.path.basename(story_path)}...")
            try:
                result = publisher.publish_story(story_path)
                entry["status"] = "published"
                entry["media_id"] = result.get("media_id", "")
                entry["published_at"] = datetime.now().isoformat()
                results.append({"success": True, **result})
                print(f"  ✅ Story veröffentlicht!")

                # Facebook Cross-Post
                if share_fb:
                    try:
                        print("    Cross-Post Story auf Facebook...")
                        fb_result = publisher.fb_post_story_image(story_path)
                        if fb_result.get("success"):
                            entry["fb_post_id"] = fb_result.get("fb_post_id", "")
                            print("    ✅ Story auf Facebook gepostet!")
                    except Exception as e:
                        print(f"    ⚠️  FB-Story fehlgeschlagen: {e}")
            except Exception as e:
                entry["status"] = "failed"
                entry["error"] = str(e)
                results.append({"success": False, "error": str(e)})
                print(f"  ❌ Fehler: {e}")

            self._save_story_queue(queue)

            # Pause zwischen Stories
            if i < len(queue) - 1:
                time.sleep(5)

        return results
