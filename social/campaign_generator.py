"""
Kampagnen-Generator - Batch-Generierung aller Posts einer Kampagne.

Orchestriert content_generator, image_generator und platform_formatter.
"""

import json
import os

import yaml

from social.brand_config import load_brand
from social.content_generator import (
    generate_carousel_content,
    generate_single_image_content,
    generate_reel_concept,
    generate_selfshot_script,
)
from social.image_generator import render_carousel, render_slide
from social.platform_formatter import PlatformFormatter


class CampaignGenerator:
    """Generiert alle Posts einer Kampagne als Batch."""

    def __init__(self):
        self.formatter = PlatformFormatter()

    def generate_all(self, campaign):
        """Generiert alle geplanten Posts der Kampagne (Texte + Bilder)."""
        self._ensure_manychat_keyword(campaign)
        strategy = campaign.strategy
        posts = strategy.get("posts", [])
        total = len(posts)

        for i, post_plan in enumerate(posts, 1):
            print(f"\n  [{i}/{total}] {post_plan.get('topic_angle', '?')}")
            print(f"         [{post_plan.get('platform', '?')}] {post_plan.get('type', '?')}")

            if post_plan.get("status") not in ("planned", "failed"):
                print(f"         Übersprungen (Status: {post_plan.get('status', '?')})")
                continue

            try:
                self._generate_single(campaign, post_plan, i)
                post_plan["status"] = "generated"
                print(f"         ✅ Erfolgreich generiert")
            except Exception as e:
                post_plan["status"] = "failed"
                print(f"         ❌ Fehler: {e}")

            # Kampagne nach jedem Post speichern (Crash-Safety)
            campaign.save_strategy(strategy)
            campaign.save()

    def generate_texts_only(self, campaign, dual_mode: bool = False):
        """Generiert nur die Texte aller Posts (keine Bilder)."""
        self._ensure_manychat_keyword(campaign)
        strategy = campaign.strategy
        posts = strategy.get("posts", [])
        total = len(posts)

        for i, post_plan in enumerate(posts, 1):
            print(f"\n  [{i}/{total}] {post_plan.get('topic_angle', '?')}")
            print(f"         [{post_plan.get('platform', '?')}] {post_plan.get('type', '?')}")

            if post_plan.get("status") not in ("planned", "failed"):
                print(f"         Übersprungen (Status: {post_plan.get('status', '?')})")
                continue

            try:
                self._generate_single(campaign, post_plan, i,
                                       render_images=False, dual_mode=dual_mode)
                post_plan["status"] = "text_generated"
                print(f"         ✅ Texte generiert")
            except Exception as e:
                post_plan["status"] = "failed"
                print(f"         ❌ Fehler: {e}")

            campaign.save_strategy(strategy)
            campaign.save()

    def render_all_images(self, campaign):
        """Rendert Bilder für alle Posts mit vorhandenen Texten."""
        strategy = campaign.strategy
        posts = strategy.get("posts", [])
        total = len(posts)

        for i, post_plan in enumerate(posts, 1):
            status = post_plan.get("status", "")
            if status not in ("text_generated", "text_approved"):
                continue

            print(f"\n  [{i}/{total}] {post_plan.get('topic_angle', '?')}")
            output_dir = os.path.join(campaign.campaign_dir, post_plan["output_dir"])
            post_type = post_plan.get("type", "")
            brand = load_brand(campaign.brand_id)

            # texte.txt-Änderungen synchronisieren
            self._sync_texte_if_modified(output_dir, post_type)

            try:
                if post_type == "carousel":
                    self._render_carousel_images(output_dir, brand)
                elif post_type == "single_image":
                    self._render_single_image(
                        output_dir, brand, post_plan.get("topic_angle", "")
                    )
                elif post_type == "reel_concept":
                    # Reel-Cover rendern
                    content_file = os.path.join(output_dir, "reel_content.json")
                    if os.path.exists(content_file):
                        with open(content_file, "r", encoding="utf-8") as f:
                            content = json.load(f)
                        try:
                            self._generate_reel_cover(
                                content, brand, output_dir,
                                post_plan.get("topic_angle", "")
                            )
                        except Exception as e:
                            print(f"         ⚠ Reel-Cover: {e}")

                # Stories werden automatisch beim Schedulen aus den Post-Bildern erstellt

                post_plan["status"] = "generated"
                print(f"         ✅ Bilder gerendert")
            except Exception as e:
                post_plan["status"] = "failed"
                print(f"         ❌ Fehler: {e}")

            campaign.save_strategy(strategy)
            campaign.save()

    # ──────────────────────────────────────────────────────────
    #  texte.txt → JSON Sync
    # ──────────────────────────────────────────────────────────

    def _sync_texte_if_modified(self, output_dir: str, post_type: str):
        """Prüft ob texte.txt neuer als die JSON ist und synchronisiert."""
        texte_file = os.path.join(output_dir, "texte.txt")
        if not os.path.exists(texte_file):
            return False

        # JSON-Datei je nach Typ
        json_map = {
            "carousel": "slides_content.json",
            "single_image": "single_image_content.json",
            "reel_concept": "reel_content.json",
        }
        json_file = os.path.join(output_dir, json_map.get(post_type, ""))
        if not os.path.exists(json_file):
            return False

        # Zeitstempel vergleichen
        texte_mtime = os.path.getmtime(texte_file)
        json_mtime = os.path.getmtime(json_file)

        if texte_mtime <= json_mtime:
            return False  # JSON ist aktuell

        print(f"         📝 texte.txt wurde bearbeitet → synchronisiere...")

        # texte.txt parsen
        with open(texte_file, "r", encoding="utf-8") as f:
            texte_content = f.read()

        # Bestehende JSON laden
        with open(json_file, "r", encoding="utf-8") as f:
            json_data = json.load(f)

        # Sync je nach Typ
        updated = False
        if post_type == "carousel":
            updated = self._sync_carousel_texts(texte_content, json_data, json_file)
        elif post_type == "single_image":
            updated = self._sync_single_image_texts(
                texte_content, json_data, json_file
            )
        elif post_type == "reel_concept":
            updated = self._sync_reel_texts(texte_content, json_data, json_file)

        # Caption und First Comment aktualisieren
        self._sync_caption_from_texte(texte_content, output_dir)

        if updated:
            print(f"         ✅ JSON aus texte.txt aktualisiert")
        return updated

    def _parse_texte_sections(self, texte_content: str) -> dict:
        """Parst texte.txt in Sektionen aufgeteilt nach ═══ Headern."""
        import re
        sections = {}
        current_key = None
        current_lines = []

        for line in texte_content.split("\n"):
            match = re.match(r"^═══\s+(.+?)\s+═══$", line)
            if match:
                if current_key is not None:
                    sections[current_key] = "\n".join(current_lines).strip()
                current_key = match.group(1)
                current_lines = []
            else:
                current_lines.append(line)

        if current_key is not None:
            sections[current_key] = "\n".join(current_lines).strip()

        return sections

    def _sync_carousel_texts(self, texte_content: str, slides: list,
                              json_file: str) -> bool:
        """Synchronisiert texte.txt zurück in slides_content.json."""
        import re
        sections = self._parse_texte_sections(texte_content)

        changed = False
        for i, slide in enumerate(slides):
            section_key = f"Slide {i + 1}"
            # Finde passende Sektion (z.B. "Slide 1: COVER")
            matching = [k for k in sections if k.startswith(section_key)]
            if not matching:
                continue

            text = sections[matching[0]]
            template = slide.get("template", "")
            content = slide.get("content", {})

            if template == "cover":
                changed |= self._update_cover_from_text(text, content)
            elif template == "content_bullets":
                changed |= self._update_bullets_from_text(text, content)
            elif template == "content_stats":
                changed |= self._update_stats_from_text(text, content)
            elif template == "content_checklist":
                changed |= self._update_checklist_from_text(text, content)
            elif template == "cta":
                changed |= self._update_cta_from_text(text, content)

        if changed:
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump(slides, f, ensure_ascii=False, indent=2)

        return changed

    def _extract_field(self, text: str, field: str) -> str:
        """Extrahiert ein Feld aus dem Text (z.B. 'Hook:       Wert')."""
        import re
        pattern = rf"^{re.escape(field)}:\s+(.+)$"
        match = re.search(pattern, text, re.MULTILINE)
        return match.group(1).strip() if match else ""

    def _extract_list(self, text: str, prefix: str) -> list:
        """Extrahiert eine Liste (z.B. Zeilen die mit '  • ' beginnen)."""
        import re
        items = []
        for match in re.finditer(rf"^\s+{re.escape(prefix)}\s+(.+)$",
                                  text, re.MULTILINE):
            items.append(match.group(1).strip())
        return items

    def _update_cover_from_text(self, text: str, content: dict) -> bool:
        """Aktualisiert Cover-Slide aus texte.txt."""
        changed = False
        headline_raw = self._extract_field(text, "Headline")
        if headline_raw:
            parts = [p.strip() for p in headline_raw.split(" / ")]
            headline_lines = content.get("headline_lines", [])
            for j, part in enumerate(parts):
                if j < len(headline_lines) and headline_lines[j]["text"] != part:
                    headline_lines[j]["text"] = part
                    changed = True

        for field, key in [("Hook", "hook"), ("Subhook", "subhook"),
                           ("Hashtag", "hashtag")]:
            val = self._extract_field(text, field)
            if val and content.get(key) != val:
                content[key] = val
                changed = True
        return changed

    def _update_bullets_from_text(self, text: str, content: dict) -> bool:
        """Aktualisiert Bullets-Slide aus texte.txt."""
        changed = False
        header_raw = self._extract_field(text, "Header")
        if header_raw:
            parts = [p.strip() for p in header_raw.split(" / ")]
            header_lines = content.get("header", {}).get("lines", [])
            for j, part in enumerate(parts):
                if j < len(header_lines) and header_lines[j]["text"] != part:
                    header_lines[j]["text"] = part
                    changed = True

        intro = self._extract_field(text, "Intro")
        if intro and content.get("intro") != intro:
            content["intro"] = intro
            changed = True

        bullet_items = self._extract_list(text, "•")
        existing = content.get("bullets", [])
        new_bullets = []
        for item in bullet_items:
            if ": " in item:
                title, desc = item.split(": ", 1)
                new_bullets.append({"title": title, "desc": desc})
            else:
                new_bullets.append({"title": item, "desc": ""})

        if new_bullets and new_bullets != [
            {"title": b.get("title", ""), "desc": b.get("desc", "")}
            for b in existing
        ]:
            content["bullets"] = new_bullets
            changed = True
        return changed

    def _update_stats_from_text(self, text: str, content: dict) -> bool:
        """Aktualisiert Stats-Slide aus texte.txt."""
        changed = False
        headline = self._extract_field(text, "Headline")
        if headline and content.get("headline") != headline:
            content["headline"] = headline
            changed = True

        stat_items = self._extract_list(text, "•")
        existing = content.get("stats", [])
        new_stats = []
        for item in stat_items:
            if " – " in item:
                number, label = item.split(" – ", 1)
                new_stat = {"number": number.strip(), "label": label.strip()}
                # label_color beibehalten wenn vorhanden
                for old in existing:
                    if old.get("number") == new_stat["number"]:
                        if old.get("label_color"):
                            new_stat["label_color"] = old["label_color"]
                        break
                new_stats.append(new_stat)

        if new_stats and len(new_stats) == len(existing):
            for j, ns in enumerate(new_stats):
                if (ns["number"] != existing[j].get("number", "") or
                        ns["label"] != existing[j].get("label", "")):
                    existing[j]["number"] = ns["number"]
                    existing[j]["label"] = ns["label"]
                    changed = True
        elif new_stats:
            content["stats"] = new_stats
            changed = True

        for field, key in [("Text", "body"), ("Highlight", "highlight")]:
            val = self._extract_field(text, field)
            if val and content.get(key) != val:
                content[key] = val
                changed = True
        return changed

    def _update_checklist_from_text(self, text: str, content: dict) -> bool:
        """Aktualisiert Checklist-Slide aus texte.txt."""
        changed = False
        subtitle = self._extract_field(text, "Untertitel")
        if subtitle and content.get("subtitle") != subtitle:
            content["subtitle"] = subtitle
            changed = True

        check_items = []
        for line in text.split("\n"):
            line = line.strip()
            if line.startswith("✓ "):
                check_items.append(line[2:].strip())

        if check_items and check_items != content.get("items", []):
            content["items"] = check_items
            changed = True
        return changed

    def _update_cta_from_text(self, text: str, content: dict) -> bool:
        """Aktualisiert CTA-Slide aus texte.txt."""
        changed = False
        body = self._extract_field(text, "Text")
        if body and content.get("body") != body:
            content["body"] = body
            changed = True

        cta = self._extract_field(text, "CTA")
        if cta:
            # CTA-Text kann Zeilenumbrüche enthalten (im Original \n)
            cta_original = content.get("cta_text", "").replace("\n", " ")
            if cta != cta_original:
                content["cta_text"] = cta
                changed = True

        bullet_items = self._extract_list(text, "•")
        if bullet_items and bullet_items != content.get("bullets", []):
            content["bullets"] = bullet_items
            changed = True
        return changed

    def _sync_single_image_texts(self, texte_content: str, content: dict,
                                   json_file: str) -> bool:
        """Synchronisiert texte.txt zurück in single_image_content.json."""
        sections = self._parse_texte_sections(texte_content)
        changed = False

        # Einzelbild-Sektion finden
        img_section = None
        for key in sections:
            if key.startswith("Einzelbild"):
                img_section = sections[key]
                break
        if not img_section:
            return False

        if content.get("infographic"):
            info = content["infographic"]
            headline_raw = self._extract_field(img_section, "Headline")
            if headline_raw:
                parts = [p.strip() for p in headline_raw.split(" / ")]
                headline = info.get("headline", [])
                for j, part in enumerate(parts):
                    if j < len(headline) and headline[j]["text"] != part:
                        headline[j]["text"] = part
                        changed = True

            fact_items = self._extract_list(img_section, "•")
            existing_facts = info.get("facts", [])
            new_facts = []
            for item in fact_items:
                if ": " in item:
                    title, desc = item.split(": ", 1)
                    new_facts.append({"title": title, "desc": desc})

            if new_facts and new_facts != [
                {"title": f.get("title", ""), "desc": f.get("desc", "")}
                for f in existing_facts
            ]:
                info["facts"] = new_facts
                changed = True

        bild_idee = self._extract_field(img_section, "Bild-Idee")
        if bild_idee and content.get("image_suggestion") != bild_idee:
            content["image_suggestion"] = bild_idee
            changed = True

        # Caption aus texte.txt
        caption_section = sections.get("Caption", "")
        if caption_section and content.get("caption") != caption_section:
            content["caption"] = caption_section
            changed = True

        if changed:
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump(content, f, ensure_ascii=False, indent=2)
        return changed

    def _sync_reel_texts(self, texte_content: str, content: dict,
                          json_file: str) -> bool:
        """Synchronisiert texte.txt zurück in reel_content.json."""
        sections = self._parse_texte_sections(texte_content)
        changed = False

        reel_section = sections.get("Reel-Konzept", "")
        if not reel_section:
            return False

        concept = content.get("concept", {})

        for field, key in [("Titel", "title"), ("Hook", "hook"),
                           ("Dauer", "duration"), ("Musik", "music_suggestion"),
                           ("CTA", "cta")]:
            val = self._extract_field(reel_section, field)
            if val and concept.get(key) != val:
                concept[key] = val
                changed = True

        # Skript-Schritte parsen
        import re
        script_items = []
        for match in re.finditer(r"^\s+\d+\.\s+(.+)$",
                                  reel_section, re.MULTILINE):
            script_items.append(match.group(1).strip())
        if script_items and script_items != concept.get("script", []):
            concept["script"] = script_items
            changed = True

        # Text-Overlays parsen
        overlays = self._extract_list(reel_section, "•")
        if overlays and overlays != concept.get("text_overlays", []):
            concept["text_overlays"] = overlays
            changed = True

        # Caption
        caption_section = sections.get("Caption", "")
        if caption_section and content.get("caption") != caption_section:
            content["caption"] = caption_section
            changed = True

        if changed:
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump(content, f, ensure_ascii=False, indent=2)

        # Self-Shot-Skript synchronisieren
        selfshot_section = sections.get("Self-Shot-Skript", "")
        if selfshot_section:
            selfshot_json = os.path.join(
                os.path.dirname(json_file), "selfshot_script.json")
            selfshot_data = {}
            if os.path.exists(selfshot_json):
                with open(selfshot_json, "r", encoding="utf-8") as f:
                    selfshot_data = json.load(f)

            ss = selfshot_data.get("selfshot", {})
            ss_changed = False

            for field, key in [("Titel", "title"), ("Hook", "hook_aktion"),
                               ("Dauer", "duration"), ("Setup", "setup_tipp"),
                               ("CTA", "cta")]:
                val = self._extract_field(selfshot_section, field)
                if val and ss.get(key) != val:
                    ss[key] = val
                    ss_changed = True

            # Sprechtext parsen
            import re
            sprechtext_items = []
            for match in re.finditer(r"^\s+\d+\.\s+(.+)$",
                                      selfshot_section, re.MULTILINE):
                sprechtext_items.append(match.group(1).strip())
            if sprechtext_items and sprechtext_items != ss.get("sprechtext", []):
                ss["sprechtext"] = sprechtext_items
                ss_changed = True

            # Text-Overlays parsen
            ss_overlays = self._extract_list(selfshot_section, "•")
            if ss_overlays and ss_overlays != ss.get("text_overlays", []):
                ss["text_overlays"] = ss_overlays
                ss_changed = True

            if ss_changed:
                selfshot_data["selfshot"] = ss
                with open(selfshot_json, "w", encoding="utf-8") as f:
                    json.dump(selfshot_data, f, ensure_ascii=False, indent=2)
                changed = True

        return changed

    def _sync_caption_from_texte(self, texte_content: str, output_dir: str):
        """Aktualisiert caption.txt und first_comment.txt aus texte.txt."""
        sections = self._parse_texte_sections(texte_content)

        caption = sections.get("Caption", "")
        if caption:
            with open(os.path.join(output_dir, "caption.txt"), "w",
                      encoding="utf-8") as f:
                f.write(caption)

        first_comment = sections.get("First Comment", "")
        if first_comment:
            with open(os.path.join(output_dir, "first_comment.txt"), "w",
                      encoding="utf-8") as f:
                f.write(first_comment)

    # ──────────────────────────────────────────────────────────
    #  Rendering
    # ──────────────────────────────────────────────────────────

    def _render_carousel_images(self, output_dir: str, brand):
        """Rendert Carousel-PNGs aus gespeichertem slides_content.json."""
        slides_file = os.path.join(output_dir, "slides_content.json")
        if not os.path.exists(slides_file):
            raise FileNotFoundError("slides_content.json nicht gefunden")

        with open(slides_file, "r", encoding="utf-8") as f:
            slides = json.load(f)

        dimensions = brand.carousel.get("default_dimensions", "portrait")
        render_carousel(
            slides=slides,
            dimensions=dimensions,
            brand_config=brand,
            output_dir=output_dir,
        )

    def _render_single_image(self, output_dir: str, brand, topic: str):
        """Rendert ein Einzelbild aus gespeichertem Content."""
        content_file = os.path.join(output_dir, "single_image_content.json")
        if not os.path.exists(content_file):
            return  # Kein gespeicherter Content → überspringen

        with open(content_file, "r", encoding="utf-8") as f:
            content = json.load(f)

        image_path = os.path.join(output_dir, "image.png")
        image_suggestion = content.get("image_suggestion", topic)
        platform = "linkedin" if "linkedin" in output_dir else "instagram"
        self._generate_photo(image_suggestion, image_path, output_dir, platform=platform)

    def generate_failed(self, campaign):
        """Generiert nur fehlgeschlagene Posts neu."""
        strategy = campaign.strategy
        posts = strategy.get("posts", [])

        failed = [(i, p) for i, p in enumerate(posts) if p.get("status") == "failed"]
        total = len(failed)

        for idx, (i, post_plan) in enumerate(failed, 1):
            print(f"\n  [{idx}/{total}] Wiederhole: {post_plan.get('topic_angle', '?')}")

            try:
                self._generate_single(campaign, post_plan, i + 1)
                post_plan["status"] = "generated"
                print(f"         ✅ Erfolgreich")
            except Exception as e:
                post_plan["status"] = "failed"
                print(f"         ❌ Fehler: {e}")

            campaign.save_strategy(strategy)
            campaign.save()

    def generate_single(self, campaign, post_index: int):
        """Generiert einen einzelnen Post neu."""
        strategy = campaign.strategy
        posts = strategy.get("posts", [])

        if 0 <= post_index < len(posts):
            post_plan = posts[post_index]
            print(f"\n  Generiere: {post_plan.get('topic_angle', '?')}")

            try:
                self._generate_single(campaign, post_plan, post_index + 1)
                post_plan["status"] = "generated"
                print(f"  ✅ Erfolgreich")
            except Exception as e:
                post_plan["status"] = "failed"
                print(f"  ❌ Fehler: {e}")

            campaign.save_strategy(strategy)
            campaign.save()

    def regenerate_slide(self, campaign, post_index: int,
                         slide_index: int, feedback: str = None,
                         style_only: bool = True):
        """Generiert einen einzelnen Carousel-Slide neu.

        Im Standard-Modus (style_only=True):
        - Text kommt aus texte.txt (via Sync) - KEINE Claude-Textgenerierung
        - Feedback wird als CSS-Override umgesetzt
        - Ohne Feedback wird nur mit aktuellem Text neu gerendert

        Args:
            campaign: Kampagnen-Objekt
            post_index: Index des Posts (0-basiert)
            slide_index: Index des Slides (0-basiert)
            feedback: Optionales Design-Feedback (CSS-Änderungen)
            style_only: True = nur Styling/Rendering, False = Content neu generieren
        """
        from image_generator import render_slide

        strategy = campaign.strategy
        posts = strategy.get("posts", [])
        if not (0 <= post_index < len(posts)):
            raise ValueError(f"Post-Index {post_index} ungültig")

        post_plan = posts[post_index]
        output_dir = os.path.join(campaign.campaign_dir, post_plan["output_dir"])

        # texte.txt-Änderungen synchronisieren (immer, egal welcher Modus)
        self._sync_texte_if_modified(output_dir, "carousel")

        slides_file = os.path.join(output_dir, "slides_content.json")

        if not os.path.exists(slides_file):
            raise FileNotFoundError(
                "slides_content.json nicht gefunden. "
                "Post muss erst komplett neu generiert werden."
            )

        with open(slides_file, "r", encoding="utf-8") as f:
            slides = json.load(f)

        if not (0 <= slide_index < len(slides)):
            raise ValueError(f"Slide-Index {slide_index} ungültig")

        brand = load_brand(campaign.brand_id)

        if style_only:
            # Style-Only-Modus: Text bleibt, nur CSS-Overrides generieren
            current_slide = slides[slide_index]

            if feedback:
                from content_generator import generate_style_overrides
                css = generate_style_overrides(
                    feedback=feedback,
                    template_name=current_slide["template"],
                    current_slide=current_slide,
                    brand_config=brand,
                )
                if css:
                    # CSS-Override im Slide speichern
                    current_slide["content"]["custom_css"] = css
            # Ohne Feedback: Nur neu rendern (z.B. nach texte.txt-Änderung)

            # Slide-Content speichern (mit evtl. neuem custom_css)
            with open(slides_file, "w", encoding="utf-8") as f:
                json.dump(slides, f, ensure_ascii=False, indent=2)

            # Slide neu rendern
            dimensions = brand.carousel.get("default_dimensions", "portrait")
            slide_path = os.path.join(output_dir, f"{slide_index + 1}.png")
            render_slide(
                template_name=current_slide["template"],
                content=current_slide["content"],
                dimensions=dimensions,
                output_path=slide_path,
                brand_config=brand,
            )
            return current_slide

        else:
            # Content-Modus: Claude generiert neuen Text
            from content_generator import regenerate_slide_content
            topic = post_plan.get("topic_angle", "")

            new_slide = regenerate_slide_content(
                topic=topic,
                slide_index=slide_index,
                current_slide=slides[slide_index],
                feedback=feedback,
                brand_config=brand,
                research_context=campaign.research_summary,
            )

            slides[slide_index] = new_slide

            with open(slides_file, "w", encoding="utf-8") as f:
                json.dump(slides, f, ensure_ascii=False, indent=2)

            dimensions = brand.carousel.get("default_dimensions", "portrait")
            slide_path = os.path.join(output_dir, f"{slide_index + 1}.png")
            render_slide(
                template_name=new_slide["template"],
                content=new_slide["content"],
                dimensions=dimensions,
                output_path=slide_path,
                brand_config=brand,
            )
            return new_slide

    def _ensure_manychat_keyword(self, campaign):
        """Generiert ein ManyChat-Keyword falls noch keins vorhanden."""
        strategy = campaign.strategy
        if strategy.get("manychat_keyword"):
            return

        from content_generator import generate_manychat_keyword
        topic_title = campaign.topic.get("title", "")
        keyword = generate_manychat_keyword(topic_title)
        strategy["manychat_keyword"] = keyword
        campaign.save_strategy(strategy)
        campaign.save()
        print(f"  ManyChat-Keyword: {keyword}")

    def _generate_single(self, campaign, post_plan: dict, index: int,
                          render_images: bool = True, dual_mode: bool = False):
        """Generiert einen einzelnen Post.

        Args:
            render_images: Wenn False, werden nur Texte generiert (keine PNGs).
            dual_mode: Wenn True, werden Claude + Gemini parallel generiert.
        """
        post_type = post_plan.get("type", "carousel")
        platform = campaign.platform
        brand_id = campaign.brand_id
        topic_angle = post_plan.get("topic_angle", "")

        brand = load_brand(brand_id)
        research = campaign.research_summary
        keyword = campaign.strategy.get("manychat_keyword", "")

        # Output-Verzeichnis
        output_dir_name = f"post_{index:02d}_{platform}_{post_type}"
        post_plan["output_dir"] = f"posts/{output_dir_name}"
        output_dir = os.path.join(campaign.posts_folder, output_dir_name)
        os.makedirs(output_dir, exist_ok=True)

        content = None
        if post_type == "carousel":
            content = self._generate_carousel(
                topic_angle, platform, brand, research, output_dir,
                render_images=render_images, manychat_keyword=keyword,
                dual_mode=dual_mode,
            )
        elif post_type == "single_image":
            content = self._generate_single_image(
                topic_angle, platform, brand, research, output_dir,
                render_images=render_images, manychat_keyword=keyword,
                dual_mode=dual_mode,
            )
        elif post_type == "reel_concept":
            content = self._generate_reel(
                topic_angle, platform, brand, research, output_dir,
                render_images=render_images, manychat_keyword=keyword,
                dual_mode=dual_mode,
            )

        # Stories werden automatisch beim Schedulen aus den Post-Bildern erstellt

    def _generate_carousel(self, topic: str, platform: str, brand,
                            research: str, output_dir: str,
                            render_images: bool = True,
                            manychat_keyword: str = "",
                            dual_mode: bool = False):
        """Generiert einen Carousel-Post."""
        if dual_mode:
            from content_generator import generate_carousel_content_dual
            print("         🔄 Claude + Gemini parallel...")
            dual_results = generate_carousel_content_dual(
                topic=topic, brand_config=brand, research_context=research,
            )
            # Claude als Hauptversion, Gemini als Fallback
            content = dual_results.get("claude")
            if content is None:
                content = dual_results.get("gemini")
            if content is None:
                raise RuntimeError("Weder Claude noch Gemini konnten Content generieren.")

            # Beide Varianten als separate Dateien speichern
            for provider, result in dual_results.items():
                if result is None:
                    continue
                with open(os.path.join(output_dir, f"slides_content_{provider}.json"), "w",
                          encoding="utf-8") as f:
                    json.dump(result["slides"], f, ensure_ascii=False, indent=2)
                with open(os.path.join(output_dir, f"carousel_content_{provider}.json"), "w",
                          encoding="utf-8") as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)
                result["manychat_keyword"] = manychat_keyword
                formatted_variant = self.formatter.format_post(
                    result, platform, brand_config=brand)
                self._save_readable_texts(
                    result, "carousel", output_dir, formatted_variant,
                    filename=f"texte_{provider}.txt")
                print(f"         ✅ {provider.title()}-Variante gespeichert")
        else:
            # Content generieren
            content = generate_carousel_content(
                topic=topic,
                brand_config=brand,
                research_context=research,
            )

        # Slide-Content speichern (für spätere Einzelslide-Regenerierung)
        with open(os.path.join(output_dir, "slides_content.json"), "w",
                  encoding="utf-8") as f:
            json.dump(content["slides"], f, ensure_ascii=False, indent=2)

        # Vollständigen Content speichern (inkl. Caption und Hashtags)
        with open(os.path.join(output_dir, "carousel_content.json"), "w",
                  encoding="utf-8") as f:
            json.dump(content, f, ensure_ascii=False, indent=2)

        # Bilder rendern (nur wenn gewünscht)
        if render_images:
            dimensions = brand.carousel.get("default_dimensions", "portrait")
            render_carousel(
                slides=content["slides"],
                dimensions=dimensions,
                brand_config=brand,
                output_dir=output_dir,
            )

        # ManyChat-Keyword für Formatter bereitstellen
        content["manychat_keyword"] = manychat_keyword

        # Plattformspezifisch formatieren
        formatted = self.formatter.format_post(content, platform, brand_config=brand)

        # Dateien speichern
        self._save_text_files(formatted, output_dir, platform)
        self._save_readable_texts(content, "carousel", output_dir, formatted)

        return content

    def _generate_single_image(self, topic: str, platform: str, brand,
                                research: str, output_dir: str,
                                render_images: bool = True,
                                manychat_keyword: str = "",
                                dual_mode: bool = False):
        """Generiert einen Einzelbild+Text-Post mit Bild (Infografik oder Foto)."""
        if dual_mode:
            from content_generator import generate_single_image_content_dual
            print("         🔄 Claude + Gemini parallel...")
            dual_results = generate_single_image_content_dual(
                topic=topic, platform=platform,
                brand_config=brand, research_context=research,
            )
            content = dual_results.get("claude")
            if content is None:
                content = dual_results.get("gemini")
            if content is None:
                raise RuntimeError("Weder Claude noch Gemini konnten Content generieren.")

            for provider, result in dual_results.items():
                if result is None:
                    continue
                with open(os.path.join(output_dir, f"single_image_content_{provider}.json"), "w",
                          encoding="utf-8") as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)
                result["manychat_keyword"] = manychat_keyword
                formatted_variant = self.formatter.format_post(
                    result, platform, brand_config=brand)
                self._save_readable_texts(
                    result, "single_image", output_dir, formatted_variant,
                    filename=f"texte_{provider}.txt")
                print(f"         ✅ {provider.title()}-Variante gespeichert")
        else:
            content = generate_single_image_content(
                topic=topic,
                platform=platform,
                brand_config=brand,
                research_context=research,
            )

        # Content speichern (für späteres Rendering)
        with open(os.path.join(output_dir, "single_image_content.json"), "w",
                  encoding="utf-8") as f:
            json.dump(content, f, ensure_ascii=False, indent=2)

        # ManyChat-Keyword für Formatter bereitstellen
        content["manychat_keyword"] = manychat_keyword

        formatted = self.formatter.format_post(content, platform, brand_config=brand)
        self._save_text_files(formatted, output_dir, platform)
        self._save_readable_texts(content, "single_image", output_dir, formatted)

        # Bilder rendern (nur wenn gewünscht)
        if render_images:
            image_path = os.path.join(output_dir, "image.png")
            image_suggestion = content.get("image_suggestion", topic)
            self._generate_photo(image_suggestion, image_path, output_dir, platform=platform)

        return content

    def _render_infographic(self, infographic_data: dict, brand, output_path: str):
        """Rendert eine Infografik aus strukturierten Daten."""
        colors = brand.colors
        bg_style = infographic_data.get("bg_style", "dark")

        if bg_style == "dark":
            bg_color = colors.get("primary", "#1a5fa6")
            text_color = colors.get("text_light", "#ffffff")
        else:
            bg_color = colors.get("secondary", "#d4eaf7")
            text_color = colors.get("text_dark", "#1a3d6e")

        template_content = {
            "bg_color": bg_color,
            "text_color": text_color,
            "accent_color": colors.get("accent", "#f0901e"),
            "headline": infographic_data.get("headline", []),
            "facts": infographic_data.get("facts", []),
            "stat_callout": infographic_data.get("stat_callout"),
            "footer_text": infographic_data.get("footer_text", ""),
            "bg_decoration": infographic_data.get("bg_decoration", ""),
        }

        # Maskottchen nur wenn Brand es unterstützt
        if brand.mascot.get("enabled"):
            template_content["comic"] = infographic_data.get("comic")

        dimensions = brand.carousel.get("default_dimensions", "portrait")

        render_slide(
            template_name="infographic",
            content=template_content,
            dimensions=dimensions,
            output_path=output_path,
            brand_config=brand,
        )
        print(f"         Infografik gerendert: {os.path.basename(output_path)}")

    def _generate_photo(self, prompt: str, image_path: str, output_dir: str,
                         platform: str = "instagram"):
        """Generiert ein Foto via Gemini Imagen 3 oder speichert Bild-Hinweis als Fallback."""
        try:
            from photo_generator import generate_photo, is_available

            if is_available():
                size = "square" if platform == "linkedin" else "portrait"
                generate_photo(prompt, image_path, size=size)
                return
        except ImportError:
            pass

        # Fallback: Bild-Hinweis speichern wenn Imagen nicht verfügbar
        print("         ⚠ Imagen 3 nicht verfügbar (GOOGLE_AI_API_KEY fehlt)")
        print("         → Bild-Hinweis in image_note.txt gespeichert")
        with open(os.path.join(output_dir, "image_note.txt"), "w",
                  encoding="utf-8") as f:
            f.write(f"Bild-Vorschlag: {prompt}\n\n")
            f.write("Imagen 3 war nicht verfügbar. Optionen:\n")
            f.write("1. GOOGLE_AI_API_KEY in .env eintragen (https://aistudio.google.com/apikey)\n")
            f.write("2. Manuell ein passendes Bild als 'image.png' ablegen\n")

    def _generate_reel(self, topic: str, platform: str, brand,
                        research: str, output_dir: str,
                        render_images: bool = True,
                        manychat_keyword: str = "",
                        dual_mode: bool = False,
                        extra_info: str = None):
        """Generiert ein Reel-Konzept (nur Text)."""
        if dual_mode:
            from content_generator import generate_reel_concept_dual
            print("         🔄 Claude + Gemini parallel...")
            dual_results = generate_reel_concept_dual(
                topic=topic, platform=platform,
                brand_config=brand, research_context=research,
                extra_context=extra_info,
            )
            content = dual_results.get("claude")
            if content is None:
                content = dual_results.get("gemini")
            if content is None:
                raise RuntimeError("Weder Claude noch Gemini konnten Content generieren.")

            for provider, result in dual_results.items():
                if result is None:
                    continue
                with open(os.path.join(output_dir, f"reel_content_{provider}.json"), "w",
                          encoding="utf-8") as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)
                result["manychat_keyword"] = manychat_keyword
                formatted_variant = self.formatter.format_post(
                    result, platform, brand_config=brand)
                self._save_readable_texts(
                    result, "reel_concept", output_dir, formatted_variant,
                    filename=f"texte_{provider}.txt")
                print(f"         ✅ {provider.title()}-Variante gespeichert")
        else:
            content = generate_reel_concept(
                topic=topic,
                platform=platform,
                brand_config=brand,
                research_context=research,
                extra_context=extra_info,
            )

        # Content speichern (für späteres Rendering)
        with open(os.path.join(output_dir, "reel_content.json"), "w",
                  encoding="utf-8") as f:
            json.dump(content, f, ensure_ascii=False, indent=2)

        # Konzept als Markdown speichern
        concept = content.get("concept", {})
        concept_md = f"""# Reel-Konzept: {concept.get('title', topic)}

## Hook (erste 3 Sekunden)
{concept.get('hook', '')}

## Skript
"""
        for i, scene in enumerate(concept.get("script", []), 1):
            concept_md += f"{i}. {scene}\n"

        concept_md += f"""
## Details
- Dauer: {concept.get('duration', '30-45 Sekunden')}
- Musik: {concept.get('music_suggestion', '')}
- CTA: {concept.get('cta', '')}

## Text-Overlays
"""
        for overlay in concept.get("text_overlays", []):
            concept_md += f"- {overlay}\n"

        with open(os.path.join(output_dir, "concept.md"), "w",
                  encoding="utf-8") as f:
            f.write(concept_md)

        # Self-Shot-Videoskript generieren
        try:
            print("         📱 Self-Shot-Skript generieren...")
            selfshot = generate_selfshot_script(
                topic=topic, platform=platform,
                brand_config=brand, research_context=research,
                extra_context=extra_info,
            )
            with open(os.path.join(output_dir, "selfshot_script.json"), "w",
                      encoding="utf-8") as f:
                json.dump(selfshot, f, ensure_ascii=False, indent=2)

            # Teleprompter-Markdown speichern
            ss = selfshot.get("selfshot", {})
            selfshot_md = f"""# Self-Shot-Skript: {ss.get('title', topic)}

## Setup
{ss.get('setup_tipp', 'Frontkamera, Hochformat, gute Beleuchtung')}

## Hook (erste 3 Sekunden)
{ss.get('hook_aktion', '')}

## Sprechtext
"""
            for si, satz in enumerate(ss.get("sprechtext", []), 1):
                selfshot_md += f"{si}. {satz}\n"

            selfshot_md += f"""
## Text-Overlays
"""
            for overlay in ss.get("text_overlays", []):
                selfshot_md += f"- {overlay}\n"

            selfshot_md += f"""
## Details
- Dauer: {ss.get('duration', '20-30 Sekunden')}
- CTA: {ss.get('cta', '')}
"""
            with open(os.path.join(output_dir, "selfshot_script.md"), "w",
                      encoding="utf-8") as f:
                f.write(selfshot_md)

            print("         ✅ Self-Shot-Skript gespeichert")
        except Exception as e:
            print(f"         ⚠ Self-Shot-Skript: {e}")

        # ManyChat-Keyword für Formatter bereitstellen
        content["manychat_keyword"] = manychat_keyword

        # Caption und Hashtags
        formatted = self.formatter.format_post(content, platform, brand_config=brand)
        self._save_text_files(formatted, output_dir, platform)

        # Reel-Cover-Content bauen und als JSON speichern
        # (muss VOR _save_readable_texts passieren, damit texte.txt den Cover-Abschnitt enthält)
        cover_content = self._build_reel_cover_content(content, brand)
        cover_json = os.path.join(output_dir, "reel_cover_content.json")
        with open(cover_json, "w", encoding="utf-8") as f:
            json.dump(cover_content, f, ensure_ascii=False, indent=2)

        self._save_readable_texts(content, "reel_concept", output_dir, formatted)

        # Reel-Cover rendern (nur bei Bild-Rendering)
        if render_images:
            try:
                self._generate_reel_cover(content, brand, output_dir, topic)
            except Exception as e:
                print(f"         ⚠ Reel-Cover: {e}")

        return content

    def _generate_reel_cover(self, content: dict, brand,
                              output_dir: str, topic_fallback: str):
        """Generiert ein Reel-Cover-Bild im Carousel-Cover-Stil.

        Wenn reel_cover_content.json existiert, wird daraus gerendert.
        Sonst wird der Cover-Content aus dem Reel-Konzept gebaut und gespeichert.
        """
        cover_json = os.path.join(output_dir, "reel_cover_content.json")

        # texte.txt-Änderungen synchronisieren
        self._sync_reel_cover_if_modified(output_dir)

        if os.path.exists(cover_json):
            # Aus gespeichertem Cover-Content rendern
            with open(cover_json, "r", encoding="utf-8") as f:
                template_content = json.load(f)
        else:
            # Cover-Content aus Reel-Konzept bauen
            template_content = self._build_reel_cover_content(
                content, brand
            )
            # Cover-Content speichern
            with open(cover_json, "w", encoding="utf-8") as f:
                json.dump(template_content, f, ensure_ascii=False, indent=2)

        dimensions = brand.carousel.get("default_dimensions", "portrait")
        cover_path = os.path.join(output_dir, "reel_cover.png")

        render_slide(
            template_name="cover",
            content=template_content,
            dimensions=dimensions,
            output_path=cover_path,
            brand_config=brand,
        )
        print(f"         Reel-Cover gerendert: reel_cover.png")

    def _build_reel_cover_content(self, content: dict, brand) -> dict:
        """Baut den Cover-Content-Dict aus dem Reel-Konzept."""
        concept = content.get("concept", {})
        title = concept.get("title", "")
        hook = concept.get("hook", "")

        # Headline aus dem Reel-Titel bauen
        # Stencil-Headline (BlackOpsOne 140px) darf max ~15 Zeichen haben,
        # sonst läuft sie aus dem Bild. Daher: Erste 2 kurze Wörter als
        # Stencil, Rest als Sub-Headline.
        headline_lines = self._split_title_for_cover(title, brand)

        # Hook kürzen
        if hook and len(hook) > 60:
            hook = hook[:57] + "..."

        template_content = {
            "bg_color": brand.colors.get("primary", "#1a5fa6"),
            "text_color": brand.colors.get("text_light", "#ffffff"),
            "headline_lines": headline_lines,
            "hook": hook,
            "subhook": concept.get("cta", ""),
            "hashtag": "",
        }

        # Maskottchen
        if brand.mascot.get("enabled"):
            template_content["comic"] = 4  # Idee/Glühbirne

        return template_content

    def _split_title_for_cover(self, title: str, brand) -> list:
        """Splittet einen Titel intelligent in Stencil + Sub-Headline.

        BlackOpsOne (Stencil) bei 140px ist sehr breit - max ~15 Zeichen
        passen auf eine Zeile (bei 1080px Breite minus Padding).
        Wenn ein Comic vorhanden ist, sogar nur ~12 Zeichen (max-width: 700px).
        """
        accent = brand.colors.get("accent", "#f0901e")
        text_light = brand.colors.get("text_light", "#ffffff")
        max_stencil_chars = 15  # Sicherheitsgrenze für Stencil-Headline

        # Satzzeichen am Ende entfernen für saubere Headlines
        clean_title = title.rstrip("!?.,:;")

        words = clean_title.split()
        if not words:
            return [{"text": "TITEL", "style": "stencil", "color": accent}]

        if len(words) <= 2:
            return [{"text": clean_title.upper(), "style": "stencil", "color": accent}]

        # Finde den besten Split-Punkt: Stencil-Teil soll max_stencil_chars nicht überschreiten
        stencil_words = []
        for word in words:
            test = " ".join(stencil_words + [word]).upper()
            if len(test) <= max_stencil_chars:
                stencil_words.append(word)
            else:
                break

        # Mindestens 1 Wort als Stencil
        if not stencil_words:
            stencil_words = [words[0]]

        remaining = words[len(stencil_words):]

        lines = [
            {
                "text": " ".join(stencil_words).upper(),
                "style": "stencil",
                "color": accent,
            },
        ]

        if remaining:
            lines.append({
                "text": " ".join(remaining),
                "style": "sub",
                "color": text_light,
            })

        return lines

    def _sync_reel_cover_if_modified(self, output_dir: str):
        """Synchronisiert texte.txt → reel_cover_content.json falls texte.txt neuer ist."""
        texte_file = os.path.join(output_dir, "texte.txt")
        cover_json = os.path.join(output_dir, "reel_cover_content.json")

        if not os.path.exists(texte_file) or not os.path.exists(cover_json):
            return

        texte_mtime = os.path.getmtime(texte_file)
        json_mtime = os.path.getmtime(cover_json)

        if texte_mtime <= json_mtime:
            return

        with open(texte_file, "r", encoding="utf-8") as f:
            texte_content = f.read()

        with open(cover_json, "r", encoding="utf-8") as f:
            cover_content = json.load(f)

        sections = self._parse_texte_sections(texte_content)
        cover_section = sections.get("Reel-Cover", "")
        if not cover_section:
            return

        changed = False

        # Headline parsen
        headline_val = self._extract_field(cover_section, "Headline")
        if headline_val:
            parts = headline_val.split(" / ")
            new_lines = []
            for i, part in enumerate(parts):
                if i == 0:
                    new_lines.append({
                        "text": part.strip(),
                        "style": "stencil",
                        "color": cover_content.get("headline_lines", [{}])[0].get(
                            "color", "#f0901e"
                        ),
                    })
                else:
                    new_lines.append({
                        "text": part.strip(),
                        "style": "sub",
                        "color": cover_content.get("headline_lines", [{}])[-1].get(
                            "color", "#ffffff"
                        ),
                    })
            if new_lines:
                cover_content["headline_lines"] = new_lines
                changed = True

        # Hook
        hook_val = self._extract_field(cover_section, "Hook")
        if hook_val is not None and cover_content.get("hook") != hook_val:
            cover_content["hook"] = hook_val
            changed = True

        # Subhook
        subhook_val = self._extract_field(cover_section, "Subhook")
        if subhook_val is not None and cover_content.get("subhook") != subhook_val:
            cover_content["subhook"] = subhook_val
            changed = True

        # Hashtag
        hashtag_val = self._extract_field(cover_section, "Hashtag")
        if hashtag_val is not None and cover_content.get("hashtag") != hashtag_val:
            cover_content["hashtag"] = hashtag_val
            changed = True

        if changed:
            with open(cover_json, "w", encoding="utf-8") as f:
                json.dump(cover_content, f, ensure_ascii=False, indent=2)
            print(f"  ↻ Reel-Cover aus texte.txt synchronisiert")

    def _generate_story_teaser(self, content: dict, post_type: str,
                                brand, output_dir: str, topic_fallback: str):
        """Generiert einen Story-Teaser (9:16, 1080x1920) für den Post."""
        colors = brand.colors
        headline = []
        teaser = ""
        comic = None

        if post_type == "carousel" and content.get("slides"):
            cover_content = content["slides"][0].get("content", {})
            for line in cover_content.get("headline_lines", [])[:3]:
                style = line.get("style", "normal")
                if style == "sub":
                    style = "normal"
                headline.append({"text": line.get("text", ""), "style": style})
            teaser = cover_content.get("hook", "")
            comic = cover_content.get("comic")

        elif post_type == "single_image":
            # Headline aus Caption extrahieren (erste Zeile oder Topic-Fallback)
            caption = content.get("caption", topic_fallback)
            first_line = caption.split("\n")[0].strip()
            if len(first_line) > 60:
                first_line = first_line[:57] + "..."
            headline = [{"text": first_line, "style": "normal"}]
            teaser = content.get("image_suggestion", topic_fallback)

        elif post_type == "reel_concept":
            # Aus reel_cover_content.json lesen (konsistent mit Cover)
            cover_json = os.path.join(output_dir, "reel_cover_content.json")
            if os.path.exists(cover_json):
                with open(cover_json, "r", encoding="utf-8") as f:
                    cover_data = json.load(f)
                for line in cover_data.get("headline_lines", [])[:3]:
                    style = line.get("style", "normal")
                    if style == "sub":
                        style = "normal"
                    headline.append({"text": line.get("text", ""), "style": style})
                teaser = cover_data.get("hook", "")
                comic = cover_data.get("comic")
            else:
                concept = content.get("concept", {})
                title = concept.get("title", topic_fallback)
                words = title.split()
                if len(words) > 2:
                    mid = len(words) // 2
                    headline = [
                        {"text": " ".join(words[:mid]), "style": "stencil"},
                        {"text": " ".join(words[mid:]), "style": "normal"},
                    ]
                else:
                    headline = [{"text": title, "style": "stencil"}]
                teaser = concept.get("hook", "")

        # Fallback: Topic als Headline
        if not headline:
            words = topic_fallback.split()
            if len(words) > 2:
                mid = len(words) // 2
                headline = [
                    {"text": " ".join(words[:mid]), "style": "stencil"},
                    {"text": " ".join(words[mid:]), "style": "normal"},
                ]
            else:
                headline = [{"text": topic_fallback, "style": "stencil"}]

        # Teaser kürzen
        if teaser and len(teaser) > 80:
            teaser = teaser[:77] + "..."

        template_content = {
            "bg_color": colors.get("primary", "#1a5fa6"),
            "text_color": colors.get("text_light", "#ffffff"),
            "accent_color": colors.get("accent", "#f0901e"),
            "badge_text": "NEUER POST",
            "headline": headline,
            "teaser": teaser,
            "cta_text": "Jetzt ansehen",
        }

        # Maskottchen nur wenn Brand es unterstützt
        if brand.mascot.get("enabled") and comic:
            template_content["comic"] = comic

        story_path = os.path.join(output_dir, "story.png")
        render_slide(
            template_name="story_teaser",
            content=template_content,
            dimensions="story",
            output_path=story_path,
            brand_config=brand,
        )
        print(f"         Story-Teaser gerendert: story.png")

    def _save_text_files(self, formatted: dict, output_dir: str, platform: str,
                         post_type: str = None):
        """Speichert Caption, Hashtags und Metadaten."""
        # Caption
        caption = formatted.get("caption", "")
        if caption:
            with open(os.path.join(output_dir, "caption.txt"), "w",
                      encoding="utf-8") as f:
                f.write(caption)

        # First Comment (nur Instagram)
        first_comment = formatted.get("first_comment")
        if first_comment:
            with open(os.path.join(output_dir, "first_comment.txt"), "w",
                      encoding="utf-8") as f:
                f.write(first_comment)

        # Post-Info
        info = {
            "platform": platform,
            "status": "generated",
            "generated_at": __import__("datetime").datetime.now().isoformat(),
        }
        if post_type:
            info["type"] = post_type
        if formatted.get("hashtags_in_caption"):
            info["hashtags_in_caption"] = formatted["hashtags_in_caption"]
        if formatted.get("hashtags_in_comment"):
            info["hashtags_in_comment"] = formatted["hashtags_in_comment"]

        with open(os.path.join(output_dir, "post_info.yaml"), "w",
                  encoding="utf-8") as f:
            yaml.dump(info, f, default_flow_style=False, allow_unicode=True)

    def _save_readable_texts(self, content: dict, post_type: str,
                              output_dir: str, formatted: dict,
                              filename: str = "texte.txt"):
        """Speichert eine lesbare Textdatei mit allen Inhalten des Posts."""
        lines = []

        if post_type == "carousel":
            slides = content.get("slides", [])
            slide_names = {
                "cover": "COVER",
                "content_bullets": "BULLETS",
                "content_stats": "STATISTIKEN",
                "content_checklist": "CHECKLISTE",
                "cta": "CTA (Call to Action)",
            }
            for i, slide in enumerate(slides, 1):
                template = slide.get("template", "?")
                label = slide_names.get(template, template)
                c = slide.get("content", {})
                lines.append(f"═══ Slide {i}: {label} ═══")
                lines.append("")

                if template == "cover":
                    headline_parts = [
                        h.get("text", "")
                        for h in c.get("headline_lines", [])
                    ]
                    lines.append(f"Headline:   {' / '.join(headline_parts)}")
                    if c.get("hook"):
                        lines.append(f"Hook:       {c['hook']}")
                    if c.get("subhook"):
                        lines.append(f"Subhook:    {c['subhook']}")
                    if c.get("hashtag"):
                        lines.append(f"Hashtag:    {c['hashtag']}")

                elif template == "content_bullets":
                    header = c.get("header", {})
                    header_lines = header.get("lines", [])
                    if header_lines:
                        header_text = " / ".join(
                            h.get("text", "") for h in header_lines
                        )
                        lines.append(f"Header:     {header_text}")
                    if c.get("intro"):
                        lines.append(f"Intro:      {c['intro']}")
                    lines.append("Bullets:")
                    for bullet in c.get("bullets", []):
                        lines.append(
                            f"  • {bullet.get('title', '')}: "
                            f"{bullet.get('desc', '')}"
                        )

                elif template == "content_stats":
                    if c.get("headline"):
                        lines.append(f"Headline:   {c['headline']}")
                    lines.append("Statistiken:")
                    for stat in c.get("stats", []):
                        lines.append(
                            f"  • {stat.get('number', '')} – "
                            f"{stat.get('label', '')}"
                        )
                    if c.get("body"):
                        lines.append(f"Text:       {c['body']}")
                    if c.get("highlight"):
                        lines.append(f"Highlight:  {c['highlight']}")

                elif template == "content_checklist":
                    headline_parts = c.get("headline", [])
                    if isinstance(headline_parts, list):
                        headline_text = "".join(
                            h.get("text", "") for h in headline_parts
                        )
                        lines.append(f"Headline:   {headline_text}")
                    if c.get("subtitle"):
                        lines.append(f"Untertitel: {c['subtitle']}")
                    lines.append("Checkliste:")
                    for item in c.get("items", []):
                        lines.append(f"  ✓ {item}")

                elif template == "cta":
                    headline_parts = c.get("headline", [])
                    if isinstance(headline_parts, list):
                        headline_text = "".join(
                            h.get("text", "") for h in headline_parts
                        )
                        lines.append(f"Headline:   {headline_text}")
                    if c.get("body"):
                        lines.append(f"Text:       {c['body']}")
                    if c.get("bullets"):
                        for b in c["bullets"]:
                            lines.append(f"  • {b}")
                    if c.get("cta_text"):
                        cta = c["cta_text"].replace("\n", " ")
                        lines.append(f"CTA:        {cta}")

                lines.append("")

        elif post_type == "single_image":
            lines.append("═══ Einzelbild (Foto) ═══")
            lines.append("")
            if content.get("image_suggestion"):
                lines.append(f"Bild-Idee:  {content['image_suggestion']}")
            lines.append("")

        elif post_type == "reel_concept":
            concept = content.get("concept", {})
            lines.append("═══ Reel-Konzept ═══")
            lines.append("")
            if concept.get("title"):
                lines.append(f"Titel:      {concept['title']}")
            if concept.get("hook"):
                lines.append(f"Hook:       {concept['hook']}")
            if concept.get("script"):
                lines.append("Skript:")
                for si, scene in enumerate(concept["script"], 1):
                    lines.append(f"  {si}. {scene}")
            if concept.get("duration"):
                lines.append(f"Dauer:      {concept['duration']}")
            if concept.get("music_suggestion"):
                lines.append(f"Musik:      {concept['music_suggestion']}")
            if concept.get("cta"):
                lines.append(f"CTA:        {concept['cta']}")
            if concept.get("text_overlays"):
                lines.append("Text-Overlays:")
                for overlay in concept["text_overlays"]:
                    lines.append(f"  • {overlay}")
            lines.append("")

            # Reel-Cover-Texte aus reel_cover_content.json lesen
            cover_json = os.path.join(output_dir, "reel_cover_content.json")
            if os.path.exists(cover_json):
                with open(cover_json, "r", encoding="utf-8") as f:
                    cover = json.load(f)
            else:
                # Falls noch nicht gespeichert: aus Konzept ableiten
                cover = None

            if cover:
                lines.append("═══ Reel-Cover ═══")
                lines.append("")
                headline_parts = [
                    h.get("text", "")
                    for h in cover.get("headline_lines", [])
                ]
                lines.append(f"Headline:   {' / '.join(headline_parts)}")
                if cover.get("hook"):
                    lines.append(f"Hook:       {cover['hook']}")
                if cover.get("subhook"):
                    lines.append(f"Subhook:    {cover['subhook']}")
                if cover.get("hashtag"):
                    lines.append(f"Hashtag:    {cover['hashtag']}")
                lines.append("")

            # Self-Shot-Skript aus selfshot_script.json lesen
            selfshot_json = os.path.join(output_dir, "selfshot_script.json")
            if os.path.exists(selfshot_json):
                with open(selfshot_json, "r", encoding="utf-8") as f:
                    selfshot_data = json.load(f)
                ss = selfshot_data.get("selfshot", {})
                if ss:
                    lines.append("═══ Self-Shot-Skript ═══")
                    lines.append("")
                    if ss.get("title"):
                        lines.append(f"Titel:      {ss['title']}")
                    if ss.get("hook_aktion"):
                        lines.append(f"Hook:       {ss['hook_aktion']}")
                    if ss.get("sprechtext"):
                        lines.append("Sprechtext:")
                        for si, satz in enumerate(ss["sprechtext"], 1):
                            lines.append(f"  {si}. {satz}")
                    if ss.get("duration"):
                        lines.append(f"Dauer:      {ss['duration']}")
                    if ss.get("setup_tipp"):
                        lines.append(f"Setup:      {ss['setup_tipp']}")
                    if ss.get("cta"):
                        lines.append(f"CTA:        {ss['cta']}")
                    if ss.get("text_overlays"):
                        lines.append("Text-Overlays:")
                        for overlay in ss["text_overlays"]:
                            lines.append(f"  • {overlay}")
                    lines.append("")

        # Caption und First Comment anhängen
        lines.append("═══ Caption ═══")
        lines.append("")
        caption = (formatted.get("caption") or "").strip()
        if not caption:
            caption = (content.get("caption") or "").strip()
        lines.append(caption)
        lines.append("")

        first_comment = (formatted.get("first_comment") or "").strip()
        if first_comment:
            lines.append("═══ First Comment ═══")
            lines.append("")
            lines.append(first_comment)
            lines.append("")

        with open(os.path.join(output_dir, filename), "w",
                  encoding="utf-8") as f:
            f.write("\n".join(lines))

    def generate_reel_video(self, campaign, post_index: int,
                             style_hints: str = ""):
        """Generiert ein Reel-Video via Google Veo für einen Reel-Post.

        Args:
            campaign: Kampagnen-Objekt.
            post_index: Index des Posts (0-basiert).
            style_hints: Optionale Stil-Hinweise vom Benutzer.

        Returns:
            Pfad zum generierten reel.mp4 oder None bei Fehler.
        """
        from veo_generator import generate_reel_video, is_available

        if not is_available():
            print("  ⚠ Veo ist nicht verfügbar (GOOGLE_AI_API_KEY fehlt)")
            return None

        strategy = campaign.strategy
        posts = strategy.get("posts", [])
        post = posts[post_index]
        output_dir = os.path.join(campaign.campaign_dir, post["output_dir"])

        # Reel-Konzept laden
        reel_json = os.path.join(output_dir, "reel_content.json")
        if not os.path.exists(reel_json):
            print(f"  ❌ Kein Reel-Konzept gefunden: {reel_json}")
            return None

        with open(reel_json, "r", encoding="utf-8") as f:
            reel_data = json.load(f)

        concept = reel_data.get("concept", {})
        if not concept.get("script"):
            print("  ❌ Kein Skript im Reel-Konzept.")
            return None

        brand = load_brand(campaign.brand_id)

        try:
            reel_path = generate_reel_video(
                concept=concept,
                output_dir=output_dir,
                style_hints=style_hints,
                brand_config=brand,
            )
            return reel_path
        except Exception as e:
            print(f"  ❌ Video-Generierung fehlgeschlagen: {e}")
            return None
