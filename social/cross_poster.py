"""
Cross-Poster - Postet Reels/Videos auf mehrere Plattformen.

Unterstützte Plattformen:
- YouTube Shorts
- TikTok (Video + Photo Carousel)

Konvertiert Carousel-Slides automatisch zu Video wenn nötig.
"""

import os


class CrossPoster:
    """Postet Videos/Reels auf mehrere Plattformen gleichzeitig."""

    def cross_post_reel(self, post_dir: str,
                        platforms: list = None,
                        caption: str = "") -> dict:
        """
        Postet ein Video/Reel auf mehrere Plattformen.

        Args:
            post_dir: Pfad zum Post-Ordner
            platforms: Liste der Plattformen
                       (default: ["youtube_shorts", "tiktok"])
            caption: Optionale Caption (sonst aus caption.txt)

        Returns:
            Dict mit Ergebnissen pro Plattform
        """
        if platforms is None:
            platforms = ["youtube_shorts", "tiktok"]

        # Caption laden wenn nicht angegeben
        if not caption:
            caption_file = os.path.join(post_dir, "caption.txt")
            if os.path.exists(caption_file):
                with open(caption_file, "r", encoding="utf-8") as f:
                    caption = f.read().strip()

        # Video sicherstellen (reel.mp4 hat Vorrang vor carousel_video.mp4)
        video_path = os.path.join(post_dir, "reel.mp4")
        if not os.path.exists(video_path):
            video_path = os.path.join(post_dir, "carousel_video.mp4")
        if not os.path.exists(video_path):
            from video_converter import VideoConverter
            converter = VideoConverter()
            try:
                video_path = converter.carousel_dir_to_video(post_dir)
            except Exception as e:
                return {"error": f"Video-Konvertierung fehlgeschlagen: {e}"}

        results = {}

        for platform in platforms:
            print(f"\n  Cross-Post auf {platform}...")

            try:
                if platform == "youtube_shorts":
                    result = self._post_youtube_short(post_dir, video_path)
                    results["youtube_shorts"] = result
                    print(f"  ✅ YouTube Short gepostet!")

                elif platform == "tiktok":
                    result = self._post_tiktok(post_dir, caption)
                    results["tiktok"] = result
                    print(f"  ✅ TikTok gepostet!")

                else:
                    print(f"  ⚠️  Unbekannte Plattform: {platform}")

            except Exception as e:
                results[platform] = {"success": False, "error": str(e)}
                print(f"  ❌ {platform} fehlgeschlagen: {e}")

        return results

    def _post_youtube_short(self, post_dir: str,
                             video_path: str) -> dict:
        """Postet auf YouTube Shorts."""
        from youtube_auth import check_token
        if not check_token():
            raise RuntimeError("YouTube nicht verbunden.")

        from youtube_publisher import YouTubePublisher
        publisher = YouTubePublisher()
        return publisher.publish_campaign_reel(post_dir)

    def _post_tiktok(self, post_dir: str, caption: str) -> dict:
        """Postet auf TikTok (Video + optional Photo Carousel)."""
        from tiktok_auth import check_token
        if not check_token():
            raise RuntimeError("TikTok nicht verbunden.")

        from tiktok_publisher import TikTokPublisher
        publisher = TikTokPublisher()
        return publisher.publish_campaign_post(post_dir, "carousel")
