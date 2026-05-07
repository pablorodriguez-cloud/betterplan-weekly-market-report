"""
Conversión de HTML a PDF con WeasyPrint.

WeasyPrint es excelente para impresión y respeta @page rules. Requiere
libcairo y pango instaladas en el sistema (ver README).
"""
from __future__ import annotations
from pathlib import Path
from weasyprint import HTML


def html_to_pdf(html_str: str, output_path: Path | str,
                base_url: str | None = None) -> Path:
    """
    Renderiza HTML (string) a PDF.

    `base_url` es importante si el HTML referencia recursos relativos
    (imágenes, fonts). Para el informe inyectamos los SVG inline, así que
    no es estrictamente necesario, pero lo dejamos disponible.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=html_str, base_url=base_url).write_pdf(str(output_path))
    return output_path
