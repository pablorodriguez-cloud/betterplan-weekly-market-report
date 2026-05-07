"""
Generador del informe semanal CON DATOS PARCHADOS.

Mientras el dashboard no esté listo, este script combina:
  - Datos automáticos de Yahoo Finance (índices, commodities, FX)
  - Datos manuales de un YAML (IPSA, tasas BCCh, noticias, destacado, imágenes)
  - Bonos Corp UF y UF del Excel legacy

Uso:
    python -m scripts.generar_semanal

Lee la configuración de scripts/semana.yaml.
"""
from __future__ import annotations
from datetime import date, datetime
from pathlib import Path
import sys
import csv
import base64
import mimetypes

import pandas as pd
import yaml

from src.config import INSTRUMENTS, OUTPUTS_DIR, ROOT
from src.data import yahoo, excel_legacy
from src.compute.returns import compute_all
from src.render.charts import make_minibars, make_linechart
from src.render.template import render_html
from src.render.pdf import html_to_pdf


# ---------- Helpers ----------

def parse_es_number(s: str) -> float:
    """Convierte '11.173,51' (formato español) -> 11173.51"""
    return float(s.replace(".", "").replace(",", "."))


def img_to_data_uri(rel_or_abs_path: str | None) -> str | None:
    """
    Lee una imagen del disco y la codifica como data URI base64
    para inyectarla inline en el HTML. Retorna None si la ruta es None
    o si el archivo no existe (el template usa fallback).
    """
    if not rel_or_abs_path:
        return None
    p = Path(rel_or_abs_path)
    if not p.is_absolute():
        p = ROOT / p
    if not p.exists():
        print(f"   AVISO: imagen no encontrada en {p}")
        return None
    mime = mimetypes.guess_type(p.name)[0] or "image/png"
    data = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def load_ipsa_csv(path: Path) -> pd.Series:
    """
    Lee el CSV de Investing.com con histórico del IPSA.

    Investing exporta en distintos formatos según el idioma de la sesión:
      - Español: columnas "Fecha","Último", fecha DD.MM.AAAA, número 10.871,28
      - Inglés:  columnas "Date","Price",   fecha MM/DD/YYYY,  número 10,871.28

    El cargador detecta automáticamente el formato.
    """
    rows: list[tuple[date, float]] = []
    with open(path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        # Detectar variante por nombres de columnas
        cols = reader.fieldnames or []
        if "Fecha" in cols and "Último" in cols:
            date_col, price_col, fmt, lang = "Fecha", "Último", "%d.%m.%Y", "es"
        elif "Date" in cols and "Price" in cols:
            date_col, price_col, fmt, lang = "Date", "Price", "%m/%d/%Y", "en"
        else:
            raise ValueError(
                f"CSV con columnas inesperadas: {cols}. "
                "Esperado 'Fecha'/'Último' (español) o 'Date'/'Price' (inglés)."
            )

        for row in reader:
            d = datetime.strptime(row[date_col], fmt).date()
            raw = row[price_col].strip().strip('"')
            if lang == "es":
                # 10.871,28 -> 10871.28 (punto miles, coma decimal)
                v = float(raw.replace(".", "").replace(",", "."))
            else:
                # 10,871.28 -> 10871.28 (coma miles, punto decimal)
                v = float(raw.replace(",", ""))
            rows.append((d, v))

    rows.sort(key=lambda x: x[0])
    if not rows:
        return pd.Series(dtype=float)
    idx, vals = zip(*rows)
    s = pd.Series(vals, index=list(idx), name="ipsa", dtype=float)
    return s


def build_rate_series(actual_value: float, fecha_actual: date,
                      fin_2025: float, fin_2024: float, fin_2023: float) -> pd.Series:
    """
    Construye una serie sintética de tasas con 4 puntos clave.
    Suficiente porque para tasas solo se reporta nivel actual + niveles fin de año.
    """
    points = {
        date(2023, 12, 31): fin_2023,
        date(2024, 12, 31): fin_2024,
        date(2025, 12, 31): fin_2025,
        fecha_actual: actual_value,
    }
    idx = sorted(points.keys())
    vals = [points[d] for d in idx]
    return pd.Series(vals, index=idx, dtype=float)


# ---------- Pipeline parchado ----------

def run():
    # 1. Cargar config
    cfg_path = ROOT / "scripts" / "semana.yaml"
    print(f"Leyendo configuración: {cfg_path}")
    with open(cfg_path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    cutoff = date.fromisoformat(cfg["fecha_cierre"])
    print(f"Fecha de cierre: {cutoff.isoformat()}\n")

    # 2. Yahoo Finance — descarga normal
    print(">> Yahoo Finance...")
    series = yahoo.fetch_all(end=cutoff)

    # 3. Banco Central de Chile (UF, BCU 10y, Depósitos 90d)
    print("\n>> Banco Central de Chile...")
    from src.data import bcch
    bcch_disponible = True
    try:
        series.update(bcch.fetch_all(end=cutoff))
    except Exception as e:
        bcch_disponible = False
        print(f"   AVISO: BCCh no disponible ({e})")

    # UF como serie auxiliar (la usa el gráfico de líneas y mini-barras)
    uf_series = pd.Series(dtype=float)
    if bcch_disponible:
        try:
            uf_series = bcch.fetch_uf(end=cutoff)
            print(f"   uf (BCCh): {len(uf_series)} obs")
        except Exception as e:
            print(f"   AVISO: UF BCCh falló ({e})")

    # 4. Bonos Corp UF + fallbacks del Excel legacy
    print("\n>> Excel legacy (Bonos Corp UF + fallbacks)...")
    try:
        series["bcorpuf"] = excel_legacy.read_any("bcorpuf")
        print(f"   bcorpuf: {len(series['bcorpuf'])} obs")
    except Exception as e:
        print(f"   AVISO: bcorpuf no disponible ({e})")

    # Fallback de UF si el BCCh no la entregó
    if uf_series.empty:
        try:
            uf_series = excel_legacy.read_any("uf")
            print(f"   uf (fallback Excel): {len(uf_series)} obs")
        except Exception:
            print("   AVISO: UF no disponible en Excel tampoco")

    # 5. IPSA — combina histórico del Excel + datos recientes del CSV de Investing
    print("\n>> IPSA (Excel histórico + CSV reciente)...")
    ipsa_path = ROOT / cfg["ipsa"]["csv_path"]
    ipsa_csv = load_ipsa_csv(ipsa_path)
    print(f"   CSV: {len(ipsa_csv)} obs, "
          f"rango {ipsa_csv.index.min()} → {ipsa_csv.index.max()}")

    try:
        ipsa_legacy = excel_legacy.read_any("ipsa")
        print(f"   Excel histórico: {len(ipsa_legacy)} obs, "
              f"rango {ipsa_legacy.index.min()} → {ipsa_legacy.index.max()}")
        # Combinar: el CSV manda donde haya solapamiento (datos más recientes
        # de Investing son la fuente "oficial" del informe).
        # combine_first toma el otro si la primera tiene NaN o no existe el índice.
        ipsa_combined = ipsa_csv.combine_first(ipsa_legacy)
        ipsa_combined = ipsa_combined.sort_index()
        ipsa_combined.name = "ipsa"
        series["ipsa"] = ipsa_combined
        print(f"   COMBINADO: {len(ipsa_combined)} obs, "
              f"rango {ipsa_combined.index.min()} → {ipsa_combined.index.max()}")
    except Exception as e:
        print(f"   AVISO: histórico del Excel no disponible ({e}). "
              f"Usando solo el CSV.")
        series["ipsa"] = ipsa_csv

    # 6. Fallback YAML para tasas BCCh — solo si el BCCh falló
    tasas_fallback = cfg.get("tasas_fallback", {})
    for key in ("bcu10", "dep90"):
        if key not in series or series[key].empty:
            if key in tasas_fallback:
                cfg_t = tasas_fallback[key]
                series[key] = build_rate_series(
                    actual_value=cfg_t["actual"],
                    fecha_actual=date.fromisoformat(cfg_t["fecha_actual"]),
                    fin_2025=cfg_t["fin_2025"],
                    fin_2024=cfg_t["fin_2024"],
                    fin_2023=cfg_t["fin_2023"],
                )
                print(f"   FALLBACK {key}: actual={cfg_t['actual']}% (desde YAML)")
            else:
                print(f"   AVISO: {key} sin datos y sin fallback en YAML")

    # 6. Calcular retornos
    print("\n>> Calculando retornos...")
    rows = compute_all(INSTRUMENTS, series, cutoff)

    # 7. Generar charts
    print(">> Generando gráficos...")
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
        if r is None or r.value != r.value or all(
            v is None for v in (r.week, r.month, r.ytd, r.year)
        ):
            panels.append((label, None))
        else:
            panels.append((label, [
                r.week or 0, r.month or 0, r.ytd or 0, r.year or 0
            ]))

    # UF panel - calculamos retornos manualmente desde la serie del Excel
    uf_panel = None
    if not uf_series.empty:
        from src.compute.returns import compute_returns
        from src.config import Instrument
        uf_inst = Instrument("uf", "UF", "excel_legacy", "UF", "CLP", "fx", 2)
        uf_row = compute_returns(uf_inst, uf_series, cutoff)
        if any(v is not None for v in (uf_row.week, uf_row.month, uf_row.ytd, uf_row.year)):
            uf_panel = [
                uf_row.week or 0, uf_row.month or 0,
                uf_row.ytd or 0, uf_row.year or 0,
            ]
    panels.append(("UF", uf_panel))

    minicharts_svg = make_minibars(panels)

    # Línea: UF + IPSA + S&P 500
    line_series = {}
    if not uf_series.empty:
        line_series["uf"] = uf_series
    if "ipsa" in series and not series["ipsa"].empty:
        line_series["ipsa"] = series["ipsa"]
    if "sp500" in series and not series["sp500"].empty:
        line_series["sp500"] = series["sp500"]

    linechart_svg = make_linechart(
        series=line_series,
        labels={"uf": "UF", "ipsa": "IPSA", "sp500": "S&P 500"},
    )

    # 8. Render HTML/PDF
    print(">> Cargando imágenes...")
    # Destacado
    destacado = dict(cfg["destacado"])
    destacado["imagen_data"] = img_to_data_uri(destacado.get("imagen"))
    if destacado["imagen_data"]:
        print(f"   destacado: {destacado.get('imagen')}")

    # Cierre (imágenes + logo + cita)
    cierre = dict(cfg.get("cierre", {}))
    cierre["logo_data"] = img_to_data_uri(cierre.get("logo"))
    cierre["video_imagen_data"] = img_to_data_uri(cierre.get("video_imagen"))
    cierre["referidos_imagen_data"] = img_to_data_uri(cierre.get("referidos_imagen"))
    # referidos_quote pasa tal cual (string)
    if cierre["logo_data"]:
        print(f"   logo: {cierre.get('logo')}")
    if cierre["video_imagen_data"]:
        print(f"   video: {cierre.get('video_imagen')}")
    if cierre["referidos_imagen_data"]:
        print(f"   referidos: {cierre.get('referidos_imagen')}")
    elif cierre.get("referidos_quote"):
        print(f"   referidos: cita tipográfica")

    print(">> Renderizando HTML + PDF...")
    html = render_html(
        cutoff=cutoff,
        rows=rows,
        minicharts_svg=minicharts_svg,
        linechart_svg=linechart_svg,
        noticias_nacional=cfg["noticias_nacional"],
        noticias_internacional=cfg["noticias_internacional"],
        destacado=destacado,
        cierre=cierre if cierre else None,
        lectura_semana=cfg["lectura_semana"],
    )

    fname = f"Informe_Semanal_{cutoff.strftime('%Y%m%d')}"
    html_path = OUTPUTS_DIR / f"{fname}.html"
    pdf_path  = OUTPUTS_DIR / f"{fname}.pdf"
    html_path.write_text(html, encoding="utf-8")
    html_to_pdf(html, pdf_path)

    print(f"\n{'='*72}")
    print(f"Listo.")
    print(f"  HTML: {html_path}")
    print(f"  PDF:  {pdf_path}")
    print(f"{'='*72}\n")


if __name__ == "__main__":
    run()
