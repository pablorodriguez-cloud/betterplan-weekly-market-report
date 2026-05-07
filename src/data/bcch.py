"""
Fuente de datos: Banco Central de Chile (API BDE).

Usa la librería oficial `bcchapi`. Descarga series diarias para:
  - UF (no la usamos como instrumento por sí mismo en la tabla, pero sí
    para el gráfico de líneas y como dato de referencia)
  - BCU 10 años en UF
  - Depósitos bancarios CLP a 90 días

Importante:
  - Las credenciales se leen de las variables de entorno BCCH_USER / BCCH_PASS.
  - La librería bcchapi cachea la sesión internamente; aquí mantenemos un
    singleton del cliente para evitar re-autenticar en cada llamada.
  - Los códigos de serie del BCCh tienen formato F022.XXX.YYY.ZZ.D y se
    pueden buscar en la pestaña "Series" del catálogo BDE.

Validación de códigos:
  - Si un código no responde (ej. cambió de nomenclatura), `find_code()`
    permite buscar por palabra clave en el catálogo. Útil cuando un código
    queda obsoleto.
"""
from __future__ import annotations
from datetime import date, timedelta
from functools import lru_cache
import pandas as pd

from src.config import BCCH_USER, BCCH_PASS, Instrument, by_source
from src.data import cache

DEFAULT_LOOKBACK_DAYS = 3 * 365 + 30


@lru_cache(maxsize=1)
def _client():
    """Cliente bcchapi singleton. Lazy-loaded para no fallar en import si faltan credenciales."""
    if not BCCH_USER or not BCCH_PASS:
        raise RuntimeError(
            "Credenciales BCCh no configuradas. Define BCCH_USER y BCCH_PASS en .env"
        )
    import bcchapi
    return bcchapi.Siete(BCCH_USER, BCCH_PASS)


def find_code(keyword: str, limit: int = 10) -> pd.DataFrame:
    """
    Busca códigos de serie por palabra clave en el catálogo del BCCh.
    Útil si un código queda obsoleto o quieres explorar series.

    Ejemplo:
        find_code("UF")  # encuentra todas las series con "UF" en el nombre
    """
    return _client().buscar(keyword)[:limit]


def fetch_series(code: str,
                 start: date,
                 end: date) -> pd.Series:
    """Descarga una serie del BCCh por código. Retorna Series indexada por fecha."""
    df = _client().cuadro(
        series=[code],
        nombres=["valor"],
        desde=start.isoformat(),
        hasta=end.isoformat(),
    )
    if df is None or df.empty:
        return pd.Series(dtype=float)

    s = df["valor"].dropna()
    s.index = pd.to_datetime(s.index).date
    s = pd.Series(s.values, index=s.index, name=code, dtype=float)
    return s


def fetch(instrument: Instrument,
          end: date,
          use_cache: bool = True) -> pd.Series:
    """Descarga (con cache incremental) la serie de un instrumento BCCh."""
    if instrument.source != "bcch":
        raise ValueError(f"{instrument.key} no es de fuente bcch.")

    if use_cache:
        latest = cache.latest_date(instrument.key)
        if latest:
            start = latest + timedelta(days=1)
        else:
            start = end - timedelta(days=DEFAULT_LOOKBACK_DAYS)
    else:
        start = end - timedelta(days=DEFAULT_LOOKBACK_DAYS)

    if start > end:
        return cache.load(instrument.key, end=end)

    try:
        new = fetch_series(instrument.code, start=start, end=end)
    except Exception as e:
        print(f"[bcch] Error descargando {instrument.code}: {e}")
        new = pd.Series(dtype=float)

    if not new.empty:
        cache.upsert(instrument.key, new)

    return cache.load(instrument.key, end=end)


def fetch_all(end: date, use_cache: bool = True) -> dict[str, pd.Series]:
    """Descarga todos los instrumentos BCCh. Retorna dict {key: serie}."""
    result = {}
    for inst in by_source("bcch"):
        print(f"[bcch]  {inst.display:<20} ({inst.code})")
        s = fetch(inst, end=end, use_cache=use_cache)
        result[inst.key] = s
        print(f"         -> {len(s)} obs, último: {s.index.max() if len(s) else 'N/A'}")
    return result


# UF como serie auxiliar (la usa el gráfico de líneas y otros cálculos).
# No es un Instrument del catálogo principal porque no aparece como fila
# en la tabla de indicadores, pero sí necesitamos su serie histórica.
UF_CODE = "F073.UFF.PRE.Z.D"


def fetch_uf(end: date, lookback_days: int = DEFAULT_LOOKBACK_DAYS) -> pd.Series:
    """Serie de la UF para usos auxiliares (gráfico de líneas)."""
    if use_cache_key := "uf":
        latest = cache.latest_date(use_cache_key)
        if latest:
            start = latest + timedelta(days=1)
        else:
            start = end - timedelta(days=lookback_days)

        if start <= end:
            try:
                new = fetch_series(UF_CODE, start=start, end=end)
                if not new.empty:
                    cache.upsert(use_cache_key, new)
            except Exception as e:
                print(f"[bcch] Error UF: {e}")

    return cache.load(use_cache_key, end=end)
