"""
KI-Content-Generator - erstellt Hashtags, Beschreibungen und Titel
mit der Claude API von Anthropic und optional Google Gemini.
"""

import json
import concurrent.futures
import anthropic
from config import (
    ANTHROPIC_API_KEY, GOOGLE_AI_API_KEY, GOOGLE_CLOUD_PROJECT,
    GOOGLE_CLOUD_LOCATION, DEFAULT_LANGUAGE,
)


client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY) if ANTHROPIC_API_KEY else None

# Gemini-Client (optional, für Dual-Generation)
_gemini_client = None


def _get_gemini_client():
    """Lazy-Initialisierung des Gemini-Clients (Vertex AI bevorzugt)."""
    global _gemini_client
    if _gemini_client is not None:
        return _gemini_client
    try:
        from google import genai
        if GOOGLE_CLOUD_PROJECT:
            _gemini_client = genai.Client(
                vertexai=True,
                project=GOOGLE_CLOUD_PROJECT,
                location=GOOGLE_CLOUD_LOCATION,
            )
        elif GOOGLE_AI_API_KEY:
            _gemini_client = genai.Client(api_key=GOOGLE_AI_API_KEY)
    except ImportError:
        pass
    return _gemini_client


def _call_gemini_text(prompt: str, model: str = "gemini-2.5-flash",
                      max_tokens: int = 2048) -> str:
    """Sendet einen Text-Prompt an Gemini und gibt die Antwort zurück.

    Returns:
        Antwort-Text oder None falls Gemini nicht verfügbar.
    """
    gemini = _get_gemini_client()
    if gemini is None:
        return None

    from google.genai import types
    response = gemini.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            max_output_tokens=max_tokens,
            temperature=0.7,
        ),
    )
    return response.text.strip()


def _parse_json_response(response_text: str) -> dict:
    """Extrahiert JSON aus einer KI-Antwort (Claude oder Gemini)."""
    json_start = response_text.find("{")
    json_end = response_text.rfind("}") + 1
    if json_start >= 0 and json_end > json_start:
        response_text = response_text[json_start:json_end]
    return json.loads(response_text)


def generate_manychat_keyword(topic: str) -> str:
    """Generiert ein kurzes ManyChat-Keyword für eine Kampagne.

    Das Keyword wird in Instagram-Captions verwendet, damit Nutzer
    es kommentieren können und ManyChat automatisch antwortet.

    Returns:
        Kurzes Schlagwort in Großbuchstaben (z.B. "ABSICHERN", "RENTE")
    """
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=50,
        messages=[{
            "role": "user",
            "content": f"""Generiere ein einzelnes, kurzes Schlagwort (1 Wort, GROSSBUCHSTABEN) \
für eine Instagram-Kampagne über: {topic}

Das Wort wird als ManyChat-Keyword verwendet - Nutzer kommentieren es unter den Post.
Es muss kurz, einprägsam und themenrelevant sein.
Antworte NUR mit dem einen Wort in Großbuchstaben, nichts anderes.""",
        }],
    )
    keyword = response.content[0].text.strip().upper()
    # Nur Buchstaben und Ziffern behalten
    keyword = "".join(c for c in keyword if c.isalnum())
    return keyword


def generate_metadata(video_description: str, platform: str) -> dict:
    """
    Generiert Titel, Beschreibung und Hashtags für ein Video.

    Args:
        video_description: Kurze Beschreibung, worum es im Video geht.
        platform: Zielplattform (youtube, instagram, tiktok).

    Returns:
        Dictionary mit 'title', 'description', 'hashtags'.
    """

    platform_hints = {
        "youtube": "Erstelle einen SEO-optimierten Titel (max 100 Zeichen), "
                   "eine ausführliche Beschreibung (ca. 200 Wörter) mit Keywords, "
                   "und 10-15 relevante Hashtags.",
        "instagram": "Erstelle eine ansprechende Caption (max 2200 Zeichen), "
                     "und 20-30 Hashtags (Mix aus großen und Nischen-Hashtags).",
        "tiktok": "Erstelle eine kurze, catchy Beschreibung (max 150 Zeichen) "
                  "und 5-8 trending Hashtags.",
    }

    prompt = f"""Du bist ein Social-Media-Experte. Erstelle Metadaten für ein Video.

Plattform: {platform}
Sprache: {DEFAULT_LANGUAGE}
Video-Inhalt: {video_description}

Anforderungen: {platform_hints.get(platform, platform_hints["instagram"])}

Antworte NUR im folgenden Format (kein anderer Text):
TITLE: [Titel hier]
DESCRIPTION: [Beschreibung hier]
HASHTAGS: [#hashtag1 #hashtag2 #hashtag3 ...]
"""

    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )

    return _parse_response(message.content[0].text)


def _parse_response(response_text: str) -> dict:
    """Parst die Claude-Antwort in ein strukturiertes Dictionary."""

    result = {"title": "", "description": "", "hashtags": ""}

    for line in response_text.split("\n"):
        line = line.strip()
        if line.startswith("TITLE:"):
            result["title"] = line.replace("TITLE:", "").strip()
        elif line.startswith("DESCRIPTION:"):
            result["description"] = line.replace("DESCRIPTION:", "").strip()
        elif line.startswith("HASHTAGS:"):
            result["hashtags"] = line.replace("HASHTAGS:", "").strip()

    return result


def _build_carousel_prompt(topic: str, brand_config) -> str:
    """Baut den Claude-Prompt basierend auf der Brand-Konfiguration."""
    content_cfg = brand_config.content
    colors = brand_config.colors
    mascot = brand_config.mascot
    carousel = brand_config.carousel
    bg = brand_config.slide_backgrounds

    # Maskottchen-Anweisung
    if mascot.get("enabled"):
        emotions = mascot.get("emotions", {})
        emotions_desc = ", ".join(f"{k}={v}" for k, v in emotions.items())
        mascot_instruction = (
            f'- Verwende für "comic" eine Zahl 1-{len(emotions)}: {emotions_desc}\n'
            f"- Wähle passende Comic-Emotionen für jeden Slide"
        )
        comic_field = '"comic": 3,'
    else:
        mascot_instruction = '- Diese Brand verwendet KEINE Comic-Figur. Lasse "comic" weg.'
        comic_field = ""

    # Hintergrund-Regeln
    bg_rules = "\n".join(f"- {name}: {color}" for name, color in bg.items())

    tone_guidelines = content_cfg.get('tone_guidelines', '')
    tone_guidelines_section = f"\n\nTonalitaets-Richtlinien:\n{tone_guidelines}" if tone_guidelines else ""

    result = f"""Du bist ein Social-Media-Experte für {content_cfg['brand_context']}.
Erstelle einen {content_cfg.get('platform_hint', 'Instagram')} Carousel-Post ({carousel.get('slide_count', 5)} Slides) zum Thema:

"{topic}"

Sprache: {content_cfg.get('language', 'de')}, {content_cfg.get('address_form', 'Du')}-Ansprache, {content_cfg.get('tone', 'locker aber professionell')}.{tone_guidelines_section}

Antworte NUR mit validem JSON in genau diesem Format (kein anderer Text):

{{
  "cover": {{
    "headline_lines": [
      {{"text": "KEYWORD", "style": "stencil"}},
      {{"text": "Untertitel", "style": "sub"}}
    ],
    "hook": "Kurzer Hook-Satz (max 8 Wörter)",
    "subhook": "Erklärung warum man weiterswipen soll (max 15 Wörter)",
    {comic_field}
    "hashtag": "#EinHashtag"
  }},
  "content_slide_1": {{
    "type": "content_bullets",
    "intro": "Einleitungssatz für die Bullet-Points (max 12 Wörter)",
    "bullets": [
      {{"title": "Bullet-Titel 1 (max 5 Wörter)", "desc": "Beschreibung (max 12 Wörter)"}},
      {{"title": "Bullet-Titel 2", "desc": "Beschreibung"}},
      {{"title": "Bullet-Titel 3", "desc": "Beschreibung"}}
    ]
  }},
  "content_slide_2": {{
    "type": "content_stats",
    "headline": "Kontext-Satz (max 4 Wörter)",
    "stats": [
      {{"number": "85%", "label": "Label-Text"}},
      {{"number": "2.500", "label": "Label-Text", "label_color": "{colors.get('accent', '#f0901e')}"}}
    ],
    "body": "Erklärung der Statistik (max 25 Wörter)",
    "highlight": "Highlight-Fakt in einer Zeile"
  }},
  "content_slide_3": {{
    "type": "content_checklist",
    "headline_text": "Überschrift mit KEYWORD",
    "headline_keyword": "KEYWORD",
    "subtitle": "Untertitel/Erklärung (max 20 Wörter)",
    "items": [
      "Checkpunkt 1 (max 10 Wörter)",
      "Checkpunkt 2",
      "Checkpunkt 3"
    ]
  }},
  "cta": {{
    "headline_text": "Abschluss-Headline",
    "headline_keyword": "KEYWORD",
    "body": "KURZER SLOGAN IN CAPS",
    "bullets": [
      "Motivierender Satz 1",
      "Motivierender Satz 2"
    ],
    "cta_text": "Jetzt Termin\\nvereinbaren!"
  }},
  "caption": "Instagram Caption (100-150 Wörter, mit Mehrwert und Emotionalität)",
  "hashtags": "#hashtag1 #hashtag2 #hashtag3 (20-30 Hashtags)"
}}

Wichtige Regeln:
{mascot_instruction}
- Cover hat Hintergrund {bg.get('cover', colors.get('primary', '#1a5fa6'))}
- Content-Slides wechseln zwischen hell und dunkel
- Hintergründe pro Slide:
{bg_rules}
- Das KEYWORD im Stencil-Font ist immer der zentrale Begriff des Themas
- Nur belegbare Fakten und Zahlen aus dem Recherche-Kontext verwenden
- Lieber weniger Zahlen als unsichere – Qualitaet vor Quantitaet
- Immer positiv und loesungsorientiert formulieren (Glas-halb-voll-Prinzip)
- Den Nutzen, die Chancen und konkreten Mehrwert betonen – auch bei schwierigen Themen
- INHALTLICHE KONSISTENZ: Jeder Slide behandelt genau EINEN Aspekt des Themas. Vermische NICHT verschiedene Unterthemen auf einem Slide (z.B. nicht Beihilfe und Ruhegehalt auf einem Bild). Ein Slide = ein klarer Gedanke.
- Die Slides muessen einen logischen roten Faden haben: Aufmerksamkeit → Problem → Loesung → Details → CTA"""

    # Gelernte Regeln einbinden
    learned = _load_learned_rules(brand_config)
    if learned:
        result += f"\n\nWichtig - Gelernte Design-Regeln (unbedingt beachten):\n{learned}"

    return result


def generate_carousel_content(topic: str, brand_config=None,
                               research_context: str = None) -> dict:
    """
    Generiert strukturierten Content für einen Carousel-Post.

    Claude erstellt alle Slide-Inhalte basierend auf dem Thema und der Brand.
    Ergebnis wird direkt an image_generator.render_carousel() übergeben.

    Args:
        topic: Das Thema für den Carousel-Post.
        brand_config: Optionale BrandConfig (Fallback: default).
        research_context: Optionaler Recherche-Kontext aus der Kampagne.

    Returns:
        Dictionary mit 'slides' (Liste für render_carousel) und 'caption'/'hashtags'.
    """
    if brand_config is None:
        from brand_config import load_brand
        brand_config = load_brand()

    content_cfg = brand_config.content
    prompt = _build_carousel_prompt(topic, brand_config)

    if research_context:
        excerpt = research_context[:3000]
        prompt += f"""

## RECHERCHE-BASIS (autoritativ)
Die folgenden Recherche-Ergebnisse sind die VERBINDLICHE Faktengrundlage fuer diesen Post.
- Verwende ausschliesslich diese Fakten und Zahlen – keine selbst ausgedachten
- Jede Zahl im Post muss aus dieser Recherche stammen und einer Quelle zuordenbar sein
- Deine Aufgabe ist, diese Fakten positiv und ansprechend zu kommunizieren

{excerpt}"""

    message = client.messages.create(
        model=content_cfg.get("model", "claude-sonnet-4-20250514"),
        max_tokens=content_cfg.get("max_tokens", 2048),
        messages=[{"role": "user", "content": prompt}],
    )

    response_text = message.content[0].text.strip()
    data = _parse_json_response(response_text)
    return _build_carousel_slides(data, brand_config)


def _build_carousel_slides(data: dict, brand_config=None) -> dict:
    """Wandelt die Claude-Antwort in das render_carousel-Format um."""
    if brand_config is None:
        from brand_config import load_brand
        brand_config = load_brand()

    bg = brand_config.slide_backgrounds
    colors = brand_config.colors
    mascot_enabled = brand_config.mascot.get("enabled", False)

    # Farbsequenz ermitteln (falls verfügbar)
    slide_themes = []
    if brand_config.color_sequences:
        selected_seq_id = brand_config.get_selected_sequence_id()
        sequence = brand_config.get_sequence(selected_seq_id)
        slide_themes = sequence.get("slides", [])

    def _theme_or_bg(slide_index: int, fallback_bg: str, fallback_text: str) -> dict:
        """Gibt theme-Key zurück (bevorzugt) oder bg_color/text_color (Fallback)."""
        if slide_index < len(slide_themes):
            return {"theme": slide_themes[slide_index]}
        return {"bg_color": fallback_bg, "text_color": fallback_text}

    slides = []

    # Slide 1: Cover
    cover = data["cover"]
    cover_colors = _theme_or_bg(
        0,
        bg.get("cover", colors.get("primary", "#1a5fa6")),
        colors.get("text_light", "#ffffff"),
    )
    slides.append({
        "template": "cover",
        "content": {
            **cover_colors,
            "headline_lines": cover["headline_lines"],
            "hook": cover.get("hook", ""),
            "subhook": cover.get("subhook", ""),
            "comic": cover.get("comic", 3) if mascot_enabled else None,
            "hashtag": cover.get("hashtag", ""),
        },
    })

    # Slide 2: Content Bullets
    cs1 = data["content_slide_1"]
    header_lines = []
    for line in cover["headline_lines"]:
        header_lines.append({
            "text": line["text"],
            "size": 72 if line.get("style") == "stencil" else 48,
        })

    bullets_colors = _theme_or_bg(
        1,
        bg.get("content_1", colors.get("secondary", "#d4eaf7")),
        colors.get("text_dark", "#1a3d6e"),
    )
    slides.append({
        "template": "content_bullets",
        "content": {
            **bullets_colors,
            "header": {"lines": header_lines},
            "intro": cs1.get("intro", ""),
            "bullets": cs1["bullets"],
        },
    })

    # Slide 3: Stats
    cs2 = data["content_slide_2"]
    stats_colors = _theme_or_bg(
        2,
        bg.get("content_2", colors.get("primary", "#1a5fa6")),
        colors.get("text_light", "#ffffff"),
    )
    slides.append({
        "template": "content_stats",
        "content": {
            **stats_colors,
            "headline": cs2.get("headline", ""),
            "stats": cs2["stats"],
            "body": cs2.get("body", ""),
            "highlight": cs2.get("highlight", ""),
            "comic": 5 if mascot_enabled else None,
        },
    })

    # Slide 4: Checklist
    cs3 = data["content_slide_3"]
    keyword = cs3.get("headline_keyword", "")
    full_text = cs3.get("headline_text", "")
    headline_parts = []
    if keyword and keyword in full_text:
        before = full_text.split(keyword)[0].strip()
        after = full_text.split(keyword)[-1].strip()
        if before:
            headline_parts.append({"text": before + " ", "style": "normal"})
        headline_parts.append({"text": keyword, "style": "stencil"})
        if after:
            headline_parts.append({"text": " " + after, "style": "normal"})
    else:
        headline_parts.append({"text": full_text, "style": "normal"})

    checklist_colors = _theme_or_bg(
        3,
        bg.get("content_3", colors.get("secondary", "#d4eaf7")),
        colors.get("text_dark", "#1a3d6e"),
    )
    slides.append({
        "template": "content_checklist",
        "content": {
            **checklist_colors,
            "headline": headline_parts,
            "subtitle": cs3.get("subtitle", ""),
            "items": cs3["items"],
            "comic": 4 if mascot_enabled else None,
        },
    })

    # Slide 5: CTA
    cta = data["cta"]
    cta_keyword = cta.get("headline_keyword", "")
    cta_text = cta.get("headline_text", "")
    cta_parts = []
    if cta_keyword and cta_keyword in cta_text:
        before = cta_text.split(cta_keyword)[0].strip()
        after = cta_text.split(cta_keyword)[-1].strip()
        if before:
            cta_parts.append({"text": before, "style": "normal"})
        cta_parts.append({"text": cta_keyword, "style": "stencil"})
        if after:
            cta_parts.append({"text": after, "style": "normal"})
    else:
        cta_parts.append({"text": cta_text, "style": "normal"})

    cta_colors = _theme_or_bg(
        4,
        bg.get("cta", colors.get("secondary", "#d4eaf7")),
        colors.get("text_dark", "#1a3d6e"),
    )
    slides.append({
        "template": "cta",
        "content": {
            **cta_colors,
            "headline": cta_parts,
            "body": cta.get("body", ""),
            "bullets": cta.get("bullets", []),
            "cta_text": cta.get("cta_text", "Jetzt Termin\nvereinbaren!"),
            "comic": 1 if mascot_enabled else None,
        },
    })

    return {
        "slides": slides,
        "caption": data.get("caption", ""),
        "hashtags": data.get("hashtags", ""),
    }


# ──────────────────────────────────────────────────────────
#  Einzelslide-Regenerierung mit Feedback
# ──────────────────────────────────────────────────────────

# JSON-Formatvorlagen pro Slide-Typ (für den Regenerierungs-Prompt)
_SLIDE_FORMATS = {
    "cover": '''{
  "headline_lines": [
    {"text": "KEYWORD", "style": "stencil"},
    {"text": "Untertitel", "style": "sub"}
  ],
  "hook": "Kurzer Hook-Satz (max 8 Wörter)",
  "subhook": "Erklärung (max 15 Wörter)",
  "comic": 3,
  "hashtag": "#EinHashtag"
}''',
    "content_bullets": '''{
  "intro": "Einleitungssatz (max 12 Wörter)",
  "bullets": [
    {"title": "Bullet-Titel (max 5 Wörter)", "desc": "Beschreibung (max 12 Wörter)"},
    {"title": "Bullet-Titel 2", "desc": "Beschreibung"},
    {"title": "Bullet-Titel 3", "desc": "Beschreibung"}
  ]
}''',
    "content_stats": '''{
  "headline": "Kontext-Satz (max 4 Wörter)",
  "stats": [
    {"number": "85%", "label": "Label-Text"},
    {"number": "2.500", "label": "Label-Text"}
  ],
  "body": "Erklärung der Statistik (max 25 Wörter)",
  "highlight": "Highlight-Fakt in einer Zeile"
}''',
    "content_checklist": '''{
  "headline_text": "Überschrift mit KEYWORD",
  "headline_keyword": "KEYWORD",
  "subtitle": "Untertitel (max 20 Wörter)",
  "items": [
    "Checkpunkt 1 (max 10 Wörter)",
    "Checkpunkt 2",
    "Checkpunkt 3"
  ]
}''',
    "cta": '''{
  "headline_text": "Abschluss-Headline",
  "headline_keyword": "KEYWORD",
  "body": "KURZER SLOGAN IN CAPS",
  "bullets": ["Motivierender Satz 1", "Motivierender Satz 2"],
  "cta_text": "Jetzt Termin\\nvereinbaren!"
}''',
}


def regenerate_slide_content(
    topic: str,
    slide_index: int,
    current_slide: dict,
    feedback: str,
    brand_config=None,
    research_context: str = None,
) -> dict:
    """
    Generiert einen einzelnen Carousel-Slide mit Feedback neu.

    Args:
        topic: Thema des Carousel-Posts.
        slide_index: Index des Slides (0-basiert).
        current_slide: Aktueller Slide-Content (aus slides_content.json).
        feedback: Nutzer-Feedback was anders sein soll.
        brand_config: BrandConfig.
        research_context: Optionaler Recherche-Kontext.

    Returns:
        Neuer Slide im render-fertigen Format (dict mit 'template' und 'content').
    """
    if brand_config is None:
        from brand_config import load_brand
        brand_config = load_brand()

    content_cfg = brand_config.content
    template_name = current_slide["template"]
    current_content = current_slide["content"]

    # JSON-Format für diesen Slide-Typ
    format_template = _SLIDE_FORMATS.get(template_name, "{}")

    # Gelernte Regeln laden
    learned_rules = _load_learned_rules(brand_config)

    slide_names = {
        "cover": "Cover (Slide 1)",
        "content_bullets": "Content Bullets (Slide 2)",
        "content_stats": "Statistiken (Slide 3)",
        "content_checklist": "Checkliste (Slide 4)",
        "cta": "Call-to-Action (Slide 5)",
    }
    slide_label = slide_names.get(template_name, f"Slide {slide_index + 1}")

    # Aktuellen Inhalt als lesbaren Text zusammenfassen
    content_summary = _summarize_slide_content(template_name, current_content)

    prompt = f"""Du bist ein Social-Media-Experte. Generiere den {slide_label} eines Carousel-Posts zum Thema:

"{topic}"

Aktueller Inhalt dieses Slides:
{content_summary}

Nutzer-Feedback - was soll anders sein:
"{feedback}"

Generiere NUR diesen einen Slide neu. Behalte den Slide-Typ ({template_name}) bei.
Antworte NUR mit validem JSON in genau diesem Format:

{format_template}

Sprache: {content_cfg.get('language', 'de')}, {content_cfg.get('address_form', 'Du')}-Ansprache, {content_cfg.get('tone', 'locker aber professionell')}."""

    if learned_rules:
        prompt += f"\n\nWichtig - Gelernte Design-Regeln (unbedingt beachten):\n{learned_rules}"

    if research_context:
        excerpt = research_context[:1500]
        prompt += f"\n\nRecherche-Kontext:\n{excerpt}"

    message = client.messages.create(
        model=content_cfg.get("model", "claude-sonnet-4-20250514"),
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )

    response_text = message.content[0].text.strip()

    # JSON extrahieren
    json_start = response_text.find("{")
    json_end = response_text.rfind("}") + 1
    if json_start >= 0 and json_end > json_start:
        response_text = response_text[json_start:json_end]

    data = json.loads(response_text)

    # In render-fertiges Format umwandeln (wie _build_carousel_slides, aber für einen Slide)
    return _build_single_slide(template_name, data, brand_config, current_slide)


def generate_style_overrides(
    feedback: str,
    template_name: str,
    current_slide: dict,
    brand_config=None,
) -> str:
    """
    Generiert CSS-Overrides aus Design-Feedback (ohne Text-Änderungen).

    Wandelt Nutzer-Feedback wie "Text nach oben schieben" oder
    "Schrift größer machen" in CSS-Regeln um.

    Args:
        feedback: Design-Feedback des Nutzers.
        template_name: Name des Templates (cover, content_bullets, etc.).
        current_slide: Aktueller Slide-Content.
        brand_config: BrandConfig.

    Returns:
        CSS-String mit Overrides oder leerer String.
    """
    if brand_config is None:
        from brand_config import load_brand
        brand_config = load_brand()

    # CSS-Klassen pro Template-Typ
    css_classes = {
        "cover": {
            ".slide": "Haupt-Container (flex column)",
            ".content": "Content-Bereich (flex column, centered)",
            ".headline-main": "Große Stencil-Headline (BlackOpsOne, uppercase)",
            ".headline-sub": "Kleinere Headline (Montserrat bold)",
            ".hook-text": "Hook-Text (Montserrat bold, 56px)",
            ".subhook": "Subhook-Text (flex, gap: 16px)",
            ".hashtag": "Hashtag (absolute, unten links)",
            ".comic-character": "Comic-Figur (absolute, unten rechts)",
            ".bg-question-mark": "Fragezeichen-Hintergrund (absolute)",
        },
        "content_bullets": {
            ".slide": "Haupt-Container",
            ".content-area": "Content-Bereich (flex: 1, centered)",
            ".header-box": "Blauer Header-Kasten (border-radius: 24px)",
            ".intro-text": "Intro-Text (44px)",
            ".bullet-list": "Bullet-Container (flex column, gap: 50px)",
            ".bullet-item": "Einzelner Bullet (flex, gap: 20px)",
            ".bullet-title": "Bullet-Titel (bold, orange, 48px)",
            ".bullet-desc": "Bullet-Beschreibung (400, 40px)",
            ".comic-character": "Comic-Figur (absolute, unten rechts)",
        },
        "content_stats": {
            ".slide": "Haupt-Container",
            ".stat-headline": "Headline (bold, 56px)",
            ".stat-row": "Statistik-Zeile (margin-bottom: 20px)",
            ".stat-number": "Große Zahl (BlackOpsOne, orange, 180px)",
            ".stat-label": "Label unter Zahl (bold, 64px)",
            ".body-text": "Fließtext (400, 44px, max-width: 580px)",
            ".highlight-box": "Orange Highlight-Box (rounded corners)",
            ".comic-character": "Comic-Figur (absolute, unten rechts)",
        },
        "content_checklist": {
            ".slide": "Haupt-Container",
            ".content-area": "Content-Bereich (flex: 1, centered)",
            ".headline": "Headline-Container",
            ".headline .stencil": "Stencil-Keyword (BlackOpsOne, orange, 86px)",
            ".subtitle": "Untertitel (italic, 42px)",
            ".checklist": "Checkliste (flex column, gap: 40px)",
            ".check-item": "Check-Eintrag (flex, gap: 20px)",
            ".check-text": "Check-Text (400, 42px)",
            ".comic-character": "Comic-Figur (absolute, unten rechts)",
        },
        "cta": {
            ".slide": "Haupt-Container",
            ".content-area": "Content-Bereich (flex: 1, centered, max-width: 620px)",
            ".headline": "Headline-Container",
            ".headline .stencil": "Stencil-Keyword (BlackOpsOne, orange, 112px)",
            ".body-text": "Body-Text (bold, 52px)",
            ".bullet-mini": "Mini-Bullet (flex, gap: 14px)",
            ".bullet-mini-text": "Mini-Bullet-Text (italic, 38px)",
            ".speech-bubble": "CTA-Sprechblase (orange, rounded)",
            ".comic-character": "Comic-Figur (absolute, unten rechts)",
        },
    }

    classes_info = css_classes.get(template_name, {})
    classes_desc = "\n".join(
        f"  {cls}: {desc}" for cls, desc in classes_info.items()
    )

    # Aktuellen Inhalt zusammenfassen für Kontext
    content_summary = _summarize_slide_content(
        template_name, current_slide.get("content", {})
    )

    # Gelernte Regeln laden
    learned_rules = _load_learned_rules(brand_config)

    # Aktuelle Schriftgrößen pro Template (als Referenz für Claude)
    font_sizes = {
        "cover": "headline-main: 140px, headline-sub: 72px, hook-text: 56px, subhook: 48px",
        "content_bullets": "intro-text: 44px, bullet-title: 48px, bullet-desc: 40px",
        "content_stats": "stat-headline: 56px, stat-number: 180px, stat-label: 64px, body-text: 44px, highlight-box: 40px",
        "content_checklist": "headline .stencil: 86px, subtitle: 42px, check-text: 42px",
        "cta": "headline .stencil: 112px, body-text: 52px, bullet-mini-text: 38px, speech-bubble: 46px",
    }
    current_fonts = font_sizes.get(template_name, "")

    prompt = f"""Du bist ein CSS-Experte für Social-Media-Slides (1080x1350px).

Template-Typ: {template_name}
Aktueller Slide-Inhalt:
{content_summary}

Verfügbare CSS-Klassen in diesem Template:
{classes_desc}

Aktuelle Schriftgrößen: {current_fonts}

Design-Feedback des Nutzers:
"{feedback}"

Generiere CSS-Overrides die das Feedback umsetzen. WICHTIG:
- NUR CSS-Regeln, KEIN HTML, KEIN JavaScript
- Nutze !important um bestehende Styles zu überschreiben
- Slide ist 1080x1350px, gerendert via Chromium
- Verwende die oben gelisteten CSS-Klassen

SKALIERUNG - Kleine Schritte machen!
- "etwas größer/kleiner" = ±4-6px Änderung
- "größer/kleiner" (ohne Zusatz) = ±6-10px
- "deutlich/viel größer/kleiner" = ±10-16px
- NIEMALS Schriftgröße verdoppeln oder halbieren!
- Immer von der aktuellen Größe ausgehend ändern

COMIC-FIGUR: Rechts unten steht eine Comic-Figur (ca. 300px breit).
- Text darf NICHT in den rechten Bereich ragen
- max-width für Textelemente nicht über 680px setzen

Beispiele:
- "etwas größer" → .bullet-title {{ font-size: 52px !important; }} .bullet-desc {{ font-size: 44px !important; }}
- "deutlich größer" → .bullet-title {{ font-size: 60px !important; }} .bullet-desc {{ font-size: 50px !important; }}
- "etwas kleiner" → .bullet-title {{ font-size: 44px !important; }} .bullet-desc {{ font-size: 36px !important; }}
- "Text nach oben" → .content-area {{ justify-content: flex-start !important; padding-top: 40px !important; }}
- "Weniger Abstand" → .bullet-list {{ gap: 30px !important; }}

Antworte NUR mit den CSS-Regeln (ohne <style> Tags). Wenn das Feedback keine CSS-Änderung erfordert, antworte mit "NONE"."""

    if learned_rules:
        prompt += f"\n\nGelernte Design-Regeln:\n{learned_rules}"

    message = client.messages.create(
        model=brand_config.content.get("model", "claude-sonnet-4-20250514"),
        max_tokens=512,
        messages=[{"role": "user", "content": prompt}],
    )

    css = message.content[0].text.strip()

    if css.upper() == "NONE" or not css:
        return ""

    # Style-Tags entfernen falls Claude sie doch mitliefert
    css = css.replace("<style>", "").replace("</style>", "")
    # Markdown Code-Blöcke entfernen
    if css.startswith("```"):
        lines = css.split("\n")
        lines = [l for l in lines if not l.startswith("```")]
        css = "\n".join(lines)

    return css.strip()


def _summarize_slide_content(template_name: str, content: dict) -> str:
    """Fasst den Slide-Inhalt als lesbaren Text zusammen."""
    lines = []

    if template_name == "cover":
        for line in content.get("headline_lines", []):
            lines.append(f"  Headline: {line.get('text', '')}")
        if content.get("hook"):
            lines.append(f"  Hook: {content['hook']}")
        if content.get("subhook"):
            lines.append(f"  Subhook: {content['subhook']}")

    elif template_name == "content_bullets":
        if content.get("intro"):
            lines.append(f"  Intro: {content['intro']}")
        for b in content.get("bullets", []):
            lines.append(f"  - {b.get('title', '')}: {b.get('desc', '')}")

    elif template_name == "content_stats":
        if content.get("headline"):
            lines.append(f"  Headline: {content['headline']}")
        for s in content.get("stats", []):
            lines.append(f"  {s.get('number', '')}: {s.get('label', '')}")
        if content.get("body"):
            lines.append(f"  Body: {content['body']}")
        if content.get("highlight"):
            lines.append(f"  Highlight: {content['highlight']}")

    elif template_name == "content_checklist":
        headline_parts = content.get("headline", [])
        if isinstance(headline_parts, list):
            h_text = " ".join(p.get("text", "") for p in headline_parts)
            lines.append(f"  Headline: {h_text}")
        if content.get("subtitle"):
            lines.append(f"  Subtitle: {content['subtitle']}")
        for item in content.get("items", []):
            lines.append(f"  ✓ {item}")

    elif template_name == "cta":
        headline_parts = content.get("headline", [])
        if isinstance(headline_parts, list):
            h_text = " ".join(p.get("text", "") for p in headline_parts)
            lines.append(f"  Headline: {h_text}")
        if content.get("body"):
            lines.append(f"  Body: {content['body']}")
        if content.get("cta_text"):
            lines.append(f"  CTA: {content['cta_text']}")

    return "\n".join(lines) if lines else "  (kein Inhalt)"


def _build_single_slide(template_name: str, data: dict,
                         brand_config, current_slide: dict) -> dict:
    """Wandelt Claude-Antwort für einen einzelnen Slide ins render-fertige Format um."""
    bg = brand_config.slide_backgrounds
    colors = brand_config.colors
    mascot_enabled = brand_config.mascot.get("enabled", False)

    # Hintergrundfarbe aus dem aktuellen Slide übernehmen
    bg_color = current_slide["content"].get("bg_color", colors.get("primary", "#1a5fa6"))

    if template_name == "cover":
        return {
            "template": "cover",
            "content": {
                "bg_color": bg_color,
                "text_color": colors.get("text_light", "#ffffff"),
                "headline_lines": data.get("headline_lines", []),
                "hook": data.get("hook", ""),
                "subhook": data.get("subhook", ""),
                "comic": data.get("comic", 3) if mascot_enabled else None,
                "hashtag": data.get("hashtag", ""),
            },
        }

    elif template_name == "content_bullets":
        # Header aus dem aktuellen Slide übernehmen (kommt vom Cover)
        header = current_slide["content"].get("header", {})
        return {
            "template": "content_bullets",
            "content": {
                "bg_color": bg_color,
                "header": header,
                "intro": data.get("intro", ""),
                "bullets": data.get("bullets", []),
            },
        }

    elif template_name == "content_stats":
        return {
            "template": "content_stats",
            "content": {
                "bg_color": bg_color,
                "headline": data.get("headline", ""),
                "stats": data.get("stats", []),
                "body": data.get("body", ""),
                "highlight": data.get("highlight", ""),
                "comic": data.get("comic", 5) if mascot_enabled else None,
            },
        }

    elif template_name == "content_checklist":
        keyword = data.get("headline_keyword", "")
        full_text = data.get("headline_text", "")
        headline_parts = []
        if keyword and keyword in full_text:
            before = full_text.split(keyword)[0].strip()
            after = full_text.split(keyword)[-1].strip()
            if before:
                headline_parts.append({"text": before + " ", "style": "normal"})
            headline_parts.append({"text": keyword, "style": "stencil"})
            if after:
                headline_parts.append({"text": " " + after, "style": "normal"})
        else:
            headline_parts.append({"text": full_text, "style": "normal"})

        return {
            "template": "content_checklist",
            "content": {
                "bg_color": bg_color,
                "headline": headline_parts,
                "subtitle": data.get("subtitle", ""),
                "items": data.get("items", []),
                "comic": data.get("comic", 4) if mascot_enabled else None,
            },
        }

    elif template_name == "cta":
        cta_keyword = data.get("headline_keyword", "")
        cta_text = data.get("headline_text", "")
        cta_parts = []
        if cta_keyword and cta_keyword in cta_text:
            before = cta_text.split(cta_keyword)[0].strip()
            after = cta_text.split(cta_keyword)[-1].strip()
            if before:
                cta_parts.append({"text": before, "style": "normal"})
            cta_parts.append({"text": cta_keyword, "style": "stencil"})
            if after:
                cta_parts.append({"text": after, "style": "normal"})
        else:
            cta_parts.append({"text": cta_text, "style": "normal"})

        return {
            "template": "cta",
            "content": {
                "bg_color": bg_color,
                "headline": cta_parts,
                "body": data.get("body", ""),
                "bullets": data.get("bullets", []),
                "cta_text": data.get("cta_text", "Jetzt Termin\nvereinbaren!"),
                "comic": data.get("comic", 1) if mascot_enabled else None,
            },
        }

    # Fallback: Unbekannter Slide-Typ → aktuellen Slide zurückgeben
    return current_slide


def _load_learned_rules(brand_config) -> str:
    """Lädt Design-Regeln aus CLAUDE.md + brand_guide.md + learned_rules.yaml."""
    import os
    brand_dir = os.path.join("brands", brand_config.brand_id)
    parts = []

    # 1. CLAUDE.md — Abschnitt "## Gelernte Regeln"
    claude_md_path = os.path.join(brand_dir, "CLAUDE.md")
    if os.path.exists(claude_md_path):
        with open(claude_md_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        in_section = False
        for line in lines:
            if line.strip().startswith("## Gelernte Regeln"):
                in_section = True
                continue
            if in_section and line.strip().startswith("## "):
                break
            if in_section and line.strip():
                parts.append(line.rstrip())

    # 2. brand_guide.md — kompletter Inhalt (ohne HTML-Kommentare)
    guide_path = os.path.join(brand_dir, "examples", "brand_guide.md")
    if os.path.exists(guide_path):
        with open(guide_path, "r", encoding="utf-8") as f:
            guide_text = f.read()
        # HTML-Kommentare entfernen
        import re
        guide_clean = re.sub(r"<!--.*?-->", "", guide_text, flags=re.DOTALL).strip()
        # Nur wenn tatsaechlich Inhalt (nicht nur Platzhalter)
        if len(guide_clean) > 100:
            parts.append("\n--- Brand Guide ---")
            parts.append(guide_clean)

    # 3. learned_rules.yaml — automatisch generierte Regeln
    rules_path = os.path.join(brand_dir, "learned_rules.yaml")
    if os.path.exists(rules_path):
        import yaml
        with open(rules_path, "r", encoding="utf-8") as f:
            rules_data = yaml.safe_load(f) or {}
        yaml_rules = rules_data.get("rules", [])
        if yaml_rules:
            parts.append("\n--- Automatisch gelernte Regeln ---")
            for rule in yaml_rules:
                parts.append(f"- {rule}")

    return "\n".join(parts)


def save_design_learning(feedback: str, brand_id: str):
    """
    Wandelt Nutzer-Feedback in eine Design-Regel um und speichert sie
    in der CLAUDE.md der Brand unter '## Gelernte Regeln'.

    Args:
        feedback: Rohes Nutzer-Feedback (z.B. "Bullet-Texte zu lang")
        brand_id: Brand-ID (z.B. "default")
    """
    import os

    claude_md_path = os.path.join("brands", brand_id, "CLAUDE.md")
    if not os.path.exists(claude_md_path):
        return

    # Claude formuliert das Feedback als knappe Regel
    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=200,
        messages=[{"role": "user", "content": f"""Formuliere dieses Design-Feedback als EINE knappe,
konkrete Design-Regel für Social-Media-Carousel-Slides.
Maximal 1 Satz, beginne mit "- ".

Feedback: "{feedback}"

Antworte NUR mit der Regel, kein anderer Text."""}],
    )

    rule = message.content[0].text.strip()
    if not rule.startswith("- "):
        rule = f"- {rule}"

    # Prüfen ob die Regel schon existiert (grober Duplikat-Check)
    with open(claude_md_path, "r", encoding="utf-8") as f:
        existing_content = f.read()

    # Kernwörter der neuen Regel extrahieren (Wörter > 4 Zeichen)
    rule_words = [w.lower() for w in rule.split() if len(w) > 4 and w != "Wörter"]
    for word in rule_words[:3]:
        if word in existing_content.lower():
            # Ähnliche Regel existiert wahrscheinlich schon
            return rule

    # Abschnitt "Gelernte Regeln" finden oder erstellen
    if "## Gelernte Regeln" in existing_content:
        # Regel ans Ende des Abschnitts anhängen
        lines = existing_content.split("\n")
        insert_idx = None
        in_section = False
        for i, line in enumerate(lines):
            if line.strip().startswith("## Gelernte Regeln"):
                in_section = True
                continue
            if in_section and line.strip().startswith("## "):
                insert_idx = i
                break
        if insert_idx is None:
            # Abschnitt ist der letzte → ans Ende anhängen
            if not existing_content.endswith("\n"):
                existing_content += "\n"
            existing_content += f"{rule}\n"
        else:
            lines.insert(insert_idx, rule)
            existing_content = "\n".join(lines)
    else:
        # Neuen Abschnitt erstellen
        if not existing_content.endswith("\n"):
            existing_content += "\n"
        existing_content += f"\n## Gelernte Regeln\n{rule}\n"

    with open(claude_md_path, "w", encoding="utf-8") as f:
        f.write(existing_content)

    return rule


def analyze_brand_examples(brand_id: str) -> dict:
    """Analysiert Beispielbilder und brand_guide.md, extrahiert Design-Regeln.

    Liest liked/ und disliked/ Bilder + brand_guide.md und laesst Claude
    daraus konkrete, anwendbare Design-Regeln fuer die Slide-Generierung ableiten.
    Ergebnis wird in learned_rules.yaml gespeichert.

    Returns:
        dict mit 'rules' (Liste), 'summary' (Kurzbeschreibung), 'analyzed_files' (Anzahl)
    """
    import os
    import base64
    import yaml

    brand_dir = os.path.join("brands", brand_id)
    examples_dir = os.path.join(brand_dir, "examples")

    if not os.path.isdir(examples_dir):
        return {"rules": [], "summary": "Kein examples/ Ordner gefunden", "analyzed_files": 0}

    # 1. Brand-Guide laden
    guide_text = ""
    guide_path = os.path.join(examples_dir, "brand_guide.md")
    if os.path.exists(guide_path):
        import re
        with open(guide_path, "r", encoding="utf-8") as f:
            raw = f.read()
        guide_text = re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL).strip()

    # 2. Beispielbilder laden (als base64 fuer Claude Vision)
    liked_images = []
    disliked_images = []
    for sub, target in [("liked", liked_images), ("disliked", disliked_images)]:
        sub_dir = os.path.join(examples_dir, sub)
        if not os.path.isdir(sub_dir):
            continue
        for fname in sorted(os.listdir(sub_dir)):
            if not fname.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                continue
            fpath = os.path.join(sub_dir, fname)
            try:
                with open(fpath, "rb") as f:
                    img_data = base64.standard_b64encode(f.read()).decode("ascii")
                ext = fname.rsplit(".", 1)[-1].lower()
                media_type = "image/png" if ext == "png" else "image/webp" if ext == "webp" else "image/jpeg"
                target.append({
                    "type": "image",
                    "source": {"type": "base64", "media_type": media_type, "data": img_data},
                })
            except Exception:
                pass

    total_images = len(liked_images) + len(disliked_images)
    if total_images == 0 and len(guide_text) < 50:
        return {"rules": [], "summary": "Keine Beispiele und kein Brand-Guide vorhanden", "analyzed_files": 0}

    # 3. Claude Vision Analyse
    content_blocks = []
    content_blocks.append({
        "type": "text",
        "text": f"""Analysiere die folgenden Beispielbilder und den Brand-Guide.
Extrahiere daraus konkrete, anwendbare Design-Regeln fuer Social-Media-Carousel-Slides.

Brand-Guide:
{guide_text if guide_text else '(nicht vorhanden)'}

{'Die folgenden Bilder GEFALLEN dem User (liked):' if liked_images else ''}"""
    })
    for img in liked_images[:8]:
        content_blocks.append(img)

    if disliked_images:
        content_blocks.append({
            "type": "text",
            "text": "Die folgenden Bilder GEFALLEN NICHT (disliked — das soll VERMIEDEN werden):"
        })
        for img in disliked_images[:5]:
            content_blocks.append(img)

    content_blocks.append({
        "type": "text",
        "text": """Erstelle eine Liste von 5-15 konkreten Design-Regeln.

Antworte NUR mit JSON:
{
  "summary": "Kurzbeschreibung des gewuenschten Stils in 1-2 Saetzen",
  "rules": [
    "Regel 1: Konkret und anwendbar",
    "Regel 2: ...",
    ...
  ]
}"""
    })

    try:
        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2000,
            messages=[{"role": "user", "content": content_blocks}],
        )
        response_text = message.content[0].text.strip()

        # JSON parsen
        import json, re
        json_match = re.search(r'\{[\s\S]*"rules"[\s\S]*\}', response_text)
        if json_match:
            result = json.loads(json_match.group())
        else:
            result = json.loads(response_text)

        rules = result.get("rules", [])
        summary = result.get("summary", "")

        # 4. In learned_rules.yaml speichern
        rules_path = os.path.join(brand_dir, "learned_rules.yaml")
        rules_data = {
            "analyzed_at": __import__("datetime").datetime.now().isoformat(),
            "analyzed_files": total_images,
            "brand_guide_used": bool(guide_text),
            "summary": summary,
            "rules": rules,
        }
        with open(rules_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(rules_data, f, default_flow_style=False, allow_unicode=True)

        return {"rules": rules, "summary": summary, "analyzed_files": total_images}

    except Exception as e:
        return {"rules": [], "summary": f"Analyse fehlgeschlagen: {e}", "analyzed_files": total_images}


def generate_single_image_content(topic: str, platform: str,
                                   brand_config=None,
                                   research_context: str = None) -> dict:
    """
    Generiert Content für einen Einzelbild+Text-Post.

    Entscheidet automatisch ob das Thema als Infografik (Tipps, Fakten,
    Statistiken) oder als Foto (emotional, szenisch) dargestellt wird.

    Args:
        topic: Thema/Blickwinkel des Posts.
        platform: "instagram" oder "linkedin".
        brand_config: BrandConfig.
        research_context: Optionaler Recherche-Kontext.

    Returns:
        Dict mit 'caption', 'hashtags', 'image_type', 'image_suggestion',
        und optional 'infographic' (strukturierte Daten fürs Template).
    """
    if brand_config is None:
        from brand_config import load_brand
        brand_config = load_brand()

    content_cfg = brand_config.content
    colors = brand_config.colors

    platform_hint = ""
    if platform == "linkedin":
        platform_hint = """Schreibe einen LinkedIn-Post im professionellen Stil:
- Hook in der ersten Zeile (wird im Feed angezeigt vor "Mehr anzeigen")
- Konkreter Aufhaenger: lokales Ereignis, aktuelle Gesetzesaenderung oder realer Fall
- Sachliche Einordnung des Problems mit belegbaren Fakten
- Loesung/Handlungsempfehlung – ehrlich und differenziert (was hilft, was nicht)
- Einladung zum Gespraech am Ende (keine plumpe Verkaufs-Aufforderung)
- Echte Ereignisse und allgemeine Szenarien statt erfundener Kunden-Geschichten
- Kurze Absätze (1-2 Sätze pro Absatz)
- 300-600 Wörter
- 5-6 relevante Hashtags"""
    else:
        platform_hint = """Schreibe einen Instagram-Post:
- Aufmerksamkeitsstarker Einstieg
- Emotionaler oder informativer Mehrwert
- Call-to-Action (Speichern, Teilen, Kommentieren)
- 100-200 Wörter
- 20-30 Hashtags (Mix aus groß und Nische)"""

    tone_guidelines = content_cfg.get('tone_guidelines', '')
    tone_guidelines_section = f"\n\nTonalitaets-Richtlinien:\n{tone_guidelines}" if tone_guidelines else ""

    prompt = f"""Du bist ein Social-Media-Experte für {content_cfg.get('brand_context', 'Versicherungen')}.
Tonalität: {content_cfg.get('tone', 'informell')}, {content_cfg.get('address_form', 'Du')}-Ansprache.{tone_guidelines_section}

Erstelle einen Einzelbild-Post zum Thema:
"{topic}"

{platform_hint}

Antworte NUR mit validem JSON:
{{
  "caption": "Der vollstaendige Post-Text",
  "hashtags": "#hashtag1 #hashtag2 ... (alle Hashtags)",
  "image_type": "photo",
  "image_suggestion": "Fotorealistische Bildbeschreibung fuer KI-Bildgenerierung (1-2 Saetze, englisch). Beschreibe eine konkrete Szene mit Personen, Orten oder Situationen – KEINE Grafiken, Zahlen, Text-Overlays oder Diagramme."
}}

Regeln fuer image_suggestion:
- Beschreibe ein fotorealistisches Bild – wie ein echtes Foto, kein Grafikdesign
- KEINE Zahlen, Statistiken, Text oder Diagramme im Bild
- Beschreibe eine konkrete Szene passend zum Thema (z.B. Familie beim Einzug, Handwerker bei der Arbeit, Beratungsgespraech)
- Die Beschreibung muss auf Englisch sein (fuer die Bild-KI)
- Stil: modern, authentisch, nahbar – wie ein professionelles Stockfoto
- Positiv und loesungsorientiert formulieren – Nutzen und Chancen betonen"""

    if research_context:
        prompt += f"""

## RECHERCHE-BASIS (autoritativ)
Die folgenden Recherche-Ergebnisse sind die VERBINDLICHE Faktengrundlage fuer diesen Post.
- Nutze GENAU diese Fakten und Zahlen – keine anderen
- Erfinde KEINE zusaetzlichen Statistiken oder Zahlen
- Deine Aufgabe ist, diese Fakten ansprechend zu kommunizieren, nicht neue zu erfinden

{research_context[:2500]}"""

    message = client.messages.create(
        model=content_cfg.get("model", "claude-sonnet-4-20250514"),
        max_tokens=content_cfg.get("max_tokens", 2048),
        messages=[{"role": "user", "content": prompt}],
    )

    response_text = message.content[0].text.strip()
    json_start = response_text.find("{")
    json_end = response_text.rfind("}") + 1
    if json_start >= 0 and json_end > json_start:
        response_text = response_text[json_start:json_end]

    return json.loads(response_text)


def generate_reel_concept(topic: str, platform: str,
                           brand_config=None,
                           research_context: str = None,
                           extra_context: str = None) -> dict:
    """
    Generiert ein Reel/Video-Konzept (nur Text, kein Video).

    Args:
        topic: Thema/Blickwinkel des Reels.
        platform: "instagram", "tiktok" oder "linkedin".
        brand_config: BrandConfig.
        research_context: Optionaler Recherche-Kontext.
        extra_context: Zusaetzliche Hinweise vom Auftraggeber.

    Returns:
        Dict mit 'concept', 'caption', 'hashtags'.
    """
    if brand_config is None:
        from brand_config import load_brand
        brand_config = load_brand()

    content_cfg = brand_config.content

    # Plattformspezifische Hinweise
    if platform == "linkedin":
        caption_hint = "Caption für LinkedIn (professionell, 1-3 kurze Absätze, max 3000 Zeichen)"
        hashtag_hint = "#hashtag1 #hashtag2 ... (max 5 Hashtags, branchenrelevant)"
        platform_note = """
Wichtig für LinkedIn-Videos:
- Professioneller, aber nahbarer Ton
- Selfshot-Format (Frontkamera, Hochformat oder Querformat)
- Ideal 30-90 Sekunden
- Persönliche Expertise und Erfahrung einbringen
- Keine Trending Sounds, sondern Originalton"""
    else:
        caption_hint = "Caption für den Post (max 150 Zeichen für TikTok, länger für Instagram)"
        hashtag_hint = "#hashtag1 #hashtag2 ... (5-10 Hashtags)"
        platform_note = ""

    prompt = f"""Du bist ein Social-Media-Experte für {content_cfg.get('brand_context', 'Versicherungen')}.
Tonalität: {content_cfg.get('tone', 'informell')}, {content_cfg.get('address_form', 'Du')}-Ansprache.

Erstelle ein Reel-/Video-Konzept zum Thema:
"{topic}"
{platform_note}
Antworte NUR mit validem JSON:
{{
  "concept": {{
    "title": "Arbeitstitel des Reels",
    "hook": "Die ersten 3 Sekunden - was zeigen/sagen? (Text-Overlay + Aktion)",
    "script": [
      "Szene 1: Beschreibung was passiert/gesagt wird",
      "Szene 2: ...",
      "Szene 3: ..."
    ],
    "duration": "Geschätzte Länge (z.B. 30-45 Sekunden)",
    "music_suggestion": "Art der Musik oder Trending Sound",
    "text_overlays": ["Text 1 auf dem Bildschirm", "Text 2"],
    "cta": "Call-to-Action am Ende"
  }},
  "caption": "{caption_hint}",
  "hashtags": "{hashtag_hint}"
}}"""

    if extra_context:
        prompt += f"\n\nZusaetzliche Hinweise vom Auftraggeber:\n{extra_context}"

    if research_context:
        prompt += f"\n\nRecherche-Kontext:\n{research_context[:1500]}"

    message = client.messages.create(
        model=content_cfg.get("model", "claude-sonnet-4-20250514"),
        max_tokens=content_cfg.get("max_tokens", 2048),
        messages=[{"role": "user", "content": prompt}],
    )

    response_text = message.content[0].text.strip()
    json_start = response_text.find("{")
    json_end = response_text.rfind("}") + 1
    if json_start >= 0 and json_end > json_start:
        response_text = response_text[json_start:json_end]

    return json.loads(response_text)


def generate_selfshot_script(topic: str, platform: str,
                              brand_config=None,
                              research_context: str = None,
                              extra_context: str = None) -> dict:
    """
    Generiert ein Self-Shot-Videoskript (Sprechtext für Frontkamera-Aufnahme).

    Args:
        topic: Thema/Blickwinkel des Reels.
        platform: "instagram", "tiktok" oder "linkedin".
        brand_config: BrandConfig.
        research_context: Optionaler Recherche-Kontext.
        extra_context: Zusaetzliche Hinweise vom Auftraggeber.

    Returns:
        Dict mit 'selfshot' (title, hook_aktion, sprechtext, text_overlays,
        duration, setup_tipp, cta).
    """
    if brand_config is None:
        from brand_config import load_brand
        brand_config = load_brand()

    content_cfg = brand_config.content

    # Plattformspezifische Anpassungen
    if platform == "linkedin":
        format_hint = "Frontkamera, Hochformat oder Querformat"
        tone_hint = """
Wichtig für LinkedIn:
- Professioneller, aber nahbarer Ton - wie ein persönliches Gespräch mit einem Geschäftspartner
- Expertise und Erfahrung einbringen, nicht nur Tipps geben
- Ideal 30-60 Sekunden (LinkedIn bevorzugt etwas längere, gehaltvollere Videos)
- Gerne eine persönliche Anekdote oder ein konkretes Kundenbeispiel einbauen
- Am Ende zum Kommentieren oder zur Diskussion auffordern"""
    else:
        format_hint = "Frontkamera, Hochformat"
        tone_hint = """
Wichtig:
- Hook in den ersten 3 Sekunden: provokante Frage, überraschende Aussage oder "Wusstest du...?"
- Maximal 60 Sekunden Gesamtlänge, ideal 20-40 Sekunden."""

    prompt = f"""Du bist ein Social-Media-Experte für {content_cfg.get('brand_context', 'Versicherungen')}.
Tonalität: {content_cfg.get('tone', 'informell')}, {content_cfg.get('address_form', 'Du')}-Ansprache.

Erstelle ein Self-Shot-Videoskript zum Thema:
"{topic}"

Das Video wird als Selfie-Video aufgenommen ({format_hint}).
Der Sprecher redet direkt in die Kamera. Schreibe den EXAKTEN Sprechtext,
den der Sprecher Wort für Wort ablesen/sprechen kann (wie ein Teleprompter).
{tone_hint}
- Sprechtext: kurze, knackige Sätze. Natürlich und umgangssprachlich, nicht wie vorgelesen.
- Text-Overlays: Stichworte oder Zahlen, die während des Sprechens eingeblendet werden.

Antworte NUR mit validem JSON:
{{
  "selfshot": {{
    "title": "Arbeitstitel des Videos",
    "hook_aktion": "Was du in den ersten 3 Sekunden sagst/tust (exakter Text)",
    "sprechtext": [
      "Erster Satz - genau so sprechen.",
      "Zweiter Satz - ...",
      "Dritter Satz - ..."
    ],
    "text_overlays": ["Einblendung 1", "Einblendung 2"],
    "duration": "Geschätzte Länge (z.B. 20-30 Sekunden)",
    "setup_tipp": "Kurzer Tipp zum Setup (z.B. {format_hint}, Tageslicht, ruhiger Hintergrund)",
    "cta": "Call-to-Action am Ende (was sagen + was einblenden)"
  }}
}}"""

    if extra_context:
        prompt += f"\n\nZusaetzliche Hinweise vom Auftraggeber:\n{extra_context}"

    if research_context:
        prompt += f"\n\nRecherche-Kontext:\n{research_context[:1500]}"

    message = client.messages.create(
        model=content_cfg.get("model", "claude-sonnet-4-20250514"),
        max_tokens=content_cfg.get("max_tokens", 2048),
        messages=[{"role": "user", "content": prompt}],
    )

    response_text = message.content[0].text.strip()
    json_start = response_text.find("{")
    json_end = response_text.rfind("}") + 1
    if json_start >= 0 and json_end > json_start:
        response_text = response_text[json_start:json_end]

    return json.loads(response_text)


# ──────────────────────────────────────────────────────────
#  Dual-Generation: Claude + Gemini parallel
# ──────────────────────────────────────────────────────────

def _run_dual(claude_fn, gemini_fn) -> dict:
    """Führt Claude- und Gemini-Generierung parallel aus.

    Returns:
        Dict mit 'claude' und 'gemini' Schlüsseln (jeweils Ergebnis oder None).
    """
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        claude_future = executor.submit(claude_fn)
        gemini_future = executor.submit(gemini_fn)

        try:
            results["claude"] = claude_future.result(timeout=90)
        except Exception as e:
            print(f"    ⚠ Claude-Fehler: {e}")
            results["claude"] = None

        try:
            results["gemini"] = gemini_future.result(timeout=90)
        except Exception as e:
            print(f"    ⚠ Gemini-Fehler: {e}")
            results["gemini"] = None

    return results


def generate_carousel_content_dual(topic: str, brand_config=None,
                                    research_context: str = None) -> dict:
    """Generiert Carousel-Content mit Claude UND Gemini parallel."""
    if brand_config is None:
        from brand_config import load_brand
        brand_config = load_brand()

    content_cfg = brand_config.content
    prompt = _build_carousel_prompt(topic, brand_config)
    if research_context:
        prompt += f"\n\nRecherche-Kontext (verwende diese Fakten als Grundlage):\n{research_context[:2000]}"

    def _claude():
        message = client.messages.create(
            model=content_cfg.get("model", "claude-sonnet-4-20250514"),
            max_tokens=content_cfg.get("max_tokens", 2048),
            messages=[{"role": "user", "content": prompt}],
        )
        data = _parse_json_response(message.content[0].text.strip())
        return _build_carousel_slides(data, brand_config)

    def _gemini():
        gemini_model = content_cfg.get("gemini_model", "gemini-2.5-flash")
        response_text = _call_gemini_text(prompt, model=gemini_model,
                                           max_tokens=content_cfg.get("max_tokens", 2048))
        if response_text is None:
            return None
        data = _parse_json_response(response_text)
        return _build_carousel_slides(data, brand_config)

    return _run_dual(_claude, _gemini)


def generate_single_image_content_dual(topic: str, platform: str,
                                        brand_config=None,
                                        research_context: str = None) -> dict:
    """Generiert Single-Image-Content mit Claude UND Gemini parallel."""
    if brand_config is None:
        from brand_config import load_brand
        brand_config = load_brand()

    content_cfg = brand_config.content
    colors = brand_config.colors

    # Prompt bauen (gleiche Logik wie generate_single_image_content)
    platform_hint = ""
    if platform == "linkedin":
        platform_hint = """Schreibe einen LinkedIn-Post im professionellen Stil:
- Hook in der ersten Zeile (wird im Feed angezeigt vor "Mehr anzeigen")
- Konkreter Aufhaenger: lokales Ereignis, aktuelle Gesetzesaenderung oder realer Fall
- Sachliche Einordnung des Problems mit belegbaren Fakten
- Loesung/Handlungsempfehlung – ehrlich und differenziert (was hilft, was nicht)
- Einladung zum Gespraech am Ende (keine plumpe Verkaufs-Aufforderung)
- Echte Ereignisse und allgemeine Szenarien statt erfundener Kunden-Geschichten
- Kurze Absätze (1-2 Sätze pro Absatz)
- 300-600 Wörter
- 5-6 relevante Hashtags"""
    else:
        platform_hint = """Schreibe einen Instagram-Post:
- Aufmerksamkeitsstarker Einstieg
- Emotionaler oder informativer Mehrwert
- Call-to-Action (Speichern, Teilen, Kommentieren)
- 100-200 Wörter
- 20-30 Hashtags (Mix aus groß und Nische)"""

    tone_guidelines = content_cfg.get('tone_guidelines', '')
    tone_guidelines_section = f"\n\nTonalitaets-Richtlinien:\n{tone_guidelines}" if tone_guidelines else ""

    prompt = f"""Du bist ein Social-Media-Experte für {content_cfg.get('brand_context', 'Versicherungen')}.
Tonalität: {content_cfg.get('tone', 'informell')}, {content_cfg.get('address_form', 'Du')}-Ansprache.{tone_guidelines_section}

Erstelle einen Einzelbild-Post zum Thema:
"{topic}"

{platform_hint}

Antworte NUR mit validem JSON:
{{
  "caption": "Der vollstaendige Post-Text",
  "hashtags": "#hashtag1 #hashtag2 ... (alle Hashtags)",
  "image_type": "photo",
  "image_suggestion": "Fotorealistische Bildbeschreibung fuer KI-Bildgenerierung (1-2 Saetze, englisch). Beschreibe eine konkrete Szene mit Personen, Orten oder Situationen – KEINE Grafiken, Zahlen, Text-Overlays oder Diagramme."
}}

Regeln fuer image_suggestion:
- Beschreibe ein fotorealistisches Bild – wie ein echtes Foto, kein Grafikdesign
- KEINE Zahlen, Statistiken, Text oder Diagramme im Bild
- Beschreibe eine konkrete Szene passend zum Thema (z.B. Familie beim Einzug, Handwerker bei der Arbeit, Beratungsgespraech)
- Die Beschreibung muss auf Englisch sein (fuer die Bild-KI)
- Stil: modern, authentisch, nahbar – wie ein professionelles Stockfoto
- Positiv und loesungsorientiert formulieren – Nutzen und Chancen betonen"""

    if research_context:
        prompt += f"""

## RECHERCHE-BASIS (autoritativ)
Die folgenden Recherche-Ergebnisse sind die VERBINDLICHE Faktengrundlage fuer diesen Post.
- Nutze GENAU diese Fakten und Zahlen – keine anderen
- Erfinde KEINE zusaetzlichen Statistiken oder Zahlen
- Deine Aufgabe ist, diese Fakten ansprechend zu kommunizieren, nicht neue zu erfinden

{research_context[:2500]}"""

    def _claude():
        message = client.messages.create(
            model=content_cfg.get("model", "claude-sonnet-4-20250514"),
            max_tokens=content_cfg.get("max_tokens", 2048),
            messages=[{"role": "user", "content": prompt}],
        )
        return _parse_json_response(message.content[0].text.strip())

    def _gemini():
        gemini_model = content_cfg.get("gemini_model", "gemini-2.5-flash")
        response_text = _call_gemini_text(prompt, model=gemini_model,
                                           max_tokens=content_cfg.get("max_tokens", 2048))
        if response_text is None:
            return None
        return _parse_json_response(response_text)

    return _run_dual(_claude, _gemini)


def generate_reel_concept_dual(topic: str, platform: str,
                                brand_config=None,
                                research_context: str = None,
                                extra_context: str = None) -> dict:
    """Generiert Reel-Konzept mit Claude UND Gemini parallel."""
    if brand_config is None:
        from brand_config import load_brand
        brand_config = load_brand()

    content_cfg = brand_config.content

    # Plattformspezifische Hinweise
    if platform == "linkedin":
        caption_hint = "Caption für LinkedIn (professionell, 1-3 kurze Absätze)"
        hashtag_hint = "#hashtag1 #hashtag2 ... (max 5 Hashtags)"
        platform_note = """
Wichtig für LinkedIn-Videos:
- Professioneller, aber nahbarer Ton
- Selfshot-Format (Frontkamera)
- Ideal 30-90 Sekunden
- Persönliche Expertise einbringen"""
    else:
        caption_hint = "Caption für den Post (max 150 Zeichen für TikTok, länger für Instagram)"
        hashtag_hint = "#hashtag1 #hashtag2 ... (5-10 Hashtags)"
        platform_note = ""

    prompt = f"""Du bist ein Social-Media-Experte für {content_cfg.get('brand_context', 'Versicherungen')}.
Tonalität: {content_cfg.get('tone', 'informell')}, {content_cfg.get('address_form', 'Du')}-Ansprache.

Erstelle ein Reel-/Video-Konzept zum Thema:
"{topic}"
{platform_note}
Antworte NUR mit validem JSON:
{{
  "concept": {{
    "title": "Arbeitstitel des Reels",
    "hook": "Die ersten 3 Sekunden - was zeigen/sagen? (Text-Overlay + Aktion)",
    "script": [
      "Szene 1: Beschreibung was passiert/gesagt wird",
      "Szene 2: ...",
      "Szene 3: ..."
    ],
    "duration": "Geschätzte Länge (z.B. 30-45 Sekunden)",
    "music_suggestion": "Art der Musik oder Trending Sound",
    "text_overlays": ["Text 1 auf dem Bildschirm", "Text 2"],
    "cta": "Call-to-Action am Ende"
  }},
  "caption": "{caption_hint}",
  "hashtags": "{hashtag_hint}"
}}"""

    if extra_context:
        prompt += f"\n\nZusaetzliche Hinweise vom Auftraggeber:\n{extra_context}"

    if research_context:
        prompt += f"\n\nRecherche-Kontext:\n{research_context[:1500]}"

    def _claude():
        message = client.messages.create(
            model=content_cfg.get("model", "claude-sonnet-4-20250514"),
            max_tokens=content_cfg.get("max_tokens", 2048),
            messages=[{"role": "user", "content": prompt}],
        )
        return _parse_json_response(message.content[0].text.strip())

    def _gemini():
        gemini_model = content_cfg.get("gemini_model", "gemini-2.5-flash")
        response_text = _call_gemini_text(prompt, model=gemini_model,
                                           max_tokens=content_cfg.get("max_tokens", 2048))
        if response_text is None:
            return None
        return _parse_json_response(response_text)

    return _run_dual(_claude, _gemini)


# --- Zum Testen ---
if __name__ == "__main__":
    print("=== Test: Video-Metadaten ===")
    test = generate_metadata(
        video_description="5 Tipps für bessere Produktivität beim Programmieren",
        platform="instagram",
    )
    print("Titel:", test["title"])
    print("Beschreibung:", test["description"])
    print("Hashtags:", test["hashtags"])
