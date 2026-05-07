"""
Pipeline end-to-end: descarga datos, calcula retornos, genera HTML+PDF.

Uso desde CLI:
    python -m src.pipeline --fecha 2026-04-24

Uso desde código:
    from src.pipeline import run
    pdf_path = run(cutoff=date(2026, 4, 24), noticias_nacional=[...], ...)

NOTA: las noticias y el destacado son inputs externos. En la versión final
los proveerá el dashboard Streamlit. Aquí, si no se pasan, se usa un
placeholder mínimo para que el pipeline corra de extremo a extremo.
"""
from __future__ import annotations
import argparse
from datetime import date
from pathlib import Path

from src.config import INSTRUMENTS, OUTPUTS_DIR, get
from src.data import yahoo, bcch, excel_legacy
from src.compute.returns import compute_all
from src.render.charts import make_minibars, make_linechart
from src.render.template import render_html, fmt_pct
from src.render.pdf import html_to_pdf


def collect_series(cutoff: date) -> dict:
    """Reúne todas las series de todas las fuentes."""
    print(">> Yahoo Finance...")
    series = yahoo.fetch_all(end=cutoff)

    print("\n>> Banco Central de Chile...")
    try:
        series.update(bcch.fetch_all(end=cutoff))
    except Exception as e:
        print(f"   AVISO: BCCh no disponible ({e})")

    print("\n>> Excel legacy (Singular en stand-by, Bonos Corp UF)...")
    try:
        series["bcorpuf"] = excel_legacy.read_any("bcorpuf")
    except Exception as e:
        print(f"   AVISO: Excel legacy no disponible ({e})")

    return series


def build_charts(series: dict, rows: list, cutoff: date) -> tuple[str, str]:
    """Genera los SVG de los charts."""
    by_key = {r.key: r for r in rows}

    panels = []
    for key, label in [
        ("sp500",     "S&P 500"),
        ("nasdaq",    "Nasdaq 100"),
        ("eurostoxx", "Euro Stoxx 50"),
        ("ipsa",      "IPSA"),
        ("usdclp",    "USD/CLP"),
    ]:
        r = by_key.get(key)
        # Si no hay row o todos los retornos son None, pasar None (chart muestra "Sin datos")
        if r is None or r.value != r.value or all(
            v is None for v in (r.week, r.month, r.ytd, r.year)
        ):
            panels.append((label, None))
        else:
            vals = [
                r.week if r.week is not None else 0,
                r.month if r.month is not None else 0,
                r.ytd if r.ytd is not None else 0,
                r.year if r.year is not None else 0,
            ]
            panels.append((label, vals))

    # UF: calcular retornos pct desde la serie auxiliar
    uf_panel = None
    try:
        uf_series = bcch.fetch_uf(end=cutoff)
        if uf_series is not None and not uf_series.empty:
            from src.compute.returns import compute_returns
            from src.config import Instrument
            uf_inst = Instrument("uf", "UF", "bcch", "F073.UFF.PRE.Z.D", "CLP", "fx", 2)
            uf_row = compute_returns(uf_inst, uf_series, cutoff)
            if any(v is not None for v in (uf_row.week, uf_row.month, uf_row.ytd, uf_row.year)):
                uf_panel = [
                    uf_row.week or 0, uf_row.month or 0,
                    uf_row.ytd or 0, uf_row.year or 0,
                ]
    except Exception:
        pass
    panels.append(("UF", uf_panel))

    minicharts_svg = make_minibars(panels)

    # Line chart: UF, IPSA, S&P 500
    line_series = {}
    try:
        uf_series = bcch.fetch_uf(end=cutoff)
        if uf_series is not None and not uf_series.empty:
            line_series["uf"] = uf_series
    except Exception:
        pass
    if "ipsa" in series and not series["ipsa"].empty:
        line_series["ipsa"] = series["ipsa"]
    if "sp500" in series and not series["sp500"].empty:
        line_series["sp500"] = series["sp500"]

    linechart_svg = make_linechart(
        series=line_series,
        labels={"uf": "UF", "ipsa": "IPSA", "sp500": "S&P 500"},
    )

    return minicharts_svg, linechart_svg


# ---------- Placeholders para inputs editoriales ----------
PLACEHOLDER_NOTICIAS_NACIONAL = [
    {"titular": "[Pendiente] Noticia nacional 1.", "cuerpo": "Cuerpo de la noticia. En producción esto vendrá del dashboard."},
    {"titular": "[Pendiente] Noticia nacional 2.", "cuerpo": "Cuerpo de la noticia."},
    {"titular": "[Pendiente] Noticia nacional 3.", "cuerpo": "Cuerpo de la noticia."},
]
PLACEHOLDER_NOTICIAS_INTERNACIONAL = [
    {"titular": "[Pendiente] Noticia internacional 1.", "cuerpo": "Cuerpo de la noticia."},
    {"titular": "[Pendiente] Noticia internacional 2.", "cuerpo": "Cuerpo de la noticia."},
    {"titular": "[Pendiente] Noticia internacional 3.", "cuerpo": "Cuerpo de la noticia."},
]
PLACEHOLDER_DESTACADO = {
    "eyebrow": "Destacado · Pendiente",
    "titulo": "[Pendiente] Título del destacado.",
    "deck": "Resumen ejecutivo del destacado de la semana.",
    "imagen_caption": "Caption de la imagen.",
    "takeaways": [
        {"titulo": "Idea clave 1.", "descripcion": "Descripción."},
        {"titulo": "Idea clave 2.", "descripcion": "Descripción."},
        {"titulo": "Idea clave 3.", "descripcion": "Descripción."},
    ],
}


def run(
    cutoff: date,
    noticias_nacional: list[dict] | None = None,
    noticias_internacional: list[dict] | None = None,
    destacado: dict | None = None,
    lectura_semana: str = "",
    output_dir: Path = OUTPUTS_DIR,
) -> tuple[Path, Path]:
    """
    Ejecuta el pipeline completo. Retorna (html_path, pdf_path).
    """
    print(f"\n{'='*72}")
    print(f"Pipeline Informe Semanal — Cierre {cutoff.isoformat()}")
    print(f"{'='*72}\n")

    # 1. Datos
    series = collect_series(cutoff)

    # 2. Cálculo
    print("\n>> Calculando retornos...")
    rows = compute_all(INSTRUMENTS, series, cutoff)

    # 3. Charts
    print(">> Generando gráficos...")
    minicharts_svg, linechart_svg = build_charts(series, rows, cutoff)

    # 4. Render HTML
    print(">> Renderizando HTML...")
    html = render_html(
        cutoff=cutoff,
        rows=rows,
        minicharts_svg=minicharts_svg,
        linechart_svg=linechart_svg,
        noticias_nacional=noticias_nacional or PLACEHOLDER_NOTICIAS_NACIONAL,
        noticias_internacional=noticias_internacional or PLACEHOLDER_NOTICIAS_INTERNACIONAL,
        destacado=destacado or PLACEHOLDER_DESTACADO,
        lectura_semana=lectura_semana or "Semana en curso. Lectura editorial pendiente.",
    )

    # 5. Outputs
    fname = f"Informe_Semanal_{cutoff.strftime('%Y%m%d')}"
    html_path = output_dir / f"{fname}.html"
    pdf_path  = output_dir / f"{fname}.pdf"
    html_path.write_text(html, encoding="utf-8")
    print(f">> HTML: {html_path}")

    print(">> Renderizando PDF...")
    html_to_pdf(html, pdf_path)
    print(f">> PDF:  {pdf_path}")

    print(f"\n{'='*72}")
    print("Listo.")
    print(f"{'='*72}\n")
    return html_path, pdf_path


def main():
    p = argparse.ArgumentParser(description="Genera el Informe Semanal.")
    p.add_argument("--fecha", required=True, help="Fecha de cierre YYYY-MM-DD")
    args = p.parse_args()

    cutoff = date.fromisoformat(args.fecha)
    run(cutoff=cutoff)


if __name__ == "__main__":
    main()
