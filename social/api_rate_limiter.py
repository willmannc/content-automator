"""
API Rate-Limiter - Verhindert Überschreitung von API-Limits.

Limits:
- Instagram: 200 API-Calls/Stunde, 100 Posts/24h
- TikTok: 6 Requests/Minute pro User
- YouTube: 10.000 Quota-Units/Tag
"""

import time
from collections import deque
from datetime import datetime, timedelta


class RateLimiter:
    """Generischer Rate-Limiter für API-Aufrufe."""

    def __init__(self, max_calls: int, period_seconds: int):
        """
        Args:
            max_calls: Maximale Anzahl Aufrufe im Zeitraum
            period_seconds: Zeitraum in Sekunden
        """
        self.max_calls = max_calls
        self.period = period_seconds
        self.calls = deque()

    def wait_if_needed(self):
        """Blockiert bis ein API-Call erlaubt ist."""
        now = datetime.now()

        # Alte Einträge entfernen
        while self.calls and self.calls[0] < now - timedelta(seconds=self.period):
            self.calls.popleft()

        if len(self.calls) >= self.max_calls:
            oldest = self.calls[0]
            wait_time = (oldest + timedelta(seconds=self.period) - now).total_seconds()
            if wait_time > 0:
                print(f"  Rate-Limit erreicht. Warte {wait_time:.0f} Sekunden...")
                time.sleep(wait_time + 1)

        self.calls.append(datetime.now())

    def record_call(self):
        """Zeichnet einen API-Call auf (ohne zu warten)."""
        self.calls.append(datetime.now())


# Vorkonfigurierte Limiter für verschiedene Plattformen
INSTAGRAM_LIMITER = RateLimiter(max_calls=180, period_seconds=3600)  # 180/h (Puffer)
TIKTOK_LIMITER = RateLimiter(max_calls=5, period_seconds=60)  # 5/min (Puffer)
YOUTUBE_LIMITER = RateLimiter(max_calls=50, period_seconds=86400)  # 50/Tag (konservativ)
