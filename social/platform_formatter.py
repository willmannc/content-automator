"""
Plattform-Formatter - Formatiert Post-Content für verschiedene Plattformen.

Hauptaufgabe: Instagram Hashtag-Splitting (Caption vs. First Comment)
und LinkedIn-Textformatierung.
"""


class PlatformFormatter:
    """Formatiert Post-Content plattformspezifisch."""

    def format_post(self, content: dict, platform: str,
                    brand_config=None) -> dict:
        """
        Formatiert Content für die Zielplattform.

        Args:
            content: Dict mit caption, hashtags, slides (optional)
            platform: "instagram", "linkedin", "tiktok"
            brand_config: Optionale BrandConfig (für linkin.bio etc.)

        Returns:
            Dict mit caption, first_comment (wenn nötig), und Metadaten
        """
        if platform == "instagram":
            return self._format_instagram(content, brand_config)
        elif platform == "linkedin":
            return self._format_linkedin(content)
        elif platform == "tiktok":
            return self._format_tiktok(content)
        return content

    def _format_instagram(self, content: dict, brand_config=None) -> dict:
        """Instagram: Hashtag-Splitting in Caption und First Comment + linkin.bio."""
        caption = content.get("caption", "")
        all_hashtags = content.get("hashtags", "")

        # linkin.bio-Link aus Brand-Config
        linkinbio_url = ""
        if brand_config:
            linkinbio_url = brand_config.raw.get("linkinbio", "")

        # ManyChat-Keyword aus Content
        manychat_keyword = content.get("manychat_keyword", "")

        # Hashtags in Liste aufteilen
        hashtag_list = self._parse_hashtags(all_hashtags)

        # Top 5 in die Caption, Rest in den First Comment
        caption_hashtags = hashtag_list[:5]
        comment_hashtags = hashtag_list[5:]

        # Caption zusammenbauen: Text → CTA (Link-in-Bio + ManyChat) → Hashtags
        formatted_caption = caption.strip()
        if linkinbio_url:
            if manychat_keyword:
                formatted_caption += (
                    f'\n\n\U0001F449 Klick auf den Link in der Bio '
                    f'oder kommentiere einfach mit "{manychat_keyword}"!'
                )
            else:
                formatted_caption += "\n\n\U0001F449 Klick auf den Link in der Bio!"
        if caption_hashtags:
            formatted_caption += "\n\n.\n.\n.\n" + " ".join(caption_hashtags)

        # First Comment: Brand-Hashtag + restliche Hashtags
        from config import BRAND_PRIMARY_HASHTAG
        comment_parts = [BRAND_PRIMARY_HASHTAG] if BRAND_PRIMARY_HASHTAG else []
        if comment_hashtags:
            comment_parts.extend(comment_hashtags)
        first_comment = " ".join(comment_parts)

        return {
            "caption": formatted_caption,
            "first_comment": first_comment,
            "hashtags_in_caption": caption_hashtags,
            "hashtags_in_comment": comment_hashtags,
            "slides": content.get("slides", []),
        }

    def _format_linkedin(self, content: dict) -> dict:
        """LinkedIn: Storytelling-Text mit kurzen Absätzen und wenigen Hashtags."""
        caption = content.get("caption", "")
        all_hashtags = content.get("hashtags", "")

        # LinkedIn: Max 6 Hashtags am Ende
        hashtag_list = self._parse_hashtags(all_hashtags)
        linkedin_hashtags = hashtag_list[:6]

        # Text formatieren: Kurze Absätze für LinkedIn-Algorithmus
        formatted_text = self._format_linkedin_text(caption)

        # Hashtags anhängen
        if linkedin_hashtags:
            formatted_text += "\n\n" + " ".join(linkedin_hashtags)

        return {
            "caption": formatted_text,
            "first_comment": None,
            "hashtags": linkedin_hashtags,
            "slides": content.get("slides", []),
        }

    def _format_tiktok(self, content: dict) -> dict:
        """TikTok: Kurze Caption mit wenigen Hashtags."""
        caption = content.get("caption", "")
        all_hashtags = content.get("hashtags", "")

        hashtag_list = self._parse_hashtags(all_hashtags)
        tiktok_hashtags = hashtag_list[:8]

        # TikTok-Caption: Max 150 Zeichen + Hashtags
        short_caption = caption[:150].strip()
        if not short_caption.endswith((".", "!", "?")):
            # Am letzten Satzende abschneiden
            for end in (".", "!", "?"):
                last = short_caption.rfind(end)
                if last > 50:
                    short_caption = short_caption[:last + 1]
                    break

        formatted = short_caption + "\n\n" + " ".join(tiktok_hashtags)

        return {
            "caption": formatted,
            "first_comment": None,
            "hashtags": tiktok_hashtags,
        }

    def _parse_hashtags(self, hashtag_string: str) -> list:
        """Parst einen Hashtag-String in eine Liste."""
        if not hashtag_string:
            return []

        # Hashtags splitten (mit oder ohne #)
        parts = hashtag_string.replace(",", " ").split()
        hashtags = []
        for part in parts:
            part = part.strip()
            if not part:
                continue
            if not part.startswith("#"):
                part = "#" + part
            hashtags.append(part)

        return hashtags

    def _format_linkedin_text(self, text: str) -> str:
        """
        Formatiert Text für LinkedIn:
        - Kurze Absätze (1-2 Sätze)
        - Leerzeilen zwischen Absätzen
        - Erste Zeile ist der Hook
        """
        if not text:
            return ""

        # Bereits formatiert? (enthält Doppel-Newlines)
        if "\n\n" in text:
            return text.strip()

        # Text in Sätze aufteilen
        sentences = []
        current = ""
        for char in text:
            current += char
            if char in ".!?" and len(current) > 10:
                sentences.append(current.strip())
                current = ""
        if current.strip():
            sentences.append(current.strip())

        if not sentences:
            return text

        # Erste 1-2 Sätze = Hook (immer eigener Absatz)
        paragraphs = [sentences[0]]

        # Rest in 2er-Gruppen als Absätze
        i = 1
        while i < len(sentences):
            if i + 1 < len(sentences):
                paragraphs.append(sentences[i] + " " + sentences[i + 1])
                i += 2
            else:
                paragraphs.append(sentences[i])
                i += 1

        return "\n\n".join(paragraphs)
