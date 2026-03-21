#!/usr/bin/env python3
"""BACKUP / CLI-Fallback — Bild-Regenerierung für LinkedIn Single Image Posts.

Primär wird die Bild-Regenerierung über das Dashboard verwendet (makler-dashboard).
Dieses Script dient als CLI-Fallback falls das Dashboard nicht verfügbar ist.

Interaktives CLI-Tool: Zeigt das aktuelle Bild, nimmt Feedback entgegen,
generiert ein neues Bild via Gemini Imagen 3, Vorschau, Feedback-Loop.

Verwendung:
  venv/bin/python3 regen_post_image.py <campaign_id> <post_nr>
  venv/bin/python3 regen_post_image.py <campaign_id> <post_nr> "ohne Text im Bild, fotorealistisch"

Beispiel:
  venv/bin/python3 regen_post_image.py newsletter_gewerbe_2026-03-19_20260319_121917 3
"""

import sys
import os
import json
import subprocess
import yaml

from social.photo_generator import generate_photo, is_available
from social.brand_config import load_brand


CAMPAIGNS_FOLDER = os.getenv("CAMPAIGNS_FOLDER", "campaigns")


def main():
    if len(sys.argv) < 3:
        print("Verwendung: venv/bin/python3 regen_post_image.py <campaign_id> <post_nr> [Anweisung]")
        print("\nBeispiel:")
        print("  venv/bin/python3 regen_post_image.py newsletter_gewerbe_2026-03-19_20260319_121917 3")
        sys.exit(1)

    campaign_id = sys.argv[1]
    post_nr = int(sys.argv[2])
    initial_comment = ' '.join(sys.argv[3:]) if len(sys.argv) > 3 else ''

    # Campaign laden
    campaign_dir = os.path.join(CAMPAIGNS_FOLDER, campaign_id)
    if not os.path.isdir(campaign_dir):
        print(f"Fehler: Campaign-Ordner nicht gefunden: {campaign_dir}")
        sys.exit(1)

    strategy_file = os.path.join(campaign_dir, "strategy.yaml")
    if not os.path.exists(strategy_file):
        print(f"Fehler: strategy.yaml nicht gefunden in {campaign_dir}")
        sys.exit(1)

    with open(strategy_file, "r", encoding="utf-8") as f:
        strategy = yaml.safe_load(f)

    posts = strategy.get("posts", [])

    # Post finden (post_nr ist 1-basiert in der Anzeige, im output_dir steht post_XX)
    post = None
    post_dir = None
    for p in posts:
        out = p.get("output_dir", "")
        # Matche auf post_03, post_3, etc.
        if f"post_{post_nr:02d}" in out or f"post_{post_nr}" in out:
            if p.get("type") == "single_image":
                post = p
                post_dir = os.path.join(campaign_dir, out)
                break

    if not post:
        print(f"Fehler: Kein Single-Image Post Nr. {post_nr} gefunden.")
        print("\nVerfuegbare Single-Image Posts:")
        for i, p in enumerate(posts):
            if p.get("type") == "single_image":
                print(f"  {p.get('output_dir', '?')}: {p.get('topic_angle', '?')[:60]}")
        sys.exit(1)

    topic = post.get("topic_angle", "")
    platform = post.get("platform", "linkedin")
    brand_id = post.get("brand", "default_linkedin")

    print(f"\n{'='*60}")
    print(f"  Kampagne:  {campaign_id}")
    print(f"  Post:      {post.get('output_dir', '?')}")
    print(f"  Thema:     {topic}")
    print(f"  Plattform: {platform}")
    print(f"  Brand:     {brand_id}")

    # Aktuelles Bild zeigen
    current_image = os.path.join(post_dir, "image.png")
    if os.path.exists(current_image):
        size_kb = os.path.getsize(current_image) // 1024
        print(f"  Bild:      {current_image} ({size_kb} KB)")
        print("\n  Oeffne aktuelles Bild...")
        subprocess.run(['open', current_image], check=False)
    else:
        print(f"  Bild:      (noch keins vorhanden)")

    # Artikeltext als Kontext laden (aus source_file)
    source_file = post.get("source_file", "")
    article_text = ""
    if source_file and os.path.exists(source_file):
        with open(source_file, "r", encoding="utf-8") as f:
            article_text = f.read()[:2000]

    # Caption als zusaetzlichen Kontext
    caption_file = os.path.join(post_dir, "caption.txt")
    caption_text = ""
    if os.path.exists(caption_file):
        with open(caption_file, "r", encoding="utf-8") as f:
            caption_text = f.read()[:1000]

    # image_suggestion aus content.json
    content_file = os.path.join(post_dir, "single_image_content.json")
    image_suggestion = ""
    if os.path.exists(content_file):
        with open(content_file, "r", encoding="utf-8") as f:
            content = json.load(f)
            image_suggestion = content.get("image_suggestion", "")

    if image_suggestion:
        print(f"  Bild-Idee: {image_suggestion[:80]}")

    print(f"{'='*60}")

    if not is_available():
        print("\nFehler: Imagen 3 nicht verfuegbar (GOOGLE_AI_API_KEY fehlt)")
        sys.exit(1)

    # Generierungs-Loop
    custom_prompt = initial_comment
    image_path = os.path.join(post_dir, "image.png")

    while True:
        # Prompt zusammenbauen
        base_prompt = image_suggestion or topic
        if article_text:
            context = f"Kontext: {article_text[:500]}"
        elif caption_text:
            context = f"Kontext: {caption_text[:500]}"
        else:
            context = ""

        if custom_prompt:
            full_prompt = f"{base_prompt}. {custom_prompt}"
            if context:
                full_prompt = f"{full_prompt}. {context}"
            print(f"\n  Prompt: {base_prompt[:50]}... + {custom_prompt}")
        else:
            full_prompt = base_prompt
            if context:
                full_prompt = f"{full_prompt}. {context}"
            print(f"\n  Prompt: {base_prompt[:80]}")

        print("  Generiere Bild...")
        try:
            generate_photo(full_prompt, image_path, size="portrait")
            size_kb = os.path.getsize(image_path) // 1024
            print(f"  Bild generiert ({size_kb} KB)")
        except Exception as e:
            print(f"  Fehler: {e}")
            retry = input("  Nochmal versuchen? (j/n): ").strip().lower()
            if retry in ('j', 'ja'):
                continue
            else:
                sys.exit(1)

        # Vorschau
        subprocess.run(['open', image_path], check=False)

        # Feedback
        print()
        print('  Optionen:')
        print('    "ok"       -> Bild akzeptieren')
        print('    "neu"      -> Nochmal mit gleichem Prompt')
        print('    "abbruch"  -> Abbrechen (altes Bild wiederherstellen)')
        print('    <Text>     -> Neuer/ergaenzter Prompt')
        print()

        feedback = input("  Feedback: ").strip()

        if feedback.lower() in ('ok', 'ja', 'j', 'yes'):
            print(f"\n  Bild akzeptiert: {image_path}")
            # Strategy status updaten
            post["status"] = "generated"
            with open(strategy_file, "w", encoding="utf-8") as f:
                yaml.dump(strategy, f, default_flow_style=False, allow_unicode=True)
            print("  Strategy aktualisiert.")
            break
        elif feedback.lower() in ('abbruch', 'abort', 'q', 'quit'):
            print("  Abgebrochen.")
            sys.exit(0)
        elif feedback.lower() in ('neu', 'new', 'nochmal'):
            continue
        else:
            # Feedback als neuer/ergaenzter Prompt
            custom_prompt = feedback

    print("\nFertig!")


if __name__ == "__main__":
    main()
