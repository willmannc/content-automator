"""
Asset-Reader - Liest Benutzer-Dokumente aus dem Kampagnen-Asset-Ordner.

Unterstützte Formate: TXT, MD, DOCX, PDF, RTF
"""

import os


# Limits für Token-Verbrauch
MAX_CHARS_PER_FILE = 20_000
MAX_TOTAL_CHARS = 100_000

SUPPORTED_EXTENSIONS = {".txt", ".md", ".docx", ".pdf", ".rtf"}


class AssetReader:
    """Liest alle unterstützten Dokumente aus einem Ordner."""

    def read_all(self, folder_path: str) -> list:
        """
        Liest alle unterstützten Dateien aus dem Ordner.

        Returns:
            Liste von Dicts: [{"filename": str, "text": str, "chars": int, "truncated": bool}]
        """
        results = []
        total_chars = 0

        if not os.path.isdir(folder_path):
            return results

        for filename in sorted(os.listdir(folder_path)):
            ext = os.path.splitext(filename)[1].lower()
            filepath = os.path.join(folder_path, filename)

            if ext not in SUPPORTED_EXTENSIONS:
                # .gdoc-Warnung
                if ext == ".gdoc":
                    results.append({
                        "filename": filename,
                        "text": "",
                        "chars": 0,
                        "truncated": False,
                        "warning": "Google-Docs-Verknüpfung - bitte als DOCX exportieren",
                    })
                continue

            if not os.path.isfile(filepath):
                continue

            if total_chars >= MAX_TOTAL_CHARS:
                results.append({
                    "filename": filename,
                    "text": "",
                    "chars": 0,
                    "truncated": True,
                    "warning": "Gesamtlimit erreicht - Datei übersprungen",
                })
                continue

            try:
                text = self._read_file(filepath, ext)
                if text:
                    truncated = len(text) > MAX_CHARS_PER_FILE
                    text = text[:MAX_CHARS_PER_FILE]
                    results.append({
                        "filename": filename,
                        "text": text,
                        "chars": len(text),
                        "truncated": truncated,
                    })
                    total_chars += len(text)
            except Exception as e:
                results.append({
                    "filename": filename,
                    "text": "",
                    "chars": 0,
                    "truncated": False,
                    "warning": f"Lesefehler: {e}",
                })

        return results

    def read_summary(self, folder_path: str) -> str:
        """Liest alle Assets und gibt eine zusammengefasste Textversion zurück."""
        assets = self.read_all(folder_path)
        parts = []

        for asset in assets:
            if asset.get("warning"):
                parts.append(f"[{asset['filename']}]: {asset['warning']}")
            elif asset["text"]:
                parts.append(
                    f"--- Dokument: {asset['filename']} ({asset['chars']} Zeichen) ---\n"
                    f"{asset['text']}\n"
                )

        return "\n\n".join(parts)

    def _read_file(self, path: str, ext: str) -> str:
        """Liest eine einzelne Datei basierend auf dem Format."""
        if ext in (".txt", ".md"):
            return self._read_text(path)
        elif ext == ".docx":
            return self._read_docx(path)
        elif ext == ".pdf":
            return self._read_pdf(path)
        elif ext == ".rtf":
            return self._read_rtf(path)
        return None

    def _read_text(self, path: str) -> str:
        """Liest eine Textdatei."""
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    def _read_docx(self, path: str) -> str:
        """Liest eine DOCX-Datei via python-docx."""
        try:
            import docx
        except ImportError:
            raise ImportError(
                "python-docx nicht installiert. "
                "Bitte: pip install python-docx"
            )

        doc = docx.Document(path)
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n".join(paragraphs)

    def _read_pdf(self, path: str) -> str:
        """Liest eine PDF-Datei via pypdf (Nachfolger von PyPDF2)."""
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ImportError(
                "pypdf nicht installiert. "
                "Bitte: pip install pypdf"
            )

        reader = PdfReader(path)
        pages = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                pages.append(text)
        return "\n\n".join(pages)

    def _read_rtf(self, path: str) -> str:
        """Liest eine RTF-Datei (einfache Textextraktion)."""
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()

        # Einfache RTF-zu-Text-Konvertierung
        # Entfernt RTF-Steuerzeichen
        import re
        # RTF-Header und Gruppen entfernen
        text = re.sub(r'\\[a-z]+\d*\s?', ' ', content)
        text = re.sub(r'[{}]', '', text)
        text = re.sub(r'\\\'[0-9a-f]{2}', '', text)
        # Mehrfache Leerzeichen bereinigen
        text = re.sub(r' +', ' ', text)
        text = re.sub(r'\n\s*\n', '\n\n', text)
        return text.strip()
