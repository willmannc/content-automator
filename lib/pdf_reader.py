"""PDF-Leser und Content-Extraktion fuer Versicherungs-PDFs."""

import os

try:
    from PyPDF2 import PdfReader
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False


class PDFReader:
    """Liest PDFs und extrahiert den Text."""

    def __init__(self):
        if not PDF_AVAILABLE:
            raise ImportError(
                "PyPDF2 muss installiert sein: pip install PyPDF2"
            )

    def read_pdf(self, file_path):
        """Liest den gesamten Text aus einer PDF-Datei.

        Returns:
            str: Extrahierter Text
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"PDF nicht gefunden: {file_path}")

        reader = PdfReader(file_path)
        text_parts = []

        for i, page in enumerate(reader.pages):
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text.strip())

        full_text = '\n\n'.join(text_parts)
        print(f"  PDF gelesen: {os.path.basename(file_path)} ({len(reader.pages)} Seiten, {len(full_text)} Zeichen)")
        return full_text

    def read_pdf_pages(self, file_path):
        """Liest eine PDF seitenweise.

        Returns:
            list[str]: Liste von Texten pro Seite
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"PDF nicht gefunden: {file_path}")

        reader = PdfReader(file_path)
        pages = []

        for page in reader.pages:
            page_text = page.extract_text()
            pages.append(page_text.strip() if page_text else '')

        return pages
