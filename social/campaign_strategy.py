"""
Kampagnen-Strategie - Erstellt und verfeinert Content-Strategien via Claude.

Schlägt Post-Typen, Plattformen und Timing vor.
"""

import json
import anthropic
from config import ANTHROPIC_API_KEY
from social.brand_config import load_brand


client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY) if ANTHROPIC_API_KEY else None


class CampaignStrategist:
    """Erstellt und verfeinert Kampagnen-Strategien."""

    def propose_strategy(self, campaign, feedback: str = None) -> dict:
        """
        Erstellt einen Strategie-Vorschlag basierend auf der Recherche.

        Args:
            campaign: Campaign-Objekt
            feedback: Optionales Feedback zur Anpassung

        Returns:
            Dict mit summary, timeframe, total_posts, posts[], rationale
        """
        topic = campaign.topic
        research = campaign.research_summary
        platform = campaign.platform
        brand_id = campaign.brand_id

        # Brand-Info für die gewählte Plattform laden
        brand_info = ""
        try:
            brand = load_brand(brand_id)
            dims = brand.carousel.get("default_dimensions", "portrait")
            brand_info = (
                f"- {brand_id} ({', '.join(brand.platforms)}): "
                f"Carousel ({dims}), Einzelbild+Text, Reel-Idee | "
                f"Ton: {brand.content.get('tone', '')} | "
                f"Zielgruppe: {brand.content.get('brand_context', '')}"
            )
        except Exception:
            pass

        prompt = self._build_strategy_prompt(
            topic=topic,
            research=research,
            platform=platform,
            brand_id=brand_id,
            brand_info=brand_info,
            feedback=feedback,
        )

        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}],
        )

        response_text = message.content[0].text.strip()
        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            response_text = response_text[json_start:json_end]

        return json.loads(response_text)

    def generate_single_post(self, description: str, strategy: dict,
                             platform: str = "instagram",
                             brand_id: str = "cw_social") -> dict:
        """Generiert einen einzelnen Post-Plan basierend auf einer Beschreibung."""
        existing_posts = strategy.get("posts", [])
        existing_desc = "\n".join(
            f"- {p['type']}: {p['topic_angle']}"
            for p in existing_posts
        )

        reel_hint = ""
        if platform in ("instagram", "linkedin"):
            reel_hint = ' oder "reel_concept"'

        prompt = f"""Erstelle einen einzelnen Post-Plan für {platform.capitalize()} basierend auf dieser Beschreibung:
"{description}"

Bereits geplante Posts (vermeide Überschneidungen):
{existing_desc}

Antworte NUR mit validem JSON:
{{
  "platform": "{platform}",
  "brand": "{brand_id}",
  "type": "carousel" oder "single_image"{reel_hint},
  "topic_angle": "Konkreter Blickwinkel",
  "timing_reason": "Warum dieser Zeitpunkt",
  "day_offset": 0,
  "status": "planned"
}}"""

        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=512,
            messages=[{"role": "user", "content": prompt}],
        )

        response_text = message.content[0].text.strip()
        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            response_text = response_text[json_start:json_end]

        return json.loads(response_text)

    def _build_strategy_prompt(self, topic: dict, research: str,
                                platform: str, brand_id: str,
                                brand_info: str,
                                feedback: str = None) -> str:
        """Baut den Strategie-Prompt für eine einzelne Plattform."""
        title = topic.get("title", "")
        description = topic.get("description", "")
        platform_label = platform.capitalize()

        feedback_section = ""
        if feedback:
            feedback_section = f"""

## Feedback zur vorherigen Strategie
{feedback}
Bitte passe die Strategie entsprechend an.
"""

        # Recherche kürzen falls zu lang
        research_excerpt = research[:3000] if research else "Keine Recherche vorhanden."

        # Plattformspezifische Post-Typen und Regeln
        if platform == "instagram":
            post_types_section = """## Post-Typen
- "carousel": 5-Slide-Carousel mit Bildern
- "single_image": Einzelbild mit Caption-Text
- "reel_concept": Nur Textkonzept für ein Reel/Video (Skript, kein Video generiert)"""
            platform_rules = """- Mix aus Carousel, Einzelbild und mindestens 1 Reel-Idee
- Carousels für erklärungsbedürftige/lehrreiche Themen
- Einzelbilder für emotionale Posts mit starkem Foto
- Reel-Ideen für schnelle, aufmerksamkeitsstarke Formate
- Posts auch am Wochenende möglich
- Hashtags werden automatisch aufgeteilt (Caption + First Comment)"""
            example_post = f"""    {{
      "platform": "instagram",
      "brand": "{brand_id}",
      "type": "carousel",
      "topic_angle": "Konkreter Blickwinkel für diesen Post",
      "timing_reason": "Warum dieser Zeitpunkt/diese Reihenfolge",
      "day_offset": 0,
      "status": "planned"
    }}"""
        else:  # linkedin
            post_types_section = """## Post-Typen
- "carousel": 5-Slide-Carousel mit Bildern (PDF-Carousel)
- "single_image": Einzelbild mit langem Storytelling-Text
- "reel_concept": Selfshot-Video-Konzept (Skript für Frontkamera-Aufnahme, kein Video generiert)"""
            platform_rules = """- Mix aus Carousel, Einzelbild-Storytelling und mindestens 1 Selfshot-Video-Idee
- Carousels für erklärungsbedürftige/lehrreiche Themen
- Einzelbilder für Storytelling und emotionale Posts (persönliche Geschichten)
- Selfshot-Video-Ideen für authentische, persönliche Kurzvideos (ideal für LinkedIn-Algorithmus)
- Posts bevorzugt Di-Do (höchstes Engagement)
- Kurze Absätze (1-2 Sätze) für den LinkedIn-Algorithmus
- Max 6 Hashtags pro Post"""
            example_post = f"""    {{
      "platform": "linkedin",
      "brand": "{brand_id}",
      "type": "single_image",
      "topic_angle": "Konkreter Blickwinkel für diesen Post",
      "timing_reason": "Warum dieser Zeitpunkt/diese Reihenfolge",
      "day_offset": 0,
      "status": "planned"
    }}"""

        return f"""Du bist ein Social-Media-Stratege für einen deutschen Versicherungsmakler.
Diese Kampagne ist ausschließlich für {platform_label}.

## Kampagnen-Thema
Titel: {title}
Beschreibung: {description}

## Recherche-Ergebnisse (Auszug)
{research_excerpt}

## Brand
{brand_info}

{post_types_section}
{feedback_section}
## Aufgabe
Erstelle eine Content-Strategie NUR für {platform_label}. Antworte NUR mit validem JSON:

{{
  "summary": "Zusammenfassung der Strategie in 2-3 Sätzen",
  "timeframe": "z.B. 2 Wochen",
  "total_posts": 5,
  "posts": [
{example_post}
  ],
  "rationale": "Begründung der Gesamtstrategie"
}}

## Regeln für die Strategie
- ALLE Posts sind für {platform_label} (platform: "{platform}")
- ALLE Posts nutzen brand: "{brand_id}"
{platform_rules}
- 4-6 Posts insgesamt über 2-3 Wochen verteilt
- Maximal 1 Post pro Tag
- Jeder Post hat einen eigenen, einzigartigen Blickwinkel
- topic_angle muss konkret und unterschiedlich sein (nicht generisch!)
- day_offset = Tage ab Kampagnenstart (0 = sofort)"""
