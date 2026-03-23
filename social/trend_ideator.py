"""
Trend-Ideenfindung - Synthetisiert Recherche zu 4 Content-Ideen via Claude.

Input: research_raw.json (aus TrendResearcher)
Output: ideas.yaml mit genau 4 Ideen (2 privat, 2 gewerbe)
"""

import json
import os
import time
from datetime import datetime

import anthropic
import yaml

from config import (BUSINESS_OWNER_NAME, BUSINESS_COMPANY_TITLE,
                     BUSINESS_CITY, BUSINESS_REGION, BUSINESS_LOCATION)

import config
from social import topic_history


client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY) if config.ANTHROPIC_API_KEY else None


class TrendIdeator:
    """Generiert 4 Content-Ideen aus Recherche-Ergebnissen."""

    def generate_ideas(self, research_data: dict, output_dir: str) -> list:
        """Analysiert Recherche und generiert genau 4 Content-Ideen.

        Args:
            research_data: Dict aus TrendResearcher.run_full_research()
            output_dir: Verzeichnis fuer ideas.yaml

        Returns:
            Liste mit 4 Ideen-Dicts
        """
        print("\n=== Ideenfindung starten ===\n")

        # Research-Daten als kompakten Context aufbereiten
        context = self._build_research_context(research_data)

        # Themen-Historie laden (letzte 8 Wochen)
        history_context = topic_history.build_history_context(weeks=8)

        today = datetime.now().strftime("%d. %B %Y")
        year = datetime.now().year

        prompt = f"""Du bist der Content-Stratege fuer {BUSINESS_OWNER_NAME}, {BUSINESS_COMPANY_TITLE}
in {BUSINESS_LOCATION}. Du planst woechentlichen Content fuer
Website-Artikel und Social-Media-Posts.

WICHTIG: Heute ist der {today}. Alle Themen MUESSEN aktuell sein ({year}).
Verweise auf vergangene Jahre (2024, 2023 etc.) sind NICHT erlaubt, es sei denn
als Vergleich/Rueckblick. Jahreszahlen in Titeln muessen {year} sein.

{history_context}

Hier sind die aktuellen Recherche-Ergebnisse der letzten 7 Tage:

{context}

---

ABWECHSLUNG: Waehle Themen, die sich von den kuerzlich veroeffentlichten
unterscheiden. Ein Thema darf nur wiederholt werden, wenn es in der aktuellen
Recherche stark ueberrepraesentiert ist (z.B. mehrere unabhaengige News-Quellen,
hoher Google-Trends-Score, viele Reddit-Diskussionen dazu).

Erstelle daraus genau **4 Content-Ideen**:

- **2x Privatkunden-Thema** (Zielgruppe: junge Berufstaetige, Familien, Berufseinsteiger)
  - Kanal: Instagram (Carousel-Posts mit visuellem Storytelling)
  - Ton: locker, nahbar, verstaendlich, mit Praxisbeispielen

- **2x Gewerbekunden-Thema** (Zielgruppe: KMU, Selbststaendige, Freiberufler)
  - Kanal: LinkedIn (Single-Image + Carousel, professioneller Ton)
  - Ton: fachlich, aber zugaenglich, mit konkretem Nutzen

Fuer jede Idee:
1. Waehle ein Thema, das JETZT relevant ist (aktuelle Nachrichtenlage, Trends, Saison)
2. Formuliere eine klare Kernbotschaft – positiv, loesungsorientiert und kompetent
3. Beschreibe den Content-Winkel (wie wird der Artikel aufgebaut?)
4. Liste 3-5 Research-Highlights als Faktengrundlage – JEDE Zahl mit Quelle!
5. Notiere die Tiefenrecherche: Zahlen, Studien, typische Fragen der Zielgruppe

FAKTEN-REGELN (ABSOLUT VERBINDLICH):
- Verwende AUSSCHLIESSLICH Fakten und Zahlen, die in den obigen Recherche-Ergebnissen vorkommen
  oder die Du aus allgemein bekannten, verifizierbaren Quellen kennst (Gesetze, offizielle Statistiken)
- JEDE Statistik und Zahl MUSS eine konkrete Quellenangabe haben: Name der Quelle + Jahr
  Format: "Zahl (Quelle: GDV Jahresbericht 2025)" oder "Zahl (Quelle: Destatis, Maerz 2026)"
- Wenn Du Dir bei einer Zahl unsicher bist: WEGLASSEN. Lieber 2 solide Fakten als 5 wackelige
- Erfinde KEINE Zahlen, Prozente oder Eurobetraege. Auch keine "realistischen Schaetzungen"
- Fachliche Aussagen muessen hieb- und stichfest sein – jemand vom Fach muss das pruefen koennen

TONALITAET:
- Immer positiv und loesungsorientiert formulieren (Glas-halb-voll-Prinzip)
  Beispiel: statt "Viele sind ungeschuetzt" -> "Mit dem richtigen Schutz bist Du gut aufgestellt"
  Beispiel: statt "Beitraege explodieren" -> "So kannst Du trotz steigender Beitraege sparen"
  Beispiel: statt "Risiken bedrohen Unternehmen" -> "So schuetzen sich Unternehmen erfolgreich"
- Kernbotschaft immer als Chance oder Loesung formulieren, auch bei schwierigen Themen
- Kompetent, ermutigend, lokal verankert
- Regionale Bezuege konkret machen: spezifische Ereignisse/Quellen aus {BUSINESS_CITY} und {BUSINESS_REGION}
- Bei komplexen Themen: verschiedene Perspektiven aufzeigen, Pro/Contra, differenzierte Empfehlungen

Antworte NUR mit validem JSON (kein Markdown, keine Erklaerung):
{{
  "ideas": [
    {{
      "id": "idea_01",
      "typ": "privat",
      "thema": "Titel des Themas",
      "warum_relevant": "Warum gerade jetzt? (1-2 Saetze, mit konkretem Anlass)",
      "kernbotschaft": "Die zentrale Aussage – sachlich und kompetent (1 Satz)",
      "zielkanal": "instagram",
      "zielgruppe": "z.B. junge Berufstaetige",
      "content_winkel": "Wie wird der Artikel aufgebaut? (2-3 Saetze)",
      "research_highlights": [
        "Fakt (Quelle: Name, Jahr)",
        "Fakt (Quelle: Name, Jahr)",
        "Fakt (Quelle: Name, Jahr)"
      ],
      "tiefenrecherche": {{
        "zahlen_fakten": ["Zahl + Kontext (Quelle: Name, Jahr)", "Zahl + Kontext (Quelle: Name, Jahr)"],
        "typische_fragen": ["Frage 1?", "Frage 2?"],
        "regionale_relevanz": f"Konkreter Bezug zu {BUSINESS_CITY}/{BUSINESS_REGION} (Quelle falls moeglich)"
      }},
      "quellen": ["Vollstaendiger Quellenname 1", "Vollstaendiger Quellenname 2"],
      "status": "pending"
    }},
    {{
      "id": "idea_02",
      "typ": "privat",
      ...
    }},
    {{
      "id": "idea_03",
      "typ": "gewerbe",
      "zielkanal": "linkedin",
      ...
    }},
    {{
      "id": "idea_04",
      "typ": "gewerbe",
      "zielkanal": "linkedin",
      ...
    }}
  ]
}}"""

        print("  Claude analysiert Recherche-Ergebnisse...")

        message = None
        for attempt in range(5):
            try:
                message = client.messages.create(
                    model="claude-sonnet-4-20250514",
                    max_tokens=8192,
                    messages=[{"role": "user", "content": prompt}],
                )
                break
            except anthropic.RateLimitError as e:
                wait = 30 * (2 ** attempt)  # 30s, 60s, 120s, 240s, 480s
                print(f"    Rate-Limit erreicht (Versuch {attempt + 1}/5), warte {wait}s...")
                time.sleep(wait)
                if attempt == 4:
                    raise

        if message is None:
            raise RuntimeError("Claude API-Aufruf fehlgeschlagen")

        # Antwort extrahieren
        response_text = ""
        for block in message.content:
            if hasattr(block, "text"):
                response_text += block.text

        # JSON parsen
        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start < 0 or json_end <= json_start:
            raise ValueError("Claude hat kein valides JSON zurueckgegeben")

        data = json.loads(response_text[json_start:json_end])
        ideas = data.get("ideas", [])

        if len(ideas) != 4:
            print(f"  WARNUNG: {len(ideas)} Ideen statt 4 erhalten")

        # IDs sicherstellen
        for i, idea in enumerate(ideas):
            idea["id"] = f"idea_{i+1:02d}"
            idea["status"] = "pending"
            idea["created_at"] = datetime.now().isoformat()

        # Speichern
        ideas_data = {
            "ideas": ideas,
            "generated_at": datetime.now().isoformat(),
            "research_date": research_data.get("researched_at", ""),
        }

        ideas_file = os.path.join(output_dir, "ideas.yaml")
        with open(ideas_file, "w", encoding="utf-8") as f:
            yaml.dump(ideas_data, f, default_flow_style=False,
                      allow_unicode=True, sort_keys=False)

        privat_count = sum(1 for i in ideas if i.get("typ") == "privat")
        gewerbe_count = sum(1 for i in ideas if i.get("typ") == "gewerbe")
        print(f"\n  {len(ideas)} Ideen generiert:")
        print(f"    {privat_count}x Privat (Instagram)")
        print(f"    {gewerbe_count}x Gewerbe (LinkedIn)")
        for idea in ideas:
            print(f"    - [{idea.get('typ', '?')}] {idea.get('thema', '?')}")

        return ideas

    def _build_research_context(self, research_data: dict) -> str:
        """Baut einen kompakten Text-Context aus den Recherche-Daten."""
        parts = []

        # Google Trends
        gt = research_data.get("google_trends", [])
        if gt:
            parts.append("### Google Trends (letzte 7 Tage)")
            for item in gt:
                source = item.get("source", "")
                if source == "trending_searches":
                    parts.append(
                        f"Trending: {', '.join(item.get('terms', []))}")
                elif source.startswith("interest_over_time"):
                    for kw in item.get("keywords", []):
                        parts.append(
                            f"  {kw['keyword']}: Interest {kw['avg_interest']}")
                elif source == "related_queries":
                    parts.append(
                        f"Steigende Anfragen zu \"{item.get('keyword')}\": "
                        f"{', '.join(item.get('rising_queries', []))}")

        # Reddit
        reddit = research_data.get("reddit", [])
        if reddit:
            parts.append("\n### Reddit-Diskussionen")
            for post in reddit[:10]:
                parts.append(
                    f"- [{post.get('subreddit')}] \"{post.get('title')}\" "
                    f"(Score: {post.get('score')}, "
                    f"{post.get('num_comments')} Kommentare)")
                if post.get("selftext"):
                    parts.append(f"  > {post['selftext'][:200]}")

        # Web-News
        web = research_data.get("web_news", [])
        if web:
            parts.append("\n### Aktuelle News & FAQs")
            for block in web:
                if isinstance(block, dict):
                    for news in block.get("news", []):
                        parts.append(
                            f"- NEWS [{news.get('relevance', '')}]: "
                            f"{news.get('title', '')} - "
                            f"{news.get('summary', '')}")
                    for faq in block.get("faq", []):
                        parts.append(
                            f"- FAQ [{faq.get('target', '')}]: "
                            f"{faq.get('question', '')}")
                    for reg in block.get("regional", []):
                        parts.append(
                            f"- REGIONAL: {reg.get('title', '')} - "
                            f"{reg.get('summary', '')}")

        return "\n".join(parts)
