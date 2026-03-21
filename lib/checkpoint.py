"""Checkpoint-System fuer Workflow-Fortschritt (Resume bei Abbruch)."""

import os
import json

from .constants import OUTPUT_DIR
from .ui import info


def save_checkpoint(slug, state):
    """Speichert den aktuellen Fortschritt als JSON."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, f"{slug}-checkpoint.json")
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
    info(f"  Checkpoint gespeichert (Schritt {state.get('completed_step', '?')})")


def load_checkpoint(slug):
    """Laedt gespeicherten Fortschritt."""
    path = os.path.join(OUTPUT_DIR, f"{slug}-checkpoint.json")
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return None


def delete_checkpoint(slug):
    """Loescht den Checkpoint nach erfolgreicher Fertigstellung."""
    path = os.path.join(OUTPUT_DIR, f"{slug}-checkpoint.json")
    if os.path.exists(path):
        os.remove(path)
        info("  Checkpoint geloescht.")
