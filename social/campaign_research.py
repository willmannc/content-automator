"""
Kampagnen-Recherche - Themen-Analyse via Claude API.

Liest Benutzer-Assets ein, nutzt Claudes Wissen und erstellt
ein strukturiertes Recherche-Dokument.
"""

import anthropic
from config import ANTHROPIC_API_KEY
from social.asset_reader import AssetReader
from social.brand_config import load_brand


client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY) if ANTHROPIC_API_KEY else None


class CampaignResearcher:
    """Recherchiert Themen via Claude und eingelesene Assets."""

    def __init__(self):
        self.asset_reader = AssetReader()

    def refine_topic(self, topic_input: str) -> dict:
        """Konkretisiert ein Thema via Claude."""
        prompt = f"""Du bist ein Social-Media-Stratege für einen deutschen Versicherungsmakler.
Der Benutzer möchte eine Kampagne zu folgendem Thema erstellen:

"{topic_input}"

Erstelle eine strukturierte Themendefinition. Antworte NUR mit validem JSON:

{{
  "title": "Prägnanter Kampagnen-Titel (max 60 Zeichen)",
  "description": "Ausführlichere Beschreibung des Themas (1-2 Sätze)",
  "keywords": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5"]
}}"""

        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=512,
            messages=[{"role": "user", "content": prompt}],
        )

        import json
        response_text = message.content[0].text.strip()
        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            response_text = response_text[json_start:json_end]
        return json.loads(response_text)

    def research_topic(self, campaign, feedback: str = None,
                       web_search: bool = False) -> str:
        """
        Führt eine vollständige Themen-Recherche durch.

        Args:
            campaign: Campaign-Objekt mit topic und assets_folder
            feedback: Optionales Feedback zur Anpassung
            web_search: Web-Recherche via Anthropic API aktivieren

        Returns:
            Markdown-Text mit Recherche-Ergebnissen
        """
        topic = campaign.topic
        asset_text = self.asset_reader.read_summary(campaign.assets_folder)

        # Brand-Kontext für die gewählte Plattform laden
        brand_context = ""
        try:
            brand = load_brand(campaign.brand_id)
            brand_context = (
                f"- {brand.display_name} ({', '.join(brand.platforms)}): "
                f"{brand.content.get('tone', '')} | "
                f"Zielgruppe: {brand.content.get('brand_context', '')}"
            )
        except Exception:
            pass

        prompt = self._build_research_prompt(
            topic=topic,
            asset_text=asset_text,
            platform=campaign.platform,
            brand_context=brand_context,
            feedback=feedback,
        )

        # API-Aufruf (mit oder ohne Web-Search)
        kwargs = {
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": prompt}],
        }

        if web_search:
            kwargs["tools"] = [{"type": "web_search_20250305", "name": "web_search"}]

        message = client.messages.create(**kwargs)

        # Antwort extrahieren (mit oder ohne Tool-Use)
        result_parts = []
        for block in message.content:
            if hasattr(block, "text"):
                result_parts.append(block.text)

        return "\n".join(result_parts)

    def _build_research_prompt(self, topic: dict, asset_text: str,
                                platform: str, brand_context: str,
                                feedback: str = None) -> str:
        """Baut den Recherche-Prompt für eine einzelne Plattform."""
        title = topic.get("title", "")
        description = topic.get("description", "")
        keywords = ", ".join(topic.get("keywords", []))
        platform_label = platform.capitalize()

        asset_section = ""
        if asset_text:
            asset_section = f"""

## Vom Benutzer bereitgestellte Dokumente

{asset_text}
"""

        feedback_section = ""
        if feedback:
            feedback_section = f"""

## Feedback zur vorherigen Recherche
{feedback}
Bitte passe die Recherche entsprechend an.
"""

        # Plattformspezifische Recherche-Abschnitte
        if platform == "instagram":
            content_winkel = """## Content-Winkel
- 5-8 verschiedene Perspektiven auf das Thema
- Jeweils mit Typ-Vorschlag: Carousel, Einzelbild oder Reel-Idee
- Alle für Instagram optimiert"""
            storytelling = """## Storytelling-Ansätze
- 3-4 emotionale Aufhänger und Hooks
- Metaphern und Analogien aus dem Alltag
- Ansätze für Reel-Formate (kurz, visuell, catchy)"""
            hashtag_section = """## Hashtag-Vorschläge (Instagram)
- 10 große Hashtags (>100k Posts)
- 10 mittlere Hashtags (10k-100k Posts)
- 10 Nischen-Hashtags (<10k Posts)"""
        else:  # linkedin
            content_winkel = """## Content-Winkel
- 5-8 verschiedene Perspektiven auf das Thema
- Jeweils mit Typ-Vorschlag: Carousel oder Einzelbild-Storytelling
- Alle für LinkedIn optimiert (professioneller Kontext)"""
            storytelling = """## Storytelling-Ansätze
- 3-4 persönliche Geschichten-Ideen (LinkedIn-Storytelling)
- Metaphern und Analogien aus dem Berufsalltag
- Emotionale Aufhänger mit professionellem Bezug
- Erfahrungsberichte und Praxis-Einblicke"""
            hashtag_section = """## Hashtag-Vorschläge (LinkedIn)
- 10-15 relevante LinkedIn-Hashtags
- Mix aus großen (#Versicherung) und Nischen-Hashtags
- Max 6 Hashtags pro Post empfohlen"""

        return f"""Du bist ein Recherche-Experte für Social-Media-Content im Bereich Versicherung.
Diese Kampagne ist für {platform_label}.

## Aufgabe
Recherchiere das Thema "{title}" umfassend und erstelle ein strukturiertes Recherche-Dokument.
Der Content wird ausschließlich für {platform_label} erstellt.

Beschreibung: {description}
Keywords: {keywords}

## Kontext der Marke
{brand_context}
{asset_section}{feedback_section}
## Gewünschtes Format (Markdown)

Erstelle ein Recherche-Dokument mit folgender Struktur:

# Recherche: {title} ({platform_label})

## Kernfakten (nur belegbare Zahlen)
- 5-8 wichtige Fakten und Statistiken zum Thema
- JEDE Zahl MUSS eine konkrete Quellenangabe haben: "Zahl (Quelle: Name, Jahr)"
  z.B. "10,3 Mio Vertraege (Quelle: GDV Jahresbericht 2025)" oder "15% Anstieg (Quelle: Destatis, Feb 2026)"
- Nur gesicherte, verifizierbare Fakten verwenden – erfinde keine Zahlen oder Prozente
- Lieber 3 hieb- und stichfeste Fakten als 8 wackelige
- Relevant fuer die deutsche Zielgruppe, idealerweise mit regionalem Bezug (Mannheim / Rhein-Neckar)

## Faktencheck
- Liste Behauptungen auf, die haeufig zu diesem Thema kursieren
- Pruefe jede: RICHTIG (mit Quelle) / FALSCH (mit Richtigstellung) / NICHT VERIFIZIERBAR (weglassen)
- Wenn eine Zahl keine belastbare Quelle hat: als NICHT VERIFIZIERBAR kennzeichnen und nicht weiter verwenden

## Zielgruppen-Analyse
- Wer profitiert am meisten von diesem Wissen?
- Welche Beduerfnisse und Wuensche hat die Zielgruppe?
- Welche Fragen stellen sie typischerweise?
- Differenziere nach Lebenssituation wenn sinnvoll (z.B. jung vs. alt, Familien vs. Singles)

## Handlungsempfehlungen
- Konkrete, differenzierte Empfehlungen je nach Zielgruppe/Situation
- Ehrlich: Wann lohnt sich etwas, wann nicht?
- Immer die Loesungen und Chancen in den Vordergrund stellen

{content_winkel}

{storytelling}

{hashtag_section}

## Aktuelle Relevanz
- Warum ist das Thema gerade jetzt relevant?
- Konkrete lokale/regionale Bezuege (Mannheim, Rhein-Neckar) wenn moeglich
- Aktuelle Nachrichten, Gesetzesaenderungen oder Trends mit Quellenangabe

## Tonalitaets-Hinweis
- Immer positiv und loesungsorientiert formulieren (Glas-halb-voll-Prinzip)
- Den Nutzen, die Chancen und konkreten Mehrwert betonen
- Auch schwierige Themen konstruktiv einordnen: "So kannst Du Dich schuetzen" statt "Das bedroht Dich"
- Der Makler wird als kompetenter Berater positioniert, der proaktiv Chancen und Loesungen aufzeigt

## Quellen
- Liste ALLE verwendeten Quellen auf mit vollstaendigem Namen und Jahr
- Format: "Name der Quelle (Jahr)" z.B. "GDV Jahresbericht (2025)", "Bundestag Drucksache 21/4088"
- Nur Quellen auflisten, die tatsaechlich fuer Zahlen im Text verwendet wurden

Nutze dein Wissen ueber den deutschen Versicherungsmarkt.
Alle Texte auf Deutsch.
ABSOLUT WICHTIG: Fachliche Inhalte muessen hieb- und stichfest sein. Jede Zahl muss einer konkreten,
verifizierbaren Quelle zugeordnet werden koennen. Erfinde keine Statistiken. Lieber einen kuerzeren
Recherche-Bericht mit 5 soliden Fakten als einen langen mit 15 ungesicherten."""
