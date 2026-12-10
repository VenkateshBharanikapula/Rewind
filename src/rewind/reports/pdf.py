"""PDF export through Qt's QTextDocument (requires the optional PySide6 dependency)."""
from __future__ import annotations

from pathlib import Path


def html_to_pdf(html: str, path: Path) -> None:
    try:
        from PySide6.QtCore import QMarginsF
        from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("PDF export needs PySide6 (pip install PySide6)") from exc
    writer = QPdfWriter(str(path))
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Millimeter)
    doc = QTextDocument()
    doc.setHtml(html)
    doc.print_(writer)
