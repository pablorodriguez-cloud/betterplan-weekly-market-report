"""
Fuente de datos: Yahoo Finance (vía yfinance).

Descarga precios de cierre diarios para los instrumentos cuyo
`source == 'yahoo'`. Se usa para índices, commodities, FX y tasas UST.

Convenciones:
  - Para índices y commodities: se usa 'Close' (precio de cierre).
  - Para FX: se usa 'Close'.
  - Para tasas UST (^IRX, ^TNX): yfinance retorna el yield en puntos
    porcentuales (ej. 4.32 == 4.32%), no como decimal.

Notas de robustez:
  - yfinance ocasionalmente retorna DataFrames vacíos por rate limit transitorio.
    Se reintenta hasta 3 veces con backoff.
  - Si un ticker queda definitivamente sin datos, se retorna serie vacía
    y el orquestador decide qué hacer (usar fallback o fallar).
"""
from __future__ import annotations
import time
from datetime import date, timedelta
import pandas as pd
import yfinance as yf

from src.config import Instrument, by_source
from src.data import cache

# Máximo backfill cuando el cache está vacío (3 años cubre 1Y + holgura)
DEFAULT_LOOKBACK_DAYS = 3 * 365 + 30


def _download_one(ticker: str, start: date, end: date,
                  retries: int = 3) -> pd.Series:
    """Descarga un ticker individual con reintentos. Retorna serie de Close."""
    for attempt in range(retries):
        try:
            df = yf.download(
                ticker,
                start=start.isoformat(),
                end=(end + timedelta(days=1)).isoformat(),  # yfinance es exclusive en `end`
                progress=False,
                auto_adjust=False,
                threads=False,
            )
            if df is None or df.empty:
                if attempt < retries - 1:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                return pd.Series(dtype=float)

            # yfinance puede retornar columnas multi-index si pasas una lista;
            # con un solo ticker es flat. Normalizamos a Series.
            if isinstance(df.columns, pd.MultiIndex):
                close = df["Close"].iloc[:, 0]
            else:
                close = df["Close"]

            close.index = pd.to_datetime(close.index).date
            close = pd.Series(close.values, index=close.index, name=ticker, dtype=float)
            return close.dropna()
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
                continue
            print(f"[yahoo] Error descargando {ticker}: {e}")
            return pd.Series(dtype=float)

    return pd.Series(dtype=float)


def fetch(instrument: Instrument,
          end: date,
          use_cache: bool = True) -> pd.Series:
    """
    Descarga (o lee del cache) la serie completa para un instrumento Yahoo.

    Si `use_cache` y ya hay datos, descarga sólo desde el último día cacheado.
    Si no, descarga `DEFAULT_LOOKBACK_DAYS` hacia atrás desde `end`.
    """
    if instrument.source != "yahoo":
        raise ValueError(f"{instrument.key} no es de fuente yahoo.")

    if use_cache:
        latest = cache.latest_date(instrument.key)
        if latest:
            start = latest + timedelta(days=1)
        else:
            start = end - timedelta(days=DEFAULT_LOOKBACK_DAYS)
    else:
        start = end - timedelta(days=DEFAULT_LOOKBACK_DAYS)

    if start > end:
        # Cache ya está al día; sólo retornamos lo cacheado
        return cache.load(instrument.key, end=end)

    new = _download_one(instrument.code, start=start, end=end)
    if not new.empty:
        cache.upsert(instrument.key, new)

    return cache.load(instrument.key, end=end)


def fetch_all(end: date, use_cache: bool = True) -> dict[str, pd.Series]:
    """Descarga todos los instrumentos Yahoo. Retorna dict {key: serie}."""

    # Estos instrumentos se derivan en vez de descargarse directamente
    DERIVED = {"eurclp", "gbpclp"}

    result = {}
    # Descarga solo instrumentos no-derivados
    for inst in by_source("yahoo"):
        if inst.key in DERIVED:
            continue
        print(f"[yahoo] {inst.display:<20} ({inst.code})")
        s = fetch(inst, end=end, use_cache=use_cache)
        result[inst.key] = s
        print(f"         -> {len(s)} obs, último: {s.index.max() if len(s) else 'N/A'}")

    # Derivar EUR/CLP y GBP/CLP = (EUR o GBP / USD) × USD/CLP
    # Se descargan los rates base directo (sin cachear bajo la clave del cruce)
    # para evitar que valores 1.17 (EUR/USD) queden mezclados con 1041 (EUR/CLP)
    usdclp = result.get("usdclp")
    if usdclp is not None and not usdclp.empty:

        # Normalizar índice de usdclp a date puro
        usdclp_c = usdclp.copy()
        if isinstance(usdclp_c.index, pd.DatetimeIndex):
            usdclp_c.index = pd.Index(usdclp_c.index.date)

        for key, ticker, label in [
            ("eurclp", "EURUSD=X", "EUR/CLP"),
            ("gbpclp", "GBPUSD=X", "GBP/CLP"),
        ]:
            print(f"[yahoo] {label:<20} (derivado: {ticker} × USD/CLP)")
            # Descarga directa sin pasar por cache (evita contaminación)
            raw = _download_one(
                ticker,
                start=end - timedelta(days=DEFAULT_LOOKBACK_DAYS),
                end=end,
            )
            if raw.empty:
                print(f"         -> sin datos para {ticker}")
                continue

            # Normalizar índice
            if isinstance(raw.index, pd.DatetimeIndex):
                raw.index = pd.Index(raw.index.date)

            # Alinear y multiplicar
            combined = pd.concat([raw, usdclp_c], axis=1).dropna()
            if combined.empty:
                print(f"         -> sin solapamiento de fechas")
                continue

            cross = combined.iloc[:, 0] * combined.iloc[:, 1]
            cross.name = key

            # Limpiar cualquier dato previo del cache para esta clave y
            # guardar solo el cruce correcto
            cache.clear(key)
            cache.upsert(key, cross)
            result[key] = cross
            print(f"         -> {len(cross)} obs, último: {cross.index.max()}")

    return result
