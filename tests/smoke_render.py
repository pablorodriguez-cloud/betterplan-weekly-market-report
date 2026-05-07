"""
Smoke test del render: usa solo el Excel legacy para generar un PDF de ejemplo,
sin tocar yfinance ni BCCh.

Esto verifica que toda la cadena render funciona: charts, template, PDF.
Los retornos NO van a coincidir con el informe real porque el Excel está
incompleto, pero el formato del PDF debe quedar idéntico al prototipo.
"""
from __future__ import annotations
from datetime import date
import sys

import pandas as pd

from src.config import INSTRUMENTS, get
from src.data import excel_legacy
from src.compute.returns import compute_all, compute_returns, ReturnsRow
from src.render.charts import make_minibars, make_linechart
from src.render.template import render_html
from src.render.pdf import html_to_pdf
from src.config import OUTPUTS_DIR


# Datos hardcoded del informe del 24-04-2026 (para que el PDF salga "real")
HARDCODED = {
    "sp500":     ReturnsRow("sp500",     "S&P 500",       "USD", "index",     7142.74,   0.24,   8.36,  4.35, 29.28),
    "nasdaq":    ReturnsRow("nasdaq",    "Nasdaq 100",    "USD", "index",    27187.40,   1.95,  12.53,  7.69, 39.93),
    "eurostoxx": ReturnsRow("eurostoxx", "Euro Stoxx 50", "EUR", "index",     5881.75,  -2.96,   4.05,  1.42, 14.05),
    "dow":       ReturnsRow("dow",       "Dow Jones",     "USD", "index",    49109.23,  -0.64,   5.82,  2.22, 22.48),
    "ipsa":      ReturnsRow("ipsa",      "IPSA",          "CLP", "index",    11134.26,  -2.59,   6.95,  6.22, 39.32),
    "ust2y":     ReturnsRow("ust2y",     "US Treasury 2-yr",  "USD", "rate",  3.80, None,None,None,None, True, 4.65, 4.25, 4.42),
    "ust10y":    ReturnsRow("ust10y",    "US Treasury 10-yr", "USD", "rate",  4.32, None,None,None,None, True, 4.56, 3.89, 3.87),
    "dep90":     ReturnsRow("dep90",     "Depósitos CLP 90d",  "CLP", "rate", 4.67, None,None,None,None, True, 4.65, 5.16, 8.08),
    "bcorpuf":   ReturnsRow("bcorpuf",   "Bonos Corp UF 2y",   "CLP", "rate", 1.69, None,None,None,None, True, 2.62, 2.64, 3.86),
    "bcu10":     ReturnsRow("bcu10",     "BCU 10y",            "CLP", "rate", 2.20, None,None,None,None, True, 2.31, 2.60, 2.41),
    "cobre":     ReturnsRow("cobre",     "Cobre",        "USD", "commodity",     6.03, -1.31,  9.04,  6.20, 23.28),
    "oro":       ReturnsRow("oro",       "Oro",          "USD", "commodity",  4736.06, -2.92,  3.69,  8.00, 41.47),
    "wti":       ReturnsRow("wti",       "Petróleo WTI", "USD", "commodity",    95.11, 13.58,  5.45, 65.87, 51.13),
    "usdclp":    ReturnsRow("usdclp",    "USD/CLP", "CLP", "fx",  895.51,  1.82, -2.31, -0.61, -4.34),
    "eurclp":    ReturnsRow("eurclp",    "EUR/CLP", "CLP", "fx", 1051.05,  1.63, -0.76, -0.64, -1.17),
    "gbpclp":    ReturnsRow("gbpclp",    "GBP/CLP", "CLP", "fx", 1208.78,  1.72, -1.30, -0.40, -2.99),
    "usdbrl":    ReturnsRow("usdbrl",    "USD/BRL", "USD", "fx",    5.01,  0.54, -4.25, -8.63, -11.94),
    "usdmxn":    ReturnsRow("usdmxn",    "USD/MXN", "USD", "fx",   17.41,  0.60, -2.01, -3.32, -10.76),
    "usdcnh":    ReturnsRow("usdcnh",    "USD/CNH", "USD", "fx",    6.84,  0.31, -0.98, -2.02, -6.22),
}


def run():
    cutoff = date(2026, 4, 24)
    rows = [HARDCODED[k] for k in [i.key for i in INSTRUMENTS] if k in HARDCODED]

    panels = [
        ("S&P 500",       [0.24, 8.36, 4.35, 29.28]),
        ("Nasdaq 100",    [1.95, 12.53, 7.69, 39.93]),
        ("Euro Stoxx 50", [-2.96, 4.05, 1.42, 14.05]),
        ("IPSA",          [-2.59, 6.95, 6.22, 39.32]),
        ("USD/CLP",       [1.82, -2.31, -0.61, -4.34]),
        ("UF",            [0.23, 0.50, 0.78, 2.57]),
    ]
    minicharts_svg = make_minibars(panels)

    # Series para línea — del Excel
    line_series = {}
    for k in ("uf", "ipsa", "sp500"):
        s = excel_legacy.read_history_sheet(k)
        if not s.empty:
            line_series[k] = s

    linechart_svg = make_linechart(
        line_series,
        labels={"uf": "UF", "ipsa": "IPSA", "sp500": "S&P 500"},
    )

    # Inputs editoriales (los del informe original)
    noticias_nacional = [
        {"titular": "Operadores financieros no anticipan cambios en la tasa del Banco Central.",
         "cuerpo": "El mercado mantiene la expectativa de que la Tasa de Política Monetaria se mantendrá sin cambios en el corto plazo, en un contexto de incertidumbre inflacionaria y riesgos externos. El escenario refleja una postura de cautela y monitoreo constante."},
        {"titular": "UF alcanza nuevo récord y evidencia persistencia inflacionaria.",
         "cuerpo": "La UF marcó un nuevo máximo histórico en menos de cinco años, reflejando el impacto acumulado de la inflación. El rápido aumento evidencia que las presiones inflacionarias han sido más persistentes de lo esperado, afectando el costo de vida y el financiamiento."},
        {"titular": "Propuesta económica de Kast apunta a reconstrucción y reactivación con foco en inversión.",
         "cuerpo": "El plan incluye medidas orientadas a acelerar la reconstrucción y reactivar la economía, con énfasis en incentivos a la inversión y mayor dinamismo del sector privado. Su implementación dependerá del contexto político y fiscal."},
    ]
    noticias_internacional = [
        {"titular": "Alza del petróleo podría intensificarse por persistentes restricciones en la oferta.",
         "cuerpo": "El precio del crudo enfrenta presiones al alza ante un doble bloqueo en la oferta global, lo que podría generar nuevas tensiones en el mercado energético. El escenario aumenta los riesgos inflacionarios y mantiene la atención de los inversionistas en disrupciones del suministro."},
        {"titular": "Debate en la Fed apunta a posibles cambios en la conducción de la política monetaria.",
         "cuerpo": "Se abre la discusión sobre un eventual cambio de enfoque en la Reserva Federal, con propuestas que buscan modificar la forma en que se conduce la política monetaria. El planteamiento podría implicar ajustes en la gestión de tasas e inflación a futuro."},
        {"titular": "S&P 500 luce sobrecomprado, pero bancos ven espacio para nuevas alzas.",
         "cuerpo": "Indicadores técnicos muestran que el S&P 500 se encuentra en niveles de sobrecompra, aunque desde JPMorgan señalan que el rally aún podría continuar. El escenario refleja un mercado exigido en valorizaciones, pero sostenido por expectativas positivas y liquidez."},
    ]
    destacado = {
        "eyebrow": "Política Monetaria · EE.UU.",
        "titulo": "¿Nuevo rumbo para la Fed?",
        "deck": "Warsh propone un cambio de paradigma en la conducción de la política monetaria que podría redefinir la gestión de tasas e inflación en EE.UU.",
        "imagen_caption": "Federal Reserve · Washington D.C.",
        "takeaways": [
            {"titulo": "Posible cambio estructural en la política monetaria.",
             "descripcion": "La propuesta de Kevin Warsh apunta a modificar el marco actual, lo que podría implicar un enfoque distinto en el control de la inflación y las tasas de interés."},
            {"titulo": "Mayor incertidumbre sobre el futuro de las tasas.",
             "descripcion": "Un cambio en la conducción de la Fed podría alterar las expectativas del mercado, especialmente en un contexto donde las decisiones han sido altamente dependientes de datos."},
            {"titulo": "Impacto relevante en mercados globales.",
             "descripcion": "Cualquier ajuste en el marco de la Fed tiene efectos directos en tasas, dólar y activos de riesgo a nivel global, aumentando la sensibilidad de los mercados."},
        ],
    }

    html = render_html(
        cutoff=cutoff,
        rows=rows,
        minicharts_svg=minicharts_svg,
        linechart_svg=linechart_svg,
        noticias_nacional=noticias_nacional,
        noticias_internacional=noticias_internacional,
        destacado=destacado,
        lectura_semana="El IPSA lidera el período de 12 meses con +39.3%, seguido por Nasdaq 100 (+39.9%). En la última semana destaca el WTI con +13.6% por restricciones en la oferta, mientras Euro Stoxx 50 e IPSA corrigen.",
    )

    out_html = OUTPUTS_DIR / "smoke_render.html"
    out_pdf  = OUTPUTS_DIR / "smoke_render.pdf"
    out_html.write_text(html, encoding="utf-8")
    html_to_pdf(html, out_pdf)
    print(f"HTML: {out_html}")
    print(f"PDF:  {out_pdf}")


if __name__ == "__main__":
    run()
