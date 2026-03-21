"""
Datei-Überwachung - erkennt automatisch neue Videos und Bild-Post-Inputs
und startet den Verarbeitungs-Workflow.
"""

import os
import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from config import WATCH_FOLDER, IMAGE_POSTS_FOLDER

# Video-Dateitypen, die erkannt werden
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".wmv"}

# Bild-Post Input-Dateitypen
IMAGE_POST_EXTENSIONS = {".txt", ".json"}


class VideoHandler(FileSystemEventHandler):
    """Reagiert auf neue Video-Dateien im überwachten Ordner."""

    def __init__(self, callback):
        self.callback = callback

    def on_created(self, event):
        if event.is_directory:
            return

        _, ext = os.path.splitext(event.src_path)
        if ext.lower() in VIDEO_EXTENSIONS:
            time.sleep(2)
            print(f"\n  Neues Video erkannt: {event.src_path}")
            self.callback(event.src_path)


class ImagePostHandler(FileSystemEventHandler):
    """Reagiert auf neue Bild-Post-Eingabedateien."""

    def __init__(self, callback):
        self.callback = callback

    def on_created(self, event):
        if event.is_directory:
            return

        _, ext = os.path.splitext(event.src_path)
        if ext.lower() in IMAGE_POST_EXTENSIONS:
            time.sleep(1)
            print(f"\n  Neuer Bild-Post erkannt: {event.src_path}")
            self.callback(event.src_path)


def start_watching(video_callback, image_callback=None):
    """
    Startet die Überwachung der Ordner.

    Args:
        video_callback: Funktion für neue Videos.
        image_callback: Optionale Funktion für neue Bild-Post-Inputs.
    """
    os.makedirs(WATCH_FOLDER, exist_ok=True)

    observer = Observer()

    # Video-Watcher
    observer.schedule(VideoHandler(video_callback), WATCH_FOLDER, recursive=False)
    print(f"  Überwache Videos:     {os.path.abspath(WATCH_FOLDER)}")

    # Bild-Post-Watcher
    if image_callback:
        os.makedirs(IMAGE_POSTS_FOLDER, exist_ok=True)
        observer.schedule(ImagePostHandler(image_callback), IMAGE_POSTS_FOLDER, recursive=False)
        print(f"  Überwache Bild-Posts: {os.path.abspath(IMAGE_POSTS_FOLDER)}")

    print("  Beende mit Strg+C.\n")

    observer.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        print("\n  Überwachung beendet.")

    observer.join()


# --- Zum Testen ---
if __name__ == "__main__":
    def test_video(path):
        print(f"  Video: {path}")

    def test_image(path):
        print(f"  Bild-Post: {path}")

    start_watching(test_video, test_image)
