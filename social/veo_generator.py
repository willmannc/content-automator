"""
Veo Video-Generator - Generiert Reel-Videos über Google Veo (Vertex AI).

Übersetzt Reel-Konzepte in optimierte Veo-Prompts, generiert Videos
szenenweise und fügt sie mit moviepy zusammen.

Voraussetzungen:
- google-genai >= 1.0.0
- moviepy >= 1.0.3
- ffmpeg (brew install ffmpeg)
- GOOGLE_AI_API_KEY in .env (oder GOOGLE_CLOUD_PROJECT für Vertex AI)
"""

import json
import os
import time

import anthropic

from config import (
    ANTHROPIC_API_KEY,
    GOOGLE_AI_API_KEY,
    GOOGLE_CLOUD_PROJECT,
    GOOGLE_CLOUD_LOCATION,
    VEO_MODEL,
)


# Claude-Client für Prompt-Übersetzung
_claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY) if ANTHROPIC_API_KEY else None


def is_available() -> bool:
    """Prüft ob Veo verfügbar ist (API-Key oder Vertex AI konfiguriert)."""
    return bool(GOOGLE_AI_API_KEY) or bool(GOOGLE_CLOUD_PROJECT)


def _get_veo_client():
    """Erstellt den google-genai Client."""
    try:
        from google import genai
    except ImportError:
        raise RuntimeError(
            "google-genai ist nicht installiert.\n"
            "Installiere es mit: pip install google-genai"
        )

    # Vertex AI (EU-Region) bevorzugen
    if GOOGLE_CLOUD_PROJECT:
        return genai.Client(
            vertexai=True,
            project=GOOGLE_CLOUD_PROJECT,
            location=GOOGLE_CLOUD_LOCATION,
        )
    elif GOOGLE_AI_API_KEY:
        return genai.Client(api_key=GOOGLE_AI_API_KEY)
    else:
        raise RuntimeError(
            "Kein API-Key für Veo konfiguriert.\n"
            "Setze GOOGLE_AI_API_KEY in .env (Gemini API)\n"
            "oder GOOGLE_CLOUD_PROJECT für Vertex AI."
        )


def translate_scenes_to_prompts(
    concept: dict,
    style_hints: str = "",
    brand_config=None,
) -> list[dict]:
    """
    Übersetzt Reel-Szenen in optimierte englische Veo-Prompts.

    Nutzt Claude um die deutschen Szenenbeschreibungen in detaillierte,
    englische Video-Generierungs-Prompts umzuwandeln.

    Args:
        concept: Reel-Konzept aus reel_content.json ("concept"-Objekt).
        style_hints: Optionale Stil-Hinweise vom Benutzer.
        brand_config: BrandConfig für Kontext.

    Returns:
        Liste von Dicts mit 'scene_number', 'description_de', 'prompt_en',
        'duration_seconds', 'negative_prompt'.
    """
    scenes = concept.get("script", [])
    title = concept.get("title", "")
    hook = concept.get("hook", "")
    duration_str = concept.get("duration", "30-40 Sekunden")
    text_overlays = concept.get("text_overlays", [])

    # Gesamtdauer schätzen
    try:
        # z.B. "35-40 Sekunden" → 38
        parts = duration_str.replace("Sekunden", "").strip().split("-")
        total_duration = int((int(parts[0].strip()) + int(parts[-1].strip())) / 2)
    except (ValueError, IndexError):
        total_duration = 35

    # Dauer pro Szene berechnen (max 8 Sek. pro Veo-Clip)
    scene_count = len(scenes)
    if scene_count == 0:
        return []

    per_scene = min(8, max(5, total_duration // scene_count))

    # Style-Kontext
    style_context = ""
    if style_hints:
        style_context = f"\nZusätzliche Stil-Vorgaben vom Benutzer: {style_hints}"

    brand_context = ""
    person_style = ""
    if brand_config:
        content_cfg = brand_config.content
        brand_context = f"\nBrand-Kontext: {content_cfg.get('brand_context', '')}"
        video_cfg = brand_config.video
        if video_cfg.get("person_style"):
            person_style = f"\nPersonen-Stil: {video_cfg['person_style']}"

    scenes_text = ""
    for i, scene in enumerate(scenes, 1):
        scenes_text += f"\nSzene {i}: {scene}"

    overlays_text = ""
    if text_overlays:
        overlays_text = "\nText-Overlays die im Video erscheinen: " + ", ".join(text_overlays)

    prompt = f"""Du bist ein Experte für KI-Videogenerierung mit Google Veo.
Übersetze die folgenden Reel-Szenen in optimierte englische Veo-Prompts.

Reel-Titel: {title}
Hook: {hook}
{scenes_text}
{overlays_text}
{brand_context}
{person_style}
{style_context}

Für jede Szene erstelle einen detaillierten englischen Prompt mit:
1. Subject: Was/wer ist zu sehen
2. Action: Welche Bewegung/Aktion passiert
3. Scene/Context: Setting, Beleuchtung, Atmosphäre
4. Camera: Kamerabewegung (pan, dolly, zoom, static, etc.)
5. Style: Visueller Stil (cinematic, modern, animated, etc.)

WICHTIG:
- Prompts auf ENGLISCH (Veo versteht nur Englisch)
- Jeder Prompt beschreibt EINE durchgehende Szene (max 8 Sekunden)
- KEINE Text-Overlays im Prompt beschreiben (werden später in der Nachbearbeitung hinzugefügt)
- Personen sind erlaubt! Veo kann Menschen generieren (Silhouetten, Ganzkörper, Hände etc.)
- Für Szenen mit Menschen: Natürliche Posen, realistische Beleuchtung, Ganzkörper oder Oberkörper. Wenn ein Personen-Stil angegeben ist, beschreibe die Personen entsprechend im Prompt.
- Für Zahlen/Vergleiche: Animierte Grafiken, Balkendiagramme, splitscreen-Effekte
- Für emotionale Szenen: Echte Situationen mit Personen, oder symbolische Bilder
- Denke an visuell ansprechende, dynamische Szenen die auch ohne Text wirken
- KEINE Logos, Buchstaben oder Schriftzüge im Video! Das echte Logo wird per Post-Processing eingeblendet.
- Die letzte Szene soll eine ruhige, professionelle Outro-Atmosphäre haben (z.B. warmes Licht, ruhige Kamerabewegung) - OHNE Logos, Text oder Buchstaben die ins Bild "schweben"

Antworte NUR mit validem JSON (Array):
[
  {{
    "scene_number": 1,
    "description_de": "Kurze deutsche Beschreibung der Szene",
    "prompt_en": "Detailed English Veo prompt with subject, action, scene, camera, style",
    "negative_prompt": "blurry, low quality, text, watermark",
    "duration_seconds": {per_scene}
  }},
  ...
]"""

    message = _claude.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=2048,
        messages=[{"role": "user", "content": prompt}],
    )

    response_text = message.content[0].text.strip()

    # JSON extrahieren
    json_start = response_text.find("[")
    json_end = response_text.rfind("]") + 1
    if json_start >= 0 and json_end > json_start:
        response_text = response_text[json_start:json_end]

    return json.loads(response_text)


def generate_scene_video(
    prompt: str,
    output_path: str,
    duration_seconds: int = 8,
    negative_prompt: str = "blurry, low quality, text, watermark",
    aspect_ratio: str = "9:16",
    model: str = None,
) -> str:
    """
    Generiert ein einzelnes Szenen-Video über Veo.

    Args:
        prompt: Englischer Video-Prompt.
        output_path: Pfad für die Ausgabe-MP4-Datei.
        duration_seconds: Dauer in Sekunden (5-8).
        negative_prompt: Was nicht im Video sein soll.
        aspect_ratio: "9:16" für Reels, "16:9" für Landscape.
        model: Veo-Modell (Default aus config).

    Returns:
        Pfad zur generierten MP4-Datei.
    """
    from google.genai.types import GenerateVideosConfig

    client = _get_veo_client()
    model = model or VEO_MODEL

    # Duration auf gültige Werte beschränken
    duration_seconds = max(5, min(8, duration_seconds))

    config = GenerateVideosConfig(
        aspect_ratio=aspect_ratio,
        number_of_videos=1,
        person_generation="allow_adult",
        negative_prompt=negative_prompt,
    )

    print(f"    Generiere Video ({duration_seconds}s, {aspect_ratio})...")
    print(f"    Prompt: {prompt[:80]}...")

    operation = client.models.generate_videos(
        model=model,
        prompt=prompt,
        config=config,
    )

    # Auf Fertigstellung warten (Polling)
    elapsed = 0
    poll_interval = 15
    max_wait = 600  # 10 Minuten Maximum
    while not operation.done:
        if elapsed >= max_wait:
            raise TimeoutError(
                f"Video-Generierung dauert zu lange (>{max_wait}s). "
                "Versuche es später erneut."
            )
        time.sleep(poll_interval)
        elapsed += poll_interval
        operation = client.operations.get(operation)
        minutes = elapsed // 60
        seconds = elapsed % 60
        print(f"    ⏳ Warte... ({minutes}:{seconds:02d})")

    if not operation.response or not operation.response.generated_videos:
        error_msg = getattr(operation, "error", "Unbekannter Fehler")
        raise RuntimeError(f"Video-Generierung fehlgeschlagen: {error_msg}")

    # Video speichern
    video = operation.response.generated_videos[0]
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    client.files.download(file=video.video)
    video.video.save(output_path)

    file_size = os.path.getsize(output_path) / (1024 * 1024)
    print(f"    ✅ Szene gespeichert: {os.path.basename(output_path)} ({file_size:.1f} MB)")

    return output_path


def _create_logo_overlay(logo_path: str, video_clip, duration: float = 3.0, fade_in: float = 0.5):
    """
    Erstellt ein Logo-Overlay für die letzten Sekunden des Videos.

    Das Logo wird zentriert auf halbtransparentem dunklem Hintergrund
    in den letzten `duration` Sekunden eingeblendet.

    Args:
        logo_path: Pfad zur Logo-PNG (mit Transparenz).
        video_clip: Das Video auf das das Overlay gelegt wird.
        duration: Wie lange das Logo sichtbar ist (in Sekunden).
        fade_in: Fade-In-Dauer in Sekunden.

    Returns:
        CompositeVideoClip mit Logo-Overlay, oder das Original wenn es fehlschlägt.
    """
    try:
        from moviepy import ImageClip, CompositeVideoClip, ColorClip
        import moviepy.video.fx as vfx
    except ImportError:
        print("    ⚠ Logo-Overlay übersprungen (moviepy fehlt)")
        return video_clip

    if not os.path.exists(logo_path):
        print(f"    ⚠ Logo nicht gefunden: {logo_path}")
        return video_clip

    video_w, video_h = video_clip.size
    video_dur = video_clip.duration

    # Zeitpunkt ab dem das Logo erscheint
    logo_start = max(0, video_dur - duration)

    # Halbtransparenter dunkler Hintergrund (Fade-In + 50% Transparenz)
    overlay_bg = (ColorClip(size=(video_w, video_h), color=(0, 0, 0))
        .with_duration(duration)
        .with_start(logo_start)
        .with_position("center")
        .with_opacity(0.5)
        .with_effects([vfx.CrossFadeIn(fade_in)])
    )

    # Logo zentriert, auf max 40% der Video-Breite skaliert
    max_logo_w = int(video_w * 0.4)
    logo_clip = (ImageClip(logo_path)
        .resized(width=max_logo_w)
        .with_duration(duration)
        .with_start(logo_start)
        .with_position("center")
        .with_effects([vfx.CrossFadeIn(fade_in)])
    )

    result = CompositeVideoClip([video_clip, overlay_bg, logo_clip])
    print(f"    🏷  Logo-Overlay: letzte {duration}s ({os.path.basename(logo_path)})")
    return result


def stitch_scenes(
    scene_paths: list[str],
    output_path: str,
    transition: float = 0.3,
    fps: int = 24,
    brand_config=None,
) -> str:
    """
    Fügt mehrere Szenen-Videos zu einem Reel zusammen.

    Args:
        scene_paths: Liste der Szenen-MP4-Pfade (in Reihenfolge).
        output_path: Pfad für das finale Reel-Video.
        transition: Dauer der Überblendung in Sekunden.
        fps: Frames pro Sekunde (Veo liefert 24 fps).
        brand_config: BrandConfig für Logo-Overlay (optional).

    Returns:
        Pfad zum zusammengefügten Video.
    """
    try:
        from moviepy import VideoFileClip, concatenate_videoclips
        import moviepy.video.fx as vfx
    except ImportError:
        raise RuntimeError(
            "moviepy ist nicht installiert.\n"
            "Installiere es mit: pip install moviepy\n"
            "Außerdem wird ffmpeg benötigt: brew install ffmpeg"
        )

    if not scene_paths:
        raise ValueError("Keine Szenen-Videos zum Zusammenfügen.")

    if len(scene_paths) == 1:
        # Nur eine Szene → direkt kopieren
        import shutil
        shutil.copy2(scene_paths[0], output_path)
        return output_path

    clips = []
    for i, path in enumerate(scene_paths):
        if not os.path.exists(path):
            print(f"    ⚠ Szene nicht gefunden: {path}")
            continue

        clip = VideoFileClip(path)
        if i > 0 and transition > 0:
            clip = clip.with_effects([vfx.CrossFadeIn(transition)])
        clips.append(clip)

    if not clips:
        raise ValueError("Keine gültigen Szenen-Videos gefunden.")

    print(f"    Füge {len(clips)} Szenen zusammen...")

    if len(clips) > 1 and transition > 0:
        video = concatenate_videoclips(
            clips, method="compose", padding=-transition
        )
    else:
        video = concatenate_videoclips(clips)

    # Logo-Overlay auf die letzten Sekunden legen
    if brand_config:
        video_cfg = brand_config.video
        logo_file = video_cfg.get("logo_file")
        if logo_file:
            # Logo in brand_assets/logo/ suchen
            base_dir = os.path.dirname(os.path.abspath(__file__))
            logo_path = os.path.join(base_dir, "brand_assets", "logo", logo_file)
            if os.path.exists(logo_path):
                video = _create_logo_overlay(
                    logo_path=logo_path,
                    video_clip=video,
                    duration=video_cfg.get("logo_duration", 3.0),
                    fade_in=video_cfg.get("logo_fade_in", 0.5),
                )

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    video.write_videofile(
        output_path,
        fps=fps,
        codec="libx264",
        audio=False,
        preset="medium",
        threads=4,
        logger=None,
    )

    # Aufräumen
    video.close()
    for clip in clips:
        clip.close()

    file_size = os.path.getsize(output_path) / (1024 * 1024)
    # Gesamtdauer berechnen (Handles sauber schließen)
    total_duration = 0
    for p in scene_paths:
        if os.path.exists(p):
            c = VideoFileClip(p)
            total_duration += c.duration
            c.close()
    print(f"    ✅ Reel erstellt: {os.path.basename(output_path)} "
          f"({total_duration:.1f}s, {file_size:.1f} MB)")

    return output_path


def generate_reel_video(
    concept: dict,
    output_dir: str,
    style_hints: str = "",
    brand_config=None,
    aspect_ratio: str = "9:16",
) -> str:
    """
    Generiert ein komplettes Reel-Video aus einem Reel-Konzept.

    Orchestriert den gesamten Workflow:
    1. Szenen in Veo-Prompts übersetzen (via Claude)
    2. Jede Szene einzeln generieren (via Veo)
    3. Szenen zusammenfügen (via moviepy)

    Args:
        concept: Reel-Konzept (aus reel_content.json, das "concept"-Objekt).
        output_dir: Post-Ordner für die Ausgabe.
        style_hints: Optionale Stil-Hinweise vom Benutzer.
        brand_config: BrandConfig.
        aspect_ratio: Seitenverhältnis ("9:16" für Reels).

    Returns:
        Pfad zum fertigen reel.mp4.
    """
    print(f"\n  🎬 Reel-Video wird generiert...")
    print(f"     Titel: {concept.get('title', '?')}")
    print(f"     Szenen: {len(concept.get('script', []))}")

    # 1. Prompts erstellen
    print(f"\n  [1/3] Szenen-Prompts werden erstellt (Claude)...")
    scene_prompts = translate_scenes_to_prompts(
        concept, style_hints=style_hints, brand_config=brand_config
    )

    # Prompts speichern (zur Nachvollziehbarkeit)
    prompts_path = os.path.join(output_dir, "veo_prompts.json")
    with open(prompts_path, "w", encoding="utf-8") as f:
        json.dump(scene_prompts, f, ensure_ascii=False, indent=2)
    print(f"     → {len(scene_prompts)} Prompts gespeichert in veo_prompts.json")

    # 2. Szenen generieren
    print(f"\n  [2/3] Videos werden generiert (Veo)...")
    scene_dir = os.path.join(output_dir, "scenes")
    os.makedirs(scene_dir, exist_ok=True)

    scene_paths = []
    for sp in scene_prompts:
        scene_num = sp["scene_number"]
        scene_path = os.path.join(scene_dir, f"scene_{scene_num:02d}.mp4")

        print(f"\n    --- Szene {scene_num}/{len(scene_prompts)} ---")
        print(f"    {sp.get('description_de', '')}")

        try:
            generate_scene_video(
                prompt=sp["prompt_en"],
                output_path=scene_path,
                duration_seconds=sp.get("duration_seconds", 8),
                negative_prompt=sp.get("negative_prompt", "blurry, low quality, text, watermark"),
                aspect_ratio=aspect_ratio,
            )
            scene_paths.append(scene_path)
        except Exception as e:
            print(f"    ❌ Szene {scene_num} fehlgeschlagen: {e}")
            print(f"    → Szene wird übersprungen.")

    if not scene_paths:
        raise RuntimeError("Keine Szene konnte generiert werden.")

    # 3. Zusammenfügen (mit Logo-Overlay falls brand_config vorhanden)
    print(f"\n  [3/3] Szenen werden zusammengefügt...")
    reel_path = os.path.join(output_dir, "reel.mp4")
    stitch_scenes(scene_paths, reel_path, brand_config=brand_config)

    print(f"\n  🎬 Reel-Video fertig: {reel_path}")
    return reel_path


def regenerate_single_scene(
    output_dir: str,
    scene_number: int,
    new_prompt: str = None,
    feedback: str = None,
    aspect_ratio: str = "9:16",
    brand_config=None,
) -> str:
    """
    Regeneriert eine einzelne Szene und baut das Reel neu zusammen.

    Args:
        output_dir: Post-Ordner.
        scene_number: Szenen-Nummer (1-basiert).
        new_prompt: Neuer Prompt (optional, sonst aus veo_prompts.json).
        feedback: Feedback zur Szene (wird in den Prompt eingebaut).
        aspect_ratio: Seitenverhältnis.

    Returns:
        Pfad zum neuen reel.mp4.
    """
    prompts_path = os.path.join(output_dir, "veo_prompts.json")
    if not os.path.exists(prompts_path):
        raise FileNotFoundError("veo_prompts.json nicht gefunden.")

    with open(prompts_path, "r", encoding="utf-8") as f:
        scene_prompts = json.load(f)

    # Szene finden
    scene_idx = None
    for i, sp in enumerate(scene_prompts):
        if sp["scene_number"] == scene_number:
            scene_idx = i
            break

    if scene_idx is None:
        raise ValueError(f"Szene {scene_number} nicht gefunden.")

    sp = scene_prompts[scene_idx]

    # Prompt anpassen wenn Feedback gegeben
    if feedback and not new_prompt:
        adjust_prompt = f"""Passe diesen Veo-Video-Prompt an basierend auf dem Feedback.

Aktueller Prompt: {sp['prompt_en']}

Feedback: {feedback}

Antworte NUR mit dem neuen englischen Prompt (kein anderer Text)."""

        message = _claude.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=512,
            messages=[{"role": "user", "content": adjust_prompt}],
        )
        new_prompt = message.content[0].text.strip()

    if new_prompt:
        sp["prompt_en"] = new_prompt
        # Aktualisierte Prompts speichern
        with open(prompts_path, "w", encoding="utf-8") as f:
            json.dump(scene_prompts, f, ensure_ascii=False, indent=2)

    # Szene neu generieren
    scene_dir = os.path.join(output_dir, "scenes")
    scene_path = os.path.join(scene_dir, f"scene_{scene_number:02d}.mp4")

    print(f"\n    Szene {scene_number} wird neu generiert...")
    generate_scene_video(
        prompt=sp["prompt_en"],
        output_path=scene_path,
        duration_seconds=sp.get("duration_seconds", 8),
        negative_prompt=sp.get("negative_prompt", "blurry, low quality, text, watermark"),
        aspect_ratio=aspect_ratio,
    )

    # Reel neu zusammenfügen
    scene_paths = sorted(
        [
            os.path.join(scene_dir, f)
            for f in os.listdir(scene_dir)
            if f.startswith("scene_") and f.endswith(".mp4")
        ]
    )

    reel_path = os.path.join(output_dir, "reel.mp4")
    stitch_scenes(scene_paths, reel_path, brand_config=brand_config)

    return reel_path
