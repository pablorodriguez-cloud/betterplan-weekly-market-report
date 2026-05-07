"""
Generación de gráficos SVG con la estética editorial Betterplan.

Dos gráficos:
  - mini_bars: 6 barras compactas por instrumento (S&P, Nasdaq, Euro Stoxx,
    IPSA, USD/CLP, UF) mostrando retornos Sem/Mes/YTD/1Y.
  - line_chart: rentabilidades acumuladas desde una fecha base (ene 2025
    por defecto) para UF, IPSA, S&P 500.

Los SVG se devuelven como string para inyectar en el HTML inline.
"""
from __future__ import annotations
import io
import logging
import warnings
from datetime import date
import matplotlib.pyplot as plt
import matplotlib as mpl
import matplotlib.dates as mdates
import numpy as np
import pandas as pd

# Silenciar warnings de fuentes no encontradas. matplotlib usa fallback
# pero el PDF final se renderiza con WeasyPrint usando Google Fonts via internet,
# así que estos warnings no afectan al output.
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
warnings.filterwarnings("ignore", message=".*Font family.*not found.*")
warnings.filterwarnings("ignore", message=".*findfont.*")

# ---------- Paleta editorial Betterplan ----------
INK       = "#0A1628"
INK_SOFT  = "#1A2B4A"
PAPER     = "#FAFAF7"
MUTE      = "#5A6273"
MUTE_2    = "#B8BBC2"
UP        = "#1B5E3F"
DOWN      = "#9E1B1B"
ACCENT    = "#C19A4A"

mpl.rcParams.update({
    "font.family": "DM Sans, Helvetica, Arial, sans-serif",
    "font.size": 9,
    "axes.edgecolor": INK,
    "axes.linewidth": 0.6,
    "axes.labelcolor": INK,
    "xtick.color": MUTE,
    "ytick.color": MUTE,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "savefig.transparent": True,
    "svg.fonttype": "none",
})


def _fig_to_svg(fig) -> str:
    """Renderiza una figura matplotlib a string SVG."""
    buf = io.StringIO()
    fig.savefig(buf, format="svg", bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    return buf.getvalue()


def _minibar_axis(name: str, values: list[float] | None, ax):
    """Una barra individual del set de mini bars. Si values es None o todo cero, muestra N/D."""
    # Si no hay datos reales, dibujar placeholder "N/D" en vez de barras vacías
    no_data = values is None or all(v is None or v == 0 for v in values)

    ax.set_title(name, loc="left", fontsize=11.5, fontweight="semibold",
                 color=INK, pad=12, fontfamily="Fraunces, Georgia, serif")

    if no_data:
        ax.text(0.5, 0.4, "Sin datos", ha="center", va="center",
                transform=ax.transAxes, fontsize=10, color=MUTE,
                fontstyle="italic", fontfamily="Fraunces, Georgia, serif")
        ax.set_xticks([])
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        ax.spines["bottom"].set_visible(False)
        ax.set_facecolor("none")
        return

    x = np.arange(len(values))
    colors = [UP if v >= 0 else DOWN for v in values]
    bars = ax.bar(x, values, color=colors, width=0.55, edgecolor="none", zorder=3)

    ax.set_xticks(x)
    ax.set_xticklabels(["Sem.", "Mes", "YTD", "1Y"], fontsize=8, color=MUTE)

    ymax = max(abs(v) for v in values) if values else 1.0
    pad = ymax * 0.08
    for bar, v in zip(bars, values):
        offset = pad if v >= 0 else -pad
        va = "bottom" if v >= 0 else "top"
        ax.text(bar.get_x() + bar.get_width() / 2, v + offset,
                f"{v:+.2f}%", ha="center", va=va, fontsize=8.2,
                color=INK, fontweight="medium",
                fontfamily="IBM Plex Mono, monospace")

    ax.axhline(0, color=INK, linewidth=0.5, zorder=2)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_visible(False)
    ax.set_ylim(-ymax * 1.45, ymax * 1.45)
    ax.tick_params(axis="x", length=0, pad=4)
    ax.set_facecolor("none")


def make_minibars(panels: list[tuple[str, list[float]]]) -> str:
    """
    Genera el SVG de los 6 mini-barchart.

    `panels`: lista de (nombre, [sem, mes, ytd, 1y]) — exactamente 6 elementos.
    """
    if len(panels) != 6:
        raise ValueError(f"Se esperan 6 paneles, recibidos {len(panels)}")

    fig, axes = plt.subplots(2, 3, figsize=(11.5, 5.6))
    fig.patch.set_facecolor("none")
    plt.subplots_adjust(left=0.04, right=0.98, top=0.92, bottom=0.06,
                        wspace=0.28, hspace=0.55)

    for ax, (name, values) in zip(axes.flat, panels):
        _minibar_axis(name, values, ax)

    return _fig_to_svg(fig)


def make_linechart(series: dict[str, pd.Series],
                   labels: dict[str, str],
                   colors: dict[str, str] | None = None,
                   base_date: date = date(2025, 1, 2)) -> str:
    """
    Genera el SVG del gráfico de líneas con rebase desde `base_date`.

    `series`: {key: pd.Series indexada por date}.
    `labels`: {key: nombre a mostrar al final de la línea}.
    `colors`: {key: color hex}. Si no se da, usa default coherente.
    """
    if colors is None:
        colors = {
            "uf":    "#7A8FA8",
            "ipsa":  INK_SOFT,
            "sp500": ACCENT,
        }
    line_widths = {"uf": 1.4, "ipsa": 1.6, "sp500": 1.6}

    def rebase(s: pd.Series):
        s = s.copy().sort_index()
        s.index = pd.to_datetime(s.index).date
        s = s[[d >= base_date for d in s.index]]
        if s.empty:
            return [], []
        base_val = s.iloc[0]
        return list(s.index), [(v / base_val - 1) * 100 for v in s.values]

    fig, ax = plt.subplots(figsize=(11.5, 4.3))
    fig.patch.set_facecolor("none")
    ax.set_facecolor("none")

    for key, s in series.items():
        if s is None or s.empty:
            continue
        x, y = rebase(s)
        if not x:
            continue
        color = colors.get(key, INK)
        lw = line_widths.get(key, 1.5)
        label = labels.get(key, key)
        ax.plot(x, y, color=color, linewidth=lw, solid_capstyle="round")
        ax.scatter([x[-1]], [y[-1]], color=color, s=22, zorder=5, edgecolor="none")
        ax.annotate(f"  {label}  {y[-1]:+.1f}%", (x[-1], y[-1]),
                    xytext=(8, 0), textcoords="offset points",
                    fontsize=9, color=color, fontweight="semibold",
                    va="center", fontfamily="DM Sans, Helvetica, sans-serif")

    ax.yaxis.set_major_formatter(mpl.ticker.PercentFormatter(decimals=0))
    ax.grid(axis="y", color=MUTE_2, linewidth=0.4, alpha=0.5, zorder=1)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_color(INK)
    ax.spines["bottom"].set_linewidth(0.6)
    ax.tick_params(axis="x", length=2, color=MUTE, pad=4, labelsize=8.5)
    ax.tick_params(axis="y", length=0, pad=4, labelsize=8.5, labelcolor=MUTE)

    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))

    ax.axhline(0, color=INK, linewidth=0.5, zorder=2)
    plt.subplots_adjust(left=0.04, right=0.86, top=0.95, bottom=0.12)

    return _fig_to_svg(fig)
