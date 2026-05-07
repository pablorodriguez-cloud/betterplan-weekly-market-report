"""
Fuente de datos: Excel histórico (Informe_Semanal_Mercados___Datos.xlsx).

Existe por dos razones:
  1. Es la fuente del Bonos Corp UF mientras Singular esté en stand-by.
  2. Sirve de fallback para validar contra fuentes nuevas (yfinance / BCCh).

Estructura del Excel original:
  - Hoja 'Datos': snapshot del watchlist actual con cierres y retornos.
    Las columnas son: A=Fecha, B=S&P 500, C=Nasdaq 100, D=Euro Stoxx 50,
    E=Dow, F=IPSA, G=UST 2y, H=UST 10y, I=Dep 90d, J=BCU10, K=Bonos Corp UF,
    L=Cobre, M=Oro, N=WTI, O=USD/CLP, P=EUR/CLP, Q=Libra/CLP,
    R=Real/USD, S=PesoMex/USD, T=Yuan/USD.
  - Hojas auxiliares: 'UF', 'IPSA', 'SYP500', 'ACWI', 'Bonos Corp UF',
    cada una con (Fecha, Valor) en sus columnas A y B.

Las hojas auxiliares son las que tienen el histórico real largo. La hoja
'Datos' tiene snapshot semanal (más limitada en histórico pero suficiente
para validación).
"""
from __future__ import annotations
from datetime import date, datetime
from pathlib import Path
import pandas as pd
from openpyxl import load_workbook

from src.config import EXCEL_LEGACY_PATH


# Mapeo de hojas auxiliares (las que tienen histórico largo)
SHEET_MAP = {
    "uf":      ("UF",            1, 2),
    "ipsa":    ("IPSA",          1, 2),
    "sp500":   ("SYP500",        1, 2),
    "acwi":    ("ACWI",          1, 2),
    "bcorpuf": ("Bonos Corp UF", 1, 2),
}

# Columnas de la hoja 'Datos' (1-indexed)
DATOS_COLS = {
    "sp500":     2,   # B
    "nasdaq":    3,   # C
    "eurostoxx": 4,   # D
    "dow":       5,   # E
    "ipsa":      6,   # F
    "ust2y":     7,   # G
    "ust10y":    8,   # H
    "dep90":     9,   # I
    "bcu10":    10,   # J
    "bcorpuf":  11,   # K
    "cobre":    12,   # L
    "oro":      13,   # M
    "wti":      14,   # N
    "usdclp":   15,   # O
    "eurclp":   16,   # P
    "gbpclp":   17,   # Q
    "usdbrl":   18,   # R
    "usdmxn":   19,   # S
    "usdcnh":   20,   # T
}


def _ensure_path(path: Path | None = None) -> Path:
    p = Path(path) if path else EXCEL_LEGACY_PATH
    if not p.exists():
        raise FileNotFoundError(
            f"Excel legacy no encontrado en {p}. "
            "Defínelo en .env (EXCEL_LEGACY_PATH) o pásalo explícito."
        )
    return p


def read_history_sheet(instrument_key: str,
                       path: Path | None = None) -> pd.Series:
    """
    Lee la serie histórica de una de las hojas auxiliares
    ('UF', 'IPSA', 'SYP500', 'ACWI', 'Bonos Corp UF').
    """
    if instrument_key not in SHEET_MAP:
        raise KeyError(
            f"No hay hoja histórica para '{instrument_key}'. "
            f"Disponibles: {list(SHEET_MAP.keys())}"
        )
    p = _ensure_path(path)
    sheet_name, dcol, vcol = SHEET_MAP[instrument_key]

    wb = load_workbook(p, data_only=True, read_only=True)
    sheet = wb[sheet_name]

    rows: list[tuple[date, float]] = []
    for row in sheet.iter_rows(min_row=1, values_only=True):
        d, v = row[dcol - 1], row[vcol - 1]
        if isinstance(d, datetime) and isinstance(v, (int, float)):
            rows.append((d.date(), float(v)))
    wb.close()

    if not rows:
        return pd.Series(dtype=float)

    rows.sort(key=lambda x: x[0])
    idx, vals = zip(*rows)
    return pd.Series(vals, index=list(idx), name=instrument_key, dtype=float)


def read_datos_snapshot(instrument_key: str,
                        path: Path | None = None) -> pd.Series:
    """
    Lee la columna correspondiente de la hoja 'Datos' del Excel.
    Útil para snapshot semanal cuando no hay hoja histórica auxiliar.
    """
    if instrument_key not in DATOS_COLS:
        raise KeyError(
            f"No hay columna 'Datos' para '{instrument_key}'. "
            f"Disponibles: {list(DATOS_COLS.keys())}"
        )
    p = _ensure_path(path)
    col = DATOS_COLS[instrument_key]

    wb = load_workbook(p, data_only=True, read_only=True)
    sheet = wb["Datos"]

    rows: list[tuple[date, float]] = []
    # Saltamos las dos primeras filas (header + sub-header)
    for row in sheet.iter_rows(min_row=3, values_only=True):
        d, v = row[0], row[col - 1]
        if isinstance(d, datetime) and isinstance(v, (int, float)):
            rows.append((d.date(), float(v)))
    wb.close()

    if not rows:
        return pd.Series(dtype=float)

    rows.sort(key=lambda x: x[0])
    idx, vals = zip(*rows)
    return pd.Series(vals, index=list(idx), name=instrument_key, dtype=float)


def read_any(instrument_key: str, path: Path | None = None) -> pd.Series:
    """
    Lee la mejor serie disponible para un instrument_key:
    primero hoja histórica si existe, sino la columna de 'Datos'.
    """
    try:
        if instrument_key in SHEET_MAP:
            s = read_history_sheet(instrument_key, path)
            if not s.empty:
                return s
    except Exception:
        pass
    return read_datos_snapshot(instrument_key, path)
