"""
Single-Post-Dialog - Interaktiver CLI-Workflow für Einzelpost-Erstellung.

Führt den Benutzer durch:
1. Plattform wählen
2. Post-Typ wählen
3. Thema eingeben
4. Content generieren
5. Review / Bearbeiten
6. Schedulen oder sofort veröffentlichen
"""

import os
import sys

from social.single_post_manager import SinglePostManager, SinglePost
from social.single_post_generator import SinglePostGenerator


# ANSI-Farbcodes für Terminal-Ausgabe
class Colors:
    HEADER = "\033[95m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    GOLD = "\033[93m"
    RED = "\033[91m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RESET = "\033[0m"


class SinglePostDialog:
    """Interaktiver CLI-Dialog für Einzelpost-Erstellung."""

    def __init__(self):
        self.manager = SinglePostManager()
        self.generator = SinglePostGenerator()
        self.c = Colors()

    def start(self):
        """Startet den interaktiven Dialog für einen neuen Einzelpost."""
        self._print_header()

        try:
            # 1. Plattform wählen
            platform = self._choose_platform()

            # 2. Post-Typ wählen
            post_type = self._choose_post_type(platform)

            # 3. Thema eingeben
            topic = self._ask_topic()

            # 4. Post erstellen und generieren
            post = self.manager.create(topic, platform, post_type)
            print(f"\n  {self.c.GREEN}Post erstellt: {post.post_id}{self.c.RESET}")

            print(f"\n  {self.c.CYAN}Generiere Content...{self.c.RESET}\n")
            self.generator.generate(post)

            print(f"\n  {self.c.GREEN}Content erfolgreich generiert!{self.c.RESET}")
            self._print_post_summary(post)

            # 5. Was als nächstes?
            self._post_actions(post)

        except KeyboardInterrupt:
            print(f"\n\n  {self.c.DIM}Abgebrochen.{self.c.RESET}\n")

    def start_headless(self, topic: str, platform: str = "instagram",
                       post_type: str = "single_image", brand: str = None,
                       extra_info: str = None):
        """Erstellt und generiert einen Post ohne interaktive Eingaben (für Dashboard).

        Returns:
            SinglePost-Objekt oder None bei Fehler.
        """
        self._print_header()
        print(f"  {self.c.CYAN}Headless-Modus{self.c.RESET}")
        print(f"  Thema:    {topic}")
        print(f"  Platform: {platform}")
        print(f"  Typ:      {post_type}")
        if brand:
            print(f"  Brand:    {brand}")
        if extra_info:
            print(f"  Info:     {extra_info[:80]}{'...' if len(extra_info) > 80 else ''}")
        print()

        try:
            post = self.manager.create(topic, platform, post_type, brand_id=brand)
            print(f"  {self.c.GREEN}Post erstellt: {post.post_id}{self.c.RESET}\n")

            print(f"  Generiere Content...\n")
            self.generator.generate(post, extra_info=extra_info)

            print(f"\n  {self.c.GREEN}Fertig!{self.c.RESET}")
            self._print_post_summary(post)
            return post

        except Exception as e:
            print(f"\n  {self.c.RED}Fehler: {e}{self.c.RESET}\n")
            raise

    # ──────────────────────────────────────────────────────────
    #  Interaktive Schritte
    # ──────────────────────────────────────────────────────────

    def _choose_platform(self) -> str:
        """Schritt 1: Plattform wählen."""
        print(f"  {self.c.BOLD}Für welche Plattform?{self.c.RESET}\n")
        choice = self._menu([
            "Instagram",
            "LinkedIn",
            "TikTok",
        ])
        platforms = {"1": "instagram", "2": "linkedin", "3": "tiktok"}
        platform = platforms.get(choice, "instagram")
        label = {"instagram": "Instagram", "linkedin": "LinkedIn",
                 "tiktok": "TikTok"}[platform]
        print(f"\n  {self.c.GREEN}Plattform: {label}{self.c.RESET}\n")
        return platform

    def _choose_post_type(self, platform: str) -> str:
        """Schritt 2: Post-Typ wählen (abhängig von Plattform)."""
        print(f"  {self.c.BOLD}Welcher Post-Typ?{self.c.RESET}\n")

        if platform == "tiktok":
            # TikTok: nur Video
            options = ["Selfshot-Video (Reel-Konzept + Sprechskript)"]
            choice = self._menu(options)
            return "reel_concept"

        options = [
            "Einzelbild (Infografik/Foto + Text)",
            "Carousel (5 Slides)",
            "Selfshot-Video (Reel-Konzept + Sprechskript)",
        ]
        choice = self._menu(options)

        types = {"1": "single_image", "2": "carousel", "3": "reel_concept"}
        post_type = types.get(choice, "single_image")
        label = {"single_image": "Einzelbild", "carousel": "Carousel",
                 "reel_concept": "Selfshot-Video"}[post_type]
        print(f"\n  {self.c.GREEN}Typ: {label}{self.c.RESET}\n")
        return post_type

    def _ask_topic(self) -> str:
        """Schritt 3: Thema eingeben."""
        topic = self._ask("Worüber soll der Post sein?\n"
                          "  (Gib ein Thema oder eine Frage ein)")
        if not topic:
            print(f"  {self.c.RED}Kein Thema eingegeben. Abbruch.{self.c.RESET}")
            sys.exit(1)
        return topic

    def _post_actions(self, post: SinglePost):
        """Schritt 5: Aktionen nach Generierung."""
        while True:
            print(f"\n  {self.c.BOLD}Was möchtest Du tun?{self.c.RESET}\n")
            choice = self._menu([
                "Post-Ordner öffnen",
                "Schedulen (Zeitpunkt wählen)",
                "Sofort veröffentlichen",
                "Cross-Posting (TikTok/YouTube)",
                "Fertig (später im Dashboard bearbeiten)",
            ])

            if choice == "1":
                self._open_folder(post.post_dir)

            elif choice == "2":
                self._schedule_post(post)
                break

            elif choice == "3":
                self._publish_now(post)
                break

            elif choice == "4":
                self._cross_post(post)

            elif choice == "5":
                print(f"\n  {self.c.DIM}Post gespeichert in: {post.post_dir}{self.c.RESET}")
                print(f"  Bearbeite im Dashboard oder mit:")
                print(f"  python main.py --single-post-list\n")
                break

    def _schedule_post(self, post: SinglePost):
        """Fügt den Post in die Queue der Plattform ein."""
        from datetime import datetime

        date_str = self._ask("Datum und Uhrzeit (z.B. 2026-03-01 09:00)")
        if not date_str:
            print(f"  {self.c.RED}Kein Zeitpunkt. Abbruch.{self.c.RESET}")
            return

        try:
            scheduled_at = datetime.strptime(date_str.strip(), "%Y-%m-%d %H:%M")
        except ValueError:
            print(f"  {self.c.RED}Ungültiges Format. Nutze: YYYY-MM-DD HH:MM{self.c.RESET}")
            return

        platform = post.platform

        try:
            if platform == "instagram":
                from instagram_scheduler import InstagramScheduler
                scheduler = InstagramScheduler()
                scheduler.add_to_queue(
                    campaign_id=f"single_{post.post_id}",
                    post_index=0,
                    post_dir=post.post_dir,
                    post_type=post.post_type,
                    scheduled_at=scheduled_at,
                )
            elif platform == "linkedin":
                from linkedin_scheduler import LinkedInScheduler
                scheduler = LinkedInScheduler()
                scheduler.add_to_queue(
                    campaign_id=f"single_{post.post_id}",
                    post_index=0,
                    post_dir=post.post_dir,
                    post_type=post.post_type,
                    scheduled_at=scheduled_at,
                )
            elif platform == "tiktok":
                from tiktok_scheduler import TikTokScheduler
                scheduler = TikTokScheduler()
                scheduler.add_to_queue(
                    campaign_id=f"single_{post.post_id}",
                    post_index=0,
                    post_dir=post.post_dir,
                    post_type=post.post_type,
                    scheduled_at=scheduled_at,
                )

            post._data["scheduled_at"] = scheduled_at.isoformat()
            post.status = "scheduled"
            post.save()

            print(f"\n  {self.c.GREEN}Geplant für {scheduled_at.strftime('%d.%m.%Y %H:%M')}!{self.c.RESET}\n")

        except Exception as e:
            print(f"\n  {self.c.RED}Fehler beim Schedulen: {e}{self.c.RESET}\n")

    def _publish_now(self, post: SinglePost):
        """Veröffentlicht den Post sofort."""
        platform = post.platform

        try:
            if platform == "instagram":
                from instagram_auth import check_token
                if not check_token():
                    print(f"\n  {self.c.RED}Instagram nicht verbunden.{self.c.RESET}")
                    return
                from instagram_scheduler import InstagramScheduler
                scheduler = InstagramScheduler()
                result = scheduler.publish_now(
                    post.post_dir, post.post_type, post_story=True)
                print(f"\n  {self.c.GREEN}Auf Instagram veröffentlicht!{self.c.RESET}")

            elif platform == "linkedin":
                from linkedin_auth import check_token
                if not check_token():
                    print(f"\n  {self.c.RED}LinkedIn nicht verbunden.{self.c.RESET}")
                    return
                from linkedin_scheduler import LinkedInScheduler
                scheduler = LinkedInScheduler()
                result = scheduler.publish_now(
                    post.post_dir, post.post_type)
                print(f"\n  {self.c.GREEN}Auf LinkedIn veröffentlicht!{self.c.RESET}")

            elif platform == "tiktok":
                from tiktok_auth import check_token
                if not check_token():
                    print(f"\n  {self.c.RED}TikTok nicht verbunden.{self.c.RESET}")
                    return
                from tiktok_scheduler import TikTokScheduler
                scheduler = TikTokScheduler()
                result = scheduler.publish_now(
                    post.post_dir, post.post_type)
                print(f"\n  {self.c.GREEN}Auf TikTok veröffentlicht!{self.c.RESET}")

            post.status = "published"
            post.save()

        except Exception as e:
            print(f"\n  {self.c.RED}Fehler: {e}{self.c.RESET}\n")

    def _cross_post(self, post: SinglePost):
        """Cross-Posting für Reel-Posts."""
        if post.post_type != "reel_concept":
            print(f"\n  {self.c.GOLD}Cross-Posting nur für Selfshot-Videos verfügbar.{self.c.RESET}")
            return

        video_path = os.path.join(post.post_dir, "reel.mp4")
        if not os.path.exists(video_path):
            print(f"\n  {self.c.GOLD}Kein Video (reel.mp4) vorhanden.")
            print(f"  Lade zuerst ein Video hoch (im Dashboard oder direkt in den Ordner).{self.c.RESET}")
            return

        print(f"\n  {self.c.BOLD}Cross-Post auf welche Plattform(en)?{self.c.RESET}\n")
        choice = self._menu([
            "TikTok + YouTube",
            "Nur TikTok",
            "Nur YouTube",
            "Abbrechen",
        ])

        if choice == "4":
            return

        platforms = {
            "1": ["tiktok", "youtube_shorts"],
            "2": ["tiktok"],
            "3": ["youtube_shorts"],
        }.get(choice, [])

        from cross_poster import CrossPoster
        poster = CrossPoster()
        results = poster.cross_post_reel(
            post.post_dir, platforms=platforms)

        for plat, result in results.items():
            if isinstance(result, dict) and result.get("success") is False:
                print(f"  {self.c.RED}{plat}: {result.get('error', '?')}{self.c.RESET}")
            else:
                print(f"  {self.c.GREEN}{plat}: Erfolgreich!{self.c.RESET}")

    # ──────────────────────────────────────────────────────────
    #  Hilfsfunktionen
    # ──────────────────────────────────────────────────────────

    def _print_header(self):
        print(f"\n  {self.c.BOLD}{'='*50}")
        print(f"    Einzelpost erstellen")
        print(f"  {'='*50}{self.c.RESET}\n")

    def _print_post_summary(self, post: SinglePost):
        """Zeigt eine Zusammenfassung des generierten Posts."""
        platform_labels = {
            "instagram": "Instagram",
            "linkedin": "LinkedIn",
            "tiktok": "TikTok",
        }
        type_labels = {
            "single_image": "Einzelbild",
            "carousel": "Carousel",
            "reel_concept": "Selfshot-Video",
        }

        print(f"\n  {self.c.DIM}{'─'*40}{self.c.RESET}")
        print(f"  Plattform: {platform_labels.get(post.platform, post.platform)}")
        print(f"  Typ:       {type_labels.get(post.post_type, post.post_type)}")
        print(f"  Thema:     {post.topic}")
        print(f"  Ordner:    {post.post_dir}")

        # Caption-Vorschau
        caption_file = os.path.join(post.post_dir, "caption.txt")
        if os.path.exists(caption_file):
            with open(caption_file, "r", encoding="utf-8") as f:
                caption = f.read().strip()
            preview = caption[:200] + "..." if len(caption) > 200 else caption
            print(f"\n  {self.c.DIM}Caption-Vorschau:{self.c.RESET}")
            print(f"  {preview}")

        print(f"  {self.c.DIM}{'─'*40}{self.c.RESET}")

    def _menu(self, options: list) -> str:
        """Zeigt ein Menü und gibt die Wahl als String zurück."""
        for i, option in enumerate(options, 1):
            print(f"    {self.c.CYAN}[{i}]{self.c.RESET} {option}")
        print()
        try:
            choice = input(f"  {self.c.BOLD}Wahl: {self.c.RESET}").strip()
        except EOFError:
            choice = "1"
        return choice

    def _ask(self, prompt: str) -> str:
        """Fragt den Benutzer nach einer Eingabe."""
        print(f"\n  {self.c.BOLD}{prompt}{self.c.RESET}")
        try:
            return input(f"\n  > ").strip()
        except EOFError:
            return ""

    def _open_folder(self, path: str):
        """Öffnet einen Ordner im Finder (macOS)."""
        import subprocess
        try:
            subprocess.run(["open", path], check=True)
        except Exception:
            print(f"  Ordner: {path}")
