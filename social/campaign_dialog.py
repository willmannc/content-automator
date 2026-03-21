"""
Kampagnen-Dialog - Interaktiver CLI-Workflow für Kampagnen-Erstellung.

Führt den Benutzer durch alle Phasen:
1. Thema definieren
2. Assets bereitstellen
3. Recherche
4. Strategie
5. Content-Plan
6. Generierung
7. Review (inkl. LinkedIn/Instagram-Veröffentlichung)
"""

import json
import os
import sys
from typing import Optional

from social.campaign_manager import CampaignManager, Campaign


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


class CampaignPausedError(Exception):
    """Wird ausgelöst, wenn der Benutzer die Kampagne pausiert."""
    pass


class CampaignDialog:
    """Interaktiver CLI-Dialog für die Kampagnen-Erstellung."""

    def __init__(self):
        self.manager = CampaignManager()
        self.c = Colors()
        self._headless = False   # True = keine interaktiven Eingaben (für Dashboard/CI)
        self._no_research = False

    def start(self, resume_id: str = None, web_search: bool = False):
        """Startet den Dialog - neue Kampagne oder fortsetzen."""
        self.web_search = web_search
        self._print_header()

        try:
            if resume_id:
                campaign = self.manager.load(resume_id)
                platform_label = "LinkedIn" if campaign.platform == "linkedin" else "Instagram"
                print(f"  Kampagne geladen: {campaign.topic.get('title', campaign.campaign_id)}")
                print(f"  Plattform: {platform_label}")
                print(f"  Status: {campaign.status}\n")
            else:
                campaign = self._phase_topic()

            # Sequentiell durch die Phasen
            if campaign.status == "topic_defined":
                self._phase_assets(campaign)

            if campaign.status == "assets_ready":
                self._phase_research(campaign)

            if campaign.status == "researched":
                self._phase_strategy(campaign)

            if campaign.status == "strategy_approved":
                self._phase_content_plan(campaign)

            if campaign.status == "content_planned":
                self._phase_generate_texts(campaign)

            if campaign.status == "texts_generated":
                self._phase_text_review(campaign)

            if campaign.status == "texts_approved":
                self._phase_render_images(campaign)

            if campaign.status == "generated":
                self._phase_review(campaign)

            if campaign.status == "completed":
                self._print_completion(campaign)

        except CampaignPausedError:
            print(f"\n  {self.c.GOLD}Kampagne gespeichert!{self.c.RESET}")
            print(f"  Fortsetzen mit: python main.py --campaign-resume {campaign.campaign_id}\n")
        except KeyboardInterrupt:
            print(f"\n\n  {self.c.DIM}Abgebrochen.{self.c.RESET}\n")

    def start_headless(self, topic: str, platform: str = "instagram",
                       brand: str = None, num_posts: int = 4,
                       no_research: bool = False):
        """Startet eine vollständige Kampagne ohne interaktive Eingaben (für Dashboard/CI).

        Alle Phasen werden automatisch mit der ersten Option (Auto-Approve) durchgeführt.
        Die Kampagne wird am Ende in Status 'completed' gesetzt, aber NICHT veröffentlicht.
        """
        self._headless = True
        self._no_research = no_research
        self.web_search = False

        self._print_header()
        print(f"  {self.c.CYAN}Headless-Modus aktiv{self.c.RESET}")
        print(f"  Thema:    {topic}")
        print(f"  Platform: {platform}")
        if brand:
            print(f"  Brand:    {brand}")
        print(f"  Posts:    {num_posts}")
        print(f"  Recherche: {'übersprungen' if no_research else 'aktiv'}\n")

        try:
            # Phase 1: Kampagne direkt erstellen (ohne interaktiven Dialog)
            from campaign_research import CampaignResearcher
            try:
                researcher = CampaignResearcher()
                topic_data = researcher.refine_topic(topic)
            except Exception:
                topic_data = {"title": topic, "description": topic, "keywords": []}

            campaign = self.manager.create(topic_data["title"])
            campaign.platform = platform
            campaign.topic = topic_data
            campaign.status = "topic_defined"
            campaign.save()

            print(f"\n  {self.c.GREEN}Kampagne erstellt: {campaign.campaign_id}{self.c.RESET}\n")

            # Phasen 2–8 sequentiell durchführen
            if campaign.status == "topic_defined":
                self._phase_assets(campaign)

            if campaign.status == "assets_ready":
                self._phase_research(campaign)

            if campaign.status == "researched":
                self._phase_strategy(campaign)

            if campaign.status == "strategy_approved":
                self._phase_content_plan(campaign)

            if campaign.status == "content_planned":
                self._phase_generate_texts(campaign)

            if campaign.status == "texts_generated":
                self._phase_text_review(campaign)

            if campaign.status == "texts_approved":
                self._phase_render_images(campaign)

            if campaign.status == "generated":
                self._phase_review(campaign)

            if campaign.status == "completed":
                self._print_completion(campaign)

        except KeyboardInterrupt:
            print(f"\n\n  {self.c.DIM}Abgebrochen.{self.c.RESET}\n")
        except Exception as e:
            print(f"\n  {self.c.RED}Fehler: {e}{self.c.RESET}\n")
            raise

    # ──────────────────────────────────────────────────────────
    #  Phase 1: Thema definieren
    # ──────────────────────────────────────────────────────────

    def _phase_topic(self) -> Campaign:
        """Phase 1: Plattform wählen und Kampagnen-Thema definieren."""
        self._print_phase("Phase 1", "Plattform & Thema festlegen")

        # Plattform-Auswahl
        print(f"  {self.c.BOLD}Für welche Plattform soll die Kampagne sein?{self.c.RESET}\n")
        platform_choice = self._menu([
            "Instagram",
            "LinkedIn",
        ])

        if platform_choice == "q":
            raise CampaignPausedError()

        platform = "instagram" if platform_choice == "1" else "linkedin"
        platform_label = "Instagram" if platform == "instagram" else "LinkedIn"
        print(f"\n  {self.c.GREEN}Plattform: {platform_label}{self.c.RESET}\n")

        topic_input = self._ask("Worüber möchtest Du eine Kampagne erstellen?\n"
                                "  (Gib ein Thema ein)")
        if not topic_input:
            print(f"  {self.c.RED}Kein Thema eingegeben. Abbruch.{self.c.RESET}")
            sys.exit(1)

        # Claude konkretisiert das Thema
        print(f"\n  {self.c.DIM}Konkretisiere Thema...{self.c.RESET}")
        topic_data = self._refine_topic(topic_input)

        campaign = self.manager.create(topic_data["title"])
        campaign.platform = platform
        campaign.topic = topic_data
        campaign.status = "topic_defined"
        campaign.save()

        print(f"\n  {self.c.GREEN}Kampagne erstellt!{self.c.RESET}")
        print(f"  ID: {self.c.DIM}{campaign.campaign_id}{self.c.RESET}\n")

        return campaign

    def _refine_topic(self, topic_input: str) -> dict:
        """Konkretisiert das Thema via Claude oder direkte Eingabe."""
        try:
            from campaign_research import CampaignResearcher
            researcher = CampaignResearcher()
            topic_data = researcher.refine_topic(topic_input)
        except Exception:
            # Fallback: Direkte Eingabe ohne Claude
            topic_data = {
                "title": topic_input,
                "description": topic_input,
                "keywords": [],
            }

        # Verfeinerungsschleife
        while True:
            self._print_topic(topic_data)
            choice = self._menu([
                "So übernehmen",
                "Titel ändern",
                "Beschreibung ändern",
                "Anderes Thema",
            ])

            if choice == "1":
                return topic_data
            elif choice == "2":
                new_title = self._ask("Neuer Titel")
                if new_title:
                    topic_data["title"] = new_title
            elif choice == "3":
                new_desc = self._ask("Neue Beschreibung")
                if new_desc:
                    topic_data["description"] = new_desc
            elif choice == "4":
                new_topic = self._ask("Neues Thema")
                if new_topic:
                    try:
                        from campaign_research import CampaignResearcher
                        researcher = CampaignResearcher()
                        topic_data = researcher.refine_topic(new_topic)
                    except Exception:
                        topic_data = {
                            "title": new_topic,
                            "description": new_topic,
                            "keywords": [],
                        }
            elif choice == "q":
                raise CampaignPausedError()

    # ──────────────────────────────────────────────────────────
    #  Phase 2: Assets bereitstellen
    # ──────────────────────────────────────────────────────────

    def _phase_assets(self, campaign: Campaign):
        """Phase 2: Benutzer legt Dokumente in den Asset-Ordner."""
        self._print_phase("Phase 2", "Eigene Dokumente bereitstellen")

        assets_path = os.path.abspath(campaign.assets_folder)
        print(f"  Du kannst jetzt eigene Dokumente in den Asset-Ordner legen:")
        print(f"  {self.c.CYAN}{assets_path}{self.c.RESET}")
        print(f"\n  Unterstützte Formate: TXT, DOCX, PDF, RTF, MD")
        print(f"  {self.c.DIM}(z.B. Fachartikel, eigene Notizen, Statistiken){self.c.RESET}\n")

        while True:
            # Assets zählen
            asset_count = self._count_assets(campaign.assets_folder)
            print(f"  Aktuell im Ordner: {self.c.BOLD}{asset_count} Dateien{self.c.RESET}")

            choice = self._menu([
                f"Weiter {'(ohne Dokumente)' if asset_count == 0 else f'mit {asset_count} Dokumenten'}",
                "Ordner öffnen",
                "Nochmal prüfen",
            ])

            if choice == "1":
                # Asset-Info speichern
                campaign.assets_info = {
                    "folder": campaign.assets_folder,
                    "file_count": asset_count,
                }
                campaign.status = "assets_ready"
                campaign.save()
                break
            elif choice == "2":
                os.system(f'open "{assets_path}"')
                print(f"  {self.c.DIM}Ordner geöffnet. Lege Dateien ab und wähle [3].{self.c.RESET}\n")
            elif choice == "3":
                continue
            elif choice == "q":
                raise CampaignPausedError()

    # ──────────────────────────────────────────────────────────
    #  Phase 3: Recherche
    # ──────────────────────────────────────────────────────────

    def _phase_research(self, campaign: Campaign):
        """Phase 3: Claude recherchiert das Thema."""
        self._print_phase("Phase 3", "Recherche")

        if self._headless and self._no_research:
            print(f"  {self.c.DIM}[Headless] Recherche übersprungen.{self.c.RESET}\n")
            from datetime import datetime
            campaign.save_research("", {"completed_at": datetime.now().isoformat(), "skipped": True})
            campaign.status = "researched"
            campaign.save()
            return

        from campaign_research import CampaignResearcher
        researcher = CampaignResearcher()

        print(f"  {self.c.DIM}Recherchiere Thema: {campaign.topic.get('title', '')}...{self.c.RESET}")
        print(f"  {self.c.DIM}Lese Assets ein...{self.c.RESET}\n")

        research_text = researcher.research_topic(campaign, web_search=self.web_search)

        # Verfeinerungsschleife
        while True:
            self._print_research_preview(research_text)
            choice = self._menu([
                "Recherche übernehmen",
                "Feedback geben (Recherche anpassen)",
                "Komplett neu recherchieren",
                "Zurück zu Phase 2 (Assets)",
            ])

            if choice == "1":
                campaign.save_research(research_text, {
                    "completed_at": __import__("datetime").datetime.now().isoformat(),
                })
                campaign.status = "researched"
                campaign.save()
                break
            elif choice == "2":
                feedback = self._ask("Was soll anders sein?")
                if feedback:
                    print(f"\n  {self.c.DIM}Passe Recherche an...{self.c.RESET}\n")
                    research_text = researcher.research_topic(
                        campaign, feedback=feedback, web_search=self.web_search
                    )
            elif choice == "3":
                print(f"\n  {self.c.DIM}Recherchiere neu...{self.c.RESET}\n")
                research_text = researcher.research_topic(campaign, web_search=self.web_search)
            elif choice == "4":
                campaign.status = "topic_defined"
                campaign.save()
                self._phase_assets(campaign)
                return
            elif choice == "q":
                raise CampaignPausedError()

    # ──────────────────────────────────────────────────────────
    #  Phase 4: Strategie
    # ──────────────────────────────────────────────────────────

    def _phase_strategy(self, campaign: Campaign):
        """Phase 4: Claude schlägt eine Strategie vor."""
        self._print_phase("Phase 4", "Strategie erstellen")

        from campaign_strategy import CampaignStrategist
        strategist = CampaignStrategist()

        print(f"  {self.c.DIM}Erstelle Strategie-Vorschlag...{self.c.RESET}\n")
        strategy = strategist.propose_strategy(campaign)

        while True:
            self._print_strategy(strategy)
            choice = self._menu([
                "Strategie übernehmen",
                "Feedback geben (Strategie anpassen)",
                "Komplett neu generieren",
                "Einzelnen Post ändern/entfernen/hinzufügen",
                "Zurück zur Recherche",
            ])

            if choice == "1":
                campaign.save_strategy(strategy)
                campaign.status = "strategy_approved"
                campaign.save()
                break
            elif choice == "2":
                feedback = self._ask("Was soll anders sein?\n"
                                     "  (z.B. 'weniger Posts', 'mehr Carousels', "
                                     "'andere Blickwinkel')")
                if feedback:
                    print(f"\n  {self.c.DIM}Passe Strategie an...{self.c.RESET}\n")
                    strategy = strategist.propose_strategy(campaign, feedback=feedback)
            elif choice == "3":
                print(f"\n  {self.c.DIM}Generiere neue Strategie...{self.c.RESET}\n")
                strategy = strategist.propose_strategy(campaign)
            elif choice == "4":
                strategy = self._edit_strategy_posts(strategy, campaign)
            elif choice == "5":
                campaign.status = "assets_ready"
                campaign.save()
                self._phase_research(campaign)
                return
            elif choice == "q":
                raise CampaignPausedError()

    def _edit_strategy_posts(self, strategy: dict, campaign: Campaign) -> dict:
        """Ermöglicht das Bearbeiten einzelner Posts in der Strategie."""
        posts = strategy.get("posts", [])

        print(f"\n  {self.c.BOLD}Posts bearbeiten:{self.c.RESET}\n")
        for i, post in enumerate(posts, 1):
            plat = post.get("platform", "?")
            ptype = post.get("type", "?")
            angle = post.get("topic_angle", "?")
            print(f"  {i}. [{plat}] {ptype} - {angle}")

        print(f"\n  {self.c.DIM}Optionen: Nummer zum Bearbeiten, 'e' zum Entfernen, "
              f"'n' für neuen Post, 'z' zurück{self.c.RESET}")

        action = self._ask("Aktion")

        if action and action.lower() == "z":
            return strategy
        elif action and action.lower() == "n":
            # Neuen Post hinzufügen - wird von Strategist gemacht
            feedback = self._ask("Beschreibe den neuen Post\n"
                                 "  (z.B. 'Carousel über Statistiken')")
            if feedback:
                from campaign_strategy import CampaignStrategist
                strategist = CampaignStrategist()
                new_post = strategist.generate_single_post(
                        feedback, strategy,
                        platform=campaign.platform,
                        brand_id=campaign.brand_id,
                    )
                if new_post:
                    posts.append(new_post)
                    strategy["posts"] = posts
                    strategy["total_posts"] = len(posts)
                    print(f"  {self.c.GREEN}Post hinzugefügt!{self.c.RESET}")
        elif action and action.isdigit():
            idx = int(action) - 1
            if 0 <= idx < len(posts):
                sub = self._ask(f"Was ändern? ('e' = entfernen, oder neuen Blickwinkel eingeben)")
                if sub and sub.lower() == "e":
                    removed = posts.pop(idx)
                    strategy["posts"] = posts
                    strategy["total_posts"] = len(posts)
                    print(f"  {self.c.RED}Entfernt: {removed.get('topic_angle', '')}{self.c.RESET}")
                elif sub:
                    posts[idx]["topic_angle"] = sub
                    print(f"  {self.c.GREEN}Aktualisiert!{self.c.RESET}")

        return strategy

    # ──────────────────────────────────────────────────────────
    #  Phase 5: Content-Plan
    # ──────────────────────────────────────────────────────────

    def _phase_content_plan(self, campaign: Campaign):
        """Phase 5: Detail-Plan für jeden Post."""
        self._print_phase("Phase 5", "Content-Plan erstellen")

        strategy = campaign.strategy
        posts = strategy.get("posts", [])

        print(f"  {self.c.BOLD}{len(posts)} Posts geplant.{self.c.RESET}")
        print(f"  Die Content-Erstellung startet jetzt.\n")

        choice = self._menu([
            "Alle Posts generieren",
            "Nochmal die Strategie anzeigen",
            "Zurück zur Strategie",
        ])

        if choice == "1":
            campaign.status = "content_planned"
            campaign.save()
        elif choice == "2":
            self._print_strategy(strategy)
            self._phase_content_plan(campaign)
        elif choice == "3":
            campaign.status = "researched"
            campaign.save()
            self._phase_strategy(campaign)
        elif choice == "q":
            raise CampaignPausedError()

    # ──────────────────────────────────────────────────────────
    #  Phase 6a: Texte generieren
    # ──────────────────────────────────────────────────────────

    def _phase_generate_texts(self, campaign: Campaign):
        """Phase 6a: Nur Texte generieren (keine Bilder)."""
        self._print_phase("Phase 6a", "Texte generieren")

        from campaign_generator import CampaignGenerator
        from config import GOOGLE_AI_API_KEY
        generator = CampaignGenerator()

        dual = bool(GOOGLE_AI_API_KEY)
        if dual:
            print(f"  {self.c.CYAN}Dual-Modus: Claude + Gemini parallel{self.c.RESET}")
        else:
            print(f"  {self.c.DIM}Nur Claude (GOOGLE_AI_API_KEY nicht gesetzt){self.c.RESET}")

        print(f"  {self.c.DIM}Generiere Texte für alle Posts...{self.c.RESET}\n")
        generator.generate_texts_only(campaign, dual_mode=dual)

        campaign.status = "texts_generated"
        campaign.save()

        print(f"\n  {self.c.GREEN}{self.c.BOLD}Alle Texte generiert!{self.c.RESET}")
        if dual:
            print(f"  {self.c.CYAN}Claude- und Gemini-Varianten gespeichert.{self.c.RESET}")
        print(f"  {self.c.DIM}Prüfe die Texte im nächsten Schritt.{self.c.RESET}\n")

    # ──────────────────────────────────────────────────────────
    #  Phase 6b: Text-Review
    # ──────────────────────────────────────────────────────────

    def _phase_text_review(self, campaign: Campaign):
        """Phase 6b: Texte prüfen und inhaltlich korrigieren."""
        import json

        self._print_phase("Phase 6b", "Text-Review")

        strategy = campaign.strategy
        posts = strategy.get("posts", [])

        # Übersicht aller Post-Texte anzeigen
        for i, post in enumerate(posts, 1):
            status = post.get("status", "")
            if status not in ("text_generated", "text_approved"):
                continue

            ptype = post.get("type", "?")
            angle = post.get("topic_angle", "?")
            output_dir = os.path.join(campaign.campaign_dir, post.get("output_dir", ""))

            type_label = {
                "carousel": "Carousel",
                "single_image": "Einzelbild",
                "reel_concept": "Reel",
            }.get(ptype, ptype)

            print(f"\n  {self.c.BOLD}Post {i}: {type_label} - \"{angle}\"{self.c.RESET}")
            print(f"  {self.c.DIM}{'─' * 50}{self.c.RESET}")

            # texte.txt anzeigen (lesbar, vollständig)
            texte_file = os.path.join(output_dir, "texte.txt")
            if os.path.exists(texte_file):
                with open(texte_file, "r", encoding="utf-8") as f:
                    for line in f:
                        print(f"    {line.rstrip()}")
            else:
                # Fallback: Kurzübersicht wenn texte.txt noch nicht existiert
                if ptype == "carousel":
                    slides_file = os.path.join(output_dir, "slides_content.json")
                    if os.path.exists(slides_file):
                        with open(slides_file, "r", encoding="utf-8") as f:
                            slides = json.load(f)
                        for si, slide in enumerate(slides):
                            template = slide.get("template", "?")
                            summary = self._slide_summary(
                                template, slide.get("content", {})
                            )
                            print(f"    {si + 1}. {template:12s} - {summary}")

                caption_file = os.path.join(output_dir, "caption.txt")
                if os.path.exists(caption_file):
                    with open(caption_file, "r", encoding="utf-8") as f:
                        print(f"    Caption: {f.read().strip()[:150]}...")

        print(f"\n  {self.c.DIM}Tipp: Du kannst die texte.txt in jedem Post-Ordner "
              f"direkt im Editor bearbeiten.{self.c.RESET}")

        # Prüfen ob Dual-Varianten vorhanden sind
        has_dual = self._has_dual_variants(campaign)

        # Menü
        while True:
            print()
            menu_options = [
                "Alle Texte übernehmen → Bilder generieren",
            ]
            if has_dual:
                menu_options.append("Claude vs. Gemini vergleichen und wählen")
            menu_options.extend([
                "Post-Texte bearbeiten",
                "Einzelnen Post komplett neu generieren",
                "Zurück zum Content-Plan",
            ])
            choice = self._menu(menu_options)

            # Indizes dynamisch berechnen
            idx_approve = "1"
            idx_compare = "2" if has_dual else None
            offset = 1 if has_dual else 0
            idx_edit = str(2 + offset)
            idx_regen = str(3 + offset)
            idx_back = str(4 + offset)

            if choice == idx_approve:
                # Alle text_generated → text_approved
                for post in posts:
                    if post.get("status") == "text_generated":
                        post["status"] = "text_approved"
                campaign.save_strategy(strategy)
                campaign.status = "texts_approved"
                campaign.save()
                return
            elif choice == idx_compare:
                self._compare_ai_variants(campaign)
                self._phase_text_review(campaign)
                return
            elif choice == idx_edit:
                post_num = self._ask("Welchen Post bearbeiten? (Nummer)")
                if post_num and post_num.isdigit():
                    idx = int(post_num) - 1
                    if 0 <= idx < len(posts):
                        self._edit_post_texts(campaign, idx)
                        # Aktualisierte Anzeige
                        self._phase_text_review(campaign)
                        return
            elif choice == idx_regen:
                post_num = self._ask("Welchen Post neu generieren? (Nummer)")
                if post_num and post_num.isdigit():
                    idx = int(post_num) - 1
                    if 0 <= idx < len(posts):
                        from campaign_generator import CampaignGenerator
                        generator = CampaignGenerator()
                        print(f"\n  {self.c.DIM}Generiere Post {idx + 1} neu (nur Texte)...{self.c.RESET}")
                        post = posts[idx]
                        post["status"] = "planned"
                        campaign.save_strategy(strategy)
                        generator.generate_texts_only(campaign)
                        self._phase_text_review(campaign)
                        return
            elif choice == idx_back:
                campaign.status = "strategy_approved"
                campaign.save()
                self._phase_content_plan(campaign)
                return
            elif choice == "q":
                raise CampaignPausedError()

    def _has_dual_variants(self, campaign) -> bool:
        """Prüft ob Dual-Varianten (Claude + Gemini) vorhanden sind."""
        strategy = campaign.strategy
        posts = strategy.get("posts", [])
        for post in posts:
            output_dir = os.path.join(
                campaign.campaign_dir, post.get("output_dir", ""))
            claude_file = os.path.join(output_dir, "texte_claude.txt")
            gemini_file = os.path.join(output_dir, "texte_gemini.txt")
            if os.path.exists(claude_file) and os.path.exists(gemini_file):
                return True
        return False

    def _compare_ai_variants(self, campaign):
        """Zeigt Claude- und Gemini-Varianten nebeneinander an."""
        import shutil

        strategy = campaign.strategy
        posts = strategy.get("posts", [])

        for i, post in enumerate(posts, 1):
            output_dir = os.path.join(
                campaign.campaign_dir, post.get("output_dir", ""))
            claude_file = os.path.join(output_dir, "texte_claude.txt")
            gemini_file = os.path.join(output_dir, "texte_gemini.txt")

            if not (os.path.exists(claude_file) and os.path.exists(gemini_file)):
                continue

            angle = post.get("topic_angle", "?")
            ptype = post.get("type", "?")
            type_label = {"carousel": "Carousel", "single_image": "Einzelbild",
                          "reel_concept": "Reel"}.get(ptype, ptype)

            print(f"\n  {'═' * 60}")
            print(f"  Post {i}: {type_label} - \"{angle}\"")
            print(f"  {'═' * 60}")

            # Claude-Version
            print(f"\n  {self.c.BLUE}{self.c.BOLD}── CLAUDE ──{self.c.RESET}")
            with open(claude_file, "r", encoding="utf-8") as f:
                for line in f:
                    print(f"    {line.rstrip()}")

            # Gemini-Version
            print(f"\n  {self.c.GOLD}{self.c.BOLD}── GEMINI ──{self.c.RESET}")
            with open(gemini_file, "r", encoding="utf-8") as f:
                for line in f:
                    print(f"    {line.rstrip()}")

            print()
            choice = self._menu([
                "Claude-Version verwenden",
                "Gemini-Version verwenden",
                "Überspringen (aktuelle behalten)",
            ])

            if choice == "1":
                self._activate_variant(output_dir, "claude", ptype)
            elif choice == "2":
                self._activate_variant(output_dir, "gemini", ptype)
            else:
                print(f"  {self.c.DIM}Aktuelle Version beibehalten.{self.c.RESET}")

    def _activate_variant(self, output_dir: str, provider: str, post_type: str):
        """Kopiert die gewählte Variante als aktive Version."""
        import shutil

        # texte.txt überschreiben
        variant_txt = os.path.join(output_dir, f"texte_{provider}.txt")
        active_txt = os.path.join(output_dir, "texte.txt")
        if os.path.exists(variant_txt):
            shutil.copy2(variant_txt, active_txt)

        # JSON überschreiben je nach Post-Typ
        json_map = {
            "carousel": ("slides_content", "carousel_content"),
            "single_image": ("single_image_content",),
            "reel_concept": ("reel_content",),
        }

        for json_base in json_map.get(post_type, ()):
            variant_json = os.path.join(output_dir, f"{json_base}_{provider}.json")
            active_json = os.path.join(output_dir, f"{json_base}.json")
            if os.path.exists(variant_json):
                shutil.copy2(variant_json, active_json)

        # caption.txt und first_comment.txt aktualisieren
        from campaign_generator import CampaignGenerator
        generator = CampaignGenerator()
        generator._sync_texte_if_modified(output_dir, post_type)

        print(f"  {self.c.GREEN}{provider.title()}-Version aktiviert!{self.c.RESET}")

    def _edit_post_texts(self, campaign: Campaign, post_index: int):
        """Bearbeitet die Texte eines Posts (inhaltlich, ohne Bild-Rendering)."""
        import json

        strategy = campaign.strategy
        posts = strategy.get("posts", [])
        post = posts[post_index]
        post_type = post.get("type", "")
        output_dir = os.path.join(campaign.campaign_dir, post["output_dir"])

        if post_type == "carousel":
            slides_file = os.path.join(output_dir, "slides_content.json")
            if not os.path.exists(slides_file):
                print(f"  {self.c.RED}Keine Slide-Daten vorhanden.{self.c.RESET}")
                return

            with open(slides_file, "r", encoding="utf-8") as f:
                slides = json.load(f)

            slide_names = {
                "cover": "Cover",
                "content_bullets": "Bullets",
                "content_stats": "Stats",
                "content_checklist": "Checklist",
                "cta": "CTA",
            }

            print(f"\n  {self.c.BOLD}Slides von Post {post_index + 1}:{self.c.RESET}\n")
            for i, slide in enumerate(slides):
                template = slide.get("template", "?")
                label = slide_names.get(template, template)
                summary = self._slide_summary(template, slide.get("content", {}))
                print(f"  {i + 1}. {label:12s} - {summary}")

            selection = self._ask("\nWelche Slides inhaltlich ändern? (z.B. 1,3 oder 'alle')")
            if not selection:
                return

            if selection.lower() in ("alle", "all", "a"):
                selected_indices = list(range(len(slides)))
            else:
                try:
                    selected_indices = [
                        int(s.strip()) - 1
                        for s in selection.split(",")
                        if s.strip().isdigit()
                    ]
                    selected_indices = [i for i in selected_indices if 0 <= i < len(slides)]
                except ValueError:
                    return

            if not selected_indices:
                return

            feedback = self._ask("Was soll inhaltlich anders sein?")
            if not feedback:
                return

            # Slides via Claude neu generieren (nur Text, kein Rendering)
            from content_generator import regenerate_slide_content
            brand = __import__("brand_config").load_brand(campaign.brand_id)

            for idx in selected_indices:
                slide_label = slide_names.get(slides[idx]["template"], f"Slide {idx + 1}")
                print(f"\n  {self.c.DIM}Überarbeite Slide {idx + 1} ({slide_label})...{self.c.RESET}")
                try:
                    new_slide = regenerate_slide_content(
                        topic=post.get("topic_angle", ""),
                        slide_index=idx,
                        current_slide=slides[idx],
                        feedback=feedback,
                        brand_config=brand,
                        research_context=campaign.research_summary,
                    )
                    slides[idx] = new_slide
                    print(f"  {self.c.GREEN}Slide {idx + 1} überarbeitet{self.c.RESET}")
                except Exception as e:
                    print(f"  {self.c.RED}Fehler bei Slide {idx + 1}: {e}{self.c.RESET}")

            # Aktualisierte Slides speichern
            with open(slides_file, "w", encoding="utf-8") as f:
                json.dump(slides, f, ensure_ascii=False, indent=2)

            # texte.txt aktualisieren
            from campaign_generator import CampaignGenerator
            generator = CampaignGenerator()
            content_dict = {"slides": slides}
            # Caption und First Comment aus vorhandenen Dateien lesen
            formatted = {}
            caption_file = os.path.join(output_dir, "caption.txt")
            if os.path.exists(caption_file):
                with open(caption_file, "r", encoding="utf-8") as f:
                    formatted["caption"] = f.read()
            fc_file = os.path.join(output_dir, "first_comment.txt")
            if os.path.exists(fc_file):
                with open(fc_file, "r", encoding="utf-8") as f:
                    formatted["first_comment"] = f.read()
            generator._save_readable_texts(
                content_dict, "carousel", output_dir, formatted
            )

        elif post_type == "reel_concept":
            print(f"\n  {self.c.DIM}Reel-Konzepte können komplett neu generiert werden.{self.c.RESET}")
            print(f"  {self.c.DIM}Verwende dafür 'Einzelnen Post komplett neu generieren'.{self.c.RESET}")

        elif post_type == "single_image":
            print(f"\n  {self.c.DIM}Einzelbild-Posts können komplett neu generiert werden.{self.c.RESET}")
            print(f"  {self.c.DIM}Verwende dafür 'Einzelnen Post komplett neu generieren'.{self.c.RESET}")

    # ──────────────────────────────────────────────────────────
    #  Phase 7: Bilder rendern
    # ──────────────────────────────────────────────────────────

    def _phase_render_images(self, campaign: Campaign):
        """Phase 7: Bilder aus den geprüften Texten rendern."""
        self._print_phase("Phase 7", "Bilder generieren")

        from campaign_generator import CampaignGenerator
        generator = CampaignGenerator()

        print(f"  {self.c.DIM}Rendere Bilder für alle Posts...{self.c.RESET}\n")

        choice = self._menu([
            "Bilder jetzt generieren",
            "Zurück zum Text-Review",
        ])

        if choice == "1":
            generator.render_all_images(campaign)
            campaign.status = "generated"
            campaign.save()
            print(f"\n  {self.c.GREEN}{self.c.BOLD}Alle Bilder generiert!{self.c.RESET}\n")
        elif choice == "2":
            campaign.status = "texts_generated"
            campaign.save()
            self._phase_text_review(campaign)
            return
        elif choice == "q":
            raise CampaignPausedError()

    # ──────────────────────────────────────────────────────────
    #  Phase 8: Bild-Review
    # ──────────────────────────────────────────────────────────

    def _phase_review(self, campaign: Campaign):
        """Phase 8: Übersicht und finales Review (nur gestalterische Änderungen)."""
        self._print_phase("Phase 8", "Bild-Review")

        strategy = campaign.strategy
        posts = strategy.get("posts", [])

        # Übersicht anzeigen
        generated = sum(1 for p in posts if p.get("status") == "generated")
        failed = sum(1 for p in posts if p.get("status") == "failed")

        print(f"  {self.c.GREEN}Generiert: {generated}{self.c.RESET}")
        if failed:
            print(f"  {self.c.RED}Fehlgeschlagen: {failed}{self.c.RESET}")

        print(f"\n  Output-Ordner: {self.c.CYAN}{os.path.abspath(campaign.posts_folder)}{self.c.RESET}\n")

        for i, post in enumerate(posts, 1):
            status_icon = "✅" if post.get("status") == "generated" else "❌"
            plat = post.get("platform", "?")
            ptype = post.get("type", "?")
            angle = post.get("topic_angle", "?")
            print(f"  {status_icon} {i}. [{plat}] {ptype} - {angle}")
            if post.get("output_dir"):
                output_path = os.path.join(campaign.campaign_dir, post["output_dir"])
                if os.path.isdir(output_path):
                    files = os.listdir(output_path)
                    print(f"     {self.c.DIM}{len(files)} Dateien in {post['output_dir']}{self.c.RESET}")

        # Publishing-Optionen je nach Plattform
        is_linkedin = campaign.platform == "linkedin"
        is_instagram = campaign.platform == "instagram"

        while True:
            # Menü dynamisch aufbauen mit Action-Keys
            menu_items = [
                ("complete", "Kampagne abschließen"),
                ("open", "Output-Ordner öffnen"),
            ]
            if failed:
                menu_items.append(("retry_failed", "Fehlgeschlagene Posts neu generieren"))
            menu_items.append(("edit_post", "Post bearbeiten (Slides / Feedback)"))
            # Reel-Video-Option nur wenn Reel-Posts vorhanden
            has_reels = any(
                p.get("type") == "reel_concept" and p.get("status") == "generated"
                for p in posts
            )
            if has_reels:
                menu_items.append(("veo_video", "Reel-Video generieren (KI / Google Veo)"))
                menu_items.append(("upload_reel", "Reel-Video hochladen (eigene Datei)"))
            menu_items.append(("retry_single", "Kompletten Post neu generieren"))
            menu_items.append(("back_text_review", "Zurück zum Text-Review"))
            if is_linkedin:
                menu_items.append(("linkedin", "Auf LinkedIn veröffentlichen"))
            if is_instagram:
                menu_items.append(("instagram", "Auf Instagram veröffentlichen"))
                menu_items.append(("tiktok", "Auf TikTok veröffentlichen"))

            options = [label for _, label in menu_items]
            choice = self._menu(options)

            if choice == "q":
                raise CampaignPausedError()

            action = menu_items[int(choice) - 1][0]

            if action == "complete":
                campaign.status = "completed"
                campaign.save()
                break
            elif action == "open":
                os.system(f'open "{os.path.abspath(campaign.posts_folder)}"')
            elif action == "retry_failed":
                from campaign_generator import CampaignGenerator
                generator = CampaignGenerator()
                generator.generate_failed(campaign)
                self._phase_review(campaign)
                return
            elif action == "edit_post":
                post_num = self._ask("Welchen Post bearbeiten? (Nummer)")
                if post_num and post_num.isdigit():
                    idx = int(post_num) - 1
                    if 0 <= idx < len(posts):
                        self._review_post_slides(campaign, idx)
                        self._phase_review(campaign)
                        return
            elif action == "veo_video":
                self._veo_video_flow(campaign, posts)
            elif action == "upload_reel":
                self._upload_reel_video(campaign, posts)
            elif action == "retry_single":
                post_num = self._ask("Welchen Post komplett neu generieren? (Nummer)")
                if post_num and post_num.isdigit():
                    idx = int(post_num) - 1
                    if 0 <= idx < len(posts):
                        feedback = self._ask(
                            "Feedback mitgeben? (Enter = ohne, oder Text eingeben)"
                        )
                        from campaign_generator import CampaignGenerator
                        generator = CampaignGenerator()
                        generator.generate_single(campaign, idx)
                        if feedback:
                            from content_generator import save_design_learning
                            rule = save_design_learning(feedback, campaign.brand_id)
                            if rule:
                                print(f"\n  {self.c.CYAN}Regel gelernt: {rule}{self.c.RESET}")
                        self._phase_review(campaign)
                        return
            elif action == "back_text_review":
                campaign.status = "texts_generated"
                campaign.save()
                self._phase_text_review(campaign)
                return
            elif action == "linkedin":
                self._linkedin_publish_flow(campaign)
            elif action == "instagram":
                self._instagram_publish_flow(campaign)
            elif action == "tiktok":
                self._tiktok_publish_flow(campaign)

    # ──────────────────────────────────────────────────────────
    #  Post-Bearbeitung (Slide-Level)
    # ──────────────────────────────────────────────────────────

    def _review_post_slides(self, campaign: Campaign, post_index: int):
        """Interaktiver Flow zur Bearbeitung einzelner Slides eines Posts."""
        import json

        strategy = campaign.strategy
        posts = strategy.get("posts", [])
        post = posts[post_index]
        post_type = post.get("type", "")
        output_dir = os.path.join(campaign.campaign_dir, post["output_dir"])

        print(f"\n  {self.c.BOLD}Post {post_index + 1}: "
              f"{post.get('type', '?')} - \"{post.get('topic_angle', '?')}\""
              f"{self.c.RESET}")
        print(f"  {self.c.DIM}{'─' * 50}{self.c.RESET}")

        # Reels: Cover-Bearbeitung anbieten
        if post_type == "reel_concept":
            self._review_reel_cover(campaign, post_index, output_dir)
            return

        # Single-Image: komplett neu generieren
        if post_type not in ("carousel",):
            print(f"\n  {self.c.DIM}Kein Carousel - wird komplett neu generiert.{self.c.RESET}")
            feedback = self._ask("Was soll anders sein?")
            if feedback:
                from campaign_generator import CampaignGenerator
                generator = CampaignGenerator()
                generator.generate_single(campaign, post_index)
                from content_generator import save_design_learning
                rule = save_design_learning(feedback, campaign.brand_id)
                if rule:
                    print(f"\n  {self.c.CYAN}Regel gelernt: {rule}{self.c.RESET}")
            return

        # slides_content.json laden
        slides_file = os.path.join(output_dir, "slides_content.json")
        if not os.path.exists(slides_file):
            print(f"\n  {self.c.GOLD}Keine Slide-Daten vorhanden (älterer Post).{self.c.RESET}")
            print(f"  {self.c.DIM}Post muss erst komplett neu generiert werden.{self.c.RESET}")

            feedback = self._ask("Feedback für Neugenerierung? (Enter = ohne)")
            from campaign_generator import CampaignGenerator
            generator = CampaignGenerator()
            generator.generate_single(campaign, post_index)
            if feedback:
                from content_generator import save_design_learning
                rule = save_design_learning(feedback, campaign.brand_id)
                if rule:
                    print(f"\n  {self.c.CYAN}Regel gelernt: {rule}{self.c.RESET}")
            return

        with open(slides_file, "r", encoding="utf-8") as f:
            slides = json.load(f)

        # Slide-Übersicht anzeigen
        slide_names = {
            "cover": "Cover",
            "content_bullets": "Bullets",
            "content_stats": "Stats",
            "content_checklist": "Checklist",
            "cta": "CTA",
        }

        print()
        for i, slide in enumerate(slides):
            template = slide.get("template", "?")
            label = slide_names.get(template, template)
            summary = self._slide_summary(template, slide.get("content", {}))
            print(f"  {i + 1}. {label:12s} - {summary}")

        print(f"\n  {self.c.DIM}Welche Slides neu generieren?{self.c.RESET}")
        selection = self._ask("Slide-Nummern (z.B. 2,4 oder 'alle')")

        if not selection:
            return

        # Auswahl parsen
        if selection.lower() in ("alle", "all", "a"):
            selected_indices = list(range(len(slides)))
        else:
            try:
                selected_indices = [
                    int(s.strip()) - 1
                    for s in selection.split(",")
                    if s.strip().isdigit()
                ]
                selected_indices = [
                    i for i in selected_indices
                    if 0 <= i < len(slides)
                ]
            except ValueError:
                print(f"  {self.c.RED}Ungültige Auswahl.{self.c.RESET}")
                return

        if not selected_indices:
            print(f"  {self.c.RED}Keine gültigen Slides ausgewählt.{self.c.RESET}")
            return

        # Feedback abfragen
        selected_labels = ", ".join(
            f"Slide {i + 1} ({slide_names.get(slides[i]['template'], '?')})"
            for i in selected_indices
        )
        print(f"\n  {self.c.BOLD}Ausgewählt: {selected_labels}{self.c.RESET}")
        print(f"  {self.c.DIM}Tipp: Enter = nur neu rendern (z.B. nach texte.txt-Änderung){self.c.RESET}")
        print(f"  {self.c.DIM}Oder Design-Feedback eingeben (z.B. 'Text nach oben', 'Schrift größer'){self.c.RESET}")
        feedback = self._ask("Design-Feedback (Enter = nur neu rendern)")

        # Slides regenerieren (Style-Only-Modus)
        from campaign_generator import CampaignGenerator
        generator = CampaignGenerator()

        action = "Rendere" if not feedback else "Generiere CSS für"
        for idx in selected_indices:
            slide_label = slide_names.get(slides[idx]["template"], f"Slide {idx + 1}")
            print(f"\n  {self.c.DIM}{action} Slide {idx + 1} ({slide_label})...{self.c.RESET}")
            try:
                generator.regenerate_slide(
                    campaign, post_index, idx,
                    feedback=feedback if feedback else None,
                    style_only=True,
                )
                print(f"  {self.c.GREEN}Slide {idx + 1} neu generiert{self.c.RESET}")
            except Exception as e:
                print(f"  {self.c.RED}Fehler bei Slide {idx + 1}: {e}{self.c.RESET}")

        # Design-Feedback als Regel speichern (nur wenn Feedback gegeben)
        if feedback:
            from content_generator import save_design_learning
            rule = save_design_learning(feedback, campaign.brand_id)
            if rule:
                print(f"\n  {self.c.CYAN}Regel gelernt: {rule}{self.c.RESET}")

        # Output-Ordner anbieten
        print()
        menu_items = [
            "Ergebnis im Ordner anschauen",
            "Story-Teaser ebenfalls neu rendern",
            "Zurück zum Review",
        ]
        choice = self._menu(menu_items)
        if choice == "1":
            os.system(f'open "{os.path.abspath(output_dir)}"')
        elif choice == "2":
            # Story-Teaser aus Slide-1-Daten neu rendern
            from campaign_generator import CampaignGenerator
            from brand_config import load_brand
            generator = CampaignGenerator()
            brand = load_brand(campaign.brand_id)
            slides_json = os.path.join(output_dir, "slides_content.json")
            if os.path.exists(slides_json):
                with open(slides_json, "r", encoding="utf-8") as f:
                    slides_content = {"slides": json.load(f)}
                try:
                    post = campaign.strategy.get("posts", [])[post_index]
                    topic_angle = post.get("topic_angle", "")
                    generator._generate_story_teaser(
                        slides_content, "carousel", brand, output_dir, topic_angle
                    )
                    print(f"  {self.c.GREEN}Story-Teaser neu gerendert{self.c.RESET}")
                except Exception as e:
                    print(f"  {self.c.RED}Story-Teaser Fehler: {e}{self.c.RESET}")
            else:
                print(f"  {self.c.RED}Keine slides_content.json gefunden.{self.c.RESET}")

    def _review_reel_cover(self, campaign, post_index: int, output_dir: str):
        """Reel-Cover bearbeiten (gleiche Systematik wie Carousel-Slides)."""
        cover_json = os.path.join(output_dir, "reel_cover_content.json")

        if not os.path.exists(cover_json):
            print(f"\n  {self.c.GOLD}Kein Reel-Cover-Content vorhanden.{self.c.RESET}")
            print(f"  {self.c.DIM}Wird beim nächsten Rendern automatisch erstellt.{self.c.RESET}")
            # Cover-Content aus reel_content.json erzeugen
            reel_json = os.path.join(output_dir, "reel_content.json")
            if os.path.exists(reel_json):
                from campaign_generator import CampaignGenerator
                from brand_config import load_brand
                generator = CampaignGenerator()
                brand = load_brand(campaign.brand_id)
                with open(reel_json, "r", encoding="utf-8") as f:
                    reel_content = json.load(f)
                cover_content = generator._build_reel_cover_content(reel_content, brand)
                with open(cover_json, "w", encoding="utf-8") as f:
                    json.dump(cover_content, f, ensure_ascii=False, indent=2)
                print(f"  {self.c.GREEN}Reel-Cover-Content erstellt.{self.c.RESET}")
            else:
                return

        with open(cover_json, "r", encoding="utf-8") as f:
            cover = json.load(f)

        # Cover-Inhalt anzeigen
        headline_parts = [h.get("text", "") for h in cover.get("headline_lines", [])]
        print(f"\n  {self.c.BOLD}Reel-Cover:{self.c.RESET}")
        print(f"  Headline:  {' / '.join(headline_parts)}")
        if cover.get("hook"):
            print(f"  Hook:      {cover['hook']}")
        if cover.get("subhook"):
            print(f"  Subhook:   {cover['subhook']}")

        print(f"\n  {self.c.DIM}Tipp: Enter = nur neu rendern (z.B. nach texte.txt-Änderung){self.c.RESET}")
        print(f"  {self.c.DIM}Oder Design-Feedback eingeben (z.B. 'Text nach oben', 'Schrift größer'){self.c.RESET}")
        feedback = self._ask("Design-Feedback (Enter = nur neu rendern)")

        from campaign_generator import CampaignGenerator
        from brand_config import load_brand
        generator = CampaignGenerator()
        brand = load_brand(campaign.brand_id)

        # texte.txt synchronisieren (Hauptdaten + Cover + Caption)
        generator._sync_texte_if_modified(output_dir, "reel_concept")
        generator._sync_reel_cover_if_modified(output_dir)

        if feedback:
            # CSS-Overrides generieren
            from content_generator import generate_style_overrides
            css = generate_style_overrides(
                feedback=feedback,
                template_name="cover",
                current_slide={"content": cover},
                brand_config=brand,
            )
            if css:
                cover["custom_css"] = css
                with open(cover_json, "w", encoding="utf-8") as f:
                    json.dump(cover, f, ensure_ascii=False, indent=2)

            # Feedback als Regel speichern
            from content_generator import save_design_learning
            rule = save_design_learning(feedback, campaign.brand_id)
            if rule:
                print(f"\n  {self.c.CYAN}Regel gelernt: {rule}{self.c.RESET}")

        # Cover neu rendern
        with open(cover_json, "r", encoding="utf-8") as f:
            cover = json.load(f)

        from image_generator import render_slide
        dimensions = brand.carousel.get("default_dimensions", "portrait")
        cover_path = os.path.join(output_dir, "reel_cover.png")
        render_slide(
            template_name="cover",
            content=cover,
            dimensions=dimensions,
            output_path=cover_path,
            brand_config=brand,
        )
        print(f"\n  {self.c.GREEN}Reel-Cover neu gerendert{self.c.RESET}")

        print()
        choice = self._menu([
            "Ergebnis im Ordner anschauen",
            "Story-Teaser ebenfalls neu rendern",
            "Zurück zum Review",
        ])
        if choice == "1":
            os.system(f'open "{os.path.abspath(output_dir)}"')
        elif choice == "2":
            # Story-Teaser separat neu rendern
            reel_json = os.path.join(output_dir, "reel_content.json")
            if os.path.exists(reel_json):
                with open(reel_json, "r", encoding="utf-8") as f:
                    reel_content = json.load(f)
                try:
                    generator._generate_story_teaser(
                        reel_content, "reel_concept", brand, output_dir,
                        reel_content.get("concept", {}).get("title", ""),
                    )
                    print(f"  {self.c.GREEN}Story-Teaser neu gerendert{self.c.RESET}")
                except Exception as e:
                    print(f"  {self.c.RED}Story-Teaser Fehler: {e}{self.c.RESET}")

    # ──────────────────────────────────────────────────────────
    #  Reel-Video hochladen (eigene Datei)
    # ──────────────────────────────────────────────────────────

    def _upload_reel_video(self, campaign: Campaign, posts: list):
        """Erlaubt das Hochladen einer eigenen Video-Datei als Reel."""
        import shutil

        reel_posts = [
            (i, p) for i, p in enumerate(posts)
            if p.get("type") == "reel_concept" and p.get("status") == "generated"
        ]

        if not reel_posts:
            print(f"\n  {self.c.RED}Keine Reel-Posts gefunden.{self.c.RESET}\n")
            return

        print(f"\n  {self.c.BOLD}Reel-Video hochladen (eigene Datei){self.c.RESET}")
        print(f"  {self.c.DIM}{'─'*50}{self.c.RESET}\n")

        for idx, (i, post) in enumerate(reel_posts, 1):
            angle = post.get("topic_angle", "?")
            output_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            has_video = os.path.exists(os.path.join(output_dir, "reel.mp4"))
            video_hint = f" {self.c.GREEN}(Video vorhanden){self.c.RESET}" if has_video else ""
            print(f"  {idx}. {angle}{video_hint}")

        if len(reel_posts) == 1:
            post_idx = 0
        else:
            post_num = self._ask("Welchen Reel-Post? (Nummer)")
            if not post_num or not post_num.isdigit():
                return
            post_idx = int(post_num) - 1
            if post_idx < 0 or post_idx >= len(reel_posts):
                print(f"  {self.c.RED}Ungültige Nummer.{self.c.RESET}")
                return

        i, post = reel_posts[post_idx]
        output_dir = os.path.join(campaign.campaign_dir, post["output_dir"])

        video_path = self._ask("Pfad zur Video-Datei (MP4)")
        if not video_path:
            return

        # Tilde und Leerzeichen behandeln
        video_path = os.path.expanduser(video_path.strip().strip("'\""))

        if not os.path.exists(video_path):
            print(f"  {self.c.RED}Datei nicht gefunden: {video_path}{self.c.RESET}")
            return

        if not video_path.lower().endswith(".mp4"):
            print(f"  {self.c.RED}Nur MP4-Dateien werden unterstützt.{self.c.RESET}")
            return

        dest = os.path.join(output_dir, "reel.mp4")
        shutil.copy2(video_path, dest)

        size_mb = os.path.getsize(dest) / (1024 * 1024)
        print(f"\n  {self.c.GREEN}Video kopiert ({size_mb:.1f} MB):{self.c.RESET}")
        print(f"  {dest}\n")

    # ──────────────────────────────────────────────────────────
    #  Reel-Video-Generierung (Google Veo)
    # ──────────────────────────────────────────────────────────

    def _veo_video_flow(self, campaign: Campaign, posts: list):
        """Interaktiver Flow zur Reel-Video-Generierung via Google Veo."""
        from veo_generator import is_available

        if not is_available():
            print(f"\n  {self.c.RED}Veo ist nicht verfügbar.{self.c.RESET}")
            print(f"  Setze GOOGLE_AI_API_KEY in der .env-Datei.")
            print(f"  (API-Key von https://aistudio.google.com/apikey)\n")
            return

        # Reel-Posts anzeigen
        reel_posts = [
            (i, p) for i, p in enumerate(posts)
            if p.get("type") == "reel_concept" and p.get("status") == "generated"
        ]

        if not reel_posts:
            print(f"\n  {self.c.RED}Keine Reel-Posts gefunden.{self.c.RESET}\n")
            return

        print(f"\n  {self.c.BOLD}Reel-Video generieren (Google Veo){self.c.RESET}")
        print(f"  {self.c.DIM}{'─'*50}{self.c.RESET}")
        print(f"  {self.c.GOLD}Hinweis: Pro 8-Sek-Szene ca. $2.80-4.00 Kosten{self.c.RESET}\n")

        for idx, (i, post) in enumerate(reel_posts, 1):
            angle = post.get("topic_angle", "?")
            output_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            has_video = os.path.exists(os.path.join(output_dir, "reel.mp4"))
            video_hint = f" {self.c.GREEN}(Video vorhanden){self.c.RESET}" if has_video else ""
            print(f"  {idx}. {angle}{video_hint}")

        if len(reel_posts) == 1:
            post_idx = 0
        else:
            post_num = self._ask("Welchen Reel-Post? (Nummer)")
            if not post_num or not post_num.isdigit():
                return
            post_idx = int(post_num) - 1
            if post_idx < 0 or post_idx >= len(reel_posts):
                print(f"  {self.c.RED}Ungültige Nummer.{self.c.RESET}")
                return

        i, post = reel_posts[post_idx]
        output_dir = os.path.join(campaign.campaign_dir, post["output_dir"])

        # Reel-Konzept anzeigen
        reel_json = os.path.join(output_dir, "reel_content.json")
        if not os.path.exists(reel_json):
            print(f"  {self.c.RED}Kein Reel-Konzept vorhanden.{self.c.RESET}")
            return

        with open(reel_json, "r", encoding="utf-8") as f:
            reel_data = json.load(f)

        concept = reel_data.get("concept", {})
        print(f"\n  {self.c.BOLD}Konzept: {concept.get('title', '?')}{self.c.RESET}")
        print(f"  Dauer: {concept.get('duration', '?')}")
        print(f"  Szenen: {len(concept.get('script', []))}")
        for si, scene in enumerate(concept.get("script", []), 1):
            print(f"    {si}. {scene}")

        # Vorhandene Veo-Prompts prüfen
        prompts_path = os.path.join(output_dir, "veo_prompts.json")
        has_prompts = os.path.exists(prompts_path)

        if has_prompts:
            print(f"\n  {self.c.CYAN}Vorhandene Veo-Prompts gefunden.{self.c.RESET}")
            choice = self._menu([
                "Video mit bestehenden Prompts generieren",
                "Prompts neu erstellen (mit Stil-Hinweisen)",
                "Einzelne Szene neu generieren",
                "Prompts anzeigen",
                "Zurück",
            ])
        else:
            choice = self._menu([
                "Video generieren",
                "Video generieren (mit Stil-Hinweisen)",
                "Zurück",
            ])

        if choice == "q":
            return

        if has_prompts:
            if choice == "1":
                self._veo_generate_from_prompts(campaign, i, output_dir)
            elif choice == "2":
                style = self._ask_video_style()
                if style is None:
                    return
                self._veo_generate_full(campaign, i, style)
            elif choice == "3":
                self._veo_regenerate_scene(output_dir)
            elif choice == "4":
                self._veo_show_prompts(prompts_path)
        else:
            if choice == "1":
                self._veo_generate_full(campaign, i, "")
            elif choice == "2":
                style = self._ask_video_style()
                if style is None:
                    return
                self._veo_generate_full(campaign, i, style)

    def _ask_video_style(self) -> Optional[str]:
        """Fragt nach optionalen Stil-Hinweisen für die Video-Generierung."""
        print(f"\n  {self.c.BOLD}Stil-Hinweise (optional){self.c.RESET}")
        print(f"  {self.c.DIM}Beispiele:{self.c.RESET}")
        print(f"  {self.c.DIM}  - 'cinematic, warm lighting, slow motion'{self.c.RESET}")
        print(f"  {self.c.DIM}  - 'modern animated infographic style'{self.c.RESET}")
        print(f"  {self.c.DIM}  - 'abstract colorful 3D animation'{self.c.RESET}")
        print(f"  {self.c.DIM}  - 'documentary style with smooth camera movements'{self.c.RESET}")

        style = self._ask("Stil-Hinweise (Enter = Standard)")
        return style or ""

    def _veo_generate_full(self, campaign: Campaign, post_index: int,
                            style_hints: str):
        """Generiert das komplette Reel-Video (alle Szenen)."""
        from campaign_generator import CampaignGenerator
        generator = CampaignGenerator()

        print(f"\n  {self.c.BOLD}Video-Generierung gestartet...{self.c.RESET}")
        print(f"  {self.c.DIM}Dies kann einige Minuten dauern.{self.c.RESET}\n")

        try:
            reel_path = generator.generate_reel_video(
                campaign, post_index, style_hints=style_hints
            )
            if reel_path:
                print(f"\n  {self.c.GREEN}✅ Reel-Video erstellt: {reel_path}{self.c.RESET}")
                choice = self._menu([
                    "Video im Finder öffnen",
                    "Zurück zum Review",
                ])
                if choice == "1":
                    os.system(f'open "{os.path.dirname(reel_path)}"')
            else:
                print(f"\n  {self.c.RED}Video konnte nicht erstellt werden.{self.c.RESET}")
        except Exception as e:
            print(f"\n  {self.c.RED}Fehler bei Video-Generierung: {e}{self.c.RESET}")

    def _veo_generate_from_prompts(self, campaign: Campaign, post_index: int,
                                    output_dir: str):
        """Generiert Videos aus vorhandenen Veo-Prompts."""
        prompts_path = os.path.join(output_dir, "veo_prompts.json")

        with open(prompts_path, "r", encoding="utf-8") as f:
            scene_prompts = json.load(f)

        from veo_generator import generate_scene_video, stitch_scenes

        print(f"\n  {self.c.BOLD}Generiere {len(scene_prompts)} Szenen...{self.c.RESET}\n")

        scene_dir = os.path.join(output_dir, "scenes")
        os.makedirs(scene_dir, exist_ok=True)

        scene_paths = []
        for sp in scene_prompts:
            scene_num = sp["scene_number"]
            scene_path = os.path.join(scene_dir, f"scene_{scene_num:02d}.mp4")

            print(f"\n  --- Szene {scene_num}/{len(scene_prompts)} ---")
            print(f"  {sp.get('description_de', '')}")

            try:
                generate_scene_video(
                    prompt=sp["prompt_en"],
                    output_path=scene_path,
                    duration_seconds=sp.get("duration_seconds", 8),
                    negative_prompt=sp.get("negative_prompt", "blurry, low quality"),
                )
                scene_paths.append(scene_path)
            except Exception as e:
                print(f"  {self.c.RED}Szene {scene_num} fehlgeschlagen: {e}{self.c.RESET}")

        if scene_paths:
            reel_path = os.path.join(output_dir, "reel.mp4")
            stitch_scenes(scene_paths, reel_path)
            print(f"\n  {self.c.GREEN}✅ Reel erstellt: {reel_path}{self.c.RESET}")
        else:
            print(f"\n  {self.c.RED}Keine Szenen generiert.{self.c.RESET}")

    def _veo_regenerate_scene(self, output_dir: str):
        """Regeneriert eine einzelne Szene eines Reel-Videos."""
        prompts_path = os.path.join(output_dir, "veo_prompts.json")

        with open(prompts_path, "r", encoding="utf-8") as f:
            scene_prompts = json.load(f)

        print(f"\n  {self.c.BOLD}Szenen:{self.c.RESET}")
        for sp in scene_prompts:
            num = sp["scene_number"]
            desc = sp.get("description_de", sp.get("prompt_en", "?"))[:60]
            scene_file = os.path.join(output_dir, "scenes", f"scene_{num:02d}.mp4")
            exists = " ✅" if os.path.exists(scene_file) else " ❌"
            print(f"  {num}. {desc}{exists}")

        scene_num = self._ask("Welche Szene neu generieren? (Nummer)")
        if not scene_num or not scene_num.isdigit():
            return

        scene_number = int(scene_num)
        feedback = self._ask("Feedback/Änderung? (Enter = gleicher Prompt)")

        from veo_generator import regenerate_single_scene

        try:
            reel_path = regenerate_single_scene(
                output_dir=output_dir,
                scene_number=scene_number,
                feedback=feedback or None,
            )
            print(f"\n  {self.c.GREEN}✅ Szene {scene_number} neu generiert und Reel zusammengefügt.{self.c.RESET}")
        except Exception as e:
            print(f"\n  {self.c.RED}Fehler: {e}{self.c.RESET}")

    def _veo_show_prompts(self, prompts_path: str):
        """Zeigt die gespeicherten Veo-Prompts an."""
        with open(prompts_path, "r", encoding="utf-8") as f:
            scene_prompts = json.load(f)

        print(f"\n  {self.c.BOLD}Gespeicherte Veo-Prompts:{self.c.RESET}")
        print(f"  {self.c.DIM}{'─'*50}{self.c.RESET}")

        for sp in scene_prompts:
            num = sp["scene_number"]
            dur = sp.get("duration_seconds", 8)
            print(f"\n  {self.c.CYAN}Szene {num} ({dur}s):{self.c.RESET}")
            print(f"  DE: {sp.get('description_de', '?')}")
            print(f"  EN: {sp.get('prompt_en', '?')}")
            if sp.get("negative_prompt"):
                print(f"  {self.c.DIM}Negativ: {sp['negative_prompt']}{self.c.RESET}")

        print()

    def _slide_summary(self, template: str, content: dict) -> str:
        """Gibt eine kurze Zusammenfassung eines Slides zurück."""
        if template == "cover":
            lines = content.get("headline_lines", [])
            texts = [l.get("text", "") for l in lines]
            return " / ".join(texts) if texts else "(kein Text)"

        elif template == "content_bullets":
            bullets = content.get("bullets", [])
            titles = [b.get("title", "") for b in bullets[:2]]
            suffix = f" (+{len(bullets) - 2})" if len(bullets) > 2 else ""
            return ", ".join(titles) + suffix if titles else "(keine Bullets)"

        elif template == "content_stats":
            stats = content.get("stats", [])
            items = [f"{s.get('number', '')} {s.get('label', '')}" for s in stats[:2]]
            return " | ".join(items) if items else "(keine Stats)"

        elif template == "content_checklist":
            items = content.get("items", [])
            preview = items[0] if items else "(keine Items)"
            suffix = f" (+{len(items) - 1})" if len(items) > 1 else ""
            return f"{preview}{suffix}"

        elif template == "cta":
            cta_text = content.get("cta_text", "")
            return cta_text.replace("\n", " ") if cta_text else "(kein CTA)"

        return "(unbekannt)"

    # ──────────────────────────────────────────────────────────
    #  LinkedIn-Veröffentlichung
    # ──────────────────────────────────────────────────────────

    def _linkedin_publish_flow(self, campaign: Campaign):
        """Interaktiver Flow zur LinkedIn-Veröffentlichung."""
        from linkedin_auth import check_token

        # Token prüfen
        if not check_token():
            print(f"\n  {self.c.GOLD}LinkedIn ist noch nicht verbunden.{self.c.RESET}")
            print(f"  Führe zuerst die Authentifizierung durch:\n")
            print(f"  {self.c.CYAN}python linkedin_auth.py{self.c.RESET}\n")

            choice = self._menu([
                "Authentifizierung jetzt starten",
                "Zurück",
            ])

            if choice == "1":
                from linkedin_auth import run_oauth_flow
                success = run_oauth_flow()
                if not success:
                    return
            else:
                return

        # Posts für Veröffentlichung anzeigen
        strategy = campaign.strategy
        posts = strategy.get("posts", [])
        publishable = [
            (i, p) for i, p in enumerate(posts)
            if p.get("status") == "generated" and p.get("output_dir")
        ]

        if not publishable:
            print(f"\n  {self.c.RED}Keine veröffentlichbaren Posts gefunden.{self.c.RESET}")
            return

        print(f"\n  {self.c.BOLD}LinkedIn-Veröffentlichung{self.c.RESET}")
        print(f"  {self.c.DIM}{'─'*50}{self.c.RESET}\n")

        for idx, (i, post) in enumerate(publishable, 1):
            ptype = post.get("type", "?")
            angle = post.get("topic_angle", "?")
            type_label = {
                "carousel": "Carousel (PDF)",
                "single_image": "Einzelbild",
                "reel_concept": "Selfshot-Video",
            }.get(ptype, ptype)
            print(f"  {idx}. {type_label} - {angle}")

        print(f"\n  {self.c.BOLD}{len(publishable)} Posts bereit.{self.c.RESET}\n")

        choice = self._menu([
            "Alle jetzt veröffentlichen",
            "Posting-Zeiten planen lassen",
            "Einzelnen Post sofort veröffentlichen",
            "Zurück",
        ])

        if choice == "1":
            self._publish_all_now(campaign, publishable)
        elif choice == "2":
            self._schedule_posts(campaign, publishable)
        elif choice == "3":
            self._publish_single(campaign, publishable)

    def _publish_all_now(self, campaign: Campaign, publishable: list):
        """Veröffentlicht alle Posts sofort auf LinkedIn."""
        from linkedin_scheduler import LinkedInScheduler
        scheduler = LinkedInScheduler()

        print(f"\n  {self.c.BOLD}Veröffentliche {len(publishable)} Posts...{self.c.RESET}\n")

        for idx, (i, post) in enumerate(publishable, 1):
            post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            post_type = post.get("type", "")

            print(f"  [{idx}/{len(publishable)}] {post.get('topic_angle', '?')}...")

            try:
                result = scheduler.publish_now(post_dir, post_type)
                post["linkedin_published"] = True
                post["linkedin_post_urn"] = result.get("post_urn", "")
                print(f"  {self.c.GREEN}✅ Veröffentlicht!{self.c.RESET}")
            except Exception as e:
                print(f"  {self.c.RED}❌ Fehler: {e}{self.c.RESET}")

            # Zwischen Posts kurz warten (Rate-Limiting)
            if idx < len(publishable):
                import time
                print(f"  {self.c.DIM}Warte 5 Sekunden...{self.c.RESET}")
                time.sleep(5)

        # Strategie aktualisieren
        campaign.save_strategy(campaign.strategy)
        campaign.save()
        print(f"\n  {self.c.GREEN}{self.c.BOLD}Alle Posts veröffentlicht!{self.c.RESET}\n")

    def _schedule_posts(self, campaign: Campaign, publishable: list):
        """Plant Posts zu optimalen Zeiten ein."""
        from linkedin_scheduler import LinkedInScheduler
        scheduler = LinkedInScheduler()

        times = scheduler.suggest_posting_times(len(publishable))

        print(f"\n  {self.c.BOLD}Vorgeschlagene Posting-Zeiten:{self.c.RESET}\n")
        print(scheduler.format_schedule(times))

        choice = self._menu([
            "So einplanen",
            "Zurück",
        ])

        if choice != "1":
            return

        # Posts in die Queue eintragen
        for (i, post), scheduled_time in zip(publishable, times):
            post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            scheduler.add_to_queue(
                campaign_id=campaign.campaign_id,
                post_index=i,
                post_dir=post_dir,
                post_type=post.get("type", ""),
                scheduled_at=scheduled_time,
            )

        print(f"\n  {self.c.GREEN}✅ {len(publishable)} Posts eingeplant!{self.c.RESET}")
        print(f"  Die Posts werden automatisch zum geplanten Zeitpunkt veröffentlicht.")
        print(f"\n  {self.c.DIM}Starte den Scheduler mit:{self.c.RESET}")
        print(f"  {self.c.CYAN}python main.py --linkedin-process-queue{self.c.RESET}\n")

    def _publish_single(self, campaign: Campaign, publishable: list):
        """Veröffentlicht einen einzelnen Post sofort."""
        post_num = self._ask("Welchen Post veröffentlichen? (Nummer)")
        if not post_num or not post_num.isdigit():
            return

        idx = int(post_num) - 1
        if idx < 0 or idx >= len(publishable):
            print(f"  {self.c.RED}Ungültige Nummer.{self.c.RESET}")
            return

        from linkedin_scheduler import LinkedInScheduler
        scheduler = LinkedInScheduler()

        i, post = publishable[idx]
        post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
        post_type = post.get("type", "")

        print(f"\n  Veröffentliche: {post.get('topic_angle', '?')}...")

        try:
            result = scheduler.publish_now(post_dir, post_type)
            post["linkedin_published"] = True
            post["linkedin_post_urn"] = result.get("post_urn", "")
            campaign.save_strategy(campaign.strategy)
            campaign.save()
            print(f"  {self.c.GREEN}✅ Veröffentlicht!{self.c.RESET}\n")
        except Exception as e:
            print(f"  {self.c.RED}❌ Fehler: {e}{self.c.RESET}\n")

    # ──────────────────────────────────────────────────────────
    #  Instagram-Veröffentlichung
    # ──────────────────────────────────────────────────────────

    def _instagram_publish_flow(self, campaign: Campaign):
        """Interaktiver Flow zur Instagram-Veröffentlichung."""
        from instagram_auth import check_token

        # Token prüfen
        if not check_token():
            print(f"\n  {self.c.GOLD}Instagram ist noch nicht verbunden.{self.c.RESET}")
            print(f"  Führe zuerst die Authentifizierung durch:\n")
            print(f"  {self.c.CYAN}python main.py --instagram-auth{self.c.RESET}\n")

            choice = self._menu([
                "Authentifizierung jetzt starten",
                "Zurück",
            ])

            if choice == "1":
                from instagram_auth import run_setup_flow
                success = run_setup_flow()
                if not success:
                    return
            else:
                return

        # Posts für Veröffentlichung anzeigen
        strategy = campaign.strategy
        posts = strategy.get("posts", [])
        publishable = [
            (i, p) for i, p in enumerate(posts)
            if p.get("status") == "generated" and p.get("output_dir")
        ]

        if not publishable:
            print(f"\n  {self.c.RED}Keine veröffentlichbaren Posts gefunden.{self.c.RESET}")
            return

        print(f"\n  {self.c.BOLD}Instagram-Veröffentlichung{self.c.RESET}")
        print(f"  {self.c.DIM}{'─'*50}{self.c.RESET}\n")

        for idx, (i, post) in enumerate(publishable, 1):
            ptype = post.get("type", "?")
            angle = post.get("topic_angle", "?")
            type_label = {
                "carousel": "Carousel",
                "single_image": "Einzelbild",
                "reel_concept": "Reel",
            }.get(ptype, ptype)
            print(f"  {idx}. {type_label} - {angle}")

        print(f"\n  {self.c.BOLD}{len(publishable)} Posts bereit.{self.c.RESET}\n")

        choice = self._menu([
            "Alle jetzt posten (inkl. Stories)",
            "Posting-Zeiten planen lassen",
            "Stories täglich planen (1 Story/Tag)",
            "Einzelnen Post sofort veröffentlichen",
            "Zurück",
        ])

        if choice == "1":
            self._instagram_publish_all_now(campaign, publishable)
        elif choice == "2":
            self._instagram_schedule_posts(campaign, publishable)
        elif choice == "3":
            self._instagram_schedule_stories(campaign, publishable)
        elif choice == "4":
            self._instagram_publish_single(campaign, publishable)

    def _instagram_publish_all_now(self, campaign: Campaign, publishable: list):
        """Veröffentlicht alle Posts sofort auf Instagram (inkl. Stories)."""
        from instagram_scheduler import InstagramScheduler
        scheduler = InstagramScheduler()

        print(f"\n  {self.c.BOLD}Veröffentliche {len(publishable)} Posts auf Instagram...{self.c.RESET}\n")

        for idx, (i, post) in enumerate(publishable, 1):
            post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            post_type = post.get("type", "")

            print(f"  [{idx}/{len(publishable)}] {post.get('topic_angle', '?')}...")

            try:
                result = scheduler.publish_now(
                    post_dir, post_type, post_story=True
                )
                post["instagram_published"] = True
                post["instagram_media_id"] = result.get("media_id", "")
                print(f"  {self.c.GREEN}✅ Veröffentlicht!{self.c.RESET}")
            except Exception as e:
                print(f"  {self.c.RED}❌ Fehler: {e}{self.c.RESET}")

            # Zwischen Posts warten (Rate-Limiting)
            if idx < len(publishable):
                import time
                print(f"  {self.c.DIM}Warte 10 Sekunden...{self.c.RESET}")
                time.sleep(10)

        # Strategie aktualisieren
        campaign.save_strategy(campaign.strategy)
        campaign.save()
        print(f"\n  {self.c.GREEN}{self.c.BOLD}Alle Posts veröffentlicht!{self.c.RESET}\n")

        # Cross-Posting für Reel-Posts anbieten
        published = [
            (i, p) for i, p in publishable
            if p.get("instagram_published")
        ]
        if published:
            self._offer_cross_posting(campaign, published)

    def _instagram_schedule_posts(self, campaign: Campaign, publishable: list):
        """Plant Instagram-Posts zu optimalen Zeiten ein."""
        from instagram_scheduler import InstagramScheduler
        scheduler = InstagramScheduler()

        times = scheduler.suggest_posting_times(len(publishable))

        print(f"\n  {self.c.BOLD}Vorgeschlagene Posting-Zeiten:{self.c.RESET}\n")
        for i, t in enumerate(times, 1):
            print(f"  {i}. {t.strftime('%A, %d.%m.%Y um %H:%M Uhr')}")

        choice = self._menu([
            "So einplanen",
            "Zurück",
        ])

        if choice != "1":
            return

        # Posts in die Queue eintragen
        for (i, post), scheduled_time in zip(publishable, times):
            post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            scheduler.add_to_queue(
                campaign_id=campaign.campaign_id,
                post_index=i,
                post_dir=post_dir,
                post_type=post.get("type", ""),
                scheduled_at=scheduled_time,
            )

        print(f"\n  {self.c.GREEN}✅ {len(publishable)} Posts eingeplant!{self.c.RESET}")
        print(f"  Die Posts werden automatisch zum geplanten Zeitpunkt veröffentlicht.")
        print(f"\n  {self.c.DIM}Starte den Scheduler mit:{self.c.RESET}")
        print(f"  {self.c.CYAN}python main.py --instagram-process-queue{self.c.RESET}\n")

    def _instagram_publish_single(self, campaign: Campaign, publishable: list):
        """Veröffentlicht einen einzelnen Instagram-Post sofort."""
        post_num = self._ask("Welchen Post veröffentlichen? (Nummer)")
        if not post_num or not post_num.isdigit():
            return

        idx = int(post_num) - 1
        if idx < 0 or idx >= len(publishable):
            print(f"  {self.c.RED}Ungültige Nummer.{self.c.RESET}")
            return

        from instagram_scheduler import InstagramScheduler
        scheduler = InstagramScheduler()

        i, post = publishable[idx]
        post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
        post_type = post.get("type", "")

        # Story-Option
        choice = self._menu([
            "Post + Story veröffentlichen",
            "Nur Post (ohne Story)",
        ])
        post_story = choice == "1"

        print(f"\n  Veröffentliche: {post.get('topic_angle', '?')}...")

        try:
            result = scheduler.publish_now(
                post_dir, post_type, post_story=post_story
            )
            post["instagram_published"] = True
            post["instagram_media_id"] = result.get("media_id", "")
            campaign.save_strategy(campaign.strategy)
            campaign.save()
            print(f"  {self.c.GREEN}✅ Veröffentlicht!{self.c.RESET}\n")

            # Cross-Posting für Reel-Post anbieten
            if post.get("type") == "reel_concept":
                self._offer_cross_posting(campaign, [(i, post)])
        except Exception as e:
            print(f"  {self.c.RED}❌ Fehler: {e}{self.c.RESET}\n")

    def _instagram_schedule_stories(self, campaign: Campaign, publishable: list):
        """Plant Stories täglich ein (1 Story pro Tag aus den Story-Teasern)."""
        from instagram_scheduler import InstagramScheduler
        scheduler = InstagramScheduler()

        # Story-Bilder aus den Post-Ordnern sammeln
        stories = []
        for i, post in publishable:
            post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            story_path = os.path.join(post_dir, "story.png")
            if os.path.exists(story_path):
                stories.append((i, post, story_path))

        if not stories:
            print(f"\n  {self.c.RED}Keine Story-Teaser gefunden.{self.c.RESET}")
            print(f"  {self.c.DIM}Tipp: Posts neu generieren, dann werden Story-Teaser automatisch erstellt.{self.c.RESET}\n")
            return

        # Zeiten vorschlagen
        times = scheduler.suggest_story_times(len(stories))

        print(f"\n  {self.c.BOLD}Story-Planung: {len(stories)} Stories{self.c.RESET}")
        print(f"  {self.c.DIM}Täglich um 10:00 Uhr (auch am Wochenende){self.c.RESET}\n")

        for idx, ((i, post, _), t) in enumerate(zip(stories, times), 1):
            angle = post.get("topic_angle", "?")[:40]
            print(f"  {idx}. {t.strftime('%A, %d.%m.%Y um %H:%M')} → {angle}")

        choice = self._menu([
            "So einplanen",
            "Zurück",
        ])

        if choice != "1":
            return

        # Stories in die Queue eintragen
        for (i, post, story_path), scheduled_time in zip(stories, times):
            scheduler.add_story_to_queue(
                campaign_id=campaign.campaign_id,
                post_index=i,
                story_path=os.path.abspath(story_path),
                scheduled_at=scheduled_time,
            )

        print(f"\n  {self.c.GREEN}✅ {len(stories)} Stories eingeplant!{self.c.RESET}")
        print(f"  Eine Story pro Tag, täglich um 10:00 Uhr.")
        print(f"\n  {self.c.DIM}Starte den Story-Scheduler mit:{self.c.RESET}")
        print(f"  {self.c.CYAN}python main.py --instagram-process-stories{self.c.RESET}\n")

    # ──────────────────────────────────────────────────────────
    #  Cross-Posting (Reel → TikTok / YouTube)
    # ──────────────────────────────────────────────────────────

    def _offer_cross_posting(self, campaign: Campaign, published_posts: list):
        """Bietet Cross-Posting für veröffentlichte Reel-Posts an.

        Args:
            published_posts: Liste von (index, post_dict) Tupeln der soeben
                             veröffentlichten Posts.
        """
        # Nur Reels mit Video können cross-gepostet werden
        reel_posts = []
        for i, post in published_posts:
            if post.get("type") != "reel_concept":
                continue
            post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            video_path = os.path.join(post_dir, "reel.mp4")
            if os.path.exists(video_path):
                reel_posts.append((i, post))

        if not reel_posts:
            return

        print(f"\n  {self.c.BOLD}Cross-Posting{self.c.RESET}")
        print(f"  {self.c.DIM}{'─'*50}{self.c.RESET}")
        print(f"  {len(reel_posts)} Reel(s) mit Video können auf weitere Plattformen gepostet werden.\n")

        for idx, (i, post) in enumerate(reel_posts, 1):
            angle = post.get("topic_angle", "?")
            cross_info = []
            if post.get("tiktok_published"):
                cross_info.append("TikTok")
            if post.get("youtube_published"):
                cross_info.append("YouTube")
            done = f" (bereits auf: {', '.join(cross_info)})" if cross_info else ""
            print(f"  {idx}. {angle}{done}")

        choice = self._menu([
            "Auf TikTok + YouTube cross-posten",
            "Nur auf TikTok",
            "Nur auf YouTube",
            "Nein, nicht cross-posten",
        ])

        if choice == "4" or choice == "q":
            return

        platforms = []
        if choice in ("1", "2"):
            platforms.append("tiktok")
        if choice in ("1", "3"):
            platforms.append("youtube_shorts")

        from cross_poster import CrossPoster
        cross_poster = CrossPoster()

        for i, post in reel_posts:
            post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            angle = post.get("topic_angle", "?")
            print(f"\n  Cross-Posting: {angle}")

            results = cross_poster.cross_post_reel(
                post_dir=post_dir,
                platforms=platforms,
            )

            for plat, result in results.items():
                if isinstance(result, dict) and result.get("success") is False:
                    print(f"  {self.c.RED}  {plat}: {result.get('error', 'Fehler')}{self.c.RESET}")
                else:
                    if plat == "tiktok":
                        post["tiktok_published"] = True
                    elif plat == "youtube_shorts":
                        post["youtube_published"] = True

        campaign.save_strategy(campaign.strategy)
        campaign.save()
        print(f"\n  {self.c.GREEN}Cross-Posting abgeschlossen!{self.c.RESET}\n")

    # ──────────────────────────────────────────────────────────
    #  TikTok-Veröffentlichung
    # ──────────────────────────────────────────────────────────

    def _tiktok_publish_flow(self, campaign: Campaign):
        """Interaktiver Flow zur TikTok-Veröffentlichung."""
        from tiktok_auth import check_token

        if not check_token():
            print(f"\n  {self.c.GOLD}TikTok ist noch nicht verbunden.{self.c.RESET}")
            print(f"  Führe zuerst die Authentifizierung durch:\n")
            print(f"  {self.c.CYAN}python main.py --tiktok-auth{self.c.RESET}\n")

            choice = self._menu([
                "Authentifizierung jetzt starten",
                "Zurück",
            ])

            if choice == "1":
                from tiktok_auth import run_oauth_flow
                success = run_oauth_flow()
                if not success:
                    return
            else:
                return

        # Posts anzeigen
        strategy = campaign.strategy
        posts = strategy.get("posts", [])
        publishable = [
            (i, p) for i, p in enumerate(posts)
            if p.get("status") == "generated" and p.get("output_dir")
        ]

        if not publishable:
            print(f"\n  {self.c.RED}Keine veröffentlichbaren Posts gefunden.{self.c.RESET}")
            return

        print(f"\n  {self.c.BOLD}TikTok-Veröffentlichung{self.c.RESET}")
        print(f"  {self.c.DIM}{'─'*50}{self.c.RESET}")
        print(f"  {self.c.GOLD}⚠️  Unverified Apps: Posts werden als privat erstellt.{self.c.RESET}\n")

        for idx, (i, post) in enumerate(publishable, 1):
            ptype = post.get("type", "?")
            angle = post.get("topic_angle", "?")
            type_label = {
                "carousel": "Carousel → Photo + Video",
                "single_image": "Einzelbild → Video",
                "reel_concept": "Reel → Video",
            }.get(ptype, ptype)
            print(f"  {idx}. {type_label} - {angle}")

        print(f"\n  {self.c.BOLD}{len(publishable)} Posts bereit.{self.c.RESET}\n")

        choice = self._menu([
            "Alle jetzt posten",
            "Posting-Zeiten planen lassen",
            "Einzelnen Post veröffentlichen",
            "Zurück",
        ])

        if choice == "1":
            self._tiktok_publish_all_now(campaign, publishable)
        elif choice == "2":
            self._tiktok_schedule_posts(campaign, publishable)
        elif choice == "3":
            self._tiktok_publish_single(campaign, publishable)

    def _tiktok_publish_all_now(self, campaign: Campaign, publishable: list):
        """Veröffentlicht alle Posts sofort auf TikTok."""
        from tiktok_scheduler import TikTokScheduler
        scheduler = TikTokScheduler()

        print(f"\n  {self.c.BOLD}Veröffentliche {len(publishable)} Posts auf TikTok...{self.c.RESET}\n")

        for idx, (i, post) in enumerate(publishable, 1):
            post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            post_type = post.get("type", "")

            print(f"  [{idx}/{len(publishable)}] {post.get('topic_angle', '?')}...")

            try:
                result = scheduler.publish_now(post_dir, post_type)
                post["tiktok_published"] = True
                print(f"  {self.c.GREEN}✅ Veröffentlicht!{self.c.RESET}")
            except Exception as e:
                print(f"  {self.c.RED}❌ Fehler: {e}{self.c.RESET}")

            if idx < len(publishable):
                import time
                print(f"  {self.c.DIM}Warte 15 Sekunden...{self.c.RESET}")
                time.sleep(15)

        campaign.save_strategy(campaign.strategy)
        campaign.save()
        print(f"\n  {self.c.GREEN}{self.c.BOLD}Alle Posts veröffentlicht!{self.c.RESET}\n")

    def _tiktok_schedule_posts(self, campaign: Campaign, publishable: list):
        """Plant TikTok-Posts zu optimalen Zeiten ein."""
        from tiktok_scheduler import TikTokScheduler
        scheduler = TikTokScheduler()

        times = scheduler.suggest_posting_times(len(publishable))

        print(f"\n  {self.c.BOLD}Vorgeschlagene Posting-Zeiten:{self.c.RESET}\n")
        for i, t in enumerate(times, 1):
            print(f"  {i}. {t.strftime('%A, %d.%m.%Y um %H:%M Uhr')}")

        choice = self._menu([
            "So einplanen",
            "Zurück",
        ])

        if choice != "1":
            return

        for (i, post), scheduled_time in zip(publishable, times):
            post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
            scheduler.add_to_queue(
                campaign_id=campaign.campaign_id,
                post_index=i,
                post_dir=post_dir,
                post_type=post.get("type", ""),
                scheduled_at=scheduled_time,
            )

        print(f"\n  {self.c.GREEN}✅ {len(publishable)} Posts eingeplant!{self.c.RESET}")
        print(f"\n  {self.c.DIM}Starte den Scheduler mit:{self.c.RESET}")
        print(f"  {self.c.CYAN}python main.py --tiktok-process-queue{self.c.RESET}\n")

    def _tiktok_publish_single(self, campaign: Campaign, publishable: list):
        """Veröffentlicht einen einzelnen TikTok-Post sofort."""
        post_num = self._ask("Welchen Post veröffentlichen? (Nummer)")
        if not post_num or not post_num.isdigit():
            return

        idx = int(post_num) - 1
        if idx < 0 or idx >= len(publishable):
            print(f"  {self.c.RED}Ungültige Nummer.{self.c.RESET}")
            return

        from tiktok_scheduler import TikTokScheduler
        scheduler = TikTokScheduler()

        i, post = publishable[idx]
        post_dir = os.path.join(campaign.campaign_dir, post["output_dir"])
        post_type = post.get("type", "")

        print(f"\n  Veröffentliche auf TikTok: {post.get('topic_angle', '?')}...")

        try:
            result = scheduler.publish_now(post_dir, post_type)
            post["tiktok_published"] = True
            campaign.save_strategy(campaign.strategy)
            campaign.save()
            print(f"  {self.c.GREEN}✅ Veröffentlicht!{self.c.RESET}\n")
        except Exception as e:
            print(f"  {self.c.RED}❌ Fehler: {e}{self.c.RESET}\n")

    # ──────────────────────────────────────────────────────────
    #  Hilfsfunktionen
    # ──────────────────────────────────────────────────────────

    def _print_header(self):
        """Gibt den Programm-Header aus."""
        print(f"\n  {self.c.BOLD}{'='*56}")
        print(f"  Social Media Kampagne - Interaktiver Assistent")
        print(f"  {'='*56}{self.c.RESET}\n")

    def _print_phase(self, phase: str, title: str):
        """Gibt einen Phasen-Header aus."""
        print(f"\n  {self.c.BLUE}{self.c.BOLD}{'─'*56}")
        print(f"  {phase}: {title}")
        print(f"  {'─'*56}{self.c.RESET}\n")

    def _print_topic(self, topic_data: dict):
        """Zeigt die Themen-Details an."""
        print(f"\n  {self.c.BOLD}Thema:{self.c.RESET}")
        print(f"  Titel:        {self.c.GOLD}{topic_data.get('title', '—')}{self.c.RESET}")
        print(f"  Beschreibung: {topic_data.get('description', '—')}")
        keywords = topic_data.get("keywords", [])
        if keywords:
            print(f"  Keywords:     {', '.join(keywords)}")
        print()

    def _print_research_preview(self, research_text: str):
        """Zeigt die vollständige Recherche an."""
        print(f"\n  {self.c.BOLD}Recherche-Ergebnis:{self.c.RESET}")
        print(f"  {self.c.DIM}{'─'*50}{self.c.RESET}")
        for line in research_text.strip().split("\n"):
            print(f"  {line}")
        print(f"  {self.c.DIM}{'─'*50}{self.c.RESET}")

    def _print_strategy(self, strategy: dict):
        """Zeigt den Strategie-Vorschlag an."""
        print(f"\n  {self.c.BOLD}Strategie-Vorschlag:{self.c.RESET}")
        print(f"  {self.c.DIM}{'─'*50}{self.c.RESET}")

        summary = strategy.get("summary", "")
        if summary:
            print(f"\n  {summary}\n")

        timeframe = strategy.get("timeframe", "")
        total = strategy.get("total_posts", 0)
        if timeframe:
            print(f"  Zeitraum: {timeframe} | {total} Posts")

        posts = strategy.get("posts", [])
        print(f"\n  {self.c.BOLD}Geplante Posts:{self.c.RESET}")
        print(f"  {'─'*50}")

        for i, post in enumerate(posts, 1):
            plat = post.get("platform", "?")
            ptype = post.get("type", "?")
            brand = post.get("brand", "?")
            angle = post.get("topic_angle", "?")
            day = post.get("day_offset", "?")

            platform_color = self.c.BLUE if plat == "linkedin" else self.c.HEADER

            type_label = {
                "carousel": "Carousel",
                "single_image": "Einzelbild",
                "reel_concept": "Reel-Idee",
            }.get(ptype, ptype)

            print(f"\n  {self.c.BOLD}{i}.{self.c.RESET} "
                  f"{platform_color}[{plat}]{self.c.RESET} "
                  f"{type_label} | Tag +{day}")
            print(f"     {self.c.GOLD}\"{angle}\"{self.c.RESET}")

            if post.get("timing_reason"):
                print(f"     {self.c.DIM}{post['timing_reason']}{self.c.RESET}")

        print(f"\n  {self.c.DIM}{'─'*50}{self.c.RESET}")

        rationale = strategy.get("rationale", "")
        if rationale:
            print(f"\n  {self.c.DIM}Begründung: {rationale}{self.c.RESET}")
        print()

    def _print_completion(self, campaign: Campaign):
        """Zeigt die Abschluss-Meldung."""
        print(f"\n  {self.c.GREEN}{self.c.BOLD}{'='*56}")
        print(f"  Kampagne abgeschlossen!")
        print(f"  {'='*56}{self.c.RESET}")
        print(f"\n  Thema: {campaign.topic.get('title', '')}")
        print(f"  Output: {os.path.abspath(campaign.posts_folder)}")
        print(f"\n  {self.c.DIM}Alle Posts sind bereit zum Veröffentlichen.{self.c.RESET}\n")

    def _ask(self, prompt: str) -> str:
        """Fragt den Benutzer nach einer Eingabe."""
        if self._headless:
            return ""
        try:
            return input(f"  {self.c.CYAN}> {prompt}: {self.c.RESET}").strip()
        except EOFError:
            return ""

    def _menu(self, options: list) -> str:
        """Zeigt ein Menü und gibt die Auswahl zurück."""
        # None-Einträge filtern
        options = [o for o in options if o is not None]

        print()
        for i, option in enumerate(options, 1):
            print(f"  [{i}] {option}")
        print(f"  [q] Speichern und später fortsetzen")

        if self._headless:
            print(f"  {self.c.DIM}[Headless] Auto-Auswahl: 1{self.c.RESET}")
            return "1"

        while True:
            choice = self._ask("Wahl").lower()
            if choice in [str(i) for i in range(1, len(options) + 1)] or choice == "q":
                return choice
            print(f"  {self.c.RED}Ungültige Eingabe. Bitte 1-{len(options)} oder q wählen.{self.c.RESET}")

    def _count_assets(self, folder: str) -> int:
        """Zählt unterstützte Dateien im Asset-Ordner."""
        supported = {".txt", ".md", ".docx", ".pdf", ".rtf"}
        count = 0
        if os.path.isdir(folder):
            for f in os.listdir(folder):
                ext = os.path.splitext(f)[1].lower()
                if ext in supported:
                    count += 1
        return count
