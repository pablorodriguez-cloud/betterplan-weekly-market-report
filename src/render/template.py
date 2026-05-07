"""
Renderizado del template HTML.

Toma los ReturnsRow calculados, los formatea para display y los inyecta en
el template Jinja2 de `templates/informe.html`. Retorna el HTML final como string.

Las "noticias" y el "destacado" son inputs del usuario (asesor) que vienen
desde el dashboard. Aquí los recibimos como dicts ya estructurados.
"""
from __future__ import annotations
from datetime import date
from pathlib import Path
import jinja2

from src.config import TEMPLATES_DIR, INSTRUMENTS, get
from src.compute.returns import ReturnsRow


# ---------- Helpers de formato ----------
MESES_ES = {
    1: "enero",   2: "febrero", 3: "marzo",   4: "abril",
    5: "mayo",    6: "junio",   7: "julio",   8: "agosto",
    9: "septiembre", 10: "octubre", 11: "noviembre", 12: "diciembre",
}
DIAS_ES = {
    0: "Lunes", 1: "Martes", 2: "Miércoles", 3: "Jueves",
    4: "Viernes", 5: "Sábado", 6: "Domingo",
}


def fmt_pct(x: float | None, signed: bool = True) -> str:
    """+1.95% o —"""
    if x is None or x != x:  # None o NaN
        return "—"
    sign = "+" if signed and x > 0 else ("" if x >= 0 else "−")
    return f"{sign}{abs(x):.2f}%"


def fmt_dir(x: float | None) -> str:
    """Devuelve 'up'/'down'/'' para colorear celdas."""
    if x is None or x != x:
        return ""
    return "up" if x >= 0 else "down"


def fmt_value(value: float, is_rate: bool, decimals: int = 2) -> str:
    """Formatea precio o tasa para columna 'Valor'."""
    if value is None or value != value:
        return "—"
    if is_rate:
        return f"{value:.2f}%"
    # Precio: separador de miles con coma
    return f"{value:,.{decimals}f}"


def fmt_rate_year(x: float | None) -> str:
    if x is None or x != x:
        return "—"
    return f"{x:.2f}%"


def _format_returns_row(row: ReturnsRow) -> dict:
    """Convierte un ReturnsRow en un dict listo para Jinja2."""
    decimals = get(row.key).decimals
    out = {
        "key": row.key,
        "display": row.display,
        "currency": row.currency,
        "is_rate": row.is_rate,
        "value_str": fmt_value(row.value, row.is_rate, decimals),
    }
    if row.is_rate:
        out.update({
            "rate_2025_str": fmt_rate_year(row.rate_2025),
            "rate_2024_str": fmt_rate_year(row.rate_2024),
            "rate_2023_str": fmt_rate_year(row.rate_2023),
        })
    else:
        out.update({
            "week_str":  fmt_pct(row.week),
            "month_str": fmt_pct(row.month),
            "ytd_str":   fmt_pct(row.ytd),
            "year_str":  fmt_pct(row.year),
            "week_dir":  fmt_dir(row.week),
            "month_dir": fmt_dir(row.month),
            "ytd_dir":   fmt_dir(row.ytd),
            "year_dir":  fmt_dir(row.year),
        })
    return out


def build_table_sections(rows: list[ReturnsRow]) -> list[dict]:
    """Agrupa los ReturnsRow en las 4 secciones de la tabla."""
    by_key = {r.key: r for r in rows}

    def collect(keys):
        return [_format_returns_row(by_key[k]) for k in keys if k in by_key]

    return [
        {
            "titulo": "Índices",
            "pill": "Rentabilidad",
            "rows": collect(["sp500", "nasdaq", "eurostoxx", "dow", "ipsa"]),
        },
        {
            "titulo": "Renta fija",
            "pill": "Tasas %",
            "rows": collect(["ust2y", "ust10y", "dep90", "bcorpuf", "bcu10"]),
        },
        {
            "titulo": "Materias primas",
            "pill": "Variación",
            "rows": collect(["cobre", "oro", "wti"]),
        },
        {
            "titulo": "Monedas",
            "pill": "Variación",
            "rows": collect(["usdclp", "eurclp", "gbpclp", "usdbrl", "usdmxn", "usdcnh"]),
        },
    ]


def build_cover_stats(rows: list[ReturnsRow]) -> list[dict]:
    """4 stats destacados de la portada: S&P, IPSA, USD/CLP, WTI por defecto."""
    by_key = {r.key: r for r in rows}
    keys = ["sp500", "ipsa", "usdclp", "wti"]
    out = []
    for k in keys:
        if k not in by_key:
            continue
        r = by_key[k]
        decimals = get(k).decimals
        out.append({
            "label": r.display,
            "value": fmt_value(r.value, False, decimals),
            "delta": f"{fmt_pct(r.week)} sem.",
            "dir": fmt_dir(r.week),
        })
    return out


def fmt_fecha_titulo(d: date) -> str:
    """'Viernes, 24 de abril de 2026'"""
    return f"{DIAS_ES[d.weekday()]}, {d.day} de {MESES_ES[d.month]} de {d.year}"


def fmt_fecha_corta(d: date) -> str:
    """'24.04.2026'"""
    return d.strftime("%d.%m.%Y")


def fmt_fecha_larga(d: date) -> str:
    """'24 de abril de 2026'"""
    return f"{d.day} de {MESES_ES[d.month]} de {d.year}"


def render_html(
    cutoff: date,
    rows: list[ReturnsRow],
    minicharts_svg: str,
    linechart_svg: str,
    noticias_nacional: list[dict],
    noticias_internacional: list[dict],
    destacado: dict,
    cierre: dict | None = None,
    lectura_semana: str = "",
    edicion_meta: str = "",
) -> str:
    """
    Renderiza el HTML final.

    `noticias_*`: lista de dicts {titular, cuerpo}.
    `destacado`: dict {eyebrow, titulo, deck, imagen_caption, takeaways: [{titulo, descripcion}]}.
    `cierre`: dict opcional {video_*, referidos_*}. Si None, usa defaults Betterplan.
    """
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=jinja2.select_autoescape(["html"]),
    )
    template = env.get_template("informe.html")

    DEFAULT_CIERRE = {
        "video_eyebrow": "Esta semana, en video",
        "video_titulo": "La trampa de los incentivos «perfectos».",
        "video_descripcion": "Conversación abierta sobre cómo se estructuran los incentivos en la industria financiera y por qué importan al elegir un asesor.",
        "referidos_eyebrow": "Refiérenos y gana",
        "referidos_titulo": "Comparte Betterplan con quien aún no nos conoce.",
        "referidos_descripcion": "Conoce nuestro plan de referidos y descubre cómo pueden ganar tú y la persona que recomiendas.",
        "logo_data": None,
        "video_imagen_data": None,
        "referidos_imagen_data": None,
        "referidos_quote": None,
    }
    if cierre is None:
        cierre = DEFAULT_CIERRE
    else:
        cierre = {**DEFAULT_CIERRE, **cierre}

    if not edicion_meta:
        # Calcula número de semana ISO + año
        edicion_meta = f"No. {cutoff.isocalendar().week} / Año {cutoff.year} · Edición Semanal"

    context = {
        "fecha_titulo": fmt_fecha_titulo(cutoff),
        "fecha_corta":  fmt_fecha_corta(cutoff),
        "fecha_larga":  fmt_fecha_larga(cutoff),
        "edicion_meta": edicion_meta,
        "cover_stats":  build_cover_stats(rows),
        "noticias_nacional": noticias_nacional,
        "noticias_internacional": noticias_internacional,
        "lectura_semana": lectura_semana,
        "minicharts_svg": minicharts_svg,
        "linechart_svg":  linechart_svg,
        "tabla_secciones": build_table_sections(rows),
        "tabla_fuente": f"Fuente: Yahoo Finance · Banco Central de Chile · Cierre {fmt_fecha_corta(cutoff).replace('.', '-')}.",
        "destacado": destacado,
        "cierre": cierre,
    }

    return template.render(**context)
