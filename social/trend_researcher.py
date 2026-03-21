"""
Trend-Recherche - Sammelt aktuelle Versicherungstrends aus mehreren Quellen.

Quellen:
1. Google Trends (pytrends) - Trending Versicherungs-Keywords in DE
2. Reddit (via Google site-search + Claude Web-Search) - r/Finanzen + r/Versicherung
3. Claude Web-Search - Aktuelle News + FAQ-Fragen
"""

import json
import os
import time
from datetime import datetime

import anthropic

import config


def _claude_call_with_retry(**kwargs):
    """Claude API-Aufruf mit Retry bei Rate-Limit (max 5 Versuche, Exponential Backoff)."""
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    for attempt in range(5):
        try:
            return client.messages.create(**kwargs)
        except anthropic.RateLimitError:
            wait = 30 * (2 ** attempt)
            print(f"    Rate-Limit erreicht (Versuch {attempt + 1}/5), warte {wait}s...")
            time.sleep(wait)
            if attempt == 4:
                raise


# ── Google Trends ─────────────────────────────────────────────────────────────

SEED_KEYWORDS_PRIVAT = [
    "Berufsunfähigkeitsversicherung",
    "Haftpflichtversicherung",
    "Hausratversicherung",
    "Zahnzusatzversicherung",
    "Wohngebäudeversicherung",
    "Tierkrankenversicherung",
    "Risikolebensversicherung",
    "Altersvorsorge",
    "Krankenversicherung privat",
    "Unfallversicherung",
]

SEED_KEYWORDS_GEWERBE = [
    "Betriebshaftpflicht",
    "Cyberversicherung",
    "D&O Versicherung",
    "Berufshaftpflicht",
    "Gewerbeversicherung",
    "Inhaltsversicherung",
    "Rechtsschutzversicherung Gewerbe",
    "Betriebliche Altersvorsorge",
    "Firmenrechtsschutz",
    "Transportversicherung",
]


class TrendResearcher:
    """Sammelt Versicherungstrends aus Google Trends, Reddit (via Google) und Web-News."""

    def __init__(self):
        self.results = {
            "google_trends": [],
            "reddit": [],
            "web_news": [],
            "researched_at": "",
        }

    def research_google_trends(self) -> list:
        """Holt trending Versicherungsbegriffe via pytrends."""
        try:
            from pytrends.request import TrendReq
        except ImportError:
            print("  WARNUNG: pytrends nicht installiert, ueberspringe Google Trends")
            return []

        print("  Google Trends: Recherche laeuft...")
        results = []

        try:
            pytrends = TrendReq(hl="de-DE", tz=60)

            # 1. Trending searches in Deutschland
            try:
                trending = pytrends.trending_searches(pn="germany")
                insurance_trending = []
                insurance_terms = [
                    "versicherung", "versichern", "schutz", "haftpflicht",
                    "rente", "vorsorge", "unfall", "schaden", "police",
                    "beitrag", "tarif", "kranken",
                ]
                for _, row in trending.iterrows():
                    term = str(row[0]).lower()
                    if any(t in term for t in insurance_terms):
                        insurance_trending.append(str(row[0]))
                if insurance_trending:
                    results.append({
                        "source": "trending_searches",
                        "terms": insurance_trending[:10],
                    })
            except Exception as e:
                print(f"    trending_searches fehlgeschlagen: {e}")

            # 2. Interest over time fuer Seed-Keywords (letzte 7 Tage)
            for batch_name, keywords in [
                ("privat", SEED_KEYWORDS_PRIVAT[:5]),
                ("gewerbe", SEED_KEYWORDS_GEWERBE[:5]),
            ]:
                try:
                    pytrends.build_payload(keywords, timeframe="now 7-d", geo="DE")
                    interest = pytrends.interest_over_time()
                    if not interest.empty:
                        # Durchschnittliches Interesse pro Keyword
                        avg_interest = {}
                        for kw in keywords:
                            if kw in interest.columns:
                                avg_interest[kw] = round(interest[kw].mean(), 1)
                        # Sortiert nach Interesse
                        sorted_kw = sorted(avg_interest.items(),
                                           key=lambda x: x[1], reverse=True)
                        results.append({
                            "source": f"interest_over_time_{batch_name}",
                            "keywords": [
                                {"keyword": k, "avg_interest": v}
                                for k, v in sorted_kw
                            ],
                        })
                    time.sleep(2)  # Rate limit
                except Exception as e:
                    print(f"    interest_over_time ({batch_name}) fehlgeschlagen: {e}")

            # 3. Related queries fuer Top-Keywords
            top_keywords = SEED_KEYWORDS_PRIVAT[:2] + SEED_KEYWORDS_GEWERBE[:2]
            for kw in top_keywords:
                try:
                    pytrends.build_payload([kw], timeframe="now 7-d", geo="DE")
                    related = pytrends.related_queries()
                    if kw in related and related[kw].get("rising") is not None:
                        rising = related[kw]["rising"]
                        if not rising.empty:
                            queries = rising.head(5)["query"].tolist()
                            results.append({
                                "source": "related_queries",
                                "keyword": kw,
                                "rising_queries": queries,
                            })
                    time.sleep(2)
                except Exception as e:
                    print(f"    related_queries ({kw}) fehlgeschlagen: {e}")

            print(f"    {len(results)} Datenpunkte gefunden")

        except Exception as e:
            print(f"  Google Trends Fehler: {e}")

        return results

    def research_reddit(self) -> list:
        """Sucht Versicherungs-Diskussionen auf Reddit via Google site-search."""
        if not config.ANTHROPIC_API_KEY:
            print("  WARNUNG: Anthropic API Key fehlt, ueberspringe Reddit-Suche")
            return []

        print("  Reddit (via Google site-search): Recherche laeuft...")
        results = []

        try:
            client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)

            prompt = """Du bist ein Marktforschungs-Assistent fuer einen deutschen Versicherungsmakler.

Suche auf Reddit nach aktuellen Versicherungs-Diskussionen. Verwende folgende Suchanfragen:

1. site:reddit.com/r/Finanzen Versicherung
2. site:reddit.com/r/Versicherung
3. site:reddit.com/r/Finanzen Berufsunfaehigkeit OR Haftpflicht OR Altersvorsorge
4. site:reddit.com/r/Finanzen Gewerbeversicherung OR Cyberversicherung OR Betriebshaftpflicht

Finde die relevantesten und aktuellsten Beitraege der letzten 1-2 Wochen.

Antworte NUR mit validem JSON:
{
  "posts": [
    {
      "subreddit": "Finanzen|Versicherung|de",
      "title": "Titel des Posts",
      "summary": "Kurze Zusammenfassung des Inhalts und der wichtigsten Antworten (2-3 Saetze)",
      "relevance": "privat|gewerbe|beide",
      "discussion_points": ["Punkt 1", "Punkt 2"],
      "url": "https://reddit.com/r/..."
    }
  ]
}

Maximal 10 Posts. Nur Posts mit echtem Versicherungsbezug."""

            message = _claude_call_with_retry(
                model="claude-sonnet-4-20250514",
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}],
                tools=[{
                    "type": "web_search_20250305",
                    "name": "web_search",
                    "max_uses": 5,
                    "user_location": {
                        "type": "approximate",
                        "city": config.BUSINESS_CITY or "Mannheim",
                        "region": "Baden-Wuerttemberg",
                        "country": "DE",
                        "timezone": "Europe/Berlin",
                    },
                }],
            )

            # Antwort extrahieren
            response_text = ""
            for block in message.content:
                if hasattr(block, "text"):
                    response_text += block.text

            # JSON parsen
            json_start = response_text.find("{")
            json_end = response_text.rfind("}") + 1
            if json_start >= 0 and json_end > json_start:
                data = json.loads(response_text[json_start:json_end])
                posts = data.get("posts", [])
                results = posts
                print(f"    {len(posts)} Reddit-Posts gefunden")
            else:
                print("    Kein JSON in Antwort gefunden")

        except Exception as e:
            print(f"  Reddit-Suche Fehler: {e}")

        return results

    def research_web_news(self) -> list:
        """Sucht aktuelle Versicherungs-News und FAQ via Claude Web-Search."""
        if not config.ANTHROPIC_API_KEY:
            print("  WARNUNG: Anthropic API Key fehlt, ueberspringe Web-News")
            return []

        print("  Web-News: Recherche via Claude Web-Search...")
        results = []

        try:
            client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)

            prompt = f"""Du bist ein Marktforschungs-Assistent fuer einen deutschen {config.BUSINESS_COMPANY_TITLE}
in {config.BUSINESS_LOCATION}.

Recherchiere im Web nach:

1. **Aktuelle Versicherungs-News der letzten 7 Tage** (max 5):
   - Gesetzesaenderungen, neue Regelungen
   - Unwetter, Naturkatastrophen mit Versicherungsrelevanz
   - Cyberangriffe, IT-Sicherheitsvorfaelle
   - Wirtschaftsnachrichten mit Versicherungsbezug
   - Neue Produkte oder Tarif-Aenderungen

2. **Haeufig gestellte Fragen** (max 5):
   - Was fragen Menschen aktuell zu Versicherungsthemen?
   - Welche Unsicherheiten gibt es bei Privat- und Gewerbekunden?

3. **Regionale Relevanz** (max 3):
   - Gibt es lokale Ereignisse in {config.BUSINESS_CITY}/{config.BUSINESS_REGION} mit Versicherungsbezug?
   - Regionale Wirtschaftsnews

WICHTIG zur Quellenqualitaet:
- Jede News-Meldung MUSS eine konkrete, verifizierbare Quelle haben (Name der Publikation + URL wenn moeglich)
- Zahlen und Statistiken nur nennen, wenn sie aus einer konkreten Studie, einem Verband oder einer offiziellen Stelle stammen
- Lieber weniger Ergebnisse mit guten Quellen als viele ohne Beleg
- Bei FAQs: answer_hint soll die fachlich korrekte Kurzantwort sein, mit Quellenhinweis wenn eine Zahl enthalten ist

Antworte NUR mit validem JSON:
{
  "news": [
    {"title": "...", "summary": "...", "relevance": "privat|gewerbe|beide", "source": "Name der Quelle", "source_url": "https://..."}
  ],
  "faq": [
    {"question": "...", "answer_hint": "...", "target": "privat|gewerbe", "source": "Quelle falls Zahlen enthalten"}
  ],
  "regional": [
    {"title": "...", "summary": "...", "relevance": "...", "source": "Lokale Quelle", "source_url": "https://..."}
  ]
}"""

            message = _claude_call_with_retry(
                model="claude-sonnet-4-20250514",
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}],
                tools=[{
                    "type": "web_search_20250305",
                    "name": "web_search",
                    "max_uses": 5,
                    "user_location": {
                        "type": "approximate",
                        "city": config.BUSINESS_CITY or "Mannheim",
                        "region": "Baden-Wuerttemberg",
                        "country": "DE",
                        "timezone": "Europe/Berlin",
                    },
                }],
            )

            # Antwort extrahieren
            response_text = ""
            for block in message.content:
                if hasattr(block, "text"):
                    response_text += block.text

            # JSON parsen
            json_start = response_text.find("{")
            json_end = response_text.rfind("}") + 1
            if json_start >= 0 and json_end > json_start:
                data = json.loads(response_text[json_start:json_end])
                results.append(data)
                news_count = len(data.get("news", []))
                faq_count = len(data.get("faq", []))
                regional_count = len(data.get("regional", []))
                print(f"    {news_count} News, {faq_count} FAQs, "
                      f"{regional_count} regionale Themen gefunden")
            else:
                print("    Kein JSON in Antwort gefunden")

        except Exception as e:
            print(f"  Web-News Fehler: {e}")

        return results

    def run_full_research(self, output_dir: str) -> dict:
        """Fuehrt alle drei Recherche-Quellen aus und speichert Ergebnisse.

        Args:
            output_dir: Verzeichnis fuer research_raw.json

        Returns:
            dict mit allen Recherche-Ergebnissen
        """
        print("\n=== Trend-Recherche starten ===\n")

        os.makedirs(output_dir, exist_ok=True)

        # Phase A: Drei Quellen abfragen
        self.results["google_trends"] = self.research_google_trends()
        self.results["reddit"] = self.research_reddit()
        self.results["web_news"] = self.research_web_news()
        self.results["researched_at"] = datetime.now().isoformat()

        # Ergebnisse speichern
        raw_file = os.path.join(output_dir, "research_raw.json")
        with open(raw_file, "w", encoding="utf-8") as f:
            json.dump(self.results, f, ensure_ascii=False, indent=2)

        # Zusammenfassung als Markdown
        summary = self._build_summary()
        summary_file = os.path.join(output_dir, "research_summary.md")
        with open(summary_file, "w", encoding="utf-8") as f:
            f.write(summary)

        gt_count = len(self.results["google_trends"])
        reddit_count = len(self.results["reddit"])
        news_count = len(self.results["web_news"])
        print(f"\n  Recherche abgeschlossen:")
        print(f"    Google Trends: {gt_count} Datenpunkte")
        print(f"    Reddit (Google): {reddit_count} Posts")
        print(f"    Web-News: {news_count} Ergebnis-Bloecke")
        print(f"    Gespeichert in: {output_dir}")

        return self.results

    def _build_summary(self) -> str:
        """Erstellt eine Markdown-Zusammenfassung der Recherche."""
        lines = [
            f"# Trend-Recherche vom {datetime.now().strftime('%d.%m.%Y')}",
            "",
        ]

        # Google Trends
        lines.append("## Google Trends")
        for item in self.results.get("google_trends", []):
            source = item.get("source", "")
            if source == "trending_searches":
                lines.append(f"\n### Trending (Versicherung)")
                for term in item.get("terms", []):
                    lines.append(f"- {term}")
            elif source.startswith("interest_over_time"):
                cat = source.split("_")[-1]
                lines.append(f"\n### Interest ({cat})")
                for kw in item.get("keywords", []):
                    lines.append(
                        f"- {kw['keyword']}: {kw['avg_interest']}")
            elif source == "related_queries":
                lines.append(
                    f"\n### Steigende Anfragen zu \"{item.get('keyword')}\"")
                for q in item.get("rising_queries", []):
                    lines.append(f"- {q}")
        lines.append("")

        # Reddit
        lines.append("## Reddit-Diskussionen")
        for post in self.results.get("reddit", []):
            title = post.get("title", "")
            url = post.get("url", "")
            sub = post.get("subreddit", "")
            lines.append(f"\n### [{title}]({url})")
            lines.append(f"r/{sub} | {post.get('relevance', '')}")
            if post.get("summary"):
                lines.append(f"\n> {post['summary']}")
            for point in post.get("discussion_points", []):
                lines.append(f"- {point}")
        lines.append("")

        # Web-News
        lines.append("## Aktuelle News & FAQs")
        for block in self.results.get("web_news", []):
            if isinstance(block, dict):
                for news in block.get("news", []):
                    lines.append(
                        f"\n- **{news.get('title', '')}** "
                        f"({news.get('relevance', '')}): "
                        f"{news.get('summary', '')}")
                lines.append("\n### Haeufige Fragen")
                for faq in block.get("faq", []):
                    lines.append(
                        f"- {faq.get('question', '')} "
                        f"[{faq.get('target', '')}]")
        lines.append("")

        return "\n".join(lines)
