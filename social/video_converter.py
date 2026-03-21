"""
Video-Converter - Konvertiert Carousel-Slides (PNGs) zu Video (MP4).

Nutzt moviepy für die Erstellung von 9:16-Videos aus Bild-Slides.
Voraussetzung: ffmpeg muss installiert sein (brew install ffmpeg).
"""

import os
import glob


class VideoConverter:
    """Konvertiert Bild-Slides zu MP4-Videos."""

    def slides_to_video(
        self,
        slide_paths: list,
        output_path: str,
        slide_duration: float = 4.0,
        transition: float = 0.5,
        fps: int = 30,
        resolution: tuple = (1080, 1920),
    ) -> str:
        """
        Konvertiert eine Liste von Bild-Slides zu einem MP4-Video.

        Args:
            slide_paths: Liste der Bild-Pfade (in Reihenfolge)
            output_path: Pfad für die Ausgabe-Datei (.mp4)
            slide_duration: Anzeigedauer pro Slide in Sekunden
            transition: Dauer der Überblendung in Sekunden
            fps: Frames pro Sekunde
            resolution: (Breite, Höhe) des Videos

        Returns:
            Pfad zur erstellten MP4-Datei
        """
        try:
            from moviepy import (
                ImageClip,
                concatenate_videoclips,
                CompositeVideoClip,
                vfx,
            )
        except ImportError:
            raise RuntimeError(
                "moviepy ist nicht installiert. "
                "Installiere es mit: pip install moviepy\n"
                "Außerdem wird ffmpeg benötigt: brew install ffmpeg"
            )

        if not slide_paths:
            raise ValueError("Keine Slides zum Konvertieren angegeben.")

        width, height = resolution
        clips = []

        for i, path in enumerate(slide_paths):
            if not os.path.exists(path):
                print(f"  ⚠️  Slide nicht gefunden: {path}")
                continue

            clip = ImageClip(path, duration=slide_duration).resized((width, height))

            # Einblendung für alle Slides außer dem ersten
            if i > 0 and transition > 0:
                clip = clip.with_effects([vfx.CrossFadeIn(transition)])

            clips.append(clip)

        if not clips:
            raise ValueError("Keine gültigen Slides gefunden.")

        # Clips zusammenfügen mit Überblendungen
        if len(clips) > 1 and transition > 0:
            video = concatenate_videoclips(
                clips, method="compose",
                padding=-transition
            )
        else:
            video = concatenate_videoclips(clips)

        # Sicherstellen, dass der Ausgabe-Ordner existiert
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

        # Video schreiben
        print(f"  Rendere Video ({len(clips)} Slides, "
              f"{video.duration:.1f}s, {width}x{height})...")

        video.write_videofile(
            output_path,
            fps=fps,
            codec="libx264",
            audio=False,
            preset="medium",
            threads=4,
            logger=None,  # Kein moviepy-Output
        )

        # Aufräumen
        video.close()
        for clip in clips:
            clip.close()

        file_size = os.path.getsize(output_path) / (1024 * 1024)
        print(f"  Video erstellt: {output_path} ({file_size:.1f} MB)")

        return output_path

    def carousel_dir_to_video(
        self,
        post_dir: str,
        output_name: str = "carousel_video.mp4",
        **kwargs,
    ) -> str:
        """
        Konvertiert alle numerierten PNGs in einem Post-Ordner zu einem Video.

        Sucht nach Dateien wie 1.png, 2.png, 3.png, ... und erstellt
        daraus ein Video in der richtigen Reihenfolge.

        Args:
            post_dir: Pfad zum Post-Ordner mit den Slide-PNGs
            output_name: Name der Ausgabe-Datei
            **kwargs: Weitere Parameter für slides_to_video()

        Returns:
            Pfad zur erstellten MP4-Datei
        """
        # Nummerierte PNGs finden und sortieren
        slide_paths = sorted(
            glob.glob(os.path.join(post_dir, "[0-9]*.png")),
            key=lambda p: int(
                os.path.splitext(os.path.basename(p))[0].split("_")[0]
            ),
        )

        if not slide_paths:
            # Fallback: Alle PNGs alphabetisch
            slide_paths = sorted(
                glob.glob(os.path.join(post_dir, "*.png"))
            )

        if not slide_paths:
            raise FileNotFoundError(
                f"Keine PNG-Slides gefunden in: {post_dir}"
            )

        print(f"  Gefunden: {len(slide_paths)} Slides in {post_dir}")

        output_path = os.path.join(post_dir, output_name)
        return self.slides_to_video(slide_paths, output_path, **kwargs)
