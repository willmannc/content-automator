"""Fact-Check & Quellenrecherche via Claude Opus + Web Search.

Prüft Artikel auf inhaltliche Korrektheit, ergänzt Quellenlinks.
Wird nach der Texterstellung aufgerufen (Newsletter-Artikel, Trend-Artikel).

Prinzip: HTML rein → geprüftes HTML raus. Kein JSON-Wrapper.
"""

import logging
import os
import re
import time

import anthropic
from dotenv import load_dotenv

log = logging.getLogger(__name__)

# API Key aus verschiedenen Quellen laden
_api_key = os.getenv("ANTHROPIC_API_KEY", "")
if not _api_key:
    for rel_path in [
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "..", "social-media-automator", ".env"),
        "/Users/willi/git/social-media-automator/.env",
    ]:
        if os.path.exists(rel_path):
            load_dotenv(rel_path, override=False)
            _api_key = os.getenv("ANTHROPIC_API_KEY", "")
            if _api_key:
                break

VERIFY_PROMPT = """Du bist ein erfahrener Faktenprüfer und Lektor für Versicherungsthemen.

## Aufgabe
Prüfe den folgenden Fachartikel und gib ihn korrigiert zurück.

1. **Faktische Korrektheit**: Stimmen alle Zahlen, Prozentsätze, Gesetze, Fristen?
   Suche im Web nach Belegen für jede zentrale Behauptung.
2. **Inhaltliche Konsistenz**: Widersprechen sich Aussagen im Text?
3. **Sprachliche Qualität**: Grammatik, Rechtschreibung, natürlicher Lesefluss, korrekte Fachbegriffe.
4. **Quellenangaben**: Ergänze für belegte Fakten Inline-Links zu seriösen Quellen
   (Gesetze, GDV, Stiftung Warentest, Verbraucherzentralen, offizielle Statistiken).

## Artikel
{article_html}

## Regeln
- Korrigiere faktische Fehler sofort (mit korrekter Information aus der Web-Recherche)
- Entferne unbelegbare Zahlen/Statistiken komplett
- Füge Quellenlinks als HTML-Links ein: <a href="URL" target="_blank">Quelle</a>
  Setze den Link direkt an die Stelle im Text wo die Fakten stehen.
- Maximal 3-5 Quellenlinks pro Artikel (nur die wichtigsten Fakten belegen)
- Behalte Stil und Tonalität bei (Du-Anrede, positiv, lösungsorientiert)
- Behalte die HTML-Struktur exakt bei (h2, h3, p, ul, li, ol, strong, em)
- Ändere NICHT den grundsätzlichen Aufbau oder die Argumentation
- Wenn der Artikel fachlich korrekt ist, gib ihn unverändert zurück

## Quellenregeln — STRIKT einhalten
Nur UNABHÄNGIGE Quellen verwenden! Erlaubt sind z.B.:
  Gesetze (gesetze-im-internet.de, dejure.org), GDV, BaFin, Bundesbank,
  Stiftung Warentest, Verbraucherzentralen, Statista, Destatis,
  wissenschaftliche Publikationen, Haufe, IHK, Handelsblatt, FAZ, SZ,
  Bundesministerien, EU-Institutionen.

VERBOTEN als Quellen und Links:
- Webseiten von Versicherungsmaklern, Versicherungsberatern, Finanzberatern
  oder Versicherungsvermittlern (keine Konkurrenten!)
- Webseiten von Versicherungsunternehmen (Allianz, AXA, HUK, etc.)
  Ausnahme: PKV-Verband (pkv.de) und GDV (gdv.de) als Branchenverbände
- Boulevardmedien: Bild, B.Z., Express, Berliner Kurier, Springer-Boulevardpresse
  (Welt und FAZ sind OK, Bild/B.Z. NICHT)
- Affiliate-Seiten, Vergleichsportale (Check24, Verivox etc.)
Wenn Du keine seriöse unabhängige Quelle findest, setze KEINEN Link.

## Antwortformat — EXTREM WICHTIG
Deine Antwort enthält AUSSCHLIESSLICH den fertigen HTML-Artikel. NICHTS ANDERES.

VERBOTEN:
- Kein einleitender Satz wie "Basierend auf meiner Recherche..."
- Kein JSON-Objekt, kein ```-Codeblock
- Kein Kommentar, keine Erklärung, keine Zusammenfassung
- Keine \\n Escape-Sequenzen zwischen Absätzen
- Kein "changes"-Array, kein "quellen"-Array

RICHTIG: Deine gesamte Antwort ist der HTML-Artikel, beginnend mit <h2> und endend mit </p>.
Der Artikel muss sofort in WordPress eingefügt werden können — publish-ready.
"""


def verify_article(article_html: str, api_key: str = None) -> tuple[str, dict]:
    """Prüft einen Artikel auf Fakten und ergänzt Quellen.

    Args:
        article_html: Der zu prüfende Artikel als HTML
        api_key: Anthropic API Key (optional, sonst aus Env)

    Returns:
        tuple: (verifizierter_html, report_dict)
    """
    key = api_key or _api_key or os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        log.warning("Kein ANTHROPIC_API_KEY — Fact-Check übersprungen")
        return article_html, {"changes": [], "skipped": True}

    log.info("  Fact-Check & Quellenrecherche (Claude Sonnet + Web Search)...")

    client = anthropic.Anthropic(api_key=key)
    prompt = VERIFY_PROMPT.format(article_html=article_html)

    # Retry mit exponentiellem Backoff
    max_retries = 5
    base_wait = 60

    response = None
    for attempt in range(max_retries):
        try:
            with client.messages.stream(
                model="claude-sonnet-4-20250514",
                max_tokens=16384,
                tools=[{"type": "web_search_20250305", "name": "web_search"}],
                messages=[{"role": "user", "content": prompt}],
            ) as stream:
                response = stream.get_final_message()
            break
        except Exception as e:
            error_str = str(e)
            if "429" in error_str or "rate_limit" in error_str or "overloaded" in error_str:
                wait = base_wait * (2 ** attempt)
                log.warning(f"    Rate Limit — Retry in {wait}s "
                            f"(Versuch {attempt + 1}/{max_retries})")
                time.sleep(wait)
                if attempt == max_retries - 1:
                    raise RuntimeError(
                        f"Fact-Check nach {max_retries} Versuchen fehlgeschlagen: {e}"
                    )
            else:
                raise

    if not response:
        log.error("    Keine Antwort von Opus erhalten")
        return article_html, {"changes": [], "error": "no_response"}

    # ALLE Text-Blöcke sammeln (Opus gibt zwischen Web-Searches mehrere zurück)
    text_parts = []
    for block in response.content:
        if hasattr(block, "text") and block.text.strip():
            text_parts.append(block.text.strip())

    if not text_parts:
        log.error("    Opus hat keinen Text zurückgegeben (nur Web-Search-Blöcke?)")
        return article_html, {"changes": [], "error": "no_text"}

    # Den längsten Text-Block nehmen (das ist der Artikel)
    result_text = max(text_parts, key=len)

    # Aufräumen: Alles vor dem ersten HTML-Tag und nach dem letzten entfernen
    # Sonnet packt manchmal Kommentare, JSON, oder Erklärungen drumherum
    first_tag = re.search(r'<(h[1-6]|p|div|ul|ol)\b', result_text)
    last_tag = None
    for m in re.finditer(r'</(h[1-6]|p|div|ul|ol)>', result_text):
        last_tag = m

    if first_tag and last_tag:
        result_text = result_text[first_tag.start():last_tag.end()]
    elif first_tag:
        result_text = result_text[first_tag.start():]

    # Markdown-Wrapper entfernen falls vorhanden
    if result_text.startswith("```"):
        lines = result_text.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        result_text = "\n".join(lines)

    # Escape-Sequenzen und Artefakte bereinigen
    result_text = result_text.replace("\\n", "\n")  # JSON-Escapes
    result_text = re.sub(r'(</[^>]+>)\s*n\s*(<)', r'\1\n\2', result_text)  # Literale "n" zwischen Tags
    result_text = re.sub(r'(</[^>]+>)\s*nn\s*(<)', r'\1\n\2', result_text)  # "nn" zwischen Tags
    result_text = re.sub(r'\nnn?\n', '\n', result_text)  # Alleinstehende n/nn auf eigener Zeile

    # Prüfe ob das Ergebnis HTML ist
    if not ("<h2>" in result_text or "<h3>" in result_text or "<p>" in result_text):
        log.warning(f"    Antwort enthält kein HTML ({len(result_text)} Zeichen), verwende Original")
        return article_html, {"changes": [], "error": "no_html"}

    # Diff: Was hat sich geändert?
    report = {"changes": []}

    # Neue Quellenlinks zählen
    old_links = set(re.findall(r'href="([^"]*)"', article_html))
    new_links = set(re.findall(r'href="([^"]*)"', result_text))
    added_links = new_links - old_links
    if added_links:
        report["changes"].append({
            "type": "quellen",
            "beschreibung": f"{len(added_links)} Quellenlink(s) ergänzt",
            "urls": list(added_links),
        })

    # Textänderungen erkennen (vereinfacht)
    if result_text.strip() != article_html.strip():
        if not added_links:
            report["changes"].append({
                "type": "korrektur",
                "beschreibung": "Inhaltliche/sprachliche Korrekturen vorgenommen",
            })
        log.info(f"    -> Artikel korrigiert: {len(report['changes'])} Änderung(en), "
                 f"{len(added_links)} neue Quelle(n)")
    else:
        log.info(f"    -> Artikel ist faktisch korrekt, keine Änderungen")

    return result_text, report
