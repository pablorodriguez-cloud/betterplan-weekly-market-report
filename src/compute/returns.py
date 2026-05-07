"""
Cálculo canónico de retornos.

Para cada instrumento (excepto tasas), calculamos:
  - Sem  : retorno respecto al cierre del viernes anterior.
  - Mes  : retorno respecto al cierre de hace ~30 días.
  - YTD  : retorno desde el último cierre del año previo.
  - 1Y   : retorno respecto al cierre de hace ~365 días.

Convenciones críticas:
  - Trabajamos siempre con cierres de día hábil. Si la fecha 'objetivo' (ej.
    fecha - 7 días) cae en día sin dato, usamos el último día hábil PREVIO
    disponible (asof). Esto replica lo que muestra Investing y lo que el
    informe original usa.
  - Retornos en porcentaje (no decimal). +1.95 == +1.95%.
  - Para tasas (US Treasury, BCU, depósitos): NO calculamos pct change.
    Mostramos el nivel actual y los niveles a fin de cada año previo.
    Esto replica lo que aparece en la tabla "Tasas %" del informe.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, timedelta
import pandas as pd

from src.config import Instrument


@dataclass
class ReturnsRow:
    """Resultado canónico para un instrumento (caso retornos)."""
    key: str
    display: str
    currency: str
    category: str
    value: float           # último precio
    week: float | None     # retorno semanal en %
    month: float | None    # retorno mensual en %
    ytd: float | None      # retorno YTD en %
    year: float | None     # retorno 1Y en %
    is_rate: bool = False
    # Para tasas: niveles a fin de año previo
    rate_2025: float | None = None
    rate_2024: float | None = None
    rate_2023: float | None = None


def _asof(series: pd.Series, target: date) -> tuple[date, float] | None:
    """
    Retorna (fecha, valor) del último cierre <= target.
    None si no hay datos disponibles antes de target.
    """
    if series.empty:
        return None
    s = series.copy()

    # Normalizar índice a `date` puro (compatible con pandas ≥ 2.x y yfinance ≥ 0.2.50)
    if isinstance(s.index, pd.DatetimeIndex):
        s.index = pd.Index(s.index.date)
    else:
        s.index = pd.Index([
            d if isinstance(d, date) else pd.Timestamp(d).date()
            for d in s.index
        ])

    s = s.sort_index()
    valid = s[s.index <= target]
    if valid.empty:
        return None
    return valid.index[-1], float(valid.iloc[-1])


def _pct(latest: float, base: float) -> float | None:
    """Retorno porcentual seguro. None si base es cero o inválida."""
    if base is None or base == 0:
        return None
    return (latest / base - 1) * 100


def compute_returns(instrument: Instrument,
                    series: pd.Series,
                    cutoff: date) -> ReturnsRow:
    """
    Calcula los retornos canónicos para un instrumento.

    `series`: serie diaria indexada por date.
    `cutoff`: fecha de cierre del informe (ej. 2026-04-24).
    """
    # Punto de referencia: último valor <= cutoff
    latest = _asof(series, cutoff)
    if latest is None:
        return ReturnsRow(
            key=instrument.key,
            display=instrument.display,
            currency=instrument.currency,
            category=instrument.category,
            value=float("nan"),
            week=None, month=None, ytd=None, year=None,
            is_rate=instrument.is_rate,
        )
    cutoff_real, value = latest

    # Caso especial: tasas
    if instrument.is_rate:
        end_2025 = _asof(series, date(2025, 12, 31))
        end_2024 = _asof(series, date(2024, 12, 31))
        end_2023 = _asof(series, date(2023, 12, 31))
        return ReturnsRow(
            key=instrument.key,
            display=instrument.display,
            currency=instrument.currency,
            category=instrument.category,
            value=value,
            week=None, month=None, ytd=None, year=None,
            is_rate=True,
            rate_2025=end_2025[1] if end_2025 else None,
            rate_2024=end_2024[1] if end_2024 else None,
            rate_2023=end_2023[1] if end_2023 else None,
        )

    # Caso general: precios -> retornos
    week_ref  = _asof(series, cutoff_real - timedelta(days=7))
    month_ref = _asof(series, cutoff_real - timedelta(days=30))
    year_ref  = _asof(series, cutoff_real - timedelta(days=365))
    ytd_ref   = _asof(series, date(cutoff_real.year - 1, 12, 31))

    return ReturnsRow(
        key=instrument.key,
        display=instrument.display,
        currency=instrument.currency,
        category=instrument.category,
        value=value,
        week =_pct(value, week_ref[1])  if week_ref  else None,
        month=_pct(value, month_ref[1]) if month_ref else None,
        ytd  =_pct(value, ytd_ref[1])   if ytd_ref   else None,
        year =_pct(value, year_ref[1])  if year_ref  else None,
        is_rate=False,
    )


def compute_all(instruments: list[Instrument],
                series_dict: dict[str, pd.Series],
                cutoff: date) -> list[ReturnsRow]:
    """Aplica compute_returns a todos los instrumentos. Mantiene el orden."""
    return [
        compute_returns(inst, series_dict.get(inst.key, pd.Series(dtype=float)), cutoff)
        for inst in instruments
    ]
